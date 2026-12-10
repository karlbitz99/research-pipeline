# iPhone app internals

How the iPhone app is built and tested. To install and use it, see [Research Relay on iPhone](ios.md).

## How the app works

`ios/` is a [Briefcase](https://briefcase.readthedocs.io/) project. A
[Toga](https://toga.readthedocs.io/) `WebView` (WKWebView) shows the dashboard, so the whole app
stays in Python.

- `ios/src/researchrelay/app.py` copies `IDENTITY.md`, `CONTEXT.md`, `stages/`, `references/` and
  `fixtures/` from the read-only bundle into `Documents/ResearchRelay/` at each launch, leaving
  `runs/` alone. It takes in any keys from the Mac (`keyimport.py`, which has no iOS imports so
  the desktop tests run it), loads the saved keys, starts the dashboard from `dashboard/server.py` on
  `127.0.0.1` in a background thread, and shows it in the web view. Links that leave the
  dashboard go to Safari.
- `ServerKeeper` in the same file checks the listening socket each time the app returns to the
  screen and binds a new one if iOS took it back. The new socket serves the same `Dashboard`
  object, so the session token, jobs and run locks carry over.
- `ios/src/researchrelay/native.py` reaches iOS through
  [rubicon-objc](https://rubicon-objc.readthedocs.io/): the Keychain, the PDF renderer, the share
  sheet and background time. The app passes it to `Dashboard(root, native=...)`. On the desktop
  `native` is `None`, and the dashboard behaves as before.
- The app points the stdlib `ssl` module at certifi's certificate bundle, which httpx already
  uses. The app's own OpenSSL has no system certificates.
- `Info.plist` adds `NSAllowsLocalNetworking`, so the web view may load `http://127.0.0.1`, plus
  `UIFileSharingEnabled` and `LSSupportsOpeningDocumentsInPlace`, so the Files app shows
  `Documents`. The dashboard's Host and Origin checks accept the web view unchanged.
- The pipeline is installed as its own wheel (`uv build`), so the `importlib.metadata` lookups in
  `dependency_versions()` work and `implementation_hash()` matches the desktop.
- No code under `src/research_pipeline/` changed for iOS. The code path has no subprocess, fork
  or multiprocessing, and `fcntl` locks, `sqlite3` and threads all work on iOS. The dashboard
  lives outside `src/research_pipeline/`, so its iPhone routes don't change the implementation
  hash.

Sizes: the simulator Debug build is 152 MB (56 MB of packages, 50 MB standard library, 43 MB
frameworks). An unsigned Release build for a device is 146 MB, with each extension module
wrapped in its own framework as the App Store requires. An App Store download would be smaller
after thinning and compression; that has not been measured.

### The PDF renderer

The PDF is drawn with `UIPrintPageRenderer` and the web view's print formatter, the route iOS
uses to print a web page. `WKWebView.createPDF` was the first idea, but it draws the page as it
looks on screen, on one long page, and ignores the print styles.

### Native routes

The routes behind key entry, PDF saving and downloads (`/api/native/keys`, `/pdf` and `/file`)
exist only in the app and answer 404 on the desktop. In the app they have the same
loopback-only, session-token and Origin checks as every other request.

### Notes for working on the app

- **Rubicon and properties.** Rubicon returns some Objective-C properties as values and others as
  methods, depending on how the SDK declares them; class properties such as
  `NSLocale.currentLocale` and properties of some private subclasses come back as methods.
  Assigning to a property rubicon does not recognise only sets a Python attribute and changes
  nothing. `native.py` reads properties with `value()`, which accepts either, and sets them with
  explicit setters such as `setModalPresentationStyle`.
- **The share sheet is a form sheet.** From iOS 26 the share sheet is a popover by default, even on
  an iPhone. In this app the popover loses its anchor (its `sourceView` reads back nil however it
  is set) and opens squeezed into the bottom-right corner, laid out for a landscape screen, on the
  Simulator and on an iPhone alike. Presented as a form sheet, it slides up from the bottom on an
  iPhone and would sit in the middle on an iPad.
- **`briefcase run` is not used for the Simulator.** It deletes the app, with its runs, before
  installing, and launches it before a key file could be copied in. `build_app.sh` runs
  `briefcase build`, then installs and launches with `simctl` and follows the log with the same
  filter Briefcase uses.

## What has been verified

| Where | What | Result |
| --- | --- | --- |
| iPhone 17 Pro simulator, iOS 26.5 | `build_app.sh` for the Simulator; app icon and launch screen | pass |
| | Keys carried from a `.env` (dummy values): only names printed, saved in the Keychain at launch, the file deleted, both keys shown as set | pass |
| | `urban-trees` demo, all six gates, also after a pause and after **Retry execution**: report byte-identical to the desktop (`architecture` was checked the same way in the first trial) | pass |
| | Keys saved, reloaded after a relaunch and removed; no key form on the desktop | pass |
| | The keyboard leaves the focused field visible | pass |
| | HTTPS with certificate checks, through httpx and the stdlib `ssl` module | pass |
| | Save as PDF (4 Letter pages with the print layout) and Download Markdown, then Save to Files; the share sheet slides up from the bottom | pass |
| | Source links open in Safari | pass |
| | App in the background during a stage; paused for 20 s; closed by iOS after 60 s, then **Retry execution**; network socket closed while away | pass |
| iPhone 14 Pro, iOS 27.2.1 | `build_app.sh --device`: signed, installed and opened; the app set up its workspace | pass |
| | HTTPS with certificate checks (`RELAY_TLS_CHECK=1`), through httpx and the stdlib `ssl` module | pass |
| | `urban-trees` demo: report byte-identical to the desktop; Save as PDF made the PDF | pass |
| | Share sheet before the form-sheet fix: squeezed into the bottom-right corner, as in the Simulator | fixed since |

The Simulator didn't pause the app in the background, so the pause was made by stopping the
app's process with `SIGSTOP` and resuming it with `SIGCONT`. After a 60-second stop the Simulator
closed the app, which stood in for iOS closing a paused app.

## Checking a build

`ios/src/researchrelay/checks.py` has three checks. None of them runs in a normal launch; each is
switched on by an environment variable and reports to the app's log, never to a file.

| Variable | What it does |
| --- | --- |
| `RELAY_TLS_CHECK=1` | One unauthenticated HTTPS request through httpx (model and search calls) and one through the stdlib `ssl` module (source downloads), to show that certificates verify. It sends no keys and spends no credits. |
| `RELAY_SLOW_FIXTURE=SECS` | Each scripted demo reply waits SECS seconds, so a stage is still running when the app leaves the screen. |
| `RELAY_RECLAIM_SOCKET=1` | Closes the dashboard's listening socket when the app leaves the screen, as iOS may do. |

In the Simulator, prefix the variable with `SIMCTL_CHILD_` and read the log:

```sh
SIMCTL_CHILD_RELAY_TLS_CHECK=1 xcrun simctl launch --terminate-running-process booted io.github.yourname.researchrelay
xcrun simctl spawn booted log show --last 2m --style compact --predicate 'process == "Research Relay"' | grep Python
```

On an iPhone, the app's output goes to the phone's system log, which `devicectl --console` does
not show. Open the Mac's Console app, select the iPhone, click **Start streaming**, type `Check:`
in the search field and press Return. Then launch the app with the variable (use your own bundle
ID):

```sh
xcrun devicectl device process launch --device UDID --terminate-existing --environment-variables '{"RELAY_TLS_CHECK": "1"}' io.github.yourname.researchrelay
```

## Building the compiled packages

`ios/scripts/build_wheels.sh` builds what PyPI doesn't provide for iOS into
`ios/build-inputs/`, and `build_app.sh` runs it first. It reads versions and hashes from
`uv.lock` and checks every source download against `uv.lock`, the package's own `Cargo.lock` or
lxml's pinned hashes. A package already built for the locked version is skipped; delete
`ios/build-inputs` to start over.

### Python version

Official CPython iOS support starts at 3.13. Briefcase 0.4.7 and cibuildwheel 4.3.5 both ship
BeeWare's `Python-3.13-iOS-support.b18` (CPython 3.13.18). The project allows
`requires-python = ">=3.11,<3.14"` and keeps `.python-version` at 3.11, which leaves every locked
version unchanged. The desktop stays on 3.11.8, where the saved examples keep replaying, and the
iOS build can install the project, because pip only checks that `Requires-Python` accepts 3.13.

A run made on the phone therefore can't be strictly replayed on the desktop, or the reverse.
Relaxing replay's version check to the minor version would change `engine.py`, and with it the
implementation hash, so the current runtime would first have to be bundled under `legacy/`.

On 3.13 against the same lock, everything passes except the two saved-example replays
(`test_published_examples_remain_replayable_with_frozen_contracts`). Replay compares the recorded
dependency versions, including the exact Python version, and the examples were recorded on
3.11.8. With only that check bypassed in a scratch script, both examples replay byte-identically
on 3.13.

### Compiled packages

Built with `cibuildwheel --platform ios` for `cp313` on two slices, `arm64_iphoneos` (device) and
`arm64_iphonesimulator`, at the versions in `uv.lock`. Every extension module was checked with
`vtool`: each targets `IOS` or `IOSSIMULATOR` and links only `@rpath/Python.framework` plus the
system `libiconv`, `libz` and `libSystem`, all of which iOS provides.

| Package | Version | Kind | Result | Time, both slices* | Workaround |
| --- | --- | --- | --- | --- | --- |
| pydantic-core | 2.50.5 | Rust/PyO3 | pass | 1.5–3 min | none |
| ormsgpack | 1.13.1 | Rust/PyO3 | pass | 19 s | none |
| orjson | 3.13.0 | Rust/PyO3 | pass | 14 s | none |
| uuid-utils | 0.19.0 | Rust/PyO3 | pass with patch | 15 s | add iOS to `mac_address`; drop abi3 |
| lxml | 6.1.3 | C + libxml2/libxslt | pass with prebuilt libraries | 48 s, plus 16 s per slice for the libraries | cross-compile static libxml2 2.15.2 and libxslt 1.1.45 |
| zstandard | 0.25.0 | C | pass with patch | 17 s | remove the optional `cffi` build requirement |
| xxhash | 4.1.0 | C | iOS wheels on PyPI | – | – |
| regex | 2026.11.19 | C, lazy import | pass | 9 s | none |
| pyyaml | 6.0.4 | optional C | pass, pure-Python fallback | 7 s | none |
| charset-normalizer | 3.5.3 | C | iOS wheels on PyPI | – | – |

\* Times are from an M-series Mac. The first Rust build also compiles `maturin` from source for
each slice (about a minute each), because pip finds no maturin wheel for the cross-build
platform; later builds reuse pip's cache.

Two locked packages have no iOS wheel and are never imported: `hf-xet` (pulled in by
huggingface-hub on arm64) and `sqlite-vec`. The app installs its pins with `--no-deps` and leaves
both out.

Why each workaround is needed:

- **zstandard** lists `cffi` as a build requirement. In the cross-build environment pip tries to
  compile `cffi` for iOS and fails on the missing `libffi` headers. zstandard's `setup.py`
  already treats cffi as optional, so the script deletes those two lines.
- **uuid-utils** depends on the `mac_address` crate 1.1.8, which has a `cfg` branch for macOS but
  none for iOS, so it fails to compile. Adding `target_os = "ios"` next to `macos` is enough,
  because `nix` already supports iOS. Separately, PyO3's abi3 build links `-lpython3.10` on iOS
  instead of `Python.framework`, so the script drops the `abi3-py310` feature and builds a regular
  `cp313` wheel. Both are worth reporting upstream.
- **lxml** builds its bundled libraries with plain `./configure` and no `--host`, so it cannot
  cross-compile them. The iOS SDK has `libxml2` headers, but `libxslt` and `libexslt` come only as
  link stubs with no headers. The script cross-compiles static libxml2 and libxslt (the versions
  and hashes lxml 6.1.3 pins), points `XML2_CONFIG` and `XSLT_CONFIG` at them, and adds
  `-liconv`, which lxml drops from the link flags.
- **Rust packages:** declare `xbuild-tools = ["cargo", "rustc", "rustup"]` and **do not set
  `CARGO_BUILD_TARGET`**. maturin works out the iOS target from cibuildwheel's cross-build
  environment by itself. Setting the variable also compiles maturin for iOS, macOS kills that
  binary (exit -9), and pip caches the broken wheel in `~/.cache/pip/wheels`.

### After a dependency bump

Rerun `build_app.sh`; `build_wheels.sh` picks up the new versions and hashes from `uv.lock`. The
text patches (zstandard's `cffi` line, the `mac_address` cfg, uuid-utils' abi3 feature) may stop
matching after an upstream release; that package's build then fails and the script names its log.
Each package can switch to PyPI, as xxhash and charset-normalizer already have, once it publishes
iOS wheels; for pydantic-core that is
[pydantic/pydantic#12739](https://github.com/pydantic/pydantic/issues/12739).

## Pinned tool versions

| Tool | Version |
| --- | --- |
| Xcode | 26.6 (17F113) |
| Simulator runtime | iOS 26.5 |
| Rust | 1.100.1, targets `aarch64-apple-ios` and `aarch64-apple-ios-sim` |
| cibuildwheel | 4.3.5 |
| Briefcase | 0.4.7, template v0.4.7 |
| Toga | 0.5.7 |
| rubicon-objc | 0.5.7 |
| Python support package | `Python-3.13-iOS-support.b18` (CPython 3.13.18) |
