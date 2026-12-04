import { Router } from "express";
import { getSnapshot, metrics } from "../services/orchestration.js";

export const api = Router();
api.get("/health", (_request, response) => response.json({ status: "healthy", service: "backend" }));
api.get("/metrics", async (_request, response) => response.json(await metrics()));
api.get("/state", async (_request, response) => response.json(await getSnapshot()));
api.get("/prediction", async (_request, response) => response.json((await getSnapshot()).prediction));
api.get("/explanation", async (_request, response) => response.json((await getSnapshot()).explanation));
