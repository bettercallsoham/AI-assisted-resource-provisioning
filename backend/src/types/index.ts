export type Metrics = { requestRate: number | null; cpu: number | null; memory: number | null; network: number | null; latency: number | null; timestamp: string };
export type ResourcePrediction = { predicted_cpu: number; predicted_memory: number; predicted_network: number };
export type Forecast = { predicted_request_rate: number; model: string; origin_timestamp: string; target_timestamp: string; baseline_request_rate: number };
export type HistoryPoint = { timestamp: string; actual: number | null; historical: number | null; future: number | null; baseline: number | null };
export type Snapshot = { metrics: Metrics; prediction: Forecast | null; resources: ResourcePrediction | null;
  explanation: Record<string, unknown> | null; history: HistoryPoint[]; errors: string[] };
