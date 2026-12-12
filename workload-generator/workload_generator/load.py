"""Open-loop real HTTP load, with bounded in-flight requests and measured totals."""
import argparse
import concurrent.futures
import json
import math
import random
import time
from urllib.error import HTTPError
from urllib.request import urlopen


def send(url):
    started=time.perf_counter()
    try:
        with urlopen(url,timeout=15) as response:response.read();status=response.status
    except HTTPError as exc:exc.read();status=exc.code
    except Exception:status=0
    return status,(time.perf_counter()-started)*1000


def run(url,profile,duration,rps,peak,seed):
    rng=random.Random(seed)
    pending=set();latencies=[];offered=sent=success=failed=dropped=0
    anchor=None
    try:
        with urlopen(url.split('/work')[0]+'/telemetry',timeout=3) as response:anchor=json.load(response).get('clock_anchor')
    except Exception:pass
    def app_clock():return anchor['unix']+time.monotonic()-anchor['monotonic'] if anchor else time.time()
    start=time.monotonic();started_wall=app_clock();next_request=start;last_log=-5
    a,b,c,d,e=.12,.36,.56,.80,.92
    if profile=="demo":a,b,c,d,e=rng.uniform(.08,.16),rng.uniform(.32,.40),rng.uniform(.53,.62),rng.uniform(.78,.84),.92
    def rate(elapsed):
        if profile=="constant":return rps
        x=elapsed/duration;low=max(1.,peak*.18)
        if profile=="surprise":return low if x<.2 else peak if x<.65 else low if x<.85 else 0
        if x<a:return low
        if x<b:return low+(peak-low)*(x-a)/(b-a)
        if x<c:return peak
        if x<d:return peak-(peak-low)*(x-c)/(d-c)
        if x<e:return low*.5
        return 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        while True:
            now=time.monotonic();elapsed=now-start
            if elapsed>=duration:break
            current=rate(elapsed)
            done={f for f in pending if f.done()}
            for f in done:
                status,latency=f.result();latencies.append(latency)
                if status==200:success+=1
                else:failed+=1
            pending-=done
            if current<=0:next_request=now+.05;time.sleep(.01);continue
            if now>=next_request:
                offered+=1
                if len(pending)<64:pending.add(pool.submit(send,url));sent+=1
                else:dropped+=1
                next_request+=1/current*rng.uniform(.97,1.03)
                if next_request<now-.5:next_request=now
            else:time.sleep(min(.005,max(0,next_request-now)))
            if int(elapsed)-last_log>=5:
                last_log=int(elapsed)
                print(f"{elapsed:5.1f}s | target {current:5.1f} RPS | sent {sent} | successful {success} | failed {failed} | pending {len(pending)}",flush=True)
        stopped_wall=app_clock()
        for f in concurrent.futures.as_completed(pending):
            status,latency=f.result();latencies.append(latency)
            if status==200:success+=1
            else:failed+=1
    ordered=sorted(latencies)
    return dict(profile=profile,started_at_unix=started_wall,load_stopped_at_unix=stopped_wall,
                elapsed_seconds=time.monotonic()-start,offered_requests=offered,sent_requests=sent,
                measurement_clock="application monotonic-anchored clock" if anchor else "wall clock",
                successful=success,failed=failed,dropped_before_send=dropped,
                measured_client_p95_ms=ordered[math.ceil(len(ordered)*.95)-1] if ordered else 0,
                source="Real HTTP responses; target rate is generator control, not a model input")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://application:9000/work")
    p.add_argument("--profile",choices=["constant","demo","surprise"],default="constant")
    p.add_argument("--duration",type=float,default=90)
    p.add_argument("--rps",type=float,default=5)
    p.add_argument("--peak",type=float)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument('--kind',choices=['cpu','memory','network'],default='cpu')
    p.add_argument('--memory-mib',type=int,default=200)
    p.add_argument('--payload-kib',type=int,default=256)
    args=p.parse_args()
    if not 0<args.duration<=1800 or not 0<=args.rps<=150:raise SystemExit("Duration must be 0–1800 seconds and RPS 0–150")
    peak=args.peak
    if peak is None:
        try:
            with urlopen("http://backend:3000/api/capacity",timeout=3) as response:peak=json.load(response)["validated_rps"]*1.2
        except Exception:peak=24
    if not 0<peak<=150:raise SystemExit("Peak must be 0–150 RPS")
    from urllib.parse import urlencode
    separator='&' if '?' in args.url else '?'
    url=args.url+separator+urlencode(dict(kind=args.kind,memory_mib=args.memory_mib,payload_kib=args.payload_kib))
    result=run(url,args.profile,args.duration,args.rps,peak,args.seed)
    result.update(workload_kind=args.kind,memory_mib=args.memory_mib if args.kind=='memory' else None,payload_kib=args.payload_kib if args.kind=='network' else None)
    print(json.dumps(result,indent=2),flush=True)
