"""Edit only simple, unambiguous user settings, preserving comments and line endings."""
import configparser
import re
import tomllib

from . import user_profile


def _template(tool, port):
    if tool == 'cargo':
        return ['[http]', f'proxy = "http://127.0.0.1:{port}"']
    return user_profile._settings(tool, port, None).splitlines()


def _validate(tool, text):
    if '\x00' in text or re.search(r'\\[ \t]*(?:\r?\n|$)', text):
        raise ValueError
    if tool == 'cargo':
        config = tomllib.loads(text)
        if 'http' in config and not isinstance(config['http'], dict):
            raise ValueError
        if '"""' in text or "'''" in text:
            raise ValueError
    if tool == 'pip':
        try:
            parser = configparser.RawConfigParser()
            parser.read_string(text)
            if parser.has_option('global', 'proxy') and '\n' in parser.get('global', 'proxy'):
                raise ValueError
        except configparser.Error:
            raise ValueError from None


def _scan(tool, lines, section, keys):
    inside, header = not section, None
    found = {}
    seen_section = False
    for number, line in enumerate(lines):
        body = line.strip()
        if not body or body.startswith(('#', ';')) or tool == 'gradle' and body.startswith('!'):
            continue
        if section and body.startswith('['):
            match = re.fullmatch(r'\[([^\]]+)\]\s*(?:[#;].*)?', body)
            if not match:
                raise ValueError
            seen_section = True
            name = match[1]
            inside = name.lower() == section if tool == 'git' else name == section
            if inside:
                if header is not None:
                    raise ValueError
                header = number
            continue
        if tool == 'cargo' and not inside:
            continue
        if tool == 'git' and (not re.fullmatch(r'[A-Za-z][\w-]*(?:\s*=.*)?', body)
                              or body.count('"') % 2):
            raise ValueError
        if section and not inside:
            if not seen_section:
                raise ValueError
            continue
        if tool == 'cargo' and not re.match(r'[\w-]+\s*=', body):
            raise ValueError
        match = re.match(r'\s*([^=:\s]+)\s*[=:][ \t]*', line)
        if not match:
            if tool == 'git' and body.lower() != 'proxy':
                continue
            raise ValueError
        key = match[1] if tool in ('gradle', 'cargo') else match[1].lower()
        if key in keys:
            if key in found or tool == 'pip' and line[0].isspace():
                raise ValueError
            value = line[match.end():].rstrip()
            if tool in ('git', 'cargo', 'npm'):
                value = re.split(r'[;#]', value, 1)[0].rstrip()
            found[key] = (number, match.end(), match.end() + len(value))
    return header, found


def _simple(value):
    return re.fullmatch(r"""(["']?)[\w.:/\[\]-]*\1""", value)


def change(tool, text, port, undo=None):
    _validate(tool, text)
    template = _template(tool, port)
    section = template.pop(0)[1:-1] if template[0].startswith('[') else None
    keys = {line.partition('=')[0].strip(): line for line in template}
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines(keepends=True)
    header, found = _scan(tool, lines, section, keys)
    saved, missing, left = {}, [], []
    for key, setting in keys.items():
        new = setting.partition('=')[2].strip()
        if key not in found:
            if undo is not None:
                left.append((key, undo['values'].get(key)))
                continue
            missing.append(setting)
            continue
        number, start, end = found[key]
        line = lines[number]
        old = line[start:end]
        if undo is None:
            # Never copy user info, arbitrary commands or other settings to the journal.
            if not _simple(old):
                raise ValueError
            saved[key] = old
        elif old != new or key not in undo['values'] and line.rstrip('\r\n') != setting:
            # Changed by the person since: it is theirs now.
            left.append((key, undo['values'].get(key)))
            continue
        elif key not in undo['values']:
            lines[number] = ''
            continue
        else:
            new = undo['values'][key]
            if not _simple(new):
                raise ValueError
        lines[number] = line[:start] + new + line[end:]

    if undo is None:
        created = bool(section and header is None)
        if created:
            missing.insert(0, f'[{section}]')
        pos = len(lines) if header is None else header + 1
        joined = bool(missing and pos and not lines[pos - 1].endswith('\n'))
        if missing:
            lines.insert(pos, (newline if joined else '') + ''.join(line + newline for line in missing))
        record = dict(values=saved, section=created, joined=joined)
    else:
        record = undo
        if undo['section'] and header is not None:
            tail = ''.join(lines[header + 1:])
            if (not tail or tail.lstrip().startswith('[')) and lines[header].strip() == f'[{section}]':
                lines[header] = ''
        if undo['joined'] and lines and not lines[-1]:
            result = ''.join(lines)
            if result.endswith(newline):
                lines = [result[:-len(newline)]]
    result = ''.join(lines)
    _validate(tool, result)
    if tool == 'cargo' and undo is None and tomllib.loads(result)['http']['proxy'] != f'http://127.0.0.1:{port}':
        raise ValueError
    return result, record if undo is None else left
