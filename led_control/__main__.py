"""Compatibility entry point; the reusable API is imported from led_control."""
from multiprocessing import freeze_support
from apps.console_demo.main import cli

if __name__ == "__main__":
    freeze_support()
    cli()
