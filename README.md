# Bitbrains Resource Provisioning

This project implements the pipeline defined in [projectDescription.md](projectDescription.md). The dashboard displays the saved Bitbrains experiment through Phase 9, including real infrastructure telemetry, simulated request traffic, rule-derived VM requirements, synthetic host placement, and SHAP explanations.

## Run the dashboard

From the project root, run the following commands.

```powershell
cd dashboard
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open [the local dashboard](http://127.0.0.1:5173/). Use the timestamp selector or timeline slider to inspect any of the 1,295 held-out decisions. The six panels share the selected target timestamp. Infrastructure telemetry uses the five-minute-earlier forecast origin. All times are UTC.

The dashboard includes workload and VM-count evaluation tables, host-capacity filtering, VM-placement filtering, and a link to the SHAP summary plot. Data loads from the saved export in `dashboard/public/pipeline/`. The standalone dashboard can run using these files.

## Saved pipeline

```text
fastStorage/2013-8
  -> data/processed
  -> data/synthetic
  -> data/processed/features
  -> LSTM workload forecast
  -> Random Forest VM-count forecast
  -> capacity-aware MDBFD placement
  -> SHAP explanations
  -> dashboard/public/pipeline
```

Source scripts are under `src/data_preprocessing/`, `src/lstm_model/`, `src/rf_model/`, `src/allocation/`, `src/explainability/`, and `src/dashboard/`. The trained weights are in `models/`. Actual predictions, evaluation metrics, placements, and explanations are in `results/`.

The export command `python src/dashboard/export_data.py` joins the saved artifacts by timestamp and validates their alignment. It refuses to overwrite an existing export. The current export has already been generated.

## Build and preview

```powershell
cd dashboard
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 5173
```

The production output is in `dashboard/dist/`, including the saved experiment data. The React UI represents historical experiment replay. Its request rates and latency are simulated, VM-count targets are rule-derived, and host capacities and VM placement demand vectors are synthetic. Decimal display conversions follow the source KB labels.

Full phase execution records, measured results, and limitations are appended to [PHASE_OUTPUT.md](PHASE_OUTPUT.md). Phase 11 final evaluation and the final implementation paper follow the requested review gates.

The earlier live-monitoring backend and services remain in the workspace as legacy scaffold code. Their endpoints and Compose stack use the earlier forecasting design. The Bitbrains dashboard entry point above uses the executed project artifacts.
