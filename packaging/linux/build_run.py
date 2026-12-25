#!/usr/bin/env python3
"""Crea dist/LeaderKit-<versione>-linux.run: install.sh con il .drfx in coda (base64) e la sua impronta.

    python3 tools/build_fx.py && python3 packaging/linux/build_run.py
"""

import base64
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
from leaderkit import __version__  # noqa: E402


def build(drfx=None, out_dir=None):
    dist = os.path.join(ROOT, "dist")
    with open(drfx or os.path.join(dist, "LeaderKit-%s.drfx" % __version__), "rb") as f:
        data = f.read()
    with open(os.path.join(HERE, "install.sh"), encoding="utf-8") as f:
        stub = f.read()
    stub = stub.replace("@VERSION@", __version__).replace("@SHA256@", hashlib.sha256(data).hexdigest())
    path = os.path.join(out_dir or dist, "LeaderKit-%s-linux.run" % __version__)
    with open(path, "wb") as f:
        f.write(stub.encode("utf-8") + base64.encodebytes(data))
    os.chmod(path, 0o755)
    return path


if __name__ == "__main__":
    print(build())
