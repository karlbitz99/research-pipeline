# Research Relay on iPhone: feasibility spike

Checked 4 December 2026 on an Apple-silicon Mac with macOS 26.6, Xcode 26.6 and the
iOS 26.5 simulator.

## Verdict

**Feasible.** The unmodified pipeline and dashboard run inside an iOS app. In the
iPhone 17 Pro simulator, both offline demos completed all six review gates:
`urban-trees` was approved gate by gate in the app, and `architecture` ran with review
pauses turned off. Both reports are byte-identical to the same demos on the desktop, and a
desktop replay of the phone's `urban-trees` run reproduces it exactly. Neither run made an
external request.

Nothing is blocked. All seven compiled packages build for iOS with cibuildwheel. Three of
them need a small, scripted workaround at build time (details below), and none needs a
change to their Python code or to ours. A Release build for a physical device also
compiles and links (ad-hoc signed). Not yet verified: running on a physical iPhone, and
live mode on iOS.

![The dashboard home screen in the iOS simulator](images/ios-simulator-home.png)
![A finished demo run in the iOS simulator](images/ios-simulator-demo-complete.png)

## What was tested

### Python version

Official CPython iOS support starts at 3.13, and Briefcase 0.4.7 and cibuildwheel 4.3.5
both ship BeeWare's `Python-3.13-iOS-support.b18` (CPython 3.13.18). Raising the pin to
`>=3.13,<3.14` changed no locked version. The only lockfile change was an extra
Emscripten-only dependency of `httpx2`, which never installs on macOS or iOS. On 3.13.3:

| Check | Result |
| --- | --- |
| `pytest` | 184 passed, 2 failed |
| `ruff check .` | passed |
| Fresh `architecture` and `urban-trees` demos with strict replay | both complete, byte-identical, no external requests |
| `check_submission.py` | stops at the 2 pytest failures |

Both failures are the saved-example replays
(`test_published_examples_remain_replayable_with_frozen_contracts`). Replay compares the
recorded dependency versions, including the exact Python version, and the examples were
recorded on 3.11.8. Nothing else differs: with only that gate bypassed in a scratch
script, both examples replay byte-identically on 3.13.

**Recommendation for master:** widen the range to `requires-python = ">=3.11,<3.14"`
instead of raising it, and keep `.python-version` at 3.11. This also leaves every locked
version unchanged. The desktop then stays on 3.11.8, where the examples keep replaying,
and the iOS build can still install the project, because pip only checks that the
project's `Requires-Python` accepts 3.13. This branch uses the widened range, and with it,
on 3.11.8, `check_submission.py` passes and `scripts/replay_example.py` reproduces both
examples byte for byte. On 3.13 against the same lock, pytest still shows only the two
version-gated failures.

A related consequence: a run made on the phone (Python 3.13.18) cannot be strictly
replayed on a desktop with another Python patch version, and the reverse is also true.
Relaxing that gate to the minor version would change `engine.py` and therefore the
implementation hash, so the current runtime would have to be bundled as `legacy/v5`
first (see CLAUDE.md).

### Compiled packages

Built with `cibuildwheel --platform ios` for `cp313` on two slices, `arm64_iphoneos`
(device) and `arm64_iphonesimulator`, at the versions in `uv.lock`. Every extension
module was checked with `vtool`: each targets `IOS` or `IOSSIMULATOR` and links only
`@rpath/Python.framework` plus the system `libiconv`, `libz` and `libSystem`, all of which
iOS provides.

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

\* Times are from an M-series Mac. The first Rust build also compiles `maturin` from source
for each slice (about a minute each), because pip finds no maturin wheel for the cross-build
platform; later builds reuse pip's cache.

Two locked packages have no iOS wheel and are never imported: `hf-xet` (pulled in by
huggingface-hub on arm64) and `sqlite-vec`. The app installs its pins with `--no-deps` and
leaves both out.

Why each workaround is needed:

- **zstandard** lists `cffi` as a build requirement. In the cross-build environment pip tries
  to compile `cffi` for iOS and fails on the missing `libffi` headers. zstandard's
  `setup.py` already treats cffi as optional, so the script deletes those two lines.
- **uuid-utils** depends on the `mac_address` crate 1.1.8, which has a `cfg` branch for
  macOS but none for iOS, so it fails to compile. Adding `target_os = "ios"` next to
  `macos` is enough, because `nix` already supports iOS. Separately, PyO3's abi3 build
  links `-lpython3.10` on iOS instead of `Python.framework`, so the script drops the
  `abi3-py310` feature and builds a regular `cp313` wheel. Both are worth reporting
  upstream.
- **lxml** builds its bundled libraries with plain `./configure` and no `--host`, so it
  cannot cross-compile them. The iOS SDK has `libxml2` headers, but `libxslt` and
  `libexslt` come only as link stubs with no headers. The script cross-compiles static
  libxml2 and libxslt (the versions and hashes lxml 6.1.3 pins), points `XML2_CONFIG` and
  `XSLT_CONFIG` at them, and adds `-liconv`, which lxml drops from the link flags.
- **Rust packages:** declare `xbuild-tools = ["cargo", "rustc", "rustup"]` and **do not set
  `CARGO_BUILD_TARGET`**. maturin works out the iOS target from cibuildwheel's cross-build
  environment by itself. Setting the variable also compiles maturin for iOS, macOS kills
  that binary (exit -9), and pip caches the broken wheel in `~/.cache/pip/wheels`.

### The app

`ios/` is a [Briefcase](https://briefcase.readthedocs.io/) project with a Toga
`WebView` (WKWebView) shell, so the whole app stays in Python:

- `ios/src/researchrelay/app.py` copies `IDENTITY.md`, `CONTEXT.md`, `stages/`,
  `references/` and `fixtures/` from the read-only bundle into
  `Documents/ResearchRelay/` at every launch, leaving `runs/` alone. It then starts the
  unmodified `dashboard/server.py` (`Dashboard` and `DashboardServer`) on `127.0.0.1` in a
  background thread and shows it in the WebView. It prefers port 8765 and takes a free
  port if that one is busy. In the simulator that matters, because the simulator shares the
  Mac's loopback interface.
- The dashboard's Host and Origin guard accepts the WebView unchanged.
- `Info.plist` adds `NSAllowsLocalNetworking`, plus `UIFileSharingEnabled` and
  `LSSupportsOpeningDocumentsInPlace` so the Files app can show `Documents`.
- The pipeline is installed as its own wheel (`uv build`), so the `importlib.metadata`
  lookups in `dependency_versions()` work, and `implementation_hash()` matches the desktop.
- No code under `src/` or `dashboard/` changed for iOS: the code path has no subprocess,
  fork or multiprocessing, and `fcntl` locks, `sqlite3` and threads all work on iOS.

Sizes: the simulator Debug build is 152 MB (56 MB of packages, 50 MB standard library,
43 MB frameworks). An unsigned Release build for a device
(`xcodebuild -sdk iphoneos CODE_SIGNING_ALLOWED=NO EXPANDED_CODE_SIGN_IDENTITY=-`) is
146 MB, with each extension module wrapped in its own framework as the App Store
requires. The App Store download would be smaller after thinning and compression; that
has not been measured.

## Build it yourself

You need a Mac with Xcode and an iOS simulator runtime, [uv](https://docs.astral.sh/uv/),
and Rust (`brew install rustup && rustup default stable`). None of these steps uses API
keys or makes paid calls.

```sh
ios/scripts/build_wheels.sh        # 4–6 minutes on an M-series Mac; writes ios/build-inputs/
cd ios
uvx --python 3.13 briefcase==0.4.7 create iOS
uvx --python 3.13 briefcase==0.4.7 run iOS    # pick a simulator; streams the app's log
```

In the app, scroll to **Practice laps** and tap **Try demo**.

To install the app on your own iPhone:

1. In `ios/pyproject.toml`, change `bundle = "com.example"` to a reverse-domain name you
   control.
2. Run `uvx --python 3.13 briefcase==0.4.7 open iOS` to open the generated Xcode project.
3. Under *Signing & Capabilities*, choose your team (a free Apple ID works), select your
   iPhone as the destination, and press Run.

After editing anything under `src/research_pipeline/`, rerun `build_wheels.sh`, which
rebuilds the project wheel. Then run `briefcase update iOS -r` followed by `briefcase run iOS`.

## Remaining work

- **Physical device.** Run the demo on a real iPhone. Check memory, speed, and whether
  WKWebView reaches `127.0.0.1` there exactly as it does in the simulator.
- **API keys in the Keychain.** `adapters.py` and the dashboard read `HF_TOKEN` and
  `SERPAPI_API_KEY` from `os.environ`. A small native settings screen, or a dashboard
  form backed by the Keychain through rubicon-objc, can fill `os.environ` before
  `Dashboard` starts. Don't ship a `.env` file in the app bundle.
- **Runs in Files.** Runs already go to `Documents/ResearchRelay/runs`, and the Files keys
  are set. For now the Files app also shows the copied contracts. Moving them to
  `Library/Application Support` would need the engine to accept a contracts root separate
  from the runs root.
- **Save as PDF.** `window.print()` does nothing in WKWebView. That needs a native bridge:
  call `WKWebView.createPDF(configuration:completionHandler:)` on the Toga widget's native
  view through rubicon-objc, then hand the file to a share sheet. The dashboard JavaScript
  needs a hook to request it, for example a `WKScriptMessageHandler` or a small
  dashboard endpoint the app watches.
- **Background suspension.** iOS suspends an app soon after it leaves the foreground. A
  live stage interrupted mid-request should fail like any other network error, and the
  existing **Retry** path is the way back; this has not been exercised on iOS yet. Check
  three things on a device: that retry works after a suspension, that the listening
  socket survives suspension (iOS can reclaim it; if so, rebind on resume), and whether
  `beginBackgroundTask` buys enough time to finish a model call.
- **Live mode and TLS.** Live mode has not been run on iOS. The first live test should
  confirm that HTTPS certificate verification works (`certifi` and `truststore` are
  installed).
- **Signing.** A free Apple ID installs for 7 days and then the app has to be reinstalled
  from Xcode. A paid Apple Developer account allows a year-long install, TestFlight, or
  the App Store. Apple's rules forbid downloading code, not running Python that ships in
  the app; BeeWare apps are published this way.
- **Rebuilding wheels on every dependency bump.** `build_wheels.sh` reads versions and
  hashes from `uv.lock`, so a bump just means rerunning it. The text patches (zstandard's
  `cffi` line, the `mac_address` cfg, uuid-utils' abi3 feature) may stop matching after an
  upstream release; that package's build then fails and the script names its log. Each
  package can switch to PyPI, as xxhash and charset-normalizer already have, once it
  publishes iOS wheels; for pydantic-core that is
  [pydantic/pydantic#12739](https://github.com/pydantic/pydantic/issues/12739). A CI job on
  a macOS runner could publish the wheels to a GitHub release, so people cloning the repo
  don't have to install Rust.
- **Polish.** Add an app icon (Briefcase warns that there is none) and a launch screen,
  and handle the soft keyboard over the dashboard's text fields.

## Pinned tool versions

| Tool | Version |
| --- | --- |
| Xcode | 26.6 (17F113) |
| Simulator runtime | iOS 26.5 |
| Rust | 1.100.1, targets `aarch64-apple-ios` and `aarch64-apple-ios-sim` |
| cibuildwheel | 4.3.5 |
| Briefcase | 0.4.7, template v0.4.7 |
| Toga | 0.5.7 |
| Python support package | `Python-3.13-iOS-support.b18` (CPython 3.13.18) |
