"""Read the headless AppImage probe from an isolated Linux container."""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_appimage

LIMIT = 1 << 20
PROFILE = Path('/tmp/home/Workbench.AppImage.profile')


def diagnose(log, stderr=b'', exit_code=0):
    text = (log + b'\n' + stderr).decode('utf-8', 'replace')
    if exit_code == 124:
        return 'First start timed out before the local window answered.'
    glibc = re.search(r'GLIBC_[0-9.]{1,12}', text)
    if glibc:
        return f'This system needs a newer C library ({glibc[0]}).'
    glibcxx = re.search(r'GLIBCXX_[0-9.]{1,12}', text)
    if glibcxx:
        return f'This system needs a newer C++ library ({glibcxx[0]}).'
    missing = re.search(r'([A-Za-z0-9_+.-]{1,90}\.so(?:\.[0-9.]+)?): (?:cannot open|not found)', text)
    if missing:
        return f'Missing shared library {missing[1]}.'
    if 'Permission denied' in text or 'failed to map segment' in text:
        return 'Check execute permission on the AppImage and its temporary folder.'
    if 'No space left' in text:
        return 'Free space in the temporary folder for the unpacked program.'
    if 'FUSE' in text or 'libfuse' in text:
        return 'FUSE is unavailable. Use APPIMAGE_EXTRACT_AND_RUN=1.'
    if 'not found' in text or 'No such file' in text or 'Exec format error' in text:
        return 'Check the system loader, /bin/sh and the basic command line tools.'
    return 'The program exited before it reported a working local window. Check the last step above.'


def _failed_doctor_message(raw):
    try:
        doctor = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(doctor, dict) or doctor.get('ok') is not False:
        return None
    if not isinstance(doctor.get('checks'), list):
        return 'Offline checks failed.'
    failed = [
        row['name']
        for row in doctor.get('checks', ())
        if isinstance(row, dict)
        and row.get('ok') is False
        and isinstance(row.get('name'), str)
        and re.fullmatch('[a-zA-Z0-9_-]{1,64}', row['name'])
    ]
    if failed:
        return 'Offline checks failed: ' + ', '.join(failed[:10])
    return 'Offline checks failed.'


def check(log, expected, *, stderr=b'', exit_code=0):
    if len(log) > LIMIT or len(stderr) > LIMIT:
        raise ValueError('Too much output from the first start')
    fields = log.split(b'\0')
    if len(fields) >= 3 and fields[2].strip():
        message = _failed_doctor_message(fields[2])
        if message is not None:
            raise ValueError(message)
    if len(fields) != 5 or fields[-1].strip() != b'OK' or exit_code != 0:
        raise ValueError(diagnose(log, stderr, exit_code))
    system, paths, doctor, status = fields[:4]
    if system != expected.encode('ascii'):
        raise ValueError(f'Expected {expected} in /etc/os-release')
    try:
        paths, doctor, status = map(json.loads, (paths, doctor, status))
        if not all(isinstance(item, dict) for item in (paths, doctor, status)):
            raise ValueError('Expected JSON reports from the AppImage')
        if doctor.get('ok') is False:
            failed = _failed_doctor_message(fields[2]) or 'Offline checks failed.'
            raise ValueError(failed)
        ci_appimage.check_reports(PROFILE, paths, doctor)
        if (status.get('ok') is not True
                or not isinstance(status.get('url'), str)
                or not (url := re.fullmatch(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})/', status['url']))
                or int(url[1]) > 65535):
            raise ValueError('Desktop did not answer on loopback')
    except (TypeError, KeyError, AttributeError, RecursionError, json.JSONDecodeError) as error:
        raise ValueError('Incomplete startup report from the AppImage') from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('distro')
    parser.add_argument('--stderr', type=Path)
    parser.add_argument('--exit-code', type=int, default=0)
    args = parser.parse_args(argv)
    try:
        stdout_data = sys.stdin.buffer.read(LIMIT + 1)
        stderr_data = b''
        if args.stderr is not None:
            with args.stderr.open('rb') as stream:
                stderr_data = stream.read(LIMIT + 1)
        check(stdout_data, args.distro, stderr=stderr_data, exit_code=args.exit_code)
    except ValueError as exc:
        sys.exit(f'{args.distro}: {exc}')
    print(f'{args.distro}: writable profile, bundled resources, local window and clean shutdown verified')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
