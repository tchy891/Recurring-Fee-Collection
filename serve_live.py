"""Publish the app on a public URL through a Cloudflare quick tunnel.

Starts Streamlit bound to the loopback interface, then opens a tunnel to it and
prints the public https address. Stop everything with Ctrl+C.

The tunnel binary is Cloudflare's own `cloudflared`, downloaded once into
tools/ from the official GitHub release if it is not already there.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
PORT = int(os.environ.get("RFC_PORT", "8501"))

CLOUDFLARED_URLS = {
    "win32": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe",
    "darwin": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-amd64.tgz",
    "linux": "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64",
}
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")

BANNER = "=" * 66


def log(message: str = "") -> None:
    print(message, flush=True)


def ensure_cloudflared() -> Path:
    TOOLS.mkdir(exist_ok=True)
    name = "cloudflared.exe" if sys.platform == "win32" else "cloudflared"
    target = TOOLS / name
    if target.exists():
        return target

    url = CLOUDFLARED_URLS.get(sys.platform)
    if not url or url.endswith(".tgz"):
        raise SystemExit(
            "Install cloudflared yourself for this platform, then re-run:\n"
            "  https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/")

    log(f"Downloading cloudflared from {url}")
    log("(Cloudflare's official release, about 80 MB, downloaded once.)")
    try:
        with urllib.request.urlopen(url, timeout=180) as response, open(target, "wb") as fh:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = response.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if total:
                    pct = done * 100 // total
                    print(f"\r  {pct:3d}%  {done // 1048576} MB", end="", flush=True)
        print()
    except (urllib.error.URLError, OSError) as exc:
        if target.exists():
            target.unlink()
        raise SystemExit(f"Could not download cloudflared: {exc}")

    if sys.platform != "win32":
        target.chmod(0o755)
    return target


def wait_for_health(timeout: int = 90) -> bool:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{PORT}/_stcore/health"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(1)
    return False


def start_streamlit() -> subprocess.Popen:
    env = dict(os.environ)
    env["RFC_PUBLIC"] = "1"             # the app shows its live-mode warnings
    env["RFC_NO_DEMO_ACCOUNTS"] = "1"   # no shared demo logins on a public URL
    cmd = [sys.executable, "-m", "streamlit", "run", "app.py",
           f"--server.port={PORT}",
           "--server.address=127.0.0.1",
           "--server.headless=true",
           "--server.enableCORS=false",
           "--server.enableXsrfProtection=true",
           "--browser.gatherUsageStats=false"]
    return subprocess.Popen(cmd, cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start_tunnel(binary: Path) -> tuple:
    cmd = [str(binary), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", bufsize=1)
    found: dict = {}

    def reader() -> None:
        for line in proc.stdout:
            match = URL_RE.search(line)
            if match and "url" not in found:
                found["url"] = match.group(0)

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    return proc, found


def main() -> int:
    log(BANNER)
    log("  Annual Fee Recurring Engine  -  LIVE MODE")
    log(BANNER)
    log()
    log("  This puts the app on a PUBLIC internet address.")
    log("  Anyone with the link reaches the sign-in page.")
    log()
    log("  - Shared demo logins (admin / operator) are switched off.")
    log("  - Register your own account on the Create account tab.")
    log("  - Do not load real cardholder data into a public instance.")
    log()
    answer = input("  Type YES to publish, anything else to cancel: ").strip()
    if answer.upper() != "YES":
        log("\n  Cancelled. Nothing was published.")
        return 0
    log()

    binary = ensure_cloudflared()

    log(f"Starting the app on port {PORT} ...")
    app = start_streamlit()
    if not wait_for_health():
        app.terminate()
        log("The app did not come up. Run run_app.bat first to see the error.")
        return 1
    log("App is healthy.")

    log("Opening the public tunnel ...")
    tunnel, found = start_tunnel(binary)

    deadline = time.time() + 60
    while time.time() < deadline and "url" not in found:
        if tunnel.poll() is not None:
            app.terminate()
            log("The tunnel exited before giving a URL.")
            return 1
        time.sleep(0.5)

    log()
    log(BANNER)
    if "url" in found:
        log("  LIVE AT:   " + found["url"])
    else:
        log("  The tunnel started but did not report a URL. Check its output above.")
    log("  LOCAL AT:  http://localhost:%d" % PORT)
    log(BANNER)
    log()
    log("  Leave this window open. Press Ctrl+C to stop and take it offline.")
    log()

    try:
        while True:
            if app.poll() is not None:
                log("The app stopped.")
                break
            if tunnel.poll() is not None:
                log("The tunnel stopped.")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        log("\nStopping ...")
    finally:
        for proc in (tunnel, app):
            try:
                proc.terminate()
                proc.wait(timeout=10)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        log("Taken offline.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        signal.default_int_handler(signal.SIGINT, None)
