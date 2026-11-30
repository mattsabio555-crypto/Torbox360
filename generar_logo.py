# -*- coding: utf-8 -*-
"""
generar_logo.py - Genera el logo "Orbe Torbox" (estilo Xbox 360 NXE / Series X).

Salida (carpeta Icons junto a este script, normalmente C:\\Torbox\\Icons):
    torbox_orbe.png   512x512 con transparencia (para la interfaz / ventana)
    torbox_orbe.ico   16, 24, 32, 48, 64, 128 y 256 px (para el .exe)

Dibujo a 1024x1024 con degradados radiales y reducción con LANCZOS
(supersampling) para obtener bordes suaves. Solo requiere Pillow.

Paleta: verde esmeralda #107C10, negro carbón #121212, metal y neón.
"""
from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

# -----------------------------------------------------------------------------
# Configuración
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
ICONS_DIR = BASE_DIR / "Icons"
PNG_PATH = ICONS_DIR / "torbox_orbe.png"
ICO_PATH = ICONS_DIR / "torbox_orbe.ico"

MASTER = 1024                      # lienzo de trabajo (supersampling)
C = MASTER // 2                    # centro
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
TINY_MAX = 32                      # hasta este tamaño se usa la variante "tiny"

EMERALD = (16, 124, 16)            # #107C10
CARBON = (18, 18, 18)              # #121212
NEON = (70, 255, 90)

RESAMPLE = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
BICUBIC = Image.Resampling.BICUBIC if hasattr(Image, "Resampling") else Image.BICUBIC


# -----------------------------------------------------------------------------
# Utilidades de degradado
# -----------------------------------------------------------------------------
def _lerp(a, b, t):
    return a + (b - a) * t


def _build_lut(stops):
    """stops: [(t, (r,g,b,a)), ...] con t en 0..1 -> 4 tablas de 256 valores."""
    luts = [[], [], [], []]
    for i in range(256):
        t = i / 255.0
        if t <= stops[0][0]:
            col = stops[0][1]
        elif t >= stops[-1][0]:
            col = stops[-1][1]
        else:
            col = stops[-1][1]
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t0 <= t <= t1:
                    k = 0 if t1 == t0 else (t - t0) / (t1 - t0)
                    col = tuple(_lerp(c0[j], c1[j], k) for j in range(4))
                    break
        for j in range(4):
            luts[j].append(max(0, min(255, int(round(col[j])))))
    return luts


def apply_ramp(gray, stops):
    """Convierte una imagen 'L' en RGBA usando una rampa de color."""
    lr, lg, lb, la = _build_lut(stops)
    return Image.merge("RGBA", (gray.point(lr), gray.point(lg), gray.point(lb), gray.point(la)))


def blank():
    return Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))


def radial_layer(cx, cy, radius, stops):
    """Degradado radial centrado en (cx, cy); t=0 centro, t=1 borde del radio.

    El gradiente base de Pillow "da la vuelta" justo en su borde, así que se
    genera un 3% más grande y se recorta en círculo dentro de la zona segura.
    """
    margin = 1.03
    big = int(round(radius * margin))
    g = Image.radial_gradient("L").resize((2 * big, 2 * big), BICUBIC)
    scaled = [(t / margin, col) for t, col in stops]
    col = apply_ramp(g, scaled)
    layer = blank()
    layer.paste(col, (int(cx) - big, int(cy) - big))
    return clip(layer, circle_mask(cx, cy, radius))


def vertical_gradient(stops, top=0, bottom=MASTER):
    """Degradado vertical RGBA a pantalla completa entre 'top' y 'bottom'."""
    g = Image.linear_gradient("L").resize((MASTER, max(1, bottom - top)), BICUBIC)
    col = apply_ramp(g, stops)
    layer = blank()
    layer.paste(col, (0, top))
    return layer


def diagonal_gradient(stops):
    """Degradado diagonal (arriba-izquierda -> abajo-derecha)."""
    v = Image.linear_gradient("L").resize((MASTER, MASTER), BICUBIC)
    h = Image.linear_gradient("L").transpose(Image.Transpose.ROTATE_90 if hasattr(Image, "Transpose")
                                             else Image.ROTATE_90).resize((MASTER, MASTER), BICUBIC)
    return apply_ramp(ImageChops.add(v, h, scale=2), stops)


def circle_mask(cx, cy, r):
    m = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(m).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    return m


def ring_mask(cx, cy, r_out, r_in):
    return ImageChops.subtract(circle_mask(cx, cy, r_out), circle_mask(cx, cy, r_in))


def clip(layer, mask):
    layer = layer.copy()
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    return layer


def with_mask(layer, mask):
    return clip(layer, mask)


def glow_from_mask(mask, color, blur, strength=1.0):
    """Capa de resplandor a partir de una máscara 'L'."""
    soft = mask.filter(ImageFilter.GaussianBlur(blur))
    if strength != 1.0:
        soft = soft.point(lambda v: min(255, int(v * strength)))
    layer = Image.new("RGBA", (MASTER, MASTER), color + (0,))
    layer.putalpha(soft)
    return layer


def polygon_mask(points):
    m = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(m).polygon(points, fill=255)
    return m


def comp(base, *layers):
    for lyr in layers:
        base = Image.alpha_composite(base, lyr)
    return base


# -----------------------------------------------------------------------------
# Forma de la "T" estilizada (con guiño a la "X" mediante diagonales detrás)
# -----------------------------------------------------------------------------
def t_points(scale=1.0, dy=-10):
    base = [
        (300, 290), (724, 290), (764, 330), (764, 402),
        (582, 402), (566, 720), (540, 752), (484, 752),
        (458, 720), (442, 402), (260, 402), (260, 330),
    ]
    return [(C + (x - C) * scale, C + (y - C) * scale + dy) for x, y in base]


# -----------------------------------------------------------------------------
# Dibujo del orbe
# -----------------------------------------------------------------------------
def draw_orb(tiny=False):
    img = blank()
    R_OUT, R_BODY, R_WELL = 470, 440, 400

    # 1) Resplandor exterior neón
    img = comp(img, radial_layer(C, C, 511, [
        (0.00, NEON + (0,)),
        (0.80, NEON + (0,)),
        (0.90, (50, 230, 70, 120)),
        (1.00, NEON + (0,)),
    ]))

    # 2) Aro metálico (bisel cromado)
    metal = vertical_gradient([
        (0.00, (252, 255, 252, 255)),
        (0.22, (150, 166, 156, 255)),
        (0.42, (16, 20, 18, 255)),
        (0.58, (70, 82, 74, 255)),
        (0.74, (190, 206, 195, 255)),
        (0.90, (50, 60, 54, 255)),
        (1.00, (130, 148, 136, 255)),
    ], top=C - R_OUT, bottom=C + R_OUT)
    img = comp(img, clip(metal, ring_mask(C, C, R_OUT, R_BODY - 2)))

    # 3) Cuerpo del orbe: carbón en el borde -> esmeralda -> núcleo luminoso
    body = radial_layer(C - 40, C - 60, 500, [
        (0.00, (92, 235, 96, 255)),
        (0.22, (36, 176, 40, 255)),
        (0.45, EMERALD + (255,)),
        (0.72, (8, 56, 12, 255)),
        (1.00, CARBON + (255,)),
    ])
    img = comp(img, clip(body, circle_mask(C, C, R_BODY)))

    # 4) Surco oscuro + línea de neón interior (estética Series X)
    groove = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    groove.putalpha(ring_mask(C, C, R_BODY, R_BODY - 12).point(lambda v: int(v * 0.85)))
    img = comp(img, groove)

    neon_ring = ring_mask(C, C, R_BODY - 16, R_BODY - 26)
    img = comp(
        img,
        glow_from_mask(neon_ring, NEON, 14, 1.8),
        Image.composite(Image.new("RGBA", (MASTER, MASTER), NEON + (255,)), blank(), neon_ring),
    )

    # 5) "Pozo" interior de cristal: profundidad estilo NXE
    well = radial_layer(C, C + 20, R_WELL, [
        (0.00, (34, 205, 62, 240)),
        (0.35, (16, 142, 26, 240)),
        (0.70, (8, 78, 14, 245)),
        (1.00, (8, 30, 10, 250)),
    ])
    img = comp(img, clip(well, circle_mask(C, C, R_WELL)))

    # 6) Cintas de luz tipo NXE (arcos suaves translúcidos)
    if not tiny:
        swirl = Image.new("L", (MASTER, MASTER), 0)
        d = ImageDraw.Draw(swirl)
        d.arc((120, 220, 904, 960), start=200, end=330, fill=255, width=34)
        d.arc((180, 140, 860, 880), start=20, end=120, fill=200, width=22)
        swirl = swirl.filter(ImageFilter.GaussianBlur(16))
        ribbons = glow_from_mask(swirl, (150, 255, 170), 1, 0.55)
        img = comp(img, clip(ribbons, circle_mask(C, C, R_WELL - 6)))

    # 7) Guiño a la "X": dos diagonales de neón detrás de la T
    if not tiny:
        xmask = Image.new("L", (MASTER, MASTER), 0)
        dx = ImageDraw.Draw(xmask)
        dx.line((318, 318, 706, 706), fill=255, width=26)
        dx.line((706, 318, 318, 706), fill=255, width=26)
        xmask = ImageChops.multiply(xmask, circle_mask(C, C, R_WELL - 30))
        img = comp(
            img,
            glow_from_mask(xmask, NEON, 18, 1.4),
            glow_from_mask(xmask.filter(ImageFilter.GaussianBlur(2)), (190, 255, 200), 1, 0.35),
        )

    # 8) La "T" metálica con bisel, sombra y resplandor neón
    pts = t_points(scale=1.16 if tiny else 1.0, dy=-8 if tiny else -10)
    tmask = polygon_mask(pts)

    shadow_pts = [(x, y + 20) for x, y in pts]
    shadow = glow_from_mask(polygon_mask(shadow_pts), (0, 0, 0), 16, 1.6)
    halo = glow_from_mask(tmask, NEON, 26 if not tiny else 18, 1.25)
    img = comp(img, shadow, halo)

    ys = [p[1] for p in pts]
    steel = vertical_gradient([
        (0.00, (255, 255, 255, 255)),
        (0.35, (222, 240, 226, 255)),
        (0.70, (150, 178, 158, 255)),
        (1.00, (96, 126, 106, 255)),
    ], top=int(min(ys)), bottom=int(max(ys)))
    img = comp(img, clip(steel, tmask))

    if not tiny:
        # Bisel: línea clara arriba/izquierda y oscura abajo/derecha
        edge = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
        de = ImageDraw.Draw(edge)
        loop = pts + [pts[0]]
        de.line(loop, fill=(255, 255, 255, 235), width=7, joint="curve")
        inner = polygon_mask(pts).filter(ImageFilter.MinFilter(15))
        edge = clip(edge, ImageChops.lighter(inner, polygon_mask(pts).filter(ImageFilter.MinFilter(1))))
        img = comp(img, clip(edge, tmask))

        # Brillo especular sobre la barra superior de la T
        spec = Image.new("L", (MASTER, MASTER), 0)
        ImageDraw.Draw(spec).rounded_rectangle((300, 300, 724, 332), radius=14, fill=170)
        spec = spec.filter(ImageFilter.GaussianBlur(5))
        sp = Image.new("RGBA", (MASTER, MASTER), (255, 255, 255, 0))
        sp.putalpha(ImageChops.multiply(spec, tmask))
        img = comp(img, sp)

    # 9) Brillo de cristal (casquete superior) y luz inferior verde
    gloss_mask = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(gloss_mask).ellipse((190, 100, 834, 450), fill=255)
    gloss_mask = gloss_mask.filter(ImageFilter.GaussianBlur(2))
    gloss = vertical_gradient([
        (0.00, (255, 255, 255, 105)),
        (0.60, (230, 255, 235, 26)),
        (1.00, (200, 255, 210, 0)),
    ], top=100, bottom=450)
    img = comp(img, clip(gloss, gloss_mask))

    bottom_light = radial_layer(C, 930, 380, [
        (0.00, (120, 255, 140, 150)),
        (0.55, (50, 220, 80, 60)),
        (1.00, (30, 200, 60, 0)),
    ])
    img = comp(img, clip(bottom_light, circle_mask(C, C, R_BODY - 30)))

    # 10) Destello puntual
    if not tiny:
        img = comp(img, radial_layer(352, 214, 46, [
            (0.00, (255, 255, 255, 235)),
            (0.45, (255, 255, 255, 90)),
            (1.00, (255, 255, 255, 0)),
        ]))

    return img


# -----------------------------------------------------------------------------
# Escritura de archivos
# -----------------------------------------------------------------------------
def _png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def write_ico(path, frames):
    """Escribe un .ico multi-resolución con entradas PNG. frames: [(size, Image)]."""
    frames = sorted(frames, key=lambda f: f[0])
    blobs = [_png_bytes(im) for _, im in frames]
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = b""
    for (size, _), blob in zip(frames, blobs):
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    with open(path, "wb") as fh:
        fh.write(header + entries + b"".join(blobs))


def main():
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    print("[logo] Dibujando orbe a %dx%d ..." % (MASTER, MASTER))
    master = draw_orb(tiny=False)
    master_tiny = draw_orb(tiny=True)

    # PNG 512x512 transparente
    png = master.resize((512, 512), RESAMPLE)
    png.save(PNG_PATH, format="PNG", optimize=True)
    print("[logo] OK  %s" % PNG_PATH)

    # ICO multi-resolución (variante simplificada para tamaños muy pequeños)
    frames = []
    for size in ICO_SIZES:
        src = master_tiny if size <= TINY_MAX else master
        frames.append((size, src.resize((size, size), RESAMPLE)))
    write_ico(ICO_PATH, frames)
    print("[logo] OK  %s  (%s)" % (ICO_PATH, ", ".join("%dx%d" % (s, s) for s in ICO_SIZES)))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print("[logo] ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)
