"""🩺 Self-check: after an update, Neural tests itself before you use it.

It opens the main page, Notebooks and Settings data, and asks a few questions. If anything
breaks, Neural puts the previous version back automatically (and skips that update until a
fixed one comes out). If the update is so broken that Neural can't even start, launcher.py
puts the previous version back instead.
"""

CHECKS = [
    ("GET", "/", None),
    ("GET", "/api/stats", None),
    ("GET", "/api/home", None),
    ("GET", "/api/update", None),
    ("GET", "/api/pages", None),
    ("POST", "/api/chat", {"message": "hi"}),
    ("POST", "/api/chat", {"message": "what is 2 plus 2"}),
    ("POST", "/api/chat", {"message": "how many days until christmas"}),
]
OPTIONAL = [("GET", "/notebooks", None), ("GET", "/api/nb", None)]


def run(app):
    """Returns a list of problems (empty = all good)."""
    problems = []
    client = app.test_client()
    checks = CHECKS + ([c for c in OPTIONAL] if "notebooks" in app.blueprints else [])
    for method, path, body in checks:
        try:
            r = client.open(path, method=method, json=body)
            if r.status_code >= 500:
                problems.append(f"{method} {path} -> error {r.status_code}")
            elif path == "/api/chat" and not (r.get_json() or {}).get("answer"):
                problems.append(f"chat '{body['message']}' gave no answer")
        except Exception as e:  # noqa: BLE001
            problems.append(f"{method} {path} -> {type(e).__name__}: {e}")
    return problems
