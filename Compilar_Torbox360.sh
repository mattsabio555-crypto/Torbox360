#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -f "Icons/torbox_orbe.ico" ] || /ucrt64/bin/python generar_logo.py
SDL_BINS=""
for f in /ucrt64/bin/*SDL*.dll; do
    [ -f "$f" ] && SDL_BINS="$SDL_BINS --add-binary=\"$(cygpath -m "$f")\;.\""
done
rm -f Torbox360.spec
eval /ucrt64/bin/python -m PyInstaller --noconfirm --onefile --windowed \
    --name "Torbox360" \
    --icon="C:/ISOTORBOX360/Icons/torbox_orbe.ico" \
    --add-data="C:/ISOTORBOX360/Icons\;Icons" \
    $SDL_BINS --collect-all pygame --collect-all PIL torbox360.py
cp -f dist/Torbox360.exe ./Torbox360.exe
ie4uinit.exe -show 2>/dev/null || true
echo "¡Torbox360 v5.8 compilado con exito!"
