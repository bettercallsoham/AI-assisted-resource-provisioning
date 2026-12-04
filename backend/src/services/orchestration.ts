import type { Metrics, Snapshot } from "../types/index.js";

const prometheusUrl = process.env.PROMETHEUS_URL ?? "http://localhost:9090";
const forecastUrl = process.env.DECISION_ENGINE_URL ?? "http://localhost:8002";

async function json<T>(url: string): Promise<T> {
  const response = await fetch(url, { signal: AbortSignal.timeout(120_000) });
  if (!response.ok) throw new Error(`${url} returned ${response.status}: ${(await response.text()).slice(0, 300)}`);
  return response.json() as Promise<T>;
}

type TimedMetric = { value: number | null; timestamp: string | null };
async function query(promql: string): Promise<TimedMetric> {
  try {
    const result = await json<{ data?: { result?: Array<{ value: [number, string] }> } }>(`${prometheusUrl}/api/v1/query?query=${encodeURIComponent(promql)}`);
    const sample = result.data?.result?.[0]?.value;
    if (!sample) return { value: null, timestamp: null };
    const value = Number(sample[1]);
    const sampledAt = Number(sample[0]) * 1000;
    if (!Number.isFinite(value) || value < 0 || !Number.isFinite(sampledAt) ||
        Date.now() - sampledAt > 15_000 || sampledAt > Date.now() + 1000)
      return { value: null, timestamp: null };
    return { value, timestamp: new Date(sampledAt).toISOString() };
  } catch { return { value: null, timestamp: null }; }
}

export async function metrics(): Promise<Metrics> {
  const [requestRate, cpu, memory, network, latency] = await Promise.all([
    query('sum(rate(workload_requests_total{endpoint="work",status="success"}[30s]))'),
    query("workload_cpu_utilization_percent"),
    query("workload_memory_utilization_percent"),
    query("workload_network_throughput_bytes_per_second"),
    query('1000 * sum(rate(workload_request_latency_seconds_sum{endpoint="work"}[30s])) / sum(rate(workload_request_latency_seconds_count{endpoint="work"}[30s]))'),
  ]);
  const timestamps = [requestRate, cpu, memory, network, latency].map(item => item.timestamp).filter((value): value is string => value !== null);
  return { requestRate: requestRate.value, cpu: cpu.value, memory: memory.value,
    network: network.value, latency: latency.value,
    timestamp: timestamps.length ? new Date(Math.min(...timestamps.map(Date.parse))).toISOString() : "" };
}

type LiveResponse = {
  current_metrics: { request_rate: number; cpu: number; memory: number; network: number; latency: number; timestamp: string } | null;
  predicted_workload: { predicted_request_rate: number; model: string; origin_timestamp: string; target_timestamp: string; baseline_request_rate: number } | null;
  request_history: Array<{ timestamp: string; value: number }>;
  historical_predictions: Array<{ timestamp: string; predicted: number; baseline: number }>;
  resources: { predicted_cpu: number; predicted_memory: number; predicted_network: number } | null;
  explanation: Record<string, unknown> | null;
  errors: string[];
};

function validTime(value: string): number {
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) throw new Error("Forecast response has an invalid timestamp");
  return parsed;
}

export function buildHistory(live: LiveResponse): Snapshot["history"] {
  const observed = new Map<number, number>();
  for (const point of live.request_history) {
    const instant = validTime(point.timestamp);
    if (!Number.isFinite(point.value) || point.value < 0 || observed.has(instant)) throw new Error("Invalid observed history");
    observed.set(instant, point.value);
  }
  if (observed.size === 0) return [];
  const historical = new Map<number, { predicted: number; baseline: number }>();
  for (const point of live.historical_predictions) {
    const instant = validTime(point.timestamp);
    if (!observed.has(instant) || historical.has(instant) || !Number.isFinite(point.predicted) || point.predicted < 0 ||
        !Number.isFinite(point.baseline) || point.baseline < 0) throw new Error("Invalid historical prediction alignment");
    historical.set(instant, { predicted: point.predicted, baseline: point.baseline });
  }
  const forecast = live.predicted_workload;
  const origin = forecast ? validTime(forecast.origin_timestamp) : null;
  const target = forecast ? validTime(forecast.target_timestamp) : null;
  if (forecast && (target! - origin! !== 5000 || !observed.has(origin!) || target! <= Math.max(...observed.keys()) ||
      !Number.isFinite(forecast.predicted_request_rate) || forecast.predicted_request_rate < 0))
    throw new Error("Invalid future forecast alignment");
  const first = Math.min(...observed.keys());
  const times: number[] = [];
  for (let instant = first; instant <= (target ?? Math.max(...observed.keys())); instant += 5000) times.push(instant);
  return times.map(instant => ({ timestamp: new Date(instant).toISOString(), actual: observed.get(instant) ?? null,
    historical: historical.get(instant)?.predicted ?? null,
    baseline: historical.get(instant)?.baseline ?? (instant === target ? forecast!.baseline_request_rate : null),
    future: instant === target ? forecast!.predicted_request_rate : null }));
}

export async function getSnapshot(): Promise<Snapshot> {
  const snapshot: Snapshot = { metrics: { requestRate: null, cpu: null, memory: null, network: null, latency: null, timestamp: "" },
    prediction: null, resources: null, explanation: null, history: [], errors: [] };
  try {
    const live = await json<LiveResponse>(`${forecastUrl}/forecast/live`);
    if (live.predicted_workload) {
      const origin = validTime(live.predicted_workload.origin_timestamp);
      if (Date.now() - origin > 15_000 || origin > Date.now() + 1000) throw new Error("Forecast observation is stale");
    }
    snapshot.history = buildHistory(live);
    snapshot.prediction = live.predicted_workload;
    snapshot.resources = live.resources;
    snapshot.explanation = live.explanation;
    snapshot.errors.push(...live.errors);
    if (live.current_metrics) {
      const at = validTime(live.current_metrics.timestamp);
      const values = [live.current_metrics.request_rate, live.current_metrics.cpu, live.current_metrics.memory,
        live.current_metrics.network, live.current_metrics.latency];
      if (Date.now() - at > 15_000 || at > Date.now() + 1000 ||
          values.some(value => !Number.isFinite(value) || value < 0)) {
        snapshot.errors.push("Current workload measurements are stale or invalid");
        snapshot.metrics = await metrics();
      } else snapshot.metrics = { requestRate: live.current_metrics.request_rate, cpu: live.current_metrics.cpu,
        memory: live.current_metrics.memory, network: live.current_metrics.network, latency: live.current_metrics.latency,
        timestamp: live.current_metrics.timestamp };
    }
    else snapshot.metrics = await metrics();
  } catch (error) {
    snapshot.errors.push(error instanceof Error ? error.message : "Forecast service unavailable");
    snapshot.metrics = await metrics();
  }
  return snapshot;
}
