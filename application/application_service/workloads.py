"""Real bounded RAM and bandwidth workloads, never fabricated utilization.

The network limit is an application egress allowance enforced on actual bytes,
not a claim about the host NIC. Memory is an expiring, genuinely allocated cache.
"""
from collections import deque
import os
import threading
import time
from .resources import raw_counters

EGRESS_MBPS=float(os.environ.get('EGRESS_LIMIT_MBPS','2'))
if not .1<=EGRESS_MBPS<=1000:raise ValueError('EGRESS_LIMIT_MBPS must be between 0.1 and 1000')
LOCK=threading.Lock()
MEMORY_LOCK=threading.Lock()
CACHE=None
CACHE_EXPIRES=0.
NEXT_SEND=0.
ACTIVITY=deque()
SENT=deque()


def record(kind,payload_bytes=0):
    with LOCK:
        now=time.monotonic();ACTIVITY.append((now,kind,payload_bytes))
        while ACTIVITY and ACTIVITY[0][0]<now-12:ACTIVITY.popleft()


def memory_work(mib):
    global CACHE,CACHE_EXPIRES
    # Keep at least 20% of the actual container limit for Python and monitoring.
    limit=raw_counters()['memory_limit_bytes']
    maximum=min(256,int(limit/1048576*.80)) if limit else 256
    if not 1<=mib<=maximum:raise ValueError(f'Memory working set must be 1 through {maximum} MiB')
    with MEMORY_LOCK:
        if CACHE is None or len(CACHE)!=mib*1048576:
            CACHE=None
            CACHE=bytearray(mib*1048576) # real zero-initialized resident pages
        CACHE_EXPIRES=time.monotonic()+8
        return len(CACHE)


def expire_memory():
    global CACHE
    while True:
        with MEMORY_LOCK:
            if CACHE is not None and time.monotonic()>CACHE_EXPIRES:CACHE=None
        time.sleep(.5)


def network_work(handler,size):
    global NEXT_SEND
    handler.send_response(200);handler.send_header('Content-Type','application/octet-stream')
    handler.send_header('Content-Length',str(size));handler.end_headers()
    remaining=size
    while remaining:
        amount=min(16384,remaining)
        with LOCK:
            now=time.monotonic();scheduled=max(now,NEXT_SEND)
            NEXT_SEND=scheduled+amount*8/(EGRESS_MBPS*1e6)
        time.sleep(max(0,scheduled-time.monotonic()))
        handler.wfile.write(bytes(amount));handler.wfile.flush()
        with LOCK:SENT.append((time.monotonic(),amount))
        remaining-=amount


def snapshot():
    with LOCK:
        now=time.monotonic()
        recent=[x for x in ACTIVITY if x[0]>=now-6]
        while SENT and SENT[0][0]<now-6:SENT.popleft()
        counts={k:sum(x[1]==k for x in recent) for k in ('cpu','memory','network')}
        kind=max(counts,key=counts.get) if any(counts.values()) else 'idle'
        network=[x for x in recent if x[1]=='network']
        requested=sum(x[2] for x in network)*8/6/1e6
        actual=sum(x[1] for x in SENT)*8/6/1e6
    return dict(workload_kind=kind,workload_counts=counts,network_capacity_mbps=EGRESS_MBPS,
                network_capacity_scope='Configured, actually enforced application payload egress allowance; not physical NIC capacity',
                network_payload_mbps=actual,network_offered_mbps=requested,
                network_mean_payload_bytes=sum(x[2] for x in network)/len(network) if network else 0,
                network_egress_utilization=actual/EGRESS_MBPS,
                memory_workload_scope='Real expiring in-process cache; bounded to 80% of the container memory limit')
