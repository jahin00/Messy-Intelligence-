"""Canonical-engine sync (Phase 1, 14 Dec 2026).

The Streamlit dir (this folder) holds the ONE canonical messy_intel.py.
The NiceGUI app keeps a byte-identical copy so its import never breaks.
Run after editing the engine/tests:

    python3 sync_engine.py           # copy canonical -> nicegui
    python3 sync_engine.py --check   # exit 1 if copies have drifted
"""
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NICE = os.path.join(os.path.dirname(HERE), "messy-intelligence-nicegui")
FILES = ["messy_intel.py", "test_engine.py", "test_phase1.py",
         "test_phase2.py", "test_phase3.py", "sample_messy.txt",
         "sample_b_teach.txt"]


def _hash(path):
    with open(path, "rb") as fh:
        return hashlib.md5(fh.read()).hexdigest()


def main():
    check_only = "--check" in sys.argv
    drift = []
    for name in FILES:
        src, dst = os.path.join(HERE, name), os.path.join(NICE, name)
        if not os.path.exists(dst) or _hash(src) != _hash(dst):
            drift.append(name)
            if not check_only:
                shutil.copyfile(src, dst)
                print(f"synced {name} -> {dst}")
    if drift and check_only:
        print("DRIFT:", ", ".join(drift))
        return 1
    print("in sync" if not drift else f"synced {len(drift)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
