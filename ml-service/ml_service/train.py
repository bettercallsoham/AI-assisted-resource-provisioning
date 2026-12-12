"""Train/evaluate request forecasters on actual measured Docker HTTP arrivals."""
import csv
import argparse
import json
import math
import os
from pathlib import Path
import joblib
import numpy as np
import torch
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import TimeSeriesSplit
from .model import RequestLSTM,window,rf_features,exact_shap,FEATURES,RF_FEATURES

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/live_requests";OUT=ROOT/"results/live_requests_v1";MODELS=ROOT/"models/live_requests_v1"


def score(y,p):
    error=np.asarray(p,dtype=float)-y;mse=float(np.mean(error**2));den=float(np.sum((y-y.mean())**2))
    return dict(mae=float(np.mean(np.abs(error))),mse=mse,rmse=math.sqrt(mse),r2=float(1-np.sum(error**2)/den) if den else None)


def predict(model,x):
    model.eval()
    with torch.no_grad():return model(torch.from_numpy(x)).numpy()


def main():
    global DATA,OUT,MODELS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=DATA)
    parser.add_argument('--results-dir',type=Path,default=OUT)
    parser.add_argument('--model-dir',type=Path,default=MODELS)
    parser.add_argument('--plots',action='store_true')
    args=parser.parse_args()
    DATA=args.data_dir.resolve();OUT=args.results_dir.resolve();MODELS=args.model_dir.resolve()
    if (MODELS/"metadata.json").exists() or (OUT/"metrics.json").exists():raise FileExistsError("Preserve prior live model/results; select a new version")
    manifest=json.loads((DATA/("runs-clean.json" if (DATA/"runs-clean.json").exists() else "runs.json")).read_text(encoding="utf-8"))
    splits={k:[] for k in ("train","validation","test")}
    measured=[]
    for run in manifest["runs"]:
        with (DATA/run["file"]).open(newline="",encoding="utf-8") as stream:
            points=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(stream)]
        measured.extend(dict(run=run["name"],split=run["split"],**point) for point in points)
        for origin in range(11,len(points)-11):
            segment=points[origin-11:origin+12]
            if any(segment[i+1]["timestamp"]-segment[i]["timestamp"]!=1 for i in range(len(segment)-1)):continue
            future=np.asarray([p["rps"] for p in points[origin+2:origin+12]])
            splits[run["split"]].append((window(points[origin-11:origin+1]),[future[0],future[:5].mean(),future.mean()],int(points[origin]["timestamp"]),run["name"]))
    packed={}
    for split,rows in splits.items():
        if len(rows)<20:raise RuntimeError(f"Not enough measured {split} examples: {len(rows)}")
        rows=sorted(rows,key=lambda r:r[2])
        packed[split]=dict(x=np.asarray([r[0] for r in rows],dtype=np.float32),y=np.asarray([r[1] for r in rows]),
                           origins=np.asarray([r[2] for r in rows]),runs=[r[3] for r in rows])
    train,val,test=(packed[k] for k in ("train","validation","test"))
    assert train["origins"].max()+11<val["origins"].min() and val["origins"].max()+11<test["origins"].min()
    rate_scale=max(1.,float(train["y"].std()));lat_scale=max(1.,float(np.percentile(train["x"][:,:,3],95)))
    scales=np.array([rate_scale]*3+[lat_scale],dtype=np.float32)
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    tx=torch.from_numpy((train["x"]/scales).astype(np.float32));ty=torch.tensor(train["y"]/rate_scale,dtype=torch.float32)
    best=float("inf");winner=None;trials=[]
    for lr in (.003,.001,.0005):
        torch.manual_seed(42);model=RequestLSTM();optimizer=torch.optim.AdamW(model.parameters(),lr=lr,weight_decay=.0001)
        best_local=float("inf");best_epoch=0;state=None;history=[];rng=torch.Generator().manual_seed(42)
        for epoch in range(1,101):
            model.train();order=torch.randperm(len(tx),generator=rng)
            for start in range(0,len(tx),32):
                ids=order[start:start+32];optimizer.zero_grad();loss=torch.nn.functional.mse_loss(model(tx[ids]),ty[ids]);loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.);optimizer.step()
            vp=np.maximum(0,predict(model,(val["x"]/scales).astype(np.float32))*rate_scale)
            error=float(np.mean(np.abs(vp-val["y"])))
            train_prediction=np.maximum(0,predict(model,(train["x"]/scales).astype(np.float32))*rate_scale)
            history.append(dict(epoch=epoch,validation_mae_rps=error,
                                training_mae_rps=float(np.mean(np.abs(train_prediction-train['y']))),
                                training_mse=float(np.mean((train_prediction-train['y'])**2)),
                                validation_mse=float(np.mean((vp-val['y'])**2))))
            if error<best_local:best_local,best_epoch,state=error,epoch,{k:v.detach().clone() for k,v in model.state_dict().items()}
            if epoch>=25 and epoch-best_epoch>=15:break
        model.load_state_dict(state);trials.append(dict(learning_rate=lr,best_epoch=best_epoch,epochs_run=len(history),validation_mae=best_local,history=history))
        print(f"LSTM lr={lr}: best {best_epoch}/{len(history)}, validation MAE={best_local:.4f} RPS",flush=True)
        if best_local<best:best,winner=best_local,model
    model=winner
    rtx,rvx,rex=(rf_features(d["x"]) for d in (train,val,test))
    cv=TimeSeriesSplit(n_splits=3,gap=11)
    forest=None;best_cv=float("inf");rf_trials=[]
    for depth in (8,None):
        for leaf in (2,5,10):
            errors=[]
            for a,b in cv.split(rtx):
                assert train["origins"][a[-1]]+11<train["origins"][b[0]]
                candidate=RandomForestRegressor(n_estimators=120,max_depth=depth,min_samples_leaf=leaf,random_state=42,n_jobs=2)
                candidate.fit(rtx[a],train["y"][a]);errors.append(float(np.mean(np.abs(candidate.predict(rtx[b])-train["y"][b]))))
            average=float(np.mean(errors));rf_trials.append(dict(max_depth=depth,min_samples_leaf=leaf,cv_mae=average,fold_mae=errors))
            if average<best_cv:best_cv,params=average,dict(max_depth=depth,min_samples_leaf=leaf)
    forest=RandomForestRegressor(n_estimators=120,random_state=42,n_jobs=2,**params);forest.fit(rtx,train["y"])
    def candidates(d):
        x=d["x"];last=x[:,-1,0].astype(float);average=x[:,:,0].mean(axis=1)
        t=np.arange(6,dtype=float);tc=t-t.mean();slopes=(x[:,-6:,0]*tc).sum(axis=1)/(tc**2).sum()
        return dict(lstm=np.maximum(0,predict(model,(x/scales).astype(np.float32))*rate_scale),random_forest=forest.predict(rf_features(x)),
                    last_value=np.repeat(last[:,None],3,axis=1),moving_average=np.repeat(average[:,None],3,axis=1),
                    linear_trend=np.maximum(0,last[:,None]+slopes[:,None]*np.array([2,4,6.5])))
    vp=candidates(val);tp=candidates(test)
    default=min(("lstm","random_forest"),key=lambda n:np.mean(np.abs(vp[n][:,0]-val["y"][:,0])))
    definitions=["RPS in the one-second interval starting 2 seconds after the last closed bucket", "Mean RPS for the five future buckets +2 through +6", "Mean RPS for the ten future buckets +2 through +11"]
    metric=dict(scope="Controlled live Docker application; actual counted HTTP arrivals, not Bitbrains or a production generalization claim",
                observation_counts={r["name"]:r["observations"] for r in manifest["runs"]},
                examples={k:len(v["y"]) for k,v in packed.items()},target_definitions=definitions,
                future_schedule_input=False,default_model=default,test={},validation={},lstm_trials=[{k:v for k,v in d.items() if k!="history"} for d in trials],rf_cv=rf_trials,rf_selected=params)
    for j,name in enumerate(("next_full_second","next_5s_mean","next_10s_mean")):
        metric["test"][name]={n:score(test["y"][:,j],p[:,j]) for n,p in tp.items()}
        metric["validation"][name]={n:score(val["y"][:,j],p[:,j]) for n,p in vp.items()}
    OUT.mkdir(parents=True,exist_ok=True);MODELS.mkdir(parents=True,exist_ok=True)
    with (OUT/"measured_observations.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(measured[0]));writer.writeheader();writer.writerows(measured)
    (OUT/"collection_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    torch.save(dict(state_dict=model.state_dict()),MODELS/"lstm.next");(MODELS/"lstm.next").replace(MODELS/"lstm.pt")
    joblib.dump(forest,MODELS/"rf.next");(MODELS/"rf.next").replace(MODELS/"rf.joblib")
    background=rtx[np.linspace(0,len(rtx)-1,min(20,len(rtx))).astype(int)]
    np.save(MODELS/"shap_background.npy",background)
    # Whole measured temporal channels are the four players for live LSTM SHAP.
    np.save(MODELS/"lstm_shap_background.npy",train["x"][np.linspace(0,len(train["x"])-1,min(12,len(train["x"]))).astype(int)])
    np.savez_compressed(OUT/"test_inputs.npz",x=test["x"],y=test["y"],origins=test["origins"])
    rows=[]
    for i in range(len(test["y"])):
        for j,name in enumerate(metric["test"]):
            rows.append(dict(origin_timestamp=int(test["origins"][i]),target=name,actual=float(test["y"][i,j]),**{n:float(p[i,j]) for n,p in tp.items()}))
    with (OUT/"test_predictions.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (OUT/"metrics.json").write_text(json.dumps(metric,indent=2),encoding="utf-8")
    (OUT/"training_history.json").write_text(json.dumps(trials,indent=2),encoding="utf-8")
    # Cross-check the runtime exact enumeration against the installed SHAP library.
    os.environ["MPLCONFIGDIR"]=str(ROOT/"tmp/matplotlib");os.environ["NUMBA_CACHE_DIR"]=str(ROOT/"tmp/numba")
    import shap
    forest.n_jobs=1
    explainer=shap.Explainer(lambda a:forest.predict(a)[:,0],shap.maskers.Independent(background,max_samples=len(background)),algorithm="exact")
    library=explainer(rex[:3]);difference=0.;additivity=0.
    for i,row in enumerate(rex[:3]):
        base,values=exact_shap(forest,background,row)
        difference=max(difference,float(np.max(np.abs(values[:,0]-library.values[i]))))
        additivity=max(additivity,float(np.max(np.abs(base+values.sum(axis=0)-forest.predict(row[None])[0]))))
    assert difference<1e-7 and additivity<1e-7
    (OUT/"shap_verification.json").write_text(json.dumps(dict(method="Exact empirical interventional enumeration",library="shap.ExactExplainer",
        max_difference=difference,max_additivity_error=additivity,features=RF_FEATURES,background_rows=len(background)),indent=2),encoding="utf-8")
    metadata=dict(input_features=FEATURES,rf_features=RF_FEATURES,input_scales=scales.tolist(),rps_scale=rate_scale,
                  default_model=default,target_definitions=definitions,source="Measured HTTP /work arrival counts",future_schedule_input=False,
                  training_files=[r["file"] for r in manifest["runs"] if r["split"]=="train"],
                  measured_collection_summary={"observations":metric["observation_counts"],"examples":metric["examples"]})
    (MODELS/"metadata.next.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8");(MODELS/"metadata.next.json").replace(MODELS/"metadata.json")
    print(json.dumps(metric,indent=2),flush=True)
    if args.plots:
        from .plots import create_training_plots
        create_training_plots(OUT)


if __name__=="__main__":main()
