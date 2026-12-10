#!/bin/zsh
# Build Research Relay and start it in the iOS Simulator or on an iPhone. See docs/ios.md.
#
#   ios/scripts/build_app.sh                                  # a booted or the newest iPhone simulator
#   ios/scripts/build_app.sh --simulator "iPhone 17 Pro"      # a simulator by name or UDID
#   ios/scripts/build_app.sh --device --bundle-id io.github.yourname
#   ios/scripts/build_app.sh --device 00008120-... --bundle-id io.github.yourname
#
# --bundle-id (or RELAY_BUNDLE_ID) is a reverse-domain name you control. The app's ID is that
# name plus ".researchrelay". It is required for an iPhone, because Apple ties each ID to one
# developer account; the simulator accepts the placeholder com.example.
# --team (or RELAY_TEAM) picks the signing team when you have more than one.
# HF_TOKEN and SERPAPI_API_KEY from the repository's .env go to the app's Keychain, so nobody has
# to type them on the phone. They never enter the app bundle or a log. --env-file names another
# .env; --no-keys leaves the app's keys as they are.
#
# Nothing here makes paid calls. The first run compiles the dependencies (about five minutes);
# later runs reuse them.
set -euo pipefail

IOS=${0:A:h:h}
REPO=${IOS:h}
BRIEFCASE=briefcase==0.4.7
PYTHON=3.13
APP=researchrelay
XCODE=$IOS/build/$APP/ios/xcode

target=simulator device="" bundle=${RELAY_BUNDLE_ID:-} team=${RELAY_TEAM:-}
carry_keys=1 env_file=$REPO/.env env_named=0
while (( $# )); do
  case $1 in
    --simulator) target=simulator; [[ ${2:-} != --* && -n ${2:-} ]] && { device=$2; shift; } ;;
    --device) target=device; [[ ${2:-} != --* && -n ${2:-} ]] && { device=$2; shift; } ;;
    --bundle-id) bundle=${2:?--bundle-id needs a value}; shift ;;
    --team) team=${2:?--team needs a value}; shift ;;
    --env-file) env_file=${2:?--env-file needs a path}; env_named=1; shift ;;
    --no-keys) carry_keys=0 ;;
    -h|--help) awk 'NR > 1 && !/^#/ {exit} NR > 1 {sub(/^# ?/, ""); print}' $0; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)"; exit 2 ;;
  esac
  shift
done

# --- Prerequisites -----------------------------------------------------------------------
for dir in /opt/homebrew/opt/rustup/bin /usr/local/opt/rustup/bin $HOME/.cargo/bin; do
  [[ -d $dir ]] && export PATH="$dir:$PATH"
done
missing=()
if [[ $(uname) != Darwin ]]; then
  missing+=("A Mac: iOS apps can only be built with Xcode on macOS.")
elif ! xcode=$(xcode-select -p 2>/dev/null) || [[ $xcode != *.app/Contents/Developer ]]; then
  missing+=("Xcode: install it from the App Store, open it once, then run: sudo xcode-select -s /Applications/Xcode.app")
elif ! xcodebuild -version >/dev/null 2>&1; then
  missing+=("Xcode setup: open Xcode once to finish installing, or run: sudo xcodebuild -license accept")
elif ! xcrun simctl list runtimes 2>/dev/null | grep -q '^iOS'; then
  missing+=("The iOS platform: in Xcode, Settings > Components, get iOS.")
fi
command -v uv >/dev/null || missing+=("uv: brew install uv (or see https://docs.astral.sh/uv/)")
if ! command -v rustup >/dev/null; then
  missing+=("Rust: brew install rustup && rustup default stable")
else
  installed=$(rustup target list --installed 2>/dev/null || true)
  for rust_target in aarch64-apple-ios aarch64-apple-ios-sim; do
    [[ $installed == *$rust_target* ]] || missing+=("Rust target $rust_target: rustup target add $rust_target")
  done
fi
if [[ $target == device ]]; then
  if [[ -z $bundle || $bundle == com.example* ]]; then
    missing+=("A bundle ID for the iPhone: add --bundle-id with a reverse-domain name you control, such as io.github.yourname")
  elif [[ ! $bundle =~ '^[A-Za-z][A-Za-z0-9-]*(\.[A-Za-z][A-Za-z0-9-]*)+$' ]]; then
    missing+=("A valid bundle ID: letters, digits and hyphens in dot-separated parts, such as io.github.yourname")
  fi
  if ! security find-identity -v -p codesigning 2>/dev/null | grep -q '"Apple Development'; then
    missing+=("A signing certificate: in Xcode, Settings > Accounts, add your Apple ID and choose Manage Certificates > + > Apple Development")
  fi
fi
if (( carry_keys && env_named )) && [[ ! -f $env_file ]]; then
  missing+=("The .env file $env_file, or leave out --env-file")
fi
if (( ${#missing} )); then
  echo "Before building, set up:"; printf '  - %s\n' "${missing[@]}"; exit 1
fi
bundle=${bundle:-com.example}

# A private folder for scratch files, the key file among them, removed however the script ends.
scratch=$(mktemp -d)
trap 'rm -rf -- $scratch' EXIT
trap 'exit 130' INT TERM
keys_file=$scratch/keys-import.json keys=""

# --- Keys from .env ------------------------------------------------------------------------
# env_keys.py reads only the two keys and writes them to the private file; the caller copies it
# into the app's data container (never the bundle) and deletes it. Values are never printed or
# put on a command line; never turn on shell tracing in this script.
prepare_keys() {
  (( carry_keys )) || { echo "Keys not carried over (--no-keys)."; return 0; }
  if [[ ! -f $env_file ]]; then
    echo "No .env at $env_file, so no keys were carried over. Add them in the app instead."
    return 0
  fi
  (umask 077; : > $keys_file)
  keys=$(uv run --no-project --python $PYTHON python $IOS/scripts/env_keys.py $env_file $keys_file)
  if [[ -z $keys ]]; then
    rm -f -- $keys_file
    echo "No HF_TOKEN or SERPAPI_API_KEY in $env_file, so no keys were carried over."
  fi
}

# --- Wheels, icons and the Briefcase project ------------------------------------------------
$IOS/scripts/build_wheels.sh

icons=$IOS/build-inputs/icons
mkdir -p $icons
for size in 20 29 40 58 60 76 80 87 120 152 167 180 640 1024 1280 1920; do
  sips -z $size $size $REPO/dashboard/static/icon.png --out $icons/$APP-$size.png >/dev/null
done

cd $IOS
briefcase() { uvx --python $PYTHON $BRIEFCASE "$@" -C "bundle=\"$bundle\""; }
stamp=$IOS/build/$APP/bundle-id
if [[ -d $XCODE && -f $stamp && $(<$stamp) == $bundle ]]; then
  briefcase update iOS --update-requirements --update-resources
else
  # The bundle ID is written into the Xcode project when it is created.
  rm -rf -- $IOS/build/$APP/ios
  briefcase create iOS --no-input
  print -r -- $bundle > $stamp
fi

if [[ $target == simulator ]]; then
  briefcase build iOS
  # Installed here rather than with `briefcase run`, which deletes the app (and its runs) first
  # and launches it before a key file could be copied in.
  xcrun simctl list devices available --json > $scratch/simulators.json
  pick=$(uv run --no-project --python $PYTHON python -c '
import json, sys
wanted, found = sys.argv[2], []
for runtime, devices in json.load(open(sys.argv[1]))["devices"].items():
    if ".SimRuntime.iOS-" in runtime:
        version = tuple(int(part) for part in runtime.rsplit("iOS-", 1)[1].split("-"))
        found += [(d["state"] == "Booted", version, d["name"], d["udid"]) for d in devices]
chosen = [f for f in found if wanted in (f[2], f[3])] if wanted else \
         [f for f in found if f[2].startswith("iPhone")]
if not chosen:
    sys.exit(f"No available simulator called {wanted}." if wanted else
             "No iPhone simulator is available. Add one in Xcode > Window > Devices and Simulators.")
best = max(chosen, key=lambda f: (f[0], f[1]))  # A booted one first, then the newest iOS.
print(best[3], best[2])
' $scratch/simulators.json "$device")
  udid=${pick%% *}
  echo "Using the ${pick#* } simulator ($udid). Pick another with --simulator NAME."
  xcrun simctl boot $udid 2>/dev/null || true  # Fails harmlessly if it is already booted.
  open -a Simulator --args -CurrentDeviceUDID $udid
  xcrun simctl bootstatus $udid -b >/dev/null
  xcrun simctl install $udid "$XCODE/build/Debug-iphonesimulator/Research Relay.app"
  prepare_keys
  if [[ -n $keys ]]; then
    container=$(xcrun simctl get_app_container $udid $bundle.$APP data)
    mkdir -p $container/Library
    cp -p -- $keys_file $container/Library/keys-import.json && echo "Keys carried over: $keys"
    rm -f -- $keys_file
  fi
  xcrun simctl launch --terminate-running-process $udid $bundle.$APP >/dev/null
  echo "Research Relay is running in the Simulator. Following its log; press Ctrl-C to stop."
  # The predicate Briefcase uses: the app's own messages and Python's.
  xcrun simctl spawn $udid log stream --style compact --predicate \
    'senderImagePath ENDSWITH "/Research Relay" OR (processImagePath ENDSWITH "/Research Relay"
     AND (senderImagePath ENDSWITH "-iphonesimulator.so" OR senderImagePath ENDSWITH "/Python"
     OR senderImagePath ENDSWITH "-iphonesimulator.dylib"
     OR senderImagePath ENDSWITH "_ctypes.framework/_ctypes"))'
  exit
fi

# --- iPhone: Briefcase 0.4.7 cannot sign for or install on a device, so use Xcode's tools ---
xcrun devicectl list devices --json-output $scratch/devices.json >/dev/null 2>&1 || true
pick=$(uv run --no-project --python $PYTHON python -c '
import json, sys
wanted = sys.argv[2]
phones = [d for d in json.load(open(sys.argv[1]))["result"]["devices"]
          if d["hardwareProperties"].get("platform") == "iOS"
          and d["connectionProperties"].get("pairingState") == "paired"]
match = [d for d in phones if wanted in (d["identifier"], d["hardwareProperties"].get("udid"))]
chosen = match if wanted else phones
if len(chosen) == 1:
    d = chosen[0]
    print(d["identifier"], d["hardwareProperties"]["udid"], d["deviceProperties"].get("developerModeStatus", ""))
else:
    print(len(chosen))
' $scratch/devices.json "$device")
if [[ $pick != *-* ]]; then
  if [[ $pick == 0 ]]; then
    echo "No paired iPhone found. Connect it with a cable, unlock it, tap Trust This Computer,"
    echo "and turn on Settings > Privacy & Security > Developer Mode. Then run this again."
  else
    echo "Several iPhones are paired. Name one: --device <UDID>  (xcrun devicectl list devices)"
  fi
  exit 1
fi
core_id=${pick%% *} rest=${pick#* } udid=${rest%% *} developer_mode=${rest#* }
if [[ $developer_mode == disabled ]]; then
  echo "Turn on Developer Mode on the iPhone: Settings > Privacy & Security > Developer Mode."
  echo "The iPhone restarts; confirm when it asks, then run this again."
  exit 1
fi
if [[ -z $team ]]; then
  # The team is the OU of each valid Apple Development certificate in the keychain.
  security find-certificate -a -Z -p -c "Apple Development" 2>/dev/null | awk -v d=$scratch \
    '/^SHA-1 hash:/{h=$3} /BEGIN CERT/{f=d "/" h ".pem"} f{print > f} /END CERT/{close(f); f=""}'
  teams=()
  for hash in ${(f)"$(security find-identity -v -p codesigning | \
      sed -n 's/.*) \([0-9A-F]\{40\}\) "Apple Development.*/\1/p')"}; do
    [[ -f $scratch/$hash.pem ]] && teams+=($(openssl x509 -in $scratch/$hash.pem -noout -subject |
      sed -n 's/.*OU *= *\([A-Z0-9]\{10\}\).*/\1/p'))
  done
  teams=(${(u)teams})
  if (( ${#teams} != 1 )); then
    echo "Found ${#teams} signing teams (${teams[*]}). Pick one with --team TEAMID."; exit 1
  fi
  team=$teams[1]
fi

project=$XCODE derived=$IOS/build/$APP/ios/device
# iCloud Drive, which syncs Desktop and Documents when that is turned on, tags every bundle
# folder (.framework, .xcodeproj) with Finder information within seconds, and codesign refuses
# an app that carries it. Removing the tags does not last, so build from an untagged copy
# outside the synced folder. rsync leaves the tags behind. (The listing is read whole: with
# pipefail, `grep -q` closing the pipe early would make the check fail.)
tags=$(xattr -r $XCODE 2>/dev/null || true)
if [[ $tags == *com.apple.FinderInfo* || $tags == *com.apple.ResourceFork* ]]; then
  stage=$HOME/Library/Caches/ResearchRelay/$(print -rn -- $IOS | shasum | cut -c1-12)
  echo "This clone is in a folder iCloud Drive syncs, so the app is signed from a copy in"
  echo "  $stage"
  mkdir -p $stage
  rsync -a --delete $XCODE/ $stage/xcode/
  project=$stage/xcode derived=$stage/device
fi
echo "Signing for team $team and building for the iPhone ..."
xcodebuild -project "$project/Research Relay.xcodeproj" -scheme "Research Relay" \
  -configuration Debug -destination "platform=iOS,id=$udid" -derivedDataPath $derived \
  -allowProvisioningUpdates DEVELOPMENT_TEAM=$team CODE_SIGN_STYLE=Automatic \
  build > $IOS/build/$APP/device-build.log 2>&1 || {
    grep -E 'error:|requires a development team|No profiles|not registered|detritus' \
      $IOS/build/$APP/device-build.log | sort -u | head -8
    echo "Build failed; the full log is $IOS/build/$APP/device-build.log"
    if grep -q detritus $IOS/build/$APP/device-build.log; then
      echo "Finder information on the build's files stopped code signing. Clone the repository"
      echo "into a folder iCloud Drive does not sync, such as ~/Projects, and run this again."
    fi
    echo "If it mentions a team or profile, open the project in Xcode once and choose your team:"
    echo "  open \"$XCODE/Research Relay.xcodeproj\"   (Signing & Capabilities > Team)"
    exit 1
  }
xcrun devicectl device install app --device $core_id \
  "$derived/Build/Products/Debug-iphoneos/Research Relay.app"
prepare_keys
if [[ -n $keys ]]; then
  # Over USB into the app's own data container. The app moves them to the Keychain at launch.
  if xcrun devicectl device copy to --device $core_id --domain-type appDataContainer \
      --domain-identifier $bundle.$APP --source $keys_file \
      --destination Library/keys-import.json --quiet >/dev/null 2>&1; then
    echo "Keys carried over: $keys"
  else
    echo "The keys could not be copied to the iPhone. Add them in the app instead."
  fi
  rm -f -- $keys_file
fi
if ! xcrun devicectl device process launch --device $core_id $bundle.$APP; then
  echo "Installed, but the app did not open. Unlock the iPhone and open Research Relay yourself;"
  [[ -n $keys ]] && echo "it takes in the keys when it opens."
  echo "If iOS still refuses to open it, trust your certificate on the iPhone:"
  echo "  Settings > General > VPN & Device Management > Apple Development > Trust"
  exit 1
fi
echo "Research Relay is running on the iPhone."
echo "With a free Apple account the app stops opening after 7 days; run this again to renew it."
