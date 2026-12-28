#!/bin/bash
# Makes sender/Furball.app, which shows Furball's notifications on this Mac under its own name and icon. Needs Apple's command line tools.
set -euo pipefail
cd "$(dirname "$0")"
APP=Furball.app; NEW=$(mktemp -d)/Furball.app; mkdir -p "$NEW/Contents/"{MacOS,Resources}
swiftc -O -target arm64-apple-macos13.0 Sender.swift -o "$NEW/Contents/MacOS/Furball"
W=$(mktemp -d); mkdir "$W/Furball.iconset"; swiftc ../app/icon.swift -o "$W/icon"; "$W/icon" ../app/icon.png "$W/Furball.iconset"
iconutil -c icns "$W/Furball.iconset" -o "$NEW/Contents/Resources/Furball.icns"; rm -r "$W"
cat > "$NEW/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>app.furball.sender</string>
<key>CFBundleExecutable</key><string>Furball</string>
<key>CFBundleName</key><string>Furball</string>
<key>CFBundleIconFile</key><string>Furball</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
P
IDENTITY=${IDENTITY:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)"/\1/p' | head -1)}
codesign --force --options runtime --sign "${IDENTITY:--}" "$NEW"
[ ! -d "$APP" ] || rm -rf "$APP"
mv -f "$NEW" "$APP"
