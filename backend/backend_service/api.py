"""Live collector/API and model inference roles; no trace replay or schedule."""
import argparse
import json
import math
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[2]
RESULTS=ROOT/"ml-service/results/live_requests_v1"
APP=os.environ.get("APPLICATION_URL","http://application:9000")
ML=os.environ.get("ML_SERVICE_URL","http://ml-service:8001")
ROLE="backend"
LOCK=threading.RLock()
HISTORY=deque(maxlen=600)
FORECASTS={}
STATUS={"connected":False,"error":None,"model_ready":False,"late_forecasts":0}
RESOURCE_STATE={"available":False,"error":"Waiting for application resource measurements"}
PREDICT_EVENT=threading.Event()
PENDING=None


def call(url,payload=None,timeout=45):
    req=Request(url,data=None if payload is None else json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=timeout) as response:return json.load(response)


def read(path):return json.loads(path.read_text(encoding="utf-8"))


def capacity():
    path=RESULTS/"capacity_benchmark.json"
    return read(path) if path.exists() else {"validated_rps":None,"status":"Benchmark not yet completed"}


def collect():
    global RESOURCE_STATE,PENDING
    since=-1;boot=None
    while True:
        try:
            incoming=call(APP+f"/telemetry?since={since}",timeout=3)
            if boot is not None and incoming["boot_id"]!=boot:
                with LOCK:
                    HISTORY.clear();FORECASTS.clear();PENDING=None
                    STATUS['model_ready']=False
                since=incoming["started_at"]-1
                boot=incoming["boot_id"]
                continue
            boot=incoming["boot_id"]
            points=incoming["points"]
            with LOCK:
                RESOURCE_STATE=dict(incoming.get("resources",{"available":False,"error":"No resource instrumentation"}))
                tasks=incoming.get("cpu_tasks",0)
                RESOURCE_STATE["cpu_seconds_per_request"]=incoming.get("cpu_work_seconds",0)/tasks if tasks else None
                STATUS.update(connected=True,error=None,received_total=incoming["received_total"],
                              success_total=incoming["success_total"],failed_total=incoming["failed_total"],boot_id=boot,
                              clock_anchor=incoming.get("clock_anchor"))
                for point in points:
                    if not HISTORY or point["timestamp"]>HISTORY[-1]["timestamp"]:HISTORY.append(point)
            if points:
                since=points[-1]["timestamp"]
                with LOCK:history=list(HISTORY)[-12:]
                if len(history)==12:
                    with LOCK:PENDING=(history,boot,incoming.get('clock_anchor'))
                    PREDICT_EVENT.set()
        except Exception as exc:
            with LOCK:STATUS.update(connected=False,error=str(exc))
        time.sleep(.25)


def predict_pending():
    """One latest-only worker; slow ML cannot block resource telemetry."""
    global PENDING
    while True:
        PREDICT_EVENT.wait()
        with LOCK:
            job=PENDING;PENDING=None;PREDICT_EVENT.clear()
        if job is None:continue
        history,boot,anchor=job
        try:
            prediction=call(ML+'/predict',{'history':history})
            issued=anchor['unix']+time.monotonic()-anchor['monotonic'] if anchor else time.time()
            with LOCK:
                if STATUS.get('boot_id')!=boot:continue
                STATUS.update(model_ready=prediction['ready'],inference_error=None)
                if prediction['ready']:
                    if issued<prediction['target_timestamp']:
                        prediction.update(issued_at_wall=time.time(),issued_at_app_clock=issued,issued_at_monotonic=time.monotonic())
                        FORECASTS[prediction['target_timestamp']]=prediction
                        for t in [k for k in FORECASTS if k<history[-1]['timestamp']-600]:del FORECASTS[t]
                    else:STATUS['late_forecasts']+=1
        except Exception as exc:
            with LOCK:STATUS['inference_error']=str(exc)


def state(selected_model=None):
    with LOCK:
        points=list(HISTORY)[-180:];forecasts=dict(FORECASTS);status=dict(STATUS);resources=dict(RESOURCE_STATE)
    latest=forecasts[max(forecasts)] if forecasts else None
    graph=[]
    for point in points:
        row=dict(point);pred=forecasts.get(point["timestamp"])
        row["lstm"]=pred["lstm"][0] if pred else None
        row["random_forest"]=pred["random_forest"][0] if pred else None
        graph.append(row)
    if latest and (not points or latest["target_timestamp"]>points[-1]["timestamp"]):
        graph.append(dict(timestamp=latest["target_timestamp"],rps=None,lstm=latest["lstm"][0],random_forest=latest["random_forest"][0]))
    measured=points[-1] if points else None
    benchmark=capacity()
    profile_path=RESULTS/"resource_scaling_benchmark.json"
    profiles=read(profile_path) if profile_path.exists() else None
    actual_cpu=resources.get('cpu_limit_cores')
    if actual_cpu and profiles:
        matched=[p for p in profiles['profiles'] if p['passed'] and abs(p['cpu_limit_cores']-actual_cpu)<.01]
        if matched:
            benchmark=dict(benchmark,validated_rps=max(p['validated_rps'] for p in matched),cpu_limit=actual_cpu,
                           source='Executed same-application load test at the currently measured CPU quota')
        elif abs(benchmark.get('cpu_limit',.75)-actual_cpu)>.01:
            benchmark=dict(benchmark,validated_rps=None,status='Current CPU configuration has not been benchmarked')
    ceiling=benchmark.get("validated_rps")
    workload_kind=resources.get('workload_kind','cpu')
    if workload_kind in ('memory','network'):
        benchmark=dict(benchmark,validated_rps=None,status='CPU-task RPS benchmark does not apply to this workload type')
        ceiling=None
    default=selected_model if selected_model in ("lstm","random_forest") else latest["default_model"] if latest else "lstm"
    estimated=max(latest[default]) if latest else None
    current=measured["rps"] if measured else 0
    demand=max(current,estimated or 0)
    anchor=status.get("clock_anchor")
    source_now=anchor["unix"]+time.monotonic()-anchor["monotonic"] if anchor else time.time()
    fresh=bool(points and source_now-points[-1]["timestamp"]<4)
    level="offline" if not fresh else "unconfigured" if not ceiling else "critical" if demand>ceiling else "warning" if demand>ceiling*.85 else "normal"
    if not ceiling:detail="Calibrating the application's sustainable request rate."
    elif level=="critical":detail=f"Demand is {demand:.1f} RPS versus {ceiling:.1f} validated RPS. Validate at least {demand/.85:.1f} RPS to keep 15% headroom (+{max(0,demand/.85-ceiling):.1f} RPS). If this instance cannot meet that benchmark, add an application replica with additional CPU capacity and retest."
    elif level=="warning":detail="Demand is approaching the validated request-rate limit. Prepare additional application capacity."
    else:detail="Current and forecast demand fit inside the validated request-rate capacity with headroom."
    if not fresh:detail="Live application measurements are unavailable or stale. Capacity cannot be assessed."
    from .scaling import recommend
    if not fresh:resources={"available":False,"error":"Application telemetry is stale"}
    plan=recommend(demand,ceiling,resources,resources.get("cpu_seconds_per_request"),profiles)
    titles={"normal":"Headroom available","warning":"Capacity is getting tight","critical":"More application capacity needed","unconfigured":"Capacity benchmark pending","offline":"Waiting for live application telemetry"}
    if fresh and plan['primary'] in ('cpu','memory','network'):
        if level=='normal':level='warning'
        titles[level]='Scale application '+{'cpu':'CPU','memory':'memory','network':'bandwidth'}[plan['primary']]
        detail=plan['summary']
    elif fresh and level in ('warning','critical'):detail+=' '+plan['summary']
    if fresh and workload_kind in ('memory','network') and plan['primary']=='none':
        titles[level]='No resource increase currently indicated'
        detail=plan['summary']
    return dict(mode="live_http",status=status,points=graph,current=measured,forecast=latest,capacity=benchmark,decision_model=default,resources=resources,resource_plan=plan,
                forecast_scope='Models trained on CPU-task traffic. Memory/network workloads are out-of-distribution tests; forecasts are experimental, resource pressure is directly measured.' if workload_kind in ('memory','network') else 'CPU-task request-rate forecasting; resource actions follow measured counters and a disclosed policy.',
                decision=dict(level=level,title=titles[level],
                              detail=detail,current_overload=bool(ceiling and current>ceiling),forecast_rps=estimated,
                              required_extra_rps=max(0,demand/.85-ceiling) if ceiling else None),
                source="Live HTTP /work requests actually received by the Docker application. No future load schedule is supplied.")


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,status=200,kind="application/json"):
        body=data.encode() if isinstance(data,str) else json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store");self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        path=self.path.split("?")[0]
        try:
            if path in ("/health","/api/health"):return self.reply({"status":"ok","role":ROLE,"mode":"live_http"})
            if path=="/metrics":return self.reply(f'live_service_up{{service="{ROLE}"}} 1\n',kind="text/plain; version=0.0.4")
            if ROLE=="backend":
                if path=="/api/state":
                    from urllib.parse import parse_qs,urlsplit
                    return self.reply(state(parse_qs(urlsplit(self.path).query).get("model",[None])[0]))
                if path=="/api/capacity":return self.reply(capacity())
                if path=="/api/metrics":return self.reply(read(RESULTS/"metrics.json") if (RESULTS/"metrics.json").exists() else {"ready":False})
            return self.reply({"error":"Unknown endpoint"},404)
        except Exception as exc:return self.reply({"error":str(exc)},503)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=3000);args=p.parse_args()
    threading.Thread(target=collect,daemon=True).start()
    threading.Thread(target=predict_pending,daemon=True).start()
    print(f'Live collection and decision API listening on :{args.port}',flush=True)
    ThreadingHTTPServer(('0.0.0.0',args.port),Handler).serve_forever()
