# Code walkthrough - what each folder and file does

## The explanation to start with

“Each folder owns one responsibility. The application executes real work. The load generator sends requests. The backend collects measurements and decides what needs scaling. The ML service owns training, inference, datasets, weights and evaluation results. The dashboard displays these outputs, and Prometheus monitors the services.”

The outer `ml-service/` name is a service directory. Its inner `ml_service/` is a Python package: Python imports use underscores, not hyphens. The same pattern applies to the other Python services.

## Folder map

```text
project/
  application/
    application_service/       real HTTP application and resource measurements
  backend/
    backend_service/           collector, API and resource recommendation policy
      tests/                   collector and policy regression tests
  ml-service/
    ml_service/                inference and model/training source
      preprocessing/           actual Bitbrains CSV cleaning
      resource_capacity/       Bitbrains CPU/RAM/network forecasting
    data/
      raw_bitbrains/2013-8/    original 1.csv ... 1250.csv
      processed/               cleaned observations and subset arrays
      live_requests/           measured Docker request dataset
    models/                    active live models and verified Bitbrains subset models
    results/                   current metrics, histories, predictions and graphs
    colab/                     shareable Bitbrains20_Colab.zip
    research_archive/          earlier datasets/models/results, not active runtime inputs
    requirements.txt           Python training dependencies
  workload-generator/
    workload_generator/        actual HTTP load client
  dashboard/
    src/                       React components and styles
    test/                      stable-resource-panel regression
  monitoring/                  active Prometheus configuration
  docker/                      shared Python runtime/inference Dockerfile
  scripts/                     supported startup and integration-verification tools
  docs/                        survey/reference research documents
  archive/                     verified retired source/notes and historical exports
  docker-compose.yml          starts and connects the services
  run.py                      local Python module launcher
  README.md                   quick start and scope
  CODE_GUIDE.md               this explanation
  commandsLatests.md          all live workload/upgrade/reset commands
  BITBRAINS_COLAB_GUIDE.md    eight-cell real Bitbrains notebook workflow
  PRESENTATION_README.md     Raksha -> Soham -> Amey speaking guide
  PHASE_OUTPUT.md            append-only execution history
  projectDescription.md      original user-authored scope, preserved unchanged
```

`__init__.py` files identify Python packages. `__pycache__`, `node_modules`, `.venv` and `dist` are generated/runtime dependency folders; they are ignored by Git. Do not explain them as model algorithms.

## 1. Start with docker-compose.yml

Open `docker-compose.yml` first. It explains the actual running architecture:

| Service | Purpose | Port |
| --- | --- | --- |
| application | Execute real requests and collect resource counters | 9000 |
| ml-service | Load LSTM/RF and return request forecasts plus SHAP | 8001 |
| backend | Collect telemetry, call the ML API and expose decisions | 3000 |
| dashboard | Serve the website | 5180 |
| prometheus | Collect monitoring metrics | 9090 |
| loadgen | Temporary generator container started by a workload command | None |

Explain `command` as the program a container starts, `ports` as local access, `volumes` as read-only model/result mounts, and `healthcheck` as readiness verification. CPU/RAM and application bandwidth settings are declared lab allocations. These services are containers, not four provisioned VMs.

`docker/Dockerfile` supplies a lightweight standard-library runtime for application/backend/loadgen and a CPU PyTorch/sklearn inference image for ML. It copies only service source; datasets and model binaries do not enter the image build context. `.env` is local and private; `.env.example` describes the portable configuration. The current dependency-cache target is local to this workstation; a fresh machine must use the documented registry-install target or supplied artifacts.

## 2. application/application_service - what generates the measurements

| File | What it contains | How to explain it |
| --- | --- | --- |
| `app.py` | HTTP routes, received/success/error counters, one-second buckets, measured latency and four concurrent work slots | “This is the actual application being tested. Only `/work` counts as workload.” |
| `resources.py` | Linux cgroup v1/v2 CPU quota/use/throttling, working memory/limit/events, interface bytes/errors, rolling resource samples | “These values are read from actual container counters, not generated utilization percentages.” |
| `workloads.py` | Real expiring RAM cache, shared payload-egress limiter and actual transfer counters | “We create controlled CPU, RAM or bandwidth pressure so we can test the recommendation.” |

In `app.py`, walk through `do_GET`, workload admission, actual work, completion counters and `snapshot`. The default CPU task computes PBKDF2 hashes. Memory requests retain a real bounded cache. Network requests transfer real payload bytes under an enforced **application** allowance. Physical NIC capacity is not measured.

`/health`, `/telemetry`, `/metrics` and the homepage do not inflate the `/work` count. Timestamps are anchored to a monotonic clock to reduce wall-clock-jump errors.

## 3. workload-generator/workload_generator/load.py - the requests

This is the client, not the forecasting model. `send()` performs real HTTP requests and measures client response duration. `run()` schedules open-loop load, bounds concurrent requests, counts successful/failed responses, and reports measured client p95. CLI options choose CPU, RAM or network work and constant, gradual or surprise traffic.

The generator knows its own future rate schedule. That schedule is **not sent to the models**. The models receive only measured history. A new seed creates new controlled traffic; it does not prove production generalization.

## 4. backend/backend_service - measurements become a recommendation

| File | Important functions | Responsibility |
| --- | --- | --- |
| `api.py` | `collect`, `predict_pending`, `state`, `Handler` | Poll the real application, submit latest-only model jobs, retain timely forecasts, expose dashboard APIs |
| `scaling.py` | `recommend` | Choose CPU, RAM, application bandwidth or no increase; provide target and evidence |
| `tests/test_collection.py` | Blocked-inference regression | Prove a slow model cannot block resource collection |
| `tests/test_scaling.py` | Resource policy cases | Verify CPU, RAM, network, unknown-capacity and unavailable-telemetry behavior |

Explain these functions in this order:

1. `collect()` reads closed request buckets and resource counters from the application. It runs independently of inference.
2. `predict_pending()` sends the latest twelve closed buckets to the ML service. Old queued jobs are replaced rather than building an inference backlog.
3. Forecast issuance is recorded before its target interval; late forecasts are counted and excluded from timely history.
4. `state()` aligns actual/predicted timestamps, checks freshness and selects the current model output.
5. `recommend()` combines applicable demand/calibration with actual resource pressure and explicit headroom rules.
6. `Handler` serves `/api/state`, `/api/metrics`, `/api/capacity` and health endpoints.

The main APIs are read-only. The dashboard does not automatically apply resource changes.

### What decides which resource needs an increase?

CPU advice uses real quota utilization/throttling and same-workload calibration; a tested larger allocation is preferred. RAM advice uses 85% working-set pressure or pressure events and estimates a 30%-headroom target rounded to 64 MiB. Bandwidth advice requires measured offered payload demand and actual utilization of a declared application allowance; its target also includes 30% headroom. These thresholds are policy choices, not learned resource-classification accuracy.

## 5. ml-service/ml_service - models and live inference

| File | Contents |
| --- | --- |
| `inference.py` | `/predict` HTTP endpoint, model loading, history validation, normalization, LSTM/RF inference and SHAP reconstruction checks |
| `model.py` | `RequestLSTM`, four-channel window conversion, five RF lag/rolling features, exact RF SHAP and grouped LSTM SHAP |
| `train.py` | Measured Docker-data preparation, chronological run splits, LSTM training, RF temporal CV, baselines, full metrics and artifact saving |
| `plots.py` | Real learning curves, actual/predicted plots, baseline comparison, calibration and residual figures |

Open `model.py` to explain the LSTM: twelve seconds of four measured channels enter a 16-unit LSTM; a linear head and historical residual connection produce three future request-rate outputs. RF uses historical rates, averages, change and latency. The horizons are next full second, future five-second mean and future ten-second mean.

Open `train.py` to explain learning: build input/answer pairs, fit normalization on training only, run batches, calculate error, call backward/optimizer updates, select on validation, evaluate once on held-out data and save weights/metrics. CPU execution is still actual training. Random Forest fitting builds decision trees; it does not train with neural-network epochs.

These models predict **requests per second**. Their SHAP values explain request forecasts. They are not a trained CPU/RAM/network classifier and are not trained from Bitbrains request labels.

## 6. ml-service/ml_service/resource_capacity - real Bitbrains training

This is the offline real-resource experiment supplied to Colab.

| File | Responsibility |
| --- | --- |
| `../preprocessing/bitbrains.py` | Verify real CSV headers/delimiter, correct timestamp interpretation, clean five-minute bins without imputation |
| `colab_subset.py` | Read raw IDs 1..20, preserve hashes/audit, create four complete-case five-VM groups and `groups.npz` |
| `domain.py` | Shared resource LSTM, resource/calendar features, RF lag/rolling features, three forecast horizons |
| `train_shared.py` | Chronological splits, group normalization, LSTM candidates, fold-local RF CV, baselines, model selection, saving predictions and metrics |
| `metrics.py` | MAE, MSE, RMSE, R2 and batched model evaluation |
| `colab_plots.py` | Actual validation learning curves, resource forecast traces and baseline comparisons |
| `planning.py` | Explicit resource-capacity/headroom calculation; configured capacities are assumptions unless measured separately |

Targets are actual CPU MHz, used memory KB and combined network RX+TX KB/s at +5/+15/+30 minutes. No synthetic RPS or latency is generated. The accepted 20-VM run uses 2,400 train / 800 validation / 1,200 test examples. It is a subset study; do not describe those scores as training on every VM or on every possible observation window.

The portable ZIP in `ml-service/colab/` is a preserved self-contained snapshot. Its notebook uses internal `src/...` paths supplied by that ZIP. Those are **Colab paths**, not missing local folders. Local training source has the service-owned paths above. Follow BITBRAINS_COLAB_GUIDE.md unchanged inside the notebook.

## 7. What is under ml-service/data, models and results?

### Data

- `data/raw_bitbrains/2013-8/`: all 1,250 original per-VM CSVs, preserved.
- `data/processed/`: earlier cleaned real VM CSVs plus the verified subset preparation. Keeping cleaned data does not mean every row trained the model.
- `data/live_requests/`: actual measured Docker run CSVs, clean split manifest and collection logs. These support live request-rate models.

Raw data are immutable evidence. Never turn missing resource observations into fake zero demand or call generated request schedules measured ground truth.

### Models

- `models/live_requests_v1/lstm.pt`: deployed LSTM weights.
- `models/live_requests_v1/rf.joblib`: deployed Random Forest.
- `models/live_requests_v1/metadata.json`: training normalization, feature/target definitions and provenance.
- `models/live_requests_v1/shap_background.npy`: RF training-background feature rows.
- `models/live_requests_v1/lstm_shap_background.npy`: LSTM temporal training backgrounds.
- `models/bitbrains20_colab_verified_20261211/`: separately trained real-resource models and metadata; these do not silently replace the live RPS models.

### Results

- `results/live_requests_v1/metrics.json`: original held-out request-rate scores; `test_predictions.csv` is the underlying prediction table.
- `results/live_requests_v1/resource_scaling_benchmark.json`: actually executed CPU-quota interventions.
- `results/bitbrains20_colab_verified_20261211/`: CPU/RAM/network metrics, training history, prediction CSVs, cleaning provenance, independent checks and graphs.
- `results/resource_unseen_20261211_220700/`: accepted seven-case resource experiment, before/after counters and baseline comparisons.
- `results/colab_reproduction_20261211/`: actual isolated request-model reproduction and its graphs.
- `results/ui_refresh_fix_20261211/`: real telemetry-availability regression evidence.

JSON contains machine-readable results; CSV contains inspectable observations/predictions; PNG/PDF contains figures; NPZ contains numerical arrays. None is a substitute for training source or model weights.

## 8. dashboard - what each frontend file does

| File | Purpose |
| --- | --- |
| `index.html` | Browser entry document |
| `src/main.tsx` | Mount React and global styles |
| `src/App.tsx` | Select the active live dashboard |
| `src/LiveRequests.tsx` | Fetch APIs, choose LSTM/RF, render request chart, capacity banner, counters, SHAP and proposed VM cards |
| `src/ResourceDecisions.tsx` | Stable CPU/RAM/bandwidth cards with safe numeric formatting and stale labels |
| `src/resourceSnapshot.ts` | Retain last-confirmed measurements during missing samples without calling them fresh |
| `src/demo.css` | Shared base layout and typography; retained because the active app imports it |
| `src/live.css` | Live-page, resource-card and responsive styles |
| `src/vite-env.d.ts` | Type declarations for the build tool |
| `test/resource-panel.mjs` | Cold-start/missing/recovery regression for the three resource cards |
| `package.json` / `package-lock.json` | Frontend scripts and dependency versions |
| `tsconfig.json` / `vite.config.ts` | TypeScript build and API proxy settings |
| `nginx.conf` / `Dockerfile` | Serve the built app and forward `/api` to the backend in Docker |

Polling updates React values in place. It is not a full browser reload. Resource cards remain mounted during a missing sample, with a clear stale-data status.

## 9. Supporting folders and scripts

`monitoring/live-prometheus.yml` is the only active scrape configuration. `docs/Survey_paper.pdf` is the original reference; `docs/research/` retains older paper material and is not the current live accuracy record.

| Script | Use |
| --- | --- |
| `start-demo.ps1` | Find Docker, start/build the stack, show service status |
| `verify_live.py` | Actual HTTP, measured-source checks, future-schedule rejection and forecast/SHAP verification; new result folder per run |
| `verify_resources.py` | Seven new quiet/CPU/RAM/bandwidth before/after cases; restore original settings |
| `summarize_resource_verification.py` | Independently audit a completed accepted resource run and add baseline comparisons |
| `verify_panel_live.py` | Briefly pause/resume ML while checking resource telemetry continues |
| `benchmark_scaling.py` | CPU-allocation calibration; refuses to overwrite the saved calibration |

`run.py` adds the service package folders to Python's local import path. It is launch plumbing, not model training logic. Docker sets equivalent paths through `PYTHONPATH`.

Example local unit tests:

```powershell
.venv\Scripts\python.exe run.py unittest backend_service.tests.test_collection backend_service.tests.test_scaling -v
node dashboard/test/resource-panel.mjs
```

Example new local Bitbrains training run (use a fresh name):

```powershell
.venv\Scripts\python.exe run.py ml_service.resource_capacity.colab_subset --raw-dir ml-service/data/raw_bitbrains/2013-8 --output ml-service/data/processed/my_bitbrains20
.venv\Scripts\python.exe run.py ml_service.resource_capacity.train_shared --data-dir data/processed/my_bitbrains20 --models-dir models/my_bitbrains20 --results-dir results/my_bitbrains20 --train-origins 600 --validation-origins 200 --test-origins 300 --fold-local-normalization
.venv\Scripts\python.exe run.py ml_service.resource_capacity.colab_plots --results-dir ml-service/results/my_bitbrains20
```

The resource trainer resolves its arguments relative to the ML service root; preparation/plot tools accept the explicit workspace paths shown. Existing output folders are protected from overwrite.

## 10. What was removed and what was archived?

The inactive Node backend, old ML/decision-engine/workload implementations, central legacy `src/` tree, replay frontends, obsolete monitoring configs, one-off report generators, duplicate paper extraction and caches were removed from the active tree. A verified `archive/legacy-code-and-notes.zip` preserves 132 source/note files before cleanup. User notes and the old Docker Colab guide are inside that archive. Earlier data/models/results are under `ml-service/research_archive/`; historical exports are under `archive/deliverables/`.

No dataset or scientific evidence was classified as disposable. The cleanup manifest records paths and checks. All 1,250 raw CSVs remain present, the 20-VM subset hashes match recorded originals, and the live LSTM/RF/RF-background match the preserved delivered artifact. See CLEANUP_REPORT.md for the actual removal summary and post-migration checks.

## Recommended speaking order while showing code

1. Raksha opens README.md, states the problem and distinguishes real Bitbrains data from measured Docker request data.
2. Soham opens docker-compose.yml, then application `app.py`, backend `collect/state/recommend`, ML `model.py` and dashboard `LiveRequests.tsx`.
3. For the Colab question, show the Bitbrains guide, `colab_subset.py`, `train_shared.py`, then its saved `metrics.json` and graphs.
4. Amey shows baseline comparisons, the actual before/after resource results and the limitations in PRESENTATION_README.md.

Do not say the current RPS forecasters were trained on Bitbrains, that the proposed VM cards are provisioned VMs, that SHAP proves causality, or that a regression R2 is scaling-classification accuracy.
