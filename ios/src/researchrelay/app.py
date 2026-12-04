"""Research Relay on iOS: the local dashboard served in-process and shown in a WebView.

The dashboard runs on 127.0.0.1 inside the app, exactly as it does on a desktop. Research
data lives in the app's Documents folder; the stage contracts and fixtures are copied there
from the read-only app bundle at each launch.
"""

import shutil
import threading
from pathlib import Path

import toga
from toga.style import Pack

from dashboard.server import Dashboard, DashboardServer

# Workspace files bundled next to this package (see `sources` in ios/pyproject.toml).
BUNDLED = ("IDENTITY.md", "CONTEXT.md", "stages", "references", "fixtures")
PREFERRED_PORT = 8765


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


def start_server(root: Path) -> tuple[Dashboard, DashboardServer]:
    dashboard = Dashboard(root)
    try:
        server = DashboardServer(("127.0.0.1", PREFERRED_PORT), dashboard)
    except OSError:
        # In the simulator the Mac's own dashboard may already hold the port.
        server = DashboardServer(("127.0.0.1", 0), dashboard)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2},
                              name="dashboard", daemon=True)
    thread.start()
    return dashboard, server


class ResearchRelay(toga.App):
    def startup(self):
        bundle = Path(__file__).resolve().parents[1]
        root = prepare_workspace(bundle, Path.home() / "Documents")
        self.dashboard, self.server = start_server(root)
        url = f"http://127.0.0.1:{self.server.server_address[1]}/"
        print(f"Research Relay: {url} (workspace {root})", flush=True)
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = toga.WebView(url=url, style=Pack(flex=1))
        self.main_window.show()


def main():
    return ResearchRelay()
