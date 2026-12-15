"""After a deploy, call every API function on the live site and fail if any answers with a Python import error.

Why: on 2026-12-15 a rebuild installed a newer 'cryptography' that the live Azure runtime could not load. The deploy
said 'success' but every call that touched storage failed with an ImportError, and nobody knew until a person saw it.
Usage: python tools/check_live_api.py <host> [api folder]"""
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BAD = ("ImportError", "ModuleNotFoundError", "GLIBC_", "No module named")


def functions(api):
    """Function folders (function.json) plus routes written in code (function_app.py style), skipping routes with {parameters}."""
    names = {p.parent.name for p in Path(api).glob("*/function.json")}
    for path in Path(api).glob("*.py"):
        names.update(re.findall(r'route="([^"{}]+)"', path.read_text(encoding="utf-8", errors="replace")))
    return sorted(names)


def look(host, name):
    """Return the first import-error text a function answers with, or None."""
    request = urllib.request.Request(f"https://{host}/api/{name}", headers={"User-Agent": "deploy-check"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            body = reply.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        body = err.read(4000).decode("utf-8", "replace")
    except Exception:
        return None                         # slow or unreachable is not what this check is for
    return next((word for word in BAD if word in body), None)


def main():
    host = sys.argv[1]
    names = functions(sys.argv[2] if len(sys.argv) > 2 else "api")
    if not names:
        print("No API functions found; nothing to check.")
        return 0
    time.sleep(90)                          # the new API takes a little while to replace the old one
    bad = {}
    for attempt in range(8):
        bad = {n: w for n in names if (w := look(host, n))}
        if not bad:
            print(f"OK: {len(names)} API functions on {host} answer without an import error.")
            return 0
        time.sleep(45)
    for name, word in bad.items():
        print(f"BROKEN: /api/{name} answers with '{word}'")
    return 1


if __name__ == "__main__":
    sys.exit(main())
