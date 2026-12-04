"""Live monitoring and forecast integration service."""

from fastapi import FastAPI, HTTPException

from integration import IntegrationError, run_ml_pipeline

app = FastAPI(title="Forecast Integration")


@app.get("/health")
def health() -> dict:
    return {"status": "healthy"}


@app.get("/forecast/live")
def live_forecast() -> dict:
    try:
        return run_ml_pipeline()
    except (IntegrationError, ValueError, KeyError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
