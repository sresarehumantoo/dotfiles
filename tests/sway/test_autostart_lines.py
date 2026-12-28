"""The exec lines in config/sway/config that depend on order."""

import os
import re
import subprocess
from pathlib import Path

CONFIG = Path(__file__).parents[2] / "config" / "sway" / "config"


def test_poweralertd_waits_for_the_notification_daemon(tmp_path):
    line = re.search(r"^exec_always (.*poweralertd.*)$", CONFIG.read_text(), re.M)[1]
    log = tmp_path / "log"
    for name, body in {
        "gdbus": f'echo "$*" >>{log}; sleep 0.5; echo owned >>{log}',
        "pgrep": "exit 1",
        "poweralertd": f"echo alert >>{log}; sleep 0.5",
    }.items():
        fake = tmp_path / name
        fake.write_text(f"#!/bin/sh\n{body}\n")
        fake.chmod(0o755)

    # Three reloads at once. The pipe stays open until every background job is done.
    subprocess.run(
        ["sh", "-c", f"{line}\n" * 3],
        env={**os.environ, "PATH": f"{tmp_path}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(tmp_path)},
        stdout=subprocess.PIPE,
        timeout=10,
        check=True,
    )

    waited, *rest = log.read_text().splitlines()
    assert waited.startswith("wait --session")
    assert waited.endswith("org.freedesktop.Notifications")
    assert "--activate" not in waited
    assert rest == ["owned", "alert"]
