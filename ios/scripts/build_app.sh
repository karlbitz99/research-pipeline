#!/bin/zsh
# Build Research Relay and start it in the iOS Simulator or on an iPhone. See docs/ios.md.
#
#   ios/scripts/build_app.sh                                  # the default simulator
#   ios/scripts/build_app.sh --simulator "iPhone 17 Pro"      # a simulator by name or UDID
#   ios/scripts/build_app.sh --device --bundle-id io.github.yourname
#   ios/scripts/build_app.sh --device 00008120-... --bundle-id io.github.yourname
#
# --bundle-id (or RELAY_BUNDLE_ID) is a reverse-domain name you control. The app's ID is that
# name plus ".researchrelay". It is required for an iPhone, because Apple ties each ID to one
# developer account; the simulator accepts the placeholder com.example.
# --team (or RELAY_TEAM) picks the signing team when you have more than one.
#
# Nothing here needs API keys or makes paid calls. The first run compiles the dependencies
# (about five minutes); later runs reuse them.
set -euo pipefail

IOS=${0:A:h:h}
REPO=${IOS:h}
BRIEFCASE=briefcase==0.4.7
PYTHON=3.13
APP=researchrelay
XCODE=$IOS/build/$APP/ios/xcode

target=simulator device="" bundle=${RELAY_BUNDLE_ID:-} team=${RELAY_TEAM:-}
while (( $# )); do
  case $1 in
    --simulator) target=simulator; [[ ${2:-} != --* && -n ${2:-} ]] && { device=$2; shift; } ;;
    --device) target=device; [[ ${2:-} != --* && -n ${2:-} ]] && { device=$2; shift; } ;;
    --bundle-id) bundle=${2:?--bundle-id needs a value}; shift ;;
    --team) team=${2:?--team needs a value}; shift ;;
    -h|--help) sed -n '2,15p' $0 | sed 's/^# \{0,1\}//'; exit 0 ;;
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
if (( ${#missing} )); then
  echo "Before building, set up:"; printf '  - %s\n' "${missing[@]}"; exit 1
fi
bundle=${bundle:-com.example}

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
  run=(run iOS)
  [[ -n $device ]] && run+=(-d "$device")  # Without one, Briefcase asks which simulator.
  echo "Starting the app in the Simulator. Press Ctrl-C to stop following its log."
  briefcase $run
  exit
fi

# --- iPhone: Briefcase 0.4.7 cannot sign for or install on a device, so use Xcode's tools ---
scratch=$(mktemp -d)
trap 'rm -rf -- $scratch' EXIT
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

echo "Signing for team $team and building for the iPhone ..."
derived=$IOS/build/$APP/ios/device
xcodebuild -project "$XCODE/Research Relay.xcodeproj" -scheme "Research Relay" \
  -configuration Debug -destination "platform=iOS,id=$udid" -derivedDataPath $derived \
  -allowProvisioningUpdates DEVELOPMENT_TEAM=$team CODE_SIGN_STYLE=Automatic \
  build > $IOS/build/$APP/device-build.log 2>&1 || {
    grep -E 'error:|requires a development team|No profiles|not registered' \
      $IOS/build/$APP/device-build.log | sort -u | head -8
    echo "Build failed; the full log is $IOS/build/$APP/device-build.log"
    echo "If it mentions a team or profile, open the project in Xcode once and choose your team:"
    echo "  open \"$XCODE/Research Relay.xcodeproj\"   (Signing & Capabilities > Team)"
    exit 1
  }
xcrun devicectl device install app --device $core_id \
  "$derived/Build/Products/Debug-iphoneos/Research Relay.app"
if ! xcrun devicectl device process launch --device $core_id $bundle.$APP; then
  echo "Installed. If iOS refused to open it, trust your certificate on the iPhone:"
  echo "  Settings > General > VPN & Device Management > Apple Development > Trust"
  exit 1
fi
echo "Research Relay is running on the iPhone."
echo "With a free Apple account the app stops opening after 7 days; run this again to renew it."
