import assert from "node:assert/strict";
import test from "node:test";
import { buildHistory } from "./orchestration.js";

function live() {
  const start = Date.parse("2026-10-27T05:00:00Z");
  const request_history = Array.from({ length: 14 }, (_, index) => ({ timestamp: new Date(start + index * 5000).toISOString(), value: index + 1 }));
  return { current_metrics: null, request_history,
    historical_predictions: [
      { timestamp: request_history[12].timestamp, predicted: 12.5, baseline: 6.5 },
      { timestamp: request_history[13].timestamp, predicted: 13.5, baseline: 7.5 },
    ],
    predicted_workload: { origin_timestamp: request_history[13].timestamp,
      target_timestamp: new Date(start + 14 * 5000).toISOString(), predicted_request_rate: 14.5,
      baseline_request_rate: 8.5, model: "lstm" }, resources: null, explanation: null, errors: [] };
}

test("historical predictions align with observed targets and future stays future", () => {
  const points = buildHistory(live());
  assert.equal(points[11].historical, null, "no prediction before 12 inputs");
  assert.deepEqual([points[12].actual, points[12].historical], [13, 12.5]);
  assert.deepEqual([points[13].actual, points[13].historical], [14, 13.5]);
  assert.deepEqual([points[14].actual, points[14].future, points[14].baseline], [null, 14.5, 8.5]);
});

test("missing intervals remain explicit gaps", () => {
  const response = live();
  response.request_history.splice(6, 1);
  const points = buildHistory(response);
  assert.equal(points[6].actual, null);
  assert.equal(points[6].historical, null);
});

test("rejects invalid future timestamp and prediction", () => {
  const response = live();
  response.predicted_workload.target_timestamp = response.predicted_workload.origin_timestamp;
  assert.throws(() => buildHistory(response), /future forecast alignment/);
  response.predicted_workload.target_timestamp = "2026-10-27T05:01:10Z";
  response.predicted_workload.predicted_request_rate = Number.NaN;
  assert.throws(() => buildHistory(response), /future forecast alignment/);
});
