"""Run from Orpheuz FX/ with SDK 1.2, Pillow, NumPy and Zig. The normal build uses stock tools/build.py.
The panel plates in tools/chassis/ are baked art (tools/bake.py: panel_paint.py, then Blender); this never runs Blender.
Order: parameter contract -> engine probe -> native build (parameter list) -> skin: live parts on the plates (skins/) ->
logo check -> native + arm32 + arm64 -> host_sim -> preset report -> previews -> zip."""
import os,sys,subprocess,shutil,json,wave,math,struct,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
os.chdir(root)
sdk=Path(os.environ.get('MPC_SDK',root.parents[1])).resolve()
hand=Path(os.environ.get('GC_HANDBOOK',sdk/'plugins/GreasyCratez-Handbook'))
py=sys.executable
def run(*args,log=None,env=None):
    print('>',*args,flush=True)
    r=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env)
    text=r.stdout.decode(errors='replace')
    print(text,flush=True)
    if log:Path('build/'+log).write_text(text,encoding='utf8')
    r.check_returncode()
    return text
def main():
    ext='.exe' if os.name=='nt' else ''
    dll='build/native/orpheuz-fx.'+('dll' if ext else 'dylib' if sys.platform=='darwin' else 'so')
    sim=sdk/'.sdk-tools'/('host_sim'+ext)
    report=sdk/'.sdk-tools'/('preset_report_check'+ext)
    Path('build').mkdir(exist_ok=True)
    run(py,'tools/panel.py')
    run(py,'tools/bank.py',*(['--level'] if '--level' in sys.argv else []))
    builder=str(sdk/'tools/build.py')
    run(py,'tools/probe.py',*(['--wav'] if '--wav' in sys.argv else []),log='probe.log')
    shutil.rmtree('skins',ignore_errors=True)
    run(py,builder,root,'--target','native',log='native.log')
    run(py,'tools/make_skin.py','build/params.json','skins','--preview','docs/skin-preview',log='skin.log')
    if (hand/'tools/logo_check.py').exists():run(py,hand/'tools/logo_check.py',root)
    run(py,builder,root,log='sdk.log')
    run(sim,dll,'test','--wav','build/test.wav',log='host.log')
    if report.exists():run(report,dll,log='preset.log')
    else: print('Preset reporting checker unavailable. Run before release.')
    run(py,sdk/'tools/preview_ui.py',root,log='preview.log')
    dest=root/'docs/skin-preview/sdk';dest.mkdir(exist_ok=True,parents=True)   # the SDK's own render of the skin files
    for path in Path('build/preview').glob('TUI*.png'):shutil.copy(path,dest)
    run(py,sdk/'tools/package.py',root)
    with zipfile.ZipFile('dist/orpheuz-fx-'+json.loads(Path('plugin.json').read_text())['version']+'-mpc.zip') as z:
        assert z.testzip() is None
        for arch in ('arm32','arm64'):
            assert any(n.endswith('VST/orpheuz-fx-'+arch+'.so') for n in z.namelist())
    print("Orpheuz FX standalone build and tests complete")
if __name__=='__main__':main()
