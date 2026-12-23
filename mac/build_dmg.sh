#!/usr/bin/env bash
# 构建 macOS 未公证 DMG（GitHub Actions macOS runner 或本机 macOS 使用）。
# 不配置 Apple 证书、不 notarize、不上 App Store。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-1.1.4}"
BUILD_NUMBER="${BUILD_NUMBER:-$(date -u +%Y%m%d%H%M%S)}"
GITHUB_SHA="${GITHUB_SHA:-local}"
ARCH="$(uname -m)"

case "$ARCH" in
  arm64)
    PY_ASSET="cpython-3.12.16+20261215-aarch64-apple-darwin-install_only.tar.gz"
    PY_SHA256="8f49cf65aeaf5f9e412ba809c8fd298bdd062e51995dcbe68fc566d70495ead4"
    ;;
  x86_64)
    PY_ASSET="cpython-3.12.16+20261215-x86_64-apple-darwin-install_only.tar.gz"
    PY_SHA256="b97d29d167d50b9e266b853edfcf8a2ff7923fb063cdf72c7e8f62e4ea9fc2f6"
    ;;
  *)
    echo "Unsupported architecture: $ARCH" >&2
    exit 1
    ;;
esac

PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/${PY_ASSET//+/%2B}"

CACHE="$ROOT/.build/cache"
BUILD="$ROOT/.build/mac/$ARCH"
APP="$BUILD/GaoshuAI.app"
RUNTIME="$BUILD/runtime"
PY="$RUNTIME/python/bin/python3"
SEED="$BUILD/seeddata"
DMG="$BUILD/GaoshuAI-Mac-${VERSION}-unsigned-${ARCH}.dmg"
MANIFEST="$BUILD/GaoshuAI-Mac-${VERSION}-unsigned-${ARCH}.manifest.json"

mkdir -p "$CACHE" "$BUILD"
rm -rf "$APP" "$RUNTIME" "$SEED" "$BUILD/dmg" "$DMG" "$MANIFEST"
mkdir -p "$RUNTIME"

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
"$PY" --version

echo "Installing macOS dependencies..."
"$PY" -m pip install --no-cache-dir --disable-pip-version-check --no-compile --only-binary=:all: \
  -r "$ROOT/requirements-mac.txt"

echo "Building knowledge base and question bank..."
mkdir -p "$SEED"
(
  cd "$ROOT"
  GAOSHU_DATA_DIR="$SEED" "$PY" tools/build_kb.py
  GAOSHU_DATA_DIR="$SEED" "$PY" tools/build_bank.py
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

echo "Building Swift launcher..."
MACOSX_DEPLOYMENT_TARGET=12.0 xcrun --sdk macosx swiftc -O \
  -o "$APP/Contents/MacOS/GaoshuAI" "$ROOT/mac/main.swift" \
  -framework AppKit -framework WebKit

if [[ -f "$ROOT/desktop/icon.ico" ]]; then
  echo "Building app icon..."
  "$PY" "$ROOT/mac/make_icns.py" "$ROOT/desktop/icon.ico" "$BUILD/AppIcon.iconset"
  iconutil -c icns "$BUILD/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"
fi

echo "Ad-hoc signing (no Developer ID, no notarization)..."
xattr -cr "$APP" || true
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
# 预期失败：未公证的 ad-hoc 应用会被 Gatekeeper 拒绝；这里只记录，不让构建失败。
spctl -a -vv "$APP" 2>&1 || true

echo "Running bundle smoke test (backend + local HTTP)..."
"$APP/Contents/MacOS/GaoshuAI" --smoke-test
if pgrep -f "$APP/Contents/Resources/runtime/python/bin/python3" >/dev/null 2>&1; then
  echo "Server process leaked after smoke test" >&2
  exit 1
fi

echo "Creating DMG..."
mkdir -p "$BUILD/dmg"
ditto "$APP" "$BUILD/dmg/GaoshuAI.app"
ln -s /Applications "$BUILD/dmg/Applications"
cp "$ROOT/mac/安装说明.txt" "$BUILD/dmg/安装说明.txt"
hdiutil create -volname "GaoshuAI" -srcfolder "$BUILD/dmg" -ov -format UDZO "$DMG"
hdiutil verify "$DMG"

echo "Verifying DMG contents..."
MOUNT_POINT="$(hdiutil attach -nobrowse -readonly "$DMG" | tail -1 | awk '{print $NF}')"
if [[ ! -x "$MOUNT_POINT/GaoshuAI.app/Contents/MacOS/GaoshuAI" ]]; then
  echo "DMG does not contain the expected app: $MOUNT_POINT" >&2
  hdiutil detach "$MOUNT_POINT" >/dev/null 2>&1 || true
  exit 1
fi
hdiutil detach "$MOUNT_POINT" >/dev/null

shasum -a 256 "$DMG" > "$DMG.sha256"
"$PY" - "$DMG" "$MANIFEST" "$VERSION" "$ARCH" "$BUILD_NUMBER" "$GITHUB_SHA" <<'PY'
import hashlib
import json
import os
import sys

dmg, manifest, version, arch, build_number, commit = sys.argv[1:7]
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
}
with open(manifest, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2)
print(json.dumps(data, ensure_ascii=False, indent=2))
PY

echo "Done: $DMG"
ls -lh "$DMG" "$MANIFEST"
