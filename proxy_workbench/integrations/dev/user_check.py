"""Fixed offline checks. Never pass a home or project configuration to a child."""
from pathlib import Path
import shutil
import subprocess
import tempfile


_SEARCH = '/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'


def _check(item, port, work):
    tool, settings = item['tool'], item['settings']
    endpoint = f'http://127.0.0.1:{port}'
    env = dict(PATH=_SEARCH, HOME=work, XDG_CONFIG_HOME=work, XDG_CACHE_HOME=work,
               XDG_CONFIG_DIRS=work, LC_ALL='C', TMPDIR=work)
    path = Path(work) / 'settings'
    if tool == 'git':
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                   GIT_CEILING_DIRECTORIES=str(Path(work).parent), GIT_TERMINAL_PROMPT='0')
        args = ['git', 'config', '--file', str(path), '--no-includes', '--get', 'http.proxy']
    elif tool == 'pip':
        env.update(PIP_CONFIG_FILE=str(path), PIP_NO_INPUT='1', PIP_DISABLE_PIP_VERSION_CHECK='1',
                   PYTHONNOUSERSITE='1', PYTHONSAFEPATH='1')
        args = ['pip3' if shutil.which('pip3', path=_SEARCH) else 'pip', 'config', 'list']
    elif tool == 'npm':
        (Path(work) / 'package.json').write_text('{}')
        env.update(npm_config_update_notifier='false', npm_config_cache=work + '/cache',
                   npm_config_userconfig=str(path), npm_config_globalconfig=work + '/empty')
        args = ['npm', '--offline', '--ignore-scripts', 'config', 'get', 'proxy', 'https-proxy']
    elif tool == 'apt':
        # apt-config still reads system parts unless redirected early by APT_CONFIG.
        settings = 'Dir::Etc::parts "-";\nDir::Etc::main "-";\n' + settings
        env.update(APT_CONFIG=str(path))
        args = ['apt-config', 'dump']
    elif tool == 'gradle':
        path = Path(work) / 'gradle.properties'
        # Java may derive user.home from the account database even with HOME set.
        # The launcher starts in work. Keep untrusted path text out of JVM options.
        env.update(GRADLE_USER_HOME=work, JAVA_OPTS='-Duser.home=. -Djava.io.tmpdir=.')
        args = ['gradle', '--offline', '--no-daemon', '--version']
    elif tool == 'docker':
        path = Path(work) / 'config.json'
        env.update(DOCKER_CONFIG=work)
        args = ['docker', '--version']
    else:
        raise ValueError
    program = shutil.which(args[0], path=_SEARCH)
    if not program:
        return 'missing'
    path.write_text(settings, encoding='utf-8')
    result = subprocess.run([program, *args[1:]], cwd=work, env=env, shell=False, timeout=10,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding='utf-8', errors='replace')
    if result.returncode:
        return 'failed'
    output = result.stdout.strip()
    lines = output.splitlines()
    if tool == 'git':
        loaded = output == endpoint
    elif tool == 'pip':
        loaded = f"global.proxy='{endpoint}'" in lines
    elif tool == 'npm':
        loaded = all(f'{key}={endpoint}' in lines for key in ('proxy', 'https-proxy'))
    elif tool == 'apt':
        loaded = all(f'Acquire::{scheme}::Proxy "{endpoint}";' in lines for scheme in ('http', 'https'))
    else:
        # Gradle property evaluation needs a build. Docker defaults are consumed
        # on container creation. Do not claim either command observed the route.
        return 'version' if ('Gradle ' if tool == 'gradle' else 'Docker version ') in output else 'failed'
    return 'config' if loaded else 'failed'


def run(profile, tool=None):
    if tool is not None and tool not in profile['tools']:
        raise ValueError
    checks = []
    for item in profile['preview']:
        if tool is not None and item['tool'] != tool:
            continue
        if item.get('session', 'active') != 'active':
            checks.append(dict(tool=item['tool'], result=item['session'], ok=False))
            continue
        try:
            with tempfile.TemporaryDirectory(prefix='pwb-setting-') as work:
                result = _check(item, profile['port'], work)
        except (OSError, subprocess.TimeoutExpired):
            result = 'failed'
        checks.append(dict(tool=item['tool'], result=result, ok=result in ('config', 'version')))
    return dict(profile, checks=checks,
                executed=any(row['result'] not in ('missing', 'unset', 'conflict') for row in checks),
                state='checked' if all(row['ok'] for row in checks) else 'failed')
