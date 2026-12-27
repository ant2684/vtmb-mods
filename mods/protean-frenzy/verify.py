"""Unified verification of existing finalized artifacts. Never rebuilds payloads."""
import argparse,hashlib,json,os,subprocess,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
from profiles import DEFAULT
ap=argparse.ArgumentParser();ap.add_argument('--config',type=Path,default=HERE/'local.json');ap.add_argument('--phase',choices=['static','native','game','archives','all'],default='all');args=ap.parse_args()
cfg=json.loads(args.config.read_text());out=Path(cfg['output'])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
plugin=out/'Payload/Bin/loader/protean-frenzy-improved.vtm';before=sha(plugin)
def run(script,*values):subprocess.run([sys.executable,'-B',str(HERE/script),'--config',str(args.config),*values],check=True)
if args.phase in ['static','all']:
    run('check_config.py')
    run('tests/verify_backup_scope.py')
    assert {p.relative_to(out/'Payload').as_posix() for p in (out/'Payload').rglob('*') if p.is_file()}=={'Bin/loader/protean-frenzy-improved.vtm','Bin/loader/protean-frenzy-improved.ini'}
    sys.path[:0]=[cfg['native_dependencies'],str(HERE/'_support')]
    from clean_payload import verify_clean
    verify_clean(plugin,['loaded_vampire','loaded_client'])
    report=json.loads((out/'resources.json').read_text())
    for relative,row in report.items():
        assert sha(out/'Components'/row['component']/relative)==row['sha256'],relative
    pins=json.loads((HERE/'release/1.6/game-files.json').read_text())
    components=[(p.relative_to(root).as_posix(),sha(p)) for root in (out/'Components').iterdir()
                for p in root.rglob('*') if p.is_file()]
    expected={n:h for n,h in pins.items() if n.startswith('Unofficial_Patch/')}
    assert len(components)==len(expected) and dict(components)==expected, 'Unexpected or stale component'
    print('Static payload/resource identities PASS',flush=True)
if args.phase in ['native','all']:run('run_tests.py','--suite','all')
if args.phase in ['game','all']:
    run('run_gameplay.py',*DEFAULT)
    run('run_gameplay.py','frenzy-maps-library','frenzy-maps-griffith')
    run('run_gameplay.py','native-hunger-warform-melee-off')
    run('run_gameplay.py','native-dependencies-off')
if args.phase in ['archives','all']:
    manifest=json.loads((out/'archives.json').read_text())
    for row in manifest['archives']:
        p=Path(row['path']);assert sha(p)==row['sha256']
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
            assert set(z.namelist())==set(row['files'])
            for name,digest in row['files'].items():assert hashlib.sha256(z.read(name)).hexdigest()==digest
    print('Archive CRC, membership and extracted SHA-256 PASS',flush=True)
assert sha(plugin)==before,'Finalized candidate changed during verification'
print('Requested phase PASS; candidate unchanged',before,flush=True)
