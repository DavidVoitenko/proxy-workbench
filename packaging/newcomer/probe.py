"""Why does Wikipedia refuse the application on Linux, and what does the switch of GNOME say? Reads and prints, changes nothing."""
import asyncio
import http.client
import os
from pathlib import Path
import ssl
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
CHROME = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'
OWN = 'ProxyWorkbench (https://github.com/DavidVoitenko/proxy-workbench)'


def ask(agent, change, method='GET'):
    context = ssl.create_default_context()
    context.set_alpn_protocols(['http/1.1'])
    change(context)
    link = http.client.HTTPSConnection('www.wikipedia.org', timeout=15, context=context)
    try:
        link.putrequest(method, '/', skip_accept_encoding=True)
        for name, value in {'User-Agent': agent, 'Accept': '*/*', 'Accept-Encoding': 'identity'}.items():
            if value:
                link.putheader(name, value)
        link.endheaders()
        reply = link.getresponse()
        body = reply.read(3000).decode('utf-8', 'replace')
        return reply.status, link.sock and link.sock.cipher() if link.sock else '', ' '.join(body.split())[:260] if reply.status != 200 else ''
    except Exception as exc:
        return type(exc).__name__, str(exc)[:120], ''
    finally:
        link.close()


print('PYTHON', sys.version.split()[0], sys.executable, ssl.OPENSSL_VERSION)
context = ssl.create_default_context()
print('CIPHERS', len(context.get_ciphers()), [item['name'] for item in context.get_ciphers()][:8], context.minimum_version, context.options)
variants = {'default': lambda c: None, 'ciphers DEFAULT': lambda c: c.set_ciphers('DEFAULT'), 'ciphers ECDHE only': lambda c: c.set_ciphers('ECDHE+AESGCM:ECDHE+CHACHA20'),
            'no ALPN': lambda c: c.set_alpn_protocols([]), 'both ALPN': lambda c: c.set_alpn_protocols(['h2', 'http/1.1'])}
for name, change in variants.items():
    try:
        print('WIKI', name, '| Mozilla/5.0', ask('Mozilla/5.0', change))
    except Exception as exc:
        print('WIKI', name, type(exc).__name__, exc)
for name, agent in (('Chrome', CHROME), ('own name', OWN), ('none', None), ('curl', 'curl/8.5.0'), ('Python', 'Python-urllib/3.14')):
    print('WIKI default |', name, ask(agent, variants['default']))
if '--gnome' in sys.argv:
    print('ENV', {key: value for key, value in os.environ.items() if key.startswith(('XDG', 'DBUS', 'GSETTINGS', 'DCONF', 'GIO')) or key == 'HOME'})
    from proxy_workbench.network import system_proxy_gnome as gnome, system_proxy_runtime as runtime
    for name, step in (('scope', gnome._desktop_scope), ('bindings', gnome._bindings), ('settings', lambda: {key: node.props.path for key, node in gnome._settings(gnome._bindings()).items()}),
                       ('read', lambda: gnome.DesktopOperations().read()), ('write_supported', lambda: gnome.DesktopOperations().write_supported)):
        try:
            print('GNOME', name, step())
        except Exception as exc:
            print('GNOME', name, 'FAILED', type(exc).__name__, exc)
            traceback.print_exc()
    # The switch of an AppImage, which has no bindings: the same bytes as GLib, then one real change and the way back.
    from gi.repository import GLib
    target = {'/system/proxy/' + key.replace('.', '/'): value for key, value in gnome.DesktopGNOME.target(40123).items()}
    for changes in (target, dict.fromkeys(target), {'/a': 'x'}, {'/a': True, '/b': None, '/c': 70000}, {f'/key/{number}': 'x' * number for number in range(300)}):
        theirs = GLib.Variant('a{smv}', {key: value if value is None else GLib.Variant({bool: 'b', int: 'i', str: 's'}[type(value)], value) for key, value in sorted(changes.items())})
        print('GNOME changeset of', len(changes), 'keys as GLib packs it:', gnome._changeset(changes) == theirs.get_data_as_bytes().get_data())
    commands = gnome.CommandOperations()
    print('GNOME commands: supported', commands.write_supported)
    before = commands.read()
    print('GNOME commands: read', before, 'the bindings read', gnome.DesktopOperations().read())
    print('GNOME commands: on', commands.compare_exchange(before, gnome.DesktopGNOME.target(40123)), gnome.DesktopOperations().read().fields)
    print('GNOME commands: off', commands.compare_exchange(commands.read(), before.fields), gnome.DesktopOperations().read().fields)
    from proxy_workbench.unblock.connection import runtime as open_internet
    manager = open_internet._Manager(None, runtime.default_dir(), *runtime.native())
    print('MANAGER', manager.status())
