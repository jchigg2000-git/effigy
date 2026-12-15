"""The ./effigy launcher fails with an install hint, not a traceback, when a dependency is missing."""
import os
import shutil
import subprocess
import venv
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_launcher_without_dependencies_prints_the_install_command(tmp_path):
    # A copy of the launcher beside a husk-api/ that has the app but no .venv, run by a bare
    # venv's python3 (no site-packages from this interpreter, no pip, no network).
    shutil.copy2(REPO / "effigy", tmp_path / "effigy")
    (tmp_path / "husk-api").mkdir()
    (tmp_path / "husk-api" / "app").symlink_to(REPO / "husk-api" / "app", target_is_directory=True)
    venv.EnvBuilder(with_pip=False, system_site_packages=False).create(tmp_path / "bare")
    bindir = tmp_path / "bare" / ("Scripts" if os.name == "nt" else "bin")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    env["PATH"] = os.pathsep.join([str(bindir), os.defpath])

    r = subprocess.run(["sh", str(tmp_path / "effigy"), "--help"], env=env, cwd=tmp_path,
                       capture_output=True, text=True, timeout=60)

    assert r.returncode != 0, (r.stdout, r.stderr)
    assert "Traceback" not in r.stderr, r.stderr
    assert "missing Python dependency" in r.stderr, r.stderr
    assert 'pip install -e ".[test]"' in r.stderr, r.stderr
    assert len(r.stderr.strip().splitlines()) <= 2, r.stderr
    assert r.stdout == ""
