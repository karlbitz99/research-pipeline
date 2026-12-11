# Research Relay on iPhone

`ios/` builds an iPhone app that runs the whole pipeline and the dashboard on the phone. The
dashboard is the same one the desktop serves, shown in a web view. Both offline demos run without
a network, and live research runs with your own Hugging Face and SerpApi keys, which the app keeps
in the iPhone's Keychain. Runs are saved on the phone.

This page covers installing and using the app. How it is built, what has been tested, and how
the iOS packages are compiled are in [iPhone app internals](ios-internals.md). To use the
dashboard on your Mac from the phone instead, without installing anything, see
[Use the dashboard from your iPhone](phone-remote.md).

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

The app runs on the phone itself, so once it's installed it works away from the Mac. You need:

- **A Mac with Apple silicon.** No one has tried an Intel Mac, and the Simulator build doesn't
  support one.
- **An iPhone on iOS 15 or later**, and a USB cable for it.
- **An Apple ID.** A free one works, within the limits in [step 7](#7-renew-every-7-days).
- **About 15 GB of free disk space**, and more while Xcode installs. On the Mac it was tested on,
  Xcode takes 3.5 GB, its iOS platform 8.5 GB, Rust 2 GB and the app's build under 1 GB.
- **An Xcode version that supports your iPhone's iOS.** The newest Xcode from the App Store does.

So far it has been tested on one setup: an iPhone 14 Pro on iOS 27.2.1, built with Xcode 26.6 on
macOS 26 ([test record](ios-internals.md)).

### 1. Set up the Mac (once)

1. Install [Xcode](https://apps.apple.com/app/xcode/id497799835) from the Mac App Store and open
   it once. In Xcode, go to **Settings > Components** and install the **iOS** platform. The script
   needs it even when you only build for an iPhone.
2. Still in Xcode, go to **Settings > Accounts**, click **+** and add your Apple ID. Select it,
   click **Manage Certificates > + > Apple Development**, then close Xcode.
3. Install [Homebrew](https://brew.sh) if you don't have it. The command is on its home page.
4. Install uv and Rust, and add Rust's two iOS targets. The script stops if the targets are
   missing.

   ```sh
   brew install uv rustup
   rustup default stable
   rustup target add aarch64-apple-ios aarch64-apple-ios-sim
   ```

   To skip Homebrew, use [uv's installer](https://docs.astral.sh/uv/getting-started/installation/)
   and [rustup.rs](https://rustup.rs) instead, then run the last two lines.

### 2. Get the code

```sh
git clone https://github.com/karlbitz99/research-pipeline.git
cd research-pipeline
```

### 3. Add your API keys (optional, for live research)

Skip this if you only want the offline demos. Live research needs a Hugging Face token and a
SerpApi key; [live setup](live-setup.md#credentials) says how to get them.
Then save them:

```sh
uv sync --python 3.11.8 --locked --no-editable
uv run --no-editable python scripts/configure_keys.py
```

The keys go into `.env` on your Mac, which Git ignores. Step 5 copies them into the app for you.

### 4. Set up the iPhone (once)

1. Plug the iPhone into the Mac and unlock it. Tap **Trust This Computer** and enter your
   passcode.
2. On iOS 16 or later, turn on **Settings > Privacy & Security > Developer Mode**. The phone
   restarts; confirm when it asks. This setting only appears after the phone has been connected to
   a Mac with Xcode. iOS 15 has no Developer Mode, so skip this step there.

### 5. Install the app

Pick an app ID you own, such as `io.github.` followed by your GitHub username in lower case.
Apple ties each app ID to one developer account, and the app's full ID adds `.researchrelay`, so
`io.github.yourname` gives `io.github.yourname.researchrelay`. Use the same ID every time: a
different one installs a second, empty app. With the phone plugged in and unlocked, run:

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
across. Deleting the app deletes its runs.

A free Apple ID has two more limits: at most 3 apps installed this way on a phone at once, and
at most 10 new app IDs a week. Keeping the same `--bundle-id` uses only one. A paid
[Apple Developer Program](https://developer.apple.com/programs/) membership removes these limits,
makes an install last a year and allows TestFlight.

### If something goes wrong

| Problem | Fix |
|---|---|
| Error about a team or provisioning profile | Open the project in Xcode using the command the script prints. Choose your team under **Signing & Capabilities**, close Xcode and run the script again. |
| You belong to more than one Apple team | Add `--team TEAMID` to the command. |
| More than one iPhone is plugged in | Add `--device UDID`. `xcrun devicectl list devices` lists the IDs. |
| "Installed, but the app did not open" | The phone was locked. Unlock it and open Research Relay yourself; it loads the keys when it opens. |
| You want to keep the keys already in the app | Add `--no-keys` to the command. |
| The clone is on the Desktop or in Documents, and iCloud Drive syncs those folders | Nothing to do. iCloud tags the build's folders in a way code signing refuses, so the script notices and signs the app from an untagged copy in `~/Library/Caches/ResearchRelay`. Only the iPhone build does this. If a Simulator build from such a folder fails at signing, clone into one iCloud doesn't sync, such as `~/Projects`. |

### More options

| Option | What it does |
|---|---|
| `--simulator "iPhone 17 Pro"` | Build for a named Simulator, or give its UDID. Without `--device`, the script uses a booted simulator or the newest one |
| `RELAY_BUNDLE_ID=io.github.yourname` | Set the bundle ID once in your shell instead of passing `--bundle-id`. `ios/pyproject.toml` keeps the placeholder `com.example`, which only the Simulator accepts |
| `--env-file PATH` | Read keys from another file instead of the repository's `.env` |

If you edit anything under `src/research_pipeline/` or `dashboard/`, run the script again to
update the app.

## Run it in the Simulator

You need an Apple silicon Mac set up as in step 1 of the quick start, with Xcode, its iOS
platform, uv, Rust and Rust's iOS targets, but no Apple ID or phone.

```sh
ios/scripts/build_app.sh
```

The script installs the app over any earlier copy, so earlier runs stay, carries over the keys
from `.env`, and starts the app. It then follows the app's log; press Ctrl-C to stop following.
The app keeps running.

In the app, scroll to **Practice laps** and tap **Try demo**. It needs no keys.

The Simulator shares the Mac's network, so the app serves its dashboard on `127.0.0.1:8775` there,
clear of a desktop dashboard on 8765. On an iPhone it uses 8765. If the port is taken, it uses any
free one.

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

Key entry exists only in the app. The desktop dashboard reads keys from `.env` and shows no key
form.

### Saving reports

**Save as PDF** lays out the report with the same print styles the desktop uses (only the report,
in dark ink on white, with page breaks), on A4 or US Letter paper depending on the phone's region.
It then opens the share sheet, which slides up from the bottom, where **Save to Files**, Mail or
AirDrop can take it.
**Download Markdown** and the dashboard's other downloads open the share sheet too, because a web
view can't save files.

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

A run made on the phone (Python 3.13.18) can't be strictly replayed on the desktop (Python 3.11.8),
or the reverse, because replay compares exact dependency versions; see
[Python version](ios-internals.md#python-version).

## Not done yet

- **A first live run on the phone.** Installing, the HTTPS check and the demo already work there.
- **Contracts in Files.** The Files app also shows the copied contracts. Moving them to
  `Library/Application Support` would need the engine to accept a contracts root separate from the
  runs root.
- **Prebuilt wheels.** A CI job on a macOS runner could publish the iOS wheels to a GitHub
  release, so people cloning the repo don't need Rust or the first long build.
- **Distribution.** A paid Apple Developer account allows a year-long install, TestFlight, or the
  App Store. Apple's rules forbid downloading code, not running Python that ships in the app;
  BeeWare apps are published this way.
