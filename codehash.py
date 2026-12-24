"""A short hash of the app's Python code: the *.py files in this folder (server.py, codehash.py) and in azplot/.

The server computes it once at import and reports it in /api/health as "code"; start.sh runs this file to hash
the files on disk now. When the two differ, the server process is older than its code and must be restarted.
(2026-12-17: a server started before POST /api/plotly existed answered the new page with 405 "Method Not
Allowed", because the page is read from disk on every request and the Python code only at startup.)

    python3 codehash.py [folder]     prints the hash of the code in folder (default: this one)

Standard library only: start.sh runs it with any python3.
"""
import glob
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def code_hash(root=HERE):
    """sha1 of the names and contents of root/*.py and root/azplot/*.py, first 12 hex digits."""
    root = os.path.abspath(root)
    files = sorted(glob.glob(os.path.join(root, "*.py")) + glob.glob(os.path.join(root, "azplot", "*.py")))
    h = hashlib.sha1()
    for f in files:
        h.update(os.path.relpath(f, root).encode() + b"\0")
        try:
            with open(f, "rb") as fh:
                h.update(fh.read())
        except OSError:              # removed between the listing and the read (an editor saving it)
            h.update(b"\0unreadable")
        h.update(b"\0")
    return h.hexdigest()[:12]


if __name__ == "__main__":
    print(code_hash(sys.argv[1] if len(sys.argv) > 1 else HERE))
