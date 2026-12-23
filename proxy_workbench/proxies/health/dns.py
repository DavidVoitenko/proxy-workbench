"""Offline comparison of an owner's DNS observations. Never resolve a name here."""
import re

from proxy_workbench.network.dns import lab
from proxy_workbench.base import route_policy


def _lab_report(document, approved):
    # The producer removes the names and addresses. A matching profile is
    # necessary to interpret case numbers but cannot authenticate the pairing.
    lab.validate_baseline_report(document)
    cases = lab.load_cases(approved)
    if len(cases) != len(document['transports']['udp']['cases']):
        raise ValueError
    results = []
    for index, case in enumerate(cases):
        transports = {}
        for name in lab.COMPARISON:
            row = document['transports'][name]['cases'][index]
            if (row['type'], row['expected_rcode'], row['expected_count']) != (
                    case.qtype, case.rcode, len(case.addresses)):
                raise ValueError
            counts = row['outcomes']
            addresses = counts.get('answer_mismatch', 0)
            if row['observed_rcodes'].get(case.rcode, 0) < row['matched'] + addresses:
                raise ValueError
            transports[name] = dict(matched=row['matched'], address_differences=addresses,
                                    inconclusive=row['attempts'] - addresses - row['matched'])
        results.append(dict(index=index, type=case.qtype, transports=transports))
    return dict(version=1, source='dns_lab_compare', finding='unknown', reason='anonymous_cases',
                rounds=document['rounds'], cases=results)


def _name(value):
    name = route_policy._host(value)
    if type(name) is not str or '.' not in name:
        raise ValueError
    return name


def _network(value):
    if type(value) is not str or not 1 <= len(value) <= 128 or not value.isprintable() or value != value.strip():
        raise ValueError
    return value


def _time(value):
    if type(value) not in (float, int) or not 0 < value < 2**53:
        raise ValueError
    return value


def _approvals(approved, host):
    views = approved['networks']
    if type(views) is not dict or not 1 <= len(views) <= 25:
        raise ValueError
    result = {}
    for key, view in views.items():
        if type(view) is not dict or view.keys() - {'A', 'AAAA', 'cnames'}:
            raise ValueError
        expected = {}
        for kind in lab.TYPES:
            if kind not in view:
                continue
            literals = view[kind]
            if type(literals) is not list or not 1 <= len(literals) <= lab.MAX_ADDRESSES:
                raise ValueError
            expected[kind] = frozenset(lab._address(item, kind) for item in literals)
        if not expected:
            raise ValueError
        if 'cnames' in view:
            if type(view['cnames']) is not list or len(view['cnames']) > 16:
                raise ValueError
            chain = tuple(map(_name, view['cnames']))
            if len(set((host, *chain))) != len(chain) + 1:
                raise ValueError
            expected['cnames'] = chain
        result[_network(key)] = expected
    return result


def _unknown(reason):
    return dict(finding='unknown', reason=reason)


def _records(records, host, kind):
    """Walk only the single linked chain rooted in the original question."""
    aliases, addresses, ttls = {}, {}, []
    for record in records:
        if type(record) is not dict or set(record) != {'name', 'type', 'TTL', 'data'}:
            raise ValueError
        owner, code, ttl = _name(record['name']), record['type'], record['TTL']
        if type(ttl) is not int or not 0 <= ttl < 2**31 or type(code) is not int:
            raise ValueError
        ttls.append(ttl)
        if code == 5:
            alias = _name(record['data'])
            if aliases.setdefault(owner, alias) != alias:
                raise ValueError
        elif code == lab.TYPES[kind]:
            addresses.setdefault(owner, set()).add(lab._address(record['data'], kind))
        else:
            raise ValueError
    current, chain = host, []
    while current in aliases:
        current = aliases.pop(current)
        if current == host or current in chain or len(chain) == 16:
            raise ValueError
        chain.append(current)
    if aliases or set(addresses) != {current} or len(addresses[current]) > lab.MAX_ADDRESSES:
        raise ValueError
    return addresses[current], tuple(chain), min(ttls)


def _compare(reply, kind, host, view, views):
    if reply is None:
        return _unknown('missing_reply')
    if (type(reply) is not dict or type(reply.get('Status')) is not int
            or not 0 <= reply['Status'] <= 15 or type(reply.get('TC')) is not bool):
        raise ValueError
    questions = reply.get('Question')
    if (type(questions) is not list or len(questions) != 1 or type(questions[0]) is not dict
            or set(questions[0]) != {'name', 'type'} or type(questions[0]['type']) is not int
            or questions[0]['type'] != lab.TYPES[kind] or _name(questions[0]['name']) != host):
        return _unknown('question_mismatch')
    if reply['TC']:
        return _unknown('truncated')
    if reply['Status']:
        return _unknown({2: 'servfail', 3: 'nxdomain', 5: 'refused'}.get(reply['Status'], 'response_error'))
    answers = reply.get('Answer', [])
    if type(answers) is not list or len(answers) > lab.MAX_RECORDS:
        raise ValueError
    if not answers:
        return _unknown('no_data')
    try:
        addresses, chain, ttl = _records(answers, host, kind)
    except ValueError:
        return _unknown('incomplete_or_conflicting_records')
    missing, extra = view[kind] - addresses, addresses - view[kind]
    alias = 'unchecked' if 'cnames' not in view else 'match' if chain == view['cnames'] else 'different'
    different = bool(missing or extra or alias == 'different')
    another = different and any(addresses == other.get(kind) and chain == other.get('cnames', chain)
                                for other in views.values())
    return dict(finding='different' if different else 'match', missing=len(missing), extra=len(extra),
                cname=alias, cname_hops=len(chain), ttl_s=ttl, matches_other_view=another)


def _history(document, approved, now):
    if (set(document) != {'version', 'history'} or type(document['history']) is not list
            or not 1 <= len(document['history']) <= 25 or type(approved) is not dict
            or set(approved) != {'version', 'name', 'valid_from', 'valid_until', 'networks'}
            or type(approved['version']) is not int or approved['version'] != 1):
        raise ValueError
    host = _name(approved['name'])
    start, end = _time(approved['valid_from']), _time(approved['valid_until'])
    if start >= end:
        raise ValueError
    views = _approvals(approved, host)
    rows, differences = [], {}
    previous_network = previous_at = None
    for index, entry in enumerate(document['history'], 1):
        if (type(entry) is not dict or entry.keys() - {'checked_at', 'network_id', 'job_id', 'A', 'AAAA'}
                or 'job_id' in entry and (type(entry['job_id']) is not str
                                          or not re.fullmatch('job-[0-9a-f]{16}', entry['job_id']))):
            raise ValueError
        at = _time(entry.get('checked_at'))
        if at > now or previous_at is not None and at <= previous_at:
            raise ValueError
        network = _network(entry.get('network_id'))
        changed = previous_network is not None and previous_network != network
        if changed:
            differences.clear()
        if not rows:
            origin = at
        row = dict(row=index, offset_s=at - origin, network_changed=changed)
        for kind in lab.TYPES:
            if network not in views:
                result = _unknown('unapproved_network')
            elif kind not in views[network]:
                result = _unknown('unapproved_family')
            elif not start <= at < end:
                result = _unknown('outside_approval')
            else:
                result = _compare(entry.get(kind), kind, host, views[network], views)
            # Do not count another copy during the first reply's TTL as a
            # second observation after expiry. Gaps do not establish recovery.
            if result['finding'] == 'different':
                if kind not in differences:
                    result['event'] = 'difference'
                elif at < differences[kind]:
                    result['event'] = 'within_ttl'
                else:
                    result['event'] = 'difference_after_ttl'
                if result['event'] != 'within_ttl':
                    differences[kind] = at + result['ttl_s']
            else:
                if result['finding'] == 'match' and kind in differences:
                    result['event'] = 'returned_to_match'
                differences.pop(kind, None)
            row[kind] = result
        rows.append(row)
        previous_at, previous_network = at, network
    return dict(version=1, source='dns_history', attribution='unknown', history=rows,
                network_changes=sum(row['network_changed'] for row in rows),
                possible_split_dns=any(row[kind].get('matches_other_view') for row in rows for kind in lab.TYPES))


def review(document, approved, *, now):
    """The owner supplies the independent approval in a separate local file."""
    if type(document) is not dict or type(document.get('version')) is not int or document['version'] != 1:
        raise ValueError
    if document.get('mode') == 'compare':
        return _lab_report(document, approved)
    return _history(document, approved, now)
