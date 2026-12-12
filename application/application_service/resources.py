"""Read the application's own Linux cgroup v1/v2 and network counters.

No Docker socket, privileged container or host filesystem mount is required.
Unavailable counters stay unavailable, never zero-filled as measured values.
"""
from collections import deque
from pathlib import Path
import threading
import time

CGROUP=Path('/sys/fs/cgroup')


def pairs(path):
    return {parts[0]:int(parts[1]) for line in path.read_text().splitlines() if len(parts:=line.split())==2}


def raw_counters():
    if (CGROUP/'cpu.max').exists():
        version=2;cpu=pairs(CGROUP/'cpu.stat')
        quota,period=(CGROUP/'cpu.max').read_text().split()
        cpu_seconds=cpu['usage_usec']/1e6
        memory=int((CGROUP/'memory.current').read_text())
        limit=(CGROUP/'memory.max').read_text().strip()
        stat=pairs(CGROUP/'memory.stat');events=pairs(CGROUP/'memory.events')
    else:
        version=1;cpu=pairs(CGROUP/'cpu/cpu.stat')
        quota=(CGROUP/'cpu/cpu.cfs_quota_us').read_text().strip()
        period=(CGROUP/'cpu/cpu.cfs_period_us').read_text().strip()
        if int(quota)<0:quota='max'
        cpu_seconds=int((CGROUP/'cpuacct/cpuacct.usage').read_text())/1e9
        memory=int((CGROUP/'memory/memory.usage_in_bytes').read_text())
        limit=(CGROUP/'memory/memory.limit_in_bytes').read_text().strip()
        if int(limit)>2**60:limit='max'
        stat=pairs(CGROUP/'memory/memory.stat')
        events={'max':int((CGROUP/'memory/memory.failcnt').read_text())}
    net=dict(rx_bytes=0,tx_bytes=0,rx_errors=0,tx_errors=0,rx_dropped=0,tx_dropped=0)
    for line in Path('/proc/net/dev').read_text().splitlines()[2:]:
        interface,values=line.split(':');v=[int(x) for x in values.split()]
        if interface.strip()=='lo':continue
        for name,value in zip(net,[v[0],v[8],v[2],v[10],v[3],v[11]]):net[name]+=value
    return dict(monotonic=time.monotonic(),cpu_seconds=cpu_seconds,cgroup_version=version,
                cpu_limit_cores=int(quota)/int(period) if quota!='max' else None,
                periods=cpu.get('nr_periods',0),throttled_periods=cpu.get('nr_throttled',0),
                memory_bytes=memory,memory_working_bytes=max(0,memory-stat.get('inactive_file',0)),
                memory_limit_bytes=int(limit) if limit!='max' else None,memory_events=events,**net)


class ResourceMonitor:
    def __init__(self):
        self.samples=deque(maxlen=7);self.lock=threading.Lock()
        self.latest={'available':False,'error':'Waiting for Linux resource counters'}

    def sample(self):
        try:
            raw=raw_counters()
            with self.lock:
                self.samples.append(raw);first=self.samples[0];elapsed=raw['monotonic']-first['monotonic']
                if elapsed<.5:return
                cores=max(0,raw['cpu_seconds']-first['cpu_seconds'])/elapsed
                periods=max(0,raw['periods']-first['periods'])
                limit=raw['memory_limit_bytes'];cpu_limit=raw['cpu_limit_cores']
                self.latest=dict(available=True,sampled_monotonic=raw['monotonic'],window_seconds=elapsed,
                    cpu_limit_cores=cpu_limit,cpu_used_cores=cores,
                    cpu_utilization=cores/cpu_limit if cpu_limit else None,
                    cpu_throttled_fraction=max(0,raw['throttled_periods']-first['throttled_periods'])/periods if periods else 0,
                    memory_working_mib=raw['memory_working_bytes']/1048576,
                    memory_limit_mib=limit/1048576 if limit else None,
                    memory_utilization=raw['memory_working_bytes']/limit if limit else None,
                    memory_pressure_events=sum(max(0,raw['memory_events'].get(k,0)-first['memory_events'].get(k,0)) for k in ('high','max','oom','oom_kill')),
                    network_rx_mbps=max(0,raw['rx_bytes']-first['rx_bytes'])*8/elapsed/1e6,
                    network_tx_mbps=max(0,raw['tx_bytes']-first['tx_bytes'])*8/elapsed/1e6,
                    network_errors=sum(max(0,raw[k]-first[k]) for k in ('rx_errors','tx_errors','rx_dropped','tx_dropped')),
                    network_capacity_mbps=None,
                    cgroup_version=raw['cgroup_version'],source='Measured application cgroup and non-loopback /proc/net/dev; rolling six-second window')
        except (OSError,ValueError,KeyError) as exc:
            with self.lock:self.latest={'available':False,'error':str(exc)}

    def snapshot(self):
        with self.lock:
            result=dict(self.latest)
        if result.get('available') and time.monotonic()-result['sampled_monotonic']>4:
            return {'available':False,'error':'Resource counters are stale'}
        return result

    def run(self):
        while True:
            self.sample();time.sleep(1)
