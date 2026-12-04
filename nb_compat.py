"""Small adapters so notebooks.py (first written for the Ollama-based Neural) runs inside trial_AI.

trial_AI has no safety/kill-switch module or file index, so these give notebooks.py the few
pieces it needs: where to keep data, how to read an uploaded file, and harmless stand-ins for the
safety hooks (Notebooks only reads your own sources and public web pages you ask for).
"""
import contextlib
import os
import types

import files
from config import BASE_DIR as _BASE, SAVE_DIR as _SAVE

config = types.SimpleNamespace(BASE_DIR=str(_BASE), DATA_DIR=str(_SAVE), VERSION="trial_AI")

safefiles = types.SimpleNamespace(TEXT_EXT=set(files.TEXT_TYPES) | {".md", ".markdown", ".csv", ".tsv", ".html", ".htm"})


def _extract(path):
    with open(path, "rb") as f:
        data = f.read()
    try:
        return files.extract_text(os.path.basename(path), data)
    except files.FileError as e:
        raise ValueError(str(e))


fileindex = types.SimpleNamespace(extract=_extract)


class _Safety:
    """Stand-ins for Neural's safety hooks. Web pages still go through nb_web's address checks."""

    @staticmethod
    def authorize(*args, **kwargs):
        if os.environ.get("NEURAL_NOTEBOOKS_NO_WEB") == "1":
            return {"action": "deny", "reason": "Web sources are turned off on this server."}
        return {"action": "allow", "reason": ""}

    @staticmethod
    def record_action(*args, **kwargs):
        pass

    @staticmethod
    def log(*args, **kwargs):
        pass

    @staticmethod
    def epoch():
        return 0

    @staticmethod
    def cancelled(epoch0):
        return False

    @staticmethod
    @contextlib.contextmanager
    def work(label=""):
        yield


safety = _Safety()
