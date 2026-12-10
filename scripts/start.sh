#!/usr/bin/env bash
# Take a fresh clone to a running Research Relay dashboard, on macOS or Linux.
# Safe to run again: each step skips work that is already done.

set -euo pipefail

PYTHON_VERSION=3.11.8
PORT=8765
OFFLINE=0
START=1
BROWSER=1
FULL_CHECK=0

usage() {
  cat <<'EOF'
Usage: ./scripts/start.sh [options]

Installs what Research Relay needs, checks it offline, and starts the dashboard.

  --offline     Start without loading .env, so only the demos run and nothing is paid for
  --no-start    Install and check, but don't start the dashboard
  --no-browser  Don't open the dashboard in a browser
  --port N      Serve the dashboard on port N (default 8765)
  --check       Run the full offline check (tests, lint, demos, replays) instead of the quick one
  -h, --help    Show this help
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --offline) OFFLINE=1 ;;
    --no-start) START=0 ;;
    --no-browser) BROWSER=0 ;;
    --check) FULL_CHECK=1 ;;
    --port)
      [ $# -ge 2 ] || { echo "--port needs a number." >&2; exit 2; }
      PORT="$2"
      shift
      ;;
    -h | --help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

case "$PORT" in
  '' | *[!0-9]*) echo "--port needs a number from 1 to 65535." >&2; exit 2 ;;
esac
if [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
  echo "--port needs a number from 1 to 65535." >&2
  exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ ! -f pyproject.toml ] || [ ! -f IDENTITY.md ] || [ ! -d stages ]; then
  echo "Run this script from inside a Research Relay clone." >&2
  exit 1
fi

STEP=0
step() { STEP=$((STEP + 1)); printf '\n[%d/4] %s\n' "$STEP" "$1"; }
fail() { printf '\nSetup stopped: %s\n' "$1" >&2; exit 1; }
interactive() { [ -t 0 ] && [ -t 1 ]; }

# 1. uv manages Python and the dependencies, so it is the only thing to install by hand.
step "Checking for uv"
if ! command -v uv >/dev/null 2>&1; then
  INSTALL_UV="curl -LsSf https://astral.sh/uv/install.sh | sh"
  if ! interactive; then
    fail "uv is not installed. Install it with: $INSTALL_UV  (or: brew install uv)"
  fi
  printf 'uv is not installed. Install it now with the official installer?\n  %s\n[y/N] ' "$INSTALL_UV"
  read -r answer || answer=""
  case "$answer" in
    y | Y | yes | Yes) ;;
    *) fail "uv is needed. Install it with: $INSTALL_UV  (or: brew install uv)" ;;
  esac
  command -v curl >/dev/null 2>&1 || fail "curl is needed to install uv."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || fail "uv was installed but isn't on PATH yet. Open a new terminal and run this script again."
fi
echo "Using $(uv --version)"

# 2. uv downloads Python 3.11.8 if needed; it matches the saved examples.
step "Installing Python $PYTHON_VERSION and the locked dependencies"
if ! uv sync --python "$PYTHON_VERSION" --locked --no-editable; then
  fail "the install failed. If uv says the lockfile is too new for it, run 'uv self update' and try again."
fi

# 3. Prove the pipeline works without keys or network calls.
if [ "$FULL_CHECK" -eq 1 ]; then
  step "Running the full offline check (about a minute)"
  uv run --no-editable python scripts/check_submission.py || fail "the offline check failed; see the output above."
else
  step "Running the offline demo in a scratch folder"
  CHECK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/relay-check.XXXXXX")"
  trap 'rm -rf "$CHECK_DIR"' EXIT
  cp -R IDENTITY.md CONTEXT.md stages references fixtures "$CHECK_DIR"/
  if RESEARCH_WORKSPACE="$CHECK_DIR" uv run --no-editable research demo --auto-approve \
      >"$CHECK_DIR/demo.log" 2>&1 && grep -q "Status: complete" "$CHECK_DIR/demo.log"; then
    echo "The demo finished all six stages with no outside calls."
  else
    cat "$CHECK_DIR/demo.log" >&2
    fail "the offline demo did not finish; see the output above."
  fi
  rm -rf "$CHECK_DIR"
  trap - EXIT
fi

# 4. Live research needs two keys, which configure_keys.py saves to .env with hidden prompts.
has_keys() {
  [ -f .env ] &&
    grep -Eq "^[[:space:]]*(export[[:space:]]+)?HF_TOKEN=[\"']?[A-Za-z0-9]" .env &&
    grep -Eq "^[[:space:]]*(export[[:space:]]+)?SERPAPI_API_KEY=[\"']?[A-Za-z0-9]" .env
}

step "Checking keys for live research"
if [ "$OFFLINE" -eq 1 ]; then
  echo "Skipped (--offline): the dashboard will run the demos only."
elif has_keys; then
  echo "Found a Hugging Face token and a SerpApi key in .env."
elif interactive; then
  echo "Live research needs a Hugging Face token and a SerpApi key, and it can cost money."
  echo "The demos need neither. See docs/live-setup.md for how to get the keys."
  printf 'Add your keys now? [y/N] '
  read -r answer || answer=""
  case "$answer" in
    y | Y | yes | Yes)
      uv run --no-editable python scripts/configure_keys.py ||
        echo "Keys were not saved. You can still use the demos."
      ;;
    *) echo "Skipped. Add keys later with: uv run --no-editable python scripts/configure_keys.py" ;;
  esac
else
  echo "No keys in .env, so the dashboard will run the demos only."
fi

URL="http://127.0.0.1:$PORT"
COMMAND=(uv run --no-editable python dashboard/server.py --port "$PORT")
if [ "$OFFLINE" -eq 0 ] && has_keys; then
  COMMAND=(uv run --env-file .env --no-editable python dashboard/server.py --port "$PORT")
fi

if [ "$START" -eq 0 ]; then
  printf '\nSetup complete. Start the dashboard with:\n  %s\n' "${COMMAND[*]}"
  exit 0
fi

if command -v curl >/dev/null 2>&1 && curl -s -o /dev/null --max-time 2 "$URL/"; then
  fail "something is already using port $PORT. If it's the dashboard, open $URL; otherwise run again with --port $((PORT + 1))."
fi

printf '\nSetup complete. Starting the dashboard at %s\n' "$URL"
if [ "${COMMAND[2]}" = "--env-file" ]; then
  echo "Live keys are loaded: New research can spend Hugging Face and SerpApi credit."
  echo "To demo without them, stop with Ctrl+C and run: ./scripts/start.sh --offline"
fi
echo "Choose Try demo for a run with no keys. Stop the dashboard with Ctrl+C."
echo

if [ "$BROWSER" -eq 1 ] && command -v curl >/dev/null 2>&1; then
  OPENER=""
  if [ "$(uname)" = Darwin ]; then
    OPENER=open
  elif command -v xdg-open >/dev/null 2>&1; then
    OPENER=xdg-open
  fi
  if [ -n "$OPENER" ]; then
    (
      for _ in $(seq 1 60); do
        if curl -s -o /dev/null --max-time 1 "$URL/"; then
          "$OPENER" "$URL" >/dev/null 2>&1 || true
          exit 0
        fi
        sleep 0.5
      done
    ) &
  fi
fi

exec "${COMMAND[@]}"
