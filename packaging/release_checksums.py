"""CI only. Fetch exactly the expected attachments and index verified bytes."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.delivery import release_provenance as origin


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tag')
    parser.add_argument('directory', type=Path)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--scanned', type=Path, metavar='REPORT', help='the answer of Microsoft Defender about these very files')
    args = parser.parse_args(argv)
    if args.repo.casefold() != origin.REPOSITORY.casefold():
        parser.error('This release must come from the project repository.')
    try:
        commit, digests = origin.release_info(args.tag, args.commit, preparing=True)
        names = sorted(digests)
        if args.scanned:
            import scan_defender
            strange = scan_defender.same_files(args.scanned, digests)
            if strange:
                print('Microsoft Defender has not looked at this file:', strange, file=sys.stderr)
                return 1
        args.directory.mkdir()
        patterns = [value for name in names for value in ('--pattern', name)]
        origin.gh('release', 'download', args.tag, '--repo', origin.REPOSITORY,
                  '--dir', str(args.directory), *patterns, timeout=600)
        origin.verify_files(args.directory, names, digests, commit)
        with (args.directory / origin.INDEX).open('xb') as output:
            output.write(origin.checksum_bytes(digests))
    except origin.VerificationError as error:
        print(origin.MESSAGES[error.code], error.name or '', file=sys.stderr)
        return 1
    print(f'{len(names)} verified files for {args.tag} ({commit})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
