"""
Общая тема оформления ShahZodik Launcher: палитра (светлая, тёмная), шрифты, цвета сервисов.
Цвета заданы парами (светлая тема, тёмная тема) — при смене темы всё перекрашивается автоматически.
"""

import customtkinter as ctk

FONT = "Segoe UI"
MONO = "Consolas"

BG = ("#F3F4F6", "#0E1014")
SURFACE = ("#FFFFFF", "#161920")
SURFACE_2 = ("#ECEEF2", "#1E222B")
BORDER = ("#DDE0E6", "#272C37")
TEXT = ("#14171F", "#E7E9EE")
MUTED = ("#6B7280", "#8B93A1")
OK = ("#16A34A", "#4ADE80")
WARN = ("#B45309", "#FBBF24")
ERR = ("#DC2626", "#F87171")
ON_ACCENT = "#111318"
HOVER_BG = ("#E3E6EC", "#272D3A")     # спокойная подсветка кнопок при наведении

# (ключ, название вкладки, цвет акцента)
SERVICES = [
    ("yandex", "Яндекс", "#F5B700"),
    ("google", "Google", "#E5534B"),
    ("bing", "Bing", "#2F81F7"),
    ("other", "Другие", "#8B5CF6"),
]
ACCENTS = {key: color for key, _, color in SERVICES}


def font(size=13, weight="normal", family=FONT, slant="roman"):
    return ctk.CTkFont(family=family, size=size, weight=weight, slant=slant)


def darken(hex_color, factor=0.15):
    """Затемняет цвет на указанный фактор"""
    hex_color = hex_color.lstrip("#")
    rgb = tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    d = tuple(max(0, int(c * (1 - factor))) for c in rgb)
    return f"#{d[0]:02x}{d[1]:02x}{d[2]:02x}"


def accent_text(accent):
    """Цвет текста в цвет сервиса: в тёмной теме — сам акцент, в светлой — тёмный оттенок (читается на белом)"""
    return (darken(accent, 0.40), accent)