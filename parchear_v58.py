# -*- coding: utf-8 -*-
"""Actualiza torbox360.py (v5.7) a v5.8 - Emuladores personalizados.

Uso, desde la carpeta de Torbox360:
    /ucrt64/bin/python parchear_v58.py

- Primero comprueba TODOS los puntos de inserción; si falta uno, no escribe nada.
- Guarda copias *_v5.7.bak antes de modificar.
- Si ya está parcheado, no hace nada.
"""

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "torbox360.py"
BUILD = HERE / "Compilar_Torbox360.sh"
MODULE = HERE / "torbox_emulators.py"
MARKER = "import torbox_emulators"

# (descripción, texto original, texto nuevo). Cada original debe aparecer 1 vez.
PATCHES = []


def patch(name, old, new):
    PATCHES.append((name, old, new))


patch("versión del encabezado",
      '"""Torbox360 v5.6.2 - Tormer Edition\n',
      '"""Torbox360 v5.8 - Tormer Edition\n')

patch("versión de la ventana",
      '"Torbox360 5.6.1 - Tormer Edition"',
      '"Torbox360 5.8 - Tormer Edition"')

patch("import del módulo",
      'import pygame\n\n\n# ----',
      'import pygame\n\nimport torbox_emulators\n\n\n# ----')

patch("grupo del botón Guía / ESC",
      'GUIDE_GROUPS = {"cloud", "browser", "youtube_tv", "xenia", "xenia_dashboard"}\n',
      'GUIDE_GROUPS = {\n'
      '    "cloud", "browser", "youtube_tv", "xenia", "xenia_dashboard",\n'
      '    torbox_emulators.GROUP,\n'
      '}\n'
      '# Zonas clicables del panel principal: (rect, zona, índice).\n'
      'DASHBOARD_HITS: list = []\n')

patch("ajustes por defecto",
      '        "cover_cache": {},\n    }\n',
      '        "cover_cache": {},\n        "custom_emulators": [],\n    }\n')

patch("carga de ajustes",
      '            and Path(filename).suffix.lower() in COVER_EXTENSIONS\n'
      '        }\n'
      '    return data\n',
      '            and Path(filename).suffix.lower() in COVER_EXTENSIONS\n'
      '        }\n'
      '    data["custom_emulators"] = torbox_emulators.sanitize_emulators(\n'
      '        raw.get("custom_emulators")\n'
      '    )\n'
      '    return data\n')

patch("íconos de las tarjetas",
      'def get_icon(key, size):\n',
      'def get_icon(key, size):\n'
      '    if key == torbox_emulators.ADD_KEY or str(key).startswith(torbox_emulators.KEY_PREFIX):\n'
      '        return torbox_emulators.card_icon(str(key), size, THEME_PALETTES[ACTIVE_THEME])\n')

patch("inicio de zonas clicables",
      '    # Carrusel: el elemento seleccionado queda fijado a la izquierda.\n'
      '    visible_x = margin\n',
      '    # Carrusel: el elemento seleccionado queda fijado a la izquierda.\n'
      '    DASHBOARD_HITS.clear()\n'
      '    visible_x = margin\n')

patch("zona de la tarjeta grande",
      '                seed=item_index, show_title=True, icon_key=item.cover_key,\n'
      '            )\n'
      '            visible_x += large_w + int(15 * scale)\n',
      '                seed=item_index, show_title=True, icon_key=item.cover_key,\n'
      '            )\n'
      '            DASHBOARD_HITS.append((rect, "carousel", item_index))\n'
      '            visible_x += large_w + int(15 * scale)\n')

patch("zona de las tarjetas chicas",
      '                scale=scale, seed=item_index, show_title=False, icon_key=item.cover_key,\n'
      '            )\n',
      '                scale=scale, seed=item_index, show_title=False, icon_key=item.cover_key,\n'
      '            )\n'
      '            DASHBOARD_HITS.append((rect, "carousel", item_index))\n')

patch("aviso de biblioteca vacía",
      '    if len(items) <= BUILTIN_CARDS:\n',
      '    if not any(i.kind in ("xenia_game", "native_game") for i in items):\n')

patch("zona de las tarjetas inferiores",
      '            scale=scale, seed=10 + index, show_title=True, tag=tag, icon_key=key,\n'
      '        )\n',
      '            scale=scale, seed=10 + index, show_title=True, tag=tag, icon_key=key,\n'
      '        )\n'
      '        DASHBOARD_HITS.append((rect, "bottom", index))\n')

patch("ayuda contextual",
      '    hint = cached_text(\n'
      '        fonts["help"], "FLECHAS / MANDO: NAVEGAR     ENTER / A: SELECCIONAR",\n'
      '        WHITE,\n'
      '    )\n',
      '    help_text = "FLECHAS / MANDO: NAVEGAR     ENTER / A: SELECCIONAR"\n'
      '    if (focus_area == "carousel" and items\n'
      '            and items[selected_index].kind == torbox_emulators.KIND_EMULATOR):\n'
      '        help_text = "A: ABRIR     X: EDITAR     Y: QUITAR     CLIC DERECHO: OPCIONES"\n'
      '    hint = cached_text(fonts["help"], help_text, WHITE)\n')

patch("comprobación previa",
      '    elif item.kind == "native_game":\n'
      '        if item.target is None or not item.target.exists():\n'
      '            return ("No se encontró el archivo", [str(item.target)])\n',
      '    elif item.kind == "native_game":\n'
      '        if item.target is None or not item.target.exists():\n'
      '            return ("No se encontró el archivo", [str(item.target)])\n'
      '    elif item.kind == torbox_emulators.KIND_EMULATOR:\n'
      '        return torbox_emulators.preflight(item)\n')

patch("lanzamiento",
      '    raise RuntimeError(f"Tipo de tarjeta desconocido: {item.kind}")\n',
      '    if item.kind == torbox_emulators.KIND_EMULATOR:\n'
      '        factory = torbox_emulators.make_launch_factory(item, windows_popen)\n'
      '        return factory, torbox_emulators.GROUP\n'
      '\n'
      '    raise RuntimeError(f"Tipo de tarjeta desconocido: {item.kind}")\n')

patch("creación del gestor",
      '    def apply_cover_image(event):\n',
      '    # ------------------------------------------------------------------\n'
      '    # EMULADORES PERSONALIZADOS (torbox_emulators.py).\n'
      '    # ------------------------------------------------------------------\n'
      '    def emu_play(name):\n'
      '        play({"move": move_sound, "confirm": confirm_sound, "back": back_sound}[name])\n'
      '\n'
      '    def emu_open_url(label, url):\n'
      '        # Mismo mecanismo que la tarjeta Navegador: ESC / Back+Start vuelven.\n'
      '        launcher.launch(\n'
      '            label, "browser", lambda: _launch_browser_app(url, BROWSER_PROFILE),\n'
      '        )\n'
      '\n'
      '    def emu_notify(title, lines):\n'
      '        nonlocal notice\n'
      '        notice = (title, lines)\n'
      '\n'
      '    def emu_cards_changed(select_key=None):\n'
      '        nonlocal items, selected_index, focus_area, gallery_items, gallery_index\n'
      '        items = emulators.merge_cards()\n'
      '        emulators.sync_images(cover_images)\n'
      '        gallery_items = [i for i in items if i.kind in ("xenia_game", "native_game")]\n'
      '        gallery_index = clamp(gallery_index, 0, max(0, len(gallery_items) - 1))\n'
      '        selected_index = next(\n'
      '            (n for n, i in enumerate(items) if i.cover_key == select_key),\n'
      '            clamp(selected_index, 0, len(items) - 1),\n'
      '        )\n'
      '        focus_area = "carousel"\n'
      '\n'
      '    emulators = torbox_emulators.EmulatorManager(torbox_emulators.Host(\n'
      '        base_dir=BASE_DIR, covers_dir=COVERS_DIR, games_dir=GAMES_DIR,\n'
      '        emulators_dir=EMULATORS_DIR, settings=settings, menu_item=MenuItem,\n'
      '        save=lambda: save_settings(settings),\n'
      '        palette=lambda: THEME_PALETTES[ACTIVE_THEME], font=get_font,\n'
      '        play=emu_play, launch=lambda item, label: start_launch(item, label),\n'
      '        open_url=emu_open_url,\n'
      '        busy=lambda: pending_launch is not None or launcher.is_active(),\n'
      '        notify=emu_notify, cards_changed=emu_cards_changed,\n'
      '        window_handle=lambda: hwnd,\n'
      '    ))\n'
      '    items = emulators.merge_cards(items)\n'
      '    emulators.sync_images(cover_images)\n'
      '\n'
      '    def apply_cover_image(event):\n')

patch("atajos bloqueados con el asistente abierto",
      '            and pending_launch is None and not launcher.is_active()\n',
      '            and pending_launch is None and not launcher.is_active()\n'
      '            and not emulators.is_open()\n')

patch("activar tarjeta",
      '        if focus_area == "carousel":\n'
      '            start_launch(items[selected_index])\n'
      '            return\n',
      '        if focus_area == "carousel":\n'
      '            current = items[selected_index]\n'
      '            if current.kind in (torbox_emulators.KIND_EMULATOR, torbox_emulators.KIND_ADD):\n'
      '                emulators.activate(current)\n'
      '            else:\n'
      '                start_launch(current)\n'
      '            return\n')

patch("stick horizontal",
      '    def nav_horizontal(direction):\n'
      '        if wifi_ui is not None:\n',
      '    def nav_horizontal(direction):\n'
      '        if emulators.is_open():\n'
      '            emulators.navigate(direction, 0)\n'
      '        elif wifi_ui is not None:\n')

patch("stick vertical",
      '    def nav_vertical(direction):\n'
      '        if wifi_ui is not None:\n',
      '    def nav_vertical(direction):\n'
      '        if emulators.is_open():\n'
      '            emulators.navigate(0, direction)\n'
      '        elif wifi_ui is not None:\n')

patch("ratón en las tarjetas",
      '        pos = getattr(event, "pos", None)\n'
      '        if pos is None:\n'
      '            return\n'
      '        over = hud_wifi_rect(screen.get_width(), fonts, scale).collidepoint(pos)\n',
      '        if pending_launch is not None or launcher.is_active():\n'
      '            return\n'
      '        if event.type == pygame.MOUSEWHEEL:\n'
      '            focus_area = "carousel"\n'
      '            move_carousel(-event.y)\n'
      '            return\n'
      '        pos = getattr(event, "pos", None)\n'
      '        if pos is None:\n'
      '            return\n'
      '        if handle_card_mouse(event, pos):\n'
      '            return\n'
      '        over = hud_wifi_rect(screen.get_width(), fonts, scale).collidepoint(pos)\n')

patch("función de clic en tarjetas",
      '    def handle_mouse_event(event):\n',
      '    def handle_card_mouse(event, pos):\n'
      '        """Clic izquierdo abre; clic derecho muestra las opciones del emulador."""\n'
      '        nonlocal focus_area, bottom_index, selected_index\n'
      '        hit = next(((area, i) for rect, area, i in DASHBOARD_HITS\n'
      '                    if rect.collidepoint(pos)), None)\n'
      '        if hit is None:\n'
      '            return False\n'
      '        area, index = hit\n'
      '        if event.type == pygame.MOUSEMOTION:\n'
      '            # El carrusel no se desplaza al pasar el cursor: solo toma el foco.\n'
      '            if area == "bottom" and (focus_area, bottom_index) != (area, index):\n'
      '                focus_area, bottom_index = area, index\n'
      '                play(move_sound)\n'
      '        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):\n'
      '            focus_area = area\n'
      '            if area == "bottom":\n'
      '                bottom_index = index\n'
      '            else:\n'
      '                selected_index = clamp(index, 0, len(items) - 1)\n'
      '            if event.button == 1:\n'
      '                activate_current()\n'
      '            elif area == "carousel":\n'
      '                emulators.context_menu(items[selected_index])\n'
      '        return True\n'
      '\n'
      '    def handle_mouse_event(event):\n')

patch("clic: declarar variable",
      '        """Ratón en el panel principal: el icono de Wi-Fi se resalta y se abre con clic."""\n',
      '        """Ratón en el panel principal: tarjetas, rueda e icono de Wi-Fi."""\n')

patch("prioridad de eventos del asistente",
      '            if event.type == pygame.QUIT:\n'
      '                running = False\n'
      '\n',
      '            if event.type == pygame.QUIT:\n'
      '                running = False\n'
      '\n'
      '            elif (emulators.is_open() and notice is None and confirm is None\n'
      '                  and event.type in torbox_emulators.INPUT_EVENTS):\n'
      '                emulators.handle_event(event)\n'
      '\n'
      '            elif (emulators.is_open() and notice is not None\n'
      '                  and event.type == pygame.MOUSEBUTTONDOWN):\n'
      '                notice = None  # permite cerrar los avisos del asistente con el mouse\n'
      '\n')

patch("botones X / Y sobre la tarjeta",
      '            elif event.type == pygame.KEYDOWN:\n'
      '                if event.key == pygame.K_LEFT:\n'
      '                    move_horizontal(-1)\n',
      '            elif (\n'
      '                event.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN)\n'
      '                and focus_area == "carousel" and dashboard_shortcuts_allowed()\n'
      '                and emulators.dashboard_event(event, items[selected_index])\n'
      '            ):\n'
      '                pass\n'
      '\n'
      '            elif event.type == pygame.KEYDOWN:\n'
      '                if event.key == pygame.K_LEFT:\n'
      '                    move_horizontal(-1)\n')

patch("actualización de la biblioteca",
      '                items = cover_event[1]\n',
      '                items = emulators.merge_cards(cover_event[1])\n'
      '                emulators.sync_images(cover_images)\n')

patch("pausa de música",
      '            and state.get("group") in (BROWSER_GROUPS | {"xenia", "xenia_dashboard"})\n',
      '            and state.get("group") in GUIDE_GROUPS\n')

patch("dibujo del asistente",
      '        if confirm is not None:\n'
      '            draw_confirm(screen, fonts, confirm, scale)\n',
      '        if emulators.is_open():\n'
      '            emulators.draw(screen, scale)\n'
      '        if confirm is not None:\n'
      '            draw_confirm(screen, fonts, confirm, scale)\n')


def fail(message):
    print("ERROR:", message)
    print("No se modificó ningún archivo.")
    sys.exit(1)


def main():
    if not TARGET.is_file():
        fail(f"No se encontró {TARGET}")
    if not MODULE.is_file():
        fail("Copiá torbox_emulators.py junto a torbox360.py")
    raw = TARGET.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if MARKER in text:
        print("torbox360.py ya está en la v5.8. No hay nada que hacer.")
    else:
        problems = [f"  - {name}: {text.count(old)} coincidencias"
                    for name, old, _new in PATCHES if text.count(old) != 1]
        if problems:
            fail("Tu torbox360.py difiere del esperado:\n" + "\n".join(problems))
        for name, old, new in PATCHES:
            if text.count(old) != 1:
                fail(f"Conflicto al aplicar: {name}")
            text = text.replace(old, new)
        try:
            compile(text, str(TARGET), "exec")
        except SyntaxError as exc:
            fail(f"El resultado no compila: {exc}")
        backup = TARGET.with_name("torbox360_v5.7.py.bak")
        if not backup.exists():
            shutil.copy2(TARGET, backup)
        if crlf:
            text = text.replace("\n", "\r\n")
        temporary = TARGET.with_suffix(".py.tmp")
        temporary.write_bytes(text.encode("utf-8-sig" if bom else "utf-8"))
        temporary.replace(TARGET)
        print(f"OK: {len(PATCHES)} cambios aplicados. Respaldo: {backup.name}")

    # Solo se actualiza el texto de versión del script de compilación.
    if BUILD.is_file():
        script = BUILD.read_bytes()
        old = "Torbox360 v5.6.2 compilado".encode()
        if old in script:
            backup = BUILD.with_name(BUILD.name + ".bak")
            if not backup.exists():
                shutil.copy2(BUILD, backup)
            BUILD.write_bytes(script.replace(old, "Torbox360 v5.8 compilado".encode()))
            print("OK: Compilar_Torbox360.sh actualizado a v5.8.")


if __name__ == "__main__":
    main()
