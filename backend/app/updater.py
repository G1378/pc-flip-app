"""Self-update: compare the local checkout with origin/<branch>; fast-forward only; never overwrite local edits."""
import os, subprocess, threading
REPO = os.getenv("REPO_DIR", "/repo")
BRANCH = os.getenv("UPDATE_BRANCH", "main")

def _git(*a, t=30):
    return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, timeout=t)

def _ready():
    if os.getenv("UPDATE_ENABLED", "true").lower() != "true" or not os.path.isdir(f"{REPO}/.git"): return False
    if url := os.getenv("UPDATE_REPO_URL"):
        if _git("remote", "get-url", "origin").stdout.strip() != url: _git("remote", "set-url", "origin", url)
    return True

def current():
    return _git("rev-parse", "--short", "HEAD").stdout.strip() if os.path.isdir(f"{REPO}/.git") else "unknown"

def status():
    if not _ready(): return {"enabled": False, "commit": current()}
    f = _git("fetch", "--quiet", "origin", BRANCH)
    if f.returncode: return {"enabled": True, "commit": current(), "error": "Can't reach the repo: " + f.stderr.strip()[:120]}
    behind = int(_git("rev-list", "--count", f"HEAD..origin/{BRANCH}").stdout.strip() or 0)
    dirty = bool(_git("status", "--porcelain", "--untracked-files=no").stdout.strip())
    return {"enabled": True, "commit": current(), "latest": _git("rev-parse", "--short", f"origin/{BRANCH}").stdout.strip(),
            "behind": behind, "dirty": dirty}

def apply():
    s = status()
    if not s.get("enabled") or s.get("error"): return {"ok": False, **s}
    if not s["behind"]: return {"ok": True, "updated": False, **s}
    if s["dirty"]: return {"ok": False, "error": "Local changes would be overwritten. Commit or stash them first.", **s}
    m = _git("merge", "--ff-only", f"origin/{BRANCH}")
    if m.returncode: return {"ok": False, "error": "Not a fast-forward: " + m.stderr.strip()[:120], **s}
    threading.Timer(1.0, lambda: os._exit(0)).start()   # container restart policy brings the new code up
    return {"ok": True, "updated": True, "commit": current()}
