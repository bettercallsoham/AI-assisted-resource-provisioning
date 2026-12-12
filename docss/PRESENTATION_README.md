# Capacity Planner - project explanation and three-person presentation

**Presentation order: Raksha -> Soham -> Amey.** This document describes the implementation that actually runs today. Use [commandsLatests.md](commandsLatests.md) for the full executable demo commands and [BITBRAINS_COLAB_GUIDE.md](BITBRAINS_COLAB_GUIDE.md) for the complete training code and graphs.

## Presentation map

| Presenter | Responsibility | What to show |
| --- | --- | --- |
| Raksha | Introduction, motivation, goal, data provenance | Problem statement and dashboard overview |
| Soham | Architecture, measurements, models, resource decisions, live demonstration | Docker services, request graph, CPU/RAM/bandwidth cards, SHAP |
| Amey | Results, interpretation, limitations, future scope, conclusion | Model comparison, before/after tests, honest boundaries |

## Raksha - introduction and motivation

### Suggested opening

“Our project is an AI-assisted capacity-planning prototype for on-premises infrastructure. When incoming demand increases, an operator needs to know whether the application can cope and which resource needs attention. Adding RAM does not necessarily solve a CPU bottleneck, and increasing CPU does not necessarily solve a bandwidth limit.

“We combine short-term request-rate forecasts with actual resource measurements. The dashboard compares measured and predicted requests, then recommends whether to increase application CPU, memory or its bandwidth allowance. It explains both the reason for the resource recommendation and the features behind each model's request forecast.

“For the demonstration, requests go to a real Docker application. It performs computation, allocates actual RAM or transfers real bytes. The traffic is generated under controlled laboratory conditions; the measured request counts, failures and execution times are real.”

### Goal in one sentence

**Forecast incoming application traffic and provide evidence-based resource-increase recommendations before or during a capacity shortage.**

### Dataset explanation

We have two distinct experiment histories. Do not mix their datasets or metrics.

| Experiment | Data | Appropriate claim |
| --- | --- | --- |
| Earlier Bitbrains study | Real per-VM CPU, memory, disk and network traces from 1,250 files | Infrastructure-resource experiments, documented in the archived study |
| Earlier synthetic augmentation | Assumed request-rate/latency formulas based on trace CPU/network plus noise | A disclosed simulation, not measured HTTP ground truth |
| Current live application | Actually counted Docker `/work` arrivals, completion counts, errors and timed p95 latency | Request-rate forecasting under controlled HTTP workloads |

The current request models use the third row. Bitbrains does not contain HTTP request rate or response latency, so those earlier synthetic columns must not be presented as measured application data. The original raw Bitbrains schema has 11 columns including time, not eight. The current live model input has four channels.

### Handoff

“I have explained the problem and the origin of our measurements. Soham will now explain the architecture and show how a request becomes a forecast and a resource recommendation.”

## Soham - architecture and working

### Architecture to explain

```mermaid
flowchart LR
    G[Terminal load generator] -->|Actual HTTP requests| A[Docker application]
    A -->|Received / successful / failed RPS and p95 latency| B[Collector and API]
    A -->|Measured CPU, memory and network counters| R[Resource decision policy]
    B -->|12 closed past seconds| M[LSTM and Random Forest]
    M -->|Future RPS and model-specific SHAP| B
    B -->|Forecast and measured demand| R
    C[Executed CPU load-test profiles] --> R
    R -->|Which resource, target and evidence| D[React dashboard]
    B --> D
    P[Prometheus] -.-> A
    P -.-> B
    P -.-> M
```

### What actually runs in Docker

| Service | Role | Local address |
| --- | --- | --- |
| application | Real computation, RAM cache and payload transfers; resource instrumentation | http://localhost:9000/ |
| backend | Collects telemetry, submits inference jobs and computes recommendations | http://localhost:3000/api/state |
| ml-service | Loads saved LSTM/RF models and computes both explanations | http://localhost:8001/health |
| dashboard | Serves the React interface | http://localhost:5180/ |
| prometheus | Scrapes monitoring endpoints | http://localhost:9090/ |
| loadgen | Temporary container that sends actual requests | Runs while a workload command is active |

Five services stay running. They are containers, not five VMs. The four VM cards are proposed deployment specifications; no physical VM provisioning is claimed.

### Explain the measurement path

“Only calls to `/work` count as workload. Dashboard polling and health checks do not inflate the request rate. The application records closed one-second arrival buckets, successful and failed completions, and measured request latency. CPU and memory come from the application's Linux cgroup; interface bytes and errors come from its network namespace. Payload transfer counters are separate from monitoring traffic.

“Telemetry collection runs independently from model inference. A slow prediction does not stop resource measurements. The UI retains the three resource cards during a missing sample, marks their last confirmed readings as stale, and updates values in place when data returns.”

### Models and training

The two trained models predict **request rate**, not a CPU/RAM/network class.

| Item | LSTM | Random Forest |
| --- | --- | --- |
| Input | 12 seconds x 4 channels: received RPS, successful RPS, failed RPS, p95 latency | Latest RPS, trailing 3-second mean, trailing 12-second mean, change from 3 seconds earlier, recent mean p95 latency |
| Structure | One LSTM layer, 16 hidden units, residual latest-RPS connection, three outputs | 120 trees; chronological CV selects depth and minimum leaf size |
| Model selection | Three learning rates, validation-selected checkpoint, early stopping | Six configurations, three chronological CV folds, 11-row target gap |
| Evaluation | MAE, MSE, RMSE and R² | Same metrics on the same held-out targets |

Four training runs, one validation run and one held-out run provide **528 valid measured seconds**, producing **264 / 66 / 66 supervised windows**. Inputs and targets are separated in time. Windows never cross a run boundary. Scaling uses training observations only. Test results do not select hyperparameters.

The three outputs are three horizons, not three models:

1. RPS in the full one-second interval starting two buckets after the last closed measurement. The immediately following bucket is already in progress.
2. Mean RPS in future buckets +2 through +6.
3. Mean RPS in future buckets +2 through +11.

“The chart's actual line comes from counted arrivals. Its predicted line is a previously issued model output at the matching target timestamp. Late predictions are excluded rather than drawn as timely forecasts. The generator's future schedule is never supplied to the models.”

### What to scale - explain each card

| Resource | Evidence | Recommendation method |
| --- | --- | --- |
| CPU | Utilization of allocated quota, throttled scheduling periods, current/forecast demand, same-workload load-test profiles | Prefer a larger configuration that passed a real test at the required throughput; otherwise clearly label the target as an estimate |
| RAM | Actual working-set fraction and recent memory-pressure events | Warn at 85% utilization or pressure events; derive a 30%-headroom target and round to 64-MiB increments |
| Application bandwidth | Real delivered payload rate, actual requested bytes and an enforced egress allowance | Warn when offered traffic exceeds 85% and delivered utilization reaches at least 80% of that allowance; derive a target with 30% headroom |

The thresholds are explicit engineering policy choices, not learned accuracy values. Memory and bandwidth advice respond to measured pressure. CPU advice can also use the request forecast and measured calibration. Network allowance is software shaping of real transfers; the physical NIC's bandwidth has not been calibrated. No upgrade is applied automatically.

### SHAP explanation

“Selecting a model selects its explanation. Random Forest has exact interventional SHAP over five historical features. LSTM has exact grouped SHAP over four input types, each covering all twelve past seconds. The training-background prediction plus the signed contributions reconstructs the displayed request forecast. Positive means the input raises predicted RPS; negative means it lowers it.

“SHAP explains why the request model produced its number. It does not prove a feature caused a real-world outcome and does not itself diagnose which hardware resource must be increased.”

### Live demonstration sequence

Start the stack and open the dashboard using the command guide. Run one workload at a time.

1. Quiet CPU traffic: show measured RPS, forecast and no increase recommendation.
2. CPU workload at 18 RPS: show CPU pressure and the suggested 0.75 -> 1.5 vCPU allocation. Apply the allocation manually and repeat.
3. Restore defaults. Allocate the real 200-MiB cache: show RAM pressure and the suggested limit. Repeat with the suggested larger limit.
4. Restore defaults. Transfer 256-KiB payloads at 3 RPS under the 2-Mbps application allowance. Increase that allowance to the displayed target and repeat.
5. Switch between LSTM and RF and explain their corresponding SHAP bars.

The complete commands and reset procedure are in commandsLatests.md. Changing application settings recreates its container, so counters reset and a fresh 12-second history is needed. Memory/network workloads are new application behaviors outside the CPU-task training distribution; their request forecasts are marked experimental.

### Handoff

“The demonstration shows the measurement-to-recommendation pipeline. Amey will now explain the measured results and the limits of what these experiments establish.”

## Amey - evaluation, limitations and future scope

### Main forecasting result

Held-out next-full-second request-rate evaluation, **66 test windows**:

| Model | MAE (req/s) | MSE ((req/s)²) | RMSE (req/s) | R² |
| --- | ---: | ---: | ---: | ---: |
| Random Forest | 1.372138 | 7.678927 | 2.771088 | 0.796744 |
| LSTM | 1.464087 | 7.765820 | 2.786722 | 0.794444 |
| Persistence | 1.075758 | 8.287879 | 2.878868 | 0.780626 |
| Moving average | 3.020202 | 24.964647 | 4.996463 | 0.339203 |

“Random Forest achieved the lowest RMSE and highest R² among these four predictors, while persistence achieved the lowest MAE. Improvements in RMSE are modest. We therefore claim a working prototype and report mixed forecasting results, rather than claiming the models beat every baseline.”

The isolated reproduction completed all three LSTM trials (81/82/83 epochs, selected checkpoints 66/67/68). Its computed scores reproduce the reference results to floating-point precision. Actual learning curves and evaluation figures are in `ml-service/results/colab_reproduction_20261211/figures/`. Colab source is provided to reproduce the experiment; a hosted Colab session has not been executed by the agent.

### Resource-upgrade feasibility results

Accepted controlled run: `ml-service/results/resource_unseen_20261211_220700/verification.json`.

| Experiment | Before | Applied upgrade | After |
| --- | --- | --- | --- |
| CPU, 18 RPS | 15 failed / 450 requests; p95 262.785 ms | 0.75 -> 1.5 vCPU | 0 failed / 450; p95 47.190 ms |
| RAM, real 200-MiB cache | Peak working set 89.235% of limit | 256 -> 384 MiB | Peak working set 56.989%; warning cleared |
| Network payloads | 49 failed / 75; p95 4067.205 ms | Application allowance 2 -> 9 Mbps | 0 failed / 76; p95 227.791 ms |

All seven cases, including the quiet control and three before/after pairs, passed the declared expected-state check. The run sent **1,227 requests**. These are short controlled intervention cases, not a production classifier accuracy study. Only **66 available on-time forecast pairs** were captured across these cases; detailed metrics with baselines are saved, and missing/late predictions are not counted as correct. The first weaker verification run was preserved and rejected in its audit file.

### Limitations to say explicitly

1. **Small controlled dataset.** We have measured generated HTTP traffic, not broad production-user behavior. Overlapping windows are correlated.
2. **Modest forecast benefit.** Persistence wins MAE. R² around 0.797 is not “79.7% scaling accuracy.”
3. **Different tasks.** LSTM/RF forecast requests. CPU/RAM/network selection is a disclosed policy; there is no trained three-class resource predictor.
4. **Distribution shift.** Memory/network workloads differ from the CPU tasks used for model training. Their request forecasts are experimental; measured resource pressure remains meaningful.
5. **Network scope.** We tested application egress allowance, not physical NIC saturation or a hardware bandwidth upgrade.
6. **No infrastructure automation claim.** Recommendations do not provision VMs or verify physical-host spare capacity. The four VM cards are proposed configurations. Earlier BFD experiments are archived, not part of the current live execution path.
7. **No SLA guarantee.** Short tests, partial forecast coverage and fixed calibration do not prove production reliability. Stale measurements are labeled and must not be treated as an all-clear.

### Future scope

- Collect longer independent application sessions and untouched external test traffic.
- Train and evaluate future CPU, memory and network demand directly alongside request demand, with per-resource baselines.
- Use calibrated uncertainty ranges, sustained-warning policies and precision/recall/lead-time evaluation on independent bottleneck episodes.
- Test other applications, service types and hardware; measure physical link capacity and topology.
- Add actual host inventory, capacity feasibility and VM placement before integrating approved provisioning or migration.
- Recalibrate after application changes and monitor model/data drift.

### Suggested conclusion

“Our implementation demonstrates real Docker workload measurement, two evaluated request forecasters, model-specific SHAP and resource-specific recommendations. Controlled before/after tests show that the suggested allocations can address the measured bottlenecks. The results support feasibility; broader datasets and independent evaluation are needed before production or accuracy-superiority claims.”

## Short answers for questions from the examiner

| Question | Answer |
| --- | --- |
| Is the traffic fake? | Its schedule is controlled by a generator. Actual HTTP requests are sent; received counts, resource usage and response times are measured. |
| Are the current RPS labels from Bitbrains? | No. Current request models use measured Docker HTTP data. Bitbrains and synthetic augmentation are separate earlier experiments. |
| What CPU parameter can be increased? | Allocated CPU quota/cores, expressed here as vCPU allocation; not a fabricated GHz prediction. |
| Can you foresee a completely unexpected spike? | Not reliably before any evidence arrives. The future generator schedule is withheld, and measured-overload safeguards also operate. |
| Why include a naive baseline? | It shows whether model complexity actually adds value. Persistence beats our learned models on held-out MAE. |
| Does SHAP select which resource to upgrade? | No. SHAP explains RPS models. Resource advice comes from measured pressure and declared policy. |
| Does a larger memory limit guarantee lower latency? | No. Our memory experiment shows reduced working-set pressure, not a universal latency improvement. |
| Did you train on CPU/RAM/network test cases? | No. The saved request models stayed fixed during the seven resource tests. |
| Are there four real VMs? | No. Those are proposed specs; the live stack runs containers. |
| Why is validation error lower than training error in the graphs? | The training runs include different and more varied load regimes. A lower validation error is possible; it is not proof of leakage or superior production performance. Splits and train-only scaling are recorded. |

## Units and terms

RPS means requests per second. MAE is mean absolute error; MSE is mean squared error; RMSE is its square root; R² is a regression goodness-of-fit score. MiB measures memory, Mbps measures millions of bits per second, and vCPU here refers to a container CPU quota/allocation. A forecast is a learned future estimate; a resource target is a policy-derived allocation; a benchmark is an actually executed test. Keep those claims separate.

## Files to open during preparation

- `commandsLatests.md`: complete live-demo commands.
- `BITBRAINS_COLAB_GUIDE.md` and `ml-service/colab/Bitbrains20_Colab.zip`: share both for the real-resource Colab experiment.
- `CODE_GUIDE.md`: the current folder map and file-by-file code explanation.
- `ml-service/results/live_requests_v1/metrics.json`: original held-out scores.
- `ml-service/results/colab_reproduction_20261211/`: executed training reproduction, CSV tables and real graphs.
- `ml-service/results/resource_unseen_20261211_220700/`: accepted resource feasibility test, raw snapshots, client logs and baseline comparisons.
- `PHASE_OUTPUT.md`: append-only execution record.


## Source layout after cleanup

Use CODE_GUIDE.md to open the actual service-owned source. The backend is now Python in `backend/backend_service/`; live inference/training is in `ml-service/ml_service/`; data, weights and results are under `ml-service/`. The Bitbrains ZIP retains its self-contained notebook source names. The new 20-VM Bitbrains subset has separate CPU/RAM/network scores under `ml-service/results/bitbrains20_colab_verified_20261211/`; do not present the live RPS table above as those resource-model results.
