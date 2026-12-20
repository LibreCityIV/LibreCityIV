#!/usr/bin/env bash
# Build all desktop previews from macOS. No game files or downloaded mods are packaged.
set -euo pipefail
cd "$(dirname "$0")/.."
export CGO_ENABLED=0
export GOFLAGS=""
mkdir -p dist build
work=$(mktemp -d "$PWD/build/desktop.XXXXXX")
trap 'rm -rf "$work"' EXIT
flags="-s -w -X main.packaged=yes"
GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "$flags -H=windowsgui" -o "$work/LibreCityIV.exe" .
zip -qj dist/LibreCityIV-Windows-x64.zip "$work/LibreCityIV.exe"
GOOS=linux GOARCH=amd64 go build -trimpath -ldflags "$flags" -o "$work/LibreCityIV" .
COPYFILE_DISABLE=1 tar -czf dist/LibreCityIV-Linux-x64.tar.gz -C "$work" LibreCityIV
app="$work/LibreCity IV.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$work/City.iconset"
for cpu in arm64 amd64;do
 GOOS=darwin GOARCH=$cpu go build -trimpath -ldflags "$flags" -o "$work/$cpu" .
done
lipo -create "$work/arm64" "$work/amd64" -output "$app/Contents/MacOS/LibreCityIV"
sips -s format png site/icon.svg --out "$work/icon.png" >/dev/null
for side in 16 32 128 256 512;do
 sips -z "$side" "$side" "$work/icon.png" --out "$work/City.iconset/icon_${side}x$side.png" >/dev/null
 sips -z "$((side*2))" "$((side*2))" "$work/icon.png" --out "$work/City.iconset/icon_${side}x$side@2x.png" >/dev/null
done
iconutil -c icns "$work/City.iconset" -o "$app/Contents/Resources/City.icns"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>LibreCity IV</string>
<key>CFBundleExecutable</key><string>LibreCityIV</string>
<key>CFBundleIdentifier</key><string>iv.librecity.prepare</string>
<key>CFBundleIconFile</key><string>City.icns</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>2</string>
<key>CFBundleShortVersionString</key><string>0.2.0</string>
<key>LSUIElement</key><true/>
<key>NSAppleEventsUsageDescription</key><string>Move LibreCity IV to the Trash when you choose Remove helper.</string>
</dict></plist>
PLIST
codesign --force --sign - "$app"
codesign --verify --strict --all-architectures "$app"
ditto -c -k --keepParent --norsrc "$app" dist/LibreCityIV-macOS.zip
