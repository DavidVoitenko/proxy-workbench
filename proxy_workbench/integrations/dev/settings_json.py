"""Small edits to Docker JSON and VS Code JSON with comments. Never serialize the whole file."""
import json
import re


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _invalid(_):
    raise ValueError


def _clean(text, comments):
    # Mask comments without moving any offsets, including those after a non-ASCII string.
    if comments:
        def mask(match):
            return match[0] if match[0].startswith('"') else ' ' * len(match[0])

        text = re.sub(r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/', mask, text)
        text = re.sub(r',(?=[ \r\n\t]*[}\]])', ' ', text)
    if not isinstance(json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid), dict):
        raise ValueError
    return text


def _space(text, at):
    return re.compile(r'[ \r\n\t]*').match(text, at).end()


def _member(text, start, key):
    """Locate a member at this level only. The decoder skips nested objects and arrays."""
    if text[start] != '{':
        raise ValueError
    decode = json.JSONDecoder().raw_decode
    at = _space(text, start + 1)
    previous = None
    while text[at] != '}':
        name, colon = decode(text, at)
        value = _space(text, _space(text, colon) + 1)
        _, end = decode(text, value)
        comma = _space(text, end)
        if name == key:
            return at, value, end, previous, comma
        if text[comma] != ',':
            break
        previous = comma
        at = _space(text, comma + 1)
    return None


def _edit(text, keys, value, comments, restoring):
    clean = _clean(text, comments)
    start = _space(clean, 0)
    for key in keys[:-1]:
        member = _member(clean, start, key)
        if not member:
            raise ValueError
        start = member[1]
    member = _member(clean, start, keys[-1])
    if not member:
        if restoring:
            raise ValueError
        insert = json.dumps(keys[-1]) + ': ' + value
        if clean[_space(clean, start + 1)] != '}':
            insert += ','
        return text[:start + 1] + insert + text[start + 1:], None

    at, begin, end, previous, comma = member
    old = text[begin:end]
    if value is not None:
        return text[:begin] + value + text[end:], old
    # Delete one separator. Leave comments next to the following member in place.
    if clean[comma] == ',':
        text = text[:comma] + text[comma + 1:]
    elif previous is not None:
        text = text[:previous] + text[previous + 1:]
        at, end = at - 1, end - 1
    else:
        trailing = re.match(r'\s*,', text[end:])
        if trailing:
            text = text[:end + trailing.end() - 1] + text[end + trailing.end():]
    return text[:at] + text[end:], old


def _proxy(raw):
    value = json.loads(raw)
    if not isinstance(value, str) or not re.fullmatch(r'[\w.:/\[\]-]*', value):
        raise ValueError


def _present(text, keys, comments):
    clean = _clean(text, comments)
    start = _space(clean, 0)
    for key in keys:
        if clean[start] != '{':
            return None
        member = _member(clean, start, key)
        if not member:
            return None
        start = member[1]
    return text[start:member[2]]


def change(tool, text, url, undo=None):
    """Return the new text and the undo record; with `undo`, the keys left because they are not ours now."""
    comments = tool == 'vscode'
    parents = [] if comments else ['proxies', 'default']
    values = {'http.proxy': url} if comments else {'httpProxy': url, 'httpsProxy': url}
    if not text and undo is None:
        text = '{}'
    saved, left = {}, []
    if undo is None:
        for index, key in enumerate(parents):
            clean = _clean(text, comments)
            node = json.loads(clean)
            for name in parents[:index]:
                node = node[name]
            if not isinstance(node, dict):
                raise ValueError
            if key not in node:
                text, _ = _edit(text, parents[:index + 1], '{}', comments, False)
                saved[key] = None
    for name, value in values.items():
        new = json.dumps(value)
        target = new if undo is None else undo[name]
        if target is not None:
            _proxy(target)
        if undo is not None and _present(text, [*parents, name], comments) != new:
            # The person removed or changed it since: it is theirs now.
            left.append((name, None if target is None else json.loads(target)))
            continue
        text, old = _edit(text, [*parents, name], target, comments, undo is not None)
        if undo is None and old is not None:
            _proxy(old)
        saved[name] = old
    if undo is not None:
        for index in reversed(range(len(parents))):
            if parents[index] in undo and _present(text, parents[:index + 1], comments) is not None:
                candidate, old = _edit(text, parents[:index + 1], None, comments, True)
                if old == '{}':
                    text = candidate
    _clean(text, comments)
    return text, saved if undo is None else left
