"""Allow `python -m aigov ...` (same as the `aigov` command)."""
import sys

from .cli import main

sys.exit(main())
