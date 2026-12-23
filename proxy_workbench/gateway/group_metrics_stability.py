"""Offline working-address evidence. Budget readings never imply availability."""
import hashlib
import hmac
import json
import re


def observations(board, groups, key):
    """Private history extension, separate from the public budget textfiles."""
    source = board['working_source']
    result = dict(source=source, max_age_seconds=board['working_max_age_seconds'], groups={})
    for name, row in board['groups'].items():
        checked = row['working_checked_at']
        if checked is None or checked > board['generated_at']:
            # A small clock skew is acceptable on a badge, but not on a timeline.
            continue
        settings = {k: v for k, v in groups[name].items()
                    if k not in ('used_bytes', 'period_start', 'spent_until', 'name')}
        encoded = json.dumps(settings, sort_keys=True, separators=(',', ':')).encode('ascii')
        token = hmac.digest(key, b'group-metrics/settings/v1\0' + encoded, hashlib.sha256)
        result['groups'][name] = dict(settings=token.hex()[:32], working=row['working'], checked_at=checked)
    return result


def valid_observations(item):
    """Refuse an invalid extension without losing an otherwise readable budget."""
    data = item['observations']
    if (not isinstance(data, dict) or set(data) - {'break_before', 'break_after'} != {'source', 'max_age_seconds', 'groups'}
            or data.get('break_before', True) is not True or data.get('break_after', True) is not True
            or data['source'] not in ('file', 'publication')
            or type(data['max_age_seconds']) is not int or not 60 <= data['max_age_seconds'] <= 10**7
            or not isinstance(data['groups'], dict) or not data['groups'].keys() <= item['groups'].keys()):
        return False
    for row in data['groups'].values():
        if (not isinstance(row, dict) or set(row) != {'settings', 'working', 'checked_at'}
                or not isinstance(row['settings'], str) or not re.fullmatch('[a-f0-9]{32}', row['settings'])
                or type(row['working']) is not int or not 0 <= row['working'] < 2**53
                or (data['source'] == 'publication' and row['working'] == 0)
                or type(row['checked_at']) is not int or not 0 < row['checked_at'] <= item['t']
                or item['t'] - row['checked_at'] > data['max_age_seconds']):
            return False
    return True


def _reading(sample, name, now):
    if sample['snapshot'] not in ('ok', 'absent') or sample['t'] > now:
        return 'unusable', None
    if name not in sample['groups']:
        return 'group_absent', None
    row = sample.get('observations', {}).get('groups', {}).get(name)
    return ('unmeasured', None) if row is None else (None, row)


def _conditions(sample, name, row):
    data = sample['observations']
    budget = sample['groups'][name]
    return (data['source'], data['max_age_seconds'], row['settings'], budget['period'], budget['limit_bytes'])


def report(samples, name, start, gap, now):
    """Partition the recorded span. Only a new check can extend coverage."""
    unknown = dict.fromkeys(('gap', 'settings_changed', 'group_absent', 'unusable', 'unmeasured',
                             'unconfirmed', 'transition'), 0)
    span = samples[-1]['t'] - start
    result = dict(state='unknown', working=None, checked_at=None, start_at=start, end_at=samples[-1]['t'],
                  span_seconds=span, working_seconds=0, empty_seconds=0, unknown_seconds=span,
                  confirmed_seconds=0, coverage_percent=None, unknown_by_reason=unknown,
                  losses=0, repeat_losses=0, recoveries=0, last_empty_at=None, events=[])
    previous = samples[0]
    cursor = previous['t']
    # Preserve the unknown prefix if the reporting day begins inside a gap.
    unknown['gap' if cursor - start > gap else 'unconfirmed'] = cursor - start
    prior_error, prior = _reading(previous, name, now)
    if prior and prior['working'] == 0 and prior['checked_at'] >= start:
        result['last_empty_at'] = prior['checked_at']
    lost = False
    for sample in samples[1:]:
        error, row = _reading(sample, name, now)
        duration = sample['t'] - previous['t']
        reason = error or prior_error
        if (sample.get('observations', {}).get('break_before')
                or previous.get('observations', {}).get('break_after') or not duration):
            reason = 'unusable'
        elif duration > gap:
            reason = 'gap'
        elif not reason:
            step = row['checked_at'] - prior['checked_at']
            if _conditions(previous, name, prior) != _conditions(sample, name, row):
                reason = 'settings_changed'
            elif step < 0 or (step == 0 and prior != row):
                # A changed count at the same check time or a replay cannot
                # establish the starting state for a later recovery.
                reason = error = 'unconfirmed'
                row = None
            elif max(duration, step) > min(gap, sample['observations']['max_age_seconds']):
                reason = 'gap'
        if reason:
            # Close the preceding run. Never backfill its tail or the break
            # from a later check, even if a stale measurement reappears.
            unknown['unconfirmed'] += previous['t'] - cursor
            unknown[reason] += duration
            cursor = sample['t']
            lost = False
        elif row['checked_at'] > cursor:
            covered = row['checked_at'] - cursor
            before, after = prior['working'], row['working']
            if prior['checked_at'] < cursor:
                unknown['unconfirmed'] += covered
            elif bool(before) == bool(after):
                result['working_seconds' if after else 'empty_seconds'] += covered
            else:
                unknown['transition'] += covered
                event = 'recovery' if after else 'loss'
                result['events'].append(dict(event=event, previous_at=prior['checked_at'],
                                             checked_at=row['checked_at'], before=before, after=after))
                if after:
                    result['recoveries'] += 1
                else:
                    result['losses'] += 1
                    result['repeat_losses'] += int(lost)
                    lost = True
            cursor = row['checked_at']
        if row and row['working'] == 0 and row['checked_at'] >= start:
            result['last_empty_at'] = max(result['last_empty_at'] or 0, row['checked_at'])
        previous, prior_error, prior = sample, error, row

    unknown['unconfirmed'] += previous['t'] - cursor
    if (prior and not previous['observations'].get('break_after') and 0 <= now - previous['t'] <= gap
            and now - prior['checked_at'] <= previous['observations']['max_age_seconds']):
        result.update(state='working' if prior['working'] else 'empty',
                      working=prior['working'], checked_at=prior['checked_at'])
    confirmed = result['working_seconds'] + result['empty_seconds']
    result.update(confirmed_seconds=confirmed, unknown_seconds=sum(unknown.values()),
                  coverage_percent=100 * confirmed // span if span else None)
    return result


def prometheus(trends, prefix):
    """Expose gauges over the recorded span. No per-event labels or host data."""
    lines = []
    for field, help_text in (
            ('working', 'Fresh working address count, absent when unknown.'),
            ('checked_at', 'Unix time of the fresh working count.'),
            ('losses', 'Observed transitions from a positive count to zero.'),
            ('repeat_losses', 'Additional losses in uninterrupted sequences.'),
            ('recoveries', 'Observed transitions from zero to a positive count.'),
            ('working_seconds', 'Seconds bracketed by positive checks.'),
            ('empty_seconds', 'Seconds bracketed by zero checks.'),
            ('unknown_seconds', 'Seconds without comparable matching checks.')):
        metric = prefix + 'stability_' + ('checked_timestamp_seconds' if field == 'checked_at' else field)
        values = [(name, entry['stability'][field]) for name, entry in trends['groups'].items()
                  if entry['stability'][field] is not None]
        if values:
            lines.extend((f'# HELP {metric} {help_text}', f'# TYPE {metric} gauge'))
            lines.extend(f'{metric}{{group="{name}"}} {value}' for name, value in values)
    return '\n'.join(lines) + '\n'
