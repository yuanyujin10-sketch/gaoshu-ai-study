#!/usr/bin/env bash
# 构建 macOS 未公证 DMG（GitHub Actions macOS runner 或本机 macOS 使用）。
# 不配置 Apple 证书、不 notarize、不上 App Store。
#
# 支持交叉打包：在 x86_64 的 GitHub runner 上，用 TARGET_ARCH=arm64 下载 arm64
# Python 运行时和 arm64 wheels 组装 arm64 App；该模式不能在本机启动 arm64 后端，
# 因此跳过原生 smoke test（manifest 会标注 smoke_tested=false）。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.1.5}"
BUILD_NUMBER="${BUILD_NUMBER:-$(date -u +%Y%m%d%H%M%S)}"
GITHUB_SHA="${GITHUB_SHA:-local}"

HOST_ARCH="$(uname -m)"
TARGET_ARCH="${TARGET_ARCH:-$HOST_ARCH}"
CROSS=0
if [[ "$TARGET_ARCH" != "$HOST_ARCH" ]]; then
  CROSS=1
fi

case "$TARGET_ARCH" in
  arm64)
    PY_ASSET="cpython-3.12.16+20261215-aarch64-apple-darwin-install_only.tar.gz"
    PY_SHA256="8f49cf65aeaf5f9e412ba809c8fd298bdd062e51995dcbe68fc566d70495ead4"
    PIP_PLATFORM="macosx_11_0_arm64"
    SWIFT_TARGET="arm64-apple-macos12.0"
    ;;
  x86_64)
    PY_ASSET="cpython-3.12.16+20261215-x86_64-apple-darwin-install_only.tar.gz"
    PY_SHA256="b97d29d167d50b9e266b853edfcf8a2ff7923fb063cdf72c7e8f62e4ea9fc2f6"
    PIP_PLATFORM="macosx_10_16_x86_64"
    SWIFT_TARGET="x86_64-apple-macos12.0"
    ;;
  *)
    echo "Unsupported target architecture: $TARGET_ARCH" >&2
    exit 1
    ;;
esac

PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${PY_ASSET//+/%2B}"

CACHE="$ROOT/.build/cache"
BUILD="$ROOT/.build/mac/$TARGET_ARCH"
APP="$BUILD/GaoshuAI.app"
RUNTIME="$BUILD/runtime"
PY="$RUNTIME/python/bin/python3"
SEED="$BUILD/seeddata"
DMG="$BUILD/GaoshuAI-Mac-${VERSION}-unsigned-${TARGET_ARCH}.dmg"
MANIFEST="$BUILD/GaoshuAI-Mac-${VERSION}-unsigned-${TARGET_ARCH}.manifest.json"

mkdir -p "$CACHE" "$BUILD"
rm -rf "$APP" "$RUNTIME" "$SEED" "$BUILD/dmg" "$BUILD/AppIcon.iconset" "$DMG" "$MANIFEST"
mkdir -p "$RUNTIME"

HOST_PY="${HOST_PYTHON:-}"
if [[ -z "$HOST_PY" ]]; then
  HOST_PY="$(command -v python3 || true)"
fi
if [[ "$CROSS" == "1" ]]; then
  if [[ -z "$HOST_PY" ]] || ! "$HOST_PY" --version >/dev/null 2>&1; then
    echo "Cross build requires HOST_PYTHON (or python3) on the host." >&2
    exit 1
  fi
fi
RUN_PY="$PY"
if [[ "$CROSS" == "1" ]]; then
  RUN_PY="$HOST_PY"
fi

TARBALL="$CACHE/$PY_ASSET"
if [[ ! -f "$TARBALL" ]] || [[ "$(shasum -a 256 "$TARBALL" | awk '{print $1}')" != "$PY_SHA256" ]]; then
  echo "Downloading $PY_URL"
  curl -fL --retry 3 --retry-delay 2 -o "$TARBALL" "$PY_URL"
fi
ACTUAL_SHA="$(shasum -a 256 "$TARBALL" | awk '{print $1}')"
if [[ "$ACTUAL_SHA" != "$PY_SHA256" ]]; then
  echo "Python runtime checksum mismatch: $ACTUAL_SHA" >&2
  exit 1
fi
echo "Python runtime sha256 ok: $PY_SHA256"

tar -xzf "$TARBALL" -C "$RUNTIME"
if [[ ! -x "$PY" ]]; then
  echo "Bundled Python missing after extract: $PY" >&2
  exit 1
fi
if [[ "$CROSS" == "1" ]]; then
  echo "Cross build: target=$TARGET_ARCH host=$HOST_ARCH; bundled Python is not executed on this host."
  file "$PY"
else
  "$PY" --version
fi

echo "Installing macOS dependencies for $TARGET_ARCH..."
if [[ "$CROSS" == "1" ]]; then
  SITE="$RUNTIME/python/lib/python3.12/site-packages"
  mkdir -p "$SITE"
  "$HOST_PY" -m pip install --target "$SITE" --no-cache-dir --disable-pip-version-check --no-compile \
    --only-binary=:all: --platform "$PIP_PLATFORM" --python-version 312 --implementation cp --abi cp312 \
    -r "$ROOT/requirements-mac.txt"
else
  "$PY" -m pip install --no-cache-dir --disable-pip-version-check --no-compile --only-binary=:all: \
    -r "$ROOT/requirements-mac.txt"
fi

echo "Building knowledge base and question bank..."
mkdir -p "$SEED"
(
  cd "$ROOT"
  GAOSHU_DATA_DIR="$SEED" "$RUN_PY" tools/build_kb.py
  GAOSHU_DATA_DIR="$SEED" "$RUN_PY" tools/build_bank.py
)
for name in question_bank.json kb.json kb_chunks.json; do
  if [[ ! -s "$SEED/$name" ]]; then
    echo "Missing seed data: $name" >&2
    exit 1
  fi
done

echo "Assembling app bundle..."
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/backend"
cp "$ROOT/mac/Info.plist" "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $BUILD_NUMBER" "$APP/Contents/Info.plist"
printf 'APPL????' > "$APP/Contents/PkgInfo"

rsync -a --exclude '__pycache__' --exclude '*.pyc' "$ROOT/app" "$APP/Contents/Resources/backend/"
rsync -a "$ROOT/AI炼化" "$APP/Contents/Resources/backend/"
rsync -a "$ROOT/教材" "$APP/Contents/Resources/backend/"
mkdir -p "$APP/Contents/Resources/backend/data"
cp "$SEED/question_bank.json" "$SEED/kb.json" "$SEED/kb_chunks.json" "$APP/Contents/Resources/backend/data/"

mkdir -p "$APP/Contents/Resources/runtime"
ditto "$RUNTIME/python" "$APP/Contents/Resources/runtime/python"

echo "Building Swift launcher for $TARGET_ARCH..."
MACOSX_DEPLOYMENT_TARGET=12.0 xcrun --sdk macosx swiftc -O -swift-version 5 -target "$SWIFT_TARGET" \
  -o "$APP/Contents/MacOS/GaoshuAI" "$ROOT/mac/main.swift" \
  -framework AppKit -framework WebKit

if [[ -f "$ROOT/mac/AppIcon-1024.png" ]]; then
  echo "Building app icon..."
  ICONSET="$BUILD/AppIcon.iconset"
  mkdir -p "$ICONSET"
  for spec in \
    "16 icon_16x16.png" \
    "32 icon_16x16@2x.png" \
    "32 icon_32x32.png" \
    "64 icon_32x32@2x.png" \
    "128 icon_128x128.png" \
    "256 icon_128x128@2x.png" \
    "256 icon_256x256.png" \
    "512 icon_256x256@2x.png" \
    "512 icon_512x512.png" \
    "1024 icon_512x512@2x.png"; do
    set -- $spec
    sips -z "$1" "$1" "$ROOT/mac/AppIcon-1024.png" --out "$ICONSET/$2" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
fi

assert_arch() {
  local path="$1"
  local info
  info="$(file -b "$path")"
  if ! printf '%s' "$info" | grep -q "$TARGET_ARCH"; then
    echo "Architecture mismatch for $path: $info (expected $TARGET_ARCH)" >&2
    exit 1
  fi
}
assert_arch "$APP/Contents/MacOS/GaoshuAI"
assert_arch "$APP/Contents/Resources/runtime/python/bin/python3"

echo "Ad-hoc signing (no Developer ID, no notarization)..."
xattr -cr "$APP" || true
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
# 预期失败：未公证的 ad-hoc 应用会被 Gatekeeper 拒绝；这里只记录，不让构建失败。
spctl -a -vv "$APP" 2>&1 || true

if [[ "$CROSS" == "1" ]]; then
  echo "Cross build: skipping native smoke test (target $TARGET_ARCH cannot run on $HOST_ARCH)."
  echo "The native x86_64 build runs the same backend smoke test earlier in this workflow."
  SMOKE_TESTED="false"
else
  echo "Running bundle smoke test (backend + local HTTP)..."
  "$APP/Contents/MacOS/GaoshuAI" --smoke-test
  if pgrep -f "$APP/Contents/Resources/runtime/python/bin/python3" >/dev/null 2>&1; then
    echo "Server process leaked after smoke test" >&2
    exit 1
  fi
  SMOKE_TESTED="true"
fi

echo "Creating DMG..."
mkdir -p "$BUILD/dmg"
ditto "$APP" "$BUILD/dmg/GaoshuAI.app"
ln -s /Applications "$BUILD/dmg/Applications"
cp "$ROOT/mac/安装说明.txt" "$BUILD/dmg/安装说明.txt"
hdiutil create -volname "GaoshuAI-${TARGET_ARCH}" -srcfolder "$BUILD/dmg" -ov -format UDZO "$DMG"
hdiutil verify "$DMG"

echo "Verifying DMG contents..."
MOUNT_POINT="$(hdiutil attach -nobrowse -readonly "$DMG" | tail -1 | awk '{print $NF}')"
if [[ ! -x "$MOUNT_POINT/GaoshuAI.app/Contents/MacOS/GaoshuAI" ]]; then
  echo "DMG does not contain the expected app: $MOUNT_POINT" >&2
  hdiutil detach "$MOUNT_POINT" >/dev/null 2>&1 || hdiutil detach "$MOUNT_POINT" -force >/dev/null 2>&1 || true
  exit 1
fi
hdiutil detach "$MOUNT_POINT" >/dev/null 2>&1 || hdiutil detach "$MOUNT_POINT" -force >/dev/null 2>&1 || true

( cd "$BUILD" && shasum -a 256 "$(basename "$DMG")" > "$DMG.sha256" )

"$RUN_PY" - "$DMG" "$MANIFEST" "$VERSION" "$TARGET_ARCH" "$BUILD_NUMBER" "$GITHUB_SHA" "$CROSS" "$SMOKE_TESTED" <<'PY'
import hashlib
import json
import os
import sys

dmg, manifest, version, arch, build_number, commit, cross, smoke_tested = sys.argv[1:9]
digest = hashlib.sha256()
with open(dmg, "rb") as fh:
    for chunk in iter(lambda: fh.read(1024 * 1024), b""):
        digest.update(chunk)
data = {
    "product": "高数 AI 学习包",
    "platform": "macos",
    "architecture": arch,
    "version": version,
    "build": build_number,
    "commit": commit,
    "file": os.path.basename(dmg),
    "size_bytes": os.path.getsize(dmg),
    "sha256": digest.hexdigest(),
    "signed": "ad-hoc (not Developer ID)",
    "notarized": False,
    "app_store": False,
    "build_mode": "cross" if cross == "1" else "native",
    "smoke_tested": smoke_tested == "true",
    "native_tests": "see GitHub Actions macOS job (pytest + native x86_64 smoke)",
}
with open(manifest, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
print(json.dumps(data, ensure_ascii=False, indent=2))
PY

echo "Done: $DMG"
ls -lh "$DMG" "$MANIFEST"
