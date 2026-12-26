"""Read the headless AppImage probe from an isolated Linux container."""
import json
from pathlib import Path
import re
import sys

import ci_appimage

LIMIT = 1 << 20
PROFILE = Path('/tmp/home/Workbench.AppImage.profile')


def diagnose(log):
    text = log.decode('utf-8', 'replace')
    glibc = re.search(r'GLIBC_[0-9.]{1,12}', text)
    if glibc:
        return f'This system needs a newer C library ({glibc[0]}).'
    missing = re.search(r'([A-Za-z0-9_+.-]{1,90}\.so(?:\.[0-9.]+)?): (?:cannot open|not found)', text)
    if missing:
        return f'Missing shared library {missing[1]}.'
    if 'Permission denied' in text or 'failed to map segment' in text:
        return 'Check execute permission on the AppImage and its temporary folder.'
    if 'No space left' in text:
        return 'Free space in the temporary folder for the unpacked program.'
    if 'FUSE' in text:
        return 'FUSE is unavailable. Use APPIMAGE_EXTRACT_AND_RUN=1.'
    if 'not found' in text or 'No such file' in text:
        return 'Check the system loader, /bin/sh and the basic command line tools.'
    return 'The program exited before it reported a working local window. Check the last step above.'


def check(log, expected):
    if len(log) > LIMIT:
        raise ValueError('Too much output from the first start')
    fields = log.split(b'\0')
    if len(fields) != 5 or fields[-1].strip() != b'OK':
        raise ValueError(diagnose(log))
    system, paths, doctor, status = fields[:4]
    if system != expected.encode('ascii'):
        raise ValueError(f'Expected {expected} in /etc/os-release')
    try:
        paths, doctor, status = map(json.loads, (paths, doctor, status))
        if not all(isinstance(item, dict) for item in (paths, doctor, status)):
            raise ValueError('Expected JSON reports from the AppImage')
        if doctor.get('ok') is False:
            failed = [row['name'] for row in doctor['checks'] if row.get('ok') is False
                      and re.fullmatch('[a-zA-Z0-9_-]{1,64}', row['name'])]
            raise ValueError('Offline checks failed: ' + ', '.join(failed[:10]))
        ci_appimage.check_reports(PROFILE, paths, doctor)
        if status.get('ok') is not True or not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/', status['url']):
            raise ValueError('Desktop did not answer on loopback')
    except (TypeError, KeyError, AttributeError, RecursionError, json.JSONDecodeError) as error:
        raise ValueError('Incomplete startup report from the AppImage') from error


if __name__ == '__main__':
    try:
        check(sys.stdin.buffer.read(LIMIT + 1), sys.argv[1])
    except ValueError as exc:
        sys.exit(f'{sys.argv[1]}: {exc}')
    print(f'{sys.argv[1]}: writable profile, bundled resources, local window and clean shutdown verified')
