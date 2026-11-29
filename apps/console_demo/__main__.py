from multiprocessing import freeze_support
from .main import cli

if __name__ == "__main__":
    freeze_support()
    cli()
