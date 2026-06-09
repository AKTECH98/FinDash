#!/usr/bin/env python3
"""CLI entry point for the mailback pipeline."""

from services.mailback import build_local_pipeline
from services.mailback.log_config import configure_logging


def main() -> None:
    configure_logging()
    build_local_pipeline().run()


if __name__ == "__main__":
    main()
