"""Module entrypoint for python -m agy_toolkit."""

import sys

from agy_toolkit.cli import main

if __name__ == "__main__":
    sys.exit(main() or 0)
