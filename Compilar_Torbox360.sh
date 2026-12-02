#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
[ -f "Icons/torbox_orbe.ico" ] || /ucrt64/bin/python generar_logo.py
SDL_BINS=""
for f in /ucrt64/bin/*SDL*.dll; do
    [ -f "$f" ] && SDL_BINS="$SDL_BINS --add-binary=\"$(cygpath -m "$f")\;.\""
done
# [v6.0-wallpapers] OpenCV es opcional: solo se empaqueta si esta instalado (.mp4).
EXTRA_PYI=""
if /ucrt64/bin/python -c "import cv2, numpy" >/dev/null 2>&1; then
    EXTRA_PYI="--collect-all cv2 --hidden-import numpy"
    echo "OpenCV detectado: fondos .mp4 disponibles."
else
    echo "OpenCV no instalado: .mp4 desactivado (.gif e imagenes funcionan)."
fi
rm -f Torbox360.spec
eval /ucrt64/bin/python -m PyInstaller --noconfirm --onefile --windowed \
    --name "Torbox360" \
    --icon="C:/ISOTORBOX360/Icons/torbox_orbe.ico" \
    --add-data="C:/ISOTORBOX360/Icons\;Icons" \
    $SDL_BINS $EXTRA_PYI --hidden-import=torbox_wallpapers \
    --collect-all pygame --collect-all PIL torbox360.py
cp -f dist/Torbox360.exe ./Torbox360.exe
ie4uinit.exe -show 2>/dev/null || true
echo "¡Torbox360 v6.0 compilado con exito!"
