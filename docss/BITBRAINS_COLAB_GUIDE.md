# Exactly how to train on a real Bitbrains subset in Google Colab

Use **this guide and `ml-service/colab/Bitbrains20_Colab.zip`** for the Bitbrains experiment. The retired Docker request-rate guide is preserved in archive/legacy-code-and-notes.zip; it is a different experiment.

## What to send your friend

Send `BITBRAINS_COLAB_GUIDE.md` and `Bitbrains20_Colab.zip`. No full 1,250-file upload and no Docker installation are required for this offline notebook. The ZIP contains unchanged raw VM files **1.csv through 20.csv**, the preprocessing/training/graph code, file hashes and clearly labeled reference results. It contains no synthetic request-rate/latency labels and no pretrained weights.

Open https://colab.research.google.com/ , create a notebook, and copy each code block below into a separate code cell. Run in order. CPU execution is intentional and matches the local validation; the notebook does not require or claim GPU use. The exact preparation/training/plot sources were executed locally to completion; Google-hosted execution has not been performed by the agent.

## Experiment definition - say this accurately in the paper

We select IDs 1..20 by numeric order, without filtering for attractive usage or scores. Four fixed groups are formed: VMs 1..5, 6..10, 11..15 and 16..20. Each target is the real summed usage of all five observed VMs in a group. These are **group-demand forecasts**, not twenty independent per-VM model evaluations and not a single sum across all 1,250 VMs.

The subset contains 262,746 raw rows and 172,688 cleaned VM observations. Source timestamps are Unix seconds despite the [ms] header. Preprocessing uses the project's existing 300-second binning: usage/throughput rows in the same bin are averaged, core/provisioned capacity fields use their maximum, missing bins stay missing. A group bin is valid only when all five VMs are present. No interpolation, smoothing or zero-filling is introduced.

| Target | Original real columns | Unit |
| --- | --- | --- |
| CPU demand | CPU usage [MHZ] | MHz |
| Memory demand | Memory usage [KB] | KB |
| Network demand | Network received + transmitted throughput [KB/s] | Combined KB/s |

Provisioned CPU/memory fields support training-normalization scale floors; timestamps provide calendar features. Disk is retained in cleaned source files but is not a forecast target. Request rate and response latency are **not needed or generated** for this experiment. Do not call MHz vCPUs or GHz without conversion/calibration; do not relabel KB/s as requests/s.

## Cell 1 - check/install missing dependencies

```python
import importlib.util, subprocess, sys, platform
packages = {"numpy":"numpy", "pandas":"pandas", "torch":"torch", "sklearn":"scikit-learn", "joblib":"joblib", "matplotlib":"matplotlib"}
missing = [package for module, package in packages.items() if importlib.util.find_spec(module) is None]
if missing:
    subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
import numpy, pandas, torch, sklearn, matplotlib
print("Python:", platform.python_version(), "Training device: CPU")
print({m.__name__: m.__version__ for m in [numpy, pandas, torch, sklearn, matplotlib]})
```

## Cell 2 - upload the supplied raw-data/code ZIP

Choose `Bitbrains20_Colab.zip` when the Colab picker appears.

```python
from google.colab import files
from pathlib import Path
from datetime import datetime, timezone
import os, sys, json, hashlib, zipfile
uploaded = files.upload()
archives = [name for name in uploaded if name.endswith(".zip")]
assert len(archives) == 1, "Upload exactly Bitbrains20_Colab.zip"
project = Path("/content") / ("bitbrains20_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f"))
project.mkdir(exist_ok=False)
with zipfile.ZipFile(archives[0]) as z:
    for name in z.namelist():
        assert (project / name).resolve().is_relative_to(project.resolve()), "Unsafe ZIP path"
    z.extractall(project)
os.chdir(project)
sys.path.insert(0, str(project))
for name, expected in json.loads(Path("SHA256.json").read_text()).items():
    assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == expected, name
raw_files = sorted(Path("data/bitbrains20/raw").glob("*.csv"), key=lambda p: int(p.stem))
print("Verified raw files:", len(raw_files), "VM IDs:", [int(p.stem) for p in raw_files])
print("Working directory:", project)
```

## Cell 3 - inspect actual columns, delimiter and units

```python
import csv
with raw_files[0].open() as f:
    reader = csv.reader(f, delimiter=";")
    header = [s.strip() for s in next(reader)]
    first = [s.strip() for s in next(reader)]
print("Actual columns:", len(header))
display(pandas.DataFrame({"column": header, "first_observation": first}))
assert len(header) == 11
print("Timestamp interpreted as seconds:", pandas.to_datetime(int(first[0]), unit="s", utc=True))
```

## Cell 4 - really preprocess all 20 files

```python
import subprocess, sys, json
prepared = Path("data/processed/bitbrains20")
subprocess.run([sys.executable, "-m", "src.resource_capacity.colab_subset",
                "--raw-dir", "data/bitbrains20/raw", "--output", str(prepared)], check=True)
manifest = json.loads((prepared / "manifest.json").read_text())
print("Raw / cleaned rows:", manifest["raw_rows"], manifest["processed_rows_loaded"])
print("Complete timestamps by group:", manifest["complete_group_timestamps"])
print("First / last timestamp:", pandas.to_datetime([manifest["origin_timestamp"], manifest["last_timestamp"]], unit="s", utc=True))
```

This preserves all cleaned rows. To limit training compute, the next cell uniformly selects up to **600 training, 200 validation and 300 test origins per group**. The fixed 20-VM experiment produces **2,400 / 800 / 1,200** supervised examples. Twelve past five-minute observations form the input; targets are measured demand at +5, +15 and +30 minutes. Windows require contiguous real observations. Global chronological 70%/15%/15% boundaries separate target periods; means/scales use outer training observations only. RF inner CV refits normalization within each fold with a temporal gap covering the maximum target horizon. This is not random row splitting.

## Cell 5 - actually train LSTM and Random Forest

The source is in the uploaded bundle. `train_shared.py` implements the same shared-resource LSTM/RF approach already present in this project, with explicit subset paths, configurable origin caps and fold-local RF scaling. It trains three LSTM candidates (16/32 units, learning rates 0.001/0.0005) for up to 60 epochs, selects on validation, runs four RF configurations through three chronological CV folds, and fits the selected 120-tree RF. Both forecast corrections to historical persistence. No future event schedule or synthetic VM-count label is an input.

```python
run_id = datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S_%f")
results = Path("results") / run_id
models = Path("models") / run_id
subprocess.run([sys.executable, "-m", "src.resource_capacity.train_shared",
    "--data-dir", str(prepared), "--results-dir", str(results), "--models-dir", str(models),
    "--train-origins", "600", "--validation-origins", "200", "--test-origins", "300",
    "--fold-local-normalization"], check=True)
metrics = json.loads((results / "metrics.json").read_text())
assert metrics["fold_local_normalization"]
print("Completed:", metrics["split_counts"], "groups:", metrics["groups_included"])
```

Wait for all LSTM and RF trials to finish. No trained weights are supplied in the ZIP; this cell really fits them. Outputs refuse to overwrite prior model/results directories. Rerunning Cell 5 creates a new version. To rerun preprocessing, use a new `prepared` path or start a fresh notebook session; do not overwrite source data.

## Cell 6 - show CPU, memory and network metrics

```python
all_metrics = pandas.read_csv(results / "metrics.csv")
main = all_metrics[(all_metrics.scope == "test") & (all_metrics.horizon_minutes == 5)
                   & (all_metrics.model.isin(["lstm", "random_forest", "last_value", "moving_average"]))]
display(main[["resource", "model", "mae", "mse", "rmse", "r2"]])
display(all_metrics)  # all horizons, baseline comparisons and separate first-group evaluation
```

Use the **test** scope for the four-group subset result. `first_group_test` is a separate dense evaluation of VMs 1..5 only; do not select whichever scope looks better without disclosing it. MAE/RMSE retain the target units above; MSE has squared units. R² is not a classification accuracy percentage. The optional `selected` policy chooses a model or baseline on validation, never on test performance.

## Cell 7 - generate and display actual graphs

```python
subprocess.run([sys.executable, "-m", "src.resource_capacity.colab_plots",
                "--results-dir", str(results)], check=True)
from IPython.display import Image, display
for path in sorted((results / "figures").glob("*.png")):
    print(path.name)
    display(Image(filename=str(path)))
```

Figures are: actual validation learning curves; measured-versus-predicted CPU/RAM/network for the first five-VM group; and all-group baseline metric comparisons. The first group's network R² may be negative; retain that finding rather than editing numbers or hiding the baseline. Graphs are generated from computed results, not made-up loss curves.

## Cell 8 - download models, metrics, cleaning manifest and figures

```python
import shutil
export = Path("exports") / run_id
export.mkdir(parents=True, exist_ok=False)
shutil.copytree(results, export / "results")
shutil.copytree(models, export / "models")
shutil.copy(prepared / "manifest.json", export / "data_manifest.json")
zip_path = shutil.make_archive(str(export.resolve()), "zip", root_dir=export)
files.download(zip_path)
```

## Inspect the exact source, if your examiner asks

```python
print(Path("src/resource_capacity/domain.py").read_text())
print(Path("src/resource_capacity/colab_subset.py").read_text())
print(Path("src/resource_capacity/train_shared.py").read_text())
print(Path("src/resource_capacity/colab_plots.py").read_text())
```

## Suggested paper wording

“We evaluated a deterministic subset of 20 VM traces (IDs 1-20) from the Bitbrains fastStorage dataset. The traces were organized into four fixed five-VM groups. After documented five-minute preprocessing, the subset contained 172,688 VM observations. Under a chronological 70/15/15 split, uniform valid-origin subsampling provided 2,400 training, 800 validation and 1,200 test examples. Shared LSTM and Random Forest regressors forecast measured group CPU usage, used memory and combined network RX/TX throughput at 5-, 15- and 30-minute horizons, with persistence and moving-average baselines. No synthetic application request rate or response latency was used.”

The first-20-ID choice is reproducible but not representative sampling of all 1,250 VMs. Results are subset evidence, not dataset-wide performance. The short-origin subset and fixed grouping reduce compute but limit generalization claims. Include baselines even when they win. A fair model comparison must report the same scope, horizon and units.

## What this changes, and what it does not

This notebook supplies a real **Bitbrains resource-forecasting experiment** for the implementation study. The running Docker dashboard still uses its separately trained live request-rate models and measured resource decision policy; this notebook does not silently replace those weights. Transferring Bitbrains MHz/KB/KB/s models into a different Docker workload requires matching feature units/cadence and independent validation. Neither the old RPS scores nor new Bitbrains resource scores can be relabeled as the other's results.

The training script also writes an example capacity file derived from training-demand P90. It is explicitly an assumed planning example, not a measured physical-host inventory. Real recommendations require actual configured capacities; CPU hardware equivalence and network topology must be calibrated. No guaranteed SLA, automatic VM allocation or physical-host placement is established here.

The reference run was executed locally in `ml-service/results/bitbrains20_colab_verified_20261211/`, with new weights in `ml-service/models/bitbrains20_colab_verified_20261211/`. Earlier experimental runs remain preserved. A local execution and ZIP/hash checks do not constitute a hosted Colab run; record your friend's actual notebook output and library versions separately.


## Workspace layout after cleanup

The upload ZIP is preserved byte-for-byte as a standalone, verified snapshot. Its internal `src/` paths in the notebook cells remain correct inside Colab. In the local project, active Python modules now live under the owning service folders; see CODE_GUIDE.md. Local Bitbrains data is under `ml-service/data/raw_bitbrains/2013-8/`, cleaned data under `ml-service/data/processed/`, and local training code under `ml-service/ml_service/resource_capacity/`. Do not change the notebook cells to local workspace paths: the ZIP supplies its own layout.
