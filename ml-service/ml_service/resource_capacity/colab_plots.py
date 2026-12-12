"""Real Bitbrains training and held-out figures; no cosmetic metric edits."""
import argparse
import json
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[2]/'tmp/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd


def main():
    p=argparse.ArgumentParser();p.add_argument('--results-dir',type=Path,required=True);args=p.parse_args()
    out=args.results_dir/'figures';out.mkdir(exist_ok=False)
    m=json.loads((args.results_dir/'metrics.json').read_text())
    history=json.loads((args.results_dir/'lstm_training_history.json').read_text())
    predictions=pd.read_csv(args.results_dir/'first_group_test_predictions.csv')
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':180})
    def save(fig,name):
        fig.tight_layout();fig.savefig(out/(name+'.png'),bbox_inches='tight');fig.savefig(out/(name+'.pdf'),bbox_inches='tight');plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,4))
    for trial in history:
        ax.plot([h['epoch'] for h in trial['history']],[h['normalized_validation_mae'] for h in trial['history']],label=f"{trial['hidden']} units, lr={trial['learning_rate']}")
    ax.set(xlabel='Epoch',ylabel='Normalized validation MAE',title='Actual validation learning curves');ax.legend();ax.grid(alpha=.2)
    save(fig,'01_validation_learning_curves')
    labels={'cpu_mhz':'CPU usage (MHz)','memory_kb':'Memory usage (KB)','network_kb_s':'Network RX+TX (KB/s)'}
    fig,axes=plt.subplots(3,1,figsize=(12,10))
    for ax,(resource,label) in zip(axes,labels.items()):
        f=predictions[(predictions.resource==resource)&(predictions.horizon_minutes==5)].sort_values('target_timestamp')
        dates=pd.to_datetime(f.target_timestamp,unit='s',utc=True)
        ax.plot(dates,f.actual,color='#202b3c',lw=1.6,label='Actual measured demand')
        for name,color in [('lstm','#7462bb'),('random_forest','#278b77'),('last_value','#b47a32')]:ax.plot(dates,f[name],lw=1,alpha=.8,color=color,label=name)
        ax.set(ylabel=label,title='Five-minute forecast: real five-VM group 1..5');ax.legend(fontsize=8,ncol=2);ax.grid(alpha=.2)
    axes[-1].set_xlabel('Target timestamp (UTC)');save(fig,'02_actual_vs_predicted_resources')
    fig,axes=plt.subplots(3,3,figsize=(13,10))
    models=['lstm','random_forest','last_value','moving_average']
    rows=[]
    for i,(resource,label) in enumerate(labels.items()):
        for j,metric in enumerate(['mae','rmse','r2']):
            ax=axes[i,j];values=[m['test']['5'][resource][name][metric] for name in models]
            ax.bar(models,values,color=['#7462bb','#278b77','#b47a32','#8096b4']);ax.tick_params(axis='x',rotation=35)
            ax.set_title(label+' - '+metric.upper());ax.axhline(0,color='#888',lw=.7)
        for name in models:rows.append(dict(resource=resource,model=name,**m['test']['5'][resource][name]))
    save(fig,'03_resource_baseline_comparison')
    pd.DataFrame(rows).to_csv(args.results_dir/'five_minute_resource_metrics.csv',index=False)
    print('Saved three PNG/PDF figures and five_minute_resource_metrics.csv; metrics remain in source units.')


if __name__=='__main__':main()
