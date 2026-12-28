import hashlib
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "sway" / "install.sh"

pytestmark = pytest.mark.skipif(os.geteuid() == 0, reason="a home/ tree refuses root")


@pytest.fixture
def stage(tmp_path):
    root = tmp_path / "demo-1.0"
    lib = root / "home" / "lib"
    lib.mkdir(parents=True)
    (lib / "a.so.1").write_text("new")
    (lib / "added").write_text("added")
    (lib / "a.so").symlink_to("a.so.1")
    (root / "install.sh").write_bytes(SCRIPT.read_bytes())
    (root / "SYMLINKS").write_text("./home/lib/a.so -> a.so.1\n")
    seal(root)
    home = tmp_path / "home"
    (home / "lib").mkdir(parents=True)
    (home / "lib" / "a.so.1").write_text("old")
    return root


def seal(root):
    files = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
    (root / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(root)}\n"
        for p in files if p.name != "SHA256SUMS"))


def run(root, *args):
    home = root.parent / "home"
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    return subprocess.run(["bash", root / "install.sh", *args], env=env,
                          capture_output=True, text=True, timeout=30), home


def undo(result):
    line = next(l for l in result.stdout.splitlines() if l.startswith("undo:"))
    command = line.removeprefix("undo:").strip()
    subprocess.run(["bash", "-c", command], check=True, timeout=30)


def tree(home):
    lib = home / "lib"
    return {p.name: os.readlink(p) if p.is_symlink() else p.read_text() for p in lib.iterdir()}


def test_undo_restores_replaced_files_and_removes_added_ones(stage):
    result, home = run(stage, "--apply")
    assert result.returncode == 0, result.stderr
    assert tree(home) == {"a.so.1": "new", "added": "added", "a.so": "a.so.1"}
    undo(result)
    assert tree(home) == {"a.so.1": "old"}


def test_failure_half_way_still_says_how_to_undo(stage):
    (stage / "home" / "zz").mkdir()
    (stage / "home" / "zz" / "file").write_text("x")
    seal(stage)
    (stage.parent / "home" / "zz").write_text("a file where a directory must go")
    result, home = run(stage, "--apply")
    assert result.returncode != 0
    assert tree(home)["a.so.1"] == "new"
    undo(result)
    assert tree(home) == {"a.so.1": "old"}


def test_second_install_in_the_same_second_keeps_the_first_backup(stage, monkeypatch):
    stub = stage.parent / "bin"
    stub.mkdir()
    (stub / "date").write_text("#!/bin/sh\necho 20260101-000000\n")
    (stub / "date").chmod(0o755)
    monkeypatch.setenv("PATH", f"{stub}:{os.environ['PATH']}")
    first, home = run(stage, "--apply")
    second, _ = run(stage, "--apply")
    assert first.returncode == 0, first.stderr
    assert second.returncode != 0
    undo(first)
    assert tree(home) == {"a.so.1": "old"}


def test_undo_does_not_bring_back_setuid(stage):
    old = stage.parent / "home" / "lib" / "a.so.1"
    old.chmod(0o6755)
    result, _ = run(stage, "--apply")
    undo(result)
    assert old.read_text() == "old"
    assert old.stat().st_mode & 0o7777 == 0o755


def test_refuses_a_file_that_is_not_listed(stage):
    (stage / "home" / "lib" / "extra").write_text("x")
    result, home = run(stage, "--apply")
    assert result.returncode != 0
    assert "extra" in result.stderr
    assert tree(home) == {"a.so.1": "old"}


@pytest.mark.parametrize("name", ["a.so", "b.so"])
def test_refuses_a_symlink_that_is_not_listed(stage, name):
    link = stage / "home" / "lib" / name
    link.unlink(missing_ok=True)
    link.symlink_to("/etc/passwd")
    result, home = run(stage, "--apply")
    assert result.returncode != 0
    assert "/etc/passwd" in result.stderr
    assert tree(home) == {"a.so.1": "old"}
