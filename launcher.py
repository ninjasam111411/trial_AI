"""Starts Neural and starts it again after an update (start.bat / start.sh use this)."""

import os
import subprocess
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
env = dict(os.environ, NEURAL_LAUNCHER="1", PYTHONUTF8="1")  # (UTF-8: emoji and accents work on Windows too)

SAVE = Path(os.environ.get("NEURAL_DATA_DIR", Path("saved")))


def rollback_if_update_broke_startup():
    """An update so broken Neural can't start: put the previous files back (no project code needed)."""
    pending = SAVE / "update_check_pending.json"
    if not pending.exists():
        return False
    import json
    import shutil
    try:
        info_p = json.loads(pending.read_text())
        backup = SAVE / "backups" / info_p["backup"]
        info = json.loads((backup / "info.json").read_text())
        for path in info["replaced"] + info["deleted"]:
            if (backup / path).exists():
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup / path, path)
        for path in info["added"]:
            Path(path).unlink(missing_ok=True)
        if info.get("manifest"):
            (SAVE / "update_manifest.json").write_text(json.dumps(info["manifest"]))
        shutil.move(str(backup), str(backup) + "-undone")
        (SAVE / "update_skip.json").write_text(json.dumps({"commit": info_p.get("commit", "")}))
        (SAVE / "rolled_back.json").write_text(json.dumps({"commit": info_p.get("commit", "")[:7],
                                                           "problems": ["Neural couldn't start"]}))
        pending.unlink()
        print("\n  The update stopped Neural from starting, so I put the previous version back.\n")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"\n  Couldn't undo the update automatically ({e}). Re-download Neural from GitHub.\n")
        pending.unlink(missing_ok=True)
        return False


while True:
    code = subprocess.call([sys.executable, "app.py"], env=env)
    if code not in (0, 3) and rollback_if_update_broke_startup():
        env["NEURAL_RESTARTED"] = "1"
        continue
    if code != 3:          # 3 means "restart me" (after an update)
        sys.exit(code)
    print("\n  Neural updated - restarting...\n")
    env["NEURAL_RESTARTED"] = "1"  # don't open a second browser tab
