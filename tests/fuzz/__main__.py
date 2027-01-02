import sys

from .run import main

if __name__ == '__main__':        # The worker processes import this file too.
    sys.exit(main())
