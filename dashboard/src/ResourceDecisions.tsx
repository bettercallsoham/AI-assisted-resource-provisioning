import { memo } from 'react';
export type Resources={available:boolean;cpu_limit_cores:number|null;cpu_utilization:number|null;cpu_throttled_fraction:number;memory_working_mib:number;memory_limit_mib:number|null;network_rx_mbps:number;network_tx_mbps:number;workload_kind?:string;network_capacity_mbps?:number;network_payload_mbps?:number};
export type ResourceAction={resource:string;label:string;scale:boolean;action:string;detail:string;current:number|null;target:number|null;unit:string;evidence:string;validated_rps?:number|null};
export type ResourcePlan={primary:string;summary:string;actions:ResourceAction[];automatic_scaling:boolean};
type Props={resources?:Resources;plan?:ResourcePlan;stale:boolean;lastConfirmed?:number};
const format=(v:unknown,d=1)=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('en-GB',{maximumFractionDigits:d}):'—';
function ResourceDecisions({resources:r,plan,stale,lastConfirmed}:Props){
 const ready=!!r?.available;
 return <section className={`resource-decisions ${stale?'resource-stale':''}`} aria-labelledby="resource-title" aria-busy={!ready}>
  <div className="section-heading"><div><p className="demo-eyebrow">Resource decision</p><h2 id="resource-title">What needs to scale?</h2><p>Measured CPU pressure, RAM working set and enforced application bandwidth guide the resource recommendation.</p></div><span className="inventory-badge">Recommendations only</span></div>
  <p className="resource-status" role="status">{stale?(lastConfirmed?`Measurements temporarily unavailable. Showing last confirmed values from ${new Date(lastConfirmed).toLocaleTimeString()}; current recommendations cannot be confirmed.`:'Waiting for the first resource measurement.'):'Live measurements · values update in place'}</p>
  <div className="resource-readings"><span>CPU <strong>{format(r?.cpu_utilization==null?null:r.cpu_utilization*100)}%</strong> of {format(r?.cpu_limit_cores)} vCPU quota</span><span>Memory <strong>{format(r?.memory_working_mib)} MiB</strong> / {format(r?.memory_limit_mib,0)} MiB</span><span>Network RX / TX <strong>{format(r?.network_rx_mbps,3)} / {format(r?.network_tx_mbps,3)} Mbps</strong></span></div>
  <div className="resource-action-grid">{['cpu','memory','network'].map(key=>{const a=plan?.actions?.find(x=>x.resource===key);return <article key={key} className={`resource-action ${a?.scale?'needs-scaling':''}`}><div className="resource-action-label"><span>{a?.label??{cpu:'Application CPU',memory:'Application memory',network:'Application network'}[key]}</span><span className={!stale&&a?.scale?'action-required':''}>{stale?'Last confirmed':a?.scale?'Increase':'Monitor'}</span></div><h3>{a?.action??'Waiting for measurements'}</h3><p>{a?.detail??'Resource measurements will appear here when available.'}</p><small>{a?.evidence??'No confirmed measurement yet'}</small></article>})}</div>
  <p className="allocation-note">Resource targets follow a measured-pressure policy. SHAP explains request forecasts, not causal hardware bottlenecks. No changes are applied automatically.</p>
  <p className="allocation-note">Application payload egress: {format(r?.network_payload_mbps,2)} / {format(r?.network_capacity_mbps)} Mbps configured allowance. This is enforced on real transfers; physical network-card capacity is not measured.</p>
 </section>;
}
export default memo(ResourceDecisions,(a,b)=>a.stale===b.stale&&(!a.stale||a.lastConfirmed===b.lastConfirmed)&&JSON.stringify(a.resources)===JSON.stringify(b.resources)&&JSON.stringify(a.plan)===JSON.stringify(b.plan));
