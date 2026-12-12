"""Past-only request features and exact empirical interventional RF SHAP."""
import math
import numpy as np
import torch
from torch import nn

WINDOW=12
FEATURES=["received_rps","success_rps","error_rps","p95_latency_ms"]
RF_FEATURES=["Latest received RPS","3-second mean RPS","12-second mean RPS","Recent RPS change","Recent p95 latency (ms)"]


class RequestLSTM(nn.Module):
    def __init__(self):
        super().__init__();self.lstm=nn.LSTM(4,16,batch_first=True);self.head=nn.Linear(16,3)
    def forward(self,x):
        state,_=self.lstm(x)
        return x[:,-1,0,None]+self.head(state[:,-1])


def window(points):
    return np.asarray([[p["rps"],p["success_rps"],p["error_rps"],p["p95_ms"]] for p in points],dtype=np.float32)


def rf_features(x):
    x=np.asarray(x);r=x[:,:,0]
    return np.column_stack([r[:,-1],r[:,-3:].mean(axis=1),r.mean(axis=1),r[:,-1]-r[:,-4],x[:,-3:,3].mean(axis=1)])


def exact_shap(forest,background,row):
    """Exact five-feature Shapley enumeration; NOT impurity importance.

    v(S)=E_background[f(x_S, background_notS)]. The empirical interventional
    background breaks feature dependencies; values are not causal effects.
    """
    n=len(row);b=len(background);matrices=[]
    for mask in range(1<<n):
        values=background.copy()
        for j in range(n):
            if mask&(1<<j):values[:,j]=row[j]
        matrices.append(values)
    values=forest.predict(np.concatenate(matrices)).reshape(1<<n,b,3).mean(axis=1)
    contributions=np.zeros((n,3))
    for j in range(n):
        for mask in range(1<<n):
            if mask&(1<<j):continue
            k=mask.bit_count();weight=math.factorial(k)*math.factorial(n-k-1)/math.factorial(n)
            contributions[j]+=weight*(values[mask|(1<<j)]-values[mask])
    return values[0],contributions


LSTM_GROUPS=["Received traffic · past 12 seconds","Successful requests · past 12 seconds",
             "Failed requests · past 12 seconds","Response latency · past 12 seconds"]


def lstm_group_shap(model,background,row,scales,rps_scale):
    """Exact interventional SHAP for four temporal channel groups.

    Each player is one entire 12-second channel, not an individual timestep.
    Explain the same nonnegative, rescaled output served by live inference.
    """
    matrices=[]
    for mask in range(16):
        values=background.copy()
        for j in range(4):
            if mask & (1<<j):values[:,:,j]=row[:,j]
        matrices.append(values)
    inputs=(np.concatenate(matrices)/np.asarray(scales,dtype=np.float32)).astype(np.float32)
    with torch.no_grad():
        predictions=np.maximum(0,model(torch.from_numpy(inputs)).numpy()*rps_scale)
    values=predictions.reshape(16,len(background),3).astype(float).mean(axis=1)
    contributions=np.zeros((4,3))
    for j in range(4):
        for mask in range(16):
            if mask & (1<<j):continue
            k=mask.bit_count()
            contributions[j]+=math.factorial(k)*math.factorial(3-k)/24*(values[mask|(1<<j)]-values[mask])
    return values[0],contributions
