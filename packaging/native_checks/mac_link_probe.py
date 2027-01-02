"""TEMPORARY. How does a process without AppKit learn the link that has started it, and does the Dock call it unresponsive?"""
import ctypes as c, subprocess, sys, time, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
HOME = Path.home()
LOG, MODE, APP = HOME / 'probe.log', HOME / 'probe.mode', HOME / 'Applications' / 'Probe.app'
LS = '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister'
AS = '/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices'
began = time.monotonic()

def say(*text):
    with LOG.open('a') as f:
        f.write(f'  {os.getpid()} {time.monotonic() - began:.2f} ' + ' '.join(map(str, text)) + '\n')

def child():
    from proxy_workbench.desktop import macos_events as e
    mode = MODE.read_text().strip()
    say('start', mode)
    actions = {name: (lambda *a, name=name: say('EVENT', name, *a)) for name in ('reopen', 'quit', 'link', 'open')}
    if mode == 'late':
        time.sleep(3)
    if mode == 'psnfirst':
        app, psn = c.CDLL(AS), (c.c_uint32 * 2)(0, 2)
        say('GetCurrentProcess', app.GetCurrentProcess(psn), list(psn))
    if mode == 'carbon':
        say('launched_with', e.launched_with(3))
    say('listen', bool(e.listen(actions)))
    time.sleep(60)

def unresponsive():
    app = c.CDLL(AS)
    app.CGSEventIsAppUnresponsive.restype = c.c_bool
    out = subprocess.run(['pgrep', '-f', 'mac_link_probe.py child'], capture_output=True, text=True).stdout.split()
    psn = (c.c_uint32 * 2)()
    for pid in out:
        found = app.GetProcessForPID(int(pid), psn)
        LOG.open('a').write(f'pid {pid} psn {found} unresponsive {app.CGSEventIsAppUnresponsive(app.CGSMainConnectionID(), psn)}\n')
    info = subprocess.run(['lsappinfo', 'info', 'org.example.probe'], capture_output=True, text=True).stdout
    LOG.open('a').write(info[:900] + '\n')

def parent():
    inside = APP / 'Contents'; (inside / 'MacOS').mkdir(parents=True, exist_ok=True)
    (inside / 'Info.plist').write_text('''<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>org.example.probe</string>
<key>CFBundleExecutable</key><string>probe</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleName</key><string>Probe</string>
<key>CFBundleURLTypes</key><array><dict><key>CFBundleURLName</key><string>probe</string><key>CFBundleURLSchemes</key><array><string>pwbprobe</string></array></dict></array></dict></plist>''')
    source = HOME / 'probe.c'
    source.write_text('#include <unistd.h>\nint main(int n,char**a){execl("%s","python","%s","child",(char*)0);return 1;}' % (sys.executable, Path(__file__).resolve()))
    subprocess.run(['cc', '-o', str(inside / 'MacOS' / 'probe'), str(source)], check=True)
    subprocess.run(['codesign', '--force', '--sign', '-', str(APP)], check=True)
    subprocess.run([LS, '-f', str(APP)], check=True)
    time.sleep(3)
    for mode in ('plain', 'late', 'psnfirst', 'carbon'):
        MODE.write_text(mode)
        LOG.open('a').write(f'== {mode}: cold\n')
        subprocess.run(['open', f'pwbprobe://cold-{mode}'], check=False)
        time.sleep(7)
        LOG.open('a').write(f'== {mode}: warm\n')
        subprocess.run(['open', f'pwbprobe://warm-{mode}'], check=False)
        time.sleep(4)
        subprocess.run(['open', str(APP)], check=False)
        time.sleep(12)
        unresponsive()
        subprocess.run(['pkill', '-f', 'mac_link_probe.py child']); time.sleep(3)
    print(LOG.read_text())

child() if sys.argv[1:] == ['child'] else parent()
