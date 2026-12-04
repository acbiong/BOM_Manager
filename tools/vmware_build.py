#!/usr/bin/env python3
"""Build committed HEAD on an already running VMware Windows desktop, archive results."""
import argparse,datetime,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CONFIG=Path.home()/'.config/bom-vmware/config.json'

def run(args,**kwargs):
    return subprocess.run(args,check=True,timeout=60,**kwargs)

def output(args):
    return subprocess.check_output(args,text=True,timeout=30).strip()

def focus_desktop(title, attempts=3):
    """Rediscover and restore focus; never send keys to a stale/foreign window."""
    for attempt in range(attempts):
        candidates=output(['xdotool','search','--name',re.escape(title)]).splitlines()
        windows=[w for w in candidates if output(['xdotool','getwindowname',w])==title]
        if len(windows)!=1:raise RuntimeError('Cannot uniquely locate VMware desktop window')
        window=windows[0]
        run(['xdotool','windowmap',window,'windowactivate','--sync',window,'windowraise',window])
        time.sleep(.3)
        if output(['xdotool','getactivewindow'])==window:return window
    raise RuntimeError('Cannot restore VMware focus; no keyboard input sent')


def launch_desktop(config, archive):
    # An Explorer-managed shortcut launches the complete script. No text input,
    # clipboard synchronization, IME dependence or permanent watcher is needed.
    window=focus_desktop(config['window_title'])
    run(['import','-window',window,str(archive/'desktop-before-launch.png')])
    window=focus_desktop(config['window_title'])
    # Click a blank guest desktop area to capture input, not a host application.
    geometry=dict(line.split('=',1) for line in output(['xdotool','getwindowgeometry','--shell',window]).splitlines() if '=' in line)
    run(['xdotool','mousemove','--window',window,str(int(geometry['WIDTH'])//2),str(int(geometry['HEIGHT'])-70),'sleep','0.4','click','1'])
    window=focus_desktop(config['window_title'])
    run(['xdotool','key','--clearmodifiers','ctrl+shift+F11'])
    time.sleep(1)
    focus_desktop(config['window_title'])
    run(['xdotool','key','ctrl+alt'])


def validate_result(status,job,commit,version):
    if status.get('job')!=job or status.get('commit')!=commit or status.get('version')!=version:
        raise RuntimeError('Guest result does not match requested job/commit/version')
    if status.get('state')!='success':raise RuntimeError(status.get('error','Windows build failed'))
    exe=status.get('exe','')
    if '/' in exe or '\\' in exe or Path(exe).name!=exe or not exe.endswith('.exe'):raise RuntimeError('Invalid artifact filename')
    return exe

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--if-running',action='store_true');parser.add_argument('--allow-dirty',action='store_true',help='Build only committed HEAD; ignore local edits for bootstrap validation');args=parser.parse_args()
    if not CONFIG.is_file():
        if args.if_running:print('[windows-vm] Not configured; skipped');return
        raise SystemExit('Configure '+str(CONFIG))
    (ROOT/'.tmp').mkdir(exist_ok=True)
    (ROOT/'.tmp/windows_package_success_commit').unlink(missing_ok=True)
    config=json.loads(CONFIG.read_text());vmx=str(Path(config['vmx']).expanduser().resolve())
    running=output(['vmrun','list']).splitlines()[1:]
    if vmx not in running:
        if args.if_running:print('[windows-vm] VM is off; skipped');return
        raise SystemExit('Windows VM is not running')
    if output(['vmrun','checkToolsState',vmx])!='running':raise SystemExit('VMware Tools not ready')
    share=Path(config['host_share']).expanduser()/'BOM_Automation';share.mkdir(parents=True,exist_ok=True)
    import fcntl
    if not (share/'initialized.json').is_file():raise RuntimeError('Run vmware_guest_init.ps1 once in the Windows desktop first')
    lock=(share/'build.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if not args.allow_dirty and output(['git','-C',str(ROOT),'status','--porcelain','--untracked-files=no']):raise SystemExit('Tracked source changes must be committed before Windows build')
    previous=share/'request.json'
    if previous.is_file():
        prior=json.loads(previous.read_text())
        prior_status=share/prior['job']/'status.json'
        if prior_status.is_file() and json.loads(prior_status.read_text(encoding='utf-8-sig')).get('state')=='running':
            raise RuntimeError('Previous Windows worker is still running; do not replace its request')
    commit=output(['git','-C',str(ROOT),'rev-parse','HEAD']);version=output(['git','-C',str(ROOT),'show','HEAD:VERSION'])
    job=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+commit[:12]
    folder=share/job;folder.mkdir()
    archive=ROOT/'test_reports'/'windows_vm'/job;archive.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'.tmp',prefix='vm-source-') as tmp:
        checkout=Path(tmp)/'source'
        run(['git','clone','--quiet','--depth','1','--no-hardlinks',ROOT.as_uri(),str(checkout)])
        if output(['git','-C',str(checkout),'rev-parse','HEAD'])!=commit:raise RuntimeError('HEAD changed while staging')
        origin=output(['git','-C',str(ROOT),'remote','get-url','origin'])
        run(['git','-C',str(checkout),'remote','set-url','origin',origin])
        with zipfile.ZipFile(folder/'source.zip','w',zipfile.ZIP_DEFLATED) as z:
            for p in checkout.rglob('*'):
                if p.is_file():z.write(p,p.relative_to(checkout))
    shutil.copy2(ROOT/'tools/vmware_guest_build.ps1',share/'run.ps1')
    request=dict(job=job,commit=commit,version=version)
    (share/'request.json').write_text(json.dumps(request))
    print('[windows-vm] Launching '+job,flush=True)
    try:
        launch_desktop(config,archive)
        started=time.monotonic();status={}
        while time.monotonic()-started<config.get('timeout',3600):
            path=folder/'status.json'
            if path.is_file():
                try:status=json.loads(path.read_text(encoding='utf-8-sig'))
                except (ValueError,OSError):status={}
                if status.get('state') in ('success','failed'):break
            if not status and time.monotonic()-started>90:raise RuntimeError('Windows worker did not start; check logged-in desktop/build hotkey')
            print('[windows-vm] '+status.get('state','waiting for desktop worker'),flush=True);time.sleep(15)
        if status.get('state') not in ('success','failed'):raise TimeoutError('Windows worker timed out; inspect guest before retrying')
    except Exception as exc:
        (archive/'host_error.txt').write_text(str(exc),encoding='utf-8')
        raise
    finally:
        for name in ('guest.log','status.json','test_reports'):
            p=folder/name
            if p.is_dir():shutil.copytree(p,archive/name,dirs_exist_ok=True)
            elif p.is_file():shutil.copy2(p,archive/name)
    exe=validate_result(status,job,commit,version);artifact=folder/'package'/exe
    digest=hashlib.sha256(artifact.read_bytes()).hexdigest()
    if digest!=status['sha256']:raise RuntimeError('Transferred EXE checksum mismatch')
    package_archive=ROOT/'package'/'windows_vm'/job;package_archive.mkdir(parents=True)
    for p in (folder/'package').iterdir():
        if p.is_file():shutil.copy2(p,package_archive/p.name);shutil.copy2(p,ROOT/'package'/p.name)
    (ROOT/'.tmp/windows_package_success_commit').write_text(commit+'\n')
    print('[windows-vm] Archived '+str(package_archive),flush=True)

if __name__=='__main__':main()
