# Phase output log

## 2026-12-03 — Phase 1: Scoping, codebase audit, and direct dataset inspection

### What I did

- Read the complete project description in `projectDescription.md` (the file exists under this casing; there is no `PROJECT_DESCRIPTION.md`). Treated its Sections 1–7 as the intended design. Did not edit it.
- Inventoried repository files and read the existing ML, integration, backend, dashboard, collection, Compose, evaluation, and documentation paths. Ran `rg --files`, targeted `Get-Content` and `rg` searches, and `git -c safe.directory=E:/AIProvisioning/ai-resource-provisioning status --short`.
- Inspected all `fastStorage/2013-8/*.csv` files with a read-only Python `csv.reader` scan (`delimiter=';'`, whitespace stripped). Counted headers, row widths, numeric/empty/nonfinite cells, per-file rows, timestamp bounds and adjacent intervals. Checked an actual conflicting duplicate in `2.csv`.
- No code, data, model, or result was created, deleted, trained, or changed in this phase. This log is the only new output.

### Existing implementation against the proposed architecture

- **Implemented for the earlier live-monitoring prototype:** FastAPI workload generator and Prometheus instrumentation; collection scripts and stored short sessions; a five-second live request-rate flow; a TensorFlow/Keras LSTM trainer, saved LSTM/scaler, prediction API and chronological evaluation; three scikit-learn RF resource regressors (CPU, memory, network), saved artifacts, inference API; per-prediction TreeSHAP explanations; Express backend; React/Vite dashboard showing telemetry, request forecast, RF resource forecasts, and explanations. There are tests and exploratory evaluation reports for those paths. These are real existing components, but their target and data source differ from the project description.
- **Missing for this project:** reproducible ingestion/cleaning of the Bitbrains files into `data/processed/`; documented synthetic request rate and latency into `data/synthetic/`; derived required-VM-count labels and synthetic physical-host capacities; LSTM training on the inspected Bitbrains-based pipeline; an RF trained to predict **VM count**; capacity-aware allocation; Best-Fit Decreasing placement and host-before/after outputs; SHAP for the VM-count RF with a saved summary plot; VM requirement, host capacity, and placement dashboard panels; the end-to-end evaluation and `results/` artifacts. The target `src/`, `models/`, `results/`, and `data/processed/` / `data/synthetic/` layout does not yet exist at the root.
- **Existing mismatch/broken or incomplete paths:** `ml-service/training/train_lstm.py` forecasts `request_rate` from the unrelated 5,000-row `final_dataset.csv`; its saved metrics omit MSE and a side-by-side baseline. `ml-service/training/train_random_forest.py` targets next CPU/memory/network rather than required VM count; its metrics omit MSE and baselines. Its RF training features use a saved LSTM fitted on overlapping training rows, while test rows are out of sample (documented upstream feature mismatch in `ml-service/evaluation/REPORT.md`). Existing artifacts in `ml-service/models/` therefore are not evidence for the new task. `ml-service/preprocessing.py` assumes the old six-column comma CSV schema, not the semicolon Bitbrains schema. The current `decision-engine` only integrates live forecasts; no placement route or allocation algorithm is active. The backend test explicitly expects provisioning routes to return 404. The dashboard has a demo-value fallback and hard-coded metrics from the old dataset; it does not provide the six requested provisioning panels. Compose references `ml-service/data/sample_metrics.csv` for the ML service and requires previously saved ignored model artifacts for useful inference. The old `final_dataset.csv` has unverified source lineage per its existing evaluation report; do not treat it as the Bitbrains raw data.
- **Existing working-tree state:** many modified and deleted tracked files, plus untracked files including `fastStorage/` and `projectDescription.md`, were present before this phase. I did not cause or revert those changes. In particular, Git already showed tracked `decision-engine/capacity.py`, `placement.py`, and related provisioning files as deleted; that is an existing state, not a Phase 1 cleanup decision.
- **Reference gap:** no original survey paper PDF/DOCX or other paper file was found in the workspace. Section 6 asks for BFD “exactly per the paper's scoring formula”; that formula cannot yet be verified from a supplied source.

### Direct Bitbrains dataset findings

| Check | Measured result |
| --- | --- |
| Files | 1,250 files named `1.csv` through `1250.csv`, no missing numeric IDs; total 1,246,581,540 bytes |
| Format | Semicolon separated with tabs/spacing after separators; one uniform 11-column header; all 11,221,800 data rows have 11 fields |
| Rows per VM file | Minimum 5, maximum 23,692 |
| Global raw timestamp range | 2013-08-12 13:40:46 to 2013-09-11 13:39:58 UTC, interpreting the stored numbers as Unix **seconds** |
| Sampling | Nominal 300 seconds (5 minutes); 9,463,104 of 11,220,550 adjacent per-file intervals are exactly 300 s. Also 324,430 are 301 s, 56,435 are 299 s, 7,378 are 600 s, and other irregular intervals occur. 1,246 files have at least one non-300 s interval. |
| Duplicate timestamps | 452,577 zero-second adjacent intervals across 122 files; no descending timestamp intervals. A checked example in `2.csv` has the same timestamp with different memory and network values, so duplicates cannot be assumed identical. |
| Missing/invalid | Zero empty cells, nonnumeric cells, nonfinite numeric cells, negative numeric cells, or malformed-width rows found across the scan. This does **not** mean the time series is complete: gaps and duplicate timestamps require explicit handling. |

The exact source columns are `Timestamp [ms]`, `CPU cores`, `CPU capacity provisioned [MHZ]`, `CPU usage [MHZ]`, `CPU usage [%]`, `Memory capacity provisioned [KB]`, `Memory usage [KB]`, `Disk read throughput [KB/s]`, `Disk write throughput [KB/s]`, `Network received throughput [KB/s]`, and `Network transmitted throughput [KB/s]`. Units above are the source header's units, not independently calibrated measurements. The timestamp header says `[ms]`, but values near `1,376,314,846` advance by about `300` and map to August–September 2013 as **seconds**; treating them as milliseconds would be erroneous. Observed `CPU usage [%]` reaches 186.6, and cores/capacity fields can be zero; preprocessing must not silently clip or divide by zero.

### Issues, deviations, and next approval

- Phase 1 combines the requested code audit with direct dataset inspection, although Section 6 repeats dataset inspection in Phase 3. The Phase 3 preprocessing work has **not** begun.
- The description's requested uppercase filename differs from the actual `projectDescription.md`; it was read as supplied and left untouched.
- No new evaluation metrics are reported because no model was trained or evaluated on this dataset in Phase 1. Earlier model numbers belong to the unrelated prototype and are not carried forward as project results.
- **Before Phase 2:** approval of this Phase 1 report is required by the requested phase gate. Phase 2 must first present a concrete per-file cleanup proposal and obtain separate explicit confirmation before deleting anything. The original survey/paper or its BFD scoring formula will also be needed before Phase 8 can claim an exact implementation.

### How to verify this phase

Read this log and `projectDescription.md`; inspect `fastStorage/2013-8/1.csv` and `2.csv` directly. The audit was read-only and did not run model training, BFD, or SHAP, since those belong to later approved phases.

## 2026-12-03 — Phase 2: Approved cleanup

### What I did

- Re-inventoried the workspace and Git status after the user moved the root `final_dataset.csv`. Presented a per-file deletion list and obtained explicit approval before deletion.
- Verified every proposed deletion was an existing file inside this workspace. Ran PowerShell `Remove-Item -LiteralPath` on the approved files. The sandbox denied deletion of the first tracked evaluation file after the two CSVs were removed; reran the remaining 20 approved deletions with elevated permission and completed them.
- Removed the obsolete `METRICS_DATA` sample-file environment reference from `docker-compose.yml`. Removed the dashboard's generated demo history/forecast and hard-coded old evaluation numbers from `dashboard/src/App.tsx`. Updated `README.md` and `documentation.md` to describe the current scaffold, remove old model-result claims, and remove links to deleted evaluation reports.
- Checked the removed files were absent, scanned retained docs/UI/Compose for the approved obsolete references, counted the 1,250 preserved Bitbrains CSVs, ran `git diff --check`, and built the dashboard with `npm.cmd run build`.

### Removed files and reasons

| File(s) removed | Reason |
| --- | --- |
| `ml-service/data/final_dataset.csv`, `ml-service/data/sample_metrics.csv` | Previous dataset and sample; neither is the Bitbrains source for this project. The user had already moved the separate root `final_dataset.csv`; I did not move or delete that root file. |
| `ml-service/evaluation/audit_data.py`, `baseline_results.json`, `corrected_pipeline.py`, `corrected_results.json`, `data_audit.json`, `evaluate.py`, `evaluate_forecast_session.py`, `FORECAST_ALIGNMENT.md`, `legacy_results.json`, `PROTOCOL.md`, `REPORT.md`, `test_evaluation.py` | Evaluation code, outputs, tests, and narrative for the old request-rate/resource targets and old dataset, not VM-count provisioning results. All listed names were under `ml-service/evaluation/`. |
| `ml-service/models/lstm_metrics.json`, `lstm_model.keras`, `lstm_scaler.joblib`, `rf_cpu.joblib`, `rf_memory.joblib`, `rf_network.joblib`, `rf_metrics.json`, `rf_scaler.joblib` | Trained artifacts and metrics for the old dataset and three resource-target RF models. All listed names were under `ml-service/models/`; the model binaries were ignored by Git. |

Total: **22 approved file deletions**. Retained source modules remain available as a scaffold; the old training/inference paths are not project results and must be adapted in later phases. Existing unrelated uncommitted edits and deletions noted in Phase 1 were not reverted or attributed to this cleanup.

### Resulting starting structure

```text
project-root/
  projectDescription.md        # supplied source of truth, untouched
  PHASE_OUTPUT.md              # append-only phase log
  fastStorage/2013-8/          # 1.csv ... 1250.csv, untouched real source
  data/raw/                   # existing live measurements, retained separately
  data/collection/            # existing monitoring collection scaffold
  ml-service/                 # retained ML source, tests, empty data/models and old evaluation cache
  decision-engine/            # retained integration scaffold
  backend/ dashboard/         # retained React/Express frontend stack
  workload-generator/ monitoring/
```

This is a sane **starting point** for Section 5, with the real source isolated and the obsolete training data/results removed. It is not yet the target Section 5 structure: Phase 3 will create `data/processed/` and the new preprocessing implementation; later phases will create `data/synthetic/`, root `models/`, `results/`, allocation, SHAP output, and the six-panel dashboard. The existing React frontend is retained under Section 4's allowance to continue an in-progress frontend.

### Verification, issues, and deviations

- `npm.cmd run build` passed (`tsc -b` and Vite; 1,510 modules transformed). The first build was blocked when the sandbox denied Vite's removal of old generated `dashboard/dist` assets; the elevated rerun succeeded. Vite emitted a bundle-size advisory, not a build failure.
- `git diff --check` passed; Git displayed line-ending conversion warnings for existing working-tree files. No obsolete demo fallback, hard-coded old evaluation metric, removed report link, or removed Compose sample-file reference remained in the checked retained files.
- `docker compose config --quiet` could not run because `docker` is not installed or on PATH in this execution environment. No container or end-to-end runtime claim is made.
- The retained `ml-service/main.py` and old training scripts still default to the removed `final_dataset.csv`; their legacy training endpoints are currently unusable and are documented as such in `README.md`. Replacing those active source paths is work for the later preprocessing/model phases, not a completed Phase 2 model implementation. Old live resource inference is also unavailable until replacement models exist.
- No project model was trained, no metric was computed on Bitbrains data, and no BFD or SHAP run was performed in this cleanup phase.

### What needs approval before the next phase

The user must review and approve Phase 2 before Phase 3 preprocessing begins, as required by Section 6. The original survey paper or its BFD scoring formula is still needed before Phase 8 can reproduce that formula exactly.

## 2026-12-04 — Phase 3: Dataset inspection and preprocessing

### What I actually did

- Rechecked the 1,250 Bitbrains `fastStorage/2013-8/` inputs and investigated clock alignment and duplicate records. The common first timestamp is `1376314846` for 1,159 files; the other files have later starts. Sampled VMs showed repeated timestamps with different measurements, so the pipeline merges records rather than dropping duplicates arbitrarily.
- Checked the Python environment (`python -c "import pandas,numpy"`); pandas was unavailable, and Python 3.11 could not start in this environment. Used Python 3.13's standard `csv` library so that the phase could still be executed on every file. Checked available disk space with `shutil.disk_usage` before writing output.
- Implemented `src/data_preprocessing/bitbrains.py` and ran `python src/data_preprocessing/bitbrains.py --source fastStorage/2013-8 --output data/processed`. The command completed successfully for all 1,250 files. It refuses an existing output directory to prevent accidental overwrites.
- Independently read all written CSVs to check the schema, VM IDs, finite nonnegative numbers, strictly increasing timestamps, five-minute alignment, and reconciliation of `source_rows` with the raw-row total. Checked a conflicting duplicate bin in VM 2 directly against the source values. No model training or synthetic augmentation was run.

### Cleaning and resampling rule

- The source header `Timestamp [ms]` is mislabeled for these values. The parser treats them as Unix **seconds**, and emits both `timestamp_seconds` and UTC ISO timestamps.
- Map each raw timestamp to its nearest 300-second bin anchored at `2013-08-12T13:40:46Z` (`1376314846`). An exact halfway tie maps to the later bin. This shared trace grid accommodates the observed 299/300/301-second drift and intermediate records. The maximum observed alignment distance was 150 seconds.
- Within a VM/bin, take the **maximum observed** CPU cores, provisioned CPU MHz, and provisioned memory KB; take the arithmetic **mean of real observed rows** for CPU usage, memory usage, disk throughput, and network throughput. `source_rows` records how many raw rows entered each bin. These are aggregation rules over real records, not synthetic measurements.
- Keep only observed bins. Do not interpolate missing periods, clip CPU percentages above 100, or change source units. The output labels preserve MHz, KB, KB/s, and percent as stated in the source header. These units have not been independently calibrated.

### Real outputs and measured counts

| Output/check | Actual result |
| --- | ---: |
| Raw source VM files processed | 1,250 |
| Raw source rows consumed | 11,221,800 |
| Per-VM processed CSV files in `data/processed/` | 1,250 |
| Processed observed five-minute rows | 10,312,121 |
| Raw rows collapsed into existing bins | 909,679 |
| Bins containing more than one raw row | 460,927 |
| Raw adjacent duplicate timestamps | 452,577 |
| Absent bins between each VM's first and last observed bin | 21,016 (not filled) |
| First processed UTC timestamp | 2013-08-12 13:40:46 |
| Last processed UTC timestamp | 2013-09-11 13:40:46 |
| Total output bytes, including summaries and manifest | 1,396,732,363 |
| Output verification failures | 0 malformed-width, empty, misaligned, unordered, negative, or nonfinite rows |

Created `src/data_preprocessing/bitbrains.py`, `data/processed/1.csv` through `1250.csv`, `data/processed/per_vm_summary.csv`, and `data/processed/manifest.json`. The manifest records the schema, units, aggregation policy, raw/processed totals, and timestamps. The per-VM summary records row counts, duplicate counts, merged bins, gaps, and timestamp ranges for each VM. Verification also confirmed that processed `source_rows` sum to 11,221,800.

### Issues, failures, deviations, and next approval

- The Section 4 pandas/numpy preference was not used in this phase because pandas is not installed in the accessible Python 3.13 environment. This did **not** prevent execution; the standard-library implementation completed and its outputs passed the full CSV verification. Later ML phases will still need their declared ML dependencies available.
- The 150-second nearest-bin boundary is an explicit processing choice for intermediate records. Records at that boundary can be assigned to the later bin; the raw files remain untouched for alternative analyses. Aggregating conflicting records loses within-bin variation, which is why `source_rows` and per-VM counts are retained.
- One ad hoc duplicate-bin check initially failed because the verification snippet compared the raw transmitted-network field to the processed received-network field. Correcting that field index made the independent check pass; no processing code or output was changed.
- No missing **cells** were observed in Phase 1's full raw scan, but this phase confirmed 21,016 unfilled **time bins** across VM spans. There is no synthetic request rate, latency, VM-count label, or host table yet; those belong to Phase 4.
- Phase 4 synthetic augmentation requires the user's phase gate approval. The formulas and assumptions will be documented and their outputs labeled synthetic or rule-derived. The original survey's BFD formula is still needed before Phase 8.

### How to run and verify

Inspect `data/processed/manifest.json` and `data/processed/per_vm_summary.csv`, then compare a processed VM CSV such as `data/processed/2.csv` to its raw file. The preprocessing command above is intentionally non-overwriting, so rerunning it requires an explicit decision about the existing output directory; no overwrite was performed in this phase.

## 2026-12-04 — Phase 4: Synthetic augmentation and rule-derived VM labels

### What I actually did

- Read the processed-data manifest and the project description's real-versus-simulated plan. Checked output space before generating files. Inspected a first-row sample across the 1,250 processed VMs to choose disclosed simulation scales.
- Implemented `src/data_preprocessing/synthetic_augmentation.py`. Ran `python src/data_preprocessing/synthetic_augmentation.py --processed data/processed --output data/synthetic` to completion on all processed VM files. The script refuses to overwrite an existing `data/synthetic/` directory.
- Independently streamed the 1,250 generated per-VM files alongside all 1,250 processed inputs. Verified matching VM IDs and timestamps, finite nonnegative simulated values, zero latency when simulated rate is zero, fleet request sums and request-weighted latency, every VM-count label against the stated rule, and all 128 host rows. Ran `python -m py_compile src/data_preprocessing/synthetic_augmentation.py` and `git diff --check`; both passed (Git displayed line-ending advisories for existing files).

### Exact disclosed formulas and assumptions

For each processed real VM observation, let `C` be its real CPU usage percentage and `N` be real network received plus transmitted throughput in KB/s. A deterministic per-VM random stream uses seed `20261204 + vm_id`.

- **Simulated request rate (req/s):** `base = 0.35*C + 0.08*sqrt(N)`; `request_rate = max(0, base + Gaussian(0, 0.10*base + 0.25))`. If `C = N = 0`, request rate is set to zero. The Gaussian's second parameter here is its standard deviation, in req/s.
- **Simulated response latency (ms):** for positive simulated request rate, `latency_base = 15 + 0.5*C + 0.4*sqrt(N)` and `latency = max(1, latency_base + Gaussian(0, 0.025*latency_base + 2.5))`. For zero request rate, latency is zero. The Gaussian's second parameter is its standard deviation, in ms.
- **Fleet simulated workload:** sum of simulated per-VM request rates at each observed five-minute timestamp. Fleet latency is the simulated request-rate-weighted average; no request rate means zero latency. Fleet real CPU, memory, disk, and network columns are sums of processed **real** VM measurements and are explicitly named `_real_sum`.
- **Rule-derived required VM count:** `ceil(fleet_simulated_request_rate / (100 assumed req/s per VM * 0.70 target utilization))`, equivalently `ceil(rate / 70)`. It is an operational assumption derived from simulated traffic, **not measured ground truth** or the number of VMs actually present in Bitbrains.
- **Synthetic physical hosts:** 128 assumed hosts in repeating large/medium/small profiles. Large: 64 cores, 172,800 MHz, 1,073,741,824 KB memory, 16,384 GB storage, 1,250,000 KB/s network. Medium: 48 cores, 129,600 MHz, 805,306,368 KB memory, 12,288 GB storage, 625,000 KB/s network. Small: 32 cores, 86,400 MHz, 536,870,912 KB memory, 8,192 GB storage, 312,500 KB/s network. There are 43 large, 43 medium, and 42 small hosts. These capacities are wholly assumed; Bitbrains contains no host inventory or storage-capacity measurements.

### Actual outputs and computed counts

| Output/check | Actual result |
| --- | ---: |
| Per-VM synthetic metric CSV files | 1,250 under `data/synthetic/vm_metrics/` |
| Simulated VM observation rows | 10,312,121, matching processed rows |
| VM rows with zero simulated requests | 2,643,642 |
| Fleet time-series rows | 8,641 in `data/synthetic/fleet_timeseries.csv` |
| Rule-derived required VM count | Minimum 1; maximum 104; mean 51.77294294641824 |
| Simulated fleet request-rate range | 0.437824908166188 to 7,262.779807977942 req/s |
| Synthetic host rows | 128 in `data/synthetic/hosts_synthetic.csv` |
| Total `data/synthetic/` output size | 477,738,463 bytes |
| Request base versus generated request-rate correlation | 0.9928765737088352 on every 200th VM row (51,561 sampled rows); this confirms the intended construction, not predictive skill |

Created `data/synthetic/manifest.json` with formulas, seed, labels, counts, and flags explicitly denying measured-ground-truth status for the VM count and hosts. The independent read-back found no mismatch in row pairing, fleet aggregates, labels, zero-rate latency, host IDs, or numeric validity.

### Issues, deviations, and next approval

- The coefficients, noise, 100 req/s assumed per-VM capacity, 70% threshold, and host inventory are **simulation assumptions**, not Bitbrains observations. Their values are fixed and disclosed, but any later model score on these targets measures reproduction of this synthetic rule, not real provisioning accuracy.
- No pandas/numpy was used because the accessible Python environment lacks pandas; the standard-library implementation ran to completion. Later phases will need appropriate ML libraries for training.
- The generated fleet target is based on summed per-VM synthetic requests. The RF in Phase 7 must use a causal LSTM forecast of that workload and current infrastructure features; it must not train on the target interval's actual future request rate as a feature.
- Phase 5 feature engineering and chronological splitting requires the user's phase gate approval. No LSTM or RF was trained in this phase, and no BFD or SHAP outputs were produced. The original survey's BFD scoring formula is still needed before Phase 8.

### How to run and verify

Inspect `data/synthetic/manifest.json`, `fleet_timeseries.csv`, `hosts_synthetic.csv`, and a per-VM file such as `vm_metrics/2.csv`. The command above generates the outputs from `data/processed/` and intentionally refuses to overwrite them on a later run without an explicit decision.

## 2026-12-04 — Phase 5: Feature engineering and chronological splitting

### What I actually did

- Read the 8,641-row synthetic fleet time series and its manifest. Confirmed it is a continuous ordered five-minute grid; checked that each rule-derived VM-count label equals `ceil(simulated_fleet_request_rate / 70)`.
- Implemented `src/data_preprocessing/feature_engineering.py` and ran `python src/data_preprocessing/feature_engineering.py --source data/synthetic/fleet_timeseries.csv --output data/processed/features`. It completed and refuses to overwrite existing feature output.
- Built causal 12-observation (one-hour) windows for a one-step, five-minute-ahead simulated fleet request-rate target. The LSTM input shape is `12 × 7`: current/past simulated request rate, real fleet CPU usage MHz, real fleet memory usage KB, real network received and transmitted KB/s, simulated request-weighted latency, and number of observed VM rows. Each window ends at the forecast origin and its target is the next timestamp.
- Included the origin-only, unscaled infrastructure context for the later RF VM-count model, plus the **rule-derived target label** at the target timestamp. The actual future request rate is stored as the LSTM evaluation target, **not** as an RF input. Also stored last-value and trailing-12-mean naive forecast values for Phase 6 evaluation.
- Split examples by target time into 70% train, 15% validation, and the remainder test, without shuffling. Validation and test inputs may use earlier observed history from a prior segment, as a real one-step forecast can.
- Fitted per-feature population mean/std scalers only on unique rows that are usable as **training inputs** through 2013-09-02 13:50:46 UTC. Fitted the LSTM target scaler only on training targets through 2013-09-02 13:55:46 UTC. No validation or test target entered either fit.
- Independently read all output CSV rows and checked their exact target/origin timestamps, unique ordered target assignment, all 84 scaled window cells against the original fleet values and stored training scalers, both naive forecast fields, all RF origin fields, the scaled and raw target, and the VM-count label. All 8,629 examples passed.

### Files and actual computed results

Created `src/data_preprocessing/feature_engineering.py`, `data/processed/features/train.csv`, `validation.csv`, `test.csv`, and `manifest.json` (16,776,584 total bytes). The manifest records the source SHA-256 `e1f7cbcbbed269f0bd9d14582c8afe43b99b1110a69a01812db59bec59bf2129`, feature order, scalers, split boundaries, and explicit synthetic/derived-target status.

| Segment | Examples | Target UTC range | Mean simulated request rate (req/s) | Mean rule-derived VM count |
| --- | ---: | --- | ---: | ---: |
| Train | 6,040 | 2013-08-12 14:40:46 to 2013-09-02 13:55:46 | 3,842.842497259079 | 55.402317880794705 |
| Validation | 1,294 | 2013-09-02 14:00:46 to 2013-09-07 01:45:46 | 3,601.623280907811 | 51.97217928902627 |
| Test | 1,295 | 2013-09-07 01:50:46 to 2013-09-11 13:40:46 | 2,396.0579789112044 | 34.731274131274134 |

The full test target VM-count range is 7–67, versus 1–104 in training. These are properties of the **synthetic/rule-derived** time series, not measured provisioning outcomes.

### Issues, failures, deviations, and next approval

- No execution failure occurred. Phase 5 used the Python standard library because pandas remains unavailable in the accessible interpreter; all feature CSVs were actually generated and fully checked.
- The test period has a materially lower mean simulated request rate than training. Later reported model metrics must be interpreted as performance on this fixed chronological shift, and model/baseline comparisons must use the same 1,295 test targets.
- The windows overlap across split boundaries by design, but no future target is included in an input window or scaler fit. RF training in Phase 7 still needs causal LSTM predictions for its `predicted_workload` feature; using in-sample predictions for training and out-of-sample predictions for test would repeat the old pipeline mismatch.
- Phase 6 LSTM **actual training**, full MAE/MSE/RMSE/R² metrics, and same-row naive baseline comparison require the user's phase gate approval. No model was trained or evaluated in this phase. The accessible Python environment currently lacks the needed ML libraries; Phase 6 must install or otherwise access them and report any genuine execution barrier rather than claiming unrun training.

### How to run and verify

Inspect `data/processed/features/manifest.json` and the three split CSVs. The command above rebuilds these from the saved fleet CSV only if the output directory is absent; it intentionally refuses to overwrite existing feature results without an explicit decision.

## 2026-12-04 — Phase 6: LSTM workload prediction

### What I actually did and commands run

- Checked the ambient Python runtime: PyTorch, TensorFlow, NumPy, scikit-learn, and pandas were absent. Created a project-local virtual environment with `python -m venv .venv` and added `.venv/` to `.gitignore`.
- Ran `.\\.venv\\Scripts\\python.exe -m pip install numpy torch`. The initial sandboxed attempt failed with Windows socket error 10013, preventing package-index access. Retried with elevated permission; installation completed. Confirmed NumPy 2.5.5, PyTorch 2.15.0+cpu, and `torch.cuda.is_available() == False`. A GPU was unnecessary for this dataset.
- Implemented `src/lstm_model/train.py` and ran `.\\.venv\\Scripts\\python.exe src/lstm_model/train.py --features data/processed/features --models models --results results` to completion. Trained a single-layer 32-unit PyTorch LSTM with a linear output, 12 × 7 input, batch size 64, chronological non-shuffled batches, Adam learning rate 0.001, weight decay 0.0001, gradient clipping, fixed seed 42, validation early stopping (patience 8), and a maximum of 60 epochs. The best validation checkpoint was at epoch 30; training stopped after epoch 38. The training and validation data were exactly the frozen Phase 5 splits.
- Evaluated the saved best checkpoint once on the same 1,295 held-out Phase 5 test targets as two naive forecasts: last observed value and trailing-12-observation mean. Predictions were inverse scaled to simulated req/s and negative outputs clamped to zero. No test labels were used for fitting or checkpoint selection.
- Independently reloaded `models/lstm_workload.pt`, inferred all 1,295 test windows again, and recomputed all metrics from `results/lstm_test_predictions.csv`. The saved/reloaded predictions matched within 0.00025 req/s (float32 rounding), and all saved metric fields recomputed. `git diff --check` passed with pre-existing line-ending advisories.

### Actual test metrics (1,295 identical target rows; units are simulated req/s)

| Predictor | MAE | MSE | RMSE | R² |
| --- | ---: | ---: | ---: | ---: |
| Trained LSTM | 193.9018795254946 | 92,075.77476249804 | 303.4399030491838 | 0.8376827279870681 |
| Naive last value | 181.019204877644 | 101,720.43973160115 | 318.9364195754401 | 0.8206804740141683 |
| Naive trailing 12 mean | 397.02078217017396 | 295,855.6992949922 | 543.9261891975714 | 0.47844598491936075 |

The LSTM's MAE is **7.116744688254683% worse** than the best naive baseline (last value), although its MSE, RMSE, and R² are better. This is the measured result; no across-the-board improvement is claimed. The target is a **simulated** fleet request rate derived from real Bitbrains CPU/network measurements, so these numbers do not establish real application-traffic forecasting accuracy.

### Produced files and limits

- `src/lstm_model/train.py`: executable training/evaluation pipeline, including a non-overwrite guard for existing root `models/` or `results/` directories.
- `models/lstm_workload.pt` (24,093 bytes): trained best-checkpoint weights. `models/lstm_metadata.json`: architecture, feature order, seed, library versions, training-only scalers, and checkpoint selection.
- `results/lstm_metrics.json`: the exact metrics above and baseline comparison. `results/lstm_test_predictions.csv`: all 1,295 actual simulated targets, LSTM predictions, and naive predictions. `results/lstm_training_history.csv`: all 38 train/validation epoch losses.
- `.gitignore`: ignores the project-local `.venv/` dependency installation.

The earlier `ml-service` live inference endpoints still use the old prototype's model format and have not been integrated with this PyTorch artifact. Integration belongs to later phases; this phase's trained model and evaluation are standalone and executed. No Random Forest, BFD, or SHAP result was produced here.

### What needs input or approval before the next phase

The user must review and approve this Phase 6 result before Phase 7. Phase 7 needs causal, out-of-sample LSTM workload forecasts for RF training features; in-sample predictions from this fitted checkpoint would recreate the previous stacked-model mismatch. The RF target remains a disclosed rule-derived VM count, not observed ground truth.

### How to verify

Read `results/lstm_metrics.json`, `results/lstm_test_predictions.csv`, and `models/lstm_metadata.json`. The training command above executed successfully; it intentionally refuses to overwrite the existing model/results directories on rerun without an explicit decision.

## 2026-12-04 — Phase 6 retraining for absolute error

Ran `\.venv\Scripts\python.exe src/lstm_model/retrain.py` on the frozen Phase 5 splits. Three CPU LSTMs learned a correction to last value using chronological batches and Smooth L1 loss. Lowest validation MAE selected the 16-unit model at epoch 11 (beta 0.05, validation MAE 140.516609). Reloaded the winning weights for evaluation on all 1,295 test windows. Saved the checkpoint in `models/lstm_residual.pt`, all trial scores and test metrics in `results/lstm_residual/metrics.json`, and aligned forecasts in `results/lstm_residual/predictions.csv`.

| Predictor | MAE | MSE | RMSE | R² |
| --- | ---: | ---: | ---: | ---: |
| Residual LSTM | 175.587232 | 96367.295900 | 310.430823 | 0.830117 |
| Previous LSTM | 193.901880 | 92075.774762 | 303.439903 | 0.837683 |
| Last value | 181.019205 | 101720.439732 | 318.936420 | 0.820680 |
| Trailing mean | 397.020782 | 295855.699295 | 543.926189 | 0.478446 |

The new checkpoint improves absolute error while the previous checkpoint retains the best squared error. Targets are simulated fleet requests per second. The earlier test result motivated the redesign, so this comparison reuses a previously inspected period. Review the results before Phase 7. To verify the stored outputs without retraining, run `Get-Content results/lstm_residual/metrics.json`.

## 2026-12-04 — Phase 7 Random Forest VM-count prediction

Implemented and executed `src/rf_model/train.py` using the project virtual environment. Installed scikit-learn 1.9.1 and joblib after the sandbox blocked package downloads and an elevated retry succeeded.

Three expanding LSTM fits used 2,000, 3,300, and 4,600 training examples to forecast the subsequent blocks. Prefix-only input and residual scaling used earlier observations. This produced 4,040 out-of-sample workload forecasts for RF training. The first 2,000 examples provided warm-up history. Each fold used the selected 16-unit residual architecture and 11 epochs. Those hyperparameters had been selected on the shared validation period, which limits the independence of validation scores. Validation and test workload features came from the saved residual LSTM. RF inputs combine that workload forecast with the 11 current infrastructure/context features. Future workload is used only for deriving the evaluation label.

Trained three 300-tree forests with minimum leaf sizes 2, 8, and 20. Validation MAE selected leaf size 20 at 2.1657028610240774 VMs. Saved `models/rf_vm_count.joblib`, `results/rf/metrics.json`, and `results/rf/test_predictions.csv`. Reloaded the saved forest, reproduced all 1,295 test predictions, and independently recomputed MAE, MSE, and R² using scikit-learn.

| Predictor | MAE | MSE | RMSE | R² |
| --- | ---: | ---: | ---: | ---: |
| Random Forest | 3.84824981586424 | 28.670309065448595 | 5.354466272696897 | 0.7528725703288853 |
| Last-value capacity rule | 2.58996138996139 | 20.942084942084943 | 4.576252281297977 | 0.819486995697281 |
| Trailing-mean capacity rule | 5.690347490347491 | 60.78996138996139 | 7.79679173698781 | 0.47601308120490604 |
| LSTM forecast capacity rule | 2.491119691119691 | 19.774517374517373 | 4.446854773265861 | 0.8295509950522113 |

All targets are the disclosed rule-derived VM counts based on synthetic request rates. The RF underperformed the last-value and direct-LSTM rules on every reported metric. This fixed chronological period was inspected during earlier LSTM development, which limits generalization claims. These outcomes are retained as measured.

Run `\.venv\Scripts\python.exe src/rf_model/train.py` to execute the pipeline in a workspace without the existing RF output paths. It refuses to overwrite them. Inspect the saved metrics and aligned prediction CSV for verification. Phase 8 requires review of this result and the original survey's BFD scoring formula, still absent from the supplied workspace.

## 2026-12-04 — Phase 8 Capacity-aware allocation and MDBFD placement

Read the supplied eight-page Survey_paper.pdf. Page 7 describes minimum residual Euclidean capacity slack across resources. The paper leaves normalization, sort order and tie rules unspecified. Its RF predicts CPU/RAM/network demands, whereas the project description requires VM-count regression. This implementation follows the project description and discloses the demand-vector construction below. Earlier phases also use standardization and a residual Smooth L1 LSTM, differing from the survey's min-max scaling and MSE objective.

Implemented src/allocation/placement.py and executed it with the project virtual environment. The run consumed all 1,295 saved RF test forecasts and the 128 synthetic hosts. For feasible host h and VM demand d, the score is the sum over CPU/RAM/network of ((remaining_h - d) / safe_capacity_h)^2. Minimizing this has the same result as minimizing its square root. The normalization is an implementation choice. Feasible active hosts are preferred, followed by inactive hosts. VMs sort by descending dominant demand normalized by the largest host capacity. Ties use stable VM/host IDs.

Safety capacity is 85% of each host capacity and demand includes a 10% buffer. Each snapshot requests ceil(RF VM-count prediction) VMs. CPU, memory and network totals use the current real fleet measurements multiplied by the ratio of predicted to current simulated request rate, clamped to [0.5, 2]. Rotating weights 0.5, 1 and 1.5 partition those totals into synthetic heterogeneous VM profiles. Each VM assumes 20 GB of storage. Storage is checked for feasibility separately from the survey's CPU/RAM/network objective. Disk throughput remains excluded because a corresponding host I/O capacity is unavailable.

| Actual output | Result |
| --- | ---: |
| Independent snapshots | 1,295 |
| Requested VM instances across snapshots | 48,148 |
| Placed VM instances | 48,148 |
| Capacity rejections | 0 |
| Capacity violations | 0 |
| Minimum active hosts | 2 |
| Maximum active hosts | 37 |
| Mean active hosts | 14.492664092664093 |

Created results/placement/metrics.json, vm_placements.csv, snapshot_summary.csv and host_utilization.csv. Before utilization is the empty synthetic cluster for each independent snapshot. After utilization records placement usage for every host. These before/after tables characterize independent packing scenarios. Energy consumption, SLA effects and migration counts require additional models and were not computed.

Independently reconstructed usage from all 48,148 saved placements and matched all 165,760 host-utilization rows. All 663,040 CPU/memory/network/storage capacity checks passed. An intentionally oversized synthetic VM was explicitly rejected by the algorithm.

Run .venv/Scripts/python.exe src/allocation/placement.py to execute in a workspace without an existing results/placement directory. The script refuses overwriting existing placement outputs. Inspect the saved metrics, per-snapshot counts and allocation records for verification. The preceding RF underperforms its simple baseline, so placement feasibility is evidence of the allocator's behavior under assumed demands rather than proof of accurate required capacity.

Phase 9 SHAP execution requires the user's phase approval. The survey has now supplied the placement objective and references needed for subsequent implementation-paper work.

## 2026-12-04 — Phase 9 SHAP explainability

### Execution and outputs

Implemented src/explainability/explain_rf.py and executed .venv/Scripts/python.exe src/explainability/explain_rf.py to completion against models/rf_vm_count.joblib and the exact feature rows in results/rf/test_predictions.csv. Installed SHAP 0.54.1 and Matplotlib 3.11.2 into the project virtual environment. The sandbox blocked the first package-index connection with socket error 10013. The elevated retry succeeded. Pandas 3.1.2 was installed as a SHAP dependency.

Used TreeSHAP with tree_path_dependent feature perturbation and raw regression output. The reference distribution uses training path counts stored in the saved forest. Explained all 1,295 test predictions across all 12 model features. Confirmed saved RF predictions match fresh inference before computing explanations.

Created results/shap/feature_contributions.csv with 15,540 feature contribution rows, feature_importance.csv with global mean absolute contributions, additivity_checks.csv with 1,295 reconstruction checks, selected_decisions.json with three local explanations, summary.png with the feature-value beeswarm plot, and manifest.json with method, versions, model/input hashes and numerical results. Visually inspected summary.png and confirmed its labels and color scale are readable.

### Actual findings

| Feature | Mean absolute SHAP contribution (VMs) | Share of total mean absolute contribution |
| --- | ---: | ---: |
| Current simulated request rate | 10.938322625594425 | 47.48130953150825% |
| LSTM forecast request rate | 9.5930312435759 | 41.641639345676545% |
| Real fleet CPU usage | 0.9004670346437623 | 3.908766952512188% |
| Real provisioned memory capacity | 0.5908575679951874 | 2.564807423888641% |
| Real provisioned CPU capacity | 0.31168975703050167 | 1.352989698506136% |

The reference base prediction is 56.66489686468647 VMs. Across all 1,295 rows, base value plus feature contributions reconstructed the RF output with maximum absolute error 3.730349362740526e-13 VMs. An independent CSV read recomputed every row's sum and all global mean absolute feature importances successfully.

Saved local examples include the first test forecast (RF 46.888398489761514, rule-derived target 42, placement request 47), highest RF forecast (63.97666361988047, target 54, request 64), and largest absolute RF error (41.47296712402338, target 7, request 42). Local contributions are stored in descending absolute magnitude with the original feature values.

### Interpretation, issues, and next approval

Current and forecast simulated request rates dominate this forest's output, consistent with a target derived from simulated request traffic. The correlated workload and infrastructure inputs share attribution under TreeSHAP's path-dependent reference. These contribution shares describe model behavior. Accuracy remains the Phase 7 result, where the RF underperformed the simple last-value and direct-LSTM rules. SHAP explains the continuous regression output before the ceiling operation used for a placement request. The synthetic workload and rule-derived VM-count assumptions still govern these findings.

Matplotlib initially attempted its default user-profile font cache and received a permission warning. The script now directs its cache into workspace tmp/matplotlib, and its normal CLI import was verified afterward. SHAP emitted a future warning about the plot's seeded NumPy random generator. Numerical explanations, saved plot and execution completed successfully. git diff --check passed with existing line-ending advisories.

To inspect this phase, open results/shap/manifest.json, feature_importance.csv and summary.png. Run .venv/Scripts/python.exe src/explainability/explain_rf.py --help for the entry point. The default execution command refuses overwriting results/shap. Phase 10 dashboard implementation requires the user's phase approval under Section 6. No dashboard implementation work was performed during Phase 9.

## 2026-12-04 — Phase 10 Bitbrains provisioning dashboard

### What I built and executed

Implemented the six requested panels in the existing React/Vite dashboard. The UI displays the executed Bitbrains experiment as a saved historical replay. A common timestamp selector, previous/next buttons and timeline slider align every panel to the same target decision. The initial selection shows the first available four-hour window. All times are UTC. The user's clarification to keep the dashboard specific to this project is reflected in its Bitbrains branding, source labels, forecast units and placement content.

The infrastructure panel displays real CPU, memory, disk and network fleet sums from the five-minute-earlier forecast origin. Workload prediction charts the simulated actual request series, residual-LSTM predictions and last-value baseline. The VM requirement panel displays the RF estimate, its ceiling for placement, the rule-derived target and error. Both prediction panels expose the complete saved metric tables. Host capacity displays synthetic capacities and observed placement utilization across CPU, memory, network and storage with an active-host filter. VM placement displays saved assignments and supports filtering by VM or host ID. SHAP displays all 12 signed feature contributions and checks their sum against the displayed continuous RF estimate. A link opens the saved global SHAP summary plot.

Implemented src/dashboard/export_data.py and ran python src/dashboard/export_data.py to completion. It validates timestamp joins, source target values, LSTM/RF forecast agreement and SHAP reconstruction, then creates dashboard/public/pipeline/index.json, 1,295 per-timestamp snapshot JSON files and a copy of the SHAP summary image. This export totals 62,628,904 bytes. It loads each decision separately from an index containing the full forecast series. Source hashes and counts are saved in results/dashboard_export.json. The exporter refuses an existing export directory.

Updated dashboard/src/App.tsx, dashboard/src/styles.css and dashboard/index.html for the six panels, loading/error feedback, accessible control labels, responsive layout and page metadata. Updated README.md with the project dashboard startup and build commands. The application uses the saved project results directly through Vite static files. Legacy service integration code remains separately identified in README.md.

### Verification and actual counts

Created and executed src/dashboard/verify_data.py. It checked all 1,295 exported decisions against the saved LSTM/RF forecasts and fleet observations, verified the 165,760 host rows, 48,148 placement records and 15,540 SHAP contribution records, confirmed requested counts and active-host totals, checked safe host utilization and reconstructed SHAP predictions. All checks passed and are recorded in results/dashboard_verification.json.

Ran npm.cmd run build in dashboard. The TypeScript and Vite production build passed and includes all 1,295 snapshot files. The final JS bundle is 656.75 kB before gzip and 186.94 kB after gzip. Vite emitted its large-chunk advisory. An initial TypeScript error from passing a string to the meter high prop was corrected to a numeric prop before the successful build.

Ran npm.cmd run preview -- --host 127.0.0.1 --port 5173 --strictPort and verified HTTP 200 for the application page and exported index. Retrieved and checked snapshots 1, 48, 648 and 1,295 over HTTP, and confirmed the SHAP image returns a PNG. For these snapshots, the requested VM counts were 47, 33, 29 and 48, respectively, with 24, 17, 6 and 20 active hosts. git diff --check passed with existing line-ending conversion advisories.

Browser visual and interaction verification remains unavailable in this environment. Attempting the in-app browser returned Browser is not available, and the browser inventory contained zero browsers. The build, data verification and HTTP delivery checks completed. Actual rendered appearance and interactive control behavior require browser review. Tracked UI file writes initially encountered sandbox permission denials and succeeded through approved elevated commands.

### Interpretation and next approval

The interface labels the provenance of the results. Request rates and response latency are simulated, required VM counts are rule-derived, and host capacities and placement-demand vectors are synthetic. Memory uses decimal display conversion from source KB to GB, with the conversion stated in the interface. The dashboard preserves the recorded RF underperformance against the last-value rule. The independent placement snapshots begin with empty synthetic hosts. The page is a historical experiment replay of saved outputs, and its panels do not claim live physical infrastructure operation.

No model was retrained or evaluated anew during this dashboard phase. The next requested phase is Phase 11 final experimental evaluation, subject to the user's review and approval under Section 6. The final implementation paper follows the approved experimental phases.

### Run and verify

From the project root, enter dashboard and run npm.cmd run dev -- --host 127.0.0.1 --port 5173, then open http://127.0.0.1:5173/. For the built output, use npm.cmd run preview with the same host and port. Run python src/dashboard/verify_data.py from the project root to recheck the exported data. Read results/dashboard_export.json and results/dashboard_verification.json for the recorded counts. The preview process used for verification is stopped at the end of this phase.

## 2026-12-04 — Phase 10 redesign proposal, awaiting approval

### Requested scope and current status

Read ui_redesign_backend_aswell.md fully and reviewed the existing React dashboard, artifact exporter and placement implementation. This entry proposes the layout before implementation, following the document's explicit review gate. No application code or saved experimental result was changed for this proposal. The architecture image arch.png was not found among the available workspace files. The mapping below uses the architecture layers described in the supplied redesign document.

### Proposed desktop layout

```text
On-Premises Capacity Planner                 About / Methodology

CAPACITY
Fixed installed capacity
CPU [usage / ceiling]  Memory [usage / ceiling]
Network [usage / ceiling]  Storage [allocated / ceiling]
Host fleet detail [collapsed]

PREDICTION
Workload outlook                 [Replay workload] [Speed] [Reset]
Selected time and playback state

             Actual workload / LSTM forecast
             Largest visual area on the page
             Fixed modeled request-capacity line
             Warning band as demand approaches capacity

             Replay progress / timestamp selector

DECISION
Long-term capacity planning
Plain-English capacity-review recommendation
Governing resource, risk level and supported forecast horizon
Why this recommendation? [expand to supporting explanation]

Short-term VM allocation [collapsed]
RF VM estimate / admitted or rejected count / active hosts
Placement assignments and host utilization details

EXPLANATION
Model performance [compact]       About / Methodology [collapsed]
RF versus baseline               Provenance, assumptions, formulas
Full SHAP detail [expand]         Replay and forecast horizons
```

The main screen uses a wide central chart, generous spacing, a restrained neutral palette and typography-led hierarchy. Muted accent color identifies observed and forecast lines. Amber and red indicate capacity risk. Capacity summary remains visible in a compact sticky strip on desktop. Tables and supporting metrics appear through progressive disclosure. Keyboard controls, readable projector-scale labels, a clearly visible paused/playing state and reduced-motion support are included in the intended implementation.

### Mapping the architecture to the four visible stages

| Visible stage | Architecture layers represented | User decision supported |
| --- | --- | --- |
| Capacity | Infrastructure and metric collection | Understand the fixed installed limits and current headroom |
| Prediction | LSTM within the AI layer | See the upcoming workload relative to a modeled fixed ceiling |
| Decision | Multi-resource scaling analysis, RF recommendation and heterogeneous MDBFD placement | Review capacity risk and inspect the immediate allocation separately |
| Explanation | SHAP and visualization | Inspect contributors and methodological assumptions when needed |

The shared replay time connects all four stages. Current telemetry belongs to the forecast origin and model outputs belong to the five-minute-later target. The visualization layer organizes the entire page. The metric collection layer is represented by the recorded infrastructure trace in this dataset-based implementation. Generic UI labels will use On-Premises Infrastructure Trace, Workload outlook and Capacity Planner. Source dataset names remain in written project documentation.

### Capacity strip and workload overlay

The capacity strip totals the existing synthetic host inventory in CPU, memory, network and storage units. It shows current observed fleet usage for CPU, memory and network, and simulated VM storage allocation for storage. The fleet table is collapsed by default. Methodology identifies the distinction between measured trace demand and assumed installed infrastructure.

A request-rate chart needs a declared conversion between requests/s and CPU, memory and network capacity. The existing artifacts do not contain a measured requests/s ceiling. The proposed overlay is therefore a fixed modeled request capacity calibrated once from the training period and the declared host inventory. For each resource r, estimate k_r as the training-period 95th percentile of observed resource demand divided by positive simulated request rate. Define the modeled ceiling as min(C_r / ((1 + buffer) * k_r)) over CPU, memory and network. Keep the coefficients, inventory and ceiling constant throughout replay. The percentile and proportional demand relation are disclosed modeling choices. Storage remains an allocation constraint because the current pipeline has no measured storage-capacity-to-request-rate relation.

The graph shows actual simulated requests and the existing saved LSTM forecast in req/s against this fixed modeled ceiling. A warning band begins at 80% and the existing 85% operating threshold is visibly distinguished from the installed limit. About / Methodology records the computation and units. Forecast resource pressure from the existing demand construction remains available for the recommendation engine, with each advisory identifying which calculation triggered it. No score or crossing time is invented for the proposal. Actual values will be computed during the approved implementation.

### Replay and recommendation behavior

The primary action is Replay workload, backed by the saved historical decision sequence. Play/pause, replay speed, reset and manual seeking update the chart and the selected decision together. At the end of the trace the replay pauses. The interface makes compressed playback and the five-minute data cadence clear. Loading a decision retains coherent time alignment, and a new selection cancels an outdated fetch.

The first implementation uses historical replay. Intensity presets would require recomputing affected LSTM forecasts, RF outputs, placement and SHAP consistently. The proposed scope reuses the executed trace and models. Playback introduces no artificial forecast values.

The long-term planning section summarizes resource headroom and recommends an infrastructure capacity review when thresholds warrant it. Its language may advise reviewing network or memory expansion options, but any numeric time-to-capacity claim must be supported by the available horizon. The trained model forecasts one interval of five minutes. It cannot currently establish procurement deadlines weeks or months ahead. The UI will state the supported horizon and use wording such as Review network capacity planning; the next five-minute estimate exceeds the operating threshold when that condition is actually computed. When headroom is sufficient, the recommendation states that status calmly. A longer-term capacity estimate would require a separately evaluated forecasting method and scope approval.

The short-term allocation section exposes the existing RF estimate and MDBFD results in its own disclosure. It reports VM recommendations, capacity rejection, host usage and assignments. It retains the measured RF-versus-baseline performance comparison.

The Why disclosure contains the calculated resource-pressure ratios and the selected RF SHAP contributions. SHAP explains the VM-count model. Resource-threshold advisories are explained by their resource-demand and capacity calculations. The visual presentation will keep those explanation scopes explicit.

### Implementation plan after approval

Reuse the saved pipeline output and current data-export checks. Extend the export with deterministic capacity totals, training-calibrated modeled request capacity and resource-risk fields. A small calculation module can serve the dashboard data layer. Static replay remains the default runtime, so adding a server dependency is unnecessary for this UI flow. Any requested backend integration would expose the same calculation results through an endpoint without retraining the ML models.

Reorganize the React view and responsive styles into the four-stage narrative, implement playback, move host/placement/SHAP detail into disclosures and consolidate source provenance into About / Methodology. Keep per-series actual/forecast labels and a visible historical replay status. Add focused checks for the fixed ceiling, chronological replay, advisory triggers and timestamp alignment, then run the production build and available runtime checks. Record actual changes, outputs, execution limits and verification results in a subsequent appended phase entry.

### What needs approval

Approve this wireframe and the disclosed modeled-capacity overlay before implementation, as required by the Process section of ui_redesign_backend_aswell.md. The main decisions proposed are historical replay for the primary control, training-calibrated request capacity for the graph overlay, the existing five-minute forecast horizon for numeric advisories, and reuse of the saved artifact data layer. The architecture diagram can refine the mapping when supplied.

## 2026-12-04 — Phase 10 product redesign implemented

### Authorization and architecture alignment

The user authorized implementation directly after the wireframe proposal and supplied the architecture diagram in chat. The diagram connects infrastructure and collection to the LSTM/RF AI layer, multi-resource scaling and capacity-aware recommendation/heterogeneous placement, SHAP and visualization. Implemented the requested four-stage product flow as Capacity, Prediction, Decision and Explanation. The diagram is used as design guidance. This UI phase reuses the trained workload/VM-count models and saved placement/explanation artifacts. The survey's resource-demand RF differs from the implemented VM-count RF, as previously disclosed. The added resource-planning calculation uses an explicit calibrated scenario relation.

### Changes actually implemented

Created dashboard/src/Planner.tsx and updated the dashboard entry point, stylesheet and HTML metadata. The screen has a compact sticky installed-capacity strip for CPU, memory, network and storage, a large workload/forecast chart, playback controls, a capacity-review recommendation and secondary expandable VM allocation, host detail and explanation sections. Replay supports play/pause, three speeds, reset, manual seeking and automatic pause at the end. Time-aligned fetching cancels outdated requests and pauses advancement while a selected decision loads. All model data retains the original saved target timestamp. The initial view shows the first four-hour window of the test trace.

The chart overlays a fixed modeled requests/s capacity line, an 80% warning band and the 85% operating threshold. It shows the current saved actual and LSTM forecast series as playback advances. The long-term planning section reports review signals from calculated resource pressure within the supported five-minute horizon. The short-term section reports the RF VM estimate, ceil-based requested count and MDBFD results. Host tables, placement search and all 12 SHAP contributions are expandable. Why this recommendation opens the explanation section. RF-vs-baseline metrics are placed in a compact supporting card. Data provenance and assumptions are consolidated in About / Methodology. Generic visible labels replace source dataset names. Written source citations remain in the project documentation.

Created src/dashboard/capacity_planning.py as the deterministic calculation layer for the dashboard. It reads the saved export, host inventory and training-period fleet observations and writes dashboard/public/pipeline/planning.json and results/dashboard_planning.json. The CLI refuses overwriting these outputs. This static historical replay uses the computed file directly and requires no additional server. Updated README.md with the additional calculation command, replay description and verification commands.

### Actual capacity calculations

| Quantity | Computed result |
| --- | ---: |
| Total synthetic CPU capacity | 16,632,000 MHz |
| Total synthetic memory capacity | 103,347,650,560 KB |
| Total synthetic network capacity | 93,750,000 KB/s |
| Total synthetic storage capacity | 1,576,960 GB |
| Training observations used for calibration | 6,040 |
| Fixed modeled request ceiling | 30,249.10412018199 req/s |
| Governing modeled resource | CPU |
| Normal planning signals across replay | 1,295 |
| Warning signals | 0 |
| Operating-threshold signals | 0 |

Calibration uses the training-only 95th percentile of resource demand divided by positive simulated requests/s, separately for CPU, memory and network. The coefficients are 499.8495142179117 MHz/(req/s), 284,984.1380869508 KB/(req/s) and 85.15477414218405 KB/s/(req/s), respectively. The ceiling is the minimum across resource capacities divided by the coefficient and a 1.10 demand buffer. Coefficients and installed capacities remain constant during playback. Projected resource demands use forecast requests times the corresponding coefficient and buffer. Storage uses the saved decision's assumed 20 GB per VM and remains a placement constraint. The 80% warning and 85% operating thresholds evaluate the highest projected resource fraction.

All saved forecasts remain below the warning level for this inventory. The UI reports available headroom throughout this replay. The modeled request ceiling and projected resource pressures are derived scenario assumptions, recorded in Methodology. Forecasted demand is limited to one five-minute interval, so the interface uses capacity-review advice with that horizon. Multi-week procurement deadlines require longer-horizon model evidence. Current CPU/memory/network bars use real fleet measurements at the forecast origin, while storage reports assumed per-VM allocation at the replay decision.

### Execution and verification

Executed python src/dashboard/capacity_planning.py to completion and saved the real computed results above. Added and ran three focused regression tests with python -m unittest discover -s src/dashboard -p 'test_*.py' -v. They verify percentile interpolation, exact risk-boundary behavior at 80% and 85%, and calibration/capacity consistency over all 1,295 decisions. All three passed. Re-ran python src/dashboard/verify_data.py, which passed for 1,295 snapshots, 165,760 host rows, 48,148 placement rows and 15,540 SHAP contributions.

Ran npm.cmd run build in dashboard successfully. Vite transformed 649 modules. The JS bundle is 659.68 kB before gzip and 188.05 kB after gzip. Vite issued its size advisory. Ran the production preview and checked the application title, planning JSON, all decision-key coverage and selected snapshots over HTTP. Port 5173 was occupied by an existing server, so verification used a separate preview on 5174. The existing 5173 server was also checked and returned HTTP 200 with the updated generic application title. The temporary 5174 verification preview was stopped after checks. A source scan found no Bitbrains, fastStorage or GWA-T-12 labels in the dashboard application source or page HTML. git diff --check passed with line-ending advisories.

Browser appearance and interaction checks remain unverified. The available computer-use inventory returned zero apps and zero browsers. The completed verification covers compilation, source/data alignment, derived-calculation boundary tests and HTTP delivery. The interface's playback and disclosure controls still require visual browser review. No ML retraining or new placement experiment was performed for this redesign.

### Run and next phase

Refresh http://127.0.0.1:5173/ when the current local server is running. To start it, run npm.cmd run dev -- --host 127.0.0.1 --port 5173 from dashboard. New exports require python src/dashboard/export_data.py followed by python src/dashboard/capacity_planning.py from the project root when those output paths are absent. The next original project phase remains Phase 11 final experimental evaluation, following the user's phase review gate.

## 2026-12-04 — Demo scenario proposal and RF diagnosis before implementation

### Scenario plan awaiting user confirmation

Preserve the approved four-stage layout. Add a replay preset selector with Historical replay, Scenario — Spike & Recovery, and Scenario — Sustained Surge. Scenario playback is visibly labeled Simulated demand scenario. The installed inventory and its 30,249.10412018199 req/s modeled ceiling remain constant for the complete scenario. Load targets below are planned percentages of that fixed modeled request ceiling, rather than achieved model results.

One scenario observation represents five simulated minutes. Default playback advances one observation per presentation second, with the existing speed controls available. Twelve hidden quiet observations initialize each input window. Phase duration, peak intensity, ramp shape and noise will be configurable before generation. All forecast outputs will come from executed model inference after scenario approval.

| Spike & Recovery phase | Observations / playback seconds at default speed | Simulated duration | Planned workload level |
| --- | ---: | --- | --- |
| Quiet | 12 | 60 minutes | 20% of fixed request ceiling |
| Sharp ramp | 8 | 40 minutes | 20% to 110% |
| High plateau | 20 | 100 minutes | 110% |
| Recovery ramp | 8 | 40 minutes | 110% to 30% |
| Moderate | 12 | 60 minutes | 30% |
| Second ramp | 6 | 30 minutes | 30% to 90% |
| Second plateau | 10 | 50 minutes | 90% |
| Second recovery | 6 | 30 minutes | 90% to 25% |
| Quiet finish | 12 | 60 minutes | 25% |

Total visible Spike & Recovery duration is 94 observations, representing 7 hours 50 minutes and approximately 94 presentation seconds at default speed. Sustained Surge uses 12 observations at 25%, 12 ramping to 105%, 40 at 105%, 12 recovering to 35%, and 12 at 35%. That totals 88 observations, representing 7 hours 20 minutes and approximately 88 presentation seconds. Default seeded Gaussian noise has standard deviation 1% of the ceiling, with realized perturbations bounded at 3% of the ceiling. Ramps use a configurable power curve, default exponent 1.5. These are proposed scenario assumptions requiring approval.

The historical model was trained around a much lower workload range than these stress scenarios. A credible anticipatory forecast for a scheduled deadline also needs a causal advance signal. A model cannot foresee an unannounced random jump from an otherwise identical quiet history. The recommended scenario path is a separately trained, clearly labeled scenario LSTM using normalized past workload/resource signals and a known event schedule signal such as time to a scheduled deadline. The planned event signal is available before its event. Actual future generated workload and future noise are withheld from inputs. The scenario training bank would randomize timing, amplitudes, durations and noise and reserve different seeds/events for validation and the demo. This preserves genuine model inference and permits anticipation of a known scheduled event. Its forecast line would show actual errors, and the demonstration would report the scenario model's metrics separately from the historical experiment. The existing historical model remains available in Historical replay.

After approval, the scenario path must also execute its VM recommendation, placement and explanation computations on the generated inputs. High-load features are outside the historical RF's training range, so a separately evaluated scenario RF may be needed for this path. The replay must use a consistent set of generated input, forecast, allocation and SHAP outputs. No scripted forecast offset or forced banner transition is proposed. The banner evaluates actual forecast resource pressure at every step and returns to headroom status only when that pressure falls below the warning threshold. Numerical forward guidance stays within the evaluated forecast horizon.

Acceptance checks will verify a flat capacity ceiling across all steps, deterministic seeded generation, causal inputs, sustained high-load intervals, and normal-to-warning/operating-risk-to-normal banner transitions from the computed forecasts. Unexpected model behavior will be reported before presenting a claimed demo reaction. Scenario generation, scenario model training and scenario UI implementation await explicit confirmation requested in the latest user instruction.

### RF diagnosis before code changes

The current forest has 12 features. They are the LSTM request-rate forecast, current simulated request rate, current simulated weighted response latency, observed VM rows, real current CPU usage and provisioned CPU capacity, real current memory usage and provisioned memory capacity, disk read and disk write throughput, and network received and transmitted throughput. The LSTM forecast already enters the RF. The model lacks explicit lag/rolling/time features beyond that forecast.

The target is exactly ceil(next five-minute simulated request rate / 70). Infrastructure features do not enter the target definition except through the synthetic workload formula upstream. Consequently, accurately forecasting traffic and applying the disclosed ceiling rule already provides a strong solution to the label. The last-value rule exploits temporal persistence. In the 1,295 test rows, the median absolute change in the integer VM-count label is 1 VM, and 21.08108108108108% of consecutive labels are unchanged. RF demand-model accuracy here measures reproduction of the synthetic policy label.

Earlier efforts comprised a residual LSTM search over three configurations, followed by three absolute-target forests with 300 trees, max_features 0.8 and minimum leaf sizes 2, 8 and 20. Three expanding LSTM fits produced RF training forecasts. One validation split selected the forest. A time-series CV hyperparameter search for the RF had not been performed. Validation MAE selected leaf size 20 with MAE 2.1657028610240774. On the test slice it obtained MAE 3.84824981586424 versus last-value MAE 2.58996138996139. Directly applying the VM rule to the residual LSTM forecast gave MAE 2.491119691119691. The earlier work did not resolve RF underperformance, and no later dashboard redesign retrained the forest.

Likely contributors include the missing temporal features, absolute-target tree averaging, the lower workload/VM-count distribution in the test period, and the synthetic target's direct dependence on workload. These are hypotheses to examine through the experiments below. An absolute-target RF averages training labels within leaves and has limited ability to extrapolate beyond their observed levels. The earlier in-sample versus out-of-sample workload-feature mismatch was addressed with expanding upstream fits, although upstream configuration selection still used the shared validation period.

### Authorized RF improvement experiment

Proceed with the user's requested RF correction after recording this diagnosis. Add causal lag, rolling mean/dispersion, trend and time features, retain the LSTM forecast, and compare absolute-target forests with RF corrections anchored to the current workload or LSTM workload forecast. Use expanding chronological CV with a window gap on the training period for hyperparameter selection. Prefix-only LSTM fits provide training forecasts. Keep validation and the previously inspected test period out of hyperparameter selection for this experiment. Save a new version of the model and results, preserving the prior experimental record. Compute MAE, MSE, RMSE and R² for the new candidates and the same-row naive baselines. Record genuine gains or failures before considering any downstream dashboard promotion. Reuse of the inspected test period will remain explicit.

## 2026-12-04 — RF temporal-feature experiment completed, scenario approval pending

### Real training and selection

Implemented src/rf_model/improve.py and ran .venv/Scripts/python.exe src/rf_model/improve.py to completion. Regenerated three expanding-prefix residual-LSTM fits to obtain 4,040 causal workload forecasts for RF training. Expanded RF features from 12 to 46, retaining the LSTM forecast and current infrastructure context, adding 12 workload lags, 3/6/12-observation rolling mean, standard deviation, range and slope, multi-lag workload changes, LSTM-predicted change, CPU and memory usage fractions, and time-of-day sine/cosine. All features use information available by the forecast origin.

Compared 36 configurations across three chronological training-only CV folds, for 108 fitted forests during selection. The grid covers absolute prediction, a correction to current workload/70, and a correction to LSTM forecast/70, crossed with leaf sizes 2/10/30, depths 8/unlimited and feature fractions 0.5/1.0. Each forest has 160 trees and seed 42. Each fold has 600 validation targets and a 12-observation gap. Training sizes are 2,228, 2,828 and 3,428. Selection used mean CV MAE. Validation and test metrics were computed after selection and did not select the RF configuration in this experiment. Upstream architecture selection had used the earlier shared validation period, which limits the independence of this experiment.

The selected model learns a correction to current workload/70, with unlimited depth, feature fraction 0.5 and minimum leaf size 30. This RF-assisted formulation uses the known workload-capacity conversion as an anchor. It is a different formulation from the original absolute-count RF and is explicitly stored in the model metadata. Final fitting used 4,040 examples. Mean selected CV MAE is 1.9640182036609184 VMs. The corresponding last-value-rule mean CV MAE is 1.9494444444444445, so the selected RF did not beat persistence consistently across chronological folds.

### Actual results on the same 1,295 test targets

| Predictor | MAE | MSE | RMSE | R² |
| --- | ---: | ---: | ---: | ---: |
| Original absolute-count RF | 3.84824981586424 | 28.670309065448595 | 5.354466272696897 | 0.7528725703288853 |
| Temporal residual RF, continuous regression | 2.5554698381325283 | 19.190510030257872 | 4.380697436511436 | 0.8345849217380535 |
| Temporal residual RF, ceiling for allocation | 2.6185328185328185 | 19.44015444015444 | 4.409099050844111 | 0.8324330795235637 |
| Last-value capacity rule | 2.58996138996139 | 20.942084942084943 | 4.576252281297977 | 0.819486995697281 |
| Trailing-mean capacity rule | 5.690347490347491 | 60.78996138996139 | 7.79679173698781 | 0.47601308120490604 |
| LSTM forecast capacity rule | 2.491119691119691 | 19.774517374517373 | 4.446854773265861 | 0.8295509950522113 |

The continuous residual RF improves MAE by 33.593972314434566% versus the original RF and 1.3317400005478828% versus persistence on this test slice. Upward rounding for allocation removes its MAE advantage over persistence. On the 1,294 validation targets, its continuous MAE is 2.023379248517774, compared with persistence at 2.0224111282843893 and the direct LSTM rule at 2.016228748068006. The evidence therefore supports substantial improvement over the previous RF, with a small test regression advantage over persistence, but does not establish a robust overall or operational-count advantage. The direct LSTM rule still has the lowest test MAE among these candidates. All target counts remain derived from simulated traffic, and the test period was inspected in prior model development.

### Files and independent verification

Saved models/rf_vm_count_temporal_v2.joblib, results/rf_temporal_v2/metrics.json, test_predictions.csv and validation_predictions.csv. The JSON includes all 36 trial configurations, all 108 fold metric sets, exact chronology boundaries, feature names, upstream fold boundaries and limitations. The prior RF and downstream placement/SHAP experiment artifacts are preserved as the record for the currently displayed pipeline.

Implemented and ran .venv/Scripts/python.exe src/rf_model/verify_improved.py. Reloaded the saved candidate, reproduced every validation/test prediction and independently recomputed MAE, MSE, RMSE and R². Verified that mutating the unavailable target-interval observation leaves the constructed feature vector unchanged. Verified the 12-observation CV gap. Saved the audit, fold persistence metrics and integer-allocation metrics in results/rf_temporal_v2/verification.json. git diff --check passed with existing line-ending advisories.

The candidate is retained for comparison. Current dashboard numbers still refer to the original RF that produced its displayed placements and SHAP results. Replacing only the metrics would misalign model provenance. A full candidate promotion would require versioned re-execution of its placement and explanations and an aligned dashboard export. Given the lack of a consistent operational MAE win, this run does not justify silently replacing the current model or claiming the RF issue is solved.

### Next decision and scenario gate

The honest current finding is that this rule-derived target leaves little advantage for a second learned model after workload forecasting. The implementation paper should report that outcome. Reframing the target toward measured multi-resource demand, closer to the survey, would change the approved VM-count objective and requires a separate scope decision. No target definition was changed in this experiment.

The scripted scenario is still at the requested confirmation gate. Its exact phase durations, target levels, controllable noise/ramp parameters and the proposed genuinely trained scheduled-event scenario model are recorded in the preceding proposal. No scenario generator, scenario forecasting path or canned forecast trace was implemented. Confirmation is pending for the 94-step Spike & Recovery and 88-step Sustained Surge scenarios, with a visible simulation label and fixed installed capacity.

## 2026-12-04 — Presentation MVP with trained scheduled-event scenarios

### Authorization and completed scope

The user authorized the recommended scenario approach and requested a final presentation MVP. Implemented Spike & Recovery and Sustained Surge alongside Historical replay, retaining the four-stage UI hierarchy. Synthetic presets are visibly labeled Simulated demand scenario. Default playback is Spike & Recovery at one observation per second. Each observation represents five simulated minutes. Controls include preset selection, play/pause, reset, speed and seeking. The fixed installed inventory and its modeled 30,249.10412018199 req/s ceiling remain constant throughout each scenario.

Spike & Recovery uses the approved 94-observation phase plan with quiet traffic, an eight-observation ramp to 110%, a 20-observation high plateau, recovery, a moderate interval and a second 90% surge. Sustained Surge uses the approved 88-observation plan with a 40-observation plateau at 105%. Defaults use 1% Gaussian noise bounded at three standard deviations, exponent 1.5 ramps, twelve quiet warm-up observations and fixed presentation seeds 8001/8002. Source generation supports noise, duration scale, ramp exponent and peak multiplier parameters through its CLI. No forecast values were scripted or forced to cause a banner transition.

### Models actually trained and causal input contract

Executed .venv/Scripts/python.exe src/dashboard/scenarios.py to completion. Trained a dedicated 32-unit scenario LSTM for 50 epochs, selecting the best validation checkpoint at epoch 50. Its four inputs are past observed workload fraction, known scheduled current intensity, known scheduled next-interval intensity and recent observed change. These schedule signals are declared advance event plans. Realized future traffic and its Gaussian noise are excluded from the input windows. Training mini-batches shuffle within the training event bank. Entire generated events are separated by seed groups for fitting, validation, testing and presentation.

LSTM event seed groups are 1000–1119 for training, 2000–2023 for validation and 3000–3023 for testing. The scenario forest trains on a different 100-event bank, seeds 4000–4099, so its upstream LSTM forecasts are out of sample with respect to LSTM training events. RF validation uses seeds 5000–5019 and RF testing uses 6000–6023. The fixed demo seeds are absent from all fitting and selection groups. The LSTM test contains 2,428 target observations and the RF test contains 2,516.

The RF takes the scenario LSTM forecast, current workload, rolling workload mean, recent change and known scheduled next intensity. Trained three 160-tree forests with minimum leaf sizes 2/10/30 and selected leaf size 30 by the separate RF validation events. The VM-count label remains ceil(actual simulated requests / 70). These are dedicated synthetic-event models. The original historical models and their documented limitations remain accessible through Historical replay.

Saved models/scenario_lstm.pt (22,813 bytes), models/scenario_rf.joblib (3,775,823 bytes), requirements-ml.txt, and results/mvp_scenarios/metrics.json. The results JSON includes training history, selected configuration, exact seed groups, baseline comparisons and input contract. Saved actual held-out predictions in test_predictions.csv and rf_test_predictions.csv in the same results directory.

### Actual scenario-model evaluation

| Workload predictor on 2,428 unseen generated targets | MAE req/s | MSE | RMSE req/s | R² |
| --- | ---: | ---: | ---: | ---: |
| Scenario LSTM | 469.2586175778347 | 388714.3890716652 | 623.4696376501947 | 0.9964680600916709 |
| Last observed workload | 1194.249452650872 | 2907357.9097475847 | 1705.0976246970683 | 0.9735831404292559 |
| Known scheduled workload | 441.51031864028215 | 339035.1973253591 | 582.267290276003 | 0.9969194555760557 |

| VM-count predictor on 2,516 unseen generated targets | MAE VMs | MSE | RMSE VMs | R² |
| --- | ---: | ---: | ---: | ---: |
| Scenario Random Forest | 5.18680519413836 | 47.962682970554575 | 6.92550958201305 | 0.9973634171476392 |
| Last-value capacity rule | 14.763513513513514 | 423.36287758346583 | 20.57578376595812 | 0.9767270879310905 |
| LSTM forecast capacity rule | 5.264705882352941 | 49.610492845786965 | 7.043471647262233 | 0.9972728344906253 |
| RF ceiling for allocation | 5.203100158982512 | 48.261128775834656 | 6.947023015352307 | 0.9973470111202065 |
| Known schedule capacity rule | 5.014705882352941 | 45.837440381558025 | 6.770335322682181 | 0.9974802450192304 |

These scenario models beat persistence on the generated event bank. The schedule-only references have lower error than the learned models. The advance schedule is a strong input, and the outcomes establish scheduled-event demonstration behavior under the disclosed generator. They do not establish the historical model's accuracy at these high loads. The historical RF issue remains documented and explained in its performance card. Scenario scores are labeled as held-out synthetic-event scores in the current UI.

### Executed scenario decisions, placement and explanations

For each presentation step, ran the actual trained LSTM and RF, built buffered multi-resource demand vectors using the fixed declared resource/request coefficients, executed the existing MDBFD placer, and computed TreeSHAP on the scenario forest. CPU/memory/network demand uses forecast requests times the corresponding coefficient and 1.10 buffer. VM profiles use the prior rotating 0.5/1/1.5 weights, with 20 GB assumed storage per VM. Every host retains the 85% safe operating ceiling. Excess demand is rejected and reported, while admitted VM placements respect host limits.

Created dashboard/public/pipeline/scenarios/spike/bundle.json and surge/bundle.json with every model prediction, actual simulated workload, phase, planning signal, host utilization, placement status and SHAP contribution. Each preset has its own computed SHAP summary PNG. The UI switches the entire aligned dataset and model-performance record when a preset changes. Historical results remain a separate selectable dataset.

The chart reveals actual traffic only through the forecast origin while the LSTM line extends one interval ahead. At the final replay frame, the completed actual series is revealed. Forecast issue time is displayed explicitly. The actual line is withheld until the corresponding simulated observation time, preserving the causal presentation of the already computed forecasts. Banner states come from predicted resource pressure at each step, with 80% and 85% boundaries.

| Verified preset outcome | Spike & Recovery | Sustained Surge |
| --- | ---: | ---: |
| Visible observations | 94 | 88 |
| Headroom-state observations | 55 | 39 |
| Warning-state observations | 0 | 2 |
| Operating-risk observations | 39 | 47 |
| Maximum forecast / fixed modeled capacity | 1.1324410438537598 | 1.0668662786483765 |
| Rejected VM requests summed across independent snapshots | 6,753 | 8,809 |
| Host-capacity violations | 0 | 0 |
| Maximum SHAP reconstruction error in VMs | 1.3642420526593924e-12 | 1.4779288903810084e-12 |

Spike & Recovery transitions at zero-based steps 0 normal, 18 operating risk, 44 normal, 65 operating risk and 78 normal. Its sharp first ramp crosses the 80% and 85% thresholds within one observation, so it moves directly into the operating-risk state. Sustained Surge transitions at steps 0 normal, 21 warning, 22 operating risk, 69 warning and 70 normal. Both actual simulated workload and forecast exceed the fixed capacity line during the high plateau. Their first 80% risk forecasts are issued at steps 17 and 20, ahead of the actual threshold crossings at steps 18 and 21 respectively.

### Verification and reproducible generation

Implemented and executed src/dashboard/verify_scenarios.py. Reloaded both model artifacts, reproduced their stored scenario predictions and the held-out LSTM test predictions, independently recomputed test MAE/MSE/RMSE/R² with scikit-learn, verified seed reproducibility and proved that changing unavailable future actual observations leaves the corresponding input windows unchanged. Reconstructed admitted resource usage from placement assignments, matched host-utilization fractions, verified requested/placed/rejected counts and all per-host safety limits, checked SHAP additivity, and verified the normal-to-risk-to-normal state sequences. Saved verification.json, demo_verification.json and forecast_validation.png in results/mvp_scenarios/. Visually inspected the generated forecast and SHAP plots.

Executed an additional export-only parameter check using the saved models with output root tmp/scenario-parameter-check, noise 0.012, ramp exponent 1.2, duration scale 0.75 and peak multiplier 1.0. It successfully generated distinct 70- and 66-observation presets with risk and recovery transitions. The default presentation exports remain the verified 94- and 88-observation versions.

Ran the three capacity-calibration/boundary unit tests successfully and reverified the historical dashboard export across all 1,295 decisions, 165,760 host rows, 48,148 placement rows and 15,540 contributions. The final npm.cmd run build completed successfully with 649 modules. Final JS size is 663.38 kB, or 189.30 kB gzipped. Vite issued its bundle-size advisory. The temporary production HTTP server on localhost port 5181 served the final HTML/JS, both scenario bundles and SHAP images, and the historical index successfully. Confirmed that the final archive's HTML and JS exactly match the served final build and verified its ZIP CRCs. Saved http_verification.json.

Browser-rendered appearance and click-through testing remain unavailable because the computer-use inventory contains zero connected browsers and zero apps. Completed checks cover the production build, actual model inference, all scenario decisions, causal inputs, full placement safety, explanation reconstruction and HTTP delivery. An initial font-cache write to the default user profile was denied. Source generation now directs the plotting cache to workspace tmp/matplotlib. A check of localhost port 5173 found no running server, so presentation instructions use the packaged launcher or the documented local development command.

### Final presentation artifact and run instructions

Implemented src/dashboard/package_mvp.py and created output/CapacityPlanner-Demo.zip. This final presentation archive is 4,426,948 bytes, contains 1,311 files and passed CRC verification. Its SHA-256 is 3cc9961961a25e0dbd2d40591490db9a5c41f8ecfda651d4364fbc7c54a1054d. The archive contains the production dashboard, all replay data, START_DEMO.cmd, README-DEMO.txt, actual metrics, scenario verification and the forecast-validation plot. Packaging metadata is saved in results/mvp_scenarios/CapacityPlanner-Demo-package.json. Generated output archives and the internal redesign document are ignored by Git.

To present, extract the final archive, run START_DEMO.cmd and open http://127.0.0.1:5180/ while keeping its console open. The launcher uses Python's local HTTP server and the prebuilt static app. It needs no Node installation or model retraining for playback. Select Spike & Recovery, keep one step per second and click Replay workload. Use the changing banner as the main story, then expand placement to show capacity rejections and Why this recommendation for calculated pressures and SHAP. The full run takes about 94 seconds. Sustained Surge is the 88-second alternative. Workspace startup and generation commands are in README.md. No Git commit, push or remote publication was performed.

## 2026-12-04 — Dataset, training and evaluation PDF report

Created output/pdf/Dataset_Training_and_Evaluation_Report.pdf as the requested readable report of dataset use, model training and actual regression results. The nine-page PDF covers the real schema and units, timestamp correction, cleaning and aggregation counts, synthetic metric formulas, VM-count policy, historical windows and chronological splits, LSTM training/retraining, RF training and chronological cross-validation, separately trained scheduled-event models, and MAE/MSE/RMSE/R-squared tables with baselines. It includes verified scenario plots, interpretation limits and source artifact paths. All table numbers are loaded from saved project JSON results and rounded for display. No new model-training result was introduced while authoring the report.

Installed ReportLab in the project virtual environment to generate the PDF. Rendered the report with PyMuPDF because Poppler was unavailable. Corrected two initial short overflow pages by adjusting table padding and spacing, and improved the chart labeling for the report's page size. Visually reviewed all nine pages and the revised chart page. Verified the final page count, page-bound text, absence of replacement characters and presence of key computed counts/metrics. The final PDF is 137,950 bytes. Drafts and rendered PNGs are retained in workspace tmp/pdfs for review, and the deliverable is in the ignored output/pdf folder.


## 2026-12-08 — Post-phase MVP revision: Docker and a simpler workload demonstration

### Authorization and work actually completed

Implemented the user's request for a simpler, colorful UI, a Generate workload control, actual/predicted lines at the existing 350-pixel graph height, understandable 4–5 VM recommendations, capacity planning, and restored multi-service Docker execution. Incorporated the subsequent correction: the cycle has variable low/high load levels, rather than a fixed 10→45→0 pattern. The main UI contains no methodology section.

Created src/demo/domain.py, train.py, service.py and verify.py; dashboard/src/Demo.tsx and demo.css; docker/Dockerfile; dashboard/nginx.conf; monitoring/demo-prometheus.yml; scripts/start-demo.ps1; and a root .dockerignore. Updated App.tsx, main.tsx, Vite API proxies, Docker Compose and the dashboard Dockerfile/context ignore. Updated README.md for the current architecture, assumptions, startup, measured results and archived experiments. The old static packager now rejects this live-service UI rather than packaging a nonfunctional static launch. Retained older replay/model source and original results. Did not modify projectDescription.md, the published survey or the implementation paper, and did not commit or push.

### Exact generated cycle and predictive handling

The generator creates 12 prior low-traffic observations for model warm-up, then 70 visible observations. Each step is five simulated minutes; the UI requests a new observation approximately once per second, with pause/resume/reset. Low level is seeded uniform 5–12 RPS; the high level is seeded uniform 43–49 RPS. Cubic smoothstep ramps and Gaussian noise (standard deviation 0.32 RPS, clipped to ±1.2 RPS) produce measured demand. The first displayed value equals the generated low level. At a zero schedule the generator stops exactly, including its noise. These are synthetic traffic assumptions, not Bitbrains request measurements.

| Phase | Observations | Simulated duration | Planned target |
| --- | ---: | ---: | --- |
| Quiet traffic | 6 | 30 min | Generated low |
| Traffic rising | 18 | 90 min | Smooth rise to generated high |
| Peak traffic | 10 | 50 min | Hold generated high |
| Traffic easing | 12 | 60 min | Smooth decline to 1.4 × low |
| Lower traffic | 8 | 40 min | Further decline to 0.45 × low |
| Winding down | 10 | 50 min | Decline to zero |
| Workload complete | 6 | 30 min | Exactly zero |

Actually trained separate small-scale demo models under models/demo_live_v1/, preserving all historical and previous scenario binaries. The LSTM consumes only 12 observed-history rows, current/next known schedule and recent change, scaled by a disclosed 40-RPS constant. The known schedule is an advance control input, not inferred from hidden future measured data. One-step forecasts are computed before the corresponding actual observation. The planning path recursively feeds model predictions and known schedule cues for up to six future steps (30 simulated minutes); it does not read future noise. These predictions support short planning decisions, not a validated procurement forecast over weeks or months.

The RF predicts ceil(actual_RPS / 10) from LSTM forecast, current RPS, 12-step mean, recent change and known next scheduled RPS. The UI uses a separately evaluated rounded count, constrained to its 0–5 VM demonstration scope. Four installed synthetic VMs have an assumed capacity of 10 RPS each. Two fixed synthetic hosts each provide [4 CPU cores, 8 GiB memory, 200 network units, 80 GB storage]; each VM requests [2, 4, 50, 20] in the same dimensions. Existing MDBFD code performs real capacity checks/assignments; only four fit. The fifth card represents additional capacity, not a silently provisioned or overcommitted VM. Banner thresholds are forecast peak below 34 RPS = headroom, 34–40 = warning, above 40 = expansion. The capacity line stays flat at 40 RPS.

### Training commands, artifacts and actual evaluation

Executed `.venv/Scripts/python.exe -m src.demo.train` on CPU. Fitted 60 LSTM epochs with Adam (learning rate 0.002, batch size 256, seed 42); selected epoch 59 using independent validation-event MAE. LSTM seed banks: train 11000–11119, validation 12000–12023, test 13000–13031. RF seeds: train 14000–14099, validation 15000–15023, test 16000–16031. Compared three 160-tree forests with minimum leaf sizes 2, 8 and 24; selected 8 on validation events, not on the final test bank. Test sets contain 2,434 LSTM targets and 2,383 RF targets. This is event-level synthetic validation, not a new historical time-series CV result.

Saved models/demo_live_v1/lstm.pt (22,321 bytes), rf.joblib (1,093,650 bytes), results/demo_live_v1/metrics.json, training_history.json, lstm_test_predictions.csv and rf_test_predictions.csv. Added an optional results directory argument for fresh-clone reproduction without overwriting checked-in reference scores; README explains the matching API metrics mount. No retraining is claimed for that CLI-only addition.

| Predictor | MAE | MSE | RMSE | R² |
| --- | ---: | ---: | ---: | ---: |
| LSTM (RPS) | 0.326654360 | 0.243546387 | 0.493504192 | 0.998945998 |
| Last value (RPS) | 1.080564309 | 3.673958064 | 1.916757174 | 0.984100113 |
| Known schedule (RPS) | 0.260662631 | 0.146589259 | 0.382869767 | 0.999365602 |
| RF regression (VMs) | 0.058228353 | 0.034148074 | 0.184791974 | 0.988211683 |
| RF rounded allocation (VMs) | 0.045740663 | 0.045740663 | 0.213870669 | 0.984209784 |
| Last value (VMs) | 0.137641628 | 0.139320185 | 0.373256192 | 0.951905030 |
| Known schedule (VMs) | 0.048678137 | 0.048678137 | 0.220631224 | 0.983195733 |

Both new demo models beat persistence. The known schedule is a stronger workload baseline and also beats the RF continuous MAE; it remains disclosed. These high scores are entirely synthetic, schedule-assisted evidence, and do not replace the historical Bitbrains tables or resolve their generalization limitations.

### Docker execution and verification

Initially Docker was unavailable to the sandbox PATH and its usual Program Files location. The user identified the running installation; the CLI was found under the user's AppData/Local/Programs/DockerDesktop/resources/bin. With the required sandbox access, actually connected to Docker Engine 29.9.2 / Desktop 4.97.0, ran `docker compose config --quiet`, and built/launched the stack using `docker compose up --build -d`. CPU wheels installed successfully. The six containers are workload, ml-service, decision-engine, backend, dashboard and prometheus. Models/metrics use read-only mounts; no privileged cAdvisor container is used.

Port 5173 was occupied by an existing Node process, so the dashboard's Docker binding was changed to localhost:5180 without stopping that process. A localhost health probe resolved to IPv6 while Nginx listened on IPv4; changing the probe to 127.0.0.1 fixed the false unhealthy state. All six final containers report running and healthy. Prometheus reports all four Python scrape targets up. Saved docker_services.json and deployment_verification.json with actual container state, target health and served asset hashes.

Executed the frontend production build both locally and inside Docker. Final Docker output: 649 modules, 654.08-kB JavaScript / 186.67-kB gzip and 10.69-kB CSS / 2.98-kB gzip. Build succeeded with Vite's existing bundle-size advisory. `git diff --check` passed; compiled all new Python modules. CUA inventory returned zero browsers/apps, so browser-rendered visual inspection and click-through QA could not be executed; no such verification is claimed.

Executed `.venv/Scripts/python.exe -m src.demo.verify --url http://127.0.0.1:5180` to completion with exit code 0 through Docker Nginx, gateway and real inference/decision services. Independently recomputed all held-out model/baseline metrics using scikit-learn. Initial strict comparison found only a 1.1284e-8 difference caused by compact CSV serialization of float32 baseline values; the verifier now records that maximum and checks a 5e-8 tolerance. Future CSV generation writes full Python float precision. This was a serialization-check issue, not improved model performance.

The verifier proved deterministic seeded generation, exclusion of future actuals, one-step predictions before observation, stable causal forecasts, idempotent step retries, stale-run rejection, and safe counts/host residual capacities. An early SHAP import attempted to save a font cache outside the workspace and was denied; verification now directs MPLCONFIGDIR to workspace tmp/matplotlib, and the final run passed. Real TreeSHAP was computed for all 70 seed-42 decisions, with maximum additive reconstruction error 1.243449787580175e-14; saved shap.json. SHAP remains a separate result rather than cluttering the requested simplified screen.

| Seed | Start RPS | Peak actual RPS | Final RPS | Cycle LSTM MAE (RPS) | Planning transitions (step:state) |
| --- | ---: | ---: | ---: | ---: | --- |
| 42 | 10.417692 | 45.912128 | 0 | 0.246300109 | 0:normal, 11:warning, 13:critical, 37:warning, 38:normal |
| 43 | 9.566095 | 43.711073 | 0 | 0.280618397 | 0:normal, 12:warning, 14:critical, 36:warning, 38:normal |
| 44 | 5.857959 | 45.097753 | 0 | 0.310295229 | 0:normal, 12:warning, 14:critical, 36:warning, 37:normal |

All three 70-observation runs reached five recommended VMs at peak, admitted at most four, had zero placement-capacity violations, and ended at zero actual RPS with zero recommended VMs. Saved the full seed-42 frame sequence and per-run MAE/MSE/RMSE/R² for one-step and each 5–30 minute planning horizon in http_verification.json. The final HTTP check confirms that the current Docker HTML/JS/CSS and metrics are served correctly. The verifier resets its test run on completion; the final inspection preserves any subsequently started presentation cycle.

### Run / verify and remaining input

The stack is already running. Open http://localhost:5180/ and click Generate workload. For monitoring, open http://localhost:9090/targets or the capacity-planner group in Docker Desktop. Restart with `docker compose up --build -d`; inspect with `docker compose ps`. Independently rerun `.venv/Scripts/python.exe -m src.demo.verify --url http://127.0.0.1:5180` when no presentation is in progress, because it drives and resets the shared demo run.

No additional approval is needed for the completed UI/Docker request. The older PDF and paper are preserved descriptions of earlier research results; this revision does not silently substitute demo scores into them. Any later paper revision must keep historical and synthetic experiments distinct. No Git commit/push or real hypervisor provisioning was performed.


## 2026-12-09 — Resource-capacity RC1: corrected scope and measured-data preparation

The user approved the revised goal: predict whether configured infrastructure can cover future measured resource demand and explain what must expand, without generated RPS/latency or a known future schedule. The user explicitly authorized completing the work in one go and subsequently authorized recovery after a laptop crash without further questions. This supersedes the earlier synthetic-target and per-phase waiting requirements for this revision. projectDescription.md and Survey_paper.pdf remain unchanged.

Read the full project description, existing services and manifests, and inspected the raw semicolon/tab schema directly. All 1,250 cleaned CSVs and 10,312,121 rows were actually loaded and validated. Raw files and prior preprocessing were preserved. An initial filename scan encountered per_vm_summary.csv; fixed numeric-VM filtering. The attempted complete-1,250-VM fleet had no valid timestamp (observed counts range from 79 to 1,219), so it was not used as if missing rows meant zero demand. A training-complete 25-VM cohort was then trained/evaluated as resource_capacity_v1, but its test targets were constant and R² undefined. That diagnostic and its models/results are preserved, not promoted or hidden.

Executed `.venv/Scripts/python.exe -m src.resource_capacity.prepare` to load all sources again into deterministic groups [1..5], [6..10], … [1246..1250]. Prepared data/processed/resource_capacity_v2/groups.npz, first-group fleet_complete.csv, five real example traces and manifest.json. Of 2,160,250 possible group timestamps, 1,849,489 are complete and 310,761 are excluded. No missing measurements are imputed or changed into zeros; input histories and target spans must be contiguous. Group membership is fixed by ID rather than test demand or graph appearance. Of 250 groups, 229 have enough training history; 21 exclusions are listed explicitly. This corrects the availability-selection bias of the inactive diagnostic cohort.

Input/approval: none blocking the authorized revision. The physical inventory is not in Bitbrains; an editable, labeled planning profile is required rather than pretending to know actual hosts.

## 2026-12-09 — Resource-capacity RC2: executed LSTM/RF training and full metrics

Executed `.venv/Scripts/python.exe -m src.resource_capacity.train` for the unpromoted 25-VM diagnostic, then `.venv/Scripts/python.exe -m src.resource_capacity.train_shared` for the active v2 shared forecasters. No earlier model weights were overwritten. Active outputs are models/resource_capacity_v2/lstm.pt, rf.joblib and metadata.json, plus result tables, predictions, normalization/selection metadata and full training histories in results/resource_capacity_v2/.

The chronological global split is 70%/15%/15%. Fixed groups supply up to 80 training, 24 validation and 32 test origins, uniformly distributed over valid timestamps: 18,320 / 5,328 / 6,912 examples. The displayed group is real VMs 1–5, with an additional dense 1,274-origin test set. Targets are later measured CPU MHz, used memory KB and RX+TX KB/s at 5, 15 and 30 minutes. Twelve historical observations and calendar features are used. No generated application metrics, artificial demand curve, future schedule, or VM-count label enters this path. Baselines use the original raw observed values, avoiding float32 round-trip error on constant signals.

Three LSTM configurations completed 60 epochs each. Selected 32 units / AdamW learning rate 0.001, epoch 59, using validation normalized MAE. RF uses 25 temporal/calendar features and nine normalized resource-residual outputs. Four configurations were genuinely fitted in three expanding timestamp-based CV folds with a gap longer than the 30-minute target horizon. Selected 120 trees, unrestricted depth, leaf size 20, max_features 0.8. The serving method per resource/horizon is frozen on normalized validation MAE, including persistence and moving average; test results are not used to change that selector. At five minutes, serving uses LSTM for CPU/network and RF for memory; 15/30-minute heads use LSTM.

Active five-minute full metrics across sampled test groups (all horizons and dense displayed-group metrics are in metrics.json/metrics.csv and IMPLEMENTATION.md):

| Resource (source units) | Predictor | MAE | MSE | RMSE | R² |
| --- | --- | ---: | ---: | ---: | ---: |
| cpu_mhz | lstm | 638.521650353 | 14729232.1327 | 3837.86817552 | 0.924741079523 |
| cpu_mhz | random_forest | 708.785905339 | 18029962.0247 | 4246.17027741 | 0.907876020555 |
| cpu_mhz | last_value | 550.533096089 | 14416202.4471 | 3796.86745188 | 0.926340502765 |
| cpu_mhz | moving_average | 1155.50644609 | 33782894.8048 | 5812.30546383 | 0.827386507952 |
| memory_kb | lstm | 502595.174018 | 5.76906723093e+12 | 2401888.26362 | 0.915163915345 |
| memory_kb | random_forest | 526592.462503 | 5.71276258051e+12 | 2390138.61115 | 0.915991894271 |
| memory_kb | last_value | 595745.490352 | 1.07668384102e+13 | 3281286.09088 | 0.841669999972 |
| memory_kb | moving_average | 858780.396977 | 1.48199467357e+13 | 3849668.39295 | 0.782067671337 |
| network_kb_s | lstm | 341.822167609 | 6337986.41677 | 2517.53578262 | 0.646317042923 |
| network_kb_s | random_forest | 396.302508336 | 6222967.61103 | 2494.58766353 | 0.652735515393 |
| network_kb_s | last_value | 298.613571604 | 5834260.84799 | 2415.42146384 | 0.674426782674 |
| network_kb_s | moving_average | 442.043994798 | 6959242.97556 | 2638.03771307 | 0.611648641577 |

Earlier resource_capacity_v1 diagnostic five-minute metrics are recorded below to avoid hiding the completed, scientifically unsuitable fit. All held-out targets there were constant; undefined R² is not replaced with an invented number. All horizons remain in its versioned metrics.json.

| Resource (source units) | Predictor | MAE | MSE | RMSE | R² |
| --- | --- | ---: | ---: | ---: | ---: |
| cpu_mhz | lstm | 0.245474692247 | 0.364024009176 | 0.603344022243 | undefined |
| cpu_mhz | random_forest | 0.0459271944587 | 0.00360576198078 | 0.0600479973086 | undefined |
| cpu_mhz | last_value | 0 | 0 | 0 | undefined |
| cpu_mhz | moving_average | 0 | 0 | 0 | undefined |
| memory_kb | lstm | 8564.71454998 | 110420639.478 | 10508.1225477 | undefined |
| memory_kb | random_forest | 184.419432859 | 89936.7219491 | 299.894518038 | undefined |
| memory_kb | last_value | 0.0661318134516 | 0.0043734167504 | 0.0661318134516 | undefined |
| memory_kb | moving_average | 0.137029015925 | 0.0187769512053 | 0.137029015925 | undefined |
| network_kb_s | lstm | 0.0427799533475 | 0.00309635999382 | 0.0556449458066 | undefined |
| network_kb_s | random_forest | 0.00200007147931 | 1.10343361855e-05 | 0.00332179713191 | undefined |
| network_kb_s | last_value | 1.26234470876e-07 | 1.59351416374e-14 | 1.26234470876e-07 | undefined |
| network_kb_s | moving_average | 7.7486836858e-07 | 6.00420988626e-13 | 7.7486836858e-07 | undefined |

Persistence wins some actual CPU/network comparisons. Memory forecasting improves, and the displayed group's network R² is weak. These findings remain visible; no synthetic high-score experiment is substituted. The historical period has been inspected during development, so the paper describes exploratory internal temporal evaluation rather than pristine external confirmation. Only the descriptive group-scope text in this revision's metadata/manifests was corrected after preparation to distinguish 250 prepared groups from 229 training-eligible groups; numerical arrays, selectors and trained weights were unchanged.

Input/approval: none. Actual inventory values still must be entered by the operator to assess that inventory rather than the example budget.

## 2026-12-09 — Resource-capacity RC3: capacity warnings, independent evaluation and SHAP

Implemented pure, unit-consistent capacity checks in src/resource_capacity/planning.py. Assessed demand is the maximum of current measured demand and the +5/+15/+30-minute forecasts. Required installed capacity is assessed demand divided by usable fraction, initially 0.85. Shortage is max(0, required minus configured installed capacity). Positive shortage warns with expansion quantities; near-limit pressure warns amber; missing capacity prevents an overall all-clear. Current overload is explicitly labeled reactive, not advance prediction. Optional host-vector arithmetic gives only a pooled-capacity estimate; physical placement feasibility is not claimed. Disk throughput is not converted to invented storage GB.

The initial capacity profile is the displayed group's training-demand P90 divided by 0.85, explicitly an example assumption. Values can be replaced in the UI, without changing demand or predictions, and persist under ignored data/runtime_capacity/. No new BFD/VM-count results are claimed for the revised warning-only scope; prior placement results remain archived.

Executed `.venv/Scripts/python.exe -m src.resource_capacity.evaluate`. Independently reproduced all 90 metric rows with scikit-learn, all 5,328 validation examples and the exact selector, chronological CV boundaries, saved-model forecasts and exclusion of future actuals. Reload differences were 0 for LSTM and 3.725290298461914e-9 in the RF's target-unit comparison. Real TreeSHAP covered 64 origins × nine RF outputs × 25 features, with normalized additivity error 1.9761969838327786e-14. Contributions explain RF residuals before clipping, not LSTM or causal capacity decisions. Saved shap_contributions.csv, independent_metrics.csv, validation_selection.csv, evaluation_verification.json, capacity_alert_metrics.csv and forecast_validation.png. Visually inspected the generated three-resource forecast plot.

Warning evaluation reports TP/FP/FN/TN, precision, recall and F1 under the declared example budget for all models/horizons. These are retrospective resource-threshold events, not physical SLA measurements. See IMPLEMENTATION.md for the actual selected-versus-baseline count tables. Unsignaled spikes can be missed, and the measured-current safeguard does not retroactively count as successful forecasting.

Input/approval: none. No claim of measured latency, SLA improvement, energy saving, live provisioning or per-host feasibility is made.

## 2026-12-09 — Resource-capacity RC4: working services, Docker and dashboard

Created src/resource_capacity/service.py with recorded-replay, ML-inference, capacity-decision and API-gateway roles. The replay sends only past history to inference. Saved forecasts retain issue and target times. Added clock-based test-window selection, pause/resume/reset and playback speeds; clock windows are not chosen using model scores. Capacity edits persist separately from read-only model/results mounts. Source and served predictions were verified against actual recorded targets and saved-model outputs.

Updated dashboard/src/ResourcePlanner.tsx, App.tsx, demo.css, Dockerfiles, Compose, startup helper and pandas pin. The large 350-pixel graph now switches CPU/memory/network and 5/15/30-minute horizon, showing measured demand, forecast, fixed installed capacity and usable capacity after reserve. Five cards show actual VM measurements, not invented allocations. The banner identifies limiting resources and quantities to expand. Example-inventory status is visible. The active UI contains no methodology panel or RPS generator. The legacy static packager now rejects both live-service interfaces rather than creating an unusable ZIP.

Local integration caught a missing resource constant and a cold model-loading timeout. Fixed both; the ML role now finishes model loading before its health endpoint becomes ready. Forest one-row inference uses one worker for deterministic, low-overhead responses. A full native 180-observation integration run then passed; its record is native_http_verification.json. Temporary native workers were stopped after verification.

Registry downloads repeatedly disconnected and slowed to tens of KB/s. A fresh dependency install did not finish and is not claimed complete. Tagged the existing project's exact-version CPU image as capacity-planner-dependencies:20261209 and built the optional inference-cached target. The build asserts torch 2.15.0, numpy 2.5.5, scikit-learn 1.9.1 and joblib 1.6.0. An ignored local .env selects this executed path; .env.example retains the clean registry-install target for other machines. Source dependency installation is separate from COPY layers for future caching. Actually built images, deployed `docker compose up -d`, and verified all six services healthy: workload, ml-service, decision-engine, backend, dashboard and prometheus. Port 5180 avoids the user's existing Node service on 5173. Models and reference outputs are mounted read-only.

Production TypeScript/Vite builds succeeded. The final served bundle is approximately 659.04 kB JavaScript (188.38 kB gzip) and 12.64 kB CSS (3.42 kB gzip), with the existing Vite bundle-size advisory. HTTP delivery and asset hashes are recorded. Browser visual/click-through QA could not execute because CUA reported zero connected browsers and apps; no browser verification is claimed.

Input/approval: none. The standard clean-install Docker target remains unverified to completion in this run; the cached-image path was built and actually executed.

## 2026-12-09 — Resource-capacity RC5: final verification, documentation and crash recovery

Executed `.venv/Scripts/python.exe -m src.resource_capacity.verify_http` through Docker Nginx and all actual Python services. Two clock-selected windows completed 360 measured observations. All source checks, reloaded-model comparisons, future-observation exclusion, retry/stale-run handling, valid capacity boundary cases, invalid-capacity rejection, missing-capacity handling, unchanged forecasts under capacity edits and the separate reactive safeguard passed. Default example-profile states were 189 normal, 59 warning and 112 critical. Boundary test profiles are explicitly configured test cases, not fabricated workload or actual physical hosts. Saved http_verification.json and compressed replay_frames.json.gz; the verifier restored prior settings and reset its test replay.

The laptop crash interrupted documentation/final packaging after successful model and integration execution. On resumption, checked that saved weights/results survived and all six Docker services were healthy. Did not repeat heavy preprocessing or training. Post-recovery smoke checks confirmed real model inference still matches the saved results, persisted capacity matches the API, all four Prometheus targets are up, and the served HTML/JS/CSS are the measured-resource interface. Saved deployment_verification.json and docker_services.json. No other user services were stopped.

Updated README.md and created IMPLEMENTATION.md from executed results, with all three horizons, every model/baseline's MAE/MSE/RMSE/R², displayed-group metrics, warning precision/recall counts, architecture, real-versus-configured data model, limitations and future work. Preserved the earlier TeX draft, PDF, survey and synthetic experiments rather than silently replacing their evidence. Transcribed all 18 survey bibliography entries into paper/survey_references.json and an explicitly unverified provenance appendix; unrelated/unverified citations and the survey's benchmark numbers are not used as current results. The original project description was not regenerated.

Created output/ResourceCapacity-v2-Artifacts.zip containing matching saved models, displayed measured traces, result records and current documentation. The bundle is not a standalone executable or a copy of all raw training data; restore it into a clean source checkout and follow README startup instructions. ZIP CRC and every payload SHA-256 were actually verified. Package record:

```json
{
  "archive": "output\\ResourceCapacity-v2-Artifacts.zip",
  "bytes": 16782172,
  "sha256": "0d5c41942265f63b8f0d715ac6f92e448d5bcf1ce39d4dfe774cec884ab1dca0",
  "payload_files": 27,
  "zip_crc_verified": true,
  "payload_sha256_verified": true
}
```

Run: open http://localhost:5180/, configure actual available resources, choose a recorded window, and click Replay measured workload. The 9 Sep 2013 12:00 UTC excerpt at higher playback speed shows a real recorded rise/plateau/recovery; it is not a scheduled input to the predictor. Prometheus: http://localhost:9090/targets. Verification commands and clean-workspace reproduction are in README.md. Initial budgets remain assumptions until replaced with actual inventory. No additional user approval is required for this completed, authorized revision. No Git commit/push, publication, real VM creation or production-capacity guarantee was performed or claimed.


## 2026-12-09 — Live HTTP L1: user-requested replacement of replay with actual traffic

The user explicitly requested real Docker application traffic generated from terminal commands, live actual/predicted request-rate lines instead of resource GHz or replay, and SHAP on the interface. Implemented that corrected scope. Bitbrains cannot provide measured RPS labels; this revision uses newly collected application measurements and does not present old Bitbrains or synthetic-RPS metrics as live-model accuracy. Archived the previous Compose configuration as docker-compose.bitbrains.yml and preserved earlier models/results. The original project description and survey were not changed.

Created src/live_requests/app.py: a genuine HTTP /work endpoint performing 150,000-iteration PBKDF2 work per admitted request, four processing workers, actual measured duration and busy/503 responses. Health, telemetry, homepage and dashboard requests do not count as workload. Added a manual-request homepage and actual-counter log output. Created load.py: a bounded, open-loop HTTP generator with constant, gradual demo and unexpected-jump profiles. It sends actual packets and records offered/sent/success/error counts and client latency. Its future profile is not sent to inference.

The active Compose stack now runs application, ml-service, backend, dashboard and prometheus. Transient loadgen containers run only during terminal commands. Resource limits include 0.75 CPU / 256 MiB for the work application and 1 CPU / 1.5 GiB for inference. These software roles are not five VMs. Old replay-only orphan containers were removed within this Compose project; source, bind-mounted data and research records were preserved. Existing user services outside this project were not stopped.

Executed Docker builds and actual capacity load tests at 4, 8, 12 and 18 RPS. Lab requirements: client p95 ≤500 ms, failed requests ≤1%, delivery ≥90%. Four/eight/twelve passed. Eighteen had 0.021 failed fraction and failed. The saved validated lower bound is 12 RPS, not a claimed exact physical maximum. Benchmark inputs and measured responses are in capacity_benchmark.json.

## 2026-12-09 — Live HTTP L2: measured dataset, real training, metrics and SHAP

Executed `.venv/Scripts/python.exe -m src.live_requests.experiment --docker <located Docker CLI> --duration 90`. Four train runs, one validation run and one held-out run transmitted actual HTTP requests. A system-clock discontinuity made the original held-out wall-clock interval about 64 seconds longer than monotonic elapsed time. Preserved and excluded that capture BEFORE model fitting, implemented monotonic-clock-anchored application buckets and cross-container forecast deadlines, and executed recollect_test.py to collect a new independent 90-second test. The anomalous data was not silently treated as valid zero demand; clock_anomaly.json records it.

Valid dataset: 528 actual measured one-second records, 88 interior seconds from each of six valid runs. Training/validation/test windows: {'train': 264, 'validation': 66, 'test': 66}. Windows contain 12 closed historical seconds of received RPS, successful completions, errors and measured p95 latency. They do not cross run boundaries. Targets are the future bucket +2 RPS and future +2…+6 / +2…+11 mean RPS. The offset avoids calling the currently underway second a forecast. All observed inputs precede the target interval. The deployed predictor metadata contains normalizers/model descriptors and collection counts only; unused full collection provenance was preserved under results, outside the predictor container, rather than supplying future generator controls to inference.

Actually executed `.venv/Scripts/python.exe -m src.live_requests.train`. Three 16-unit LSTM configurations trained with learning rates 0.003/0.001/0.0005, AdamW, batch 32, training-only scales and early stopping. Best epochs/run lengths were 66/81, 67/82 and 68/83 respectively; selected 0.003 from validation MAE. RF compared six depth/leaf settings in three chronological CV folds with an eleven-row target gap, and fitted 120 trees with unrestricted depth and leaf size 2. Both weights are saved under models/live_requests_v1/. All model/baseline metrics are actual computed values stored in metrics.json and test_predictions.csv. LSTM was the validation-selected learned default; the graph lets users compare both learned predictors. Simple baselines remain visible even when they win.


### Actual held-out target: next_full_second

| Model | MAE RPS | MSE | RMSE RPS | R² |
| --- | ---: | ---: | ---: | ---: |
| lstm | 1.4640865344 | 7.76582011878 | 2.78672211008 | 0.794444166318 |
| random_forest | 1.37213784672 | 7.67892738342 | 2.77108776177 | 0.796744156323 |
| last_value | 1.07575757576 | 8.28787878788 | 2.8788676225 | 0.780625638034 |
| moving_average | 3.02020202984 | 24.9646468144 | 4.99646343071 | 0.339203238031 |
| linear_trend | 1.59653679654 | 10.2784910328 | 3.20600858277 | 0.727935522466 |

### Actual held-out target: next_5s_mean

| Model | MAE RPS | MSE | RMSE RPS | R² |
| --- | ---: | ---: | ---: | ---: |
| lstm | 2.43739448786 | 12.3647960892 | 3.51636120005 | 0.655901928441 |
| random_forest | 2.18957419432 | 12.0853650268 | 3.47640116023 | 0.66367817392 |
| last_value | 1.77575757576 | 14.24 | 3.77359245282 | 0.603717157675 |
| moving_average | 3.76414143822 | 30.9793943075 | 5.56591360942 | 0.13787904286 |
| linear_trend | 2.6683982684 | 21.4300309215 | 4.62925813943 | 0.403626856414 |

### Actual held-out target: next_10s_mean

| Model | MAE RPS | MSE | RMSE RPS | R² |
| --- | ---: | ---: | ---: | ---: |
| lstm | 3.25477210139 | 16.6799683682 | 4.08411169879 | 0.54231451032 |
| random_forest | 2.83287736492 | 15.9993317288 | 3.99991646523 | 0.560990655665 |
| last_value | 2.50151515152 | 20.9062121212 | 4.57233114737 | 0.426349635633 |
| moving_average | 4.52323234732 | 37.7847478799 | 6.14692995567 | -0.03678439036 |
| linear_trend | 3.85432900433 | 40.0691434756 | 6.33001923185 | -0.0994664466883 |

The last-value baseline wins held-out MAE; learned models slightly improve squared error on the next-full-second target. These are short controlled-laboratory results, not production-user forecasting accuracy. Measured load-control experiments are distinct from invented application labels. The data/manifest/model/results are preserved for audit, with no cosmetic performance replacements.

Implemented exact empirical interventional RF SHAP over all 32 coalitions of five features and 20 actual training-background rows. It is not tree impurity importance. Executed the installed shap.ExactExplainer for an independent cross-check: maximum difference 1.7763568394e-15, additive error 1.7763568394e-15. The live panel reports signed RPS contributions plus expected base RPS equal to the RF forecast. It explicitly explains RF only, not LSTM; correlated interventional features do not establish causality. No SHAP library installation was needed inside Docker because the exact finite-coalition calculation uses the same verified definition; the native SHAP library check was actually run.

## 2026-12-09 — Live HTTP L3: working graph, independent live test and final deliverables

Updated the default dashboard to LiveRequests.tsx: automatic live polling, actual RPS and previously issued forecast at matching target timestamps, a flat validated-RPS capacity line, LSTM/RF selector, measured arrival/success/error/latency cards, live SHAP bars, capacity warning and runnable terminal commands. There is no replay control or GHz chart in the active experience. The capacity warning compares current/forecast RPS with measured validated capacity plus 15% headroom and distinguishes reactive overload. It recommends additional throughput to validate, replicas/CPU only as engineering actions to benchmark—not magically linear scaling or automatic provisioning.

Actually executed a new 60-second Docker load through verify.py after fitting. The application received 523 work requests, exactly matching 523 sent requests; 483 succeeded and 40 failed during overload. Client p95 was 545.024544 ms. The test verified CPU-work responses, exclusion of monitoring requests from workload counters, 113 live dashboard/source comparisons, 49 on-time forecasts with observed targets, forecast issuance before target intervals, no dependence on injected future-schedule data, and live SHAP reconstruction. Capacity state-poll counts were {'normal': 72, 'warning': 3, 'critical': 38}; these are polling snapshots, not seconds of lead time. Saved live_verification.json, live_forecasts.json and independently matched live_observed_forecast_pairs.csv. Live scores apply only to available on-time forecasts and are not substituted for the full held-out comparisons.

Independent scikit-learn recomputation reproduced all 15 held-out metric comparisons. Final smoke checks confirmed the delivered live HTML/JS/CSS, source counters, trained inference and all five healthy containers; all three Prometheus targets are up. Stored deployment_verification.json and docker_services.json. Frontend TypeScript/Vite builds passed with the existing bundle-size advisory. Browser visual/click-through QA remains unavailable because there is no connected browser surface; no visual QA is claimed.

README.md now leads with the live commands and actual RPS results. LIVE_DEMO.md and the updated three-person PRESENTATION_GUIDE.md explain Raksha's introduction, Soham's live architecture/demo/SHAP, and Sangam's results/limitations/future work. Preserved the prior resource README in paper/Bitbrains_Resource_README.md and the prior presentation guide in workspace tmp. IMPLEMENTATION.md received a scope notice preserving its archived resource-study metrics. Existing measured-resource and earlier synthetic experiments were not overwritten or relabeled as live RPS evidence. Updated startup checks and static-packager guard for the live app.

Created output/Live-HTTP-RPS-Artifacts.zip with matching model weights, valid measured inputs, full result records and current instructions. Verified ZIP CRC and every included payload SHA-256. Package record: {"archive": "output\\Live-HTTP-RPS-Artifacts.zip", "bytes": 486864, "sha256": "679e3a457c912fb3855fb1a217f99108f4fd625638fc350070a35f57404f592f", "payload_files": 29, "crc_verified": true, "sha256_verified": true}.

Present: open http://localhost:5180/ and run `docker compose run --rm loadgen --profile demo --duration 90` in another terminal. For a surprise jump use `docker compose run --rm loadgen --profile surprise --duration 60 --peak 20`. Select Random Forest + SHAP to connect the graph directly to its live explanation. The real app homepage is http://localhost:9000/. Ended test generators are removed; application/model services remain running for the user. No Git commit/push or publication was performed. No additional input is needed for this authorized live demonstration; longer independent traffic collection and broader benchmarks remain necessary before production/paper generalization claims.

## 2026-12-09 � Live dashboard refinement and LSTM SHAP

Requested work: remove workload terminal instructions from the dashboard, show four VM specifications, explain LSTM as well as RF, and refine the UI using the apple-design skill. No training scores or model weights were changed.

Actually completed:
- Removed the entire terminal-command section; commands remain in LIVE_DEMO.md.
- Added four proposed VM cards: Application (2 vCPU / 4 GB / 40 GB SSD), Prediction (4 vCPU / 8 GB / 60 GB SSD), API & dashboard (2 vCPU / 4 GB / 40 GB SSD), Monitoring (2 vCPU / 4 GB / 80 GB SSD). All are explicitly proposed, not provisioned. These illustrative specifications are not measured capacities and do not alter the 12-RPS measured limit. Docker containers remain the actual deployment.
- Refined typography with system fonts, spacing, neutral surfaces, a translucent sticky navigation bar, restrained blue/green accents, responsive cards, clear focus indicators and reduced motion/transparency/contrast support. Preserved the main 350px live chart.
- Added exact grouped interventional LSTM SHAP for four whole 12-second channels: arrivals, successful completions, failures and p95 latency. Enumerates all 16 coalitions over 12 measured training windows only. Explains the same clipped/rescaled model outputs served live. Grouped values are not individual-timestep explanations or causal effects. The selected model controls both the graph and its SHAP panel.
- Saved models/live_requests_v1/lstm_shap_background.npy; training now writes this background for future fits. Added src/live_requests/verify_lstm_shap.py and updated model.py, service.py, train.py, LiveRequests.tsx, live.css, README.md and LIVE_DEMO.md.

Execution/verification:
- .venv/Scripts/python.exe -m src.live_requests.verify_lstm_shap: eight held-out windows, all three outputs. Independent shap.ExactExplainer maximum difference 3.552713678800501e-15; maximum reconstruction error 8.881784197001252e-16 RPS. Median local computation 1.9957 ms. Saved results/live_requests_v1/lstm_shap_verification.json.
- npm.cmd run build: TypeScript and Vite passed; large-bundle advisory remains. Initial npm invocation was blocked by PowerShell script execution policy; using npm.cmd resolved it without changing policy.
- docker compose up -d --build ml-service backend dashboard: built and deployed. All five always-on services healthy.
- docker compose run --rm loadgen --profile demo --duration 35 --peak 15: 274 actual HTTP requests sent, 269 successful, five failed, zero generator drops, measured client p95 325.038972 ms.
- Live verification: 60 sampled API responses spanning 19 distinct forecast targets. Both models' contributions sum to their own served next-second predictions. Maximum LSTM reconstruction error 2.980232238769531e-7 RPS; RF error 2.220446049250313e-15. All stored forecasts checked were issued before their target. Saved results/live_requests_v1/dashboard_shap_live_verification.json. Samples are repeated observations, not 60 distinct forecasts or an accuracy evaluation. Missed inference deadlines remain excluded and counted; this check does not establish full forecast coverage.
- Verified deployed JavaScript contains LSTM SHAP support and no removed terminal heading; Python compileall and git diff --check passed.
- Browser visual review unavailable: computer-use inventory returned no apps or browsers. No screenshot or visual validation is claimed. Python HTTP polling was slow in this environment; PowerShell HTTP checks independently passed.

Scope and limitations: four VM specifications are proposed only; no VM provisioning, capacity benchmark replacement, model retraining or performance-metric alteration occurred. Existing trained LSTM and RF were reused. Independent SHAP verification is reproducible with the command above. Refresh http://localhost:5180 and switch LSTM + SHAP / Random Forest + SHAP. No further input is required for the requested changes.

## 2026-12-09 � Latest metrics comparison PDF

Created output/pdf/Latest_Model_Performance_Comparison.pdf, a single-page comparison of Random Forest, LSTM, persistence and 12-second moving-average baselines for next-full-second RPS and five-/ten-second mean RPS. Every MAE, MSE, RMSE and R2 value comes directly from results/live_requests_v1/metrics.json. Next-second RF: MAE 1.372138, MSE 7.678927, RMSE 2.771088, R2 0.796744. LSTM: 1.464087, 7.765820, 2.786722, 0.794444. Persistence: 1.075758, 8.287879, 2.878868, 0.780626. Moving average: 3.020202, 24.964647, 4.996463, 0.339203. MAE/RMSE units are req/s; MSE units are squared req/s. The PDF explicitly reports the baseline's MAE advantage, explains SHAP, and states that comparable model-only latency has not been benchmarked rather than repeating old synthetic estimates. No model training or metrics changed.

Executed .venv/Scripts/python.exe scripts/create_latest_metrics_pdf.py using ReportLab. Rendered with available PyMuPDF (Poppler unavailable); inspected the final page PNG and verified text values. Source generator: scripts/create_latest_metrics_pdf.py. Final PDF: one page, 4372 bytes. No input or approval remains for this document request.


## 2026-12-11 - Live resource-specific scaling and unseen Docker workloads

Completed the resource decision layer begun before the interrupted startup. No source project description, survey, saved weights or historical model metrics were changed. Existing LSTM/RF remain request-rate models. Resource choice is an explicit measured-pressure/headroom policy, not a newly trained CPU/RAM/network classifier.

Implemented:
- src/live_requests/resources.py reads actual cgroup v1/v2 CPU quota/use/throttling, working memory/limit/pressure and real non-loopback interface byte/error counters. Docker Desktop on this machine uses v1; the initial v2-only probe failed and was corrected to support both. Missing/stale counters remain unavailable, not fabricated zeros.
- scaling.py/service.py provide separate CPU, memory and application-bandwidth actions, quantities and evidence. CPU uses measured pressure and the saved same-workload quota experiment; RAM uses 85% working-set utilization/pressure events and a derived 30%-headroom target; bandwidth uses actual delivered payload utilization and observed requested bytes under an enforced application egress allowance. CPU-task capacity is not reused for memory/network workloads.
- workloads.py/app.py execute real CPU hashes, a bounded expiring RAM cache, and real HTTP payload transfers with a shared bandwidth limiter. No privileged container, Docker socket mount or physical NIC capacity claim was introduced. Memory sizes are bounded to 80% of actual container capacity, and expire after eight seconds without refresh.
- Compose accepts APPLICATION_CPUS, APPLICATION_MEMORY and APPLICATION_EGRESS_MBPS. The dashboard shows all three actions and labels memory/network request forecasts as outside the CPU-task training distribution. Both selected-model SHAP explanations remain live; SHAP explains the request model, not a causal hardware diagnosis.
- commandsLatests.md includes all setup, real workload, upgrade, reset, inspection, verification and stop commands. README.md updated. No Git commit/push or user notes modification occurred.

Actual execution:
- Started Docker Desktop; built and ran the five-service stack with docker compose up -d --build.
- Earlier preserved CPU intervention: 0.75 vCPU failed 18 RPS (18.61% failed initially, 4.72% on return). At 1.5 vCPU, 18 and 26 RPS passed with zero failures, client p95 83.982/54.550 ms. Saved in results/live_requests_v1/resource_scaling_benchmark.json with raw samples and client logs. Original quota restored.
- .venv/Scripts/python.exe -m unittest src.live_requests.test_scaling -v: eight policy tests passed, including unknown telemetry, RAM pressure, calibrated and uncalibrated network cases, and insufficient CPU profiles. Test fixtures are synthetic and are not counted as real workload evidence.
- .venv/Scripts/python.exe -m src.live_requests.verify_resources --docker <installed Docker CLI> --duration 25: seven new controlled cases, fresh seeds, fixed models, actual HTTP observations, before/after resource interventions. Final run: results/resource_unseen_20261211_220700/.

| Case | Recommended resource | Steady samples matching expectation | Failed / sent | Client p95 (ms) |
| --- | --- | ---: | ---: | ---: |
| quiet-control | none | 23/23 | 0/76 | 50.063 |
| cpu-before | cpu | 21/21 | 15/450 | 262.785 |
| cpu-after | none | 22/22 | 0/450 | 47.190 |
| memory-before | memory | 23/23 | 0/50 | 326.699 |
| memory-after | none | 23/23 | 0/50 | 313.653 |
| network-before | network | 25/25 | 49/75 | 4067.205 |
| network-after | none | 20/20 | 0/76 | 227.791 |

Applied peak observed recommendations: CPU 0.75 -> 1.5 vCPU; RAM 256 -> 384 MiB; application egress allowance 2 -> 9 Mbps. RAM working-set fraction peaked at 89.235% before and 56.989% after. Bandwidth is application shaping of actual payload bytes, not physical network hardware. The final run passed the declared >=80% expected-state criterion in all cases; observed samples all matched expectations. These repeated snapshots are correlated and must not be presented as independent production classification accuracy.

Validation corrections and limitations:
- First run resource_unseen_20261211_220220/ is preserved but rejected by audit.json. Its verifier chose the final lower 7-Mbps target and only checked that the expected state appeared once; the system still correctly warned in 20/24 post-upgrade network samples. Corrected the driver to apply the peak observed target and require >=80% expected steady samples, then reran all seven cases without model tuning. Do not cite the first run's original status as successful before/after validation.
- Independently computed MAE/MSE/RMSE/R2 for LSTM, RF, persistence and moving average on matched available on-time predictions: evaluation_with_baselines.json. Only 66 available pairs were captured across all cases; late forecasts remain excluded and counted. Steady short cases often have constant or nearly constant targets, making R2 undefined or unstable/negative. Baselines commonly win. No accuracy improvement is claimed, and memory/network results do not establish learned resource forecasting or generalization.
- Final production TypeScript/Vite Docker build passed (large-bundle advisory remains). HTTP checks verified deployed unseen-workload and bandwidth-scope labels, removed terminal instructions, live API/model readiness and all three Prometheus targets up. Five Docker services healthy. Browser-rendered visual review was not performed.
- Baseline allocations restored to 0.75 vCPU / 256 MiB / 2 Mbps. All generators finished. No upgrade occurs automatically. CPU/RAM targets describe application/container allocations; proposed VM cards are not provisioned VMs. Physical host spare capacity, VM placement and production SLAs are not established by these tests.

Verification commands are in commandsLatests.md. No further user input or approval is required for this requested extension.

Finalization note for the 2026-12-11 resource extension: the existing phase log contains legacy non-UTF-8 bytes. The finalizer's initial text read failed; its duplicate-entry guard now reads bytes, preserving all prior entries without rewriting them. One final readiness sample temporarily reported unavailable telemetry; a subsequent API inspection and final delivery verification passed. Missing/stale telemetry remains unavailable rather than reporting an all-clear. All test generators have stopped and the five Docker services remain running.


## 2026-12-11 - Stable resource panel, executed training reproduction and presentation guide

User request: fix the refreshing/error in What needs to scale; provide complete Colab training code with graphs in a separate Markdown file; draft a project README divided between Raksha, Soham and Amey.

UI/backend work completed:
- Found that the collector synchronously waited for ML inference; this could make otherwise available telemetry appear stale. service.py now runs telemetry collection independently from one latest-only prediction worker. Prediction failures are recorded separately from application connectivity. The before-target forecast gate remains in force.
- Added ResourceDecisions.tsx and resourceSnapshot.ts. Three cards are always mounted, including cold start. Missing samples retain last confirmed numbers and actions with a visible stale label; they are not presented as fresh recommendations. Stable keys and a memoized panel avoid replacing the section on unrelated graph updates. Reserved card/status space reduces layout jumps. Missing/non-finite numbers render safely. Fetches are abortable and timed out rather than remaining pending indefinitely.
- node dashboard/test/resource-panel.mjs (run from dashboard as node test/resource-panel.mjs): checked cold start, available -> unavailable -> recovery, retained actions and three rendered cards. Nine Python collector/policy tests passed, including a blocked-model fixture that permits four telemetry updates before inference is released. Fixtures are explicitly synthetic unit-test inputs, not measured experiment results.
- Production TypeScript/Vite build passed locally and in Docker; bundle-size advisory remains. Deployed backend/dashboard without replacing the workload app or deployed LSTM/RF weights.
- Actually executed scripts/verify_panel_live.py against real traffic. Paused only the project's ML container for at least 6.4 seconds, then resumed it in finally. All 16 API polls retained available/connected resources, across seven advancing measurement intervals. Source status and actual load log saved in results/ui_refresh_fix_20261211/. The reported received total is cumulative application traffic, not the size of this one test. Browser-rendered visual QA was not available; server-rendered component, type build and real HTTP tests were performed.

Training/code deliverables:
- Extended the canonical src/live_requests/train.py with isolated --data-dir/--results-dir/--model-dir paths and --plots, plus actual full-training MAE/MSE history logging. Architecture, seeds, hyperparameter search, split definitions and selection procedure are unchanged. Added plots.py for four real PNG/PDF figures plus metrics_table.csv.
- Actually ran .venv/Scripts/python.exe -m src.live_requests.train --data-dir data/live_requests --results-dir results/colab_reproduction_20261211 --model-dir models/colab_reproduction_20261211 --plots. All six measured CSV runs loaded, 264/66/66 windows. LSTM learning rates 0.003/0.001/0.0005 trained 81/82/83 epochs; selected epochs 66/67/68. RF ran six configurations with three chronological folds and selected unlimited depth, minimum leaf size 2, 120 trees. Both new model artifacts and exact RF SHAP verification saved separately.
- Computed all MAE/MSE/RMSE/R2 values for all three horizons and five predictors. Next-second LSTM: MAE 1.4640865344, MSE 7.7658201188, RMSE 2.7867221101, R2 0.7944441663. RF: MAE 1.3721378467, MSE 7.6789273834, RMSE 2.7710877618, R2 0.7967441563. Persistence: MAE 1.0757575758, MSE 8.2878787879, RMSE 2.8788676225, R2 0.7806256380. Moving average: MAE 3.0202020298, MSE 24.9646468144, RMSE 4.9964634307, R2 0.3392032380. Full new metrics/history/predictions are in results/colab_reproduction_20261211/.
- Independently compared 60 metric values with the preserved reference: maximum difference 3.552713678800501e-15. No cosmetic score change or superior-accuracy claim. Four generated graphs were opened and visually inspected: learning curves, three-horizon actual/predicted plots, baseline bars and calibration/residual plots.
- COLAB_TRAINING_GUIDE.md contains dependency checks, upload/data-hash verification, complete model/train/plot source cells, actual training invocation, inline figure display, metric table and artifact download. output/colab/AIProvisioning_Colab_Training.zip contains the six valid measured CSV runs, clean manifest, four source files, SHA-256 mapping and clearly separated reference metrics. Eleven data/code payload hashes, ZIP CRC and all three full source blocks in the MD were verified. Hosted Google Colab was not executed; the exact training source was executed locally. No claim of GPU training or production resource-classification accuracy is made.
- PRESENTATION_README.md covers data provenance, actual architecture, model details, live demo, metrics, SHAP, resource decisions, examiner questions, limitations and future scope. Roles: Raksha introduction/motivation/data; Soham architecture/working/demo; Amey results/limitations/future scope. README.md links both guides. User-created datasetNote.md/notess.md were not edited.

Issues/deviations: initial TypeScript build caught a missing type import after extraction, which was fixed before passing builds. Docker build was slow while the local training job ran but completed. CPU reproduction is intentional and matches the original training; Colab library differences may slightly change results. Reference models and old results remain untouched, and the test baseline still wins MAE. New results are isolated rather than replacing active model evidence. Prior phase entries were preserved; this entry is appended only. No approval or further input is required for the requested work.


## 2026-12-11 - Real Bitbrains 20-VM Google Colab workflow

User requested an exact Colab workflow for an honestly disclosed smaller Bitbrains experiment, rather than presenting Docker request-rate models as Bitbrains-trained models.

Actually executed:
- Selected raw IDs 1 through 20 in fixed numeric order, without filtering on demand or scores. All original CSV bytes remain untouched. These 20 files contain 262,746 raw rows. Existing bitbrains.py preprocessing produced 172,688 cleaned observations, with the documented semicolon/header checks, Unix-second timestamp correction, nearest five-minute bins, usage averaging/capacity maxima and no imputation.
- Created src/resource_capacity/colab_subset.py. Four fixed five-VM groups use exactly five observed members per bin; missing group bins remain unavailable. Valid-bin counts by group: 8,626 / 8,630 / 8,630 / 8,606. Forecasts concern measured CPU MHz, used memory KB and combined RX+TX KB/s. No request rate, latency, required-VM label or physical-host inventory was fabricated.
- Added explicit --data-dir and origin-cap arguments to the existing shared resource trainer. Defaults preserve the original 80/24/32 caps. The new Colab experiment uses 600/200/300 origins per group, yielding 2,400 train / 800 validation / 1,200 test windows, under chronological 70/15/15 boundaries and 12-point contiguous input windows. Outputs cover 5/15/30-minute horizons.
- Added optional --fold-local-normalization so RF CV refits normalization within each training fold; training target end precedes validation origin. Final model normalization uses only the outer training period. This correction is methodological, not a test-score-driven tuning change. Earlier small and initial larger runs remain preserved in their own model/results directories; the accepted guide/reference uses bitbrains20_colab_verified_20261211.
- Actually completed three LSTM configurations for 60 epochs each; selected 32 units / learning rate 0.001 / epoch 54. Actually ran four 120-tree RF configurations with three chronological folds; selected unlimited depth and leaf size 20. Saved new weights to models/bitbrains20_colab_verified_20261211/ and full MAE/MSE/RMSE/R2, baselines, predictions, history, normalization/selection metadata and manifests to results/bitbrains20_colab_verified_20261211/.
- Created and executed colab_plots.py: actual validation learning curves, first-group measured/predicted resource traces and four-group baseline comparisons, each PNG/PDF. All three graphs visually inspected. Initial Matplotlib attempted an unavailable user font cache; plot source now sets its cache inside the workspace.

Five-minute sampled four-group test results, all in original target units:

| Resource | Model | MAE | MSE | RMSE | R2 |
| --- | --- | ---: | ---: | ---: | ---: |
| cpu_mhz | lstm | 63.5983128 | 180066.276 | 424.342168 | 0.918432882 |
| cpu_mhz | random_forest | 61.7870214 | 149080.588 | 386.109555 | 0.932468899 |
| cpu_mhz | last_value | 41.0769461 | 138481.923 | 372.131594 | 0.937269923 |
| cpu_mhz | moving_average | 117.828972 | 549217.312 | 741.091973 | 0.751213419 |
| memory_kb | lstm | 166213.234 | 1.20860766e+12 | 1099366.94 | 0.523787022 |
| memory_kb | random_forest | 178392.769 | 1.16545216e+12 | 1079561.1 | 0.540791058 |
| memory_kb | last_value | 165060.017 | 1.11339331e+12 | 1055174.54 | 0.561303176 |
| memory_kb | moving_average | 211634.687 | 1.37918879e+12 | 1174388.69 | 0.456575016 |
| network_kb_s | lstm | 9.34870301 | 10463.7202 | 102.292327 | 0.405958474 |
| network_kb_s | random_forest | 20.9491064 | 17834.8839 | 133.54731 | -0.0125138565 |
| network_kb_s | last_value | 8.72232143 | 11277.1437 | 106.193897 | 0.359779167 |
| network_kb_s | moving_average | 19.1218776 | 19362.3391 | 139.148622 | -0.0992298424 |

Findings/limits: persistence wins five-minute CPU and memory test comparisons; LSTM improves network RMSE/R2 modestly versus persistence but not MAE; RF network R2 is negative. The dense first-group evaluation is reported separately and is not substituted for the main four-group result. RF fold-local normalized CV errors are very large for these evolving traces and remain recorded; no attractive numbers were substituted. The first-20-ID subset is reproducible but not representative of all 1,250 VMs. Subsampled windows and fixed grouping limit generalization. These results do not establish production recommendation accuracy or direct transfer from Bitbrains resource units/cadence to the live Docker request models.

Deliverables/verification:
- BITBRAINS_COLAB_GUIDE.md has eight copyable Colab cells: dependencies, upload/hash verification, actual header inspection, real preprocessing, real LSTM/RF training, all metrics, figures and download. It explicitly distinguishes this dataset from the previous Docker RPS guide and supplies an accurate paper-method paragraph.
- output/colab/Bitbrains20_Colab.zip contains unchanged raw files 1..20, eight source files, SHA-256 mapping and separated reference metrics/manifests; no pretrained weights. ZIP CRC and 28 data/code hashes passed. Final size 1,181,094 bytes; SHA256 495982e430827df51dbd16924aa95ddf6b2163a78f2de54f26e070669a7db7a3.
- Independently recomputed all saved evaluation metrics from prediction CSVs and checked target timestamps and chronological CV boundaries; results in independent_verification.json. All Colab code cells passed Python syntax checks. Hosted Google Colab itself was not executed. Source programs were actually executed locally; your friend's Colab output and library versions must be recorded as a separate run.
- README.md links the new Bitbrains guide. Published survey/project description, user notes, raw source CSVs, deployed live HTTP weights and historical results were not overwritten. No Docker UI/model deployment change and no Git commit/push occurred.

Reproduce in Colab by following BITBRAINS_COLAB_GUIDE.md and uploading its supplied ZIP. No further approval or input is needed for these deliverables.


## 2026-12-11 - Authorized cleanup, service-owned source layout and code walkthrough

User explicitly requested deletion of unnecessary files, preservation of Bitbrains Colab and the new presentation README, correct placement of service data/code, and an explanation of folders/files. This authorization supersedes the earlier cleanup approval gate for the unused files in this task. No operation touched files outside the workspace, Git history, or the published survey/source-description contents.

Actually completed:
- Audited Compose and imports: the old Node backend/ML/decision/workload service folders were not the running implementation; the live runtime came from src/live_requests. Stopped only this Compose project before moving bind-mounted paths.
- Created a verified source/note archive containing 132 files, then removed inactive service code, old replay frontends/styles, old monitoring definitions, central retired src modules, redundant report generators, duplicate paper extraction and caches. Removed 1,302 unused generated dashboard replay exports after checking a separate ZIP archive. Removed legacy backend node_modules with its retired folder; retained the active frontend dependencies and Python environment. Current data/model ownership is now explicit.
- Split the active combined service into backend/backend_service/api.py (collector/read-only API) and ml-service/ml_service/inference.py (model API). Resource policy/tests live in backend/backend_service. Actual workload server/counters/cache/transfers live in application/application_service. HTTP load client lives in workload-generator/workload_generator.
- ML owns model.py/train.py/plots.py plus preprocessing and resource_capacity packages. Extracted the resource score/predict helpers into metrics.py rather than keeping an unused alternate training entry point. Added root run.py to launch service-owned Python modules locally, with Docker PYTHONPATH configured equivalently.
- Moved all 1,250 original Bitbrains CSVs to ml-service/data/raw_bitbrains/2013-8. Cleaned and live data moved under ml-service/data. Active weights under ml-service/models and current evidence under ml-service/results. Earlier versions preserved in ml-service/research_archive. No model fitting or dataset rewriting occurred during cleanup. The 20 raw subset hashes match prior provenance; live LSTM/RF/RF-background match the preserved delivered artifact. All 1,250 raw filenames remain present.
- Preserved BITBRAINS_COLAB_GUIDE.md and PRESENTATION_README.md at the root. Moved the unchanged portable subset ZIP to ml-service/colab/Bitbrains20_Colab.zip; its SHA256 remains 495982e430827df51dbd16924aa95ddf6b2163a78f2de54f26e070669a7db7a3. Notebook src paths remain correct inside that self-contained snapshot and are explicitly distinguished from new local paths. User notes are preserved in archive/legacy-code-and-notes.zip. Survey/paper material moved under docs. The original projectDescription.md and append-only PHASE_OUTPUT.md remain at root.
- Updated Dockerfile COPY paths, Compose commands/mounts, .dockerignore, .gitignore, .env.example, startup/integration tools and current documentation. Binary data/models, archives and local settings stay ignored; the small Colab ZIP and code guides remain shareable. Integration outputs/logs now belong under ml-service/results with new timestamped run directories rather than overwriting reference evaluations.
- Created CODE_GUIDE.md: actual folder tree, service ownership, per-file functions, execution order, local commands, data/model/result meanings, Colab versus live scope and Raksha/Soham/Amey speaking order. Rewrote README.md for the current project and repaired moved links in the presentation/command guides. CLEANUP_REPORT.md records removals, relocation and checks. Temporary migration/doc-generation scripts were themselves verified in archive/cleanup-tools.zip and removed from active scripts.

Verification actually run:
- .venv/Scripts/python.exe run.py unittest backend_service.tests.test_collection backend_service.tests.test_scaling -v: nine tests passed.
- node dashboard/test/resource-panel.mjs: retained three cards and safely labeled stale/recovery states.
- Python compilation and local --help resolution of the moved Bitbrains preparation/shared-training modules passed.
- docker compose up -d --build: production frontend and service images built; all five services healthy. Large JS-bundle advisory remains. ML health, model readiness, application connectivity and resource telemetry confirmed at original 0.75 vCPU / 256 MiB / 2-Mbps application allowance.
- Initial 45-second verify_live run failed the unchanged >=20 timely-prediction requirement. Its failure record remains in ml-service/results/live_verification_20261211_234011/verification.json. No threshold/model changes were made to obtain a pass.
- A fresh 90-second run passed: 795 actual requests (752 successful / 43 failed under deliberate overload), client p95 381.087171 ms; 175 application/dashboard equality checks; 24 available before-target forecasts; actual work endpoint, monitoring exclusion, future-schedule rejection, RF SHAP reconstruction and normal/warning/critical state transitions passed. Available-pair LSTM MAE/MSE/RMSE/R2 = 0.904239774 / 1.196892626 / 1.094025880 / 0.947389335. RF = 1.609970789 / 3.916744665 / 1.979076720 / 0.827835399. These are partial-coverage controlled live checks, not replacement held-out training scores or production accuracy. Client log preserved beside the new result.
- Independently reloaded moved Bitbrains weights and checked 72 output values against saved predictions. Checked six running live API outputs against original held-out predictions; both model-specific SHAP sums reconstruct their forecast. The standalone Bitbrains ZIP digest is unchanged. Detailed results saved in ml-service/results/layout_cleanup/reload_verification.json.
- git diff --check passed. No commit/push performed. Services were left running; generators ended.

Issue: native deletion of an already archived legacy stylesheet was denied by Windows permissions. Completed the same verified workspace-confined cleanup with authorized elevated file permissions. All scientific/reference artifacts were preserved by rename/archive, not discarded. Historical phase entries retain original paths as provenance; CODE_GUIDE.md maps current locations. No further user input/approval is required for this authorized task.


## 2026-12-12 - Prometheus empty-page diagnosis and verified graph queries

Inspected monitoring/live-prometheus.yml, actual /metrics output and Prometheus /api/v1/targets: all three targets UP, no scrape errors. The homepage is a query workspace rather than a preconfigured project dashboard. Executed docker compose run --rm loadgen --kind cpu --rps 4 --duration 20 --seed 951201: 80 actual requests, 80 successful, zero failures/drops, measured client p95 94.808437 ms. Queried live rate/CPU/RAM and saved the request-rate range response under ml-service/results/prometheus_verification_20261212/. Peak measured 20-second smoothed RPS: 4.0004444938326476. Rate returned to zero after workload stopped. Added actual PromQL expressions, graph/time-range/refresh instructions and metric/unit distinctions to commandsLatests.md. No runtime or model code changed. No input/approval required.
