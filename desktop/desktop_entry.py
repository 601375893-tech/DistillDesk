"""Entry point run with isolated Python by DistillDesk.app."""
import argparse
import contextlib
import os
import sqlite3
import tempfile
from pathlib import Path
import sys
from threading import Thread
import time

# The editable source tree keeps this in desktop/, the bundle alongside server.py.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE if (HERE / "server.py").is_file() else HERE.parent))

from server import Server, __version__


def prepare_demo(destination):
    """Publish the initial demo only after its sample exports and DB are complete."""
    from scripts.demo import build
    if destination.exists() or destination.is_symlink():
        build(destination)  # accepts only a marked, initialized demo
        return
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".preparing-") as temp:
        stage = Path(temp).resolve() / "sample"
        build(stage)
        # Only the brand-new fixture uses these paths. Never rewrite a user DB.
        with contextlib.closing(sqlite3.connect(stage / "distill.sqlite3")) as db, db:
            old, new = str(stage) + "/", str(destination.resolve()) + "/"
            db.execute("UPDATE sources SET path=replace(path,?,?)", (old,new))
            db.execute("UPDATE events SET error=replace(error,?,?) WHERE step='export_task'", (old,new))
        if destination.exists() or destination.is_symlink():
            raise FileExistsError("Demo destination changed during creation.")
        stage.rename(destination)


def main():
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"  # also inherited by optional workers
    parent = os.getppid()
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--data", type=Path)
    choice.add_argument("--demo-dir", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.demo_dir:
        with contextlib.redirect_stdout(sys.stderr):
            prepare_demo(args.demo_dir)
    with Server(("127.0.0.1", args.port), args.data or args.demo_dir) as service:
        def watch_launcher():
            # NSApplication can be force-quit before applicationWillTerminate.
            while parent != 1 and os.getppid() == parent:
                time.sleep(1)
            service.shutdown()

        Thread(target=watch_launcher, daemon=True).start()
        route = "#tasks" if service.demo else ""
        print(f"DistillDesk {__version__}  http://127.0.0.1:{service.server_port}/{route}", flush=True)
        service.serve_forever(poll_interval=0.2)


if __name__ == "__main__":
    main()
