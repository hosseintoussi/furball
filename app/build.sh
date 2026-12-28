#!/bin/bash
# Makes Furball.app and Furball.dmg in app/build. Only what is listed here goes in: no account, no data of anyone's.
#   IDENTITY="Developer ID Application: ..."  signs it (default: the one in the keychain, or none: "-")
#   PROFILE=name  also has Apple check it (notarization), with credentials saved by: xcrun notarytool store-credentials name
set -euo pipefail
cd "$(dirname "$0")"
LIMA=${LIMA:-$(dirname "$(dirname "$(readlink -f "$(command -v limactl)")")")}
IDENTITY=${IDENTITY:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)"/\1/p' | head -1)}
IDENTITY=${IDENTITY:--}
OUT=$PWD/build; APP=$OUT/Furball.app; RES=$APP/Contents/Resources
rm -rf "$OUT"; mkdir -p "$APP/Contents/MacOS" "$RES"/{lima/bin,lima/share/lima/templates,Fonts,Licenses,guest}

swiftc -O -target arm64-apple-macos13.0 Engine.swift Remote.swift Screen.swift Welcome.swift main.swift -o "$APP/Contents/MacOS/Furball" & a=$!
( mkdir -p "$OUT/Furball.iconset"; swiftc icon.swift -o "$OUT/icon"; "$OUT/icon" icon.png "$OUT/Furball.iconset"
  iconutil -c icns "$OUT/Furball.iconset" -o "$RES/Furball.icns"; rm -r "$OUT/Furball.iconset" "$OUT/icon" ) & b=$!
F=https://raw.githubusercontent.com/google/fonts/main/ofl; mkdir -p .cache
get() { [ -s ".cache/$1" ] || { curl -fsSL -o ".cache/$1.part" "$F/$2" && mv ".cache/$1.part" ".cache/$1"; }; }
get HankenGrotesk.ttf hankengrotesk/HankenGrotesk%5Bwght%5D.ttf; get BricolageGrotesque.ttf bricolagegrotesque/BricolageGrotesque%5Bopsz%2Cwdth%2Cwght%5D.ttf
get OFL-Hanken.txt hankengrotesk/OFL.txt; get OFL-Bricolage.txt bricolagegrotesque/OFL.txt
wait $a; wait $b

cp Info.plist "$APP/Contents/"; cp furball.yaml "$RES/"
cp .cache/*.ttf "$RES/Fonts/"; cp .cache/OFL-*.txt "$RES/Licenses/"
cp "$LIMA/LICENSE" "$RES/Licenses/Lima-LICENSE.txt"; cp "$LIMA/NOTICE" "$RES/Licenses/Lima-NOTICE.txt"
cp -L "$LIMA/bin/limactl" "$RES/lima/bin/"; chmod u+w "$RES/lima/bin/limactl"
cp -L "$LIMA/share/lima/lima-guestagent.Linux-aarch64.gz" "$RES/lima/share/lima/"
cp -RL "$LIMA"/share/lima/templates/{default.yaml,_default,_images} "$RES/lima/share/lima/templates/"
python3 ../tests/clash.py ../guest/deck.py ../guest/face/*.py
cp menubar.png "$RES/"
G=../guest; cp "$G"/{setup.sh,CLAUDE.md,tmux.conf,furball-agent,panel,colors,ask.py,assistant.py,deck.py,desktop_mcp.py,assistant_mcp.py,art.py,tongue.py,apps.py,weather.py,tiling.py,watch.py,usage.py,heard,zathura,xdg-open} "$RES/guest/"; cp -R "$G/face" "$G/theme" "$G/sky" "$G/fit" "$G/guides" "$RES/guest/"
find "$RES" -name .DS_Store -delete; rm -rf "$RES/guest/face/__pycache__"; chmod -R u+w "$RES"
(cd "$RES/guest" && find . -type f | sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-16) > "$OUT/v"; mv "$OUT/v" "$RES/guest/VERSION"

# Everything the setup reads must be there, or a new computer is never finished
for f in weather.py usage.py sky face/__init__.py face/base.py guides/calendar.md guides/documents.md guides/screen.md $(grep -oE '\$SRC/[A-Za-z0-9_.-]+' "$RES/guest/setup.sh" | cut -d/ -f2 | sort -u); do
  [ -e "$RES/guest/$f" ] || { echo "guest/$f is missing from the app" >&2; exit 1; }
done

# Nothing private may leave with it
if grep -rIlE 'sk-ant-|oauthAccount|refreshToken|/Users/' "$RES/guest" "$RES/furball.yaml"; then echo "Something private is in the app" >&2; exit 1; fi

sign() { codesign --force --options runtime $([ "$IDENTITY" = - ] || echo --timestamp) --sign "$IDENTITY" "$@"; }
xattr -cr "$APP"
sign --entitlements virtual.entitlements "$RES/lima/bin/limactl"
sign "$APP"
codesign --verify --deep --strict "$APP"

mkdir "$OUT/disk"; cp -R "$APP" "$OUT/disk/"; ln -s /Applications "$OUT/disk/Applications"
hdiutil create -quiet -volname Furball -srcfolder "$OUT/disk" -format UDZO "$OUT/Furball.dmg"; rm -r "$OUT/disk"
[ "$IDENTITY" = - ] || codesign --sign "$IDENTITY" --timestamp "$OUT/Furball.dmg"
if [ -n "${PROFILE:-}" ]; then
  xcrun notarytool submit "$OUT/Furball.dmg" --keychain-profile "$PROFILE" --wait
  xcrun stapler staple "$OUT/Furball.dmg"
fi
du -sh "$APP" "$OUT/Furball.dmg"
