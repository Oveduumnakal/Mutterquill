#!/bin/sh
# Wrap the folder build as an AppImage. Usage: packaging/appimage.sh path/to/appimagetool
set -eu
tool=$1
rm -rf build/AppDir
mkdir -p build/AppDir/usr/lib
cp -a dist/Mutterquill build/AppDir/usr/lib/mutterquill
cp assets/icons/mutterquill-256.png build/AppDir/mutterquill.png
cat > build/AppDir/mutterquill.desktop <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Mutterquill
Comment=Reference cards for the tabletop
Exec=Mutterquill
Icon=mutterquill
Categories=Game;
Terminal=false
DESKTOP
cat > build/AppDir/AppRun <<'APPRUN'
#!/bin/sh
exec "$(dirname "$(readlink -f "$0")")/usr/lib/mutterquill/Mutterquill" "$@"
APPRUN
chmod +x build/AppDir/AppRun
ARCH=x86_64 "$tool" --appimage-extract-and-run build/AppDir dist/Mutterquill-x86_64.AppImage
