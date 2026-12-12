"""Evidence-based resource policy, separate from learned RPS predictions.

Targets and headroom are explicit policy estimates, not learned resource labels.
Only measured configuration tests are called validated.
"""
import math


def recommend(demand,ceiling,resources,cpu_seconds_per_request,profiles=None):
    if not resources.get('available'):
        return dict(primary='unknown',summary='Resource telemetry unavailable; cannot identify what to scale.',actions=[],source='Unavailable')
    r=resources;profiles=(profiles or {}).get('profiles',[])
    cpu=r.get('cpu_limit_cores');util=r.get('cpu_utilization')
    throttle=r.get('cpu_throttled_fraction',0);memory=r.get('memory_utilization')
    risk=bool(ceiling and demand>ceiling*.85)
    kind=r.get('workload_kind','cpu')
    same=[p for p in profiles if cpu is not None and abs(p['cpu_limit_cores']-cpu)<.01]
    known_cpu_bound=any(p.get('mean_cpu_utilization',0)>=.8 and p.get('mean_throttled_fraction',0)>.1 for p in same)
    cpu_pressure=util is not None and (util>=.85 or throttle>=.25)
    # Current pressure or a same-workload measured saturation profile backs this attribution.
    cpu_scale=kind in ('cpu','idle') and risk and (cpu_pressure or known_cpu_bound)
    actions=[];required=demand/.85
    target=cpu;selected=None;estimated=False
    if cpu_scale and cpu:
        eligible=[p for p in profiles if p.get('passed') and p['cpu_limit_cores']>cpu and p['validated_rps']>=required]
        if eligible:
            selected=min(eligible,key=lambda p:p['cpu_limit_cores']);target=selected['cpu_limit_cores']
        else:
            target=max(cpu+.25,math.ceil(required*cpu_seconds_per_request/.70*4)/4) if cpu_seconds_per_request else cpu+.25
            estimated=True
    cpu_action=f'Increase application CPU from {cpu:g} to {target:g} vCPU' if cpu_scale and cpu else 'Keep current CPU allocation'
    cpu_detail=f"Measured CPU use {util*100:.0f}% of quota; throttled in {throttle*100:.0f}% of scheduling periods." if util is not None else 'CPU quota is unlimited or unavailable.'
    if selected:cpu_detail+=f" This configuration passed a real {selected['validated_rps']:g}-RPS load test. Test conditions apply; no automatic change is made."
    elif cpu_scale:cpu_detail+=' Target is a policy estimate from measured CPU time per completed request and 70% CPU utilization; validate it before deployment.'
    actions.append(dict(resource='cpu',label='Application CPU',scale=cpu_scale,action=cpu_action,detail=cpu_detail,
                        current=cpu,target=target,unit='vCPU',evidence='measured load test' if selected else 'measured telemetry; derived target' if estimated else 'measured telemetry',
                        validated_rps=selected['validated_rps'] if selected else None))
    mem_scale=bool(memory is not None and (memory>=.85 or r.get('memory_pressure_events',0)>0))
    mem_current=r.get('memory_limit_mib');mem_target=mem_current
    if mem_scale and mem_current:mem_target=max(mem_current+64,math.ceil(r['memory_working_mib']/.70/64)*64)
    actions.append(dict(resource='memory',label='Application memory',scale=mem_scale,
        action=f'Increase memory limit from {mem_current:g} to {mem_target:g} MiB' if mem_scale and mem_current else 'Keep current memory allocation',
        detail=f"Measured working set {r['memory_working_mib']:.1f} MiB"+(f" / {mem_current:g} MiB; {r.get('memory_pressure_events',0)} pressure events in the sample window." if mem_current else '; no finite container limit.')+(' Target is a headroom policy estimate; load-test and inspect for leaks.' if mem_scale else ' No measured memory pressure calls for an increase.'),
        current=mem_current,target=mem_target,unit='MiB',evidence='measured telemetry; derived target' if mem_scale else 'measured telemetry'))
    net_errors=r.get('network_errors',0);bandwidth=r.get('network_capacity_mbps')
    offered=r.get('network_offered_mbps',0);egress_util=r.get('network_egress_utilization',0)
    net_scale=bool(bandwidth and kind=='network' and offered>bandwidth*.85 and egress_util>=.80)
    net_target=max(bandwidth*2,math.ceil(offered/.70)) if net_scale else bandwidth
    if bandwidth:
        net_detail=f"Payload throughput {r.get('network_payload_mbps',0):.2f} / {bandwidth:g} Mbps enforced application allowance; requested payload traffic {offered:.2f} Mbps. "
        net_detail+='Target is derived for 30% bandwidth headroom; it is not a measured physical NIC limit or a guaranteed throughput.' if net_scale else 'No sustained payload-bandwidth pressure calls for an increase. Physical NIC capacity is not calibrated.'
    else:
        net_detail=f"Measured RX {r['network_rx_mbps']:.3f} / TX {r['network_tx_mbps']:.3f} Mbps; {net_errors} interface errors/drops. Link capacity is not calibrated, so bandwidth headroom and a target upgrade cannot be certified."
    actions.append(dict(resource='network',label='Application network',scale=net_scale,
        action=f'Increase application egress allowance from {bandwidth:g} to {net_target:g} Mbps' if net_scale else 'Investigate network drops/errors' if net_errors else 'Keep current bandwidth allocation' if bandwidth else 'No bandwidth increase justified',
        detail=net_detail,current=bandwidth,target=net_target,unit='Mbps',evidence='enforced payload bandwidth; derived target' if net_scale else 'measured payload transfer' if bandwidth else 'measured traffic; bandwidth capacity unknown'))
    primary='memory' if mem_scale else 'network' if net_scale else 'cpu' if cpu_scale else 'unknown' if risk else 'none'
    summary=next((a['action']+'. '+a['detail'] for a in actions if a['resource']==primary),
                 'Traffic capacity is at risk, but no CPU or memory bottleneck is established. Inspect application concurrency and network before choosing a resource.' if risk else 'Current measured CPU, memory and application egress do not require an increase.' if bandwidth else 'Current CPU and memory measurements do not justify an increase. Network bandwidth capacity is not calibrated.')
    return dict(primary=primary,summary=summary,actions=actions,required_capacity_rps=required,workload_kind=kind,
                cpu_seconds_per_request=cpu_seconds_per_request,source='Measured counters + declared resource policy + optional executed configuration tests',
                automatic_scaling=False)
