"""Execute real CPU-configuration experiments; restore the original quota even on failure."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import time
from urllib.request import build_opener,ProxyHandler

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'ml-service/results/live_requests_v1'
HTTP=build_opener(ProxyHandler({}))


def telemetry():
    with HTTP.open('http://127.0.0.1:9000/telemetry',timeout=4) as r:return json.load(r)


def main():
    p=argparse.ArgumentParser();p.add_argument('--docker',required=True);args=p.parse_args()
    target=OUT/'resource_scaling_benchmark.json'
    if target.exists():raise FileExistsError('Preserve completed calibration; use a new artifact version')
    def docker(*command):
        return subprocess.run([args.docker,*command],cwd=ROOT,capture_output=True,text=True,check=True)
    container=docker('compose','ps','-q','application').stdout.strip()
    original=json.loads(docker('inspect',container).stdout)[0]['HostConfig']['NanoCpus']/1e9
    if not original:raise RuntimeError('A finite initial application CPU quota is required')
    runs=[];profiles=[]
    try:
        for name,cpu,rate in [('baseline-12',original,12),('baseline-18',original,18),('cpu-1.5-18',1.5,18),('cpu-1.5-26',1.5,26),('baseline-18-repeat',original,18)]:
            docker('update','--cpus',str(cpu),container)
            time.sleep(7) # reset the six-second measurement window after a quota change
            before=telemetry();samples=[]
            command=[args.docker,'compose','run','--rm','--no-deps','loadgen','--rps',str(rate),'--duration','20']
            print(f'{name}: CPU={cpu:g}, offered={rate} RPS, 20 real seconds',flush=True)
            log=OUT/f'resource-{name}-raw.log'
            with log.open('w',encoding='utf-8') as stream:
                process=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,text=True)
                while process.poll() is None:
                    sample=telemetry();samples.append(sample);time.sleep(.6)
            text=log.read_text(encoding='utf-8');(OUT/f'resource-{name}-client.log').write_text(text,encoding='utf-8')
            if process.returncode:raise RuntimeError(text[-2000:])
            start=text.rfind('\n{');client=json.loads(text[start+1:])
            # Keep only telemetry sampled after the resource window is fully under test load.
            first=client['started_at_unix']+7;last=client['load_stopped_at_unix']
            measured=[s['resources'] for s in samples if s['resources'].get('available') and first<=s['closed_until']<=last]
            if len(measured)<5:raise RuntimeError('Insufficient measured resource samples')
            final=telemetry()
            cpu_cost=(final['cpu_work_seconds']-before['cpu_work_seconds'])/max(1,final['cpu_tasks']-before['cpu_tasks'])
            error=client['failed']/max(1,client['sent_requests'])
            passed=error<=.01 and client['measured_client_p95_ms']<=500 and client['sent_requests']>=rate*20*.9
            profile=dict(name=name,cpu_limit_cores=cpu,offered_rps=rate,validated_rps=rate if passed else None,passed=passed,
                mean_cpu_utilization=statistics.mean(s['cpu_utilization'] for s in measured),
                mean_throttled_fraction=statistics.mean(s['cpu_throttled_fraction'] for s in measured),
                max_memory_working_mib=max(s['memory_working_mib'] for s in measured),memory_limit_mib=measured[-1]['memory_limit_mib'],
                max_network_rx_mbps=max(s['network_rx_mbps'] for s in measured),max_network_tx_mbps=max(s['network_tx_mbps'] for s in measured),
                measured_cpu_seconds_per_request=cpu_cost,error_fraction=error,client_p95_ms=client['measured_client_p95_ms'],client=client)
            profiles.append(profile);runs.append(dict(name=name,telemetry=samples))
            print(json.dumps({k:profile[k] for k in ['passed','mean_cpu_utilization','mean_throttled_fraction','error_fraction','client_p95_ms','measured_cpu_seconds_per_request']}),flush=True)
            (OUT/'resource_scaling_progress.json').write_text(json.dumps(dict(profiles=profiles),indent=2),encoding='utf-8')
        result=dict(source='Actually executed Docker CPU quota intervention; same HTTP application and four workers',
                    cpu_quota_restored=original,profiles=profiles,slo=dict(max_error_fraction=.01,p95_ms=500,min_delivery_fraction=.9),
                    note='20-second laboratory trials, not guaranteed production capacity. No memory or link-bandwidth intervention was run.')
        target.write_text(json.dumps(result,indent=2),encoding='utf-8')
        (OUT/'resource_scaling_samples.json').write_text(json.dumps(runs,indent=2),encoding='utf-8')
    finally:
        docker('update','--cpus',str(original),container)
        print(f'Restored application CPU quota to {original:g}',flush=True)


if __name__=='__main__':main()
