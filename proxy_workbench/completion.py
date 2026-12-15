"""Generate static shell completions. No Workbench processes run on Tab."""
from __future__ import annotations

import argparse
import json
import re
import sys

from .i18n import tr, utf8_output


_SHELLS = ('bash', 'zsh', 'fish', 'powershell')
_MAX_INPUT = 64 * 1024
# Script literals are deliberately limited, even for an explicitly supplied list.
_NAME = re.compile(r'[^\W_][\w-]{0,31}')
_PRIVATE = re.compile(r'(?i)secret|token|password|passwd|bearer|auth|api[-_]?key|^(?:pwk|sk|wbk)[_-]')


def _names(stream):
    from .route_policy import unique_fields
    raw = stream.buffer.read(_MAX_INPUT + 1) if hasattr(stream, 'buffer') else stream.read(_MAX_INPUT + 1)
    if len(raw) > _MAX_INPUT:
        raise ValueError
    doc = json.loads(raw, object_pairs_hook=unique_fields)
    if not isinstance(doc, dict) or set(doc) - {'collections', 'pools', 'profiles'}:
        raise ValueError
    for entries in doc.values():
        if not isinstance(entries, list) or len(entries) > 256:
            raise ValueError
        for word in entries:
            if not isinstance(word, str) or not _NAME.fullmatch(word) or _PRIVATE.search(word):
                raise ValueError
    return doc


def _grammar(names):
    from . import apiv1, diagnostics, doctor, doctor_explain, proxytool, i18n

    cli = proxytool.parser(defaults=False)
    verbs = next(action.choices for action in cli._actions if action.dest == 'command')
    values = set()
    table = {'root': [*verbs, 'sources', 'gui', 'completion']}

    def flags(parser):
        result = []
        for action in parser._actions:
            if action.nargs != 0:
                values.update(action.option_strings)
            if action.help == argparse.SUPPRESS:
                continue
            for flag in action.option_strings:
                result.append(flag)
                if action.choices:
                    table['value/' + flag] = [v for v in action.choices if v]
        return result

    table['flags'] = flags(cli)
    table['flags/doctor'] = flags(doctor.parser())
    table['flags/gui'] = ('-h --help --version --data --port --no-browser --api-port --no-api '
                          '--gateway-port --gateway-host --gateway-interface --gateway-token --no-gateway --lan').split()
    values.update(('--gateway-host', '--gateway-interface'))
    table['flags/completion'] = ['-h', '--help', '--names-stdin']
    codes = set(diagnostics.CODES) | set(i18n.CODES) | set(doctor_explain._ALIASES) | set(apiv1.MESSAGES)
    codes.update(('PORT_UNAVAILABLE', 'DATABASE_VERSION', 'DATABASE_BUSY', 'DEPENDENCY_MISSING', 'DISK_LOW',
                  'E_DATA_WRITE', 'E_DATA_READ', 'DEADLINE_EXCEEDED', 'STARTUP_ACCESS_DENIED'))
    table['value/--explain'] = [code for code in codes
                               if re.fullmatch('[A-Z0-9_]+', code) and doctor_explain.explain(code)]
    # Management actions are positional items rather than argparse subparsers.
    actions = {
        'source': proxytool.SOURCE_SUBCOMMANDS, 'sources': proxytool.SOURCE_SUBCOMMANDS,
        'pool': proxytool.POOL_SUBCOMMANDS, 'completion': _SHELLS,
        'profile': ('list', 'show'), 'geo': ('status',), 'preset': ('list', 'search'),
        'schedule': ('list', 'add', 'remove', 'delete', 'enable', 'disable', 'next'),
        'backup': ('create', 'now', 'list', 'verify', 'preview', 'restore', 'rollback', 'retention', 'cleanup', 'rebind'),
        'diagnose': ('funnel', 'zero', 'health', 'control', 'bundle'),
        'import': ('preview', 'commit', 'list'),
        'api-key': ('bootstrap', 'init', 'list', 'create', 'rotate', 'revoke', 'disable', 'enable', 'delete'),
    }
    for verb, actions_for_verb in actions.items():
        table['after/' + verb] = actions_for_verb
    for flag in ('--collection', '--scope-collection'):
        table['value/' + flag] = names.get('collections', ())
    table['value/--profile-id'] = names.get('profiles', ())
    table['name/profile'] = table['arg/profile/show'] = names.get('profiles', ())
    table['name/pool'] = names.get('pools', ())
    for sub in set(proxytool.POOL_SUBCOMMANDS) - {'list', 'create', 'watch'}:
        table['arg/pool/' + sub] = names.get('pools', ())

    # Never interpolate help text, defaults, paths or arbitrary choice syntax.
    for words in [values, *table.values()]:
        if any(not isinstance(word, str) or not re.fullmatch(r'[\w-]+', word) for word in words):
            raise ValueError
    return sorted(values), {key: sorted(set(words)) for key, words in sorted(table.items())}


# Both shells expose a token array. Never reparse COMP_LINE or BUFFER.
_POSIX = r"""_proxy_workbench_complete() {
    local cur word verb='' sub='' expect='' key='' head='' item
    local -a candidates matches
    @START@
    for word in "@WORDS@"; do
        if [[ -n $expect ]]; then
            [[ $word == '=' ]] || expect=''
            continue
        fi
        case "$word" in
            --) return 0 ;;
            @VALUES@) expect=$word ;;
            -*) ;;
            *) if [[ -z $verb ]]; then verb=$word
               elif [[ -z $sub ]]; then sub=$word
               else sub=_; fi ;;
        esac
    done
    if [[ -z $expect && $cur == --*=* ]]; then
        expect=${cur%%=*}
        head="$expect="
        @BREAKS@
        cur=${cur#*=}
    fi
    if [[ $expect == --name ]]; then key="name/$verb"
    elif [[ -n $expect ]]; then key="value/$expect"
    elif [[ $cur == -* || -n $verb ]]; then
        case "$verb" in
            doctor|gui|completion) key="flags/$verb" ;;
            *) key=flags ;;
        esac
        if [[ $cur != -* ]]; then
            case "$verb/$sub" in
                @ACTIONS@) key="after/$verb" ;;
                @ARGS@) key="arg/$verb/$sub" ;;
            esac
        fi
    else key=root; fi
    case "$key" in
@TABLE@
        *) return 0 ;;
    esac
    matches=()
    for item in "${candidates[@]}"; do
        if [[ $item == "$cur"* ]]; then matches+=("$head$item"); fi
    done
    @FINISH@
}
@REGISTER@
"""


_FISH = r"""function __proxy_workbench_complete
    set -l tokens (commandline -opc)
    set -e tokens[1]
    set -l cur (commandline -ct)
    set -q cur[1]; or set cur ''
    set -l verb ''
    set -l sub ''
    set -l expect ''
    set -l head ''
    set -l key root
    for word in $tokens
        if test -n "$expect"
            set expect ''
            continue
        end
        switch "$word"
            case '--'
                return
            case @VALUES@
                set expect "$word"
            case '-*'
                continue
            case '*'
                if test -z "$verb"
                    set verb "$word"
                else if test -z "$sub"
                    set sub "$word"
                else
                    set sub _
                end
        end
    end
    if test -z "$expect"; and string match -q -- '--*=*' "$cur"
        set -l parts (string split -m 1 '=' -- "$cur")
        set expect "$parts[1]"
        set head "$expect="
    end
    if test "$expect" = --name
        set key "name/$verb"
    else if test -n "$expect"
        set key "value/$expect"
    else if test -n "$verb"; or string match -q -- '-*' "$cur"
        set key flags
        if contains -- "$verb" doctor gui completion
            set key "flags/$verb"
        end
        if not string match -q -- '-*' "$cur"
            switch "$verb/$sub"
                case @ACTIONS@
                    set key "after/$verb"
                case @ARGS@
                    set key "arg/$verb/$sub"
            end
        end
    end
    set -l candidates
    switch "$key"
@TABLE@
    end
    for item in $candidates
        printf '%s\n' "$head$item"
    end
end
complete -c proxy-workbench -f -a '(__proxy_workbench_complete)'
"""


_POWERSHELL = r"""Register-ArgumentCompleter -Native -CommandName proxy-workbench,proxy-workbench.exe,proxy-workbench-cli.exe -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)
    $wordToComplete = [string]$wordToComplete
    $values = @(@VALUES@)
    $table = @{
@TABLE@
    }
    $verb = $sub = $expect = $head = ''
    foreach ($node in ($commandAst.CommandElements | Select-Object -Skip 1)) {
        if ($node.Extent.EndOffset -gt ($cursorPosition - $wordToComplete.Length)) { break }
        $word = $node.Extent.Text
        if ($expect) { $expect = ''; continue }
        if ($word -eq '--') { return }
        if ($values -ccontains $word) { $expect = $word; continue }
        if ($word.StartsWith('-')) { continue }
        if (!$verb) { $verb = $word } elseif (!$sub) { $sub = $word } else { $sub = '_' }
    }
    if (!$expect -and $wordToComplete -cmatch '^(--[a-z0-9-]+)=(.*)$') {
        $expect = $Matches[1]
        $head = "$expect="
        $wordToComplete = $Matches[2]
    }
    $key = 'root'
    if ($expect -eq '--name') { $key = "name/$verb" }
    elseif ($expect) { $key = "value/$expect" }
    elseif ($verb -or $wordToComplete.StartsWith('-')) {
        $key = 'flags'
        if ($table.ContainsKey("flags/$verb")) { $key = "flags/$verb" }
        if (!$wordToComplete.StartsWith('-')) {
            if (!$sub -and $table.ContainsKey("after/$verb")) { $key = "after/$verb" }
            elseif ($table.ContainsKey("arg/$verb/$sub")) { $key = "arg/$verb/$sub" }
        }
    }
    foreach ($item in $table[$key]) {
        if ($item.StartsWith($wordToComplete, [StringComparison]::Ordinal)) {
            [System.Management.Automation.CompletionResult]::new(
                "$head$item", $item, [System.Management.Automation.CompletionResultType]::ParameterValue, $item)
        }
    }
}
"""


def _literals(words, sep=' '):
    # Quoted even after validation so Zsh global aliases cannot expand them.
    return sep.join(f"'{word}'" for word in words)


def render(shell, names=None):
    """Emit a self-contained script. All variable tokens come from the shell at completion time."""
    values, table = _grammar(names or {})
    actions = [key.removeprefix('after/') + '/' for key in table if key.startswith('after/')]
    args = [key.removeprefix('arg/') for key in table if key.startswith('arg/')]
    if shell == 'powershell':
        rows = [f"        '{key}' = @({_literals(words, ', ')})" for key, words in table.items()]
        return _POWERSHELL.replace('@VALUES@', _literals(values, ', ')).replace('@TABLE@', '\n'.join(rows))
    if shell == 'fish':
        script = _FISH
        rows = [f"        case '{key}'\n            set candidates {_literals(words)}" for key, words in table.items()]
        sep = ' '
    elif shell in ('bash', 'zsh'):
        if shell == 'bash':
            start = 'COMPREPLY=()\n    cur=${COMP_WORDS[COMP_CWORD]}'
            words = '${COMP_WORDS[@]:1:COMP_CWORD-1}'
            # Bash 3 can keep the option in COMP_WORDS while Readline
            # replaces only the part after the word break.
            breaks = 'if [[ $COMP_WORDBREAKS == *=* ]]; then head=""; fi'
            finish = 'COMPREPLY=("${matches[@]}")'
            register = 'complete -F _proxy_workbench_complete proxy-workbench'
        else:
            start = 'emulate -L zsh\n    cur=${words[CURRENT]}'
            words = '${words[@]:1:$((CURRENT-2))}'
            breaks = ''
            finish = 'if (( ${#matches[@]} )); then compadd -- "${matches[@]}"; fi'
            register = 'compdef _proxy_workbench_complete proxy-workbench'
        script = _POSIX.replace('@START@', start).replace('@WORDS@', words).replace(
            '@FINISH@', finish).replace('@REGISTER@', register).replace('@BREAKS@', breaks)
        rows = [f"        '{key}') candidates=({_literals(words)}) ;;" for key, words in table.items()]
        sep = '|'
    else:
        raise ValueError
    return script.replace('@VALUES@', _literals(values, sep)).replace('@ACTIONS@', _literals(actions, sep)).replace(
        '@ARGS@', _literals(args, sep)).replace('@TABLE@', '\n'.join(rows))


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(prog='proxy-workbench completion', allow_abbrev=False, exit_on_error=False)
    parser.add_argument('shell', nargs='?', choices=_SHELLS)
    parser.add_argument('--names-stdin', action='store_true',
                        help=tr('прочитать JSON со списком публичных имён из stdin',
                                'read a JSON list of approved public names from stdin'))
    try:
        args, extra = parser.parse_known_args(argv)
        if extra or not args.shell:
            raise ValueError
        names = _names(sys.stdin) if args.names_stdin else {}
        print(render(args.shell, names), end='')
    except (argparse.ArgumentError, OSError, ValueError, RecursionError):
        print(tr('Проверьте оболочку и список имён. См. completion --help.',
                 'Check the shell and public names list. See completion --help.'), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
