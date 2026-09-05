#!/usr/bin/env python
"""PathSense server entry point.

Why this file exists. The backend can legitimately be imported two ways --
`app` (from inside `backend/`) and `backend.app` (from the repository root) --
because `backend/app.py` carries a relative/absolute import fallback. That
flexibility is useful for tests, but it makes the *startup command* depend on
the directory you happen to be standing in:

    cd backend && uvicorn app:app --reload            works
    cd backend && uvicorn backend.app:app --reload    ModuleNotFoundError
    cd .        && uvicorn backend.app:app --reload   works
    cd .        && uvicorn app:app --reload           ModuleNotFoundError

None of that is a bug in the application; it is how Python resolves module
names against `sys.path`, and no amount of restructuring makes both spellings
work from both places. So rather than restructure the package, this script
fixes the working directory and the import path itself and then starts the
server. It behaves identically no matter where it is invoked from:

    python run.py                     from the repository root
    python C:\DOW\PathSense\run.py   from anywhere at all
    python ../run.py                  from inside backend/

`--reload` is supported: PYTHONPATH is exported before uvicorn forks its
reloader, so the child process resolves `backend.app` the same way the parent
does.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(ROOT, "backend")

# Both spellings resolve after this: `backend.app` (root on the path) and
# `app` / `utils.*` / `pathmemory.*` (backend on the path). The backend's own
# try/except import fallback then works whichever one the loader picks.
for path in (ROOT, BACKEND):
    if path not in sys.path:
        sys.path.insert(0, path)

# The reloader spawns a fresh interpreter, which does not inherit sys.path
# edits -- only the environment. Export it so the child resolves the app too.
_existing = os.environ.get("PYTHONPATH", "")
_wanted = os.pathsep.join([ROOT, BACKEND])
if _wanted not in _existing:
    os.environ["PYTHONPATH"] = (
        _wanted + (os.pathsep + _existing if _existing else ""))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the PathSense backend.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true",
                        help="restart on source changes (development)")
    args = parser.parse_args(argv)

    import uvicorn
    uvicorn.run(
        "backend.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        reload_dirs=[BACKEND] if args.reload else None,
    )


if __name__ == "__main__":
    main()
