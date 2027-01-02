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
    import threading
    from proxy_workbench.desktop import macos_events as e
    mode = MODE.read_text().strip().split()
    say('start', *mode, 'asked' if 'PROBE_ASKED' in os.environ else '', os.environ.get('XPC_SERVICE_NAME'), 'parent', os.getppid())
    if 'claim' in mode and 'PROBE_ASKED' not in os.environ:
        say('launched_with', e.launched_with(3))
        if 'exec' in mode:
            stub = str(APP / 'Contents' / 'MacOS' / 'probe')
            os.execve(stub, [stub], dict(os.environ, PROBE_ASKED='1'))
    services, system = e._libraries()
    port = services.AEGetRegisteredMachPort()
    for name in ('reopen', 'quit', 'link', 'open'):
        action = lambda *a, name=name: say('EVENT', name, *a)
        handler = e._link(services, action) if name == 'link' else e._answer(action)
        e._kept.append(handler)
        services.AEInstallEventHandler(*e.EVENTS[name], handler, None, 0)
    if 'move' in mode:
        system.mach_port_move_member.argtypes = [c.c_uint32] * 3
        say('move_member', hex(system.mach_port_move_member(c.c_uint32.in_dll(system, 'mach_task_self_').value, port, 0)))
    if 'pump' in mode:
        carbon = c.CDLL(e._CARBON)
        carbon.ReceiveNextEvent.argtypes = [c.c_ulong, c.c_void_p, c.c_double, c.c_ubyte, c.c_void_p]
        carbon.AEProcessEvent.argtypes = [c.c_void_p]
        kinds, event, end = (c.c_uint32 * 2)(int.from_bytes(b'eppc', 'big'), 1), c.c_void_p(), time.monotonic() + 60
        while time.monotonic() < end:
            if not carbon.ReceiveNextEvent(1, kinds, 1.0, 1, c.byref(event)):
                say('pumped', carbon.AEProcessEvent(event))
        return
    def receive():
        message = c.create_string_buffer(e._SIZE)
        while True:
            code = system.mach_msg(message, e._RECEIVE, 0, e._SIZE, port, 0, 0)
            say('mach_msg', hex(code), 'AEProcessMessage', services.AEProcessMessage(message) if not code else '-')
            if code not in (0, e._TOO_LARGE):
                return
    threading.Thread(target=receive, daemon=True).start()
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
    LOG.open('a').write(info.partition('pid = ')[2][:110] + '\n')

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
    for mode in ('claim exec cold', 'claim exec app', 'claim exec direct', 'plain app'):
        MODE.write_text(mode)
        LOG.open('a').write(f'== {mode}\n')
        if 'cold' in mode:
            subprocess.run(['open', 'pwbprobe://cold'], check=False)
        elif 'app' in mode:
            subprocess.run(['open', str(APP)], check=False)
        else:
            subprocess.Popen([str(inside / 'MacOS' / 'probe')])
        time.sleep(7)
        LOG.open('a').write('-- a second link\n')
        subprocess.run(['open', 'pwbprobe://warm'], check=False)
        time.sleep(5)
        LOG.open('a').write('-- opened again\n')
        subprocess.run(['open', str(APP)], check=False)
        time.sleep(8)
        unresponsive()
        LOG.open('a').write('-- a third link, then quit\n')
        subprocess.run(['open', 'pwbprobe://third'], check=False)
        time.sleep(3)
        try:
            done = subprocess.run(['osascript', '-e', 'tell application id "org.example.probe" to quit'], timeout=12, capture_output=True, text=True)
            LOG.open('a').write(f'osascript {done.returncode} {done.stderr.strip()[:150]}\n')
        except subprocess.TimeoutExpired:
            LOG.open('a').write('osascript waits\n')
        time.sleep(2)
        subprocess.run(['pkill', '-f', 'mac_link_probe.py child']); time.sleep(3)
    print(LOG.read_text())

child() if sys.argv[1:] == ['child'] else parent()
