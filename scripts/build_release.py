#!/usr/bin/env python3
"""Build the application only; iperf3 remains an external dependency."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

APP_NAME = "Lan-Cable-Tester"
ENTRYPOINT = "src/lan_cable_tester/cli.py"


def _run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)


def build_release(target: str, repo_root: Path) -> None:
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--console", "--name", APP_NAME,
        "--distpath", str(repo_root / "dist" / target),
        "--workpath", str(repo_root / "build" / target),
        "--specpath", str(repo_root / "build" / target),
    ]
    if target == "macos":
        cmd.extend(["--codesign-identity", "-"])
    cmd.append(str(repo_root / ENTRYPOINT))
    _run(cmd)
    print("Build fertig. iperf3 muss separat auf dem Zielsystem installiert sein.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Baue die CLI ohne externe iperf3-Binaerdateien")
    parser.add_argument("--target", choices=["windows", "macos"], required=True)
    args = parser.parse_args()
    build_release(args.target, Path(__file__).resolve().parents[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
