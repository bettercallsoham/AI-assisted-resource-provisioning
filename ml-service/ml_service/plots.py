"""Render actual learning curves, held-out comparisons, residuals and metrics."""
import csv
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

NAMES={'lstm':'LSTM','random_forest':'Random Forest','last_value':'Persistence','moving_average':'Moving average','linear_trend':'Linear trend'}


def create_training_plots(folder):
    folder=Path(folder);out=folder/'figures';out.mkdir(exist_ok=True)
    metrics=json.loads((folder/'metrics.json').read_text())
    trials=json.loads((folder/'training_history.json').read_text())
    with (folder/'test_predictions.csv').open() as f:rows=list(csv.DictReader(f))
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
    def save(fig,name):
        fig.tight_layout();fig.savefig(out/(name+'.png'),bbox_inches='tight');fig.savefig(out/(name+'.pdf'),bbox_inches='tight');plt.close(fig)
    fig,axes=plt.subplots(1,len(trials),figsize=(14,3.8),squeeze=False)
    for ax,trial in zip(axes[0],trials):
        history=trial['history'];epochs=[h['epoch'] for h in history]
        ax.plot(epochs,[h['validation_mae_rps'] for h in history],label='Validation MAE',color='#7462bb')
        if 'training_mae_rps' in history[0]:ax.plot(epochs,[h['training_mae_rps'] for h in history],label='Training MAE',color='#278b77')
        ax.axvline(trial['best_epoch'],color='#888',ls='--',lw=1,label='Selected epoch')
        ax.set(title=f"Learning rate {trial['learning_rate']}",xlabel='Epoch',ylabel='MAE (req/s)');ax.legend(fontsize=8);ax.grid(alpha=.15)
    save(fig,'01_learning_curves')
    fig,axes=plt.subplots(3,1,figsize=(11,9))
    for ax,target,title in zip(axes,metrics['test'],['Next full second','Future five-second mean','Future ten-second mean']):
        subset=[r for r in rows if r['target']==target];origin=np.array([float(r['origin_timestamp']) for r in subset]);x=origin-origin.min()
        ax.plot(x,[float(r['actual']) for r in subset],color='#202b3c',lw=2,label='Actual measured target')
        for model,color in [('lstm','#7462bb'),('random_forest','#278b77'),('last_value','#b47a32')]:
            ax.plot(x,[float(r[model]) for r in subset],color=color,lw=1.2,label=NAMES[model])
        ax.set(title=title,xlabel='Origin seconds since first test window',ylabel='Requests / second');ax.grid(alpha=.15);ax.legend(fontsize=8,ncol=2)
    save(fig,'02_actual_vs_predictions')
    fig,axes=plt.subplots(1,4,figsize=(15,4))
    first=metrics['test']['next_full_second'];models=list(first)
    for ax,key,title in zip(axes,['mae','mse','rmse','r2'],['MAE (req/s)','MSE ((req/s)²)','RMSE (req/s)','R²']):
        values=[first[m][key] for m in models];ax.bar(range(len(models)),values,color=['#7462bb','#278b77','#b47a32','#8096b4','#929292'])
        ax.set_xticks(range(len(models)),[NAMES[m] for m in models],rotation=45,ha='right');ax.set_title(title);ax.axhline(0,color='#999',lw=.7)
    save(fig,'03_baseline_comparison')
    subset=[r for r in rows if r['target']=='next_full_second'];actual=np.array([float(r['actual']) for r in subset])
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for model,color in [('lstm','#7462bb'),('random_forest','#278b77')]:
        prediction=np.array([float(r[model]) for r in subset]);axes[0].scatter(actual,prediction,label=NAMES[model],color=color,s=23,alpha=.7)
        axes[1].hist(prediction-actual,bins=15,label=NAMES[model],color=color,alpha=.5)
    low=min(0,actual.min());high=actual.max();axes[0].plot([low,high],[low,high],ls='--',color='#777')
    axes[0].set(xlabel='Actual (req/s)',ylabel='Predicted (req/s)',title='Held-out calibration');axes[1].set(xlabel='Predicted - actual (req/s)',ylabel='Test windows',title='Residual distribution')
    for ax in axes:ax.legend();ax.grid(alpha=.15)
    save(fig,'04_residuals_and_calibration')
    with (folder/'metrics_table.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['target','model','mae','mse','rmse','r2']);w.writeheader()
        for target,modelscores in metrics['test'].items():
            for model,values in modelscores.items():w.writerow(dict(target=target,model=model,**values))
    print(f'Created four measured-result figures in PNG/PDF and metrics_table.csv at {out}',flush=True)
