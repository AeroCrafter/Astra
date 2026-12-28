"""Install, update or remove the current account's loopback-only local service."""

import os
from pathlib import Path
import plistlib
import subprocess
import sys

from models import APP, RUNTIME, ROOT, LLM

LABEL = "local.secondbrain.astra.server"
PLIST = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
DOMAIN = "gui/" + str(os.getuid())
JOB = DOMAIN + "/" + LABEL


def launch(*args, check=True):
    return subprocess.run(["/bin/launchctl", *args], check=check, capture_output=True, text=True)


def install():
    python = RUNTIME / "env/core/bin/python"
    if not python.is_file():
        raise SystemExit("The Second Brain runtime is missing.")
    (RUNTIME / "logs").mkdir(parents=True, exist_ok=True)
    config = dict(
        Label=LABEL,
        ProgramArguments=[str(python), "-u", str(APP / "server.py")],
        WorkingDirectory=str(APP),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=15,
        ProcessType="Adaptive",
        Umask=0o077,
        StandardErrorPath=str(RUNTIME / "logs/service.log"),
        StandardOutPath=str(RUNTIME / "logs/service.log"),
        EnvironmentVariables={
            "ASTRA_HOME": str(ROOT),
            "ASTRA_LLM": str(LLM),
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
        },
    )
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    if (
        PLIST.exists()
        and plistlib.loads(PLIST.read_bytes()).get("ProgramArguments") != config["ProgramArguments"]
    ):
        raise SystemExit("A different job owns this label. Nothing changed.")
    if (
        PLIST.exists()
        and plistlib.loads(PLIST.read_bytes()) == config
        and not launch("print", JOB, check=False).returncode
    ):
        print("Login service already installed.")
        return
    if not launch("print", JOB, check=False).returncode:
        launch("bootout", JOB)
        import time

        for _ in range(100):
            if launch("print", JOB, check=False).returncode:
                break
            time.sleep(0.2)
    PLIST.write_bytes(plistlib.dumps(config))
    PLIST.chmod(0o600)
    import time

    for attempt in range(10):
        result = launch("bootstrap", DOMAIN, str(PLIST), check=False)
        if not result.returncode or not launch("print", JOB, check=False).returncode:
            break
        time.sleep(1)
    else:
        raise SystemExit(result.stderr)
    print("Astra will run when you sign in to this Mac.")


def uninstall():
    if PLIST.exists() and plistlib.loads(PLIST.read_bytes()).get("ProgramArguments", [])[-1:] == [
        str(APP / "server.py")
    ]:
        launch("bootout", JOB, check=False)
        PLIST.unlink()
        print("Removed login service. All data and models are preserved.")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:] == ["install"]:
        install()
    elif sys.argv[1:] == ["remove"]:
        uninstall()
    else:
        print("running" if not launch("print", JOB, check=False).returncode else "not running")
