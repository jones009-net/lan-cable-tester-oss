import runpy
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.mark.parametrize("target", ["windows", "macos"])
def test_release_does_not_bundle_iperf_or_cygwin(target: str, tmp_path: Path) -> None:
    script = Path(__file__).resolve().parents[1] / "scripts" / "build_release.py"
    module = runpy.run_path(str(script))
    with patch("subprocess.run") as run:
        module["build_release"](target, tmp_path)
    command = run.call_args.args[0]
    assert "--add-binary" not in command
    assert not any("iperf3" in item or "cygwin" in item for item in command)
    assert command[-1] == str(tmp_path / "src/lan_cable_tester/cli.py")
