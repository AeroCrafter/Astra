#!/bin/zsh
set -eu
cd "${0:A:h}"
output="${1:?Provide an output directory}/Astra.app"
cache="${2:?Provide a build directory}"
mkdir -p "$output/Contents/MacOS" "$output/Contents/Resources" "$cache/AppIcon.iconset"
export CLANG_MODULE_CACHE_PATH="$cache/modules"
cat > "$output/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
 <key>CFBundleName</key><string>Astra</string>
 <key>CFBundleDisplayName</key><string>Astra</string>
 <key>CFBundleIdentifier</key><string>local.secondbrain.astra</string>
 <key>CFBundleExecutable</key><string>Astra</string>
 <key>CFBundleVersion</key><string>4</string>
 <key>CFBundleShortVersionString</key><string>1.3</string>
 <key>CFBundlePackageType</key><string>APPL</string>
 <key>CFBundleIconFile</key><string>AppIcon</string>
 <key>NSHighResolutionCapable</key><true/>
 <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
if [[ -n "${ASTRA_HOME:-}" ]]; then
    /usr/bin/plutil -insert AstraDataRoot -string "$ASTRA_HOME" "$output/Contents/Info.plist"
elif [[ -f ../.astra-home ]]; then
    /usr/bin/plutil -insert AstraDataRoot -string "$(cd "../$(cat ../.astra-home)" && pwd -P)" "$output/Contents/Info.plist"
fi
backend="$output/Contents/Resources/backend"
mkdir -p "$backend/web"
cp ../{archive,brain,bridge,continuity,dance_brief,detail,director,documents,extend_motion,intake,intent,media,memory,models,preferences,server,storage,worker}.py "$backend/"
cp ../schema.sql ../models.json ../chat-model.json "$backend/"
cp ../web/{index.html,app.css,app.js} "$backend/web/"
swiftc -swift-version 5 -parse-as-library -O -framework AppKit -framework WebKit Astra.swift Attachments.swift -o "$output/Contents/MacOS/Astra"
swiftc -swift-version 5 Icon.swift -o "$cache/make-icon"
"$cache/make-icon" "$cache/AppIcon.iconset"
iconutil -c icns "$cache/AppIcon.iconset" -o "$output/Contents/Resources/AppIcon.icns"
codesign -s - --force "$output"
codesign -v --strict "$output"
