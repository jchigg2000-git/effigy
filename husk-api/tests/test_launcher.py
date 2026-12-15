"""The ./effigy launcher fails with an install hint, not a traceback, when a dependency is missing."""
import os
import shutil
import subprocess
import sys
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


def test_launcher_keeps_the_traceback_for_a_module_that_is_not_a_dependency(tmp_path):
    # A missing module that is not one of the declared dependencies is a bug in the code.
    # Installing would not fix it, so the launcher must not report it as a setup problem.
    shutil.copy2(REPO / "effigy", tmp_path / "effigy")
    app = tmp_path / "husk-api" / "app"
    app.mkdir(parents=True)
    (app / "__init__.py").write_text("")
    (app / "cli.py").write_text("import no_such_module_effigy_test\n")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    env["PATH"] = os.pathsep.join([os.path.dirname(sys.executable), os.defpath])

    r = subprocess.run(["sh", str(tmp_path / "effigy"), "--help"], env=env, cwd=tmp_path,
                       capture_output=True, text=True, timeout=60)

    assert r.returncode != 0, (r.stdout, r.stderr)
    assert "Traceback" in r.stderr, r.stderr
    assert "no_such_module_effigy_test" in r.stderr, r.stderr
    assert "missing Python dependency" not in r.stderr, r.stderr
