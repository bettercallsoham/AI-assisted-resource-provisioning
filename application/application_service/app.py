"""A real instrumented HTTP application. Only /work counts as workload."""
import argparse
import hashlib
import json
import math
import os
import threading
import time
import uuid
from .resources import ResourceMonitor
from . import workloads
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

LOCK=threading.Lock()
WALL_START=time.time()
MONO_START=time.monotonic()
START=int(WALL_START)
BOOT=uuid.uuid4().hex
BUCKETS={}
TOTAL=SUCCESS=FAILED=0
CPU_WORK_SECONDS=0.
CPU_TASKS=0
RESOURCES=ResourceMonitor()
WORKERS=threading.BoundedSemaphore(4)
ITERATIONS=int(os.environ.get("WORK_ITERATIONS","150000"))

def clock():return WALL_START+time.monotonic()-MONO_START


def snapshot(since):
    with LOCK:
        end=int(clock())-1
        first=max(START,end-3599,int(since)+1)
        points=[]
        for second in range(first,end+1):
            b=BUCKETS.get(second,{"received":0,"success":0,"failed":0,"latencies":[]})
            latency=sorted(b["latencies"])
            points.append(dict(timestamp=second,rps=b["received"],success_rps=b["success"],error_rps=b["failed"],
                               p95_ms=latency[min(len(latency)-1,math.ceil(len(latency)*.95)-1)] if latency else 0))
        return dict(boot_id=BOOT,started_at=START,clock_anchor={"unix":WALL_START,"monotonic":MONO_START},closed_until=end,received_total=TOTAL,success_total=SUCCESS,
                    failed_total=FAILED,points=points,resources={**RESOURCES.snapshot(),**workloads.snapshot()},
                    cpu_work_seconds=CPU_WORK_SECONDS,cpu_tasks=CPU_TASKS,
                    source="Counted HTTP /work arrivals; latency measured with perf_counter")


class Server(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=256


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,status=200,kind="application/json"):
        body=data.encode() if isinstance(data,str) else json.dumps(data).encode()
        self.send_response(status);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(body)));self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass

    def do_GET(self):
        global TOTAL,SUCCESS,FAILED,CPU_WORK_SECONDS,CPU_TASKS
        path=self.path.split("?")[0]
        if path=="/health":return self.reply({"status":"ok","application":"CPU-work HTTP service","workers":4,"work_iterations":ITERATIONS})
        if path=="/":
            return self.reply('''<!doctype html><meta charset="utf-8"><title>Live request-processing application</title><style>body{font:17px system-ui;background:#f1f4fa;color:#26314a;margin:12vh auto;max-width:700px;padding:25px}main{background:white;border:1px solid #dfe5f1;padding:32px;border-radius:18px}button{font:inherit;background:#6554d9;color:white;border:0;border-radius:9px;padding:14px;cursor:pointer}pre{white-space:pre-wrap;font-size:14px;color:#576781}</style><main><h1>Real Docker application</h1><p>Each /work request performs an actual PBKDF2 CPU task. Only these requests increment the workload counter.</p><button onclick="fetch('/work').then(async r=>{document.querySelector('pre').textContent=JSON.stringify(await r.json(),null,2)})">Process one request</button><pre>Send a request to see the computed result and measured duration.</pre><p>Use the load-generator terminal command to send sustained traffic. The forecasting dashboard is at localhost:5180.</p></main>''',kind="text/html")
        if path=="/telemetry":
            from urllib.parse import parse_qs,urlsplit
            since=int(parse_qs(urlsplit(self.path).query).get("since",[START-1])[0])
            return self.reply(snapshot(since))
        if path=="/metrics":
            s=snapshot(int(clock())-2)
            body=f"live_http_received_total {s['received_total']}\nlive_http_success_total {s['success_total']}\nlive_http_failed_total {s['failed_total']}\n"
            if s['resources'].get('available'):
                for key in ('cpu_used_cores','cpu_limit_cores','cpu_utilization','cpu_throttled_fraction','memory_working_mib','memory_limit_mib','memory_utilization','network_rx_mbps','network_tx_mbps','network_errors'):
                    if s['resources'].get(key) is not None:body+=f"live_app_{key} {s['resources'][key]}\n"
            return self.reply(body,kind="text/plain; version=0.0.4")
        if path!="/work":return self.reply({"error":"Use /work for the real application endpoint"},404)
        from urllib.parse import parse_qs,urlsplit
        query=parse_qs(urlsplit(self.path).query)
        kind=query.get('kind',['cpu'])[0]
        if kind not in ('cpu','memory','network'):return self.reply({'error':'kind must be cpu, memory or network'},400)
        try:
            memory_mib=int(query.get('memory_mib',['200'])[0])
            payload_kib=int(query.get('payload_kib',['256'])[0])
            if not 1<=payload_kib<=2048 or not 1<=memory_mib<=256:raise ValueError('Payload or memory size outside allowed range')
        except ValueError as exc:return self.reply({'error':str(exc)},400)
        workloads.record(kind,payload_kib*1024 if kind=='network' else 0)
        started=time.perf_counter()
        with LOCK:
            TOTAL+=1
            b=BUCKETS.setdefault(int(clock()),{"received":0,"success":0,"failed":0,"latencies":[]})
            b["received"]+=1
        admitted=WORKERS.acquire(blocking=False)
        status=200 if admitted else 503
        result=None
        work_cpu=0.
        replied=False
        if admitted:
            cpu_started=time.thread_time()
            try:
                if kind=='cpu':result=hashlib.pbkdf2_hmac("sha256",uuid.uuid4().bytes,b"local-live-workload",ITERATIONS).hex()
                elif kind=='memory':result=workloads.memory_work(memory_mib)
                else:
                    replied=True
                    workloads.network_work(self,payload_kib*1024)
            except ValueError as exc:result=str(exc);status=400
            except (BrokenPipeError,ConnectionResetError):status=499
            finally:WORKERS.release()
            if kind=='cpu':work_cpu=time.thread_time()-cpu_started
        elapsed=(time.perf_counter()-started)*1000
        with LOCK:
            if status==200:SUCCESS+=1
            else:FAILED+=1
            CPU_WORK_SECONDS+=work_cpu
            if admitted and kind=='cpu':CPU_TASKS+=1
            b=BUCKETS.setdefault(int(clock()),{"received":0,"success":0,"failed":0,"latencies":[]})
            b["success" if status==200 else "failed"]+=1;b["latencies"].append(elapsed)
            if len(BUCKETS)>3700:
                cutoff=int(clock())-3600
                for key in [t for t in BUCKETS if t<cutoff]:del BUCKETS[key]
        if replied:return
        return self.reply({"status":"completed" if status==200 else "busy","digest":result,"measured_ms":elapsed,
                           "application_pid":os.getpid()},status)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--port",type=int,default=9000);args=p.parse_args()
    print(f"Real HTTP application on :{args.port}; PBKDF2 iterations={ITERATIONS}; max 4 concurrent workers",flush=True)
    def report():
        while True:
            time.sleep(5)
            data=snapshot(int(clock())-2)
            rate=data["points"][-1]["rps"] if data["points"] else 0
            print(f"ACTUAL HTTP: received={data['received_total']} success={data['success_total']} failed={data['failed_total']} latest_closed_second={rate} RPS",flush=True)
    threading.Thread(target=report,daemon=True).start()
    threading.Thread(target=RESOURCES.run,daemon=True).start()
    threading.Thread(target=workloads.expire_memory,daemon=True).start()
    Server(("0.0.0.0",args.port),Handler).serve_forever()
