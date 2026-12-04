# Bitbrains Resource Provisioning

This project implements the pipeline defined in [projectDescription.md](projectDescription.md). The dashboard displays the saved Bitbrains experiment through Phase 9, including real infrastructure telemetry, simulated request traffic, rule-derived VM requirements, synthetic host placement, and SHAP explanations.

## Run the dashboard

From the project root, run the following commands.

```powershell
cd dashboard
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open [the local dashboard](http://127.0.0.1:5173/). The default presentation preset is **Scenario: Spike & Recovery**. Click **Replay workload** at one step per second. Quiet traffic rises sharply, holds above capacity, recovers, and experiences a second smaller surge. The recommendation changes from available headroom to capacity-review guidance and returns to headroom as the forecast recedes. The full preset has 94 five-minute observations and takes about 94 presentation seconds.

The selector also provides **Scenario: Sustained Surge** (88 observations) and **Historical replay** (1,295 saved test-period decisions). Pause, reset, seek or change playback speed at any time. The page follows Capacity, Prediction, Decision and Explanation. All times are UTC.

The dashboard keeps the fixed installed capacity visible above the main workload chart. A modeled request-capacity overlay and resource-pressure analysis support capacity review. Expand the short-term allocation, host fleet, model performance and SHAP sections for details. About / Methodology documents provenance, the five-minute horizon and the scenario assumptions. Data loads from the saved export in `dashboard/public/pipeline/`.

## Present the MVP

1. Select Spike & Recovery, leave speed at one step per second, and click Replay workload.
2. At roughly step 18, point to the LSTM forecast approaching or crossing the fixed ceiling and the changing capacity-review banner.
3. Expand Short-term VM allocation to show that demand can be rejected while host utilization remains within its safe limits.
4. Click Why this recommendation to inspect resource pressure and the RF's SHAP contributions.
5. Continue through recovery around step 44 and the second surge around step 65.

These are clearly labeled simulated scheduled-event scenarios. Their dedicated LSTM receives past observations and a known scheduled-intensity signal. Realized future traffic/noise is withheld. Actual inference, RF allocation, placement and SHAP have been executed and saved for reproducible playback.

Scenario RF test MAE is 5.187 VMs versus 14.764 for persistence on unseen generated events. The schedule-only rule remains a strong reference at 5.015 MAE. Scenario LSTM MAE is 469.259 req/s versus persistence at 1,194.249 and the known schedule at 441.510. These scores describe synthetic scheduled events. Historical mode retains the original experiment and its documented RF limitations.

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

Then run `python src/dashboard/capacity_planning.py` to compute the fixed modeled request ceiling and per-decision planning signals. This output has also been generated. Its calibration uses training-period observations and the assumed host inventory. The command refuses to overwrite existing planning outputs.

Run `python -m unittest discover -s src/dashboard -p 'test_*.py' -v` to verify capacity calibration and advisory thresholds, and `python src/dashboard/verify_data.py` to verify the underlying saved dashboard export.

## Scenario models and verification

The scenario models are saved in `models/scenario_lstm.pt` and `models/scenario_rf.joblib`. Their separate training, validation, test and presentation events use disjoint seed groups. Actual metrics and forecasts are in `results/mvp_scenarios/`.

```powershell
.\.venv\Scripts\python.exe src/dashboard/verify_scenarios.py
```

To train and export the scenario pipeline in a fresh output workspace, use `.\.venv\Scripts\python.exe src/dashboard/scenarios.py`. It refuses to overwrite existing scenario artifacts. Install the standalone ML environment with `python -m pip install -r requirements-ml.txt` if needed.

For custom durations, intensity, ramp steepness and noise, reuse the trained models and choose a new output directory.

```powershell
.\.venv\Scripts\python.exe src/dashboard/scenarios.py --export-only --output-root tmp/custom-scenarios --duration-scale 0.75 --peak-multiplier 1.0 --ramp-exponent 1.2 --noise 0.012
```

Custom output is stored separately. The default dashboard presets retain the verified 94- and 88-step versions.

## Build and preview

```powershell
cd dashboard
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 5173
```

The production output is in `dashboard/dist/`, including the saved experiment data. The React UI represents historical experiment replay. Its request rates and latency are simulated, VM-count targets are rule-derived, and host capacities and VM placement demand vectors are synthetic. Decimal display conversions follow the source KB labels.

Full phase execution records, measured results, and limitations are appended to [PHASE_OUTPUT.md](PHASE_OUTPUT.md). Phase 11 final evaluation and the final implementation paper follow the requested review gates.

The earlier live-monitoring backend and services remain in the workspace as legacy scaffold code. Their endpoints and Compose stack use the earlier forecasting design. The Bitbrains dashboard entry point above uses the executed project artifacts.
