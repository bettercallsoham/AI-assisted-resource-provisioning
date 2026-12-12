"""Execute unseen HTTP workloads and before/after resource interventions.

This is a controlled feasibility experiment, not independent production labels.
Existing model files and prior experiment results are never overwritten.
"""
import argparse
from collections import Counter
from datetime import datetime
import json
import math
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.request import build_opener,ProxyHandler

ROOT=Path(__file__).resolve().parents[1]
HTTP=build_opener(ProxyHandler({}))


def get(url):
    with HTTP.open(url,timeout=8) as r:return json.load(r)


def scores(actual,predicted):
    n=len(actual)
    if not n:return None
    mean=sum(actual)/n;errors=[p-a for p,a in zip(predicted,actual)]
    mse=sum(e*e for e in errors)/n;den=sum((a-mean)**2 for a in actual)
    return dict(n=n,mae=sum(abs(e) for e in errors)/n,mse=mse,rmse=math.sqrt(mse),r2=1-sum(e*e for e in errors)/den if den else None)


def main():
    p=argparse.ArgumentParser();p.add_argument('--docker',required=True);p.add_argument('--duration',type=int,default=25);args=p.parse_args()
    if args.duration<18:raise ValueError('At least 18 seconds are needed for the six-second resource window')
    run=ROOT/'ml-service/results'/('resource_unseen_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    run.mkdir(exist_ok=False)
    def docker(*command,env=None):
        return subprocess.run([args.docker,*command],cwd=ROOT,env=env,text=True,capture_output=True,check=True)
    def container():return docker('compose','ps','-q','application').stdout.strip()
    original=json.loads(docker('inspect',container()).stdout)[0]
    host=original['HostConfig'];original_env=dict(x.split('=',1) for x in original['Config']['Env'] if '=' in x)
    cpu=host['NanoCpus']/1e9;memory=host['Memory'];swap=host['MemorySwap'];egress=original_env.get('EGRESS_LIMIT_MBPS','2')
    if not cpu or not memory:raise RuntimeError('Finite baseline CPU and memory limits required')
    def configure(cpus=cpu,mem=memory,bandwidth=egress):
        env=os.environ.copy();env.update(APPLICATION_CPUS=str(cpus),APPLICATION_MEMORY=str(mem),APPLICATION_EGRESS_MBPS=str(bandwidth))
        docker('compose','up','-d','--no-build','--no-deps','application',env=env)
        for _ in range(45):
            try:
                s=get('http://127.0.0.1:3000/api/state')
                t=get('http://127.0.0.1:9000/telemetry')
                if s['status'].get('boot_id')==t['boot_id'] and s.get('resources',{}).get('available'):break
            except OSError:pass
            time.sleep(1)
        else:raise RuntimeError('Resource instrumentation did not become ready after reconfiguration')
        time.sleep(3)
    summaries=[]
    def execute(name,kind,rate,expected,**extra):
        seed=secrets.randbelow(1000000)+1000
        print(f'{name}: NEW real HTTP traffic, kind={kind}, seed={seed}, expected recommendation={expected}',flush=True)
        command=[args.docker,'compose','run','--rm','--no-deps','loadgen','--kind',kind,'--rps',str(rate),'--duration',str(args.duration),'--seed',str(seed)]
        for k,v in extra.items():command.extend(['--'+k.replace('_','-'),str(v)])
        samples=[];forecasts={};late_before=get('http://127.0.0.1:3000/api/state')['status']['late_forecasts']
        with (run/(name+'-client.log')).open('w',encoding='utf-8') as stream:
            child=subprocess.Popen(command,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,text=True)
            while child.poll() is None:
                s=get('http://127.0.0.1:3000/api/state');samples.append(s)
                f=s.get('forecast')
                if f:
                    assert f['issued_at_app_clock']<f['target_timestamp']
                    for key,model in [('shap','random_forest'),('lstm_shap','lstm')]:
                        e=f[key];assert abs(e['base_rps']+sum(x['contribution_rps'] for x in e['features'])-f[model][0])<1e-4
                    forecasts[f['target_timestamp']]=f
                time.sleep(.7)
        if child.returncode:raise RuntimeError((run/(name+'-client.log')).read_text()[-1500:])
        text=(run/(name+'-client.log')).read_text();client=json.loads(text[text.rfind('\n{')+1:])
        first=client['started_at_unix']+7;last=client['load_stopped_at_unix']
        eligible=[s for s in samples if s.get('current') and first<=s['current']['timestamp']<=last and s['resources'].get('available')]
        counts=Counter(s['resource_plan']['primary'] for s in eligible)
        if not eligible:raise RuntimeError('No steady-window samples captured')
        time.sleep(2)
        final=get('http://127.0.0.1:3000/api/state');actual={q['timestamp']:q['rps'] for q in final['points'] if q['rps'] is not None}
        pairs=[dict(timestamp=t,actual=actual[t],lstm=f['lstm'][0],random_forest=f['random_forest'][0]) for t,f in forecasts.items() if first<=t<=last and t in actual]
        actions=[s['resource_plan']['actions'] for s in eligible if s['resource_plan']['primary']==expected]
        # Provision for the highest observed recommendation during the test,
        # not the last (possibly quieter) window before the generator stops.
        targets=[a['target'] for group in actions for a in group if a['resource']==expected and a['target'] is not None]
        target=max(targets) if targets else None
        summary=dict(name=name,workload_kind=kind,new_seed_not_used_for_training=seed,expected_bottleneck_by_controlled_intervention=expected,
            recommendation_sample_counts=dict(counts),steady_samples=len(eligible),expected_observed=counts.get(expected,0)>0,
            expected_fraction=counts.get(expected,0)/len(eligible),
            selected_upgrade_target=target,client=client,
            forecast_metrics_on_available_on_time_pairs={m:scores([x['actual'] for x in pairs],[x[m] for x in pairs]) for m in ('lstm','random_forest')},
            on_time_pairs=len(pairs),late_forecasts_during_case=final['status']['late_forecasts']-late_before,
            peak_memory_utilization=max(s['resources']['memory_utilization'] or 0 for s in eligible),
            peak_cpu_utilization=max(s['resources']['cpu_utilization'] or 0 for s in eligible),
            peak_egress_utilization=max(s['resources'].get('network_egress_utilization',0) for s in eligible))
        (run/(name+'.json')).write_text(json.dumps(dict(summary=summary,samples=samples,pairs=pairs),indent=2))
        summaries.append(summary);(run/'progress.json').write_text(json.dumps(summaries,indent=2))
        print(json.dumps({k:summary[k] for k in ('expected_observed','recommendation_sample_counts','selected_upgrade_target','on_time_pairs')}),flush=True)
        if summary['expected_fraction']<.8:raise AssertionError(f'{name}: expected {expected} in at least 80% of steady samples, measured {dict(counts)}; see saved real samples')
        return target
    try:
        configure()
        execute('quiet-control','cpu',3,'none')
        target=execute('cpu-before','cpu',18,'cpu')
        configure(cpus=target)
        execute('cpu-after','cpu',18,'none')
        configure()
        target=execute('memory-before','memory',2,'memory',memory_mib=200)
        configure(mem=int(target*1048576))
        execute('memory-after','memory',2,'none',memory_mib=200)
        configure()
        target=execute('network-before','network',3,'network',payload_kib=256)
        configure(bandwidth=target)
        execute('network-after','network',3,'none',payload_kib=256)
        result=dict(status='passed',cases=summaries,scope='New controlled HTTP traffic with fixed saved models; no future schedule input, no retraining or test-based tuning',
                    limitations='Seven short controlled cases, not independent production classification ground truth. Repeated sampled states are correlated. Memory/network are outside the CPU-task training distribution. Resource decisions are a disclosed policy, not a trained resource classifier.')
        (run/'verification.json').write_text(json.dumps(result,indent=2))
    finally:
        configure()
        # Compose may use its default memory-swap setting. Restore the exact original limit.
        if swap>0:docker('update','--memory-swap',str(swap),container())
        print(f'Restored baseline: CPU={cpu}, memory={memory}, application egress={egress} Mbps',flush=True)
    print(f'Actual results saved to {run}',flush=True)


if __name__=='__main__':main()
