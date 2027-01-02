"""Desktop launch, commands for a running instance and the port conflict dialog.

A source login can start this module before the host is imported. Resolve the
host's launch settings and callbacks when the command is invoked. GUI, worker
and installer modules stay on their respective launch paths.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess

from . import control as desktop_control
from .control import QUIT_WAIT_S


def main(argv=None):
    """Start the browser GUI on resolved paths, with this process owning it.

    The interface is still the product's user interface and it is still a page
    in a browser; what this host adds is the part a page cannot be: closing the
    page leaves the background work alone, quitting stops it, a second launch
    reaches the one that is already running, and the login item exists only
    because the user turned it on.

    Every argument this host does not understand is passed on unchanged, so the
    browser and headless paths keep working exactly as before.
    """
    from .host import (
        CACHE_ENV, DATA_ENV, LOGS_ENV, DesktopHost, LayoutError, ensure_layout, frozen, resolve_layout, sys,
    )

    from . import link_handler
    argv, link = link_handler.split(sys.argv[1:] if argv is None else argv)
    given, environment = list(argv), dict(os.environ)
    # Resolve --data before taking the instance lock. Otherwise two folders
    # share one host, while its interface and journal point at different data.
    data_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    data_parser.add_argument('--data')
    options, host_argv = data_parser.parse_known_args(argv)
    if options.data is not None:
        os.environ[DATA_ENV] = str(Path(options.data).expanduser().resolve())
    argv = host_argv
    if argv and argv[0] in ('--print-paths', '--portable', '--update-notice', '--autostart',
                            '--autostart-status', '--status', '--quit', '--migrate-preview',
                            '--new-gateway-password'):
        return _host_command(argv)
    if any(token in ('-h', '--help', '--version') for token in argv):
        # `--help` and `--version` ask a question and change nothing, so they
        # must be answered whether or not the application is already running.
        # `__main__` routes `--data ... --help` here, because `--data` is one of
        # this host's own flags; without this a running instance swallowed the
        # question and answered "already running", which is a true sentence
        # about the wrong thing.  The parser prints and exits, so the lock is
        # never taken.
        from proxy_workbench.proxies.checks import engine as proxytool
        return proxytool.main(argv)
    from proxy_workbench.base import startup_help, vault as os_vault
    os_vault.disable_core_dumps()
    layout = resolve_layout()
    try:
        ensure_layout(layout)
    except LayoutError as exc:
        startup_help.tell(str(exc), quiet='--background' in argv)
        return 2
    if link and link_handler.by_helper():
        return link_handler.bring(layout, link, given, environment)
    os.environ.update({DATA_ENV: str(layout.data), CACHE_ENV: str(layout.cache), LOGS_ENV: str(layout.logs)})
    try:
        host = DesktopHost(layout, argv)
    except ValueError as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 2
    from .updates import self_update
    if self_update.wait_for_install(layout) and frozen():
        # This is still the program from before the exchange.
        return self_update.start_again([*given, *([link_handler.FLAG, link] if link else [])], environment)
    if not host.claim():
        if link and link_handler.hand_over(layout, link):
            return 0
        if (forwarded := host.forward()) >= 0:
            return forwarded
    updater = host.keep_updated()
    before = updater.before_start(quiet=host.background)
    if before is not None:
        host.release()
        return before([*given, *([link_handler.FLAG, link] if link else [])], environment)
    if link and link_handler.enabled(layout):
        link_handler.WAITING.put(link, told=False)          # The page that opens now asks about it.
    try:
        deferred = host.defer_to_interface()
        if deferred >= 0:
            return deferred
        # A first launch after handoff must see the exact stopped workspace.
        # The common GUI entry checks it before starting any workspace services.
        from .artifacts import first_launch_pending
        if not first_launch_pending(layout.data):
            host.announce_migration()
        host.start_platform()
        passed = host.gui_arguments()
        broken, result = False, 0
        try:
            if not host._quitting:
                with host.gui_handle():
                    from proxy_workbench.web import app as gui
                    if not host._quitting:
                        result = gui.main(['--data', str(layout.data), *passed])
        except Exception as exc:
            if not (broken := updater.broken(exc)):
                raise
            result = 1
        if (result in (None, 0) and host.quit_reason in ('menu', 'command', 'update')
                and getattr(host, '_finish_update', None) is None):     # The signed way installs by itself.
            updater.hold()
    finally:
        host.release()
    if host._handover_lease is not None and not updater.held:
        host._handover_lease.abort()
        host._handover_lease = None
    if broken:
        return self_update.start_again(given, environment, updater.place)
    # Only the normal return path reaches this point, after both listeners,
    # worker shutdown and release of the instance locks.
    if host.farewell is not None:
        return 0 if host.farewell.finish()['done'] else 1
    finish = getattr(host, '_finish_update', None)
    if finish is not None and result in (None, 0):
        return finish()
    if updater.held:
        # The page that asked for the update is still open and reloads itself.
        return updater.finish([*(item for item in given if item != '--no-browser'), '--no-browser'], environment)
    return result


def _host_command(argv):
    from proxy_workbench.base.branding import PRODUCT_VERSION
    from .host import (
        UPDATE_MANIFEST_ENV, DesktopError, UpdateError, autostart_status, control_request,
        describe_environment, find_update, legacy_data_roots, plan_migration, portable_root,
        read_instance, read_manifest, resolve_layout, schema_compatible, set_autostart,
        sys, tr, write_portable_marker,
    )

    command = argv[0]
    from proxy_workbench.base import vault as os_vault
    os_vault.disable_core_dumps()
    layout = resolve_layout()
    if command == '--print-paths':
        print(json.dumps(describe_environment(layout), ensure_ascii=sys.platform == 'win32', indent=2), flush=True)
        return 0
    if command == '--portable':
        try:
            marker = write_portable_marker(portable_root())
        except OSError as exc:
            print(tr(f'Не удалось включить portable mode: {exc}', f'Cannot enable portable mode: {exc}'),
                  file=sys.stderr, flush=True)
            return 2
        print(tr(f'Portable mode включён: {marker}', f'Portable mode enabled: {marker}'), flush=True)
        return 0
    if command == '--autostart-status':
        print(json.dumps(autostart_status(layout).as_dict(), ensure_ascii=sys.platform == 'win32',
                         indent=2), flush=True)
        return 0
    if command == '--autostart':
        if len(argv) != 2 or argv[1] not in ('on', 'off', 'true', 'false'):
            print(tr('Укажите --autostart on или --autostart off.',
                     'Use --autostart on or --autostart off.'), file=sys.stderr, flush=True)
            return 2
        wanted = argv[1] in ('on', 'true')
        try:
            status = set_autostart(layout, wanted)
        except (DesktopError, OSError) as exc:
            print(str(exc), file=sys.stderr, flush=True)
            return 2
        print(json.dumps(status.as_dict(), ensure_ascii=sys.platform == 'win32', indent=2), flush=True)
        return 0
    if command == '--migrate-preview':
        sources = legacy_data_roots(layout)
        print(json.dumps(dict(sources=[str(path) for path in sources],
                              plans=[plan_migration(layout, source=path).as_dict() for path in sources]),
                         ensure_ascii=False, indent=2), flush=True)
        return 0
    if command == '--status':
        running = read_instance(layout)
        if running is None:
            print(json.dumps(dict(running=False, data=str(layout.data)), ensure_ascii=False, indent=2),
                  flush=True)
            return 1
        answer = control_request(running.control, running.token, dict(action='status'))
        answer.pop('layout', None)
        print(json.dumps(answer, ensure_ascii=False, indent=2, default=str), flush=True)
        return 0 if answer.get('ok') else 2
    if command == '--quit':
        if '--for-setup' in argv:
            if sys.platform != 'win32' or len(argv) != 3 or argv[1] != '--for-setup' or not argv[2]:
                return 2
            return _quit_running(layout, reason='uninstall', expected_program=argv[2])
        if argv[1:] == ['--uninstall']:
            from . import link_handler
            link_handler.left_over(layout)          # Otherwise a click on a server link would look for a program that is gone.
            return _quit_running(layout, reason='uninstall')
        return _quit_running(layout, reason='command')
    if command == '--new-gateway-password':
        return _new_gateway_password(layout)
    location = os.environ.get(UPDATE_MANIFEST_ENV)
    if not location:
        print(tr(f'Укажите файл манифеста обновления или переменную {UPDATE_MANIFEST_ENV}.',
                 f'Pass an update manifest file or set {UPDATE_MANIFEST_ENV}.'), file=sys.stderr, flush=True)
        return 2
    try:
        manifest = read_manifest(location)
        notice = find_update(PRODUCT_VERSION, manifest)
        compatibility = schema_compatible(layout.data, manifest)
    except UpdateError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 2
    if notice is None:
        print(json.dumps(dict(current_version=PRODUCT_VERSION, available=False,
                              compatibility=compatibility.as_dict()), ensure_ascii=False, indent=2), flush=True)
        return 0
    print(json.dumps(dict(notice=notice.as_dict(), compatibility=compatibility.as_dict()),
                     ensure_ascii=False, indent=2), flush=True)
    return 0


def _quit_running(layout, *, timeout=QUIT_WAIT_S, reason='command', expected_program=None):
    """Ask the running instance to quit, and wait until it has let go of its folder.

    The menu bar's Quit item does the same over the same channel.  Windows has
    no menu bar and the GUI executable has no console, so without this command
    the only way to stop the application there was the Task Manager.  The
    uninstaller uses it too: files a running program holds cannot be removed.
    Nothing running is not an error - the wanted state already holds.
    """
    from .host import control_request, read_instance, sys, tr

    running = read_instance(layout)
    if running is None:
        print(tr('Приложение не запущено.', 'The application is not running.'), flush=True)
        return 0
    if expected_program is not None:
        # A ZIP copy can own the same profile while an antivirus holds the installed EXE.
        from .updates.self_install import _process
        try:
            image = _process(running.pid)
            if not image or not os.path.samefile(image[1], expected_program):
                return 2
        except (OSError, ValueError, OverflowError):
            return 2
    answer = control_request(running.control, running.token, dict(action='quit', reason=reason))
    if not desktop_control.will_quit(answer):
        print(tr(f'Приложение не ответило на запрос выхода: {answer.get("error") or answer}',
                 f'The application did not accept the quit request: {answer.get("error") or answer}'),
              file=sys.stderr, flush=True)
        return 2
    if desktop_control.wait_for_release(layout, timeout=timeout, read=read_instance):
        from .updates.self_update import wait_for_install
        wait_for_install(layout)        # A new version may be taking its place now.
        print(tr('Приложение закрыто.', 'The application has quit.'), flush=True)
        return 0
    print(tr(f'Приложение ещё не закрылось за {timeout:.0f} с.',
             f'The application has not quit within {timeout:.0f}s.'), file=sys.stderr, flush=True)
    return 2


def _new_gateway_password(layout):
    """Replace the saved password of the rotating proxy. The page shows it, a terminal keeps what it has printed."""
    from proxy_workbench.gateway import password as gateway_password
    from .host import control_request, interface_holder, read_instance, sys, tr

    running = read_instance(layout)
    if running is not None:
        answer = control_request(running.control, running.token, dict(action='gateway-password'))
        failed = '' if answer.get('ok') else str(answer.get('error') or answer)
    elif interface_holder(layout):
        failed = tr('Приложение уже запущено. Нажмите «Новый пароль» на странице шлюза.',
                    'The application is running. Choose New password on the gateway page.')
    else:
        try:
            gateway_password.renew(layout.data)
            failed = ''
        except OSError:
            failed = tr('Не удалось сохранить новый пароль. Проверьте доступ к папке данных.',
                        'Could not save the new password. Check access to the data folder.')
    if failed:
        print(failed, file=sys.stderr, flush=True)
        return 2
    print(tr('У ротирующего прокси новый пароль. Скопируйте его на странице шлюза.',
             'The rotating proxy has a new password. Copy it on the gateway page.'), flush=True)
    return 0


def choose_gui_port(message):
    """Offer an explicit retry or OS allocation before the browser UI exists.

    A missing desktop dialog leaves the CLI's instructions in force. Only
    the fixed labels and port number go to the OS, never the launch arguments.
    """
    from .host import sys, tr

    cancel = tr('Отмена', 'Cancel')
    retry = tr('Повторить', 'Retry')
    free = tr('Выбрать свободный порт', 'Choose an available port')
    try:
        if sys.platform == 'win32':
            import ctypes
            # MB_CANCELTRYCONTINUE | MB_ICONWARNING. Cancel is the default.
            hint = tr('«Продолжить» выберет свободный порт для этого запуска.',
                      'Continue selects an available port for this launch.')
            result = ctypes.windll.user32.MessageBoxW(None, message + '\n\n' + hint, 'Proxy Workbench', 0x36)
            return {2: 'cancel', 10: 'retry', 11: 'free'}.get(result)
        if sys.platform == 'darwin':
            script = """on run argv
                set choices to {item 2 of argv, item 3 of argv, item 4 of argv}
                try
                    return button returned of (display dialog (item 1 of argv) with title "Proxy Workbench" buttons choices default button 1 cancel button 1 with icon caution)
                on error number -128
                    return item 2 of argv
                end try
            end run"""
            command = ['/usr/bin/osascript', '-e', script, message, cancel, retry, free]
        elif sys.platform.startswith('linux') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            command = ['/usr/bin/zenity', '--list', '--title=Proxy Workbench', '--text=' + message,
                       '--hide-header', '--column=Action', '--cancel-label=' + cancel, retry, free]
        else:
            return None
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, encoding='utf-8', check=False)
        if not result.returncode:
            return {cancel: 'cancel', retry: 'retry', free: 'free'}.get(result.stdout.strip())
    except (OSError, UnicodeError, AttributeError):
        pass
    return None
