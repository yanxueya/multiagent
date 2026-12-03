"""Redraw archived figures using packaged data only; never trains or calls an API."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time

ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--modules',help='Comma-separated module IDs, or all by default')
    p.add_argument('--list',action='store_true')
    args=p.parse_args();jobs=json.loads((ROOT/'modules.json').read_text(encoding='utf-8'))
    if args.modules:
        selected=set(args.modules.split(','));unknown=selected-{j['id'] for j in jobs}
        if unknown:raise ValueError(f'Unknown modules: {unknown}')
        jobs=[j for j in jobs if j['id'] in selected]
    if args.list:
        for j in jobs:print(j['id'],j['scripts'])
        return 0
    logs=ROOT/'verification';logs.mkdir(exist_ok=True)
    records=[]
    for job in jobs:
        for script in job['scripts']:
            path=ROOT/'modules'/job['id']/script
            log=logs/(job['id']+'__'+path.stem+'.log')
            env=os.environ.copy();env['PYTHONUTF8']='1';env['PYTHONIOENCODING']='utf-8';env['MPLBACKEND']='Agg'
            print('Rendering:',job['id'],script,flush=True)
            start=time.perf_counter()
            with log.open('w',encoding='utf-8') as f:
                result=subprocess.run([sys.executable,str(path)],cwd=path.parent,env=env,stdout=f,stderr=subprocess.STDOUT)
            row={'module':job['id'],'script':script,'returncode':result.returncode,
                 'seconds':round(time.perf_counter()-start,2),'log':str(log.relative_to(ROOT))}
            records.append(row);print('  exit:',result.returncode,'seconds:',row['seconds'],flush=True)
            # Preserve each completed result even if a later job is interrupted.
            (logs/'render_runs.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
    return 1 if any(r['returncode'] for r in records) else 0

if __name__=='__main__':raise SystemExit(main())
