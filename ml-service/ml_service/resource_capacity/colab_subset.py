"""Clean 20 real Bitbrains files and form four complete-case five-VM groups."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from ml_service.preprocessing.bitbrains import process_vm,TRACE_ORIGIN_SECONDS


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();out=args.output
    if out.exists():raise FileExistsError('Use a fresh output directory to preserve prior processing')
    raw=[args.raw_dir/f'{i}.csv' for i in range(1,21)]
    if not all(f.is_file() for f in raw):raise FileNotFoundError('Need the original files 1.csv through 20.csv')
    out.mkdir(parents=True);clean=out/'cleaned_vms';clean.mkdir()
    frames=[];audit=[];hashes={}
    for f in raw:
        hashes[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        audit.append(process_vm(f,clean/f.name));frames.append(pd.read_csv(clean/f.name))
    origin=TRACE_ORIGIN_SECONDS;last=max(int(f.timestamp_seconds.max()) for f in frames)
    times=np.arange(origin,last+1,300,dtype=np.int64)
    groups=np.full((4,len(times),5),np.nan,dtype=float);counts=[]
    for g in range(4):
        members=[]
        for f in frames[g*5:g*5+5]:
            f=f.copy();f['network_kb_s']=f.network_received_kb_per_s+f.network_transmitted_kb_per_s
            f=f.rename(columns={'cpu_usage_mhz':'cpu_mhz','memory_usage_kb':'memory_kb'})
            f['observed_vms']=1
            members.append(f.set_index('timestamp_seconds')[['cpu_mhz','memory_kb','network_kb_s','cpu_capacity_provisioned_mhz','memory_capacity_provisioned_kb','observed_vms']])
        combined=pd.concat(members).groupby(level=0).sum()
        valid=combined[combined.observed_vms==5]
        positions=((valid.index.to_numpy()-origin)//300).astype(int)
        groups[g,positions]=valid[['cpu_mhz','memory_kb','network_kb_s','cpu_capacity_provisioned_mhz','memory_capacity_provisioned_kb']].to_numpy()
        counts.append(len(valid))
    np.savez_compressed(out/'groups.npz',values=groups,timestamps=times)
    manifest=dict(source='Unmodified raw Bitbrains fastStorage/2013-8 files 1.csv through 20.csv',
        file_count=20,selected_vm_ids=list(range(1,21)),selection_rule='Fixed numeric IDs 1..20; no demand-based or accuracy-based selection',
        group_rule='Consecutive fixed five-VM sums: 1..5, 6..10, 11..15, 16..20',groups=4,cohort_count=5,
        raw_rows=sum(a['raw_rows'] for a in audit),processed_rows_loaded=sum(len(f) for f in frames),
        origin_timestamp=int(times[0]),last_timestamp=int(times[-1]),interval_seconds=300,
        complete_group_timestamps=counts,missing_policy='No interpolation or zero fill; incomplete group bins remain NaN and training rejects noncontiguous histories/targets',
        real_measurements_only=True,synthetic_application_metrics_used=False,
        units={'cpu_mhz':'MHz','memory_kb':'KB','network_kb_s':'Combined RX+TX KB/s'},
        raw_sha256=hashes,per_vm_cleaning=audit)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ('per_vm_cleaning','raw_sha256')},indent=2))


if __name__=='__main__':main()
