"""Offline manifest validation and a simulated failing Kubernetes rollout."""

import os
import subprocess
import tempfile
from pathlib import Path
import yaml
import kubernetes_validate


def check():
    for spec in yaml.safe_load_all(Path("deploy/kubernetes.yaml").read_text()):
        kubernetes_validate.validate(spec, "1.32.0", strict=True)
    for path in Path("deploy").glob("*.yml"):
        assert yaml.safe_load(path.read_text())
    env = dict(
        os.environ,
        PT_DOMAIN="localhost",
        PT_BACKUP_DIR="/tmp",
        PT_CONTACT="test",
        PT_SMTP_FROM="test@example.org",
        PT_SMTP_USER="test",
        PT_SMTP_HOST="example.org",
    )
    subprocess.run(["docker", "compose", "config", "-q"], check=True, env=env)
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log"
        tool = Path(tmp) / "kubectl"
        tool.write_text("""#!/bin/bash
echo "$*" >> "$LOG"
if [[ $3 == get ]]; then echo "oldimage"; fi
if [[ $3 == rollout && $FAIL == 1 && ! -e $LOG.retried ]]; then touch "$LOG.retried"; exit 1; fi
exit 0
""")
        tool.chmod(0o700)
        for fail in (0, 1):
            log.write_text("")
            env.update(
                FAIL=str(fail), LOG=str(log), PT_NAMESPACE="test", PATH=tmp + ":" + os.environ["PATH"]
            )
            p = subprocess.run(
                ["bash", "deploy/release.sh", "example.org/image@sha256:" + "a" * 64], env=env
            )
            assert p.returncode == fail
            assert ("web=oldimage" in log.read_text()) == bool(fail)
            assert ("updater=oldimage" in log.read_text()) == bool(fail)
            assert ("backup=oldimage" in log.read_text()) == bool(fail)
    print("Compose, Kubernetes schemas, successful release and failed rollout recovery passed")


if __name__ == "__main__":
    check()
