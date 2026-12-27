"""Reproduce the original fists defect with the pinned preceding release.

Uses the same live regression and pinned stock Python. A startup failure or an
unrelated test error cannot count as reproduction. Never qualifies delivery.
"""
import argparse,ast,hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD='478bf4cb5e763e7b13553570a22bee429677837b0fd12c5d1fa36604c9673ee9'
ap=argparse.ArgumentParser()
ap.add_argument('--config',type=Path,default=HERE/'local.json')
ap.add_argument('--plugin',type=Path,required=True)
ap.add_argument('--output',type=Path,required=True)
args=ap.parse_args()
assert hashlib.sha256(args.plugin.read_bytes()).hexdigest()==OLD
cfg=json.loads(args.config.read_text());current=Path(cfg['output']);out=args.output.resolve()
assert out!=current.resolve() and not out.exists(),'Use a fresh counterexample output'
out.mkdir(parents=True)
shutil.copytree(current/'Payload',out/'Payload')
shutil.copy2(args.plugin,out/'Payload/Bin/loader/protean-frenzy-improved.vtm')
shutil.copytree(current/'Components',out/'Components')
(out/'build').mkdir();shutil.copy2(current/'build/validate_python.exe',out/'build/validate_python.exe')
cfg.update(output=str(out),legacy_counterexample=True)
config=out/'counterexample.local.json';config.write_text(json.dumps(cfg,indent=2)+'\n')
run=subprocess.run([sys.executable,'-B',str(HERE/'run_gameplay.py'),'--config',str(config),'native-hunger-human'],capture_output=True,text=True)
(out/'runner.stdout.txt').write_text(run.stdout,encoding='utf8');(out/'runner.stderr.txt').write_text(run.stderr,encoding='utf8')
sessions=list((out/'live/sessions').glob('*'));assert len(sessions)==1
session=sessions[0];r=json.loads((session/'result.json').read_text())
assert run.returncode and not r['passed'] and r['restored'],r
assert r['payload_sha256']['Bin/loader/protean-frenzy-improved.vtm']==OLD
assert r['stock_python_sha256']=='6a98c7da7b2e3aba816091f363763109fb6420ae9d2ef3fd82767162439dbd3a'
assert any(name.lower().endswith('protean-frenzy-improved.vtm') for name in json.loads((session/'loaded_modules.json').read_text())),'Old control plugin was not loaded'
events=[ast.literal_eval(line) for line in (session/'probe.log').read_text().splitlines()]
assert any(e[0]=='ERROR' and e[1]=='native_hunger_wait()' and e[2].startswith('Natural Frenzy did not equip expected Shadow weapon: item_w_claws ') for e in events),'Expected missing-claws assertion was not reached'
samples=[]
for row in json.loads((session/'observations.json').read_text()):
    if not row.get('frenzy'):continue
    for actor in row['actors']:
        if actor['cls']!='npc_VFrenzyShadow':continue
        weapon=actor.get('inventory_items',{}).get(str(actor['weapon']),{}).get('cls')
        if weapon=='item_w_fists' and actor['native_traits']['corpus']==0:
            samples.append(dict(t=row['t'],weapon=weapon,sequence=actor['sequence_name'],corpus=0))
assert any(s['sequence'].lower().startswith('fists_') for s in samples),samples
receipt=dict(passed=True,meaning='Expected original-defect failure reproduced; not a delivery qualification',
             plugin_sha256=OLD,plugin_loaded=True,old_inventory_hook_verified=True,
             stock_python_sha256=r['stock_python_sha256'],session=session.name,restored=True,
             fists_samples=len(samples),examples=samples[:3])
(out/'counterexample.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('Original natural-Frenzy fists counterexample PASS',len(samples),'observed samples; game restored',flush=True)
