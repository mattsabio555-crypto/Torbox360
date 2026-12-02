# -*- coding: utf-8 -*-
"""Torbox360 v5.8 - Emuladores personalizados.

Tarjeta "+", asistente de configuración, explorador navegable con mando,
lista de juegos por emulador, extracción del ícono del .exe y catálogo de
descargas oficiales.

El módulo no importa torbox360.py: todo lo que necesita del launcher llega
a través de un objeto Host. No usa tkinter ni librerías externas.
"""

from __future__ import annotations

import ctypes
import math
import os
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pygame

KIND_EMULATOR = "custom_emulator"
KIND_ADD = "add_emulator"
ADD_KEY = "add_emulator"
KEY_PREFIX = "emu_"
GROUP = "custom_emulator"

MAX_EMULATORS = 60
MAX_NAME = 40
MAX_FILES = 3000
MAX_DEPTH = 4
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# Botones XInput tal como los entrega SDL2 / Pygame.
BTN_A, BTN_B, BTN_X, BTN_Y, BTN_LB, BTN_RB, BTN_BACK, BTN_START = range(8)

INPUT_EVENTS = (
    pygame.KEYDOWN, pygame.JOYHATMOTION, pygame.JOYBUTTONDOWN,
    pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL,
)

# -----------------------------------------------------------------------------
# TIPOS DE EMULADOR: detección, extensiones y argumentos.
# "rom" es la plantilla que se agrega SOLO al abrir un juego.
# -----------------------------------------------------------------------------
NO_ARGS = ("Sin argumentos", [])

EMULATOR_TYPES = {
    "dolphin": {
        "name": "Dolphin", "match": ("dolphin",),
        "ext": {".rvz", ".iso", ".gcm", ".gcz", ".ciso", ".wbfs", ".wia", ".wad", ".dol", ".elf"},
        "presets": [NO_ARGS, ("Pantalla completa", ["-C", "Dolphin.Display.Fullscreen=True"])],
        "rom": ["-b", "-e", "{rom}"],
    },
    "cemu": {
        "name": "Cemu", "match": ("cemu",),
        "ext": {".wua", ".wud", ".wux", ".rpx"},
        "presets": [NO_ARGS, ("Pantalla completa (-f)", ["-f"])],
        "rom": ["-g", "{rom}"],
    },
    "duckstation": {
        "name": "DuckStation", "match": ("duckstation",),
        "ext": {".cue", ".chd", ".bin", ".iso", ".img", ".pbp", ".m3u"},
        "presets": [
            NO_ARGS, ("Pantalla completa (-fullscreen)", ["-fullscreen"]),
            ("Big Picture para mando", ["-bigpicture", "-fullscreen"]),
        ],
        "rom": ["-batch", "--", "{rom}"],
    },
    "pcsx2": {
        "name": "PCSX2", "match": ("pcsx2",),
        "ext": {".iso", ".chd", ".cso", ".zso", ".gz", ".bin", ".mdf"},
        "presets": [
            NO_ARGS, ("Pantalla completa (-fullscreen)", ["-fullscreen"]),
            ("Big Picture para mando", ["-bigpicture", "-fullscreen"]),
        ],
        "rom": ["-batch", "--", "{rom}"],
    },
    "ppsspp": {
        "name": "PPSSPP", "match": ("ppsspp",),
        "ext": {".iso", ".cso", ".chd", ".pbp"},
        "presets": [
            NO_ARGS, ("Pantalla completa (--fullscreen)", ["--fullscreen"]),
            ("Completa y cerrar al salir", ["--fullscreen", "--pause-menu-exit"]),
        ],
        "rom": ["{rom}"],
    },
    "retroarch": {
        "name": "RetroArch", "match": ("retroarch",),
        "ext": {
            ".zip", ".7z", ".cue", ".chd", ".iso", ".bin", ".m3u", ".pbp",
            ".nes", ".sfc", ".smc", ".gb", ".gbc", ".gba", ".nds", ".n64",
            ".z64", ".v64", ".md", ".gen", ".smd", ".sms", ".gg", ".pce",
        },
        "presets": [NO_ARGS, ("Pantalla completa (-f)", ["-f"])],
        "rom": ["-L", "{core}", "{rom}"],
    },
    "ryujinx": {
        "name": "Ryujinx", "match": ("ryujinx",),
        "ext": {".nsp", ".xci", ".nca", ".nro"},
        "presets": [NO_ARGS, ("Pantalla completa (--fullscreen)", ["--fullscreen"])],
        "rom": ["{rom}"],
    },
    "generic": {
        "name": "", "match": (),
        "ext": {
            ".iso", ".chd", ".cso", ".rvz", ".nsp", ".xci", ".wua", ".wud",
            ".wux", ".rpx", ".gcm", ".gcz", ".wbfs", ".cue", ".bin", ".pbp",
            ".m3u", ".zip", ".7z", ".nes", ".sfc", ".smc", ".gba", ".nds",
            ".z64", ".n64", ".xex", ".zar",
        },
        "presets": [
            NO_ARGS, ("-fullscreen", ["-fullscreen"]),
            ("--fullscreen", ["--fullscreen"]), ("-f", ["-f"]),
        ],
        "rom": ["{rom}"],
    },
}

# Solo sitios oficiales de cada proyecto. Ryujinx no figura: el proyecto
# original cerró en 2024 y no tiene una web de descarga oficial.
CATALOG = [
    ("Dolphin", "GameCube / Wii", "https://dolphin-emu.org/download/"),
    ("PCSX2", "PlayStation 2", "https://pcsx2.net/downloads/"),
    ("PPSSPP", "PSP", "https://www.ppsspp.org/download/"),
    ("DuckStation", "PlayStation", "https://github.com/stenzek/duckstation/releases"),
    ("Cemu", "Wii U", "https://github.com/cemu-project/Cemu/releases"),
    ("RetroArch", "Multisistema", "https://www.retroarch.com/?page=platforms"),
]

_ACTIVE: Optional["EmulatorManager"] = None


# -----------------------------------------------------------------------------
# DATOS Y RUTAS.
# -----------------------------------------------------------------------------
def detect_type(exe) -> str:
    stem = Path(str(exe).replace("\\", "/")).stem.casefold()
    for key, info in EMULATOR_TYPES.items():
        if any(token in stem for token in info["match"]):
            return key
    return "generic"


def suggest_name(exe) -> str:
    """'duckstation-qt-x64-ReleaseLTCG.exe' -> 'DuckStation'."""
    kind = detect_type(exe)
    if kind != "generic":
        return EMULATOR_TYPES[kind]["name"]
    stem = Path(str(exe).replace("\\", "/")).stem
    noise = {"x64", "x86", "win64", "win32", "qt", "sdl", "release", "releaseltcg",
             "avx2", "windows", "portable", "gui"}
    words = [w for w in stem.replace("_", " ").replace("-", " ").split()
             if w.casefold() not in noise]
    name = " ".join(words) or stem
    if name.islower():
        name = name.title()
    return name[:MAX_NAME]


def to_portable(path, base_dir: Path) -> str:
    """Ruta relativa si está dentro de la carpeta de Torbox360; si no, absoluta."""
    if not path:
        return ""
    absolute = Path(os.path.abspath(str(path)))
    try:
        return absolute.relative_to(Path(os.path.abspath(str(base_dir)))).as_posix()
    except ValueError:
        return str(absolute)


def from_portable(stored: str, base_dir: Path) -> Optional[Path]:
    if not stored:
        return None
    path = Path(stored)
    return path if path.is_absolute() else base_dir / path


def sanitize_emulators(raw) -> list:
    """Valida la lista del JSON; una entrada dañada se descarta sin romper nada."""
    result, seen = [], set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue

        def text(key):
            value = entry.get(key, "")
            return value.strip() if isinstance(value, str) else ""

        name, exe = text("name")[:MAX_NAME], text("exe")
        if not name or not exe:
            continue
        ident = text("id").casefold()
        if not ident.isalnum() or ident in seen:
            ident = uuid.uuid4().hex[:10]
        seen.add(ident)
        kind = text("type")
        args = entry.get("args", [])
        result.append({
            "id": ident, "name": name, "exe": exe,
            "type": kind if kind in EMULATOR_TYPES else detect_type(exe),
            "roms": text("roms"),
            "args": [a for a in args if isinstance(a, str) and a] if isinstance(args, list) else [],
            "core": text("core"), "cover": text("cover"), "icon": text("icon"),
        })
        if len(result) >= MAX_EMULATORS:
            break
    return result


def build_command(record: dict, base_dir: Path, rom: Optional[Path] = None) -> list:
    exe = from_portable(record["exe"], base_dir)
    command = [str(exe)] + list(record.get("args", []))
    if rom is not None:
        core = from_portable(record.get("core", ""), base_dir)
        for part in EMULATOR_TYPES[record["type"]]["rom"]:
            if part == "{rom}":
                command.append(str(rom))
            elif part == "{core}":
                command.append(str(core))
            else:
                command.append(part)
    return command


def list_roms(folder: Path, kind: str) -> list:
    """Juegos compatibles dentro de la carpeta (recursivo y con límites)."""
    extensions = EMULATOR_TYPES[kind]["ext"]
    found = []
    root_depth = len(folder.parts)
    for current, dirs, files in os.walk(folder, onerror=lambda _e: None):
        if len(Path(current).parts) - root_depth >= MAX_DEPTH:
            dirs[:] = []
        dirs[:] = sorted((d for d in dirs if d.casefold() not in
                          {"cache", "shadercache", "logs", "temp"}), key=str.casefold)
        lower = {name.casefold() for name in files}
        has_cue = any(name.endswith(".cue") for name in lower)
        for name in files:
            suffix = os.path.splitext(name)[1].casefold()
            # Un disco .cue/.bin se muestra una sola vez (por el .cue).
            if suffix in extensions and not (suffix == ".bin" and has_cue):
                found.append(Path(current) / name)
        if len(found) >= MAX_FILES:
            break
    found.sort(key=lambda p: (p.stem.casefold(), str(p).casefold()))
    return found[:MAX_FILES]


# -----------------------------------------------------------------------------
# INTEGRACIÓN CON EL LANZADOR.
# -----------------------------------------------------------------------------
def preflight(item):
    """(título, líneas) si falta algo para abrir el emulador; si no, None."""
    manager = _ACTIVE
    record = manager.record_for(item) if manager else None
    if record is None:
        return ("Emulador no encontrado", ["La configuración ya no existe."])
    exe = from_portable(record["exe"], manager.host.base_dir)
    if not exe.is_file():
        return ("No se encontró el emulador", [str(exe), "Editalo con X y elegí el .exe de nuevo."])
    if item.target is not None:
        if not item.target.exists():
            return ("No se encontró el juego", [str(item.target)])
        if record["type"] == "retroarch":
            core = from_portable(record.get("core", ""), manager.host.base_dir)
            if core is None or not core.is_file():
                return ("Falta el núcleo de RetroArch", [
                    "Para abrir un juego, RetroArch necesita un núcleo (.dll).",
                    "Editá el emulador con X y elegí uno de la carpeta cores.",
                ])
    return None


def make_launch_factory(item, popen: Callable):
    manager = _ACTIVE
    record = manager.record_for(item) if manager else None
    if record is None:
        raise RuntimeError("La configuración del emulador ya no existe")
    record = dict(record)
    base = manager.host.base_dir
    rom = item.target

    def launch_custom():
        command = build_command(record, base, rom)
        return popen(command, cwd=Path(command[0]).parent)

    return launch_custom


# -----------------------------------------------------------------------------
# WINDOWS: ícono del .exe y diálogos nativos mediante ctypes.
# -----------------------------------------------------------------------------
def extract_exe_icon(exe: Path, size: int = 256) -> Optional[pygame.Surface]:
    """Ícono principal del ejecutable como superficie RGBA, o None."""
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD),
            ]

        user32 = ctypes.WinDLL("user32")
        gdi32 = ctypes.WinDLL("gdi32")
        user32.PrivateExtractIconsW.argtypes = [
            wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.UINT),
            wintypes.UINT, wintypes.UINT]
        user32.PrivateExtractIconsW.restype = wintypes.UINT
        user32.DrawIconEx.argtypes = [
            wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HANDLE, ctypes.c_int,
            ctypes.c_int, wintypes.UINT, wintypes.HANDLE, wintypes.UINT]
        user32.DestroyIcon.argtypes = [wintypes.HANDLE]
        gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        gdi32.CreateCompatibleDC.restype = wintypes.HDC
        gdi32.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
        gdi32.CreateDIBSection.restype = wintypes.HANDLE
        gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HANDLE]
        gdi32.SelectObject.restype = wintypes.HANDLE
        gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
        gdi32.DeleteDC.argtypes = [wintypes.HDC]

        icon = wintypes.HANDLE()
        icon_id = wintypes.UINT()
        count = user32.PrivateExtractIconsW(
            str(exe), 0, size, size, ctypes.byref(icon), ctypes.byref(icon_id), 1, 0)
        if count in (0, 0xFFFFFFFF) or not icon.value:
            return None
        dc = bitmap = previous = None
        try:
            header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), size, -size, 1, 32)
            bits = ctypes.c_void_p()
            dc = gdi32.CreateCompatibleDC(None)
            bitmap = gdi32.CreateDIBSection(
                dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
            if not dc or not bitmap or not bits.value:
                return None
            previous = gdi32.SelectObject(dc, bitmap)
            length = size * size * 4

            def render(flags):
                ctypes.memset(bits, 0, length)
                user32.DrawIconEx(dc, 0, 0, icon, size, size, 0, None, flags)
                gdi32.GdiFlush()
                return bytearray(ctypes.string_at(bits, length))

            pixels = render(0x0003)  # DI_NORMAL
            if not any(pixels[3::4]):
                # Íconos antiguos sin canal alfa: la máscara negra es opaca.
                mask = render(0x0001)  # DI_MASK
                pixels[3::4] = bytes(0 if value else 255 for value in mask[0::4])
            pixels[0::4], pixels[2::4] = pixels[2::4], pixels[0::4]  # BGRA -> RGBA
            return pygame.image.frombuffer(bytes(pixels), (size, size), "RGBA").copy()
        finally:
            if previous:
                gdi32.SelectObject(dc, previous)
            if bitmap:
                gdi32.DeleteObject(bitmap)
            if dc:
                gdi32.DeleteDC(dc)
            user32.DestroyIcon(icon)
    except Exception:
        return None


def native_file_dialog(mode: str, initial: Path, hwnd=None) -> Optional[str]:
    """Diálogo clásico de Windows. Devuelve la ruta, "" si se canceló, None si no existe."""
    if os.name != "nt":
        return None
    try:
        from ctypes import wintypes
        if mode == "dir":
            return _native_folder_dialog(hwnd)

        class OPENFILENAMEW(ctypes.Structure):
            _fields_ = [
                ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND),
                ("hInstance", wintypes.HINSTANCE), ("lpstrFilter", ctypes.c_void_p),
                ("lpstrCustomFilter", ctypes.c_void_p), ("nMaxCustFilter", wintypes.DWORD),
                ("nFilterIndex", wintypes.DWORD), ("lpstrFile", ctypes.c_void_p),
                ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", ctypes.c_void_p),
                ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD),
                ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD),
                ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM),
                ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR),
                ("pvReserved", ctypes.c_void_p), ("dwReserved", wintypes.DWORD),
                ("FlagsEx", wintypes.DWORD),
            ]

        filters = {
            "exe": "Ejecutables (*.exe)\0*.exe\0",
            "image": "Imágenes\0*.png;*.jpg;*.jpeg;*.webp;*.bmp\0",
            "wallpaper": "Fondos (imágenes, GIF, MP4)\0*.png;*.jpg;*.jpeg;*.webp;*.gif;*.mp4\0",  # [v6.0-wallpapers]
            "core": "Núcleos de RetroArch (*.dll)\0*.dll\0",
        }
        filter_buffer = ctypes.create_unicode_buffer(filters[mode] + "\0")
        file_buffer = ctypes.create_unicode_buffer(32768)
        dialog = OPENFILENAMEW()
        dialog.lStructSize = ctypes.sizeof(dialog)
        dialog.hwndOwner = hwnd
        dialog.lpstrFilter = ctypes.addressof(filter_buffer)
        dialog.lpstrFile = ctypes.addressof(file_buffer)
        dialog.nMaxFile = len(file_buffer)
        dialog.lpstrInitialDir = str(initial)
        dialog.lpstrTitle = "Torbox360"
        # EXPLORER | FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR
        dialog.Flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008
        comdlg32 = ctypes.WinDLL("comdlg32")
        comdlg32.GetOpenFileNameW.argtypes = [ctypes.c_void_p]
        comdlg32.GetOpenFileNameW.restype = wintypes.BOOL
        return file_buffer.value if comdlg32.GetOpenFileNameW(ctypes.byref(dialog)) else ""
    except Exception:
        return None


def _native_folder_dialog(hwnd) -> str:
    from ctypes import wintypes

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [
            ("hwndOwner", wintypes.HWND), ("pidlRoot", ctypes.c_void_p),
            ("pszDisplayName", ctypes.c_void_p), ("lpszTitle", wintypes.LPCWSTR),
            ("ulFlags", wintypes.UINT), ("lpfn", ctypes.c_void_p),
            ("lParam", wintypes.LPARAM), ("iImage", ctypes.c_int),
        ]

    shell32 = ctypes.WinDLL("shell32")
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHBrowseForFolderW.argtypes = [ctypes.c_void_p]
    shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.OleInitialize.argtypes = [ctypes.c_void_p]
    initialized = ole32.OleInitialize(None) in (0, 1)
    try:
        name = ctypes.create_unicode_buffer(32768)
        info = BROWSEINFOW()
        info.hwndOwner = hwnd
        info.pszDisplayName = ctypes.addressof(name)
        info.lpszTitle = "Elegí una carpeta"
        info.ulFlags = 0x0001 | 0x0040  # solo carpetas | diálogo moderno
        pidl = shell32.SHBrowseForFolderW(ctypes.byref(info))
        if not pidl:
            return ""
        path = ctypes.create_unicode_buffer(32768)
        ok = shell32.SHGetPathFromIDListW(pidl, path)
        ole32.CoTaskMemFree(pidl)
        return path.value if ok else ""
    finally:
        if initialized:
            ole32.OleUninitialize()


def windows_drives() -> list:
    if os.name != "nt":
        return [Path("/")]
    try:
        bits = ctypes.windll.kernel32.GetLogicalDrives()
        return [Path(f"{chr(65 + i)}:\\") for i in range(26) if bits & (1 << i)]
    except Exception:
        return [Path("C:\\")]


# -----------------------------------------------------------------------------
# ÍCONOS DE LAS TARJETAS (se usan desde get_icon del launcher).
# -----------------------------------------------------------------------------
def card_icon(key: str, size: int, palette: dict) -> Optional[pygame.Surface]:
    return _ACTIVE.card_icon(key, size, palette) if _ACTIVE else None


# -----------------------------------------------------------------------------
# PUENTE CON EL LAUNCHER.
# -----------------------------------------------------------------------------
@dataclass
class Host:
    base_dir: Path
    covers_dir: Path
    games_dir: Path
    emulators_dir: Path
    settings: dict
    menu_item: Callable          # clase MenuItem del launcher
    save: Callable               # () -> bool
    palette: Callable            # () -> dict del tema activo
    font: Callable               # (tamaño, negrita) -> pygame.font.Font
    play: Callable               # ("move" | "confirm" | "back")
    launch: Callable             # (item, etiqueta)
    open_url: Callable           # (etiqueta, url)
    busy: Callable               # () -> bool: hay un lanzamiento en curso
    notify: Callable             # (título, líneas)
    cards_changed: Callable      # (clave a seleccionar | None)
    window_handle: Callable      # () -> HWND | None


class EmulatorManager:
    """Estado y pantallas del sistema de emuladores. Una instancia por sesión."""

    def __init__(self, host: Host):
        global _ACTIVE
        _ACTIVE = self
        self.host = host
        self.stack = []          # pantallas abiertas; la última es la activa
        self.hits = []           # [(rect, acción, dato)] del último fotograma
        self._library = []
        self._icons = {}
        self._images = {}
        self._text = {}
        self._hat = (0, 0)

    # ---- datos ---------------------------------------------------------------
    @property
    def records(self) -> list:
        return self.host.settings.setdefault("custom_emulators", [])

    def _by_key(self, key):
        return next((r for r in self.records if KEY_PREFIX + r["id"] == key), None)

    def record_for(self, item):
        return self._by_key(item.cover_key)

    def _owned_roots(self) -> list:
        """Carpetas de ROMs ubicadas DENTRO de Juegos (no se repiten como juegos sueltos)."""
        roots = []
        games = Path(os.path.abspath(self.host.games_dir))
        for record in self.records:
            folder = from_portable(record["roms"], self.host.base_dir)
            if folder is None:
                continue
            folder = Path(os.path.abspath(folder))
            if folder != games and games in folder.parents:
                roots.append((folder, EMULATOR_TYPES[record["type"]]["ext"]))
        return roots

    def merge_cards(self, items=None) -> list:
        """Orden final: tarjetas fijas, emuladores, '+', juegos."""
        if items is not None:
            self._library = [i for i in items if i.kind not in (KIND_EMULATOR, KIND_ADD)]
        game_kinds = ("xenia_game", "native_game")
        fixed = [i for i in self._library if i.kind not in game_kinds]
        owned = self._owned_roots()
        games = []
        for item in self._library:
            if item.kind not in game_kinds:
                continue
            if item.target is not None:
                target = Path(os.path.abspath(item.target))
                suffix = target.suffix.lower()
                if suffix not in {".exe", ".lnk", ".bat"} and any(
                        root in target.parents and suffix in ext for root, ext in owned):
                    continue
            games.append(item)
        make = self.host.menu_item
        custom = [make(r["name"], KIND_EMULATOR, None, KEY_PREFIX + r["id"]) for r in self.records]
        return fixed + custom + [make("Agregar Emulador", KIND_ADD, None, ADD_KEY)] + games

    def _load_image(self, stored: str) -> Optional[pygame.Surface]:
        path = from_portable(stored, self.host.base_dir)
        if path is None:
            return None
        key = str(path)
        if key not in self._images:
            try:
                image = pygame.image.load(key).convert_alpha()
                if max(image.get_size()) > 1024:
                    factor = 1024 / max(image.get_size())
                    image = pygame.transform.smoothscale(image, (
                        max(1, int(image.get_width() * factor)),
                        max(1, int(image.get_height() * factor))))
                self._images[key] = image
            except (pygame.error, OSError, ValueError):
                self._images[key] = None
        return self._images[key]

    def sync_images(self, cover_images: dict):
        """Publica las portadas personalizadas en la caché de carátulas del launcher."""
        for key in [k for k in cover_images if str(k).startswith(KEY_PREFIX)]:
            del cover_images[key]
        for record in self.records:
            image = self._load_image(record["cover"])
            if image is not None:
                cover_images[KEY_PREFIX + record["id"]] = image

    def card_icon(self, key: str, size: int, palette: dict):
        size = max(8, int(size))
        cache_key = (key, size, palette["accent"], palette["tag_bg"])
        if cache_key in self._icons:
            return self._icons[cache_key]
        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        if key == ADD_KEY:
            big = pygame.Surface((size * 3, size * 3), pygame.SRCALPHA)
            center = size * 3 // 2
            pygame.draw.circle(big, palette["tag_bg"], (center, center), int(size * 1.35))
            arm, thick = int(size * 0.78), max(3, int(size * 0.36))
            for w, h in ((arm * 2, thick), (thick, arm * 2)):
                bar = pygame.Rect(0, 0, w, h)
                bar.center = (center, center)
                pygame.draw.rect(big, palette["accent"], bar, border_radius=thick // 3)
            surface = pygame.transform.smoothscale(big, (size, size))
        else:
            record = self._by_key(key)
            image = self._load_image(record["icon"]) if record else None
            if image is not None:
                surface = pygame.transform.smoothscale(image, (size, size))
            else:
                center = size // 2
                pygame.draw.circle(surface, palette["tag_bg"], (center, center), center)
                letter = (record["name"][:1] if record else "?").upper()
                glyph = self.host.font(max(8, int(size * 0.6)), True).render(
                    letter, True, palette["accent_dark"])
                surface.blit(glyph, glyph.get_rect(center=(center, center)))
        if len(self._icons) >= 96:
            self._icons.clear()
        self._icons[cache_key] = surface
        return surface

    # ---- apertura de pantallas -----------------------------------------------
    def is_open(self) -> bool:
        return bool(self.stack)

    def _push(self, screen: dict):
        screen.setdefault("index", 0)
        screen.setdefault("scroll", 0)
        self.hits = []
        self.stack.append(screen)

    def _pop(self, sound=True):
        if self.stack:
            self.stack.pop()
        self.hits = []
        if sound:
            self.host.play("back")

    def activate(self, item):
        """A / ENTER / clic sobre una tarjeta propia del módulo."""
        if item.kind == KIND_ADD:
            self.open_wizard()
            return
        record = self.record_for(item)
        if record is None:
            return
        folder = from_portable(record["roms"], self.host.base_dir)
        if folder is None:
            self.host.launch(item, record["name"])
            return
        entries = [("Abrir emulador sin juego", None)]
        if folder.is_dir():
            entries += [(p.stem, p) for p in list_roms(folder, record["type"])]
        self._push({"type": "roms", "id": record["id"], "title": record["name"],
                    "folder": folder, "entries": entries,
                    "index": 1 if len(entries) > 1 else 0})

    def open_wizard(self, record: Optional[dict] = None):
        draft = dict(record) if record else {
            "id": "", "name": "", "exe": "", "type": "generic", "roms": "",
            "args": [], "core": "", "cover": "", "icon": "",
        }
        draft["args"] = list(draft["args"])
        self._push({"type": "wizard", "draft": draft, "editing": record is not None,
                    "named": record is not None, "tab": 0, "preview": None,
                    "preview_exe": None})

    def ask_delete(self, record: dict):
        self._push({"type": "delete", "id": record["id"], "title": record["name"], "index": 1})

    def context_menu(self, item):
        record = self.record_for(item)
        if record is not None:
            self._push({"type": "menu", "item": item, "title": record["name"],
                        "entries": ["Abrir", "Editar", "Quitar", "Cancelar"]})

    def dashboard_event(self, event, item) -> bool:
        """X / Y (o teclas E / Supr) sobre la tarjeta seleccionada del carrusel."""
        if item is None or item.kind != KIND_EMULATOR:
            return False
        edit = delete = False
        if event.type == pygame.JOYBUTTONDOWN:
            edit, delete = event.button == BTN_X, event.button == BTN_Y
        elif event.type == pygame.KEYDOWN:
            edit = event.key in (pygame.K_x, pygame.K_e)
            delete = event.key in (pygame.K_y, pygame.K_DELETE)
        record = self.record_for(item)
        if record is None or not (edit or delete):
            return False
        self.host.play("confirm")
        if edit:
            self.open_wizard(record)
        else:
            self.ask_delete(record)
        return True

    # ---- entrada -------------------------------------------------------------
    def handle_event(self, event):
        if not self.stack or self.host.busy():
            return
        screen = self.stack[-1]
        if event.type == pygame.KEYDOWN:
            self._handle_key(screen, event)
        elif event.type == pygame.JOYHATMOTION:
            hx, hy = event.value
            old_x, old_y = self._hat
            self._hat = (hx, hy)
            if hx and not old_x:
                self.navigate(hx, 0)
            if hy and hy != old_y:
                self.navigate(0, -hy)
        elif event.type == pygame.JOYBUTTONDOWN:
            names = {BTN_A: "a", BTN_B: "b", BTN_X: "x", BTN_Y: "y", BTN_LB: "lb",
                     BTN_RB: "rb", BTN_BACK: "cancel", BTN_START: "start"}
            if event.button in names:
                self._action(screen, names[event.button])
        elif event.type == pygame.MOUSEWHEEL:
            self.navigate(0, -event.y)
        elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN):
            self._handle_mouse(screen, event)

    def _handle_key(self, screen, event):
        arrows = {pygame.K_LEFT: (-1, 0), pygame.K_RIGHT: (1, 0),
                  pygame.K_UP: (0, -1), pygame.K_DOWN: (0, 1)}
        if event.key in arrows:
            self.navigate(*arrows[event.key])
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._action(screen, "start" if screen["type"] == "keyboard" else "a")
        elif event.key == pygame.K_ESCAPE:
            self._action(screen, "cancel" if screen["type"] != "menu" else "b")
        elif screen["type"] == "keyboard":
            if event.key == pygame.K_BACKSPACE:
                self._action(screen, "x")
            elif event.unicode and event.unicode.isprintable():
                self._type(screen, event.unicode)
        elif event.key == pygame.K_BACKSPACE:
            self._action(screen, "b")
        elif event.key in (pygame.K_x, pygame.K_DELETE):
            self._action(screen, "x")
        elif event.key in (pygame.K_y, pygame.K_w):
            self._action(screen, "y")
        elif event.key == pygame.K_TAB:
            self._action(screen, "rb")

    def _handle_mouse(self, screen, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._action(screen, "b")  # clic derecho = B
            return
        pos = getattr(event, "pos", None)
        hit = next(((a, d) for r, a, d in self.hits if r.collidepoint(pos)), None) if pos else None
        if hit is None:
            return
        action, data = hit
        click = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if not click and event.type != pygame.MOUSEMOTION:
            return
        if action == "row":
            screen["index"] = data
            if click:
                self._action(screen, "a")
        elif action == "key":
            screen["row"], screen["col"] = data
            if click:
                self._action(screen, "a")
        elif click and action == "tab":
            screen["tab"], screen["index"], screen["scroll"] = data, 0, 0
            self.host.play("move")
        elif click and action == "button":
            self._action(screen, data)

    def _row_count(self, screen) -> int:
        kind = screen["type"]
        if kind == "wizard":
            return len(CATALOG) if screen["tab"] else len(self._wizard_rows(screen))
        if kind == "delete":
            return 2
        return len(screen.get("entries", []))

    def navigate(self, dx: int, dy: int):
        """Cruceta, stick izquierdo, flechas y rueda del ratón."""
        if not self.stack or self.host.busy():
            return
        screen = self.stack[-1]
        if screen["type"] == "keyboard":
            rows = self._keyboard_rows(screen)
            row = (screen["row"] + (1 if dy > 0 else -1 if dy < 0 else 0)) % len(rows)
            col = min(screen["col"], len(rows[row]) - 1)
            if dx:
                col = (col + (1 if dx > 0 else -1)) % len(rows[row])
            screen["row"], screen["col"] = row, col
            self.host.play("move")
            return
        count = self._row_count(screen)
        if screen["type"] == "delete":
            dy = dy or dx
        if dy and count:
            new = max(0, min(count - 1, screen["index"] + (1 if dy > 0 else -1)))
            if new != screen["index"]:
                screen["index"] = new
                self.host.play("move")
        elif dx:
            if screen["type"] == "wizard" and not screen["tab"]:
                if self._wizard_rows(screen)[screen["index"]][0] == "args":
                    self._cycle_args(screen, 1 if dx > 0 else -1)
            elif screen["type"] in ("roms", "browse") and count:
                page = screen.get("visible", 6)
                screen["index"] = max(0, min(count - 1, screen["index"] + (page if dx > 0 else -page)))
                self.host.play("move")

    def _action(self, screen, button: str):
        getattr(self, "_on_" + screen["type"])(screen, button)

    # ---- confirmación y menú contextual --------------------------------------
    def _on_delete(self, screen, button):
        if button in ("b", "cancel") or (button == "a" and screen["index"] == 1):
            self._pop()
        elif button == "a":
            self._delete(screen["id"])

    def _delete(self, ident):
        record = next((r for r in self.records if r["id"] == ident), None)
        if record is None:
            self._pop()
            return
        position = self.records.index(record)
        del self.records[position]
        if not self.host.save():
            self.records.insert(position, record)
            self._pop()
            self.host.notify("No se pudo guardar", ["No fue posible escribir torbox_settings.json."])
            return
        # Solo se borran las copias que creó Torbox360; nunca el .exe ni los juegos.
        self._remove_generated(ident)
        self.stack.clear()
        self.hits = []
        self.host.play("back")
        self.host.cards_changed(ADD_KEY)

    def _remove_generated(self, ident, keep=()):
        try:
            for path in self.host.covers_dir.glob(f"{KEY_PREFIX}{ident}_*"):
                if path.resolve() not in keep:
                    path.unlink()
                    self._images.pop(str(path), None)
        except OSError:
            pass

    def _on_menu(self, screen, button):
        if button in ("b", "cancel"):
            self._pop()
            return
        if button != "a":
            return
        choice, item = screen["index"], screen["item"]
        record = self.record_for(item)
        self._pop(sound=False)
        self.host.play("back" if choice == 3 else "confirm")
        if record is None or choice == 3:
            return
        if choice == 0:
            self.activate(item)
        elif choice == 1:
            self.open_wizard(record)
        else:
            self.ask_delete(record)

    # ---- lista de juegos -----------------------------------------------------
    def _on_roms(self, screen, button):
        record = next((r for r in self.records if r["id"] == screen["id"]), None)
        if button in ("b", "cancel") or record is None:
            self._pop()
        elif button == "x":
            self._pop(sound=False)
            self.host.play("confirm")
            self.open_wizard(record)
        elif button == "a":
            label, path = screen["entries"][screen["index"]]
            self.host.play("confirm")
            item = self.host.menu_item(record["name"], KIND_EMULATOR, path, KEY_PREFIX + record["id"])
            self.host.launch(item, label if path else record["name"])

    # ---- asistente -----------------------------------------------------------
    def _args_label(self, draft) -> str:
        for label, args in EMULATOR_TYPES[draft["type"]]["presets"]:
            if args == draft["args"]:
                return label
        return "Personalizado: " + " ".join(draft["args"])

    def _cycle_args(self, screen, direction):
        draft = screen["draft"]
        presets = EMULATOR_TYPES[draft["type"]]["presets"]
        current = next((i for i, (_l, a) in enumerate(presets) if a == draft["args"]), -1)
        draft["args"] = list(presets[(current + direction) % len(presets)][1])
        self.host.play("move")

    def _wizard_rows(self, screen) -> list:
        draft = screen["draft"]

        def short(value, empty):
            return value if value else empty

        rows = [
            ("exe", "Ejecutable (.exe)", short(draft["exe"], "Elegir…")),
            ("name", "Nombre", short(draft["name"], "Escribir…")),
            ("roms", "Carpeta de juegos", short(draft["roms"], "Opcional: abre el emulador directo")),
            ("args", "Argumentos", "‹ " + self._args_label(draft) + " ›"),
        ]
        if draft["type"] == "retroarch":
            rows.append(("core", "Núcleo (.dll)", short(draft["core"], "Necesario para abrir juegos")))
        rows.append(("cover", "Portada", short(draft["cover"], "Automática: ícono del .exe")))
        rows.append(("save", "Guardar", ""))
        if screen["editing"]:
            rows.append(("delete", "Quitar este emulador", ""))
        rows.append(("close", "Cancelar", ""))
        return rows

    def _on_wizard(self, screen, button):
        if button in ("b", "cancel"):
            self._pop()
            return
        if button in ("lb", "rb"):
            screen["tab"], screen["index"], screen["scroll"] = 1 - screen["tab"], 0, 0
            self.host.play("move")
            return
        if screen["tab"]:
            if button == "a":
                name, _system, url = CATALOG[screen["index"]]
                self.host.play("confirm")
                self.host.open_url(f"Descargas de {name}", url)
            return
        if button == "start":
            self._save(screen)
            return
        rows = self._wizard_rows(screen)
        screen["index"] = min(screen["index"], len(rows) - 1)
        field = rows[screen["index"]][0]
        draft = screen["draft"]
        if button == "x" and field in ("roms", "cover", "core"):
            draft[field] = ""
            self.host.play("back")
            return
        if button != "a":
            return
        self.host.play("confirm")
        if field == "name":
            self._push({"type": "keyboard", "text": draft["name"], "row": 0, "col": 0,
                        "shift": not draft["name"], "target": screen})
        elif field == "args":
            self._cycle_args(screen, 1)
        elif field in ("exe", "roms", "cover", "core"):
            mode = {"exe": "exe", "roms": "dir", "cover": "image", "core": "core"}[field]
            self._open_browser(screen, field, mode)
        elif field == "save":
            self._save(screen)
        elif field == "delete":
            record = next((r for r in self.records if r["id"] == draft["id"]), None)
            if record:
                self.ask_delete(record)
        elif field == "close":
            self._pop(sound=False)

    def _apply_path(self, wizard, field, path: str):
        callback = wizard.get("callback")  # [v6.0-wallpapers]
        if callback is not None:
            callback(path)
            return
        draft = wizard["draft"]
        draft[field] = to_portable(path, self.host.base_dir)
        if field == "exe":
            kind = detect_type(path)
            if kind != draft["type"]:
                draft["type"], draft["args"], draft["core"] = kind, [], ""
            if not wizard["named"] or not draft["name"]:
                draft["name"] = suggest_name(path)

    def _save(self, screen):
        draft = dict(screen["draft"])
        base = self.host.base_dir
        draft["name"] = " ".join(draft["name"].split())[:MAX_NAME]
        exe = from_portable(draft["exe"], base)
        problem = None
        if exe is None or not exe.is_file() or exe.suffix.lower() != ".exe":
            problem = "Elegí un archivo .exe que exista."
        elif not draft["name"]:
            problem = "Escribí un nombre para el emulador."
        elif not screen["editing"] and len(self.records) >= MAX_EMULATORS:
            problem = f"Llegaste al máximo de {MAX_EMULATORS} emuladores."
        if problem:
            self.host.notify("Falta completar", [problem])
            return
        old = next((r for r in self.records if r["id"] == draft["id"]), None)
        if old is None:
            draft["id"] = uuid.uuid4().hex[:10]
        ident = draft["id"]
        covers = self.host.covers_dir
        keep = set()
        stamp = int(time.time() * 1000)
        try:
            covers.mkdir(parents=True, exist_ok=True)
            cover = from_portable(draft["cover"], base)
            if cover is not None:
                if not (cover.parent.resolve() == covers.resolve()
                        and cover.name.startswith(f"{KEY_PREFIX}{ident}_")):
                    target = covers / f"{KEY_PREFIX}{ident}_cover{stamp}{cover.suffix.lower()}"
                    shutil.copy2(cover, target)
                    cover = target
                    draft["cover"] = to_portable(target, base)
                keep.add(cover.resolve())
            icon = from_portable(draft["icon"], base)
            if old is None or old["exe"] != draft["exe"] or icon is None or not icon.is_file():
                draft["icon"] = ""
                surface = extract_exe_icon(exe)
                if surface is not None:
                    icon = covers / f"{KEY_PREFIX}{ident}_icon{stamp}.png"
                    pygame.image.save(surface, str(icon))
                    draft["icon"] = to_portable(icon, base)
            if draft["icon"]:
                keep.add(from_portable(draft["icon"], base).resolve())
        except (OSError, pygame.error) as exc:
            self.host.notify("No se pudo guardar la portada", [str(exc)])
            return
        before = list(self.records)
        if old is None:
            self.records.append(draft)
        else:
            self.records[self.records.index(old)] = draft
        if not self.host.save():
            self.records[:] = before
            self.host.notify("No se pudo guardar", ["No fue posible escribir torbox_settings.json."])
            return
        self._remove_generated(ident, keep)
        self._icons.clear()
        self.stack.clear()
        self.hits = []
        self.host.play("confirm")
        self.host.cards_changed(KEY_PREFIX + ident)

    # ---- teclado en pantalla -------------------------------------------------
    def _keyboard_rows(self, screen) -> list:
        rows = ["abcdefghij", "klmnopqrst", "uvwxyzñ012", "3456789-_."]
        if screen["shift"]:
            rows = [r.upper() for r in rows]
        return [list(r) for r in rows] + [["Mayús", "Espacio", "Borrar", "Aceptar"]]

    def _type(self, screen, char):
        if len(screen["text"]) < MAX_NAME:
            screen["text"] += char
            screen["shift"] = False

    def _on_keyboard(self, screen, button):
        if button in ("b", "cancel"):
            self._pop()
            return
        if button == "x":
            screen["text"] = screen["text"][:-1]
            self.host.play("back")
            return
        if button == "y":
            self._type(screen, " ")
            return
        if button == "a":
            key = self._keyboard_rows(screen)[screen["row"]][screen["col"]]
            self.host.play("confirm")
            if key == "Mayús":
                screen["shift"] = not screen["shift"]
                return
            if key == "Espacio":
                self._type(screen, " ")
                return
            if key == "Borrar":
                screen["text"] = screen["text"][:-1]
                return
            if key != "Aceptar":
                self._type(screen, key)
                return
        elif button != "start":
            return
        text = " ".join(screen["text"].split())
        if text:
            wizard = screen["target"]
            wizard["draft"]["name"] = text
            wizard["named"] = True
        self._pop(sound=False)
        self.host.play("confirm")

    # ---- explorador de archivos ----------------------------------------------
    def _open_browser(self, wizard, field, mode):
        draft = wizard["draft"]
        start = from_portable(draft[field], self.host.base_dir)
        if start is not None:
            start = start.parent
        elif field in ("roms", "core"):
            exe = from_portable(draft["exe"], self.host.base_dir)
            if exe is not None:
                start = exe.parent
                if field == "core" and (start / "cores").is_dir():
                    start = start / "cores"
        browser = {"type": "browse", "mode": mode, "field": field, "target": wizard}
        self._push(browser)
        self._browse_to(browser, start if start is not None and start.is_dir() else None)

    def _places(self) -> list:
        home = Path.home()
        candidates = [
            ("Torbox360", self.host.base_dir), ("Emuladores", self.host.emulators_dir),
            ("Juegos", self.host.games_dir), ("Carátulas", self.host.covers_dir),
            ("Descargas", home / "Downloads"), ("Escritorio", home / "Desktop"),
            ("Imágenes", home / "Pictures"),
        ]
        places = [(label, path, "dir") for label, path in candidates if path.is_dir()]
        return places + [(f"Disco {drive}", drive, "dir") for drive in windows_drives()]

    def _browse_to(self, screen, folder: Optional[Path]):
        """folder=None muestra los accesos rápidos y las unidades."""
        screen["folder"], screen["index"], screen["scroll"], screen["error"] = folder, 0, 0, ""
        if folder is None:
            screen["entries"] = self._places()
            return
        mode = screen["mode"]
        wanted = {"exe": {".exe"}, "image": IMAGE_EXTENSIONS, "core": {".dll"},
                  "dir": set(),  # [v6.0-wallpapers]
                  "wallpaper": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4"}}[mode]
        dirs, files = [], []
        try:
            with os.scandir(folder) as iterator:
                for entry in iterator:
                    if len(dirs) + len(files) >= MAX_FILES:
                        break
                    try:
                        if entry.is_dir():
                            if not entry.name.startswith(("$", ".")):
                                dirs.append((entry.name, Path(entry.path), "dir"))
                        elif os.path.splitext(entry.name)[1].lower() in wanted:
                            files.append((entry.name, Path(entry.path), "file"))
                    except OSError:
                        continue
        except OSError:
            screen["error"] = "No se puede leer esta carpeta."
        order = lambda e: e[0].casefold()
        head = [("Usar esta carpeta", folder, "use")] if mode == "dir" else []
        head.append(("Subir un nivel", None, "up"))
        screen["entries"] = head + sorted(dirs, key=order) + sorted(files, key=order)
        if mode != "dir" and files:
            screen["index"] = len(head) + len(dirs)

    def _browse_up(self, screen):
        folder = screen["folder"]
        parent = folder.parent if folder.parent != folder else None
        self._browse_to(screen, parent)
        for index, entry in enumerate(screen["entries"]):
            if entry[1] == folder:
                screen["index"] = index

    def _on_browse(self, screen, button):
        if button == "cancel" or (button == "b" and screen["folder"] is None):
            self._pop()
        elif button == "b":
            self._browse_up(screen)
            self.host.play("back")
        elif button == "x":
            self._browse_to(screen, None)
            self.host.play("move")
        elif button == "y":
            self._native_pick(screen)
        elif button == "a" and screen["entries"]:
            _label, path, kind = screen["entries"][screen["index"]]
            self.host.play("confirm")
            if kind == "up":
                self._browse_up(screen)
            elif kind == "dir":
                self._browse_to(screen, path)
            else:
                self._pop(sound=False)
                self._apply_path(screen["target"], screen["field"], str(path))

    def _native_pick(self, screen):
        initial = screen["folder"] or self.host.base_dir
        pygame.mouse.set_visible(True)
        result = native_file_dialog(screen["mode"], initial, self.host.window_handle())
        # Se descartan las pulsaciones hechas dentro del diálogo.
        pygame.event.clear((pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN))
        self._hat = (0, 0)
        if result is None:
            self.host.notify("Diálogo no disponible", [
                "No se pudo abrir el diálogo de Windows.", "Usá este explorador."])
        elif result:
            self._pop(sound=False)
            self._apply_path(screen["target"], screen["field"], result)

    # -------------------------------------------------------------------------
    # DIBUJO.
    # -------------------------------------------------------------------------
    def _write(self, surface, text, pos, size, color, bold=True, width=None,
               center=False, keep_end=False):
        font = self.host.font(max(9, int(size)), bold)
        key = (id(font), text, color, width, keep_end)
        image = self._text.get(key)
        if image is None:
            shown = text
            if width is not None and font.size(shown)[0] > width:
                while len(shown) > 1 and font.size(shown + "…")[0] > width:
                    shown = shown[1:] if keep_end else shown[:-1]
                shown = "…" + shown if keep_end else shown + "…"
            image = font.render(shown, True, color)
            if len(self._text) >= 500:
                self._text.clear()
            self._text[key] = image
        rect = image.get_rect(center=pos) if center else image.get_rect(topleft=pos)
        surface.blit(image, rect)
        return rect

    def draw(self, surface, scale: float):
        if not self.stack:
            return
        self.hits = []
        colors = self.host.palette()
        screen = self.stack[-1]
        width, height = surface.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((0, 0, 0, colors["shade_alpha"]))
        surface.blit(shade, (0, 0))

        compact = screen["type"] in ("delete", "menu")
        panel = pygame.Rect(0, 0, min(int((520 if compact else 1060) * scale), width - 24),
                            min(int((390 if compact else 660) * scale), height - 24))
        panel.center = (width // 2, height // 2)
        radius = max(8, int(16 * scale))
        pygame.draw.rect(surface, colors["surface"], panel, border_radius=radius)
        header = pygame.Rect(panel.left, panel.top, panel.width, int(68 * scale))
        pygame.draw.rect(surface, colors["surface_alt"], header,
                         border_top_left_radius=radius, border_top_right_radius=radius)
        pygame.draw.rect(surface, colors["accent"], panel, max(2, int(3 * scale)),
                         border_radius=radius)
        titles = {
            "wizard": "Editar emulador" if screen.get("editing") else "Agregar emulador",
            "browse": {"exe": "Elegí el ejecutable", "dir": "Elegí la carpeta de juegos",
                       "image": "Elegí la portada", "core": "Elegí el núcleo",
                       "wallpaper": "Elegí el fondo (imagen, GIF o MP4)",  # [v6.0-wallpapers]
                       }.get(screen.get("mode")),
            "keyboard": "Nombre del emulador", "delete": "¿Quitar emulador?",
            "roms": screen.get("title"), "menu": screen.get("title"),
        }
        pad = int(26 * scale)
        self._write(surface, titles[screen["type"]], (panel.left + pad, panel.top + int(18 * scale)),
                    25 * scale, colors["text"], width=panel.width - pad * 2)
        footer_h = int(62 * scale)
        body = pygame.Rect(panel.left + pad, header.bottom + int(14 * scale),
                           panel.width - pad * 2,
                           panel.bottom - footer_h - header.bottom - int(18 * scale))
        buttons = getattr(self, "_draw_" + screen["type"])(surface, screen, body, scale, colors)

        x = panel.left + pad
        y = panel.bottom - footer_h + int(10 * scale)
        gap = int(8 * scale)
        font_size = max(9, int(13 * scale))
        font = self.host.font(font_size, True)
        total = sum(font.size(t)[0] for t, _a in buttons) + gap * len(buttons)
        extra = max(int(10 * scale),
                    min(int(22 * scale), (panel.width - pad * 2 - total) // max(1, len(buttons))))
        for label, action in buttons:
            rect = pygame.Rect(x, y, font.size(label)[0] + extra, int(36 * scale))
            pygame.draw.rect(surface, colors["surface_alt"], rect, border_radius=rect.height // 2)
            self._write(surface, label, rect.center, font_size, colors["text"], center=True)
            self.hits.append((rect, "button", action))
            x = rect.right + gap

    def _draw_list(self, surface, screen, area, scale, colors, rows, row_h):
        """rows = [(título, detalle)]. Mantiene visible la fila seleccionada."""
        visible = max(1, area.height // row_h)
        screen["visible"] = visible
        index = screen["index"] = max(0, min(screen["index"], len(rows) - 1))
        scroll = max(0, min(screen["scroll"], max(0, len(rows) - visible)))
        scroll = index if index < scroll else max(scroll, index - visible + 1)
        screen["scroll"] = scroll
        for line, number in enumerate(range(scroll, min(len(rows), scroll + visible))):
            title, detail = rows[number]
            rect = pygame.Rect(area.left, area.top + line * row_h, area.width, row_h - int(5 * scale))
            selected = number == index
            pygame.draw.rect(surface, colors["accent"] if selected else colors["surface_alt"],
                             rect, border_radius=max(5, int(9 * scale)))
            color = colors["on_accent"] if selected else colors["text"]
            x = rect.left + int(14 * scale)
            title_w = int(rect.width * (0.34 if detail else 0.88))
            self._write(surface, title, (x, rect.centery - int(11 * scale)), 17 * scale,
                        color, width=title_w)
            if detail:
                detail_x = rect.left + int(rect.width * 0.38)
                self._write(surface, detail, (detail_x, rect.centery - int(10 * scale)),
                            15 * scale, color if selected else colors["muted"], bold=False,
                            width=rect.right - detail_x - int(12 * scale), keep_end=True)
            self.hits.append((rect, "row", number))

    def _draw_wizard(self, surface, screen, body, scale, colors):
        tab_h = int(38 * scale)
        x = body.left
        for number, label in enumerate(("Configurar", "Descargar emuladores")):
            font = self.host.font(max(9, int(15 * scale)), True)
            rect = pygame.Rect(x, body.top, font.size(label)[0] + int(34 * scale), tab_h)
            active = screen["tab"] == number
            pygame.draw.rect(surface, colors["accent_dark"] if active else colors["surface_alt"],
                             rect, border_radius=max(5, int(9 * scale)))
            self._write(surface, label, rect.center, 15 * scale,
                        (255, 255, 255) if active else colors["muted"], center=True)
            self.hits.append((rect, "tab", number))
            x = rect.right + int(8 * scale)
        area = pygame.Rect(body.left, body.top + tab_h + int(14 * scale), body.width,
                           body.height - tab_h - int(14 * scale))
        if screen["tab"]:
            rows = [(name, f"{system}  •  {url.split('//')[1]}") for name, system, url in CATALOG]
            note_h = int(30 * scale)
            area.height -= note_h
            self._draw_list(surface, screen, area, scale, colors, rows, int(52 * scale))
            self._write(surface, "Abre la web oficial. Descargá con mouse o teclado y volvé con ESC.",
                        (area.left, area.bottom + int(6 * scale)), 13 * scale, colors["muted"],
                        width=area.width)
            return [("A: ABRIR WEB", "a"), ("LB/RB: PESTAÑA", "rb"), ("B: VOLVER", "b")]
        preview_w = int(190 * scale)
        area.width -= preview_w + int(18 * scale)
        rows = [(title, value) for _f, title, value in self._wizard_rows(screen)]
        row_h = max(int(38 * scale), min(int(52 * scale), area.height // len(rows)))
        self._draw_list(surface, screen, area, scale, colors, rows, row_h)
        self._draw_preview(surface, screen, pygame.Rect(
            area.right + int(18 * scale), area.top, preview_w, int(preview_w * 1.18)),
            scale, colors)
        return [("A: ELEGIR", "a"), ("X: LIMPIAR", "x"), ("START: GUARDAR", "start"),
                ("LB/RB: PESTAÑA", "rb"), ("B: CANCELAR", "b")]

    def _draw_preview(self, surface, screen, rect, scale, colors):
        draft = screen["draft"]
        pygame.draw.rect(surface, colors["cover_start"], rect, border_radius=max(6, int(10 * scale)))
        art = rect.inflate(-int(12 * scale), -int(48 * scale)).move(0, -int(18 * scale))
        image = self._load_image(draft["cover"])
        if image is None:
            if screen["preview_exe"] != draft["exe"]:
                screen["preview_exe"] = draft["exe"]
                exe = from_portable(draft["exe"], self.host.base_dir)
                screen["preview"] = extract_exe_icon(exe) if exe and exe.is_file() else None
            image = screen["preview"] or self._load_image(draft["icon"])
        if image is not None:
            factor = min(art.width / image.get_width(), art.height / image.get_height())
            scaled = pygame.transform.smoothscale(image, (
                max(1, int(image.get_width() * factor)), max(1, int(image.get_height() * factor))))
            surface.blit(scaled, scaled.get_rect(center=art.center))
        else:
            icon = self.card_icon(ADD_KEY, int(min(art.width, art.height) * 0.7), colors)
            surface.blit(icon, icon.get_rect(center=art.center))
        bar = pygame.Rect(rect.left, rect.bottom - int(40 * scale), rect.width, int(40 * scale))
        pygame.draw.rect(surface, colors["surface_alt"], bar)
        self._write(surface, draft["name"] or "Vista previa", bar.center, 14 * scale,
                    colors["text"], width=bar.width - int(12 * scale), center=True)

    def _draw_browse(self, surface, screen, body, scale, colors):
        where = str(screen["folder"]) if screen["folder"] else "Accesos rápidos y discos"
        self._write(surface, screen["error"] or where, body.topleft, 15 * scale,
                    colors["error"] if screen["error"] else colors["muted"],
                    width=body.width, keep_end=True)
        area = pygame.Rect(body.left, body.top + int(30 * scale), body.width,
                           body.height - int(30 * scale))
        rows = []
        for label, path, kind in screen["entries"]:
            if screen["folder"] is None:
                rows.append((label, str(path)))
            elif kind == "dir":
                rows.append(("[ ] " + label, ""))
            elif kind == "use":
                rows.append(("✓ " + label, ""))
            elif kind == "up":
                rows.append((".. " + label, ""))
            else:
                rows.append((label, ""))
        self._draw_list(surface, screen, area, scale, colors, rows, int(44 * scale))
        return [("A: ABRIR", "a"), ("B: ATRÁS", "b"), ("X: ACCESOS", "x"),
                ("Y: DIÁLOGO WINDOWS", "y"), ("BACK: CANCELAR", "cancel")]

    def _draw_roms(self, surface, screen, body, scale, colors):
        count = len(screen["entries"]) - 1
        if not screen["folder"].is_dir():
            summary = f"No se encontró la carpeta: {screen['folder']}"
        elif not count:
            summary = f"No hay juegos compatibles en: {screen['folder']}"
        else:
            summary = f"{count} juego(s)  •  {screen['folder']}"
        self._write(surface, summary, body.topleft, 15 * scale, colors["muted"], width=body.width)
        area = pygame.Rect(body.left, body.top + int(30 * scale), body.width,
                           body.height - int(30 * scale))
        rows = [(label, path.suffix.lower() if path else "") for label, path in screen["entries"]]
        self._draw_list_wide(surface, screen, area, scale, colors, rows)
        return [("A: JUGAR", "a"), ("◄ ►: PÁGINA", "none"), ("X: EDITAR", "x"), ("B: VOLVER", "b")]

    def _draw_list_wide(self, surface, screen, area, scale, colors, rows):
        """Como _draw_list, pero el título ocupa casi todo el ancho."""
        self._draw_list(surface, screen, area, scale, colors,
                        [(title, "") for title, _ext in rows], int(44 * scale))
        for rect, action, number in self.hits:
            if action == "row" and rows[number][1]:
                color = colors["on_accent"] if number == screen["index"] else colors["muted"]
                label = rows[number][1].lstrip(".").upper()
                self._write(surface, label, (rect.right - int(34 * scale), rect.centery),
                            12 * scale, color, center=True)

    def _draw_keyboard(self, surface, screen, body, scale, colors):
        field = pygame.Rect(body.left, body.top, body.width, int(52 * scale))
        pygame.draw.rect(surface, colors["surface_alt"], field, border_radius=int(9 * scale))
        cursor = "_" if math.sin(time.monotonic() * 6) > 0 else " "
        self._write(surface, screen["text"] + cursor,
                    (field.left + int(14 * scale), field.top + int(12 * scale)), 21 * scale,
                    colors["text"], width=field.width - int(28 * scale), keep_end=True)
        rows = self._keyboard_rows(screen)
        top = field.bottom + int(16 * scale)
        row_h = max(20, min(int(66 * scale), (body.bottom - top) // len(rows)))
        gap = int(8 * scale)
        for r, row in enumerate(rows):
            key_w = (body.width - gap * (len(row) - 1)) // len(row)
            for c, key in enumerate(row):
                rect = pygame.Rect(body.left + c * (key_w + gap), top + r * row_h,
                                   key_w, row_h - gap)
                selected = (r, c) == (screen["row"], screen["col"])
                pygame.draw.rect(surface, colors["accent"] if selected else colors["surface_alt"],
                                 rect, border_radius=int(8 * scale))
                self._write(surface, key, rect.center, 18 * scale,
                            colors["on_accent"] if selected else colors["text"], center=True)
                self.hits.append((rect, "key", (r, c)))
        return [("A: PULSAR", "a"), ("X: BORRAR", "x"), ("Y: ESPACIO", "y"),
                ("START: ACEPTAR", "start"), ("B: VOLVER", "b")]

    def _draw_delete(self, surface, screen, body, scale, colors):
        self._write(surface, screen["title"], (body.centerx, body.top + int(18 * scale)),
                    20 * scale, colors["text"], width=body.width, center=True)
        self._write(surface, "No se borran el .exe ni tus juegos.",
                    (body.centerx, body.top + int(52 * scale)), 14 * scale, colors["muted"],
                    width=body.width, center=True)
        area = pygame.Rect(body.left, body.top + int(86 * scale), body.width, int(110 * scale))
        self._draw_list(surface, screen, area, scale, colors,
                        [("Sí, quitar", ""), ("Cancelar", "")], int(52 * scale))
        return [("A: ACEPTAR", "a"), ("B: CANCELAR", "b")]

    def _draw_menu(self, surface, screen, body, scale, colors):
        self._draw_list(surface, screen, body, scale, colors,
                        [(e, "") for e in screen["entries"]], int(52 * scale))
        return [("A: ACEPTAR", "a"), ("B: VOLVER", "b")]
