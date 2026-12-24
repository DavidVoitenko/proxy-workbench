"""The published 4.0.0 renews itself to the newest release, as on the computer of a person."""
import json, os, plistlib, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path
OLD, NEW = sys.argv[1:3]
BASE = f'https://github.com/DavidVoitenko/proxy-workbench/releases/download/v{OLD}/proxy-workbench-{OLD}-'
home, work = Path.home(), Path('work').resolve()
work.mkdir(exist_ok=True)
def get(name):
    urllib.request.urlretrieve(BASE + name, work / name)
    return work / name
def say(*words): print(f'{time.strftime("%H:%M:%S")}', *words, flush=True)
if sys.platform == 'win32':
    setup = get('windows-x64-setup.exe')
    say('setup ended with', subprocess.run([setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER']).returncode)
    roots = [Path(os.environ['LOCALAPPDATA']), Path(os.environ['APPDATA']), Path(os.environ['ProgramFiles'])]
    program = next(p for root in roots for p in root.rglob('proxy-workbench*.exe') if 'gui' in p.name.lower() or p.parent.name.lower().startswith('proxy'))
    place = program.parent
    data = roots[:2]
    def version():
        found = subprocess.run(['powershell', '-NoProfile', '-Command', f"(Get-Item '{program}').VersionInfo.ProductVersion"], capture_output=True, text=True).stdout.strip()
        return found
elif sys.platform == 'darwin':
    subprocess.run(['ditto', '-x', '-k', get('macos-' + ('arm64' if os.uname().machine == 'arm64' else 'x86_64') + '.zip'), home / 'Applications'], check=True)
    app = next((home / 'Applications').glob('*.app'))
    program = next((app / 'Contents/MacOS').iterdir())
    data = [home / 'Library']
    def version(): return plistlib.loads((app / 'Contents/Info.plist').read_bytes())['CFBundleShortVersionString']
else:
    program = home / 'Applications' / 'proxy-workbench.AppImage'
    program.parent.mkdir(exist_ok=True)
    get('linux-x86_64.AppImage').replace(program)
    program.chmod(0o755)
    data = [home / 'Applications', home / '.local', home / '.config', home / '.cache']      # An AppImage keeps its own beside itself.
    def version():
        found = subprocess.run([program, '--version'], capture_output=True, text=True, timeout=90)
        return (found.stdout + found.stderr).strip().split()[-1]
say('program', program)
say('installed', version())
log = (work / 'program.log').open('w')
flags = ['--background', '--no-tray', '--no-browser']
running = subprocess.Popen([program, *flags], stdout=log, stderr=subprocess.STDOUT)
state, end = None, time.time() + 600
while time.time() < end:
    time.sleep(5)
    for root in data:
        for path in root.rglob('self-update.json'):
            state = json.loads(path.read_text('utf-8')); break
    if state and state.get('ready'):
        break
say('state', json.dumps({k: state[k] for k in ('version', 'code', 'ready', 'failed')} if state else None))
if not state or not state['ready']:
    raise SystemExit('4.0.0 did not fetch the new version')
say('quit ended with', subprocess.run([program, '--quit'], timeout=120).returncode)
running.wait(240)
say('the old program has ended with', running.returncode)
time.sleep(20)
found = version()
say('now', found)
if not found.startswith(NEW):
    raise SystemExit('still the old version')
running = subprocess.Popen([program, *flags], stdout=log, stderr=subprocess.STDOUT)
time.sleep(45)
say('4.1 runs' if running.poll() is None else f'4.1 has ended with {running.returncode}')
say('status', subprocess.run([program, '--status'], capture_output=True, text=True, timeout=60).stdout.strip()[:300])
subprocess.run([program, '--quit'], timeout=120)
state = next(json.loads(p.read_text('utf-8')) for root in data for p in root.rglob('self-update.json'))
say('installed', json.dumps(state['installed']), 'failed', state['failed'])
