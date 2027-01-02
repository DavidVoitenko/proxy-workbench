"""TEMPORARY. How does a process without AppKit learn the link that has started it?"""
import ctypes as c, os, subprocess, sys, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
LOG, MODE = Path('/tmp/probe.log'), Path('/tmp/probe.mode')
LS = '/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister'
began = time.monotonic()

def say(*text):
    with LOG.open('a') as f:
        f.write(f'{os.getpid()} {time.monotonic() - began:.2f} ' + ' '.join(map(str, text)) + '\n')

def child():
    from proxy_workbench.desktop import macos_events as e
    mode = MODE.read_text().strip()
    say('start', mode, sys.argv[1:])
    actions = {name: (lambda *a, name=name: say('EVENT', name, *a)) for name in e.EVENTS}
    if mode == 'late':
        time.sleep(3)
    if mode in ('plain', 'late'):
        say('listen', e.listen(actions))
    if mode == 'register':
        carbon = c.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
        say('listen', e.listen(actions))
        try:
            say('RegisterApplication', carbon.RegisterApplication(None))
        except AttributeError as x:
            say('no', x)
    if mode == 'psn':
        say('listen', e.listen(actions))
        app = c.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
        psn = (c.c_uint32 * 2)(0, 2)
        say('Transform', app.TransformProcessType(psn, 1))
    if mode == 'psnfirst':
        app = c.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
        psn = (c.c_uint32 * 2)(0, 2)
        say('GetCurrentProcess', app.GetCurrentProcess(psn), list(psn))
        say('listen', e.listen(actions))
    if mode == 'carbon':
        services, _ = e._libraries()
        carbon = c.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
        for name, (kind, ident) in e.EVENTS.items():
            handler = e._link(services, actions[name]) if name == 'link' else e._answer(actions[name])
            e._kept.append(handler)
            say('install', name, services.AEInstallEventHandler(kind, ident, handler, None, 0))
        kinds = (c.c_uint32 * 2)(int.from_bytes(b'eppc', 'big'), 1)
        carbon.ReceiveNextEvent.argtypes = [c.c_ulong, c.c_void_p, c.c_double, c.c_ubyte, c.c_void_p]
        carbon.AEProcessEvent.argtypes = [c.c_void_p]
        end = time.monotonic() + 4
        while time.monotonic() < end:
            ref = c.c_void_p()
            code = carbon.ReceiveNextEvent(1, kinds, 1.0, 1, c.byref(ref))
            say('ReceiveNextEvent', code)
            if not code:
                say('AEProcessEvent', carbon.AEProcessEvent(ref))
        say('now listen', e.listen(actions))
    time.sleep(12)
    say('end')

def parent():
    app = Path('/tmp/Probe.app/Contents'); (app / 'MacOS').mkdir(parents=True, exist_ok=True)
    (app / 'Info.plist').write_text('''<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleIdentifier</key><string>org.example.probe</string>
<key>CFBundleExecutable</key><string>probe</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleName</key><string>Probe</string>
<key>CFBundleURLTypes</key><array><dict><key>CFBundleURLName</key><string>probe</string><key>CFBundleURLSchemes</key><array><string>pwbprobe</string></array></dict></array></dict></plist>''')
    source = Path('/tmp/probe.c')
    source.write_text('#include <unistd.h>\nint main(int n,char**a){execl("%s","python","%s","child",(char*)0);return 1;}' % (sys.executable, Path(__file__).resolve()))
    subprocess.run(['cc', '-o', str(app / 'MacOS' / 'probe'), str(source)], check=True)
    subprocess.run([LS, '-f', '/tmp/Probe.app'], check=True)
    for mode in ('plain', 'late', 'register', 'psn', 'psnfirst', 'carbon'):
        MODE.write_text(mode)
        subprocess.run(['open', f'pwbprobe://cold-{mode}'], check=False)
        time.sleep(7)
        subprocess.run(['open', f'pwbprobe://warm-{mode}'], check=False)
        time.sleep(9)
        subprocess.run(['pkill', '-f', 'mac_link_probe.py child']); time.sleep(2)
        LOG.open('a').write('\n')
    for mode in ('plain', 'psnfirst', 'carbon'):
        MODE.write_text(mode)
        subprocess.Popen([str(app / 'MacOS' / 'probe')]); time.sleep(3)
        LOG.open('a').write(f'direct start, then a click, {mode}\n')
        subprocess.run(['open', f'pwbprobe://direct-{mode}'], check=False); time.sleep(8)
        subprocess.run(['pkill', '-f', 'mac_link_probe.py child']); time.sleep(2)
        LOG.open('a').write('\n')
    print(LOG.read_text())

child() if sys.argv[1:] == ['child'] else parent()
