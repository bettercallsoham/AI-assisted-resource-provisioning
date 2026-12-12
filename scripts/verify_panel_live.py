"""Check that real resource telemetry remains fresh while model work is paused."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import time
from urllib.request import build_opener,ProxyHandler

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--docker',required=True);args=p.parse_args()
    folder=ROOT/'ml-service/results'/datetime.now().strftime('ui_panel_%Y%m%d_%H%M%S');folder.mkdir(exist_ok=False)
    http=build_opener(ProxyHandler({}))
    def get():
        with http.open('http://127.0.0.1:5180/api/state',timeout=6) as r:return json.load(r)
    def docker(*command):return subprocess.run([args.docker,'compose',*command],cwd=ROOT,capture_output=True,text=True,check=True)
    samples=[]
    with (folder/'load.log').open('w') as log:
        child=subprocess.Popen([args.docker,'compose','run','--rm','--no-deps','loadgen','--rps','4','--duration','20','--seed','95117'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        paused=False
        try:
            time.sleep(3)
            docker('pause','ml-service');paused=True
            for _ in range(16):
                s=get();samples.append(dict(connected=s['status']['connected'],available=s['resources'].get('available',False),timestamp=s['current']['timestamp'],primary=s['resource_plan']['primary']))
                time.sleep(.4)
        finally:
            if paused:docker('unpause','ml-service')
            child.wait(timeout=40)
    assert all(s['connected'] and s['available'] for s in samples),samples
    assert len({s['timestamp'] for s in samples})>=5,'Telemetry did not advance while ML was paused'
    final=get();report=dict(status='passed',ml_pause_seconds_at_least=6.4,polls=len(samples),
                           all_samples_available=True,distinct_telemetry_intervals=len({s['timestamp'] for s in samples}),
                           models_resumed=True,live_requests_received=final['status']['received_total'],samples=samples)
    (folder/'verification.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='samples'},indent=2))


if __name__=='__main__':main()
