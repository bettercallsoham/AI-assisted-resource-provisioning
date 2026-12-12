"""Independently audit a completed controlled resource run; add naive forecasts.

Read-only with respect to the original captured results and model artifacts.
"""
import argparse
import json
from pathlib import Path
from scripts.verify_resources import scores

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);args=p.parse_args()
    folder=args.run.resolve()
    if not folder.is_relative_to(ROOT/'ml-service/results'):raise ValueError('Run must be inside workspace results')
    result=json.loads((folder/'verification.json').read_text())
    if (folder/'audit.json').exists():raise ValueError('Rejected historical run cannot be accepted')
    assert result['status']=='passed' and len(result['cases'])==7
    report=[]
    for case in result['cases']:
        assert case['expected_fraction']>=.8
        raw=json.loads((folder/(case['name']+'.json')).read_text())
        observations={p['timestamp']:p['rps'] for s in raw['samples'] for p in s['points'] if p['rps'] is not None}
        valid=[]
        for pair in raw['pairs']:
            origin=pair['timestamp']-2
            if all(t in observations for t in range(origin-11,origin+1)):
                valid.append(dict(pair,last_value=observations[origin],moving_average=sum(observations[t] for t in range(origin-11,origin+1))/12))
        metrics={m:scores([v['actual'] for v in valid],[v[m] for v in valid]) for m in ('lstm','random_forest','last_value','moving_average')}
        report.append(dict(name=case['name'],expected=case['expected_bottleneck_by_controlled_intervention'],
                           observed=case['recommendation_sample_counts'],fraction=case['expected_fraction'],
                           clients_sent=case['client']['sent_requests'],clients_failed=case['client']['failed'],
                           p95_ms=case['client']['measured_client_p95_ms'],target=case['selected_upgrade_target'],
                           peak_memory_utilization=case['peak_memory_utilization'],
                           peak_egress_utilization=case['peak_egress_utilization'],
                           comparable_available_forecast_pairs=len(valid),forecast_metrics=metrics))
    output=folder/'evaluation_with_baselines.json'
    if output.exists():raise FileExistsError('Preserve the prior independent audit')
    output.write_text(json.dumps(dict(cases=report,scope='Only captured on-time available forecasts; short controlled workloads, not all-time accuracy or production recommendation accuracy'),indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
