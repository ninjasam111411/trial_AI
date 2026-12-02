"""☁️ Cloud backup to your own Supabase project (free plan is plenty).

Backs up Neural's trained model and everything it learned: taught answers,
memories, class notes, chats, files, connected apps and settings. On a new
computer, connect the same Supabase project and press Restore: no retraining.

Files go in a private Storage bucket called "neural-backup". Big files (the
model) are split into 45 MB pieces because the free plan allows 50 MB per file.
Your key is saved only on this computer, in saved/cloud.json.
"""

import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from config import SAVE_DIR

CONFIG_FILE = SAVE_DIR / "cloud.json"
BUCKET = "neural-backup"
CHUNK = int(os.environ.get("NEURAL_CLOUD_CHUNK", 45 * 1024 * 1024))
BACKUP_EVERY = 30 * 60
# What gets backed up (relative to the saved folder). Downloads Neural can get
# again (the encyclopedia, the smart base model) are skipped.
INCLUDE = ["chatbot.pt", "tokenizer.json", "conversations.json", "mcp.json", "update_settings.json",
           "base/active.json", "learned/", "classes/", "files/"]
MAX_FILE = 800 * 1024 * 1024

_lock = threading.Lock()
status = {"busy": False, "stage": "", "error": None, "last_backup": None, "last_size": 0, "files": 0}


class CloudError(Exception):
    pass


def load_config():
    try:
        return json.loads(CONFIG_FILE.read_text())
    except Exception:  # noqa: BLE001
        return {}


def save_config(cfg):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=1))


def configured():
    c = load_config()
    return bool(c.get("url") and c.get("key"))


def public_status():
    c = load_config()
    return {**status, "configured": configured(), "url": c.get("url", ""),
            "auto": c.get("auto", True), "last_backup": c.get("last_backup") or status["last_backup"],
            "last_size": c.get("last_size", status["last_size"])}


# ---- talking to Supabase Storage ---------------------------------------------
def _req(method, path, data=None, headers=None, cfg=None, timeout=120):
    cfg = cfg or load_config()
    if not cfg.get("url") or not cfg.get("key"):
        raise CloudError("Cloud backup isn't set up yet.")
    url = cfg["url"].rstrip("/") + "/storage/v1/" + path
    key = cfg["key"].strip()
    # New keys (sb_secret_...) go in "apikey"; Authorization may only repeat it exactly.
    h = {"apikey": key, "Authorization": f"Bearer {key}", **(headers or {})}
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        if e.code in (401, 403):
            raise CloudError("Supabase said no: check that you pasted a **secret** key (sb_secret_...), "
                             f"not the publishable one. ({body})") from None
        raise CloudError(f"Supabase error {e.code}: {body}") from None
    except urllib.error.URLError as e:
        raise CloudError(f"Couldn't reach Supabase ({e.reason}). Are you online, and is the URL right?") from None


def _obj(path):
    return "object/" + BUCKET + "/" + urllib.parse.quote(path)


def _put(path, data, cfg=None, ctype="application/octet-stream"):
    _req("POST", _obj(path), data=data, cfg=cfg, headers={"x-upsert": "true", "Content-Type": ctype})


def _get(path, cfg=None):
    return _req("GET", _obj(path), cfg=cfg, timeout=300)


def ensure_bucket(cfg=None):
    body = json.dumps({"id": BUCKET, "name": BUCKET, "public": False}).encode()
    try:
        _req("POST", "bucket", data=body, cfg=cfg, headers={"Content-Type": "application/json"})
    except CloudError as e:
        if "already exists" not in str(e).lower() and "409" not in str(e) and "Duplicate" not in str(e):
            raise


def connect(url, key):
    """Check the URL and key work (and make the bucket). Returns info about an existing backup."""
    url = url.strip().rstrip("/")
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        url = "https://" + url.removeprefix("http://")
    cfg = {**load_config(), "url": url, "key": key.strip()}
    ensure_bucket(cfg)
    save_config({**cfg, "auto": cfg.get("auto", True)})
    return remote_manifest()


def remote_manifest():
    try:
        return json.loads(_get("manifest.json"))
    except CloudError as e:
        if "404" in str(e) or "not found" in str(e).lower() or "400" in str(e):
            return None
        raise


# ---- backup / restore ----------------------------------------------------------
def _local_files():
    out = []
    for item in INCLUDE:
        p = SAVE_DIR / item
        if item.endswith("/"):
            if p.is_dir():
                out += [f for f in p.rglob("*") if f.is_file() and not f.name.endswith((".tmp", ".part"))]
        elif p.is_file():
            out.append(p)
    return [f for f in out if f.stat().st_size <= MAX_FILE]


def _sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def backup(force=False):
    """Upload what changed since the last backup. Returns a short summary."""
    if not _lock.acquire(blocking=False):
        raise CloudError("A backup or restore is already running.")
    try:
        status.update(busy=True, stage="Checking what changed", error=None)
        cfg = load_config()
        old = (remote_manifest() or {}).get("files", {}) if not force else {}
        files, uploaded, total = {}, 0, 0
        for f in _local_files():
            rel = f.relative_to(SAVE_DIR).as_posix()
            sha, size = _sha(f), f.stat().st_size
            total += size
            parts = max(1, -(-size // CHUNK))
            files[rel] = {"sha": sha, "size": size, "parts": parts, "mtime": int(f.stat().st_mtime)}
            if old.get(rel, {}).get("sha") == sha:
                continue
            status["stage"] = f"Uploading {rel}"
            with open(f, "rb") as fh:
                for i in range(parts):
                    _put(f"files/{sha}.{i}", fh.read(CHUNK), cfg)
            uploaded += 1
        manifest = {"time": int(time.time()), "files": files, "version": 1}
        _put("manifest.json", json.dumps(manifest, indent=1).encode(), cfg, "application/json")
        # Tidy up pieces no backup uses anymore.
        keep = {f"{v['sha']}.{i}" for v in files.values() for i in range(v["parts"])}
        try:
            listing = json.loads(_req("POST", f"object/list/{BUCKET}", cfg=cfg,
                                      data=json.dumps({"prefix": "files", "limit": 1000}).encode(),
                                      headers={"Content-Type": "application/json"}))
            stale = [f"files/{o['name']}" for o in listing if o.get("name") and o["name"] not in keep]
            if stale:
                _req("DELETE", f"object/{BUCKET}", cfg=cfg, data=json.dumps({"prefixes": stale}).encode(),
                     headers={"Content-Type": "application/json"})
        except CloudError:
            pass
        save_config({**load_config(), "last_backup": manifest["time"], "last_size": total})
        status.update(last_backup=manifest["time"], last_size=total, files=len(files))
        return {"files": len(files), "uploaded": uploaded, "size": total}
    except CloudError as e:
        status["error"] = str(e)
        raise
    finally:
        status.update(busy=False, stage="")
        _lock.release()


def restore():
    """Download the backup into this computer's saved folder. Returns a summary."""
    if not _lock.acquire(blocking=False):
        raise CloudError("A backup or restore is already running.")
    try:
        status.update(busy=True, stage="Reading the backup", error=None)
        man = remote_manifest()
        if not man:
            raise CloudError("There's no backup in this Supabase project yet.")
        done = 0
        for rel, info in man["files"].items():
            dest = SAVE_DIR / rel
            if dest.is_file() and _sha(dest) == info["sha"]:
                continue
            status["stage"] = f"Downloading {rel}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            with open(tmp, "wb") as fh:
                for i in range(info["parts"]):
                    fh.write(_get(f"files/{info['sha']}.{i}"))
            if _sha(tmp) != info["sha"]:
                tmp.unlink(missing_ok=True)
                raise CloudError(f"{rel} didn't download correctly. Try again.")
            tmp.replace(dest)
            done += 1
        return {"files": len(man["files"]), "downloaded": done, "time": man["time"]}
    except CloudError as e:
        status["error"] = str(e)
        raise
    finally:
        status.update(busy=False, stage="")
        _lock.release()


def start_auto_backup(is_busy=lambda: False):
    """Back up every 30 minutes (only uploads what changed)."""
    def loop():
        while True:
            time.sleep(BACKUP_EVERY)
            if configured() and load_config().get("auto", True) and not is_busy():
                try:
                    backup()
                except Exception as e:  # noqa: BLE001
                    print(f"[cloud] Backup skipped: {e}")
    threading.Thread(target=loop, daemon=True).start()
