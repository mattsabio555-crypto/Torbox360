import pygame, struct, io

pygame.init()
surf = pygame.Surface((256, 256), pygame.SRCALPHA)
pygame.draw.circle(surf, (28, 32, 36, 255), (128, 128), 118)
pygame.draw.circle(surf, (58, 214, 58, 255), (128, 128), 118, 14)
pygame.draw.circle(surf, (16, 124, 16, 255), (128, 128), 96, 8)
pygame.draw.line(surf, (58, 214, 58, 255), (68, 68), (188, 188), 26)
pygame.draw.line(surf, (58, 214, 58, 255), (188, 68), (68, 188), 26)

buf = io.BytesIO()
pygame.image.save(surf, buf, "PNG")
png_data = buf.getvalue()

# Cabecera oficial ICO (1 imagen PNG de 256x256 incrustada)
header = struct.pack("<HHHBBBBHHII", 0, 1, 1, 0, 0, 0, 0, 1, 32, len(png_data), 22)
with open("torbox.ico", "wb") as f:
    f.write(header + png_data)
print("¡torbox.ico creado con Pygame!")
