"""Exercise the real Linux AppIndicator tray in a loopback-only Wayland guest."""
import hashlib
import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

from verify_tray_linux import process, wait

WATCHER = 'org.kde.StatusNotifierWatcher'
PROPERTIES = 'org.freedesktop.DBus.Properties'
SNI = 'org.kde.StatusNotifierItem'
MENU = 'com.canonical.dbusmenu'


def pixels():
    from PIL import Image

    raw = subprocess.check_output(['grim', '-g', '0,0 48x40', '-t', 'ppm', '-'], timeout=5)
    with Image.open(io.BytesIO(raw)) as image:
        colors = image.getcolors(4096)
        # A blank Sway desktop can appear for a frame before Waybar draws.
        if len(colors) == 1 and colors[0][1] != (34, 34, 34):
            return 0, ''
        return len(colors), hashlib.sha256(image.tobytes()).hexdigest()[:16]


def exercise(home):
    from gi.repository import Gio, GLib
    from proxy_workbench.desktop import host as desktop
    from proxy_workbench.gateway import server as gateway

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def call(name, path, interface, method, signature, *args):
        return bus.call_sync(name, path, interface, method, GLib.Variant(signature, args),
                             None, Gio.DBusCallFlags.NONE, 3000, None).unpack()

    def registered():
        return call(WATCHER, '/StatusNotifierWatcher', PROPERTIES, 'Get', '(ss)',
                    WATCHER, 'RegisteredStatusNotifierItems')[0]

    def watcher():
        return call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                    'NameHasOwner', '(s)', WATCHER)[0]

    if watcher():
        raise RuntimeError('requires a private session bus without a pre-existing tray')
    layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
    panel = ('waybar', '-c', str(home / 'waybar'), '-s', str(home / 'style.css'))
    with process(*panel):
        wait('no watcher', watcher)
        if registered():
            raise RuntimeError('expected empty Waybar')
        empty = wait('expected a uniform panel', lambda: (p := pixels())[0] == 1 and p)
        print('empty panel', empty)
    wait('watcher remained', lambda: not watcher())

    with process(sys.executable, '-m', 'proxy_workbench', '--platform-tray', '--background',
                 '--data', str(layout.data)) as app:
        def status():
            instance = desktop.read_instance(layout)
            if instance:
                return desktop.control_request(instance.control, instance.token, dict(action='status'))
            if app.poll() is not None:
                raise RuntimeError('desktop exited early')
            return {}

        wait('desktop did not start', lambda: status().get('url'))
        wait('tray did not start', lambda: status()['tray']['started_at'])
        wait('tray did not settle', lambda: not status()['tray']['starting'], seconds=25)
        tray = status()['tray']
        if tray['running'] or 'StatusNotifier' not in tray['reason']:
            raise RuntimeError('expected missing watcher diagnostic')
        print('without panel', tray['reason'])

        def registration():
            wait('no watcher', watcher)
            item, = wait('no StatusNotifier registration', registered)
            wait('Desktop did not confirm tray', lambda: status()['tray']['running'])
            if status()['tray']['ready']['backend_module'] != 'pystray._appindicator':
                raise RuntimeError('unexpected backend')
            name, path = item.split('/', 1)
            props = call(name, '/' + path, PROPERTIES, 'GetAll', '(s)', SNI)[0]
            if props['Id'] != 'proxy-workbench' or props['Status'] != 'Active':
                raise RuntimeError('no active Workbench indicator')
            print('active StatusNotifier', item, props['Title'])
            return name, props['Menu'], item

        def click(label):
            def find():
                _, (_, _, items) = call(name, menu, MENU, 'GetLayout', '(iias)', 0, 1, [])
                return next((i for i, attrs, _ in items if attrs.get('label') == label
                             and attrs.get('enabled', True) and attrs.get('visible', True)), None)

            number = wait('missing menu action ' + label, find)
            print('DBusMenu', label)
            call(name, menu, MENU, 'Event', '(isvu)', number, 'clicked', GLib.Variant('i', 0), 0)

        def check_gateway(enabled):
            def matches():
                state = status()
                listener = state['gateway']
                if listener['running'] != enabled or listener.get('lan'):
                    return False
                if state['tray']['indicator'] != ('gateway' if enabled else 'idle'):
                    return False
                with socket.socket() as sock:
                    sock.settimeout(1)
                    connected = sock.connect_ex(('127.0.0.1', gateway.DEFAULT_PORT)) == 0
                return connected == enabled

            wait(f'expected gateway running={enabled}', matches)
            print('loopback gateway', enabled)

        with process(*panel):
            name, menu, item = registration()
            check_gateway(False)
            idle = wait('blank tray', lambda: (p := pixels())[0] > 16 and p)
            print('idle pixels', idle)
            click('Start local gateway')
            check_gateway(True)
            changed = wait('icon unchanged', lambda: (p := pixels())[0] > 16 and p != idle and p)
            if registered() != [item]:
                raise RuntimeError('expected one unchanged registration')
            print('gateway pixels', changed)
            click('Pause gateway')
            check_gateway(False)
            wait('idle icon not restored', lambda: pixels() == idle)
        wait('watcher remained', lambda: not watcher())
        wait('stale tray status', lambda: not status()['tray']['running'])
        print('watcher stopped, tray unavailable')
        with process(*panel):
            name, menu, item = registration()
            wait('icon not restored', lambda: pixels() == idle)
            click('Quit')
            if app.wait(timeout=10) or desktop.read_instance(layout):
                raise RuntimeError('Desktop did not exit cleanly')
            wait('stale registration', lambda: not registered())
            wait('stale icon', lambda: pixels() == empty)
            print('quit, exit 0, registration removed, empty panel restored')


def main():
    if (sys.platform != 'linux' or os.geteuid() == 0 or os.getenv('DISPLAY')
            or os.getenv('PYSTRAY_BACKEND') or os.getenv('WAYLAND_DISPLAY')
            or {name for _, name in socket.if_nameindex()} != {'lo'}):
        raise SystemExit('Requires a non-root, headless, loopback-only Linux guest.')
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.environ.update(HOME=tmp, XDG_CONFIG_HOME=str(home / '.config'),
                          XDG_DATA_HOME=str(home / 'data'), XDG_CACHE_HOME=str(home / 'cache'),
                          PROXY_WORKBENCH_SYSTEM_PROXY='0', GDK_BACKEND='wayland',
                          WLR_BACKENDS='headless', WLR_RENDERER='pixman', XDG_SESSION_TYPE='wayland',
                          WLR_LIBINPUT_NO_DEVICES='1', XDG_RUNTIME_DIR=tmp)
        config = home / 'sway'
        config.write_text('xwayland disable\noutput * mode 800x600\n')
        bar = home / 'waybar'
        bar.write_text('{"height":40,"modules-left":["tray"],"tray":{"icon-size":32}}')
        style = home / 'style.css'
        style.write_text('* {background: #222222; margin: 0; padding: 0;}')
        with process('sway', '-c', str(config)):
            display = wait('no Wayland socket', lambda: next(
                (p for p in home.glob('wayland-*') if p.is_socket()), None))
            os.environ['WAYLAND_DISPLAY'] = display.name
            # GTK's XEmbed backend can import successfully yet draw nothing here.
            reason = subprocess.check_output(
                [sys.executable, '-c', 'from proxy_workbench.desktop.platform_tray import PystrayBackend; '
                 'print(PystrayBackend().probe())'],
                env=dict(os.environ, PYSTRAY_BACKEND='gtk'), text=True, timeout=10)
            if 'Wayland' not in reason or 'AppIndicator' not in reason:
                raise RuntimeError('GTK/XEmbed should be rejected on native Wayland')
            print('GTK-only probe', reason.strip())
            exercise(home)
    print('WAYLAND_TRAY_PASS')


if __name__ == '__main__':
    main()
