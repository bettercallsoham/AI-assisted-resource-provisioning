"""Model inference API. Training, weights and data belong to this service."""
import argparse
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
MODELS=ROOT/'models/live_requests_v1'
ARTIFACTS=None
def read(path):return json.loads(path.read_text(encoding='utf-8'))
def infer(points):
    global ARTIFACTS
    import joblib
    import numpy as np
    import torch
    from .model import RequestLSTM,window,rf_features,exact_shap,RF_FEATURES,lstm_group_shap,LSTM_GROUPS
    if not (MODELS/"metadata.json").exists():return {"ready":False,"message":"Waiting for training on measured application requests"}
    if ARTIFACTS is None:
        meta=read(MODELS/"metadata.json")
        model=RequestLSTM();model.load_state_dict(torch.load(MODELS/"lstm.pt",map_location="cpu",weights_only=True)["state_dict"]);model.eval()
        forest=joblib.load(MODELS/"rf.joblib");forest.n_jobs=1
        background=np.load(MODELS/"shap_background.npy")
        temporal_background=np.load(MODELS/"lstm_shap_background.npy")
        ARTIFACTS=(meta,model,forest,background,temporal_background)
    meta,model,forest,background,temporal_background=ARTIFACTS
    if len(points)!=12 or any(points[i+1]["timestamp"]-points[i]["timestamp"]!=1 for i in range(11)):
        raise ValueError("Inference requires exactly 12 contiguous, closed measured seconds")
    x=window(points)[None]
    if not np.isfinite(x).all() or np.any(x<0):raise ValueError("Invalid measured request features")
    normalized=(x/np.asarray(meta["input_scales"],dtype=np.float32)).astype(np.float32)
    with torch.no_grad():lp=np.maximum(0,model(torch.from_numpy(normalized)).numpy()[0]*meta["rps_scale"])
    row=rf_features(x)[0]
    rp=forest.predict(row[None])[0]
    base,contributions=exact_shap(forest,background,row)
    error=float(np.max(np.abs(base+contributions.sum(axis=0)-rp)))
    if error>1e-7:raise RuntimeError("SHAP additivity check failed")
    lb,lc=lstm_group_shap(model,temporal_background,x[0],meta["input_scales"],meta["rps_scale"])
    le=float(np.max(np.abs(lb+lc.sum(axis=0)-lp)))
    if le>1e-4:raise RuntimeError("LSTM grouped SHAP additivity check failed")
    return {"ready":True,"origin_timestamp":points[-1]["timestamp"],"target_timestamp":points[-1]["timestamp"]+2,
            "lstm":lp.tolist(),"random_forest":rp.tolist(),"default_model":meta["default_model"],
            "target_definitions":meta["target_definitions"],
            "lstm_shap":{"model":"LSTM","target":"Next full-second received RPS","base_rps":float(lb[0]),
                         "prediction_rps":float(lp[0]),"additivity_error":le,
                         "features":[{"name":name,"value":float(x[0,:,j].mean()),"contribution_rps":float(lc[j,0])} for j,name in enumerate(LSTM_GROUPS)],
                         "method":"Exact grouped interventional SHAP; each group is one complete 12-second channel; empirical training background"},
            "shap":{"model":"Random Forest","target":"Next full-second received RPS","base_rps":float(base[0]),
                    "prediction_rps":float(rp[0]),"additivity_error":error,
                    "features":[{"name":name,"value":float(row[j]),"contribution_rps":float(contributions[j,0])} for j,name in enumerate(RF_FEATURES)],
                    "method":"Exact interventional Shapley values over empirical training background; not causal effects"}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,status=200,kind='application/json'):
        body=data.encode() if isinstance(data,str) else json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass
    def do_GET(self):
        if self.path=='/health':return self.reply({'status':'ok','role':'ml-service','mode':'live_http'})
        if self.path=='/metrics':return self.reply('live_service_up{service="ml-service"} 1\n',kind='text/plain; version=0.0.4')
        return self.reply({'error':'Unknown endpoint'},404)
    def do_POST(self):
        try:
            size=int(self.headers.get('Content-Length',0))
            if size>100000:return self.reply({'error':'Request too large'},413)
            if self.path!='/predict':return self.reply({'error':'Unknown endpoint'},404)
            return self.reply(infer(json.loads(self.rfile.read(size))['history']))
        except (ValueError,KeyError) as exc:return self.reply({'error':str(exc)},400)
        except Exception as exc:return self.reply({'error':str(exc)},503)
if __name__=='__main__':
    import torch
    torch.set_num_threads(1)
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8001);args=p.parse_args()
    print(f'Model inference listening on :{args.port}',flush=True)
    ThreadingHTTPServer(('0.0.0.0',args.port),Handler).serve_forever()
