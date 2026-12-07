# Research Relay on iPhone

`ios/` builds an iPhone app that runs the whole pipeline and the dashboard on the phone. The
dashboard is the same one the desktop serves, shown in a web view. Both offline demos run without
a network, and live research runs with your own Hugging Face and SerpApi keys, which the app keeps
in the iPhone's Keychain. Runs are saved on the phone.

You build and install the app yourself from a Mac. One script does it, and carries the keys in
your `.env` into the app, so you don't have to type them on the phone:

```sh
ios/scripts/build_app.sh                                        # the iOS Simulator
ios/scripts/build_app.sh --device --bundle-id io.github.yourname  # your iPhone
```

With a free Apple account, an install stops opening after **7 days**. Connect the phone and run
the script again to renew it. Your runs and keys are kept.

![The dashboard home screen in the iOS simulator](images/ios-simulator-home.png)
![A finished demo run in the iOS simulator](images/ios-simulator-demo-complete.png)

## Quick start: from a fresh clone to your iPhone

You need a Mac, a USB cable and an Apple ID; a free one works. The app runs on the phone itself,
so once it's installed it works away from the Mac. The sections after this one explain each step
in more detail.

### 1. Set up the Mac (once)

1. Install [Xcode](https://apps.apple.com/app/xcode/id497799835) from the Mac App Store and open
   it once. In Xcode, go to **Settings > Components** and install the **iOS** platform.
2. Still in Xcode, go to **Settings > Accounts**, click **+** and add your Apple ID. Select it,
   click **Manage Certificates > + > Apple Development**, then close Xcode.
3. Install uv and Rust:

   ```sh
   brew install uv rustup
   rustup default stable
   ```

### 2. Get the code

```sh
git clone https://github.com/karlbitz99/research-pipeline.git
cd research-pipeline
```

### 3. Add your API keys (optional, for live research)

Skip this if you only want the offline demos. Live research needs a Hugging Face token and a
SerpApi key; [Live research](../README.md#live-research) in the README says how to get them.
Then save them:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python scripts/configure_keys.py
```

The keys go into `.env` on your Mac, which Git ignores. Step 5 copies them into the app for you.

### 4. Set up the iPhone (once)

1. Plug the iPhone into the Mac and unlock it. Tap **Trust This Computer** and enter your
   passcode.
2. On the iPhone, turn on **Settings > Privacy & Security > Developer Mode**. The phone restarts;
   confirm when it asks. This setting only appears after the phone has been connected to a Mac
   with Xcode.

### 5. Install the app

Pick an app ID you own, such as `io.github.` followed by your GitHub username in lower case.
With the phone plugged in and unlocked, run:

```sh
ios/scripts/build_app.sh --device --bundle-id io.github.yourname
```

The first build takes about 5–10 minutes. If anything is missing, the script stops and tells you
how to fix it. When it finishes, it installs the app, copies your keys over and opens the app.

If the iPhone says **Untrusted Developer**, go to **Settings > General > VPN & Device
Management**, tap your Apple ID and tap **Trust**. Then open **Research Relay** from the home
screen.

### 6. Use it

- **No keys needed:** scroll to **Practice laps** and tap **Try demo**.
- **Live research:** type a question and start. This uses your own accounts and can cost money.
- **Missing keys:** if you skipped step 3, tap **Add keys** under the question box to paste them
  in.

### 7. Renew every 7 days

With a free Apple ID, the app stops opening after 7 days. Plug the phone in, unlock it and run
the same command from step 5. Your runs and keys are kept, and any changed keys in `.env` come
across.

### If something goes wrong

| Problem | Fix |
|---|---|
| Error about a team or provisioning profile | Open the project in Xcode using the command the script prints. Choose your team under **Signing & Capabilities**, close Xcode and run the script again. |
| You belong to more than one Apple team | Add `--team TEAMID` to the command. |
| More than one iPhone is plugged in | Add `--device UDID`. `xcrun devicectl list devices` lists the IDs. |
| "Installed, but the app did not open" | The phone was locked. Unlock it and open Research Relay yourself; it loads the keys when it opens. |
| You want to keep the keys already in the app | Add `--no-keys` to the command. |

## What you need

- A Mac with [Xcode](https://apps.apple.com/app/xcode/id497799835) and its iOS platform (in Xcode,
  **Settings > Components**). Open Xcode once after installing it.
- [uv](https://docs.astral.sh/uv/).
- Rust: `brew install rustup && rustup default stable`. The script adds the two iOS targets it needs.
- For an iPhone: a USB cable, an Apple ID (a free one works), and a bundle ID (see below).

`build_app.sh` checks all of this first and lists anything that's missing, with the command or
setting that fixes it. The build needs no API keys and makes no paid calls; if the repository's
`.env` has keys, they are carried into the app (see [API keys](#api-keys)). The first build
takes several minutes, mostly to compile seven packages for iOS; later builds reuse them.

## Run it in the Simulator

```sh
ios/scripts/build_app.sh                              # a booted iPhone simulator, or the newest
ios/scripts/build_app.sh --simulator "iPhone 17 Pro"  # or name one, or give its UDID
```

The script builds the iOS wheels, creates the Briefcase project and builds it. It then installs
the app over any earlier copy, so earlier runs stay, carries over the keys from `.env`, and
starts the app. It follows the app's log; press Ctrl-C to stop following. The app keeps running.

In the app, scroll to **Practice laps** and tap **Try demo**. It needs no keys.

The Simulator shares the Mac's network, so the app serves its dashboard on `127.0.0.1:8775` there,
clear of a desktop dashboard on 8765. On an iPhone it uses 8765. If the port is taken, it uses any
free one.

## Install it on your iPhone

### 1. Choose a bundle ID

Apple identifies every app by a reverse-domain ID that belongs to one developer account. Pick a
name you control, such as `io.github.` followed by your GitHub username in lower case. The app's
ID is that name plus `.researchrelay`, so `io.github.yourname` gives
`io.github.yourname.researchrelay`.

Pass it with `--bundle-id`, or set `RELAY_BUNDLE_ID` once in your shell. `ios/pyproject.toml`
keeps the placeholder `com.example`, which only the Simulator accepts, so you don't have to edit
it. Use the same ID every time: a different ID installs a second, empty app.

### 2. Set up Xcode and the phone (once)

1. In Xcode, open **Settings > Accounts**, add your Apple ID, then choose **Manage Certificates >
   + > Apple Development**.
2. Connect the iPhone with a cable and unlock it. When it asks, tap **Trust This Computer** and
   enter the passcode.
3. On the iPhone, turn on **Settings > Privacy & Security > Developer Mode**. The phone restarts;
   confirm when it asks. The setting appears only after the phone has been connected to a Mac
   with Xcode.

### 3. Build and install

```sh
ios/scripts/build_app.sh --device --bundle-id io.github.yourname
```

The script finds the paired iPhone and your signing team, signs the app with Xcode's automatic
signing, installs it, carries over the keys from `.env` and opens it. Add `--team TEAMID` if you belong to more than one team, and
`--device UDID` if more than one iPhone is paired (`xcrun devicectl list devices` lists them).

The first time, iOS may refuse to open an app from a free account. On the iPhone, open
**Settings > General > VPN & Device Management**, tap your Apple ID under **Developer App**, and
tap **Trust**. Then open Research Relay from the home screen.

If the build stops with a message about a team or a provisioning profile, open the project in
Xcode once (the script prints the command), choose your team under **Signing & Capabilities**,
close Xcode and run the script again.

### 4. Renew it every 7 days

An install signed with a free Apple account expires after 7 days, and the app then stops
opening. Connect the phone and run the same command again. Installing over the app keeps its
runs and keys, and the keys in `.env` come across again, so a changed key reaches the phone.
Deleting the app deletes its runs. A paid
[Apple Developer Program](https://developer.apple.com/programs/) membership makes an install
last a year and allows TestFlight.

## Using the app

### API keys

Keys reach the app in one of two ways.

**From the Mac's `.env`, when you build or renew.** `build_app.sh` reads `HF_TOKEN` and
`SERPAPI_API_KEY` from the repository's `.env`, the file `scripts/configure_keys.py` writes, and
carries them over, replacing any keys the app already has. It prints only their names. A key that
is blank or missing in `.env` leaves the app's key as it is. `--env-file PATH` reads another
file, and `--no-keys` leaves the app's keys alone.

The values go into a temporary file that only you can read, which is copied over USB (or, for the
Simulator, on the Mac) into the app's own data container as `Library/keys-import.json`, never into
the app bundle, and then deleted from the Mac. The Files app never shows `Library`. At launch, and
whenever it returns to the screen with no stage running, the app saves the keys in its Keychain
and deletes the file, even if the file is unusable.

**Typed in the app**, for a phone built without a `.env`. On the home screen, under the question
box, tap **Add keys** and enter your Hugging Face token and SerpApi key. **Change keys** replaces
or removes them later. While a stage runs, keys can't be changed.

![The key dialog in the iOS simulator](images/ios-simulator-keys.png)

- Keys are saved in the iPhone's Keychain, for this app only. They stay on this device: the
  Keychain item is never copied to a backup or another device. It can be read once the phone has
  been unlocked after a restart, so a stage can finish in the background.
- At launch the app copies saved keys into its own process environment, where the pipeline reads
  them, before the dashboard starts. Removing a key deletes it from both.
- Keys are never in the app bundle, `runs/`, logs or recordings, and no build setting or
  `Info.plist` entry holds them. The dashboard only reports whether each key is set. The app sends
  them only to Hugging Face and SerpApi, and only for live research.
- Live research uses your own accounts and may cost money.

Key entry exists only in the app. The desktop dashboard still reads keys from `.env` and shows no
key form; the routes behind it (`/api/native/keys`, `/pdf` and `/file`) answer 404 there. In the
app they have the same loopback-only, session-token and Origin checks as every other request.

### Saving reports

**Save as PDF** lays out the report with the same print styles the desktop uses (only the report,
in dark ink on white, with page breaks), on A4 or US Letter paper depending on the phone's region.
It then opens the share sheet, which slides up from the bottom, where **Save to Files**, Mail or
AirDrop can take it.
**Download Markdown** and the dashboard's other downloads open the share sheet too, because a web
view can't save files.

The PDF is drawn with `UIPrintPageRenderer` and the web view's print formatter, the route iOS
uses to print a web page. `WKWebView.createPDF` was the first idea, but it draws the page as it
looks on screen, on one long page, and ignores the print styles.

### Leaving the app during a stage

iOS pauses an app soon after it leaves the screen. Research Relay handles it this way:

- When the app leaves the screen during a stage, it asks iOS for more time, usually about 30
  seconds. A stage that finishes in that time is saved as usual.
- If iOS pauses the app, the stage pauses too and carries on when you come back. A live model or
  search call that was cut off fails like any network error.
- If iOS closes the app while it is paused, the run shows as stopped when you open the app again.
  Tap **Retry execution** to run that stage again from its saved inputs. Approved stages are kept.
- If iOS took back the app's network socket, the app opens a new one when you return, with the
  same session, so the open page keeps working.

For long live stages, keep the app on screen.

### Runs, files and links

Runs are saved in the app's `Documents/ResearchRelay/runs`. The Files app shows them under
**On My iPhone > Research Relay**, next to copies of the stage contracts. The app copies the
contracts there from the app bundle at each launch, so edits to those copies don't last.

Links to sources open in Safari.

A run made on the phone (Python 3.13.18) cannot be strictly replayed on a desktop with another
Python patch version, and the reverse is also true, because replay compares the exact dependency
versions. Relaxing that check to the minor version would change `engine.py`, and with it the
implementation hash, so the current runtime would first have to be bundled under `legacy/` (see
CLAUDE.md).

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

After editing anything under `src/research_pipeline/` or `dashboard/`, run `build_app.sh` again.
It rebuilds the project wheel and updates the app.

Sizes: the simulator Debug build is 152 MB (56 MB of packages, 50 MB standard library, 43 MB
frameworks). An unsigned Release build for a device is 146 MB, with each extension module
wrapped in its own framework as the App Store requires. An App Store download would be smaller
after thinning and compression; that has not been measured.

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

## Remaining work

- **A first live run on the phone.** Installing, the HTTPS check and the demo already work there.
- **Contracts in Files.** The Files app also shows the copied contracts. Moving them to
  `Library/Application Support` would need the engine to accept a contracts root separate from the
  runs root.
- **Prebuilt wheels.** A CI job on a macOS runner could publish the iOS wheels to a GitHub
  release, so people cloning the repo don't need Rust or the first long build.
- **Distribution.** A paid Apple Developer account allows a year-long install, TestFlight, or the
  App Store. Apple's rules forbid downloading code, not running Python that ships in the app;
  BeeWare apps are published this way.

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
