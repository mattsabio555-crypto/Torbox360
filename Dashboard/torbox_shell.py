import pygame, subprocess, sys, os, math, struct, wave, io, socket, ctypes, threading, time
from datetime import datetime

BASE_DIR = r"C:\Torbox"
COVERS_DIR = os.path.join(BASE_DIR, "Covers")
GAMES_DIR = os.path.join(BASE_DIR, "Juegos")
RUTA_XENIA = os.path.join(BASE_DIR, "Emuladores", "Xenia", "xenia.exe")
RUTA_XENIA_DASH = os.path.join(BASE_DIR, "Emuladores", "Xenia", "Xenia-Dashboard.exe")
RUTA_THORIUM = r"C:\Users\Usuario\AppData\Local\Thorium\Application\thorium.exe"
URL_XCLOUD = "https://xbox.com/play"

FONDO_SERIES = (15, 21, 26)
LINEA_TOPO = (32, 42, 50)
TARJETA_BG = (28, 35, 42)
PILL_BG = (38, 46, 54)
VERDE_XBOX = (16, 124, 16)
VERDE_NEON = (68, 214, 44)
BLANCO = (242, 245, 248)
GRIS_TEXTO = (165, 175, 185)

notificacion_texto = ""
juego_activo = False

def traer_torbox_al_frente():
    pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    hwnd = pygame.display.get_wm_info().get("window")
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)
        ctypes.windll.user32.SetForegroundWindow(hwnd)

def vigilante_boton_guia():
    global juego_activo, notificacion_texto
    while True:
        if ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
            res = subprocess.run("tasklist", capture_output=True, text=True).stdout.lower()
            if any(p in res for p in ("thorium.exe", "xenia-dashboard.exe", "xenia.exe")):
                subprocess.run("taskkill /F /IM thorium.exe /T", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.run("taskkill /F /IM Xenia-Dashboard.exe /T", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                subprocess.run("taskkill /F /IM xenia.exe /T", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                notificacion_texto = ""
                juego_activo = False
                time.sleep(0.3)
                traer_torbox_al_frente()
        time.sleep(0.06)

def generar_tono(frecuencias, duracion, volumen=0.25):
    sr = 44100
    n = int(sr * duracion)
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n):
            t = i / sr
            env = min(1.0, t * 25) * max(0.0, 1.0 - (t / duracion))
            val = sum(math.sin(2.0 * math.pi * f * t) for f in frecuencias)
            val = (val / len(frecuencias)) * volumen * env
            frames.extend(struct.pack('<h', max(-32767, min(32767, int(val * 32767)))))
        wf.writeframes(frames)
    buf.seek(0)
    return pygame.mixer.Sound(file=buf)

def hay_internet():
    try:
        socket.create_connection(("8.8.8.8", 53), timeout=0.5)
        return True
    except OSError:
        return False

def cargar_caratula(nombre_base):
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        ruta = os.path.join(COVERS_DIR, nombre_base + ext)
        if os.path.exists(ruta):
            try:
                return pygame.image.load(ruta).convert()
            except Exception:
                pass
    return None

def animacion_arranque(pantalla, sonido_inicio):
    ancho, alto = pantalla.get_size()
    cx, cy = ancho // 2, alto // 2
    reloj = pygame.time.Clock()
    f_logo = pygame.font.SysFont("Segoe UI", 52, bold=True)
    f_sub = pygame.font.SysFont("Segoe UI", 20)
    sonido_inicio.play()
    for frame in range(95):
        pantalla.fill((10, 14, 18))
        prog = frame / 95.0
        r_base = int(42 + math.sin(prog * math.pi) * 32)
        for r_off, af in [(38, 0.2), (18, 0.5), (0, 1.0)]:
            col = (int(16 * af), int(214 * af), int(44 * af))
            pygame.draw.circle(pantalla, col, (cx, cy - 45), r_base + r_off, 4 if r_off > 0 else 0)
        if frame > 15:
            txt = f_logo.render("TORBOX SERIES X", True, BLANCO)
            sub = f_sub.render("TORMER EDITION  |  NEXT-GEN HYBRID OS", True, VERDE_NEON)
            pantalla.blit(txt, (cx - txt.get_width() // 2, cy + 55))
            pantalla.blit(sub, (cx - sub.get_width() // 2, cy + 115))
        pygame.display.flip()
        reloj.tick(60)

def lanzar_aplicacion(comando, etiqueta="APLICACION", usar_shell=False):
    global notificacion_texto, juego_activo
    if juego_activo:
        return
    juego_activo = True
    notificacion_texto = f"CARGANDO {etiqueta}..."

    def hilo_lanzador():
        global notificacion_texto, juego_activo
        try:
            proc = subprocess.Popen(comando, shell=usar_shell)
            time.sleep(2.5)
            notificacion_texto = ""
            if proc.poll() is None:
                pygame.display.iconify()
                proc.wait()
        except Exception:
            pass
        finally:
            notificacion_texto = ""
            juego_activo = False
            traer_torbox_al_frente()

    threading.Thread(target=hilo_lanzador, daemon=True).start()

def escanear_juegos():
    lista = []
    if not os.path.exists(GAMES_DIR):
        os.makedirs(GAMES_DIR)
        return lista
    for archivo in sorted(os.listdir(GAMES_DIR)):
        ruta = os.path.join(GAMES_DIR, archivo)
        if not os.path.isfile(ruta):
            continue
        nombre, ext = os.path.splitext(archivo)
        ext = ext.lower()
        if ext in (".iso", ".xex", ".zar"):
            lista.append({
                "titulo": nombre[:20],
                "cover": cargar_caratula(nombre),
                "color": VERDE_XBOX,
                "accion": lambda r=ruta, n=nombre.upper(): lanzar_aplicacion([RUTA_XENIA, "--fullscreen", r], n)
            })
        elif ext in (".exe", ".lnk", ".bat"):
            lista.append({
                "titulo": nombre[:20],
                "cover": cargar_caratula(nombre),
                "color": (185, 85, 25),
                "accion": lambda r=ruta, n=nombre.upper(): lanzar_aplicacion(f'"{r}"', n, usar_shell=True)
            })
    return lista

def main():
    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    pygame.joystick.init()
    threading.Thread(target=vigilante_boton_guia, daemon=True).start()

    joystick = pygame.joystick.Joystick(0) if pygame.joystick.get_count() > 0 else None
    if joystick:
        joystick.init()

    pantalla = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    ancho, alto = pantalla.get_size()
    reloj = pygame.time.Clock()

    snd_boot = generar_tono((130.81, 196.00, 261.63, 329.63), 1.2, 0.3)
    snd_move = generar_tono((540.0, 810.0), 0.05, 0.14)
    snd_select = generar_tono((659.25, 987.77), 0.12, 0.22)

    animacion_arranque(pantalla, snd_boot)

    f_user = pygame.font.SysFont("Segoe UI", 18, bold=True)
    f_badge = pygame.font.SysFont("Segoe UI", 12, bold=True)
    f_reloj = pygame.font.SysFont("Segoe UI", 20, bold=True)
    f_tile_big = pygame.font.SysFont("Segoe UI", 20, bold=True)
    f_tile_sm = pygame.font.SysFont("Segoe UI", 16, bold=True)
    f_card_bot = pygame.font.SysFont("Segoe UI", 19, bold=True)

    # Fila superior de juegos/apps (Carrusel Series X)
    fila_superior = [
        {
            "titulo": "Xbox Cloud Gaming",
            "cover": cargar_caratula("xcloud"),
            "color": (16, 124, 16),
            "accion": lambda: lanzar_aplicacion([RUTA_THORIUM, r"--user-data-dir=C:\Torbox\CloudProfile", f"--app={URL_XCLOUD}", "--start-fullscreen"], "XBOX CLOUD GAMING")
        },
        {
            "titulo": "Xenia Dashboard 360",
            "cover": cargar_caratula("xenia"),
            "color": (25, 110, 55),
            "accion": lambda: lanzar_aplicacion([RUTA_XENIA_DASH], "XENIA DASHBOARD")
        }
    ]
    fila_superior.extend(escanear_juegos())

    # Fila inferior fija de 4 tarjetas anchas estilo Xbox Series X
    fila_inferior = [
        {
            "titulo": "Explorar tus juegos",
            "tag": "",
            "cover": cargar_caratula("browse"),
            "color": (35, 75, 55),
            "accion": lambda: subprocess.Popen(f'explorer "{GAMES_DIR}"')
        },
        {
            "titulo": "Modo Windows Dev",
            "tag": "",
            "cover": None,
            "color": (42, 52, 62),
            "accion": lambda: subprocess.Popen("explorer.exe")
        },
        {
            "titulo": "Game Pass Cloud",
            "tag": "GAME PASS",
            "cover": cargar_caratula("gamepass"),
            "color": (20, 105, 35),
            "accion": lambda: lanzar_aplicacion([RUTA_THORIUM, r"--user-data-dir=C:\Torbox\CloudProfile", f"--app={URL_XCLOUD}", "--start-fullscreen"], "GAME PASS")
        },
        {
            "titulo": "Apagar Consola",
            "tag": "SISTEMA",
            "cover": None,
            "color": (110, 32, 36),
            "accion": lambda: sys.exit(0)
        }
    ]

    fila_activa = 0  # 0 = carrusel juegos, 1 = 4 tarjetas inferiores
    sel_sup = 0
    sel_inf = 0
    tiempo = 0.0
    cooldown = 0
    online = hay_internet()
    tick_red = 0
    ejecutando = True

    while ejecutando:
        dt = reloj.tick(60) / 1000.0
        tiempo += dt
        if cooldown > 0:
            cooldown -= 1
        tick_red += 1
        if tick_red >= 300:
            online = hay_internet()
            tick_red = 0

        # 1. FONDO TOPOGRÁFICO XBOX SERIES X
        pantalla.fill(FONDO_SERIES)
        for k in range(7):
            puntos = []
            for x in range(0, ancho + 80, 80):
                y = int((alto * (0.12 + k * 0.14)) + math.sin(x * 0.004 + tiempo * 0.35 + k) * 45 + math.cos(x * 0.002 - k) * 30)
                puntos.append((x, y))
            if len(puntos) > 1:
                pygame.draw.lines(pantalla, LINEA_TOPO, False, puntos, 2)

                # 2. BARRA SUPERIOR (PERFIL IZQUIERDA, ICONOS CENTRO, RELOJ DERECHA)
                margen_x = 55
                # Avatar circular + Nombre + ULTIMATE + Gamerscore
                pygame.draw.circle(pantalla, VERDE_XBOX, (margen_x + 22, 54), 22)
        pygame.draw.circle(pantalla, VERDE_NEON, (margen_x + 22, 54), 22, 2)
        pantalla.blit(f_user.render("T", True, BLANCO), (margen_x + 16, 42))
        pantalla.blit(f_user.render("Tormer360", True, BLANCO), (margen_x + 54, 34))
        # Etiqueta ULTIMATE
        pygame.draw.rect(pantalla, (220, 225, 230), (margen_x + 150, 38, 66, 16), border_radius=3)
        pantalla.blit(f_badge.render("ULTIMATE", True, (15, 20, 25)), (margen_x + 155, 38))
        # Gamerscore
        pygame.draw.circle(pantalla, GRIS_TEXTO, (margen_x + 62, 66), 7)
        pantalla.blit(f_badge.render("G", True, FONDO_SERIES), (margen_x + 58, 58))
        pantalla.blit(f_tile_sm.render("21,337", True, GRIS_TEXTO), (margen_x + 74, 56))
        # 5 Botones circulares centrales estilo Series X
        iconos_centro = ["III", "BOX", "GP", "Q", "*"]
        inicio_ic = (ancho // 2) - (len(iconos_centro) * 56) // 2
        for idx_ic, lbl_ic in enumerate(iconos_centro):
            cx_ic = inicio_ic + idx_ic * 58 + 20
            pygame.draw.circle(pantalla, PILL_BG, (cx_ic, 54), 20)
            txt_ic = f_badge.render(lbl_ic, True, BLANCO)
            pantalla.blit(txt_ic, (cx_ic - txt_ic.get_width() // 2, 46))

        hora_ampm = datetime.now().strftime("%I:%M %p").lower()
        txt_reloj = f_reloj.render(hora_ampm, True, BLANCO)
        pantalla.blit(txt_reloj, (ancho - margen_x - txt_reloj.get_width(), 42))
        col_red = VERDE_NEON if online else (220, 70, 70)
        pygame.draw.circle(pantalla, col_red, (ancho - margen_x - txt_reloj.get_width() - 22, 54), 6)

        base_y_fila1 = int(alto * 0.62)
        size_big, size_sm, gap, cursor_x = 215, 148, 18, margen_x
        for offset in range(len(fila_superior)):
            idx = (sel_sup + offset) % len(fila_superior)
            item = fila_superior[idx]
            if offset == 0:
                w, h = size_big, size_big + 36
                x, y = cursor_x, base_y_fila1 - h
                rect = pygame.Rect(x, y, w, h)
                pygame.draw.rect(pantalla, TARJETA_BG, rect, border_radius=8)
                if item["cover"]: pantalla.blit(pygame.transform.smoothscale(item["cover"], (w, size_big)), (x, y))
                else:
                    pygame.draw.rect(pantalla, item["color"], (x, y, w, size_big), border_top_left_radius=8, border_top_right_radius=8)
                    pygame.draw.circle(pantalla, BLANCO, (x + w // 2, y + size_big // 2), 34, 3)
                pantalla.blit(f_tile_big.render(item["titulo"][:18], True, BLANCO), (x + 12, y + size_big + 6))
                if fila_activa == 0: pygame.draw.rect(pantalla, VERDE_NEON, rect.inflate(8, 8), 4, border_radius=11)
                cursor_x += w + gap
            else:
                if cursor_x > ancho - margen_x: break
                w, h = size_sm, size_sm
                x, y = cursor_x, base_y_fila1 - h
                rect = pygame.Rect(x, y, w, h)
                pygame.draw.rect(pantalla, TARJETA_BG, rect, border_radius=8)
                if item["cover"]: pantalla.blit(pygame.transform.smoothscale(item["cover"], (w, h)), (x, y))
                else:
                    pygame.draw.rect(pantalla, item["color"], rect, border_radius=8)
                    txt_s = f_tile_sm.render(item["titulo"][:12], True, BLANCO)
                    pantalla.blit(txt_s, (x + (w - txt_s.get_width()) // 2, y + h // 2 - 10))
                cursor_x += w + gap
        y_fila2 = base_y_fila1 + 24
        h_bot = int(alto * 0.25)
        w_bot = (ancho - (margen_x * 2) - (gap * 3)) // 4
        for i, card in enumerate(fila_inferior):
            x = margen_x + i * (w_bot + gap)
            rect = pygame.Rect(x, y_fila2, w_bot, h_bot)
            pygame.draw.rect(pantalla, TARJETA_BG, rect, border_radius=8)
            if card["cover"]: pantalla.blit(pygame.transform.smoothscale(card["cover"], (w_bot, h_bot)), (x, y_fila2))
            else:
                pygame.draw.rect(pantalla, card["color"], rect, border_radius=8)
                pygame.draw.rect(pantalla, BLANCO, (x + w_bot // 2 - 18, y_fila2 + h_bot // 2 - 24, 36, 26), 2, border_radius=4)
            pygame.draw.rect(pantalla, (18, 22, 26), (x, y_fila2 + h_bot - 42, w_bot, 42), border_bottom_left_radius=8, border_bottom_right_radius=8)
            pantalla.blit(f_card_bot.render(card["titulo"], True, BLANCO), (x + 14, y_fila2 + h_bot - 34))
            if card["tag"]:
                pygame.draw.rect(pantalla, (240, 240, 240), (x + 12, y_fila2 + 12, 84, 20), border_radius=4)
                pantalla.blit(f_badge.render(card["tag"], True, (15, 20, 25)), (x + 18, y_fila2 + 14))
            if fila_activa == 1 and sel_inf == i: pygame.draw.rect(pantalla, VERDE_NEON, rect.inflate(8, 8), 4, border_radius=11)

        if notificacion_texto:
            wt, ht = 440, 50
            xt, yt = (ancho - wt) // 2, 92
            pygame.draw.rect(pantalla, (24, 30, 36), (xt, yt, wt, ht), border_radius=25)
            pygame.draw.rect(pantalla, VERDE_NEON, (xt, yt, wt, ht), 3, border_radius=25)
            ang = tiempo * 8
            cxt, cyt = xt + 30, yt + 25
            pygame.draw.circle(pantalla, VERDE_XBOX, (cxt, cyt), 11, 3)
            pygame.draw.circle(pantalla, VERDE_NEON, (int(cxt + math.cos(ang) * 9), int(cyt + math.sin(ang) * 9)), 4)
            pantalla.blit(f_user.render(notificacion_texto, True, BLANCO), (xt + 54, yt + 13))

        for e in pygame.event.get():
            if e.type == pygame.QUIT: ejecutando = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RIGHT:
                    if fila_activa == 0: sel_sup = (sel_sup + 1) % len(fila_superior)
                    else: sel_inf = (sel_inf + 1) % len(fila_inferior)
                    snd_move.play()
                elif e.key == pygame.K_LEFT:
                    if fila_activa == 0: sel_sup = (sel_sup - 1) % len(fila_superior)
                    else: sel_inf = (sel_inf - 1) % len(fila_inferior)
                    snd_move.play()
                elif e.key == pygame.K_DOWN and fila_activa == 0: fila_activa = 1; snd_move.play()
                elif e.key == pygame.K_UP and fila_activa == 1: fila_activa = 0; snd_move.play()
                elif e.key == pygame.K_RETURN:
                    snd_select.play()
                    if fila_activa == 0: fila_superior[sel_sup]["accion"]()
                    else: fila_inferior[sel_inf]["accion"]()
            elif e.type == pygame.JOYBUTTONDOWN and e.button == 0:
                snd_select.play()
                if fila_activa == 0: fila_superior[sel_sup]["accion"]()
                else: fila_inferior[sel_inf]["accion"]()

        pygame.display.flip()
    pygame.quit()
if __name__ == "__main__": main()
