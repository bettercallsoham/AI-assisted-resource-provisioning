import { useEffect, useState } from "react";
import "./live.css";
import ResourceDecisions from "./ResourceDecisions";
import type { Resources, ResourceAction } from "./ResourceDecisions";
import { retainResourceSnapshot } from "./resourceSnapshot";
import { CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

type Score={mae:number;mse:number;rmse:number;r2:number|null};
type Point={timestamp:number;rps:number|null;success_rps?:number;error_rps?:number;p95_ms?:number;lstm:number|null;random_forest:number|null};
type Explanation={base_rps:number;prediction_rps:number;additivity_error:number;features:{name:string;value:number;contribution_rps:number}[];method:string};
type Prediction={target_timestamp:number;issued_at_wall:number;lstm:number[];random_forest:number[];
  shap:Explanation;lstm_shap:Explanation};
type Live={resource_stale?:boolean;resource_last_confirmed?:number;mode:string;forecast_scope?:string;status:{connected:boolean;model_ready:boolean;error:string|null;received_total:number;success_total:number;failed_total:number;late_forecasts:number};
  points:Point[];current:Point|null;forecast:Prediction|null;capacity:{validated_rps:number|null;status:string};
  resources?:Resources;resource_plan?:{primary:string;summary:string;actions:ResourceAction[];automatic_scaling:boolean};
  decision:{level:string;title:string;detail:string;current_overload:boolean;forecast_rps:number|null;required_extra_rps:number|null}};
type Metrics={ready?:boolean;scope:string;examples:Record<string,number>;test:Record<string,Record<string,Score>>};
const n=(v:number|null|undefined,d=1)=>v===null?"Unlimited":typeof v!=="number"||!Number.isFinite(v)?"?":v.toLocaleString("en-GB",{maximumFractionDigits:d});
const clock=(v:number)=>new Date(v*1000).toLocaleTimeString("en-GB",{hour12:false});
const names:Record<string,string>={lstm:"LSTM",random_forest:"Random Forest",last_value:"Last value",moving_average:"Moving average",linear_trend:"Linear trend"};

export default function LiveRequests(){
  const [live,setLive]=useState<Live|null>(null),[metrics,setMetrics]=useState<Metrics|null>(null),[error,setError]=useState("");
  const [model,setModel]=useState<"lstm"|"random_forest">("lstm");
  useEffect(()=>{
    let stopped=false;let timer:number;let controller:AbortController;
    async function poll(){
      controller=new AbortController();const timeout=window.setTimeout(()=>controller.abort(),5000);
      try{const response=await fetch(`/api/state?model=${model}`,{signal:controller.signal});const data=await response.json();
        if(!response.ok||data.mode!=="live_http")throw new Error(data.error||"Start the live HTTP Docker stack.");
        if(!stopped){setLive(previous=>retainResourceSnapshot<Live>(previous,data,Date.now()));setError("");}}
      catch(e){if(!stopped){setError((e as Error).message);setLive(previous=>previous?{...previous,resource_stale:true}:previous);}}
      finally{window.clearTimeout(timeout);}
      if(!stopped)timer=window.setTimeout(poll,500);
    }poll();return()=>{stopped=true;window.clearTimeout(timer);controller?.abort();};
  },[model]);
  useEffect(()=>{let stopped=false;let timer:number;
    async function load(){try{const r=await fetch("/api/metrics");const m=await r.json();if(!stopped&&r.ok&&m.test)setMetrics(m);}catch{}if(!stopped)timer=window.setTimeout(load,10000);}
    load();return()=>{stopped=true;window.clearTimeout(timer);};},[]);
  const current=live?.current;const prediction=live?.forecast?.[model][0];const cap=live?.capacity.validated_rps;
  const points=live?.points??[];const last=points.length?points[points.length-1].timestamp:Date.now()/1000;
  const shap=model==="lstm"?live?.forecast?.lstm_shap:live?.forecast?.shap;const features=shap?[...shap.features].sort((a,b)=>Math.abs(b.contribution_rps)-Math.abs(a.contribution_rps)):[];
  const maxShap=Math.max(1,...features.map(f=>Math.abs(f.contribution_rps)));
  const currentRate=current?.rps??0;
  const level=error?"offline":live?.decision.level??"offline";
  const yMax=Math.max(10,(cap??0)*1.3,...points.map(p=>Math.max(p.rps??0,p[model]??0)*1.15));
  return <div className="demo-app">
    <header className="demo-header"><a className="brand" href="#requests"><span className="brand-icon" aria-hidden="true">▥</span>Capacity<span className="brand-light">Planner</span></a><nav aria-label="Live dashboard"><a href="#requests">Live requests</a><a href="#capacity">Capacity</a><a href="#infrastructure">Infrastructure</a><a href="#shap">Explanations</a></nav><span className="simulation-label measured">Live Docker application</span></header>
    <div className="demo-capacity"><div><span>Requests received</span><strong>{n(currentRate)} <small>RPS</small></strong></div><div><span>{names[model]} forecast</span><strong>{prediction===undefined?"Warming up":n(prediction)} <small>{prediction===undefined?"":"RPS"}</small></strong></div><div><span>Benchmarked capacity</span><strong>{cap?n(cap):"Not calibrated"} <small>{cap?"RPS":""}</small></strong></div><div className="connection"><i className={!error&&live?.status.connected?"online":"offline"}/><span>{error?"Disconnected":live?.status.connected?"Receiving live measurements":"Connecting"}</span></div></div>
    <main className="demo-main">
      {error&&<div className="demo-error" role="alert">{error}</div>}
      {(live?.resources?.workload_kind==="memory"||live?.resources?.workload_kind==="network")&&<div className="workload-context"><strong>{live.resources.workload_kind==="memory"?"Memory workload":"Network workload"} · unseen application behavior</strong><p>{live.forecast_scope}</p></div>}
      <section id="requests"><div className="demo-intro"><div><p className="demo-eyebrow">Live infrastructure intelligence</p><h1>A clear view of what’s next.</h1><p className="demo-lead">Actual traffic, upcoming demand, and the capacity to handle it.</p></div><label className="live-model-select">Forecast model<select value={model} onChange={e=>setModel(e.target.value as typeof model)}><option value="lstm">LSTM + SHAP</option><option value="random_forest">Random Forest + SHAP</option></select></label></div>
        <div className="demo-chart-card"><div className="demo-chart-heading"><div className="workload-values"><div><span className="actual-key">Actual requests / second</span><strong>{n(currentRate)}<small> RPS</small></strong></div><div><span className="predicted-key">Predicted next full second</span><strong>{prediction===undefined?"—":n(prediction)}<small> RPS</small></strong></div></div><div className="phase-label"><span className="phase-pill">{live?.status.model_ready?"Live inference":"Waiting for measured history / training"}</span><small>{live?.forecast?`Forecast for ${clock(live.forecast.target_timestamp)}`:"12 closed seconds required for a forecast"}</small><small>{current?`Latest measured interval: ${clock(current.timestamp)}`:"No measurements yet"}</small></div></div>
          <div className="demo-chart" role="img" aria-label="Live actual received RPS and predicted RPS"><ResponsiveContainer width="100%" height={350}><ComposedChart data={points} margin={{top:20,right:25,left:5,bottom:10}}><CartesianGrid vertical={false} stroke="#e6eaf3"/><XAxis dataKey="timestamp" type="number" domain={[last-120,last+2]} allowDataOverflow tickFormatter={clock} tickLine={false} axisLine={false} minTickGap={55}/><YAxis domain={[0,yMax]} tickFormatter={v=>n(v,0)} width={45} axisLine={false} tickLine={false}/><Tooltip labelFormatter={v=>clock(Number(v))} formatter={(v:number)=>`${n(v,2)} RPS`}/><Legend verticalAlign="bottom" iconType="plainline"/>{cap&&<ReferenceLine y={cap} stroke="#dd9b37" strokeDasharray="6 5" label={{value:`Validated capacity · ${n(cap)} RPS`,position:"insideTopRight",fill:"#94661f",fontSize:12}}/>}<Line dataKey="rps" name="Actual received RPS" stroke="#0d9488" strokeWidth={3} dot={false} isAnimationActive={false}/><Line dataKey={model} name={`${names[model]} predicted RPS`} stroke="#6554d9" strokeWidth={2.5} strokeDasharray="6 3" dot={false} isAnimationActive={false}/></ComposedChart></ResponsiveContainer></div>
          <div className="demo-chart-footer"><span>Only real /work arrivals count. Dashboard and health requests are excluded.</span><span>Forecasts are recorded before the target interval begins.</span></div>
        </div>
      </section>
      <section className={`demo-planning ${level}`} id="capacity" aria-live="polite"><div className="planning-symbol" aria-hidden="true">{level==="normal"?"✓":"!"}</div><div className="planning-content"><p className="demo-eyebrow">{live?.decision.current_overload?"Measured overload · reactive safeguard":"Short-horizon capacity planning"}</p><h2>{error?"Live telemetry unavailable":live?.decision.title??"Connecting to the live application"}</h2><p>{live?.decision.detail??"Waiting for live application measurements."}</p></div>{live?.decision.required_extra_rps!==null&&live?.decision.required_extra_rps!==undefined&&<div className="planning-peak"><span>Additional validated capacity</span><strong>{n(live.decision.required_extra_rps)} <small>RPS</small></strong></div>}</section>
      <div className="live-operational"><article><span>Actual /work arrivals</span><strong>{n(live?.status.received_total??0,0)}</strong></article><article><span>Completed successfully</span><strong>{n(live?.status.success_total??0,0)}</strong></article><article><span>Failed / overloaded responses</span><strong>{n(live?.status.failed_total??0,0)}</strong></article><article><span>Measured application p95</span><strong>{n(current?.p95_ms??0)} <small>ms</small></strong></article></div>
      <ResourceDecisions resources={live?.resources} plan={live?.resource_plan} stale={live?.resource_stale??true} lastConfirmed={live?.resource_last_confirmed}/>
      <section className="live-shap" id="shap"><div className="vm-heading"><div><p className="demo-eyebrow">Live SHAP explanation</p><h2>{shap?`Why ${names[model]} predicts ${n(shap.prediction_rps)} RPS` : "Waiting for a live explanation"}</h2><p>{model==="lstm"?"How the past 12 seconds of traffic and latency shaped this LSTM forecast.":"How recent traffic and latency shaped this Random Forest forecast."}</p></div></div>{shap?<><div className="shap-equation">Training-background base <strong>{n(shap.base_rps,2)} RPS</strong><span>+ feature contributions =</span><strong>{n(shap.prediction_rps,2)} RPS forecast</strong></div><div className="shap-list">{features.map(f=><div className="shap-row" key={f.name}><span>{f.name}<small>{model==="lstm"?"12-second average":"Current input"}: {n(f.value,2)}</small></span><div className="shap-track"><div className={f.contribution_rps>=0?"positive":"negative"} style={{width:`${Math.max(1,Math.abs(f.contribution_rps)/maxShap*100)}%`}}/></div><strong>{f.contribution_rps>=0?"+":""}{n(f.contribution_rps,2)} RPS</strong></div>)}</div><p className="allocation-note">{model==="lstm"?"Exact grouped SHAP: each bar explains one input type across all 12 past seconds.":"Exact SHAP over five historical features."} Positive values raise the forecast; negative values lower it. Backgrounds use training measurements. These are model explanations, not causal effects.</p></>:<p className="demo-lead">The explanation appears once measured request history and the selected trained model are available.</p>}</section>
      <section className="infrastructure" id="infrastructure"><div className="section-heading"><div><p className="demo-eyebrow">Infrastructure</p><h2>Four VMs. One proposed deployment.</h2><p>A planning configuration for deployment. The live benchmark measures the current Docker application.</p></div><span className="inventory-badge">Proposed · not provisioned</span></div>
        <div className="infrastructure-grid">{[
          {id:"01",name:"Application",role:"HTTP request processing",cpu:"2 vCPU",ram:"4 GB",disk:"40 GB SSD"},
          {id:"02",name:"Prediction",role:"LSTM, Random Forest & SHAP",cpu:"4 vCPU",ram:"8 GB",disk:"60 GB SSD"},
          {id:"03",name:"API & dashboard",role:"Telemetry and live interface",cpu:"2 vCPU",ram:"4 GB",disk:"40 GB SSD"},
          {id:"04",name:"Monitoring",role:"Prometheus metrics collection",cpu:"2 vCPU",ram:"4 GB",disk:"80 GB SSD"}
        ].map(vm=><article className="infrastructure-card" key={vm.id}><div className="vm-top"><span className="vm-glyph" aria-hidden="true">▤</span><span>VM {vm.id}</span></div><h3>{vm.name}</h3><p>{vm.role}</p><dl><div><dt>Processor</dt><dd>{vm.cpu}</dd></div><div><dt>Memory</dt><dd>{vm.ram}</dd></div><div><dt>Storage</dt><dd>{vm.disk}</dd></div></dl></article>)}</div>
      </section>
      {metrics?.test&&<details className="demo-performance"><summary><span>Measured model performance</span><span>Held-out real HTTP measurements · no schedule input</span></summary><div className="performance-content"><p>Controlled laboratory load is generated; the requests, response latencies and prediction targets are actually measured. This is a short demo experiment, not evidence of general production traffic accuracy. Baselines are included even when they win.</p><div className="metrics-scroll"><table><thead><tr><th>Next full-second RPS predictor</th><th>MAE</th><th>MSE</th><th>RMSE</th><th>R²</th></tr></thead><tbody>{Object.entries(metrics.test.next_full_second).map(([name,s])=><tr key={name}><th>{names[name]??name}</th><td>{n(s.mae,3)}</td><td>{n(s.mse,3)}</td><td>{n(s.rmse,3)}</td><td>{s.r2===null?"Undefined":n(s.r2,3)}</td></tr>)}</tbody></table></div><p>{metrics.examples.train} training, {metrics.examples.validation} validation and {metrics.examples.test} test windows. An entirely unexpected jump may be missed until it appears in measurements.</p></div></details>}
      <footer className="demo-footer"><span>Live Docker HTTP application · actual request counts</span><span>Measured traffic. Transparent predictions.</span></footer>
    </main>
  </div>;
}
