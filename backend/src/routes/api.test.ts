import assert from "node:assert/strict";
import test from "node:test";
import express from "express";
import { api } from "./api.js";

test("monitoring API exposes no provisioning routes and never invents a forecast on outage", async () => {
  const nativeFetch = globalThis.fetch;
  globalThis.fetch = async input => {
    const url = String(input);
    if (url.endsWith("/forecast/live")) return new Response("forecast offline", { status: 503 });
    if (url.includes("localhost:9090")) return Response.json({ data: { result: [] } });
    return nativeFetch(input);
  };
  const app = express(); app.use(express.json()); app.use("/api", api);
  const server = app.listen(0);
  const address = server.address(); assert.ok(address && typeof address !== "string");
  const base = `http://127.0.0.1:${address.port}/api`;
  try {
    const state = await (await nativeFetch(`${base}/state`)).json();
    assert.equal(state.prediction, null);
    assert.equal(state.resources, null);
    assert.equal(state.history.length, 0);
    assert.equal(state.metrics.timestamp, "");
    assert.ok(state.errors.length);
    for (const path of ["/proposals", "/infrastructure", "/placement", "/decision", "/demo/start"])
      assert.equal((await nativeFetch(`${base}${path}`)).status, 404, path);
    assert.equal((await nativeFetch(`${base}/health`)).status, 200);
  } finally { globalThis.fetch = nativeFetch; server.close(); }
});
