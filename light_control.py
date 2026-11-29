"""Compatibility launcher for the optional apps.console_demo frontend."""

from multiprocessing import freeze_support
from apps.console_demo.main import cli

if __name__ == "__main__":
    freeze_support()
    cli()
