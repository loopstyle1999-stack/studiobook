"""One double-click launcher: start the server, then open it in its own window.

start.bat / start-lan.bat call this instead of ``python -m studiobook.app`` so a
clone behaves like a small desktop program rather than a web project:

* the page opens in an Edge/Chrome *app* window - no tabs, no address bar;
* a second double-click does not start a second server, it just re-opens the
  window of the one already running;
* if port 5000 is busy the next free port is used and printed;
* in LAN mode the addresses other phones can type are printed too.

Flask still serves the requests, through werkzeug's threaded server, so a whole
studio can use one laptop at the same time.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser

from . import __version__, netinfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PORT = 5000


def probe(port: int, timeout: float = 0.6):
    """Ask whatever is listening on this port whether it is another StudioBook."""
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload if isinstance(payload, dict) and payload.get("app") == "studiobook" else None
    except Exception:
        return None


def port_free(port: int, host: str = "0.0.0.0") -> bool:
    """True when nothing is listening on this port yet.

    A plain bind() is not enough on Windows: the server sockets are created with
    SO_REUSEADDR, so a second process may bind the wildcard address on top of a
    server already sitting on 127.0.0.1 and then never see a request. Asking the
    port whether somebody answers is the only reliable check.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
        probe_socket.settimeout(0.3)
        if probe_socket.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def choose_port(start: int, host: str, tries: int = 20) -> int:
    for port in range(start, start + tries):
        if port_free(port, host):
            return port
    return start


def find_running(start: int, lan: bool, tries: int = 4):
    """Another StudioBook started a moment ago? Reuse it instead of a second server."""
    for port in range(start, start + tries):
        payload = probe(port)
        if payload and bool(payload.get("lan")) == lan:
            return port
    return None


def browser_exe():
    """Edge ships with Windows 10/11; Chrome is the fallback. macOS and Linux too."""
    candidates = []
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if not base:
            continue
        candidates.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
        candidates.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    candidates += [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for name in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def open_window(url: str, size: str = "1280,900", app_mode: bool = True) -> bool:
    """Open the app window. Returns False when it fell back to the normal browser."""
    if app_mode:
        exe = browser_exe()
        if exe:
            try:
                subprocess.Popen(
                    [exe, f"--app={url}", f"--window-size={size}",
                     "--no-first-run", "--no-default-browser-check"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return True
            except OSError:
                pass
    webbrowser.open(url)
    return False


def banner(port: int, lan: bool):
    """ASCII only: a Windows console in a Chinese locale would mangle anything else."""
    line = "-" * 52
    print()
    print("  StudioBook")
    print("  " + line)
    print(f"  This computer : http://127.0.0.1:{port}/login")
    if lan:
        links = netinfo.share_links(port)
        if links:
            print(f"  Same Wi-Fi    : {links[0]}/login")
            for extra in links[1:]:
                print(f"                  {extra}/login")
        else:
            print("  Same Wi-Fi    : no network address found, check the Wi-Fi connection")
        print()
        print("  Phones and other computers on this Wi-Fi use the address above.")
        print("  Settings -> LAN sharing shows it as a QR code.")
    print()
    print("  Keep this window open. Close it to stop StudioBook.")
    print(flush=True)


def bind_server(app, host: str, port: int, tries: int = 20):
    """Bind the first port that is really free, so two starts never share one."""
    from werkzeug.serving import make_server

    for candidate in range(port, port + tries):
        if not port_free(candidate):
            continue
        try:
            return make_server(host, candidate, app, threaded=True), candidate
        except OSError:
            continue
    raise OSError(f"no free port between {port} and {port + tries - 1}")


def serve(server):
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="studiobook-desktop",
        description="Start StudioBook and open it in its own window.",
    )
    parser.add_argument("--lan", action="store_true", help="accept connections from other devices on this network")
    parser.add_argument("--port", type=int, help="fixed port (default: 5000, or the next free one)")
    parser.add_argument("--no-window", action="store_true", help="do not open a browser window")
    parser.add_argument("--browser", action="store_true", help="use the normal browser instead of an app window")
    args = parser.parse_args(argv)

    host = "0.0.0.0" if args.lan else "127.0.0.1"
    start = args.port or int(os.environ.get("PORT") or DEFAULT_PORT)

    already = find_running(start, args.lan)
    if already:
        url = f"http://127.0.0.1:{already}/login?role=teacher"
        print(f"  StudioBook is already running on port {already}.")
        running_version = (probe(already) or {}).get("version", "")
        if running_version and running_version != __version__:
            print(f"  That copy is version {running_version}, this folder is {__version__}.")
            print("  Close its window and start again to pick up the new version.")
        if not args.no_window:
            open_window(url, app_mode=not args.browser)
        return 0

    port = choose_port(start, host)
    if port != start:
        if probe(start) is None:
            print(f"  Port {start} is held by another program - most likely an old StudioBook")
            print(f"  window that is still open. Close it and start again to stay on {start}.")
        print(f"  Using port {port} instead.")

    os.environ["STUDIOBOOK_HOST"] = host
    os.environ["PORT"] = str(port)
    os.environ.setdefault("STUDIOBOOK_DB", os.path.join(ROOT, "studiobook.db"))

    from .app import _sweeper, create_app

    app = create_app()
    app.config["LAN_MODE"] = args.lan
    app.config["PORT"] = port
    if os.environ.get("STUDIOBOOK_NO_SWEEP", "") != "1":
        _sweeper(app)

    server, port = bind_server(app, host, port)
    app.config["PORT"] = port
    os.environ["PORT"] = str(port)

    banner(port, args.lan)
    if not args.no_window:
        url = f"http://127.0.0.1:{port}/login?role=teacher"
        threading.Timer(0.8, lambda: open_window(url, app_mode=not args.browser)).start()
    serve(server)
    print("  StudioBook stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
