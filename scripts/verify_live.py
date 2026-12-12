"""Execute an independent live Docker load and verify actuals, forecasts and SHAP."""
import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen,Request
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"ml-service/results/live_requests_v1"


def get(url):
    with urlopen(url,timeout=20) as r:return json.load(r)


def score(y,p):
    error=p-y;mse=float(np.mean(error**2));den=float(np.sum((y-y.mean())**2))
    return dict(mae=float(np.mean(np.abs(error))),mse=mse,rmse=math.sqrt(mse),r2=float(1-np.sum(error**2)/den) if den else None)


def main():
    global OUT
    OUT=ROOT/"ml-service/results"/datetime.now().strftime("live_verification_%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True,exist_ok=False)
    p=argparse.ArgumentParser();p.add_argument("--docker",required=True);p.add_argument("--duration",type=int,default=60);args=p.parse_args()
    base="http://127.0.0.1:5180"
    assert get(base+"/api/health")["mode"]=="live_http"
    assert (ROOT/"ml-service/models/live_requests_v1/metadata.json").exists()
    # Real endpoint executes CPU work; health/telemetry reads must not inflate it.
    before=get("http://127.0.0.1:9000/telemetry")["received_total"]
    get("http://127.0.0.1:9000/health");get("http://127.0.0.1:9000/telemetry")
    assert get("http://127.0.0.1:9000/telemetry")["received_total"]==before
    work=get("http://127.0.0.1:9000/work")
    assert work["status"]=="completed" and len(work["digest"])==64 and work["measured_ms"]>0
    assert get("http://127.0.0.1:9000/telemetry")["received_total"]==before+1
    ready=None
    for _ in range(45):
        ready=get(base+"/api/state")
        if ready["forecast"]:break
        time.sleep(1)
    if not ready["forecast"]:raise RuntimeError("Live predictor did not produce an on-time forecast")
    origin=ready["forecast"]["origin_timestamp"]
    history=[{k:p[k] for k in ("timestamp","rps","success_rps","error_rps","p95_ms")} for p in ready["points"] if p["rps"] is not None and p["timestamp"]<=origin][-12:]
    def predict(extra):
        req=Request("http://127.0.0.1:8001/predict",data=json.dumps({"history":history,**extra}).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=20) as response:return json.load(response)
    plain=predict({});fake_future=predict({"future_schedule":[999999]*100})
    assert np.allclose(plain["lstm"],fake_future["lstm"]) and np.allclose(plain["random_forest"],fake_future["random_forest"])
    ceiling=ready["capacity"]["validated_rps"]
    count_start=get("http://127.0.0.1:9000/telemetry")["received_total"]
    log=(OUT/"load.log").open("w",encoding="utf-8")
    child=subprocess.Popen([args.docker,"compose","run","--rm","--no-deps","loadgen","--profile","demo","--duration",str(args.duration),
                            "--peak",str(ceiling*1.35),"--seed","606"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    forecasts={};levels=[];states=[];checked_source=0;start=time.monotonic()
    while child.poll() is None or time.monotonic()-start<args.duration+5:
        state=get(base+"/api/state?model=lstm")
        if not state["status"]["connected"]:raise AssertionError(state["status"])
        current=state["current"]
        if current:
            raw=get(f"http://127.0.0.1:9000/telemetry?since={current['timestamp']-1}")
            measured=next(p for p in raw["points"] if p["timestamp"]==current["timestamp"])
            assert current["rps"]==measured["rps"]
            checked_source+=1
        forecast=state["forecast"]
        if forecast:
            assert forecast["issued_at_app_clock"]<forecast["target_timestamp"]
            assert forecast["target_timestamp"]==forecast["origin_timestamp"]+2
            shap=forecast["shap"]
            assert abs(shap["base_rps"]+sum(f["contribution_rps"] for f in shap["features"])-shap["prediction_rps"])<1e-7
            assert abs(shap["prediction_rps"]-forecast["random_forest"][0])<1e-7
            forecasts[forecast["target_timestamp"]]=forecast
        levels.append(state["decision"]["level"]);states.append(state)
        time.sleep(.5)
    child.wait(timeout=10);log.close()
    if child.returncode:raise RuntimeError("Live verification load generator failed")
    text=(OUT/"load.log").read_text(encoding="utf-8")
    client=json.loads(text[text.rfind("\n{")+1:])
    raw=get("http://127.0.0.1:9000/telemetry");lookup={p["timestamp"]:p for p in raw["points"]}
    pairs=[(t,p) for t,p in forecasts.items() if t in lookup]
    assert len(pairs)>=20,"Insufficient actual before-target forecasts"
    actual=np.asarray([lookup[t]["rps"] for t,_ in pairs],dtype=float)
    scores={name:score(actual,np.asarray([p[name][0] for _,p in pairs])) for name in ("lstm","random_forest")}
    assert "critical" in levels and "normal" in levels
    count_end=raw["received_total"]
    assert count_end-count_start>=.9*client["sent_requests"]
    report=dict(mode="live_http",real_cpu_work_endpoint_verified=True,monitoring_does_not_count_as_workload=True,
                measured_source_matches_dashboard_checks=checked_source,forecasts_verified_before_target=len(pairs),
                future_load_schedule_not_an_input=True,live_shap_additivity_verified=True,
                received_during_test=count_end-count_start,load_generator=client,live_evaluation=scores,
                capacity_states={s:levels.count(s) for s in set(levels)},validated_capacity_rps=ceiling,
                note="Controlled actual HTTP experiment; not production traffic accuracy evidence")
    (OUT/"live_verification.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    (OUT/"live_forecasts.json").write_text(json.dumps(list(forecasts.values()),indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)


if __name__=="__main__":main()
