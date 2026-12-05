#!/bin/zsh
# Build everything Briefcase needs that PyPI does not provide for iOS, into ios/build-inputs/:
#   wheels/            iOS wheels (device + simulator) for the compiled packages, plus this
#                      project's own pure-Python wheel
#   requirements.txt   the runtime pins from uv.lock, minus packages with no iOS wheel that
#                      are never imported (hf-xet, sqlite-vec)
# Every source download is checked against uv.lock, the package's own Cargo.lock, or lxml's
# pinned hashes. Nothing here needs credentials or makes paid calls. See docs/ios.md.
# A package whose two wheels are already in wheels/ for the locked version is not rebuilt;
# delete ios/build-inputs to start over. The project wheel and the pins are always rebuilt.
set -euo pipefail

CIBUILDWHEEL=cibuildwheel==4.3.5
PYTHON=3.13
LIBXML2=2.15.2 LIBXML2_SHA256=c8b9bc81f8b590c33af8cc6c336dbff2f53409973588a351c95f1c621b13d09d
LIBXSLT=1.1.45 LIBXSLT_SHA256=9acfe68419c4d06a45c550321b3212762d92f41465062ca4ea19e632ee5d216e

IOS=${0:A:h:h}
REPO=${IOS:h}
OUT=$IOS/build-inputs
WORK=$OUT/work
mkdir -p $OUT/wheels $WORK/sdists $WORK/src $WORK/logs

# --- Toolchain -------------------------------------------------------------------------
[[ -d /Applications/Xcode.app ]] || { echo "Install Xcode from the App Store first."; exit 1; }
for dir in /opt/homebrew/opt/rustup/bin $HOME/.cargo/bin; do
  [[ -d $dir ]] && export PATH="$dir:$PATH"
done
if ! command -v rustup >/dev/null; then
  echo "Rust is missing. Install it with: brew install rustup && rustup default stable"; exit 1
fi
rustup target add aarch64-apple-ios aarch64-apple-ios-sim >/dev/null

fetch() {  # fetch URL SHA256 DEST
  [[ -f $3 ]] || curl -sSfL -o $3 $1
  echo "$2  $3" | shasum -a 256 -c - >/dev/null || { echo "Checksum mismatch: $3"; exit 1; }
}

# --- Sources pinned by uv.lock -----------------------------------------------------------
cd $REPO
uv run --no-project --python $PYTHON python - "$WORK/sdists.txt" <<'EOF'
import sys, tomllib
wanted = {"pydantic-core", "ormsgpack", "orjson", "uuid-utils", "lxml", "zstandard", "regex", "pyyaml"}
lock = tomllib.load(open("uv.lock", "rb"))
with open(sys.argv[1], "w") as out:
    for package in lock["package"]:
        if package["name"] in wanted:
            sdist = package["sdist"]
            out.write(f'{package["name"]} {sdist["url"]} {sdist["hash"].removeprefix("sha256:")}\n')
EOF
typeset -A SDIST
while read -r name url sha; do
  fetch $url $sha $WORK/sdists/${url:t}
  SDIST[$name]=$WORK/sdists/${url:t}
done < $WORK/sdists.txt

unpack() {  # unpack NAME -> prints the fresh source directory
  local archive=${SDIST[$1]} dir=$WORK/src/${${SDIST[$1]:t}%.tar.gz}
  rm -rf -- $dir && tar -xzf $archive -C $WORK/src && print -r -- $dir
}

# --- cibuildwheel configurations -----------------------------------------------------------
# A config file of our own replaces each package's [tool.cibuildwheel] table, which may name
# options this cibuildwheel no longer accepts, and skips their test suites.
cat > $WORK/cibw.toml <<EOF
[tool.cibuildwheel]
build = "cp313-*"
enable = []
test-command = ""
xbuild-tools = []
EOF
# Rust: never set CARGO_BUILD_TARGET. maturin finds the iOS target from the cross-build
# environment by itself; the variable would also compile maturin for iOS, and pip caches that
# broken build in ~/.cache/pip/wheels.
sed 's/^xbuild-tools = \[\]/xbuild-tools = ["cargo", "rustc", "rustup"]/' $WORK/cibw.toml > $WORK/cibw-rust.toml

built() {  # built NAME: the device and simulator wheels for the locked version exist
  local stem=${${SDIST[$1]:t}%.tar.gz}
  local device=($OUT/wheels/${stem}-*_iphoneos.whl(N)) simulator=($OUT/wheels/${stem}-*_iphonesimulator.whl(N))
  (( ${#device} && ${#simulator} ))
}

build() {  # build NAME SOURCE CONFIG
  if built $1; then echo "$1: already built"; return; fi
  echo "Building $1 ..."
  local start=$SECONDS
  if ! uvx --python $PYTHON $CIBUILDWHEEL --platform ios --config-file $3 \
       --output-dir $OUT/wheels $2 > $WORK/logs/$1.log 2>&1; then
    echo "  failed; see $WORK/logs/$1.log"; exit 1
  fi
  echo "  done in $(( SECONDS - start ))s"
}

# --- Packages that build unchanged ----------------------------------------------------------
build pydantic-core ${SDIST[pydantic-core]} $WORK/cibw-rust.toml
build ormsgpack ${SDIST[ormsgpack]} $WORK/cibw-rust.toml
build orjson ${SDIST[orjson]} $WORK/cibw-rust.toml
build regex ${SDIST[regex]} $WORK/cibw.toml
build pyyaml ${SDIST[pyyaml]} $WORK/cibw.toml  # no libyaml on iOS: pure-Python fallback

# --- zstandard: cffi is an optional backend that cannot build without libffi ----------------
if ! built zstandard; then
  src=$(unpack zstandard)
  sed -i '' '/"cffi[^"]*",$/d' $src/pyproject.toml
  build zstandard $src $WORK/cibw.toml
else
  echo "zstandard: already built"
fi

# --- uuid-utils: mac_address has no iOS branch, and abi3 links -lpython3.10 on iOS ----------
if ! built uuid-utils; then
  src=$(unpack uuid-utils)
  mac=$(awk '/^name = "mac_address"$/{f=1} f&&/^version/{v=$3} f&&/^checksum/{print v, $3; exit}' \
        $src/Cargo.lock | tr -d '"')
  mac_version=${mac% *} mac_sha=${mac#* }
  fetch https://static.crates.io/crates/mac_address/mac_address-$mac_version.crate $mac_sha \
        $WORK/sdists/mac_address-$mac_version.crate
  mkdir -p $src/vendor && tar -xzf $WORK/sdists/mac_address-$mac_version.crate -C $src/vendor
  mv $src/vendor/mac_address-$mac_version $src/vendor/mac_address
  sed -i '' 's/target_os = "macos",/target_os = "macos", target_os = "ios",/g' \
      $src/vendor/mac_address/src/lib.rs $src/vendor/mac_address/src/iter/mod.rs \
      $src/vendor/mac_address/Cargo.toml
  printf '\n[patch.crates-io]\nmac_address = { path = "vendor/mac_address" }\n' >> $src/Cargo.toml
  sed -i '' '/"abi3-py310",/d; /"generate-import-lib",/d' $src/Cargo.toml
  build uuid-utils $src $WORK/cibw-rust.toml
else
  echo "uuid-utils: already built"
fi

# --- lxml: cross-compile static libxml2 + libxslt for each slice ------------------------------
fetch https://download.gnome.org/sources/libxml2/${LIBXML2%.*}/libxml2-$LIBXML2.tar.xz \
      $LIBXML2_SHA256 $WORK/sdists/libxml2-$LIBXML2.tar.xz
fetch https://download.gnome.org/sources/libxslt/${LIBXSLT%.*}/libxslt-$LIBXSLT.tar.xz \
      $LIBXSLT_SHA256 $WORK/sdists/libxslt-$LIBXSLT.tar.xz
for sdk in iphoneos iphonesimulator; do
  built lxml && break
  [[ $sdk == iphoneos ]] && target=arm64-apple-ios13.0 || target=arm64-apple-ios13.0-simulator
  prefix=$WORK/xml/$sdk build_dir=$WORK/xml/build-$sdk
  if [[ ! -x $prefix/bin/xslt-config ]]; then
    echo "Building libxml2 $LIBXML2 and libxslt $LIBXSLT for $sdk ..."
    rm -rf -- $build_dir && mkdir -p $build_dir
    tar -xJf $WORK/sdists/libxml2-$LIBXML2.tar.xz -C $build_dir
    tar -xJf $WORK/sdists/libxslt-$LIBXSLT.tar.xz -C $build_dir
    (
      export PATH=/usr/bin:/bin:/usr/sbin:/sbin CFLAGS="-O2 -fPIC"
      export CC="$(xcrun --sdk $sdk -f clang) -target $target -isysroot $(xcrun --sdk $sdk --show-sdk-path)"
      cd $build_dir/libxml2-$LIBXML2
      ./configure --host=aarch64-apple-ios --prefix=$prefix --disable-shared --enable-static \
        --without-python --without-lzma --without-icu --with-zlib --with-iconv
      make -j8 && make install
      cd $build_dir/libxslt-$LIBXSLT
      ./configure --host=aarch64-apple-ios --prefix=$prefix --disable-shared --enable-static \
        --without-python --without-crypto --with-libxml-prefix=$prefix
      make -j8 && make install
    ) > $WORK/logs/libxml-$sdk.log 2>&1 || { echo "  failed; see $WORK/logs/libxml-$sdk.log"; exit 1; }
  fi
done
cat $WORK/cibw.toml - > $WORK/cibw-lxml.toml <<EOF

[[tool.cibuildwheel.overrides]]
select = "*_arm64_iphoneos"
environment = { LDFLAGS = "-liconv", XML2_CONFIG = "$WORK/xml/iphoneos/bin/xml2-config", XSLT_CONFIG = "$WORK/xml/iphoneos/bin/xslt-config" }

[[tool.cibuildwheel.overrides]]
select = "*_arm64_iphonesimulator"
environment = { LDFLAGS = "-liconv", XML2_CONFIG = "$WORK/xml/iphonesimulator/bin/xml2-config", XSLT_CONFIG = "$WORK/xml/iphonesimulator/bin/xslt-config" }
EOF
build lxml ${SDIST[lxml]} $WORK/cibw-lxml.toml

# --- The project itself, and the pins Briefcase installs --------------------------------------
uv build --wheel --out-dir $OUT/wheels >/dev/null
{
  echo "icm-research-pipeline==$(uv version --short)"
  uv export --no-dev --no-hashes --no-emit-project --no-header --no-annotate \
    --format requirements-txt | grep -v -E '^(hf-xet|sqlite-vec)=='
} > $OUT/requirements.txt
echo "Ready: $(ls $OUT/wheels | wc -l | tr -d ' ') wheels in $OUT/wheels"
