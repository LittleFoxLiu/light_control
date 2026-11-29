"""Compatibility entry point for the primary website application."""

from multiprocessing import freeze_support
from apps.website.server import main

if __name__ == "__main__":
    freeze_support()
    main()
