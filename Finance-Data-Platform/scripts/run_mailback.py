#!/usr/bin/env python3
"""Run the CAMS mailback pipeline."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.mailback.cli import main

if __name__ == "__main__":
    main()
