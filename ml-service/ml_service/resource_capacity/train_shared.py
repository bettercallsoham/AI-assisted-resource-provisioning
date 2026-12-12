"""Shared resource forecasters trained across fixed five-VM Bitbrains groups."""
import json
import argparse
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import TimeSeriesSplit
from .domain import RESOURCES, FEATURES, RF_FEATURES, HORIZONS, WINDOW, ResourceLSTM, features, rf_features
from .metrics import score, predict

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/processed/resource_capacity_v2"
OUT = ROOT / "results/resource_capacity_v2"
MODELS = ROOT / "models/resource_capacity_v2"


def main():
    global DATA, OUT, MODELS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir",type=Path,default=Path("models/resource_capacity_v2"))
    parser.add_argument("--results-dir",type=Path,default=Path("results/resource_capacity_v2"))
    parser.add_argument("--data-dir",type=Path,default=DATA)
    parser.add_argument('--train-origins',type=int,default=80)
    parser.add_argument('--validation-origins',type=int,default=24)
    parser.add_argument('--test-origins',type=int,default=32)
    parser.add_argument('--fold-local-normalization',action='store_true',help='Refit group scalers inside each RF CV fold')
    args=parser.parse_args()
    limits=dict(train=args.train_origins,validation=args.validation_origins,test=args.test_origins)
    if min(limits.values())<20:raise ValueError('Each origin cap must be at least 20')
    DATA,OUT,MODELS=ROOT/args.data_dir,ROOT/args.results_dir,ROOT/args.models_dir
    if not all(p.resolve().is_relative_to(ROOT.resolve()) for p in (DATA,OUT,MODELS)):
        raise ValueError("Artifacts must remain inside the project workspace")
    if OUT.exists() or MODELS.exists():
        raise FileExistsError("Preserve existing resource_capacity_v2 outputs; use a new version to retrain")
    OUT.mkdir(parents=True)
    MODELS.mkdir(parents=True)
    raw = np.load(DATA / "groups.npz")
    groups, times = raw["values"], raw["timestamps"]
    cut1, cut2 = int(len(times)*.70), int(len(times)*.85)
    samples, dense_first, normalization, excluded = [], [], {}, []
    for group, frame in enumerate(groups):
        present = np.isfinite(frame).all(axis=1)
        valid = [i for i in range(11, len(times)-6) if present[i-11:i+7].all()]
        train = [i for i in valid if i+6 < cut1]
        if len(train) < 40:
            excluded.append(group)
            continue
        observed_train = frame[:cut1][present[:cut1]]
        mean = observed_train[:, :3].mean(axis=0)
        floor = np.array([max(observed_train[:,3].mean()*.01, 1),
                          max(observed_train[:,4].mean()*.01, 1),
                          max(np.quantile(observed_train[:,2], .95)*.1, 1)])
        std = np.maximum(observed_train[:,:3].std(axis=0), floor)
        normalization[str(group)] = {"mean": mean.tolist(), "std": std.tolist()}
        f = features((frame[:,:3]-mean)/std, times)
        splits = {"train": train,
                  "validation": [i for i in valid if i+1 >= cut1 and i+6 < cut2],
                  "test": [i for i in valid if i+1 >= cut2]}
        for split, candidates in splits.items():
            limit = limits[split]
            selected = np.unique(np.linspace(0, len(candidates)-1, min(limit,len(candidates))).astype(int)) if candidates else []
            for j in selected:
                i = candidates[j]
                samples.append((split, group, i, f[i-11:i+1], np.concatenate([frame[i+h,:3] for h in HORIZONS]),
                                mean, std, frame[i,:3], frame[i-11:i+1,:3].mean(axis=0)))
        if group == 0:
            for i in splits["test"]:
                dense_first.append(("test", group, i, f[i-11:i+1], np.concatenate([frame[i+h,:3] for h in HORIZONS]),
                                    mean, std, frame[i,:3], frame[i-11:i+1,:3].mean(axis=0)))
    def pack(rows):
        rows = sorted(rows, key=lambda r: (r[2],r[1]))
        return dict(x=np.asarray([r[3] for r in rows], dtype=np.float32), y=np.asarray([r[4] for r in rows]),
                    mean=np.asarray([np.tile(r[5],3) for r in rows]), std=np.asarray([np.tile(r[6],3) for r in rows]),
                    last=np.asarray([np.tile(r[7],3) for r in rows]), average=np.asarray([np.tile(r[8],3) for r in rows]),
                    split=np.asarray([r[0] for r in rows]), group=np.asarray([r[1] for r in rows]),
                    origin=np.asarray([int(times[r[2]]) for r in rows]))
    data, first = pack(samples), pack(dense_first)
    x, y = data["x"], data["y"]
    yn = ((y-data["mean"])/data["std"]).astype(np.float32)
    masks = {k:data["split"] == k for k in ("train","validation","test")}
    torch.set_num_threads(3)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(42)
    tx, ty = torch.from_numpy(x[masks["train"]]), torch.from_numpy(yn[masks["train"]])
    trials, winner, best = [], None, float("inf")
    for hidden, lr in ((16,.001),(32,.001),(32,.0005)):
        torch.manual_seed(42)
        model = ResourceLSTM(hidden)
        optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=.0001)
        rng = torch.Generator().manual_seed(42)
        best_local, best_state, best_epoch, history = float("inf"), None, 0, []
        for epoch in range(1,61):
            model.train()
            order = torch.randperm(len(tx), generator=rng)
            for start in range(0,len(order),256):
                ids = order[start:start+256]
                optimizer.zero_grad()
                loss = torch.nn.functional.smooth_l1_loss(model(tx[ids]), ty[ids], beta=.2)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
                optimizer.step()
            val = float(np.mean(np.abs(predict(model,x[masks["validation"]])-yn[masks["validation"]])))
            history.append(dict(epoch=epoch, normalized_validation_mae=val))
            if val < best_local:
                best_local,best_epoch=val,epoch
                best_state={k:v.detach().clone() for k,v in model.state_dict().items()}
            if epoch >= 20 and epoch-best_epoch >= 10:
                break
        model.load_state_dict(best_state)
        trials.append(dict(hidden=hidden, learning_rate=lr, best_epoch=best_epoch, epochs_run=len(history),
                           validation_mae_normalized=best_local, history=history))
        print(f"LSTM {hidden} units lr={lr}: best epoch {best_epoch}/{len(history)}, val MAE {best_local:.6f}",flush=True)
        if best_local < best:
            best,winner=best_local,(model,hidden)
    model,hidden=winner
    torch.save(dict(state_dict=model.state_dict(),hidden=hidden,features=FEATURES),MODELS/"lstm.pt")
    rx=rf_features(x)
    lastn=np.tile(x[:,-1,:3],(1,3))
    residual=yn-lastn
    unique=np.unique(data["origin"][masks["train"]])
    cv=TimeSeriesSplit(n_splits=3,gap=6)
    folds=[]
    for a,b in cv.split(unique):
        fit=masks['train'] & (data['origin']<=unique[a[-1]])
        validation=masks['train'] & (data['origin']>=unique[b[0]]) & (data['origin']<=unique[b[-1]])
        cutoff=int(unique[a[-1]]+6*300)
        assert cutoff<unique[b[0]]
        if args.fold_local_normalization:
            fm,fs={},{}
            for group in np.unique(data['group']):
                frame=groups[group]
                observed=frame[(times<=cutoff)&np.isfinite(frame).all(axis=1)]
                floor=np.array([max(observed[:,3].mean()*.01,1),max(observed[:,4].mean()*.01,1),max(np.quantile(observed[:,2],.95)*.1,1)])
                fm[group]=observed[:,:3].mean(axis=0);fs[group]=np.maximum(observed[:,:3].std(axis=0),floor)
            means=np.asarray([fm[g] for g in data['group']]);stds=np.asarray([fs[g] for g in data['group']])
            foldx=x.copy()
            raw_windows=x[:,:,:3]*data['std'][:,None,:3]+data['mean'][:,None,:3]
            foldx[:,:,:3]=(raw_windows-means[:,None,:])/stds[:,None,:]
            foldyn=(y-np.tile(means,(1,3)))/np.tile(stds,(1,3))
            flast=np.tile(foldx[:,-1,:3],(1,3));frx=rf_features(foldx)
        else:frx,flast,foldyn=rx,lastn,yn
        folds.append((fit,validation,frx,flast,foldyn,cutoff,int(unique[b[0]])))
    rf_trials,best_cv,params=[],float("inf"),None
    for depth,leaf in ((12,5),(12,20),(12,60),(None,20)):
        numbers,bounds=[],[]
        for fit,validation,frx,flast,foldyn,cutoff,start in folds:
            rf=RandomForestRegressor(n_estimators=120,min_samples_leaf=leaf,max_depth=depth,max_features=.8,random_state=42,n_jobs=3)
            rf.fit(frx[fit],(foldyn-flast)[fit])
            numbers.append(float(np.mean(np.abs(rf.predict(frx[validation])+flast[validation]-foldyn[validation]))))
            bounds.append(dict(train_target_end=cutoff,validation_origin_start=start,fold_local_normalization=args.fold_local_normalization))
        avg=float(np.mean(numbers))
        rf_trials.append(dict(max_depth=depth,min_samples_leaf=leaf,fold_mae=numbers,cv_mae_normalized=avg,boundaries=bounds))
        print(f"RF depth={depth} leaf={leaf}: time CV MAE {avg:.6f}",flush=True)
        if avg<best_cv:
            best_cv,params=avg,dict(max_depth=depth,min_samples_leaf=leaf)
    forest=RandomForestRegressor(n_estimators=120,max_features=.8,random_state=42,n_jobs=3,**params)
    forest.fit(rx[masks["train"]],residual[masks["train"]])
    joblib.dump(dict(model=forest,feature_names=RF_FEATURES,target="Future measured resource correction, normalized per group"),MODELS/"rf.joblib")
    def predictions(d):
        last=np.tile(d["x"][:,-1,:3],(1,3))
        return {"lstm":np.maximum(0,predict(model,d["x"])*d["std"]+d["mean"]),
                "random_forest":np.maximum(0,(forest.predict(rf_features(d["x"]))+last)*d["std"]+d["mean"]),
                "last_value":d["last"],"moving_average":d["average"]}
    pred=predictions(data)
    selector=[min(pred,key=lambda name:np.mean(np.abs((pred[name][masks["validation"],j]-y[masks["validation"],j])/data["std"][masks["validation"],j]))) for j in range(9)]
    pred["selected"]=np.column_stack([pred[name][:,j] for j,name in enumerate(selector)])
    fp=predictions(first)
    fp["selected"]=np.column_stack([fp[name][:,j] for j,name in enumerate(selector)])
    metric={"scope":"Measured resources in deterministic five-VM Bitbrains groups; actual subset is recorded in data_manifest.json",
            "future_schedule_input":False,"synthetic_application_metrics_used":False,"horizons_minutes":[5,15,30],
            "resources":RESOURCES,"groups_included":len(normalization),"groups_excluded_insufficient_training":excluded,
            "sampling":f"Up to {limits['train']} chronological training, {limits['validation']} validation and {limits['test']} test origins per group, uniform over valid timestamps",
            "split_counts":{k:int(m.sum()) for k,m in masks.items()},"dense_first_group_test_count":len(first["y"]),
            "selection_rule":"Minimum normalized validation MAE per resource/horizon, including baselines; no test selection",
            "selection":{},"test":{},"first_group_test":{},"lstm_trials":[{k:v for k,v in t.items() if k!="history"} for t in trials],
            "rf_cv":rf_trials,"rf_selected":params,"fold_local_normalization":args.fold_local_normalization}
    summary=[]
    for hi,h in enumerate(HORIZONS):
        key=str(h*5)
        metric["selection"][key]={}
        for scope,d,ps,mask in (("test",data,pred,masks["test"]),("first_group_test",first,fp,np.ones(len(first["y"]),dtype=bool))):
            metric[scope][key]={}
            for ri,r in enumerate(RESOURCES):
                j=hi*3+ri
                metric["selection"][key][r]=selector[j]
                metric[scope][key][r]={name:score(d["y"][mask,j],p[mask,j]) for name,p in ps.items()}
                for name,n in metric[scope][key][r].items():
                    summary.append(dict(scope=scope,horizon_minutes=h*5,resource=r,model=name,**n))
    (OUT/"metrics.json").write_text(json.dumps(metric,indent=2),encoding="utf-8")
    (OUT/"lstm_training_history.json").write_text(json.dumps(trials,indent=2),encoding="utf-8")
    pd.DataFrame(summary).to_csv(OUT/"metrics.csv",index=False)
    for scope,d,ps,mask in (("global",data,pred,masks["test"]),("first_group",first,fp,np.ones(len(first["y"]),dtype=bool))):
        rows=[]
        for i in np.flatnonzero(mask):
            for hi,h in enumerate(HORIZONS):
                for ri,r in enumerate(RESOURCES):
                    j=hi*3+ri
                    rows.append(dict(group_id=int(d["group"][i]),origin_timestamp=int(d["origin"][i]),target_timestamp=int(d["origin"][i]+h*300),
                                     horizon_minutes=h*5,resource=r,actual=float(d["y"][i,j]),**{name:float(p[i,j]) for name,p in ps.items()}))
        pd.DataFrame(rows).to_csv(OUT/f"{scope}_test_predictions.csv",index=False)
    meta=dict(resources=RESOURCES,features=FEATURES,horizons=HORIZONS,window=12,
              mean=normalization["0"]["mean"],std=normalization["0"]["std"],selector=selector,hidden=hidden,
              test_origins=first["origin"].tolist(),train_end_timestamp=int(times[cut1-1]),validation_end_timestamp=int(times[cut2-1]),
              source_manifest=json.loads((DATA/"manifest.json").read_text(encoding="utf-8")),
              group_normalization=normalization)
    (MODELS/"metadata.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    observed=groups[0,:cut1,:3]
    observed=observed[np.isfinite(observed).all(axis=1)]
    config=dict(label="Example capacity (training demand P90)",source="assumed_training_quantile",
                capacity={r:float(max(np.quantile(observed[:,i],.90)/.85,1)) for i,r in enumerate(RESOURCES)},
                usable_fraction=.85,expansion_host=None,
                disclosure="Planning assumption, not measured physical hosts. Replace with your actual available capacity.")
    (OUT/"default_capacity.json").write_text(json.dumps(config,indent=2),encoding="utf-8")
    (OUT/"data_manifest.json").write_text((DATA/"manifest.json").read_text(encoding="utf-8"),encoding="utf-8")
    # Store sampled feature arrays for exact reload, causality and SHAP checks.
    np.savez_compressed(OUT/"verification_inputs.npz",x=first["x"],actual=first["y"],origin=first["origin"],
                        mean=first["mean"],std=first["std"],last=first["last"],average=first["average"])
    print(json.dumps({"splits":metric["split_counts"],"groups":len(normalization),"selection":metric["selection"],
                      "first_group_5m":metric["first_group_test"]["5"]},indent=2),flush=True)


if __name__=="__main__":
    main()
