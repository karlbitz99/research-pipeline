"""Research Relay on iOS: the local dashboard served in-process and shown in a WebView.

The dashboard runs on 127.0.0.1 inside the app, exactly as it does on a desktop. Research
data lives in the app's Documents folder; the stage contracts and fixtures are copied there
from the read-only app bundle at each launch. Keys live in the Keychain (native.py); build_app.sh
can hand them over from the Mac's .env (keyimport.py).
"""

import os
import platform
import shutil
import socket
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

import certifi
import toga
from toga.style import Pack

from dashboard.server import Dashboard, DashboardServer
from researchrelay import checks, keyimport
from researchrelay.native import Device

# Workspace files bundled next to this package (see `sources` in ios/pyproject.toml).
BUNDLED = ("IDENTITY.md", "CONTEXT.md", "stages", "references", "fixtures")
LOOPBACK = "127.0.0.1"
# A fixed port keeps the page's origin, and so its saved settings, the same at each launch.
# The Simulator shares the Mac's loopback, so there it stays clear of a desktop dashboard's
# 8765. If the port is taken anyway, the app uses any free one.
PREFERRED_PORT = 8775 if platform.ios_ver().is_simulator else 8765
# Where build_app.sh puts keys from the Mac: the data container's Library, which the Files app
# never shows, rather than Documents.
KEY_IMPORT = Path.home() / "Library" / "keys-import.json"


def prepare_workspace(bundle: Path, documents: Path) -> Path:
    """Copy the bundled contracts into a writable workspace; never touch existing runs."""
    root = documents / "ResearchRelay"
    root.mkdir(parents=True, exist_ok=True)
    for name in BUNDLED:
        source, target = bundle / name, root / name
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            shutil.copy2(source, target)
    (root / "runs").mkdir(exist_ok=True)
    return root


class RelayServer(DashboardServer):
    """The dashboard server, made to stop rather than spin if iOS takes its socket back.

    socketserver ignores a failed accept() and tries again at once, which would loop
    forever on a dead socket. Here the failure ends serve_forever, and ServerKeeper binds a
    new socket.
    """

    broken = False

    def get_request(self):
        try:
            return super().get_request()
        except OSError:
            self.broken = True
            raise

    def service_actions(self):
        if self.broken:
            raise ConnectionAbortedError("The listening socket stopped accepting connections.")

    def handle_error(self, request, client_address):
        # The web view drops connections when the app is suspended or the page reloads.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class ServerKeeper:
    """Keeps the dashboard reachable on loopback across suspensions.

    A new socket reuses the same Dashboard, so its session token, jobs and run locks carry
    over and the open page keeps working. Only if the port is taken does the page reload.
    """

    def __init__(self, dashboard: Dashboard, moved):
        self.dashboard, self.moved = dashboard, moved
        self.lock = threading.Lock()
        self.server: RelayServer | None = None
        self.port = PREFERRED_PORT

    @property
    def url(self) -> str:
        return f"http://{LOOPBACK}:{self.port}/"

    def start(self) -> None:
        with self.lock:
            self.bind()

    def bind(self) -> bool:
        try:
            server = RelayServer((LOOPBACK, self.port), self.dashboard)
        except OSError:
            server = RelayServer((LOOPBACK, 0), self.dashboard)
        moved = server.server_address[1] != self.port
        self.server, self.port = server, server.server_address[1]
        threading.Thread(target=self.serve, args=(server,), name="dashboard", daemon=True).start()
        return moved

    def serve(self, server: RelayServer) -> None:
        try:
            server.serve_forever(poll_interval=0.2)
        except Exception as exc:
            print(f"Local server stopped ({type(exc).__name__}); binding a new socket.", flush=True)
            self.restore()

    def answers(self) -> bool:
        try:
            with socket.create_connection((LOOPBACK, self.port), timeout=3) as connection:
                connection.sendall(f"GET /manifest.webmanifest HTTP/1.0\r\n"
                                   f"Host: {LOOPBACK}:{self.port}\r\n\r\n".encode())
                response = b""
                while chunk := connection.recv(65536):  # Read to the end, as a browser would.
                    response += chunk
            return response.split(b" ")[1:2] == [b"200"]
        except OSError:
            return False

    def restore(self) -> None:
        """Bind a new socket unless the current one still answers."""
        with self.lock:
            if self.server and not self.server.broken and self.answers():
                return
            if self.server:
                self.server.shutdown()  # Returns at once if serve_forever already ended.
                self.server.server_close()
            moved = self.bind()
        print(f"Research Relay: serving again at {self.url}", flush=True)
        if moved:
            self.moved(self.url)


class ResearchRelay(toga.App):
    def startup(self):
        # The app's own OpenSSL has no system certificates; source downloads use the stdlib
        # ssl module, so point it at the same CA bundle httpx already uses.
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        bundle = Path(__file__).resolve().parents[1]
        root = prepare_workspace(bundle, Path.home() / "Documents")
        self.device = Device(self)
        self.import_keys()
        self.device.load_keys()
        self.dashboard = Dashboard(root, native=self.device)
        checks.install(self)
        self.keeper = ServerKeeper(self.dashboard, self.moved)
        self.keeper.start()
        print(f"Research Relay: {self.keeper.url} (workspace {root})", flush=True)
        self.webview = toga.WebView(url=self.keeper.url, on_navigation_starting=self.navigating,
                                    style=Pack(flex=1))
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = self.webview
        self.main_window.on_hide = self.backgrounded
        self.main_window.on_show = self.foregrounded
        self.main_window.show()

    def busy(self) -> bool:
        with self.dashboard.lock:
            return any(job["status"] in {"queued", "running"}
                       for job in self.dashboard.jobs.values())

    def backgrounded(self, window, **kwargs):
        self.device.begin_background(self.busy)
        checks.backgrounded(self)

    def foregrounded(self, window, **kwargs):
        self.device.end_background()
        if not self.busy():  # Keys never change under a running stage.
            self.import_keys()
        # A connection test can wait for seconds; keep it off the main thread.
        threading.Thread(target=self.keeper.restore, name="restore", daemon=True).start()

    def import_keys(self) -> None:
        try:
            names = keyimport.import_keys(KEY_IMPORT, self.device.save_keys)
        except keyimport.KeyImportError as exc:
            print(f"Research Relay: {exc}", flush=True)
        else:
            if names:
                print(f"Research Relay: Keychain updated from the Mac: {', '.join(names)}.",
                      flush=True)

    def moved(self, url: str) -> None:
        self.loop.call_soon_threadsafe(setattr, self.webview, "url", url)

    def navigating(self, widget, url, **kwargs) -> bool:
        """Keep the dashboard in the app and open source links in the browser."""
        parts = urlsplit(url)
        if parts.scheme in {"about", "blob", "data"} or (
                parts.scheme == "http" and parts.hostname == LOOPBACK and parts.port == self.keeper.port):
            return True
        if parts.scheme in {"http", "https"}:
            self.device.open_external(url)
        return False


def main():
    return ResearchRelay()
