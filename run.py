"""Run a service-owned Python module without installing workspace packages."""
from pathlib import Path
import runpy
import sys

ROOT=Path(__file__).resolve().parent
for folder in ('application','backend','ml-service','workload-generator'):
    sys.path.insert(0,str(ROOT/folder))
if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit('Usage: python run.py <module> [module arguments]')
    module=sys.argv.pop(1)
    runpy.run_module(module,run_name='__main__')
