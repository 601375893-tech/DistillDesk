"""Start or reuse only this independent workbench; never stop other services."""
import json
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = 'distilldesk'
PORT = 8796
URL = "http://127.0.0.1:" + str(PORT)

def healthy():
    try:
        with urllib.request.urlopen(URL + "/api/health", timeout=1) as response:
            health = json.load(response)
        return (health.get("app") == APP
                and Path(health.get("data_dir", "")).resolve() == (ROOT / "data").resolve())
    except Exception:
        return False

if __name__ == "__main__":
    if not healthy():
        logs = ROOT / "data" / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        with (logs / "server.log").open("a") as output:
            process = subprocess.Popen(
                [sys.executable, str(ROOT / "server.py"), "--port", str(PORT), "--data", str(ROOT / "data")],
                cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                start_new_session=True)
        for _ in range(40):
            if healthy(): break
            if process.poll() is not None: break
            time.sleep(.15)
    if not healthy():
        raise SystemExit("启动失败：端口可能被其他服务占用，请查看 data/logs/server.log；未终止任何其他服务。")
    print(URL)
    if "--no-open" not in sys.argv:
        webbrowser.open(URL)
