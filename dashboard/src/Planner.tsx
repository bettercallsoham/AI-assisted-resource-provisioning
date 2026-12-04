import { useEffect, useState } from "react";
import {
  Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceArea,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

type Point = {
  timestamp: number; actual: number; forecast: number; baseline: number;
  rf: number; target: number; requested: number; placed: number;
  rejected: number; activeHosts: number;
  phase?: string;
};
type Scores = Record<string, { mae: number; mse: number; rmse: number; r2: number }>;
type Index = {
  series: Point[]; hostCapacities: Record<string, string>[];
  rfMetrics: { metrics: Scores }; lstmMetrics: { metrics: Scores };
};
type Snapshot = {
  point: Point;
  hosts: ({ host_id: string } & Record<string, number | string>)[];
  placements: { synthetic_vm_id: number; host_id: string; status: string }[];
  shap: { name: string; value: number; contribution: number; base: number }[];
};
type Resource = "cpu" | "memory" | "network" | "storage";
type Decision = {
  current: Record<Resource, number>; projected: Record<Resource, number>;
  pressure: Record<Resource, number>; bottleneck: Resource;
  level: string; title: string; detail: string;
};
type Planning = {
  capacities: Record<Resource, number>; requestCeiling: number;
  warningFraction: number; safeFraction: number; bufferFraction: number;
  horizonMinutes: number; calibration: { rows: number };
  decisions: Record<string, Decision>;
};
type ReplayData = {
  index: Index;
  planning: Planning;
  snapshots?: Record<string, Snapshot>;
  prelude?: { timestamp: number; actual: number; forecast: null }[];
  scenario?: { label: string; seed: number };
};
const resources: Resource[] = ["cpu", "memory", "network", "storage"];
const resourceName = { cpu: "CPU", memory: "Memory", network: "Network", storage: "Storage" };
const featureNames: Record<string, string> = {
  request_rate_simulated_req_per_s: "Current workload",
  lstm_predicted_request_rate_req_s: "Forecast workload",
  cpu_usage_mhz_real_sum: "CPU usage",
  memory_capacity_provisioned_kb_real_sum: "Provisioned memory",
  cpu_capacity_provisioned_mhz_real_sum: "Provisioned CPU",
  network_received_kb_per_s_real_sum: "Network received",
  network_transmitted_kb_per_s_real_sum: "Network transmitted",
  response_latency_simulated_weighted_ms: "Response latency",
  memory_usage_kb_real_sum: "Memory usage",
  disk_read_kb_per_s_real_sum: "Disk read",
  disk_write_kb_per_s_real_sum: "Disk write",
  observed_vm_rows: "Observed VMs",
  rolling_mean_req_s: "Recent workload average",
  recent_change_req_s: "Recent workload change",
  scheduled_next_req_s: "Known event schedule",
};
const number = (value: number, digits = 0) =>
  value.toLocaleString("en-GB", { maximumFractionDigits: digits });
const time = (value: number) => new Date(value * 1000).toLocaleString("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
});
const axisTime = (value: number) => new Date(value * 1000).toLocaleTimeString("en-GB", {
  timeZone: "UTC", hour: "2-digit", minute: "2-digit",
});
function capacityValue(resource: Resource, value: number) {
  if (resource === "cpu") return number(value / 1000, 1) + " GHz";
  if (resource === "memory") return number(value / 1000000, 1) + " GB";
  if (resource === "network") return number(value / 1000, 1) + " MB/s";
  return number(value) + " GB";
}
async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(import.meta.env.BASE_URL + "pipeline/" + path, { signal });
  if (!response.ok) throw new Error("The saved experiment could not be loaded. Check the dashboard data export.");
  return response.json() as Promise<T>;
}

function Performance({ scores, scenario }: { scores: Scores; scenario: boolean }) {
  const forest = scores.random_forest;
  const baseline = scores.last_value_rule;
  return (
    <aside className="performance">
      <div><h3>Model performance</h3><p>{scenario ? "Unseen synthetic events" : "Historical test period"} · VM-count error · lower is better</p></div>
      <div className="performance-value"><span>Random Forest MAE</span><b>{number(forest.mae, 2)} VMs</b></div>
      <div className="performance-value"><span>Last-value baseline MAE</span><b>{number(baseline.mae, 2)} VMs</b></div>
      <p className="performance-context">
        {scenario
          ? "These models receive a known event schedule. Its schedule-only rule has MAE " +
            number(scores.known_schedule_rule.mae, 2) + " VMs and remains a strong reference."
          : "The historical rule-derived target strongly favors persistence. Temporal RF retraining improved regression MAE, while persistence still wins after allocation rounding."}
      </p>
      <p className="performance-context">
        {scenario
          ? "These models receive a known event schedule. Its schedule-only rule has MAE " +
            number(scores.known_schedule_rule.mae, 2) + " VMs and remains a strong reference."
          : "The historical rule-derived target strongly favors persistence. Temporal RF retraining improved regression MAE, while persistence still wins after allocation rounding."}
      </p>
      <details>
        <summary>All metrics</summary>
        <div className="table-scroll">
          <table>
            <thead><tr><th>Predictor</th><th>MAE</th><th>MSE</th><th>RMSE</th><th>R²</th></tr></thead>
            <tbody>{Object.entries(scores).map(([key, score]) => (
              <tr key={key}><td>{key.replace(/_/g, " ")}</td>
                {[score.mae, score.mse, score.rmse, score.r2].map((n, i) => <td key={i}>{number(n, 3)}</td>)}
              </tr>
            ))}</tbody>
          </table>
        </div>
      </details>
    </aside>
  );
}

export default function Planner() {
  const [data, setData] = useState<ReplayData | null>(null);
  const [mode, setMode] = useState("spike");
  const [selected, setSelected] = useState(0);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [activeOnly, setActiveOnly] = useState(true);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    setData(null);
    setSnapshot(null);
    setPlaying(false);
    setSelected(0);
    const request = mode === "historical"
      ? Promise.all([
        read<Index>("index.json", controller.signal),
        read<Planning>("planning.json", controller.signal),
      ]).then(([index, planning]) => ({ index, planning }))
      : read<ReplayData>("scenarios/" + mode + "/bundle.json", controller.signal);
    request.then(setData).catch(e => {
      if (e.name !== "AbortError") setError(e.message);
    });
    return () => controller.abort();
  }, [mode, retry]);
  const point = data?.index.series[selected];
  const ready = point && data?.snapshots
    ? data.snapshots[String(point.timestamp)]
    : snapshot?.point.timestamp === point?.timestamp ? snapshot : null;
  useEffect(() => {
    if (!point) return;
    const controller = new AbortController();
    setSnapshot(null);
    setError("");
    if (data?.snapshots) {
      setSnapshot(data.snapshots[String(point.timestamp)]);
      return () => controller.abort();
    }
    read<Snapshot>("snapshots/" + point.timestamp + ".json", controller.signal)
      .then(setSnapshot).catch(e => {
        if (e.name !== "AbortError") { setError(e.message); setPlaying(false); }
      });
    return () => controller.abort();
  }, [point?.timestamp, retry, data]);
  useEffect(() => {
    if (!playing || !data || !ready) return;
    if (selected === data.index.series.length - 1) { setPlaying(false); return; }
    const timer = window.setTimeout(() =>
      setSelected(position => Math.min(position + speed, data.index.series.length - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [playing, selected, speed, ready, data]);
  function seek(position: number) { setPlaying(false); setSelected(position); }
  const decision = point && data?.planning.decisions[String(point.timestamp)];
  const history = data?.scenario
    ? [...(data.prelude ?? []), ...data.index.series.slice(0, selected + 1).map((point, position) => ({
      ...point,
      actual: position === selected && selected < data.index.series.length - 1 ? null : point.actual,
    }))]
    : data?.index.series.slice(Math.max(0, selected - 47), selected + 1) ?? [];
  const scenario = Boolean(data?.scenario);
  const chartMaximum = data
    ? Math.max(data.planning.requestCeiling * 1.20, ...history.map(p => Math.max(p.actual ?? 0, p.forecast ?? 0) * 1.05))
    : 1;
  const hostRows = ready?.hosts.filter(h =>
    !activeOnly || Number(h.after_cpu_mhz_fraction) > 0 || Number(h.after_memory_kb_fraction) > 0) ?? [];
  const vmRows = ready?.placements.filter(p =>
    (p.host_id + " " + p.synthetic_vm_id).toLowerCase().includes(filter.toLowerCase())) ?? [];
  return (
    <div className="planner">
      <header className="app-header">
        <a className="wordmark" href="#capacity">Capacity<span> / </span>Planner</a>
        <nav aria-label="Planning stages">
          <a href="#capacity">Capacity</a><a href="#prediction">Prediction</a>
          <a href="#decision">Decision</a><a href="#explanation">Explanation</a>
        </nav>
        <a href="#methodology" onClick={() => {
          const details = document.getElementById("methodology") as HTMLDetailsElement;
          if (details) details.open = true;
        }}>About this model</a>
      </header>
      {error && <div className="error" role="alert">{error}<button onClick={() => setRetry(retry + 1)}>Retry</button></div>}
      {!data && !error && <p className="loading" role="status">Loading infrastructure trace…</p>}
      {data && point && decision && (
        <>
          <section className="capacity-strip" id="capacity" aria-labelledby="capacity-title">
            <div className="capacity-heading">
              <h2 id="capacity-title">Fixed installed capacity</h2>
              <span>{data.index.hostCapacities.length} hosts · {scenario ? "Fixed scenario inventory" : "On-Premises Infrastructure Trace"}</span>
            </div>
            <div className="capacity-grid">{resources.map(resource => (
              <div className="capacity-item" key={resource}>
                <div><h3>{resourceName[resource]}</h3><span>{number(decision.current[resource] / data.planning.capacities[resource] * 100, 1)}% {scenario ? "demand" : "in use"}</span></div>
                <meter min={0} max={1} high={0.85}
                  value={Math.min(1, decision.current[resource] / data.planning.capacities[resource])}
                  aria-label={resourceName[resource] + " used capacity"} />
                <p>{capacityValue(resource, decision.current[resource])}<span> / {capacityValue(resource, data.planning.capacities[resource])}</span></p>
              </div>
            ))}</div>
          </section>
          <main>
            <section className="outlook" id="prediction" aria-labelledby="outlook-title">
              <div className="outlook-top">
                <div><p className="eyebrow">Workload outlook</p><h1 id="outlook-title">See demand before it arrives.</h1>
                  <p className="lead">A five-minute forecast against your fixed infrastructure ceiling.</p></div>
                <div className="play-controls">
                  <select aria-label="Workload preset" value={mode} onChange={e => setMode(e.target.value)}>
                    <option value="spike">Scenario: Spike &amp; Recovery</option>
                    <option value="surge">Scenario: Sustained Surge</option>
                    <option value="historical">Historical replay</option>
                  </select>
                  <button className="primary" onClick={() => {
                    if (selected === data.index.series.length - 1) setSelected(0);
                    setPlaying(!playing);
                  }}>{playing ? "Pause replay" : "Replay workload"}</button>
                  <select aria-label="Replay speed" value={speed} onChange={e => setSpeed(Number(e.target.value))}>
                    <option value={1}>1 step / second</option><option value={5}>5 steps / second</option><option value={20}>20 steps / second</option>
                  </select>
                  <button className="quiet" onClick={() => seek(0)}>Reset</button>
                </div>
              </div>
              <div className="chart-heading">
                <div><strong>{number(point.forecast)}</strong><span>forecast req/s</span>
                  <small>{number(point.forecast / data.planning.requestCeiling * 100, 1)}% of modeled request capacity</small></div>
                <div className="replay-state"><span>{scenario ? "Simulated demand scenario" : "Historical replay"} · {playing ? "Playing" : "Paused"}</span>
                  {point.phase && <strong className="scenario-phase">{point.phase}</strong>}
                  <p>{time(point.timestamp)} UTC</p><small>Forecast issued {time(point.timestamp - 300)} UTC</small>
                  <small>{ready ? "Decision loaded" : "Loading decision…"}</small></div>
              </div>
              <div className="workload-chart" aria-label="Actual and forecast workload with fixed modeled capacity">
                <ResponsiveContainer width="100%" height={350}>
                  <ComposedChart data={history} margin={{ top: 15, right: 35, bottom: 10, left: 10 }}>
                    <CartesianGrid vertical={false} stroke="#e5e8eb" />
                    <XAxis type="number" dataKey="timestamp"
                      domain={scenario ? [data.index.series[0].timestamp - 3600, data.index.series[data.index.series.length-1].timestamp] : ["dataMin", "dataMax"]}
                      tickFormatter={axisTime} minTickGap={60} />
                    <YAxis domain={[0, chartMaximum]} tickFormatter={v => number(v / 1000) + "k"} width={48} />
                    <Tooltip labelFormatter={value => time(Number(value)) + " UTC"} formatter={(value: number) => number(value, 1) + " req/s"} />
                    <Legend verticalAlign="bottom" />
                    <ReferenceArea y1={data.planning.requestCeiling * 0.8} y2={data.planning.requestCeiling} fill="#c58c38" fillOpacity={0.06} />
                    <ReferenceLine y={data.planning.requestCeiling} stroke="#7a7f85" strokeDasharray="5 5" label={{ value: "Fixed modeled request capacity", position: "insideTopRight", fill: "#646b73", fontSize: 12 }} />
                    <ReferenceLine y={data.planning.requestCeiling * 0.85} stroke="#c58c38" strokeDasharray="2 6" label={{ value: "85% operating threshold", position: "insideBottomRight", fill: "#966521", fontSize: 12 }} />
                    <Area dataKey="actual" name="Actual workload" type="linear" stroke="#a8b2bf" fill="#dce4eb" fillOpacity={0.35} isAnimationActive={false} dot={history.length === 1} />
                    <Line dataKey="forecast" name="LSTM forecast" type="linear" stroke="#354f68" strokeWidth={2.5} dot={history.length === 1} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="scrubber">
                <button className="quiet" disabled={selected === 0} onClick={() => seek(selected - 1)} aria-label="Previous decision">Previous</button>
                <input type="range" aria-label="Replay position" min={0} max={data.index.series.length - 1} value={selected} onChange={e => seek(Number(e.target.value))} />
                <button className="quiet" disabled={selected === data.index.series.length - 1} onClick={() => seek(selected + 1)} aria-label="Next decision">Next</button>
              </div>
              <div className="chart-footer"><span>Five-minute intervals · {scenario ? "known scheduled-event signal supplied to scenario models" : "compressed historical replay"}</span><span>{selected + 1} / {data.index.series.length} decisions</span></div>
            </section>
            <section id="decision" className={"planning-decision " + decision.level}
              aria-labelledby="decision-title" aria-live="polite" aria-atomic="true">
              <p className="eyebrow">Long-term capacity planning</p>
              <h2 id="decision-title">{decision.title}</h2><p>{decision.detail}</p>
              <div className="decision-foot"><span>Procurement review signal · supported forecast horizon {data.planning.horizonMinutes} minutes</span><a href="#explanation" onClick={() => {
                const details = document.querySelector("#explanation details") as HTMLDetailsElement;
                if (details) details.open = true;
              }}>Why this recommendation?</a></div>
            </section>
            <section className="allocation">
              <details>
                <summary><div><h2>Short-term VM allocation</h2><p>{point.requested} VMs requested · {point.placed} placed · {point.activeHosts} active hosts</p></div><span className="disclosure-label">View allocation</span></summary>
                <div className="allocation-metrics">
                  <div><span>RF estimate</span><strong>{number(point.rf, 2)} VMs</strong></div>
                  <div><span>Rule-derived target</span><strong>{point.target} VMs</strong></div>
                  <div><span>Capacity rejections</span><strong>{point.rejected}</strong></div>
                </div>
                <input className="search" aria-label="Filter VM placements" placeholder="Filter by VM or host ID" value={filter} onChange={e => setFilter(e.target.value)} />
                <div className="table-scroll allocation-table">
                  <table><thead><tr><th>VM</th><th>Recommended host</th><th>Placement status</th></tr></thead>
                    <tbody>{vmRows.map(vm => <tr key={vm.synthetic_vm_id}><td>VM {vm.synthetic_vm_id}</td><td>{vm.host_id || "Unassigned"}</td><td>{vm.status.replace(/_/g, " ")}</td></tr>)}</tbody>
                  </table>
                  {ready && vmRows.length === 0 && <p>No matching allocations.</p>}
                </div>
                <p className="supporting">Capacity-aware recommendation and heterogeneous multi-dimensional Best-Fit Decreasing placement.</p>
              </details>
              <details className="fleet-details">
                <summary><div><h3>Host fleet detail</h3><p>Installed limits and post-placement utilization</p></div><span className="disclosure-label">View hosts</span></summary>
                <label className="check"><input type="checkbox" checked={activeOnly} onChange={e => setActiveOnly(e.target.checked)} />Active hosts only</label>
                <div className="table-scroll allocation-table">
                  <table><thead><tr><th>Host</th><th>CPU capacity</th><th>Memory capacity</th><th>Network capacity</th><th>Storage capacity</th><th>CPU used</th><th>Memory used</th><th>Network used</th><th>Storage used</th></tr></thead>
                    <tbody>{hostRows.map(host => {
                      const capacity = data.index.hostCapacities.find(h => h.host_id === host.host_id)!;
                      return <tr key={host.host_id}><td>{host.host_id}</td>
                        <td>{capacityValue("cpu", Number(capacity.cpu_mhz_capacity_synthetic))}</td>
                        <td>{capacityValue("memory", Number(capacity.memory_kb_capacity_synthetic))}</td>
                        <td>{capacityValue("network", Number(capacity.network_kb_per_s_capacity_synthetic))}</td>
                        <td>{capacityValue("storage", Number(capacity.storage_gb_capacity_synthetic))}</td>
                        {["cpu_mhz", "memory_kb", "network_kb_s", "storage_gb"].map(r =>
                          <td key={r}>{number(Number(host["after_" + r + "_fraction"]) * 100, 1)}%</td>)}
                      </tr>;
                    })}</tbody>
                  </table>
                </div>
              </details>
            </section>
            <section id="explanation" className="explanation">
              <details>
                <summary><div><h2>Understand this decision</h2><p>Resource headroom and the features influencing the VM estimate</p></div><span className="disclosure-label">View explanation</span></summary>
                <div className="explanation-grid">
                  <div><h3>Capacity calculation</h3><p>Forecast resource pressure uses a training-calibrated workload-to-demand relation with a 10% buffer.</p>
                    {resources.map(r => <div className="explanation-row" key={r}><span>{resourceName[r]}</span><b>{number(decision.pressure[r] * 100, 2)}% projected</b></div>)}
                    <p className="supporting">Highest projected pressure governs the capacity review signal. A five-minute estimate supports near-term risk review.</p>
                  </div>
                  <div><h3>VM recommendation · SHAP</h3>
                    <p>Reference {ready ? number(ready.shap[0].base, 2) : "—"} + contributions = RF estimate {number(point.rf, 2)} VMs.</p>
                    {ready?.shap.map(feature => <div className="explanation-row" key={feature.name}><span>{featureNames[feature.name] ?? feature.name}</span><b>{feature.contribution >= 0 ? "+" : ""}{number(feature.contribution, 3)}</b></div>)}
                    <a className="supporting-link" href={import.meta.env.BASE_URL + "pipeline/" + (scenario ? "scenarios/" + mode + "/" : "") + "shap-summary.png"} target="_blank" rel="noreferrer">Open global SHAP plot</a>
                  </div>
                </div>
              </details>
            </section>
            <Performance scores={data.index.rfMetrics.metrics} scenario={scenario} />
            <details id="methodology" className="methodology">
              <summary>About / Methodology</summary>
              <div className="methodology-grid">
                <div><h3>Data provenance</h3>
                  {scenario
                    ? <p>This preset is a generated scheduled-event stress test. Workload, resource demands and VM targets are synthetic. Dedicated scenario LSTM and RF models were trained on separate event banks. Known scheduled intensity is available in advance, while future realized traffic and noise are excluded from inputs. The forecast is computed by the trained model.</p>
                    : <p>CPU, memory, disk and network observations originate from a historical on-premises infrastructure trace. Requests and latency are simulated from the observed CPU and network signals. Required VM count is rule-derived using ceil(requests / 70 req/s).</p>}
                  {scenario && <p>Defaults use 1% noise, a 1.5 ramp exponent and reproducible seeds. Playback replays executed inference and placement for the selected preset. Actual traffic is revealed through the forecast origin while the prediction extends one interval ahead. At the final frame the completed actual series is shown. The fixed hardware ceiling remains the same throughout. Peak and recovery transitions are driven by forecast pressure.</p>}
                  {scenario && <p>Capacity bars show simulated demand, which can exceed the installed limit. Placement admits demand only within each host's 85% operating ceiling and reports the rejected VM requests separately.</p>}
                  <p>Host inventory, VM demand profiles and 20 GB per-VM storage are synthetic. Capacity-bar CPU, memory and network usage comes from the forecast origin. Storage shows the current replay decision's assumed VM allocation. Source KB units use decimal GB and MB/s conversions.</p></div>
                <div><h3>Capacity and forecast assumptions</h3><p>The fixed inventory totals {data.index.hostCapacities.length} hosts. The modeled request ceiling of {number(data.planning.requestCeiling)} req/s uses the 95th-percentile resource/request relation from {number(data.planning.calibration.rows)} training observations and a 10% buffer. CPU, memory and network govern the ceiling. Storage is checked during placement.</p>
                  <p>Warnings begin at 80% and the operating threshold is 85%. LSTM forecasts one five-minute interval. Numerical procurement deadlines over weeks or months would require a longer-horizon model. SHAP explains the VM-count forest. The resource ratios above explain capacity review signals.</p></div>
                <div><h3>Replay and model evaluation</h3><p>The replay displays saved model predictions, placement assignments and explanations in timestamp order. Each placement snapshot begins with empty hosts. Replay speed compresses elapsed time, and all timestamps use UTC.</p>
                  <p>{scenario ? "Scores use held-out generated events with separate seeds from model fitting and the presentation presets. The known-schedule baseline in the detailed metrics measures the value of the advance event signal. These synthetic-event scores have a different scope from historical trace evaluation." : "The historical RF has higher test MAE than the last-value baseline. Temporal-feature retraining improved continuous test MAE to 2.555 VMs, but its allocation ceiling still lost to persistence. The original pipeline remains available for reproducibility. The historical test period was inspected during development."}</p>
                  <details><summary>LSTM evaluation</summary><div className="table-scroll"><table><thead><tr><th>Predictor</th><th>MAE</th><th>MSE</th><th>RMSE</th><th>R²</th></tr></thead><tbody>{Object.entries(data.index.lstmMetrics.metrics).map(([name, score]) => <tr key={name}><td>{name.replace(/_/g, " ")}</td>{[score.mae, score.mse, score.rmse, score.r2].map((value, i) => <td key={i}>{number(value, 3)}</td>)}</tr>)}</tbody></table></div></details>
                </div>
              </div>
            </details>
            <footer>Infrastructure → Metric collection → AI forecasting → Scaling and placement → Explainability</footer>
          </main>
        </>
      )}
    </div>
  );
}
