# AI-Assisted Resource Provisioning

A capacity-planning and VM-recommendation prototype for on-premises virtualized infrastructure.

The system forecasts workload, compares projected resource demand with a fixed host inventory, estimates VM requirements, places feasible VM requests and explains the VM-count prediction. The dashboard presents these decisions through **Capacity → Prediction → Decision → Explanation**.

The current MVP includes an executed historical-trace experiment and two trained synthetic scheduled-event scenarios. The interface replays saved model inference, placement and explanation outputs for a reproducible presentation.

## Features

- Fixed CPU, memory, network and storage capacity summaries.
- Five-minute-ahead LSTM workload forecasts.
- Random Forest regression for rule-derived VM-count recommendations.
- Resource-pressure signals for capacity review.
- Capacity-aware Multi-Dimensional Best-Fit Decreasing (MDBFD) placement.
- Explicit placement rejections when requests exceed safe host capacity.
- Per-decision SHAP contributions and summary plots.
- Play/pause, replay speed, reset and timeline controls.
- Historical replay and two synthetic stress-test presets.
- Saved evaluation metrics with persistence and schedule-based references.

## Architecture

### Computation pipeline

```mermaid
flowchart TD
    T["Historical infrastructure trace"] --> P["Cleaning and five-minute alignment"]
    P --> A["Disclosed application-metric augmentation"]
    A --> W["Causal windows and chronological splits"]
    E["Generated scheduled events"] --> S["Scenario windows and advance schedule cues"]
    W --> L["Historical LSTM workload forecast"]
    S --> SL["Dedicated scenario LSTM forecast"]
    L --> RF["Historical VM-count Random Forest"]
    SL --> SRF["Dedicated scenario VM-count Random Forest"]
    L --> C["Projected resource demand and capacity review"]
    SL --> C
    RF --> B["Capacity checks and MDBFD placement"]
    SRF --> B
    RF --> X["TreeSHAP explanations"]
    SRF --> X
    C --> O["Aligned saved decision artifacts"]
    B --> O
    X --> O
    O --> D["React dashboard"]
```

### Dashboard runtime

```text
Executed Python pipeline
        |
        v
Saved predictions, placements and SHAP contributions
        |
        v
dashboard/public/pipeline/
        |
        v
React + TypeScript + Vite
        |
        v
Browser replay of aligned decisions
```

The architecture's monitoring and collection layers are represented by the recorded trace in the historical experiment. The current presentation runtime reads exported files directly. Model training and inference happen before export.

The published survey describes RF estimation of CPU, memory and network demand. This implementation uses RF to estimate a policy-derived VM count and computes planning resource pressure through a disclosed workload-to-resource relation. That implementation difference is retained in the experiment record.

## Quick start

### Option A — Portable presentation package

Obtain the generated `CapacityPlanner-Demo.zip` package from the project maintainer. It includes the built dashboard, both scenario presets, historical replay, metrics and verification records.

1. Extract the archive.
2. Run `START_DEMO.cmd` and keep the console open.
3. Open **http://127.0.0.1:5180/**.
4. Select **Scenario: Spike & Recovery** and click **Replay workload**.

Alternatively, run the following command from the extracted folder.

```powershell
python -m http.server 5180 --bind 127.0.0.1
```

The portable package requires Python to serve its files. Node.js and ML dependencies are unnecessary for its saved-output playback.

### Option B — Run from source

The executed development environment used Node.js 22.16.0, npm 10.9.2 and Python 3.13.5.

```powershell
git clone https://github.com/bettercallsoham/AI-assisted-resource-provisioning.git
cd AI-assisted-resource-provisioning
cd dashboard
npm.cmd ci
```

Before starting the UI, restore the generated dashboard data under `dashboard/public/pipeline/`. This directory is intentionally ignored by Git. A fresh clone contains source and recorded results, but needs these exported artifacts to load the replay.

If you have the presentation ZIP, its `pipeline/` directory can be copied into `dashboard/public/pipeline/`.

Required dashboard artifacts include:

```text
dashboard/public/pipeline/
  index.json
  planning.json
  snapshots/
  shap-summary.png
  scenarios/
    spike/
      bundle.json
      shap-summary.png
    surge/
      bundle.json
      shap-summary.png
```

Then start the development server from `dashboard/`.

```powershell
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173/**.

The commands above use `npm.cmd` for Windows PowerShell. On other shells, use `npm`.

## Demo walkthrough

The installed host inventory and modeled request-capacity line remain fixed while demand changes.

| Preset | Presentation behavior | Observations |
| --- | --- | ---: |
| Spike & Recovery | Quiet traffic, sharp rise, high plateau, recovery and a smaller second surge | 94 |
| Sustained Surge | Quiet traffic, gradual rise, prolonged high demand and recovery | 88 |
| Historical replay | Recorded trace-based test-period results | 1,295 |

Each observation represents five simulated minutes. At one step per second, the scenario presets take approximately 94 and 88 presentation seconds.

For the default preset:

1. Start replay and point out the fixed installed capacity.
2. Watch the forecast approach the capacity ceiling around step 18.
3. Explain the changing capacity-review banner.
4. Expand **Short-term VM allocation** to inspect admitted and rejected requests.
5. Open **Why this recommendation?** for resource-pressure calculations and SHAP.
6. Continue through recovery around step 44 and the second surge around step 65.

These indices are zero-based and correspond approximately to elapsed seconds at the default playback speed.

Actual scenario traffic is revealed through the forecast origin while the LSTM line extends one interval ahead. The known event schedule supports anticipation of a planned surge. The realized future traffic and its random noise stay outside model inputs.

## Dataset and provenance

The historical source is the **GWA-T-12 Bitbrains fastStorage trace**, supplied locally as `fastStorage/2013-8/1.csv` through `1250.csv`.

| Property | Observed result |
| --- | --- |
| VM files | 1,250 |
| Raw observations | 11,221,800 |
| Processed observations | 10,312,121 |
| Delimiter | Semicolon, with tab spacing |
| Raw time range | 12 August to 11 September 2013 |
| Nominal sampling | Five minutes |
| Timestamp correction | The header says milliseconds, but stored values represent Unix seconds |

### Real observations and introduced assumptions

| Data | Provenance |
| --- | --- |
| CPU, memory, disk and network measurements | Real infrastructure trace |
| Historical request rate and response latency | Simulated from real CPU/network signals plus seeded noise |
| Required VM count | Rule-derived policy target |
| Physical-host capacities and VM-demand profiles | Synthetic |
| Scheduled-event demo traffic | Generated scenario data |
| Forecasts, placements and SHAP contributions | Computed outputs of the executed models and algorithms |

The cleaning pipeline aligns data to a shared five-minute grid. Cores and provisioned capacities use the maximum within a bin, while usage and throughput use the arithmetic mean. Missing bins remain absent. The output retains contributing-row counts.

The historical VM-count policy is:

```text
effective per-VM capacity = 100 assumed req/s × 70% utilization
required_vms = ceil(simulated_request_rate / 70)
```

The fixed host inventory has 128 assumed heterogeneous hosts. A training-calibrated resource/request relation and a 10% demand buffer yield the modeled request-capacity overlay. Warnings begin at 80%, and placement uses an 85% per-host safe operating ceiling.

## Models and training

### Historical experiment

- Twelve five-minute observations form each one-step input window.
- The split contains 6,040 training, 1,294 validation and 1,295 test examples.
- Feature and target scalers use training data only.
- The initial LSTM has 32 hidden units and uses MSE.
- The selected residual LSTM has 16 units and predicts a correction to current workload.
- Expanding-prefix LSTM fits generate out-of-sample workload features for RF training.
- The original RF uses 300 trees and 12 features.
- A subsequent RF experiment compares 36 configurations across three chronological CV folds, using 46 temporal/context features and a 12-observation gap.

### Scheduled-event experiment

- Dedicated scenario models handle generated demand peaks above the historical workload range.
- The LSTM has 32 units and receives observed workload, scheduled current intensity, scheduled next intensity and recent workload change.
- It trains for 50 epochs and is selected using separate validation events.
- RF training events are separate from LSTM training events.
- The scenario RF has 160 trees and a selected minimum leaf size of 30.
- Entire events use disjoint training, validation, test and presentation seed groups.
- Persistence and known-schedule references accompany the learned-model results.

## Evaluation results

All metrics below are computed from saved predictions. MAE and RMSE use the target's units. MSE uses squared target units. R² is a regression statistic, rather than a classification accuracy percentage.

### Historical workload prediction

Evaluated on 1,295 common test targets. The target is simulated fleet request rate derived from real infrastructure telemetry.

| Predictor | MAE req/s | MSE | RMSE req/s | R² |
| --- | ---: | ---: | ---: | ---: |
| Initial LSTM | 193.902 | 92,075.775 | 303.440 | 0.837683 |
| Residual LSTM | 175.587 | 96,367.296 | 310.431 | 0.830117 |
| Last-value baseline | 181.019 | 101,720.440 | 318.936 | 0.820680 |

The residual model improves MAE, while the initial model retains lower squared error.

### Historical VM-count prediction

Evaluated on the same 1,295 target timestamps.

| Predictor | MAE VMs | MSE | RMSE VMs | R² |
| --- | ---: | ---: | ---: | ---: |
| Original RF | 3.848 | 28.670 | 5.354 | 0.752873 |
| Temporal residual RF | 2.555 | 19.191 | 4.381 | 0.834585 |
| Temporal RF after upward rounding | 2.619 | 19.440 | 4.409 | 0.832433 |
| Last-value capacity rule | 2.590 | 20.942 | 4.576 | 0.819487 |
| Direct LSTM capacity rule | 2.491 | 19.775 | 4.447 | 0.829551 |

The temporal RF improves the original regression result, but its allocation rounding still loses to persistence on MAE. The historical dashboard retains its original aligned model, placement and SHAP artifacts. The temporal candidate is stored as a separate experiment.

### Scenario workload prediction

Evaluated on 2,428 observations from unseen generated events.

| Predictor | MAE req/s | MSE | RMSE req/s | R² |
| --- | ---: | ---: | ---: | ---: |
| Scenario LSTM | 469.259 | 388,714.389 | 623.470 | 0.996468 |
| Last-value baseline | 1,194.249 | 2,907,357.910 | 1,705.098 | 0.973583 |
| Known schedule | 441.510 | 339,035.197 | 582.267 | 0.996919 |

### Scenario VM-count prediction

Evaluated on 2,516 observations from a separate unseen generated-event test bank.

| Predictor | MAE VMs | MSE | RMSE VMs | R² |
| --- | ---: | ---: | ---: | ---: |
| Scenario RF | 5.187 | 47.963 | 6.926 | 0.997363 |
| RF after upward rounding | 5.203 | 48.261 | 6.947 | 0.997347 |
| Last-value capacity rule | 14.764 | 423.363 | 20.576 | 0.976727 |
| Known schedule rule | 5.015 | 45.837 | 6.770 | 0.997480 |

The scenario models beat persistence. The known-schedule references remain stronger, reflecting the substantial information supplied by the advance event plan. Scenario scores and historical scores have different data distributions and evaluation scopes.

Full-precision results and verification records:

- [Historical LSTM results](results/lstm_metrics.json)
- [Residual LSTM results](results/lstm_residual/metrics.json)
- [Historical RF results](results/rf/metrics.json)
- [Temporal RF experiment](results/rf_temporal_v2/metrics.json)
- [Scenario training and metrics](results/mvp_scenarios/metrics.json)
- [Scenario verification](results/mvp_scenarios/verification.json)

## Repository layout

```text
src/
  data_preprocessing/    # Cleaning, augmentation, windows and splitting
  lstm_model/            # Historical workload training and retraining
  rf_model/              # VM-count training and temporal-feature experiment
  allocation/            # Capacity checks and MDBFD
  explainability/        # Historical RF TreeSHAP
  dashboard/             # Export, planning, scenarios, verification and packaging
dashboard/
  src/Planner.tsx        # Current four-stage React interface
  public/pipeline/       # Generated replay artifacts, ignored by Git
  dist/                  # Production build, ignored by Git
results/                 # Recorded metrics, predictions and verification
models/                  # Local trained artifacts, ignored by Git
data/
  processed/             # Local cleaned data and feature windows
  synthetic/             # Generated application fields, fleet series and hosts
fastStorage/2013-8/      # Local source dataset
requirements-ml.txt      # Pinned standalone ML dependencies
backend/                 # Earlier monitoring API scaffold
ml-service/              # Earlier TensorFlow service scaffold
decision-engine/         # Earlier live forecast-integration scaffold
monitoring/              # Earlier Prometheus configuration
workload-generator/      # Earlier local workload service
```

Raw data, generated exports, model binaries, local environments, presentation ZIPs and internal development notes are intentionally excluded through `.gitignore`. Recorded evaluation results remain eligible for version control.

## ML environment and pipeline entry points

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

The pinned environment used Python 3.13.5 and CPU PyTorch. A GPU was unnecessary for the executed experiments.

The following commands describe the generation order for a **clean experimental workspace** containing the source dataset.

```powershell
.\.venv\Scripts\python.exe src/data_preprocessing/bitbrains.py
.\.venv\Scripts\python.exe src/data_preprocessing/synthetic_augmentation.py
.\.venv\Scripts\python.exe src/data_preprocessing/feature_engineering.py
.\.venv\Scripts\python.exe src/lstm_model/train.py
.\.venv\Scripts\python.exe src/lstm_model/retrain.py
.\.venv\Scripts\python.exe src/rf_model/train.py
.\.venv\Scripts\python.exe src/allocation/placement.py
.\.venv\Scripts\python.exe src/explainability/explain_rf.py
.\.venv\Scripts\python.exe src/dashboard/export_data.py
.\.venv\Scripts\python.exe src/dashboard/capacity_planning.py
.\.venv\Scripts\python.exe src/dashboard/scenarios.py
```

Most generation commands deliberately refuse existing output paths. In particular, the initial LSTM trainer rejects an existing root `models/` or `results/` directory, including a checked-out reference-results directory. These are phase entry points, so running the full block directly in a checkout with existing results will stop at the protection guards. Use a separate clean experiment workspace and preserve existing results, or restore the matching saved artifacts for the MVP.

The optional temporal RF experiment has its own versioned outputs:

```powershell
.\.venv\Scripts\python.exe src/rf_model/improve.py
.\.venv\Scripts\python.exe src/rf_model/verify_improved.py
```

To generate custom scenario data using the trained scenario models, choose a new output directory:

```powershell
.\.venv\Scripts\python.exe src/dashboard/scenarios.py --export-only --output-root tmp/custom-scenarios --duration-scale 0.75 --peak-multiplier 1.0 --ramp-exponent 1.2 --noise 0.012
```

This preserves the verified default presets and writes custom output separately.

## Verification

With the required generated data and model artifacts present, run from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s src/dashboard -p "test_*.py" -v
.\.venv\Scripts\python.exe src/dashboard/verify_data.py
.\.venv\Scripts\python.exe src/dashboard/verify_scenarios.py
```

The checks cover capacity-calibration thresholds, chronological alignment, deterministic generation, causal scenario inputs, reloaded-model predictions, metric recomputation, placement safety and SHAP reconstruction.

Both default scenarios exhibit the verified headroom-to-risk-to-headroom sequence, with zero admitted host-capacity violations. The historical export also passed checks across all 1,295 decisions.

The production build and local HTTP delivery were verified. Browser-rendered appearance and click-through verification were unavailable in the execution environment.

## Build and package

From `dashboard/`:

```powershell
npm.cmd run build
npm.cmd run preview -- --host 127.0.0.1 --port 5173
```

The build writes `dashboard/dist/`, including the generated replay data.

From the project root, package a completed build using a new archive name:

```powershell
python src/dashboard/package_mvp.py --output output/CapacityPlanner-Demo-new.zip
```

The packager includes a local launcher, saved results and verification records, and checks ZIP integrity. It refuses to replace an existing archive.

## Docker status

The repository retains Dockerfiles and a Compose stack from the earlier live-monitoring prototype. That stack connects a workload generator, Prometheus, TensorFlow ML service, forecast integration service, Express backend and dashboard.

The active standalone pipeline uses PyTorch and the newer `src/` modules. The Compose services have not been updated or verified as a complete deployment of that pipeline. The dashboard Dockerfile can build the frontend, but the full Compose stack is not the current supported MVP startup path.

Use the portable package or the local frontend commands above. Aligning the inference services, artifact mounts and Compose configuration is a deployment task for a later iteration.

## Limitations and next steps

- **Synthetic targets and infrastructure.** Request traffic, latency, host inventory and VM-count labels rely on disclosed assumptions.
- **Historical RF performance.** Temporal retraining improved regression error, but a consistent allocation-count advantage over persistence remains unproven.
- **Scheduled-event information.** The demo models receive a known event plan. Unexpected unsignaled traffic jumps require other predictive evidence.
- **Historical test reuse.** The historical test period was inspected during development. A fresh independent evaluation period would strengthen generalization claims.
- **Short horizon.** Numeric predictions cover five minutes. Procurement deadlines over weeks or months need longer-horizon validation.
- **Recommendation scope.** The current MVP computes recommendations and simulated placements. Production hypervisor execution and live migration remain integration work.
- **Additional operational evidence.** Energy consumption and SLA outcomes require their own measured experiments.

Natural extensions include paired real application/infrastructure telemetry, measured multi-resource RF targets, longer-horizon models, hypervisor integration, migration-cost modeling and production monitoring.
