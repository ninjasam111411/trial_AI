"""Google Drive files as Notebook sources, with no Google sign-in setup.

Two ways:
1. A share link (Docs, Sheets, Slides, or any Drive file like a PDF or Word file).
   Works when the file is shared as "Anyone with the link".
2. Your Google Drive folder on this computer (Google Drive for desktop). Neural reads
   files straight from the folder, so private files work too. Google Docs/Sheets/Slides
   in that folder are small shortcut files; those are read through their link instead.
"""

import json
import os
import re
import sys
from pathlib import Path

import requests

UA = {"User-Agent": "Mozilla/5.0 (Neural Notebooks)"}
LINK_RE = re.compile(r"https?://(?:docs|drive|drive\.usercontent)\.google\.com/\S+", re.I)
TEXT_LIKE = (".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".html", ".htm", ".rtf", ".tex", ".xml", ".yml",
             ".yaml", ".log", ".pdf", ".docx", ".epub", ".png", ".jpg", ".jpeg", ".heic", ".webp")
SHORTCUTS = {".gdoc": "document", ".gsheet": "spreadsheets", ".gslides": "presentation"}
NOT_SHARED = ("That Google file isn't shared publicly, so Neural can't open it from the link. In Google Drive, click "
              "Share → General access → \"Anyone with the link\", then try again. Or use \"Browse my Google Drive "
              "folder\" if Google Drive for desktop is installed.")


class DriveError(Exception):
    pass


def is_drive_link(url):
    return bool(LINK_RE.match((url or "").strip()))


def parse_link(url):
    """-> (kind, file_id): kind is document / spreadsheets / presentation / file."""
    url = url.strip()
    m = re.search(r"docs\.google\.com/(document|spreadsheets|presentation)/d/([\w-]{10,})", url)
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"/file/d/([\w-]{10,})", url) or re.search(r"[?&]id=([\w-]{10,})", url)
    if m:
        return "file", m.group(1)
    if re.search(r"/drive/(u/\d+/)?folders/", url):
        raise DriveError("That's a folder link. Open the folder and copy the link of one file, or use "
                         "\"Browse my Google Drive folder\".")
    raise DriveError("That doesn't look like a Google Drive, Docs, Sheets or Slides link.")


def _filename(resp, fallback):
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd) or re.search(r'filename="([^"]+)"', cd)
    if m:
        from urllib.parse import unquote
        return unquote(m.group(1))
    return fallback


def _get(url):
    try:
        r = requests.get(url, headers=UA, timeout=(10, 120), allow_redirects=True)
    except requests.RequestException as e:
        raise DriveError(f"Couldn't reach Google Drive ({e.__class__.__name__}). Are you online?") from None
    if "accounts.google.com" in r.url or r.status_code in (401, 403):
        raise DriveError(NOT_SHARED)
    if r.status_code == 404:
        raise DriveError("Google Drive says that file doesn't exist (or it isn't shared with anyone).")
    if r.status_code >= 400:
        raise DriveError(f"Google Drive error {r.status_code}.")
    return r


def fetch_link(url, extract):
    """Download a Drive/Docs link. extract(filename, bytes) -> text. Returns (title, text)."""
    kind, fid = parse_link(url)
    if kind == "document":
        r = _get(f"https://docs.google.com/document/d/{fid}/export?format=txt")
        return os.path.splitext(_filename(r, "Google Doc.txt"))[0], r.content.decode("utf-8", "replace").lstrip("﻿")
    if kind == "spreadsheets":
        gid = re.search(r"[#&?]gid=(\d+)", url)
        r = _get(f"https://docs.google.com/spreadsheets/d/{fid}/export?format=csv" + (f"&gid={gid.group(1)}" if gid else ""))
        return os.path.splitext(_filename(r, "Google Sheet.csv"))[0], r.content.decode("utf-8", "replace")
    if kind == "presentation":
        r = _get(f"https://docs.google.com/presentation/d/{fid}/export/txt")
        return os.path.splitext(_filename(r, "Google Slides.txt"))[0], r.content.decode("utf-8", "replace")
    # Any other Drive file (PDF, Word, text...): download it, then read it like an upload.
    r = _get(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t")
    name = _filename(r, "")
    if not name and "text/html" in r.headers.get("Content-Type", ""):
        raise DriveError(NOT_SHARED)
    name = name or "Drive file"
    return os.path.splitext(name)[0], extract(name, r.content)


# ---- Google Drive for desktop folder ---------------------------------------
def drive_roots():
    """Google Drive folders on this computer: [(label, path)]."""
    home = Path.home()
    found = []
    cloud = home / "Library" / "CloudStorage"  # Mac
    if cloud.is_dir():
        for d in sorted(cloud.glob("GoogleDrive-*")):
            acct = d.name.removeprefix("GoogleDrive-")
            for sub in ("My Drive", "Shared drives", "Other computers"):
                if (d / sub).is_dir():
                    found.append((f"{sub} ({acct})", str(d / sub)))
            if not any(p.startswith(str(d)) for _, p in found):
                found.append((f"Google Drive ({acct})", str(d)))
    for p in (home / "Google Drive", home / "My Drive", Path("/Volumes/GoogleDrive/My Drive")):
        if p.is_dir():
            found.append((p.name, str(p)))
    if sys.platform == "win32":  # Drive for desktop shows up as a drive letter (often G:)
        import string
        for letter in string.ascii_uppercase:
            for sub in ("My Drive", "Shared drives"):
                p = Path(f"{letter}:/{sub}")
                try:
                    if p.is_dir():
                        found.append((f"{sub} ({letter}:)", str(p)))
                except OSError:
                    pass
    seen, out = set(), []
    for label, path in found:
        if path not in seen:
            seen.add(path)
            out.append((label, path))
    return out


def _inside_roots(path):
    real = os.path.realpath(path)
    for _, root in drive_roots():
        r = os.path.realpath(root)
        if real == r or real.startswith(r + os.sep):
            return real
    raise DriveError("That isn't inside your Google Drive folder.")


def list_folder(path=None):
    roots = drive_roots()
    if not path:
        return {"roots": [{"label": l, "path": p} for l, p in roots], "path": None, "entries": []}
    real = _inside_roots(path)
    entries = []
    try:
        names = sorted(os.listdir(real), key=str.lower)
    except OSError as e:
        raise DriveError(f"Couldn't open that folder ({e.strerror}).") from None
    for name in names:
        if name.startswith("."):
            continue
        full = os.path.join(real, name)
        ext = os.path.splitext(name)[1].lower()
        if os.path.isdir(full):
            entries.append({"name": name, "path": full, "type": "folder"})
        elif ext in TEXT_LIKE or ext in SHORTCUTS:
            try:
                size = os.path.getsize(full)
            except OSError:
                size = 0
            entries.append({"name": name, "path": full, "type": "google" if ext in SHORTCUTS else "file", "size": size})
    parent = os.path.dirname(real)
    try:
        _inside_roots(parent)
    except DriveError:
        parent = None
    return {"roots": [{"label": l, "path": p} for l, p in roots], "path": real, "parent": parent, "entries": entries}


def read_folder_file(path, extract):
    """Read one file from the Drive folder. Returns (title, text)."""
    real = _inside_roots(path)
    name = os.path.basename(real)
    ext = os.path.splitext(name)[1].lower()
    if ext in SHORTCUTS:  # a Google Doc/Sheet/Slides shortcut: {"doc_id": ...} or {"url": ...}
        try:
            info = json.loads(Path(real).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise DriveError(f"Couldn't read the shortcut {name}.") from None
        url = info.get("url") or f"https://docs.google.com/{SHORTCUTS[ext]}/d/{info.get('doc_id', '')}/edit"
        title, text = fetch_link(url, extract)
        return os.path.splitext(name)[0] or title, text
    if os.path.getsize(real) > 60 * 1024 * 1024:
        raise DriveError(f"{name} is too big (over 60 MB).")
    with open(real, "rb") as fh:
        return os.path.splitext(name)[0], extract(name, fh.read())
