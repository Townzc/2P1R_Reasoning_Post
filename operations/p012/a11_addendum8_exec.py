"""Use the reviewed two-device transport with only Addendum 8 numeric cells."""
from pathlib import Path

from experiments.p012 import a11_addendum8
from operations.p012.a11_addendum7_exec import main

if __name__ == "__main__":
    raise SystemExit(main(a11_addendum8, Path(__file__)))
