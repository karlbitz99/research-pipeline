"""Checks for the simulator and test installs. None of them runs in a normal launch.

Each is switched on by an environment variable: SIMCTL_CHILD_<NAME>=... before
`xcrun simctl launch`, or `--environment-variables '{"<NAME>": "..."}'` for
`xcrun devicectl device process launch`. Results go to the console, never to a file.

RELAY_TLS_CHECK=1        One unauthenticated HTTPS GET through httpx (model and search calls)
                         and one through the stdlib ssl module (source downloads), to show
                         that certificates verify. No keys are sent and no credits are spent.
RELAY_SLOW_FIXTURE=SECS  Each scripted demo reply waits SECS seconds, so a stage is still
                         running when the app leaves the screen.
RELAY_RECLAIM_SOCKET=1   Close the dashboard's listening socket when the app leaves the
                         screen, as iOS may do to a suspended app.
"""

import os
import ssl
import threading
import time
import urllib.request

TLS_URL = "https://huggingface.co/robots.txt"


def install(app) -> None:
    delay = float(os.environ.get("RELAY_SLOW_FIXTURE") or 0)
    if delay > 0:
        from research_pipeline.adapters import FixtureClient

        reply = FixtureClient.model

        def slow_reply(self, request):
            time.sleep(delay)
            return reply(self, request)

        FixtureClient.model = slow_reply
        print(f"Check: each scripted model reply waits {delay:g} s.", flush=True)
    if os.environ.get("RELAY_TLS_CHECK") == "1":
        threading.Thread(target=tls_check, name="tls-check", daemon=True).start()


def backgrounded(app) -> None:
    if os.environ.get("RELAY_RECLAIM_SOCKET") == "1":
        app.keeper.server.socket.close()
        print("Check: closed the listening socket.", flush=True)


def tls_check() -> None:
    paths = ssl.get_default_verify_paths()
    print(f"Check: OpenSSL built-in CA file {paths.openssl_cafile} exists: "
          f"{os.path.exists(paths.openssl_cafile)}; using {paths.cafile}", flush=True)
    import httpx

    for name, fetch in [
        ("httpx", lambda: httpx.get(TLS_URL, timeout=20).status_code),
        ("stdlib ssl", lambda: urllib.request.urlopen(
            TLS_URL, timeout=20, context=ssl.create_default_context()).status),
    ]:
        try:
            print(f"Check: HTTPS through {name}: status {fetch()} from {TLS_URL}", flush=True)
        except Exception as exc:
            print(f"Check: HTTPS through {name} failed: {type(exc).__name__}: {exc}", flush=True)
