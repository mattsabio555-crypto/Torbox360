# -*- coding: utf-8 -*-
"""Torbox360 v6.0 - Fondos personalizados (estáticos y animados).

* Estáticos (.png .jpg .jpeg .webp): se decodifican en un hilo, se escalan con
  pygame.transform.smoothscale en modo "cover" centrado y se cachean ya
  oscurecidos; el dibujo por fotograma es un único blit.
* Animados (.gif .mp4): un hilo decodifica, recorta (cover), reduce a como
  máximo 1280 px de ancho, aplica el velo y entrega bytes RGB. El hilo
  principal solo convierte y hace blit: nunca decodifica ni se bloquea.
  - .gif  -> Pillow (siempre disponible en el .exe: --collect-all PIL).
  - .mp4  -> OpenCV (cv2), OPCIONAL. Sin cv2 se avisa y no se cambia el fondo.
* El módulo no importa torbox360.py ni torbox_emulators.py. Para el selector
  de archivos reutiliza el explorador de EmulatorManager (mando/teclado/mouse).
* cv2 se importa de forma dinámica (importlib) para que PyInstaller no lo
  empaquete salvo que Compilar_Torbox360.sh lo pida (--collect-all cv2).
"""

from __future__ import annotations

import importlib
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import pygame

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MOTION_EXTENSIONS = {".gif", ".mp4"}
WALLPAPER_EXTENSIONS = IMAGE_EXTENSIONS | MOTION_EXTENSIONS

DIM_MIN, DIM_MAX, DIM_STEP, DIM_DEFAULT = 0, 85, 5, 45
MAX_PATH_LEN = 1024
STATIC_MAX_SIDE = 3840      # las imágenes enormes se reducen al decodificar
MOTION_MAX_W = 1280         # ancho interno máximo de los fondos animados
MOTION_MIN_FPS, MOTION_MAX_FPS = 10.0, 60.0
IDLE_AFTER = 1.0            # s sin dibujar (juego en curso) -> el hilo descansa

ACTIVE: Optional["WallpaperManager"] = None   # lo asigna torbox360.py


# -----------------------------------------------------------------------------
# AJUSTES (torbox_settings.json).
# -----------------------------------------------------------------------------
def clamp_dim(value) -> int:
    try:
        number = int(round(float(value) / DIM_STEP)) * DIM_STEP
    except (TypeError, ValueError):
        return DIM_DEFAULT
    return max(DIM_MIN, min(DIM_MAX, number))


def sanitize_settings(raw: dict, data: dict) -> None:
    """Copia a `data` las claves de fondo ya validadas (se llama en load_settings)."""
    path = raw.get("custom_wallpaper", "")
    valid = (
        isinstance(path, str) and 0 < len(path) <= MAX_PATH_LEN
        and Path(path).suffix.lower() in WALLPAPER_EXTENSIONS
    )
    data["custom_wallpaper"] = path if valid else ""
    data["wallpaper_dim"] = clamp_dim(raw.get("wallpaper_dim", DIM_DEFAULT))


def _to_portable(path, base_dir: Path) -> str:
    absolute = Path(os.path.abspath(str(path)))
    try:
        return absolute.relative_to(Path(os.path.abspath(str(base_dir)))).as_posix()
    except ValueError:
        return str(absolute)


def _from_portable(stored: str, base_dir: Path) -> Optional[Path]:
    if not stored:
        return None
    path = Path(stored)
    return path if path.is_absolute() else Path(base_dir) / path


# -----------------------------------------------------------------------------
# UTILIDADES DE IMAGEN.
# -----------------------------------------------------------------------------
def _optional(name: str):
    try:
        return importlib.import_module(name)
    except Exception:
        return None


def cover_rect(src_w: int, src_h: int, dst_w: int, dst_h: int):
    """Recorte centrado del origen con la proporción del destino (modo cover)."""
    src_w, src_h = max(1, src_w), max(1, src_h)
    dst_ratio = max(1, dst_w) / max(1, dst_h)
    if src_w / src_h > dst_ratio:
        crop_w, crop_h = max(1, min(src_w, round(src_h * dst_ratio))), src_h
    else:
        crop_w, crop_h = src_w, max(1, min(src_h, round(src_w / dst_ratio)))
    return (src_w - crop_w) // 2, (src_h - crop_h) // 2, crop_w, crop_h


def _from_rgb_bytes(raw: bytes, size) -> pygame.Surface:
    builder = getattr(pygame.image, "frombytes", None) or pygame.image.fromstring
    return builder(raw, size, "RGB")


def decode_static(path: Path) -> pygame.Surface:
    """Decodifica a una Surface sin alfa (24/32 bits), apta para smoothscale."""
    image_module = _optional("PIL.Image")
    if image_module is not None:
        try:
            with image_module.open(str(path)) as image:
                ops = _optional("PIL.ImageOps")
                if ops is not None:
                    try:
                        image = ops.exif_transpose(image)
                    except Exception:
                        pass
                image = image.convert("RGB")
                if max(image.size) > STATIC_MAX_SIDE:
                    image.thumbnail((STATIC_MAX_SIDE, STATIC_MAX_SIDE))
                return _from_rgb_bytes(image.tobytes(), image.size)
        except Exception:
            pass
    loaded = pygame.image.load(str(path))
    flat = pygame.Surface(loaded.get_size(), 0, 32)
    flat.blit(loaded, (0, 0))
    return flat


def cover_scale(source: pygame.Surface, size) -> pygame.Surface:
    """Recorta al aspecto de `size` (centrado) y escala con smoothscale."""
    x, y, w, h = cover_rect(*source.get_size(), *size)
    return pygame.transform.smoothscale(source.subsurface(pygame.Rect(x, y, w, h)), size)


def apply_dim(surface: pygame.Surface, dim: int) -> pygame.Surface:
    if dim <= 0:
        return surface
    shaded = surface.copy()
    level = max(0, min(255, int(255 * (1.0 - dim / 100.0))))
    shaded.fill((level, level, level), special_flags=pygame.BLEND_RGB_MULT)
    return shaded


def motion_size(target) -> tuple:
    """Tamaño interno del fondo animado (par, ancho <= MOTION_MAX_W)."""
    width, height = max(2, target[0]), max(2, target[1])
    if width > MOTION_MAX_W:
        height = max(2, round(height * MOTION_MAX_W / width))
        width = MOTION_MAX_W
    return width - width % 2, height - height % 2


# -----------------------------------------------------------------------------
# GESTOR.
# -----------------------------------------------------------------------------
class WallpaperManager:
    def __init__(self, settings: dict, base_dir: Path, save: Callable,
                 notify: Optional[Callable] = None):
        self.settings = settings
        self.base_dir = Path(base_dir)
        self._save = save
        self._notify = notify or (lambda title, lines: None)
        self.kind: Optional[str] = None          # None | "image" | "motion"
        self.path: Optional[Path] = None
        self._lock = threading.Lock()
        self._gen = 0
        self._stop = threading.Event()
        self._error = ""
        self._src: Optional[pygame.Surface] = None
        self._pending_base = None
        self._base: Optional[pygame.Surface] = None
        self._dimmed: Optional[pygame.Surface] = None
        self._frame = None                       # (bytes, w, h)
        self._frame_ver = 0
        self._shown_ver = 0
        self._disp: Optional[pygame.Surface] = None
        self._last_draw = time.monotonic()
        self._animate = True
        self._refresh = False
        surface = pygame.display.get_surface() if pygame.display.get_init() else None
        self._target = surface.get_size() if surface is not None else (1280, 720)
        self._startup_note = ""
        self._restore()

    # ---- ajustes ---------------------------------------------------------------
    @property
    def dim(self) -> int:
        return clamp_dim(self.settings.get("wallpaper_dim", DIM_DEFAULT))

    def label(self) -> str:
        stored = self.settings.get("custom_wallpaper", "")
        if not stored:
            return "Fondo del tema"
        name = Path(stored).name
        name = name if len(name) <= 24 else name[:21] + "..."
        if self.kind is None:
            return name + (" (no disponible)" if self._startup_note else "")
        return name

    def active(self) -> bool:
        return self.kind is not None

    # ---- disponibilidad ----------------------------------------------------------
    @staticmethod
    def check(ext: str):
        """(True, None) o (False, (título, líneas)) según los decodificadores."""
        if ext == ".mp4" and _optional("cv2") is None:
            return False, ("MP4 no disponible", [
                "Esta versión de Torbox360 se compiló sin OpenCV (cv2).",
                "Usá un .gif o una imagen, o instalá python-opencv",
                "y volvé a ejecutar Compilar_Torbox360.sh.",
            ])
        if ext == ".gif" and _optional("PIL.Image") is None:
            return False, ("GIF no disponible", ["Falta la librería Pillow (PIL)."])
        return True, None

    # ---- API pública --------------------------------------------------------------
    def set_wallpaper(self, path_str: str):
        """Elige un fondo. Devuelve (ok, aviso|None); si falla no cambia el actual."""
        path = Path(path_str)
        if not path.is_file():
            return False, ("Archivo no encontrado", [str(path)])
        ext = path.suffix.lower()
        if ext not in WALLPAPER_EXTENSIONS:
            return False, ("Formato no compatible", [
                "Usá .png, .jpg, .jpeg, .webp, .gif o .mp4."])
        ok, note = self.check(ext)
        if not ok:
            return False, note
        self.settings["custom_wallpaper"] = _to_portable(path, self.base_dir)
        self._startup_note = ""
        self._start(path, ext)
        self._save()
        return True, None

    def clear(self) -> None:
        """Quitar fondo: vuelve al fondo topográfico del tema."""
        self._shutdown()
        self.kind, self.path = None, None
        self._startup_note = ""
        self.settings["custom_wallpaper"] = ""
        self._save()

    def change_dim(self, direction: int, wrap: bool = False) -> None:
        value = self.dim + direction * DIM_STEP
        if wrap:
            value = DIM_MIN if value > DIM_MAX else DIM_MAX if value < DIM_MIN else value
        self.settings["wallpaper_dim"] = max(DIM_MIN, min(DIM_MAX, value))
        if self.kind == "image":
            self._rebuild_dimmed()
        self._refresh = True
        self._save()

    def open_picker(self, emulators) -> None:
        """Abre el explorador de torbox_emulators (modo "wallpaper")."""
        start = None
        if self.path is not None and self.path.parent.is_dir():
            start = self.path.parent
        else:
            pictures = Path.home() / "Pictures"
            start = pictures if pictures.is_dir() else None
        browser = {"type": "browse", "mode": "wallpaper", "field": "wallpaper",
                   "target": {"callback": self._on_pick}}
        emulators._push(browser)
        emulators._browse_to(browser, start)

    def close(self) -> None:
        self._shutdown()

    # ---- arranque -------------------------------------------------------------------
    def _restore(self) -> None:
        stored = self.settings.get("custom_wallpaper", "")
        path = _from_portable(stored, self.base_dir)
        if path is None:
            return
        ext = path.suffix.lower()
        if not path.is_file():
            self._startup_note = "missing"
            return
        ok, _note = self.check(ext)
        if not ok:
            self._startup_note = "unavailable"   # se conserva el ajuste
            return
        self._start(path, ext)

    def _on_pick(self, path_str: str) -> None:
        ok, note = self.set_wallpaper(path_str)
        if note:
            self._notify(*note)

    # ---- hilos ------------------------------------------------------------------------
    def _shutdown(self) -> None:
        self._stop.set()
        with self._lock:
            self._gen += 1

    def _start(self, path: Path, ext: str) -> None:
        self._shutdown()
        with self._lock:
            self._gen += 1
            gen = self._gen
            self._error = ""
            self._src = self._pending_base = self._base = self._dimmed = None
            self._frame, self._frame_ver, self._shown_ver, self._disp = None, 0, 0, None
        self.path = path
        self._last_draw = time.monotonic()
        self._refresh = True
        self._stop = threading.Event()
        if ext in IMAGE_EXTENSIONS:
            self.kind = "image"
            worker, args = self._load_static, (gen, path, self._target)
        else:
            self.kind = "motion"
            worker = self._run_gif if ext == ".gif" else self._run_video
            args = (gen, self._stop, path)
        threading.Thread(target=worker, args=args, daemon=True,
                         name="torbox-wallpaper").start()

    def _fail(self, gen: int, message: str) -> None:
        with self._lock:
            if gen == self._gen:
                self._error = message

    def _load_static(self, gen: int, path: Path, size) -> None:
        try:
            source = decode_static(path)
            base = cover_scale(source, size)
        except Exception as exc:
            self._fail(gen, f"No se pudo abrir la imagen: {exc}")
            return
        with self._lock:
            if gen == self._gen:
                self._src = source
                self._pending_base = (base, size)

    def _publish(self, gen: int, raw: bytes, width: int, height: int) -> None:
        with self._lock:
            if gen == self._gen:
                self._frame = (raw, width, height)
                self._frame_ver += 1
        self._refresh = False

    def _idle(self) -> bool:
        if self._refresh:
            return False
        if time.monotonic() - self._last_draw > IDLE_AFTER:
            return True
        return (not self._animate) and self._shown_ver > 0

    def _alive(self, gen: int, stop: threading.Event) -> bool:
        return not stop.is_set() and gen == self._gen

    def _run_video(self, gen: int, stop: threading.Event, path: Path) -> None:
        cv2 = _optional("cv2")
        if cv2 is None:
            self._fail(gen, "OpenCV (cv2) no está disponible.")
            return
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            self._fail(gen, "No se pudo abrir el video (¿códec no compatible?).")
            return
        fps = capture.get(cv2.CAP_PROP_FPS)
        fps = fps if fps and fps >= 1.0 else 30.0
        period = 1.0 / max(MOTION_MIN_FPS, min(MOTION_MAX_FPS, fps))
        next_time = time.monotonic()
        failures = 0
        try:
            while self._alive(gen, stop):
                if self._idle():
                    stop.wait(0.05)
                    next_time = time.monotonic()
                    continue
                ok, frame = capture.read()
                if not ok:
                    failures += 1
                    if failures >= 4:
                        self._fail(gen, "El video no se puede reproducir.")
                        return
                    capture.set(cv2.CAP_PROP_POS_FRAMES, 0)   # bucle
                    continue
                failures = 0
                width, height = motion_size(self._target)
                x, y, crop_w, crop_h = cover_rect(frame.shape[1], frame.shape[0],
                                                  width, height)
                frame = frame[y:y + crop_h, x:x + crop_w]
                frame = cv2.resize(
                    frame, (width, height),
                    interpolation=cv2.INTER_AREA if crop_w > width else cv2.INTER_LINEAR)
                dim = self.dim
                if dim:
                    frame = cv2.convertScaleAbs(frame, alpha=1.0 - dim / 100.0)
                frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                self._publish(gen, frame.tobytes(), width, height)
                next_time += period
                delay = next_time - time.monotonic()
                if delay > 0:
                    stop.wait(delay)
                elif delay < -0.25:
                    next_time = time.monotonic()
        except Exception as exc:
            self._fail(gen, f"Error al reproducir el video: {exc}")
        finally:
            capture.release()

    def _run_gif(self, gen: int, stop: threading.Event, path: Path) -> None:
        image_module = _optional("PIL.Image")
        if image_module is None:
            self._fail(gen, "Falta la librería Pillow (PIL).")
            return
        resample = getattr(image_module, "Resampling", image_module).BILINEAR
        try:
            animation = image_module.open(str(path))
        except Exception as exc:
            self._fail(gen, f"No se pudo abrir el GIF: {exc}")
            return
        index = 0
        next_time = time.monotonic()
        try:
            while self._alive(gen, stop):
                if self._idle():
                    stop.wait(0.05)
                    next_time = time.monotonic()
                    continue
                try:
                    animation.seek(index)
                except EOFError:
                    index = 0
                    animation.seek(0)
                millis = animation.info.get("duration", 100) or 100
                period = (100 if millis <= 10 else millis) / 1000.0
                rgb = animation.convert("RGB")
                width, height = motion_size(self._target)
                x, y, crop_w, crop_h = cover_rect(rgb.width, rgb.height, width, height)
                rgb = rgb.crop((x, y, x + crop_w, y + crop_h)).resize(
                    (width, height), resample)
                dim = self.dim
                if dim:
                    factor = 1.0 - dim / 100.0
                    rgb = rgb.point([int(i * factor) for i in range(256)] * 3)
                self._publish(gen, rgb.tobytes(), width, height)
                index += 1
                next_time += period
                delay = next_time - time.monotonic()
                if delay > 0:
                    stop.wait(delay)
                elif delay < -0.25:
                    next_time = time.monotonic()
        except Exception as exc:
            self._fail(gen, f"Error al reproducir el GIF: {exc}")
        finally:
            try:
                animation.close()
            except Exception:
                pass

    # ---- dibujo (hilo principal) -----------------------------------------------------
    def _rebuild_dimmed(self) -> None:
        if self._base is not None:
            self._dimmed = apply_dim(self._base, self.dim).convert()

    def _report_error(self) -> None:
        with self._lock:
            message, self._error = self._error, ""
        if not message:
            return
        self._shutdown()
        self.kind, self.path = None, None
        self.settings["custom_wallpaper"] = ""
        self._save()
        self._notify("Fondo no disponible", [message, "Se vuelve al fondo del tema."])

    def draw(self, surface: pygame.Surface, scale: float = 1.0,
             animate: bool = True) -> bool:
        """Dibuja el fondo. False = no hay fondo listo: usar el del tema."""
        self._report_error()
        if self.kind is None:
            return False
        size = surface.get_size()
        self._target = size
        self._last_draw = time.monotonic()
        self._animate = animate
        return self._draw_static(surface, size) if self.kind == "image" \
            else self._draw_motion(surface, size)

    def _draw_static(self, surface, size) -> bool:
        with self._lock:
            pending, self._pending_base = self._pending_base, None
        if pending is not None:
            base, base_size = pending
            if base_size != size and self._src is not None:
                base = cover_scale(self._src, size)
            self._base = base.convert()
            self._rebuild_dimmed()
        if self._base is None or self._dimmed is None:
            return False
        if self._base.get_size() != size and self._src is not None:   # cambio de ventana
            self._base = cover_scale(self._src, size).convert()
            self._rebuild_dimmed()
        surface.blit(self._dimmed, (0, 0))
        return True

    def _draw_motion(self, surface, size) -> bool:
        with self._lock:
            frame, version = self._frame, self._frame_ver
        if frame is not None and version != self._shown_ver:
            raw, width, height = frame
            image = pygame.image.frombuffer(raw, (width, height), "RGB")
            if (width, height) != size:
                image = pygame.transform.scale(image, size)
            self._disp = image.convert()
            self._shown_ver = version
        if self._disp is None:
            return False
        surface.blit(self._disp, (0, 0))
        return True


# -----------------------------------------------------------------------------
# CONTRASTE DEL ÍCONO DEL VISOR VR EN EL TEMA "Spider Red".
# -----------------------------------------------------------------------------
_ICON_CACHE: dict = {}
DARK_LUMINANCE = 150


def fix_vr_icon(icon, icon_key, theme: str, keys) -> Optional[pygame.Surface]:
    """En spider_red pasa a blanco los píxeles oscuros/rojizos del ícono `keys`.

    Conserva el alfa (formas y huecos) y cachea el resultado por tamaño.
    """
    if icon is None or theme != "spider_red" or icon_key not in keys:
        return icon
    cache_key = (icon_key, icon.get_size(), theme)
    cached = _ICON_CACHE.get(cache_key)
    if cached is not None:
        return cached
    result = icon.copy()
    if not (result.get_flags() & pygame.SRCALPHA):
        result = result.convert_alpha()
    for y in range(result.get_height()):
        for x in range(result.get_width()):
            r, g, b, a = result.get_at((x, y))
            if a >= 16 and (r * 299 + g * 587 + b * 114) // 1000 < DARK_LUMINANCE:
                result.set_at((x, y), (255, 255, 255, a))
    if len(_ICON_CACHE) > 32:
        _ICON_CACHE.clear()
    _ICON_CACHE[cache_key] = result
    return result
