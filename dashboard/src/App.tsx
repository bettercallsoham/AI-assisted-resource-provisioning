import { useEffect, useState } from "react";
import { CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";

type Point = { timestamp: number; actual: number; forecast: number; baseline: number; rf: number; target: number; requested: number; placed: number; rejected: number; activeHosts: number };
type Contribution = { name: string; value: number; contribution: number; base: number };
type Placement = { synthetic_vm_id: number; host_id: string; status: string; synthetic_demand_cpu_mhz: number; synthetic_demand_memory_kb: number };
type Host = { host_id: string } & Record<string, string | number>;
type Scores = Record<string, { mae: number; mse: number; rmse: number; r2: number }>;
type Index = { series: Point[]; hostCapacities: Record<string, string>[]; lstmMetrics: { metrics: Scores }; rfMetrics: { metrics: Scores }; shapManifest: { base_value_vms: number } };
type Snapshot = { point: Point; origin: Record<string, number>; hosts: Host[]; placements: Placement[]; shap: Contribution[] };
const fmt = (n: number, digits = 1) => n.toLocaleString(undefined, { maximumFractionDigits: digits });
const date = (t: number) => new Date(t * 1000).toLocaleString("en-GB", { timeZone: "UTC", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) + " UTC";
const short = (t: number) => new Date(t * 1000).toLocaleTimeString("en-GB", { timeZone: "UTC", hour: "2-digit", minute: "2-digit" });
const labels: Record<string, string> = {
  request_rate_simulated_req_per_s: "Current requests · simulated",
  lstm_predicted_request_rate_req_s: "LSTM workload forecast",
  cpu_usage_mhz_real_sum: "CPU usage · real",
  memory_capacity_provisioned_kb_real_sum: "Provisioned memory · real",
  cpu_capacity_provisioned_mhz_real_sum: "Provisioned CPU · real",
  network_received_kb_per_s_real_sum: "Network received · real",
  network_transmitted_kb_per_s_real_sum: "Network transmitted · real",
  response_latency_simulated_weighted_ms: "Latency · simulated",
  memory_usage_kb_real_sum: "Memory usage · real",
  disk_read_kb_per_s_real_sum: "Disk read · real",
  disk_write_kb_per_s_real_sum: "Disk write · real",
  observed_vm_rows: "Observed trace VMs",
};
async function load<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(import.meta.env.BASE_URL + "pipeline/" + path, { signal });
  if (!response.ok) throw new Error("Saved experiment data could not be loaded (" + response.status + ").");
  return response.json() as Promise<T>;
}
function Card({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="stat"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}
function MetricTable({ scores, name }: { scores: Scores; name: string }) {
  return <details className="evaluation"><summary>{name} evaluation · held-out period</summary><div className="table-scroll"><table><thead><tr><th>Predictor</th><th>MAE</th><th>MSE</th><th>RMSE</th><th>R²</th></tr></thead><tbody>{Object.entries(scores).map(([label, values]) => <tr key={label}><td>{label.replace(/_/g, " ")}</td>{[values.mae, values.mse, values.rmse, values.r2].map((n, i) => <td key={i}>{fmt(n, i === 3 ? 4 : 2)}</td>)}</tr>)}</tbody></table></div></details>;
}
export default function App() {
  const [index, setIndex] = useState<Index | null>(null);
  const [selected, setSelected] = useState(47);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [activeOnly, setActiveOnly] = useState(true);
  const [filter, setFilter] = useState("");
  const [range, setRange] = useState(48);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    load<Index>("index.json", controller.signal).then(setIndex).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [retry]);
  const timestamp = index?.series[selected]?.timestamp;
  useEffect(() => {
    if (timestamp === undefined) return;
    const controller = new AbortController();
    setSnapshot(null);
    setError("");
    load<Snapshot>("snapshots/" + timestamp + ".json", controller.signal).then(setSnapshot).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [timestamp, retry]);
  const point = index?.series[selected];
  const ready = snapshot?.point.timestamp === timestamp ? snapshot : null;
  const hosts = ready?.hosts.filter(h => !activeOnly || Number(h.after_cpu_mhz_fraction) > 0 || Number(h.after_memory_kb_fraction) > 0) ?? [];
  const placements = ready?.placements.filter(p => (p.host_id + " " + p.synthetic_vm_id).toLowerCase().includes(filter.toLowerCase())) ?? [];
  const origin = ready?.origin;
  const chart = index?.series.slice(Math.max(0, selected - range + 1), selected + 1) ?? [];
  return <div className="shell">
    <header className="topbar"><a className="brand" href="#overview"><span className="brand-icon">B</span><span>Bitbrains <b>Provisioning</b></span></a><span className="experiment-label">Saved experiment · five-minute forecasts</span></header>
    <main id="overview">
      <div className="intro"><div><span className="eyebrow">ON-PREMISES RESOURCE PROVISIONING</span><h1>Workload to placement</h1><p>Explore the Bitbrains trace, LSTM forecasts, VM-count estimates, and capacity-aware placement.</p></div><a className="text-link" href={import.meta.env.BASE_URL + "pipeline/shap-summary.png"} target="_blank" rel="noreferrer">Open SHAP summary plot</a></div>
      <div className="provenance"><span><i className="dot real" />Real infrastructure telemetry</span><span><i className="dot synthetic" />Simulated traffic, VM demands and hosts</span><span><i className="dot derived" />Rule-derived required VM count</span></div>
      {error && <div className="error" role="alert">{error} <button onClick={() => setRetry(retry + 1)}>Retry</button></div>}
      {!index && !error && <p role="status">Loading experiment results…</p>}
      {index && point && <>
        <section className="timeline" aria-label="Select experiment timestamp"><div className="timeline-heading"><div><span className="eyebrow">TARGET TIME</span><strong>{date(point.timestamp)}</strong></div><div className="timeline-actions"><button disabled={selected === 0} onClick={() => setSelected(selected - 1)}>Previous</button><button disabled={selected === index.series.length - 1} onClick={() => setSelected(selected + 1)}>Next</button><select aria-label="Choose forecast timestamp" value={selected} onChange={e => setSelected(Number(e.target.value))}>{index.series.map((p, i) => <option key={p.timestamp} value={i}>{date(p.timestamp)}</option>)}</select></div></div><input aria-label="Forecast timeline" type="range" min="0" max={index.series.length - 1} value={selected} onChange={e => setSelected(Number(e.target.value))}/><div className="timeline-foot"><span>{date(index.series[0].timestamp)}</span><span>Forecast {selected + 1} of {index.series.length}</span><span>{date(index.series[index.series.length - 1].timestamp)}</span></div></section>
        {!ready && !error && <p role="status">Loading selected decision…</p>}
        <section className="panel" aria-labelledby="infra-title"><div className="panel-heading"><div><h2 id="infra-title">Infrastructure monitoring</h2><p>Real fleet measurements at forecast origin {date(point.timestamp - 300)}.</p></div><span className="tag">Bitbrains fastStorage</span></div><div className="stats">
          <Card label="Observed trace VMs" value={origin ? fmt(origin.observed_vm_rows, 0) : "—"} detail="VM rows present at origin"/>
          <Card label="CPU usage" value={origin ? fmt(origin.cpu_usage_mhz_real_sum / 1000) + " GHz" : "—"} detail="Sum of real CPU usage"/>
          <Card label="Memory usage" value={origin ? fmt(origin.memory_usage_kb_real_sum / 1000000) + " GB" : "—"} detail="Source KB at 10⁶ KB/GB"/>
          <Card label="Network throughput" value={origin ? fmt((origin.network_received_kb_per_s_real_sum + origin.network_transmitted_kb_per_s_real_sum) / 1000) + " MB/s" : "—"} detail="Real received + transmitted"/>
          <Card label="Disk throughput" value={origin ? fmt((origin.disk_read_kb_per_s_real_sum + origin.disk_write_kb_per_s_real_sum) / 1000) + " MB/s" : "—"} detail="Real reads + writes"/>
        </div></section>
        <div className="grid">
          <section className="panel" aria-labelledby="forecast-title"><div className="panel-heading"><div><h2 id="forecast-title">Workload prediction</h2><p>Simulated fleet requests per second · five-minute-ahead residual LSTM.</p></div><select aria-label="Chart history length" value={range} onChange={e => setRange(Number(e.target.value))}><option value="48">Last 4 hours</option><option value="288">Last 24 hours</option><option value="1295">All history</option></select></div>
            <ResponsiveContainer width="100%" height={300}><ComposedChart data={chart} margin={{ top: 10, right: 12, bottom: 8, left: 4 }}><CartesianGrid stroke="#e3e9ef" vertical={false}/><XAxis dataKey="timestamp" type="number" domain={["dataMin", "dataMax"]} tickFormatter={short} minTickGap={40}/><YAxis width={65}/><Tooltip labelFormatter={t => date(Number(t))} formatter={(n: number) => fmt(n, 2) + " req/s"}/><Legend/><Line type="linear" dataKey="actual" name="Actual simulated" stroke="#233b61" strokeWidth={2} dot={chart.length === 1} isAnimationActive={false}/><Line type="linear" dataKey="forecast" name="LSTM forecast" stroke="#008577" strokeWidth={2} dot={chart.length === 1} isAnimationActive={false}/><Line type="linear" dataKey="baseline" name="Last value" stroke="#c18943" strokeDasharray="4 4" dot={chart.length === 1} isAnimationActive={false}/></ComposedChart></ResponsiveContainer>
            <div className="compact-stats"><Card label="Actual simulated" value={fmt(point.actual) + " req/s"} detail="Target interval"/><Card label="LSTM forecast" value={fmt(point.forecast) + " req/s"} detail="Previous 12 observations"/></div><MetricTable scores={index.lstmMetrics.metrics} name="LSTM"/>
          </section>
          <section className="panel" aria-labelledby="vm-title"><div className="panel-heading"><div><h2 id="vm-title">VM requirement</h2><p>RF estimate and rule-derived target.</p></div></div><div className="requirement"><strong>{point.requested}</strong><span>VMs requested for placement</span><small>Ceiling of RF estimate {fmt(point.rf, 2)}</small></div><div className="comparison"><span>Rule-derived target</span><b>{point.target} VMs</b></div><div className="comparison"><span>RF absolute error</span><b>{fmt(Math.abs(point.rf - point.target), 2)} VMs</b></div><p className="note">Target = ceil(simulated requests ÷ 70 req/s). The last-value rule has lower test MAE than the RF.</p><MetricTable scores={index.rfMetrics.metrics} name="VM count"/></section>
        </div>
        <section className="panel" aria-labelledby="host-title"><div className="panel-heading"><div><h2 id="host-title">Host capacity</h2><p>{point.activeHosts} of {index.hostCapacities.length} synthetic hosts active · 85% safe capacity ceiling.</p></div><label className="check"><input type="checkbox" checked={activeOnly} onChange={e => setActiveOnly(e.target.checked)}/>Active hosts only</label></div>
          <div className="table-scroll host-table"><table><thead><tr><th>Host</th><th>CPU capacity</th><th>Memory capacity</th><th>Network capacity</th><th>Storage capacity</th><th>CPU use</th><th>Memory use</th><th>Network use</th><th>Storage use</th></tr></thead><tbody>{hosts.map(h => { const c = index.hostCapacities.find(c => c.host_id === h.host_id)!; return <tr key={h.host_id}><td>{h.host_id}<small className="cell-small">{c.host_profile_synthetic}</small></td><td>{fmt(Number(c.cpu_mhz_capacity_synthetic) / 1000)} GHz</td><td>{fmt(Number(c.memory_kb_capacity_synthetic) / 1000000)} GB</td><td>{fmt(Number(c.network_kb_per_s_capacity_synthetic) / 1000)} MB/s</td><td>{fmt(Number(c.storage_gb_capacity_synthetic), 0)} GB</td>{["cpu_mhz", "memory_kb", "network_kb_s", "storage_gb"].map(r => <td key={r}><div className="util"><span>{fmt(Number(h["after_" + r + "_fraction"]) * 100)}%</span><meter min="0" max="1" high={0.85} value={Number(h["after_" + r + "_fraction"])} aria-label={h.host_id + " " + r + " utilization"}/></div></td>)}</tr>; })}</tbody></table></div><p className="note">Each snapshot starts with empty synthetic hosts. Demand includes a 10% buffer and 20 GB assumed storage per VM.</p>
        </section>
        <div className="grid lower-grid"><section className="panel" aria-labelledby="placement-title"><div className="panel-heading"><div><h2 id="placement-title">VM placement</h2><p>Multi-dimensional Best-Fit Decreasing.</p></div><span className={point.rejected ? "status warning" : "status"}>{point.rejected ? point.rejected + " rejected" : "All " + point.placed + " placed"}</span></div><input className="search" aria-label="Filter VM placements" placeholder="Filter by VM or host ID" value={filter} onChange={e => setFilter(e.target.value)}/><div className="table-scroll placement-table"><table><thead><tr><th>Synthetic VM</th><th>Host</th><th>CPU demand</th><th>Memory demand</th><th>Status</th></tr></thead><tbody>{placements.map(p => <tr key={p.synthetic_vm_id}><td>VM {p.synthetic_vm_id}</td><td>{p.host_id || "Unassigned"}</td><td>{fmt(p.synthetic_demand_cpu_mhz / 1000)} GHz</td><td>{fmt(p.synthetic_demand_memory_kb / 1000000)} GB</td><td>{p.status.replace(/_/g, " ")}</td></tr>)}</tbody></table>{ready && placements.length === 0 && <p className="note">No matching placements.</p>}</div></section>
          <section className="panel" aria-labelledby="shap-title"><div className="panel-heading"><div><h2 id="shap-title">SHAP explanation</h2><p>Contributions to this continuous RF VM-count estimate.</p></div></div><div className="comparison"><span>Reference prediction</span><b>{fmt(index.shapManifest.base_value_vms, 2)} VMs</b></div><div className="shap-list">{ready?.shap.map(f => <div className="shap-row" key={f.name}><div><span>{labels[f.name] ?? f.name}</span><small>Input {fmt(f.value, 2)}</small></div><b className={f.contribution >= 0 ? "positive" : "negative"}>{f.contribution >= 0 ? "+" : ""}{fmt(f.contribution, 3)} VMs</b><div className="shap-track"><i style={{ width: Math.min(100, Math.abs(f.contribution) / Math.max(...ready.shap.map(x => Math.abs(x.contribution)), 1) * 100) + "%", background: f.contribution >= 0 ? "#ad6143" : "#008577" }}/></div></div>)}</div><p className="note">Reference + contributions = {ready ? fmt(ready.shap[0].base + ready.shap.reduce((sum, f) => sum + f.contribution, 0), 3) : "—"} VMs. Contributions explain model behavior with correlated inputs.</p></section></div>
        <footer>Bitbrains GWA-T-12 fastStorage · August–September 2013 · saved test-period replay · UTC</footer>
      </>}
    </main>
  </div>;
}
