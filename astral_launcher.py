#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ASTRAL LAUNCHER — Modern OLED Edition (v4.0)
============================================
Полностью рабочий одиночный скрипт Minecraft-лаунчера:
  • Современный космический OLED-дизайн (#06060B, золото #F0C254, аметист #9D7BFF)
  • Анимированное звёздное небо с падающими звёздами и мягким сиянием
  • Встроенный генератор OLED-ресурспака (Astral_OLED_v3.zip, 9-slice, 0% потери FPS)
  • Встроенный конструктор PvP-визуалов (Astral_Visual_Client.zip, без PIL!)
  • Автоподхват мода PvP Vision 1.0.0 (для Fabric 1.21.11)
  • Быстрая параллельная загрузка ресурсов Minecraft (без зависания на 98%)
  • Автоустановка Temurin Java (Adoptium API) с таймаутами и повторами
  • Быстрая установка Fabric через meta.fabricmc.net + моды с Modrinth (Sodium, Lithium и др.)
  • Встроенный музыкальный плеер: 3 процедурных трека + поддержка .mp3/.wav/.mp4/.m4a/.ogg
  • Вкладка просмотра last_launch.log и быстрых настроек оптимизации

Зависимости:
  pip install requests minecraft-launcher-lib
"""

import base64
import hashlib
import json
import math
import os
import platform
import queue
import random
import shutil
import struct
import subprocess
import sys
import tarfile
import threading
import time
import uuid
import wave
import webbrowser
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

# ───────────────────────── Проверка внешних библиотек ─────────────────────────
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    requests = None
    HAS_REQUESTS = False

try:
    import minecraft_launcher_lib as mclib
    HAS_MCLIB = True
except ImportError:
    mclib = None
    HAS_MCLIB = False

if os.name == "nt":
    try:
        import winsound
    except ImportError:
        winsound = None
else:
    winsound = None


# ───────────────────────── Пути и константы ─────────────────────────
APP_NAME = "ASTRAL LAUNCHER"
APP_VERSION = "4.0 OLED"

HOME_DIR = Path.home()
DATA_DIR = HOME_DIR / ".astral_launcher"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CFG_FILE = DATA_DIR / "config.json"
MODS_CACHE = DATA_DIR / "mods_cache.json"
MUSIC_CACHE_DIR = DATA_DIR / "audio"
MUSIC_CACHE_DIR.mkdir(parents=True, exist_ok=True)

if os.name == "nt":
    _appdata = os.environ.get("APPDATA") or str(HOME_DIR)
    GAME_DIR = Path(_appdata) / ".astral_minecraft"
else:
    GAME_DIR = HOME_DIR / ".astral_minecraft"

LAUNCH_LOG = GAME_DIR / "last_launch.log"

SCRIPT_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
ASSETS_DIR = SCRIPT_DIR / "assets"

FPS_MODS = [
    "sodium",
    "sodium-extra",
    "lithium",
    "immediatelyfast",
    "modernfix",
    "ferrite-core",
    "entityculling",
    "modmenu",
    "appleskin",
]

PVP_VISUAL_MODS = [
    "entity-texture-features-fabric",
    "continuity",
]

POPULAR_VERSIONS = [
    "1.21.11",
    "1.21.4",
    "1.21.1",
    "1.21",
    "1.20.4",
    "1.20.1",
    "1.19.4",
    "1.18.2",
    "1.16.5",
    "1.12.2",
    "1.8.9",
]

DEFAULT_CFG = {
    "nick": "AstralPlayer",
    "mc": "1.21.11",
    "loader": "Fabric",
    "ram": 4,
    "render": 6,
    "jvm": "balanced",
    "fps": True,
    "oled": True,
    "pvp_visuals": True,
    "recheck": False,
    "server": "",
    "world": "",
    "visual_sel": {
        "sword": 0,
        "fire": 0,
        "crosshair": 0,
        "totem": 0,
        "hearts": 0,
        "glass": 0,
    },
    "music_path": "",
    "music_track": 0,
    "music_vol": 45,
    "music_muted": False,
}

# HTTP Session с безопасными таймаутами
if HAS_REQUESTS:
    SESSION = requests.Session()
    SESSION.headers.update({"User-Agent": "AstralLauncher/4.0 (Python)"})
else:
    SESSION = None


# ───────────────────────── Палитра OLED × Astral ─────────────────────────
C = {
    "bg": "#050509",          # Глубокий OLED-чёрный
    "bg_side": "#090A12",     # Панель навигации
    "card": "#0E101C",        # Карточки
    "card_hi": "#141728",     # Наведение на карточку
    "card_sel": "#18142C",    # Выбранная карточка
    "border": "#22253A",      # Тонкая рамка
    "border_hi": "#4A3F7A",   # Подсвеченная рамка
    "gold": "#F0C254",        # Главный акцент Astral Gold
    "gold_hi": "#FFD775",     # Светлое золото hover
    "gold_dim": "#8A6D29",    # Приглушённое золото
    "violet": "#9D7BFF",      # Небула-фиолетовый
    "violet_dim": "#58429C",
    "mint": "#3CE8B5",        # Статус OK / готово
    "danger": "#FF5E7E",      # Ошибки
    "text": "#F2F3FA",        # Основной текст
    "muted": "#8A8FA8",       # Вторичный текст
    "dim": "#555A75",         # Подписи
}

FONT_UI = "Segoe UI" if os.name == "nt" else ("SF Pro Text" if sys.platform == "darwin" else "DejaVu Sans")


# ───────────────────────── Работа с конфигом ─────────────────────────
def load_cfg():
    cfg = dict(DEFAULT_CFG)
    cfg["visual_sel"] = dict(DEFAULT_CFG["visual_sel"])
    try:
        if CFG_FILE.exists():
            raw = json.loads(CFG_FILE.read_text("utf-8"))
            if isinstance(raw, dict):
                vis = raw.get("visual_sel")
                cfg.update(raw)
                if isinstance(vis, dict):
                    cfg["visual_sel"] = vis
    except Exception:
        pass
    return cfg


def save_cfg(cfg):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CFG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def load_mods_cache():
    try:
        if MODS_CACHE.exists():
            return json.loads(MODS_CACHE.read_text("utf-8"))
    except Exception:
        pass
    return {}


def save_mods_cache(data):
    try:
        MODS_CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    except Exception:
        pass


def mc_tuple(mc):
    try:
        parts = [int(x) for x in str(mc).split(".")[:3]]
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts)
    except Exception:
        return (1, 20, 0)


def write_kv(path, updates, sep=":"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    if path.exists():
        try:
            lines = path.read_text("utf-8", errors="ignore").splitlines()
        except Exception:
            lines = []
    done = set()
    out = []
    for line in lines:
        if sep in line:
            k = line.split(sep, 1)[0].strip()
            if k in updates:
                out.append(f"{k}{sep}{updates[k]}")
                done.add(k)
                continue
        out.append(line)
    for k, v in updates.items():
        if k not in done:
            out.append(f"{k}{sep}{v}")
    path.write_text("\n".join(out) + "\n", "utf-8")


# ───────────────────────── Чистый Python PNG-генератор (без PIL) ─────────────────────────
def _png_chunk(tag, data):
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _encode_png(w, h, rgba_bytes):
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba_bytes[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _solid_png(w, h, rgba):
    return _encode_png(w, h, bytes(rgba) * (w * h))


def _framed_png(w, h, fill, border, bw=1, inner=None):
    buf = bytearray(bytes(fill) * (w * h))
    br = bytes(border)
    inr = bytes(inner) if inner else None
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            if x < bw or y < bw or x >= w - bw or y >= h - bw:
                buf[i:i + 4] = br
            elif inr and (x == bw or y == bw or x == w - bw - 1 or y == h - bw - 1):
                buf[i:i + 4] = inr
    return _encode_png(w, h, buf)


def _starry_sky_png(size=128):
    rng = random.Random(42)
    buf = bytearray(b"\x00\x00\x00\xff" * (size * size))
    for _ in range(int(size * size * 0.015)):
        x = rng.randrange(size)
        y = rng.randrange(size)
        c = rng.choice([
            (255, 255, 255, 255),
            (240, 194, 84, 255),
            (185, 158, 255, 255),
            (130, 165, 255, 255),
        ])
        i = (y * size + x) * 4
        buf[i:i + 4] = bytes(c)
    return _encode_png(size, size, buf)


class _PvPCanvas:
    """Минимальный RGBA-холст для процедурных Minecraft-текстур."""
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 4)

    def px(self, x, y, rgba):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 4
            self.buf[i:i + 4] = bytes(rgba)

    def rect(self, x0, y0, x1, y1, rgba):
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                self.px(x, y, rgba)

    def line(self, x0, y0, x1, y1, rgba):
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            self.px(x0, y0, rgba)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def to_png(self):
        return _encode_png(self.w, self.h, self.buf)


# ───────────────────────── Спрайты PvP Visual Client ─────────────────────────
def _draw_compact_sword(cv, blade_col, edge_col, hilt_col):
    # Короткий PvP-меч для лучшего обзора
    for k in range(3, 12):
        cv.px(k, 15 - k, blade_col)
        cv.px(k, 14 - k, edge_col)
        cv.px(k + 1, 15 - k, edge_col)
    cv.px(12, 3, edge_col)
    # Гарда
    cv.line(2, 10, 5, 13, hilt_col)
    cv.line(3, 10, 6, 13, (60, 48, 80, 255))
    # Рукоять
    cv.line(1, 14, 3, 12, (90, 60, 35, 255))
    cv.px(1, 14, hilt_col)


def _draw_low_fire(cv, col_main, col_tip):
    w, h = cv.w, cv.h
    for x in range(w):
        wave_h = int(3 + 2.5 * math.sin(x * 0.9) + (x % 3 == 0))
        for y in range(h - wave_h, h):
            ratio = (h - y) / max(1, wave_h)
            c = col_tip if ratio > 0.65 else col_main
            cv.px(x, y, c)


def _draw_crosshair(cv, style, col):
    cx = cv.w // 2
    cy = cv.h // 2
    if style == "dot":
        cv.rect(cx - 1, cy - 1, cx, cy, col)
    elif style == "thin":
        cv.line(cx - 3, cy, cx - 1, cy, col)
        cv.line(cx + 1, cy, cx + 3, cy, col)
        cv.line(cx, cy - 3, cx, cy - 1, col)
        cv.line(cx, cy + 1, cx, cy + 3, col)
    else:
        cv.line(cx - 4, cy, cx + 4, cy, col)
        cv.line(cx, cy - 4, cx, cy + 4, col)
        cv.px(cx, cy, (0, 0, 0, 0))


def _draw_totem(cv, body, eyes):
    # Голова
    cv.rect(5, 2, 10, 6, body)
    cv.px(6, 4, eyes)
    cv.px(9, 4, eyes)
    # Руки / крылья
    cv.rect(2, 7, 13, 8, body)
    # Тело
    cv.rect(6, 7, 9, 13, body)
    cv.rect(5, 11, 10, 12, (200, 150, 45, 255))


def _draw_heart(cv, fill, hi, outline=(25, 15, 30, 255)):
    mask = [
        ".XX.XX.",
        "XOOXOXX",
        "XOOOOOX",
        "XOOOOOX",
        ".XOOOX.",
        "..XOX..",
        "...X...",
    ]
    for y, row in enumerate(mask):
        for x, ch in enumerate(row):
            if ch == "X":
                cv.px(x + 1, y + 1, outline)
            elif ch == "O":
                cv.px(x + 1, y + 1, hi if (x in (2, 3) and y in (1, 2)) else fill)


def _draw_glass(cv, tint, edge):
    cv.rect(0, 0, cv.w - 1, cv.h - 1, tint)
    for i in range(cv.w):
        cv.px(i, 0, edge)
        cv.px(i, cv.h - 1, edge)
        cv.px(0, i, edge)
        cv.px(cv.w - 1, i, edge)


VISUAL_CATEGORIES = [
    {
        "id": "sword",
        "name": "Короткие PvP-мечи",
        "desc": "Компактное лезвие не закрывает обзор в бою",
        "v": [
            ("Аметист × Золото", [
                ("item/netherite_sword", 16, 16, lambda c: _draw_compact_sword(c, (157, 123, 255, 255), (240, 194, 84, 255), (240, 194, 84, 255)), None),
                ("item/diamond_sword", 16, 16, lambda c: _draw_compact_sword(c, (88, 224, 255, 255), (200, 248, 255, 255), (157, 123, 255, 255)), None),
            ]),
            ("Неон Минт", [
                ("item/netherite_sword", 16, 16, lambda c: _draw_compact_sword(c, (60, 232, 181, 255), (205, 255, 238, 255), (240, 194, 84, 255)), None),
                ("item/diamond_sword", 16, 16, lambda c: _draw_compact_sword(c, (60, 232, 181, 255), (255, 255, 255, 255), (25, 95, 80, 255)), None),
            ]),
            ("Золотой Клинок", [
                ("item/netherite_sword", 16, 16, lambda c: _draw_compact_sword(c, (240, 194, 84, 255), (255, 242, 190, 255), (157, 123, 255, 255)), None),
                ("item/diamond_sword", 16, 16, lambda c: _draw_compact_sword(c, (255, 215, 110, 255), (255, 250, 220, 255), (130, 95, 30, 255)), None),
            ]),
        ],
    },
    {
        "id": "fire",
        "name": "Низкий огонь (Low Fire)",
        "desc": "Пламя снижено до 25% экрана при горении",
        "v": [
            ("Огненный Золотой", [
                ("block/fire_0", 16, 16, lambda c: _draw_low_fire(c, (255, 120, 30, 210), (255, 215, 85, 220)), None),
                ("block/fire_1", 16, 16, lambda c: _draw_low_fire(c, (255, 145, 35, 210), (255, 235, 120, 220)), None),
            ]),
            ("Космический Фиол", [
                ("block/fire_0", 16, 16, lambda c: _draw_low_fire(c, (125, 75, 255, 200), (225, 180, 255, 210)), None),
                ("block/fire_1", 16, 16, lambda c: _draw_low_fire(c, (145, 95, 255, 200), (240, 210, 255, 210)), None),
            ]),
        ],
    },
    {
        "id": "crosshair",
        "name": "Прицел (Crosshair)",
        "desc": "Чёткий контрастный прицел для PvP",
        "v": [
            ("Тонкий Золотой", [
                ("gui/sprites/hud/crosshair", 15, 15, lambda c: _draw_crosshair(c, "thin", (240, 194, 84, 255)), None),
            ]),
            ("Точка Минт", [
                ("gui/sprites/hud/crosshair", 15, 15, lambda c: _draw_crosshair(c, "dot", (60, 232, 181, 255)), None),
            ]),
            ("Крест Белый", [
                ("gui/sprites/hud/crosshair", 15, 15, lambda c: _draw_crosshair(c, "gap", (255, 255, 255, 240)), None),
            ]),
        ],
    },
    {
        "id": "totem",
        "name": "Тотем бессмертия",
        "desc": "Компактный стилизованный тотем в левой руке",
        "v": [
            ("Astral Gold", [
                ("item/totem_of_undying", 16, 16, lambda c: _draw_totem(c, (240, 194, 84, 255), (157, 123, 255, 255)), None),
            ]),
            ("Изумрудный", [
                ("item/totem_of_undying", 16, 16, lambda c: _draw_totem(c, (60, 232, 181, 255), (255, 255, 255, 255)), None),
            ]),
        ],
    },
    {
        "id": "hearts",
        "name": "Сердечки HUD",
        "desc": "Чистые контрастные сердца здоровья",
        "v": [
            ("Неон Розовый", [
                ("gui/sprites/hud/heart/full", 9, 9, lambda c: _draw_heart(c, (255, 72, 125, 255), (255, 175, 200, 255)), None),
            ]),
            ("Аметист", [
                ("gui/sprites/hud/heart/full", 9, 9, lambda c: _draw_heart(c, (157, 123, 255, 255), (225, 205, 255, 255)), None),
            ]),
        ],
    },
    {
        "id": "glass",
        "name": "Чистое стекло",
        "desc": "Убирает шумные блики с прозрачного стекла",
        "v": [
            ("Ультра-прозрачное", [
                ("block/glass", 16, 16, lambda c: _draw_glass(c, (0, 0, 0, 0), (195, 215, 255, 165)), None),
                ("block/tinted_glass", 16, 16, lambda c: _draw_glass(c, (0, 0, 0, 150), (157, 123, 255, 210)), None),
            ]),
            ("Золотая рамка", [
                ("block/glass", 16, 16, lambda c: _draw_glass(c, (0, 0, 0, 0), (240, 194, 84, 185)), None),
                ("block/tinted_glass", 16, 16, lambda c: _draw_glass(c, (0, 0, 0, 155), (240, 194, 84, 220)), None),
            ]),
        ],
    },
]

VISUAL_CAT_MAP = {c["id"]: c for c in VISUAL_CATEGORIES}


# ───────────────────────── Сборка ресурс-паков и конфигов ─────────────────────────
def build_visual_pack(sel):
    """Собирает Astral_Visual_Client.zip из выбранных PvP-визуалов (0% потери FPS)."""
    pack = GAME_DIR / "resourcepacks" / "Astral_Visual_Client.zip"
    if not sel:
        if pack.exists():
            try:
                pack.unlink()
            except Exception:
                pass
        return None, 0
    pack.parent.mkdir(parents=True, exist_ok=True)
    meta = json.dumps({
        "pack": {
            "pack_format": 34,
            "supported_formats": [4, 99],
            "description": "Astral Visual Client (PvP, 0% потери FPS)",
        }
    }, ensure_ascii=False).encode("utf-8")
    tmp = pack.with_suffix(".part")
    count = 0
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.mcmeta", meta)
        for cid, vidx in sel.items():
            cat = VISUAL_CAT_MAP.get(cid)
            if not cat:
                continue
            try:
                sprites = cat["v"][int(vidx)][1]
            except Exception:
                continue
            for path, w, h, fn, mcmeta in sprites:
                cv = _PvPCanvas(w, h)
                fn(cv)
                full = f"assets/minecraft/textures/{path}.png"
                zf.writestr(full, cv.to_png())
                if mcmeta:
                    zf.writestr(full + ".mcmeta", json.dumps(mcmeta).encode("utf-8"))
                count += 1
    if count == 0:
        tmp.unlink(missing_ok=True)
        return None, 0
    tmp.replace(pack)
    return pack.name, count


def ensure_oled_pack():
    """Создаёт OLED-ресурспак (9-slice): чёрный #000000, золотые рамки, звёздное небо."""
    pack = GAME_DIR / "resourcepacks" / "Astral_OLED_v3.zip"
    if pack.exists():
        return pack.name
    pack.parent.mkdir(parents=True, exist_ok=True)
    meta = json.dumps({
        "pack": {
            "pack_format": 34,
            "supported_formats": [4, 99],
            "description": "Astral OLED Deep Black & Gold UI (0% FPS loss)",
        }
    }, ensure_ascii=False).encode("utf-8")
    ns_box = json.dumps({"gui": {"scaling": {"type": "nine_slice", "width": 200, "height": 20, "border": 3}}}).encode("utf-8")
    ns_hdl = json.dumps({"gui": {"scaling": {"type": "nine_slice", "width": 8, "height": 20, "border": 2}}}).encode("utf-8")
    black_png = _solid_png(16, 16, (0, 0, 0, 255))
    clear_png = _solid_png(16, 16, (0, 0, 0, 0))
    starry_png = _starry_sky_png(128)
    btn_dark = _framed_png(200, 20, (6, 4, 14, 235), (135, 105, 43, 255), 1, (26, 20, 44, 235))
    btn_gold = _framed_png(200, 20, (20, 14, 34, 245), (240, 194, 84, 255), 1, (160, 120, 42, 245))
    btn_dis = _framed_png(200, 20, (4, 3, 10, 180), (45, 36, 70, 200), 1)
    fld_dark = _framed_png(200, 20, (4, 3, 10, 245), (90, 70, 140, 255), 1)
    fld_hi = _framed_png(200, 20, (8, 6, 18, 250), (240, 194, 84, 255), 1)
    hdl_dark = _framed_png(8, 20, (30, 22, 54, 255), (185, 158, 255, 255), 1)
    hdl_hi = _framed_png(8, 20, (50, 36, 80, 255), (240, 194, 84, 255), 1)
    hotbar_bg = _framed_png(182, 22, (0, 0, 0, 220), (135, 105, 43, 255), 1)
    hotbar_sel = _framed_png(24, 24, (0, 0, 0, 0), (240, 194, 84, 255), 2)
    exp_bg = _framed_png(182, 5, (0, 0, 0, 210), (45, 36, 70, 220), 1)
    exp_fg = _solid_png(182, 5, (240, 194, 84, 255))
    tmp = pack.with_suffix(".part")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.mcmeta", meta)
        zf.writestr("assets/minecraft/textures/gui/options_background.png", black_png)
        zf.writestr("assets/minecraft/textures/gui/menu_background.png", black_png)
        zf.writestr("assets/minecraft/textures/gui/inworld_menu_background.png", _solid_png(16, 16, (0, 0, 0, 185)))
        zf.writestr("assets/minecraft/textures/gui/header_separator.png", _solid_png(16, 2, (135, 105, 43, 255)))
        zf.writestr("assets/minecraft/textures/gui/footer_separator.png", _solid_png(16, 2, (135, 105, 43, 255)))
        zf.writestr("assets/minecraft/textures/environment/end_sky.png", starry_png)
        zf.writestr("assets/minecraft/textures/misc/vignette.png", clear_png)
        for name, img, mcmeta in (
            ("widget/button", btn_dark, ns_box),
            ("widget/button_highlighted", btn_gold, ns_box),
            ("widget/button_disabled", btn_dis, ns_box),
            ("widget/text_field", fld_dark, ns_box),
            ("widget/text_field_highlighted", fld_hi, ns_box),
            ("widget/slider", fld_dark, ns_box),
            ("widget/slider_highlighted", fld_hi, ns_box),
            ("widget/slider_handle", hdl_dark, ns_hdl),
            ("widget/slider_handle_highlighted", hdl_hi, ns_hdl),
        ):
            zf.writestr(f"assets/minecraft/textures/gui/sprites/{name}.png", img)
            zf.writestr(f"assets/minecraft/textures/gui/sprites/{name}.png.mcmeta", mcmeta)
        zf.writestr("assets/minecraft/textures/gui/sprites/hud/hotbar.png", hotbar_bg)
        zf.writestr("assets/minecraft/textures/gui/sprites/hud/hotbar_selection.png", hotbar_sel)
        zf.writestr("assets/minecraft/textures/gui/sprites/hud/experience_bar_background.png", exp_bg)
        zf.writestr("assets/minecraft/textures/gui/sprites/hud/experience_bar_progress.png", exp_fg)
    tmp.replace(pack)
    return pack.name


def write_perf_configs(fps_on, oled_on):
    """Записывает конфиги Sodium / Sodium Extra / ModernFix / ImmediatelyFast."""
    cfg_dir = GAME_DIR / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    if fps_on or oled_on:
        sodium_cfg = {
            "quality": {
                "weather_quality": "FAST" if fps_on else "DEFAULT",
                "leaves_quality": "FAST" if fps_on else "DEFAULT",
                "enable_vignette": False,
                "cloud_quality": "OFF" if fps_on else "DEFAULT",
                "enable_fog": not oled_on,
            },
            "performance": {
                "chunk_builder_threads": max(2, (os.cpu_count() or 4) - 2),
                "always_defer_chunk_updates": True,
                "use_block_face_culling": True,
                "use_entity_culling": True,
                "use_particle_culling": True,
                "animate_only_visible_textures": True,
                "use_fog_occlusion": True,
                "cpu_render_ahead_limit": 3,
            },
            "advanced": {
                "enable_memory_pooling": True,
                "allow_direct_memory_access": True,
                "use_no_error_gl_context": False,
            },
        }
        (cfg_dir / "sodium-options.json").write_text(json.dumps(sodium_cfg, indent=2), "utf-8")
        extra_cfg = {
            "render_settings": {
                "fog": False if (oled_on or fps_on) else True,
                "multi_dimension_fog_control": False,
                "clouds": False if fps_on else True,
            },
            "animation_settings": {"animation": not fps_on},
            "particle_settings": {
                "particles": not fps_on,
                "rain_splash": not fps_on,
                "explosion": not fps_on,
            },
            "detail_settings": {
                "rain_snow": not fps_on,
                "biome_colors": not fps_on,
                "sky_colors": not fps_on,
            },
        }
        (cfg_dir / "sodium-extra-options.json").write_text(json.dumps(extra_cfg, indent=2), "utf-8")
        if fps_on:
            (cfg_dir / "modernfix-mixins.properties").write_text(
                "mixin.perf.dynamic_resources=true\n"
                "mixin.perf.faster_item_rendering=true\n"
                "mixin.perf.thread_priorities=true\n",
                "utf-8",
            )
            (cfg_dir / "immediatelyfast.json").write_text(
                json.dumps({
                    "font_atlas_resizing": True,
                    "hud_batching": True,
                    "fast_text_lookup": True,
                    "fast_buffer_upload": True,
                }, indent=2),
                "utf-8",
            )


def jvm_args(ram_gb, preset):
    ram = max(1, int(ram_gb))
    base = [f"-Xmx{ram}G", f"-Xms{min(ram, 2)}G"]
    if preset == "low_latency":
        return base + [
            "-XX:+UseG1GC",
            "-XX:+ParallelRefProcEnabled",
            "-XX:MaxGCPauseMillis=50",
            "-XX:+UnlockExperimentalVMOptions",
            "-XX:+DisableExplicitGC",
            "-XX:+AlwaysPreTouch",
        ]
    if preset == "minimal":
        return base + ["-XX:+UseG1GC"]
    return base + [
        "-XX:+UseG1GC",
        "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent=20",
        "-XX:G1ReservePercent=20",
        "-XX:MaxGCPauseMillis=50",
        "-XX:G1HeapRegionSize=32M",
    ]


# ───────────────────────── Встроенный генератор музыки (WAV) ─────────────────────────
BUILTIN_TRACKS = [
    ("Космический эмбиент", "astral_ambient.wav", "space"),
    ("Ночной синтвейв", "astral_synth.wav", "synth"),
    ("Тихое пианино (Lo-Fi)", "astral_lofi.wav", "lofi"),
]


def ensure_builtin_track(idx=0):
    idx = idx % len(BUILTIN_TRACKS)
    _, fname, kind = BUILTIN_TRACKS[idx]
    out_path = MUSIC_CACHE_DIR / fname
    if out_path.exists() and out_path.stat().st_size > 10000:
        return out_path
    sr = 22050
    dur = 12.0
    n = int(sr * dur)
    frames = bytearray()
    if kind == "space":
        chords = [110.0, 130.81, 164.81, 196.0]
        for i in range(n):
            t = i / sr
            lfo = 0.55 + 0.45 * math.sin(2 * math.pi * t / dur)
            val = sum(math.sin(2 * math.pi * f * t * (1 + 0.002 * math.sin(t * 0.7))) for f in chords) / len(chords)
            val += 0.18 * math.sin(2 * math.pi * 329.63 * t) * (0.5 + 0.5 * math.sin(2 * math.pi * t / 6.0))
            s = int(max(-1.0, min(1.0, val * lfo * 0.35)) * 32767)
            frames.extend(struct.pack("<h", s))
    elif kind == "synth":
        notes = [146.83, 174.61, 220.0, 196.0]
        for i in range(n):
            t = i / sr
            step = int((t / dur) * 8) % len(notes)
            f = notes[step]
            env = 0.6 + 0.4 * math.sin(2 * math.pi * (t * 2.0))
            bass = 0.45 * math.sin(2 * math.pi * (f / 2) * t)
            lead = 0.35 * (2 * ((f * t) % 1.0) - 1) * 0.4
            pad = 0.2 * math.sin(2 * math.pi * f * 1.5 * t)
            s = int(max(-1.0, min(1.0, (bass + lead + pad) * env * 0.32)) * 32767)
            frames.extend(struct.pack("<h", s))
    else:
        notes = [261.63, 329.63, 392.0, 493.88, 392.0, 329.63]
        for i in range(n):
            t = i / sr
            beat = t % 2.0
            note_idx = int(t / 2.0) % len(notes)
            f = notes[note_idx]
            env = math.exp(-beat * 2.2)
            tone = math.sin(2 * math.pi * f * t) + 0.3 * math.sin(2 * math.pi * f * 2 * t)
            s = int(max(-1.0, min(1.0, tone * env * 0.38)) * 32767)
            frames.extend(struct.pack("<h", s))
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(frames))
    return out_path


class AudioPlayer:
    """Проигрыватель: winsound для WAV на Windows + WMPlayer.OCX для MP3/MP4/M4A/OGG."""
    def __init__(self):
        self.playing = False
        self.current_path = None
        self._wmp_proc = None

    def stop(self):
        self.playing = False
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        if self._wmp_proc is not None:
            try:
                self._wmp_proc.terminate()
            except Exception:
                pass
            self._wmp_proc = None

    def play(self, path, volume=45):
        self.stop()
        path = Path(path)
        if not path.exists():
            return False
        self.current_path = path
        ext = path.suffix.lower()
        if os.name == "nt":
            if ext == ".wav" and winsound is not None:
                try:
                    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
                    self.playing = True
                    return True
                except Exception:
                    pass
            if ext in (".mp3", ".mp4", ".m4a", ".aac", ".ogg", ".wav"):
                # Фоновое проигрывание через встроенный WMPlayer.OCX (без ffmpeg)
                safe = str(path).replace("'", "''")
                ps = (
                    f"$w = New-Object -ComObject WMPlayer.OCX; "
                    f"$w.settings.setMode('loop', $true); "
                    f"$w.settings.volume = {max(0, min(100, int(volume)))}; "
                    f"$w.URL = '{safe}'; "
                    f"$w.controls.play(); "
                    f"while ($true) {{ Start-Sleep -Seconds 2 }}"
                )
                try:
                    self._wmp_proc = subprocess.Popen(
                        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=0x08000000,
                    )
                    self.playing = True
                    return True
                except Exception:
                    return False
        return False


# ───────────────────────── Загрузка Minecraft, Fabric, Java и модов ─────────────────────────
def _retry(q, label, fn, attempts=4):
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as ex:
            if attempt == attempts - 1:
                raise
            if q is not None:
                q.put(("status", f"Повтор ({attempt + 2}/{attempts}) — {label}: {ex}"))
            time.sleep(1.0)


def _mc_java_major(mc):
    try:
        t = mc_tuple(mc)
        if t >= (26, 0, 0):
            return 25
        if t >= (1, 20, 5):
            return 21
        if t >= (1, 17, 0):
            return 17
        return 8
    except Exception:
        return 21


def _find_temurin_java(mc):
    major = _mc_java_major(mc)
    rt_dir = GAME_DIR / "runtime" / f"temurin-{major}"
    if not rt_dir.exists():
        return None
    exe_name = "javaw.exe" if os.name == "nt" else "java"
    for cand in rt_dir.rglob(exe_name):
        if cand.is_file():
            return str(cand)
    return None


def _install_temurin_java(mc, q=None):
    major = _mc_java_major(mc)
    os_name = "windows" if os.name == "nt" else "mac" if sys.platform == "darwin" else "linux"
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    url = f"https://api.adoptium.net/v3/binary/latest/{major}/ga/{os_name}/{arch}/jre/hotspot/normal/eclipse"
    rt_dir = GAME_DIR / "runtime" / f"temurin-{major}"
    rt_dir.parent.mkdir(parents=True, exist_ok=True)
    arc = rt_dir.with_suffix(".archive.part")
    tmp_dir = rt_dir.with_suffix(".extract_tmp")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    with SESSION.get(url, stream=True, timeout=(10, 30)) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        got = 0
        if q is not None and total > 0:
            q.put(("max", total))
        with open(arc, "wb") as fp:
            for chunk in r.iter_content(chunk_size=131072):
                if not chunk:
                    continue
                fp.write(chunk)
                got += len(chunk)
                if q is not None:
                    if total > 0:
                        q.put(("progress", got))
                        q.put(("status", f"Загрузка Java {major}: {got / 1048576:.1f} / {total / 1048576:.1f} МБ"))
                    else:
                        q.put(("status", f"Загрузка Java {major}: {got / 1048576:.1f} МБ"))
    if q is not None:
        q.put(("status", f"Распаковка Java {major}..."))
    if zipfile.is_zipfile(arc):
        with zipfile.ZipFile(arc, "r") as zf:
            zf.extractall(tmp_dir)
    else:
        with tarfile.open(arc, "r:*") as tf:
            tf.extractall(tmp_dir)
    arc.unlink(missing_ok=True)
    if rt_dir.exists():
        shutil.rmtree(rt_dir, ignore_errors=True)
    tmp_dir.replace(rt_dir)
    exe = _find_temurin_java(mc)
    if exe and os.name != "nt":
        os.chmod(exe, 0o755)
    return exe


def ensure_jvm_runtime(mc, d, cb, q=None):
    exe = _find_temurin_java(mc)
    if exe:
        return exe
    try:
        info = mclib.runtime.get_version_runtime_information(mc, d)
        if info and info.get("name"):
            exe = mclib.runtime.get_executable_path(info["name"], d)
            if exe and Path(exe).exists():
                return str(exe)
    except Exception:
        pass
    try:
        exe = _retry(q, "Java (Adoptium)", lambda: _install_temurin_java(mc, q))
        if exe and Path(exe).exists():
            return str(exe)
    except Exception:
        pass
    try:
        info = mclib.runtime.get_version_runtime_information(mc, d)
        if info and info.get("name"):
            _retry(q, "Java", lambda: mclib.runtime.install_jvm_runtime(info["name"], d, callback=cb))
            exe = mclib.runtime.get_executable_path(info["name"], d)
            if exe and Path(exe).exists():
                return str(exe)
    except Exception:
        pass
    return shutil.which("javaw") or shutil.which("java")


def fast_download_assets(mc, q=None):
    try:
        vjson = GAME_DIR / "versions" / mc / f"{mc}.json"
        if not vjson.exists():
            r = SESSION.get("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json", timeout=20)
            if r.status_code == 200:
                entry = next((v for v in r.json().get("versions", []) if v.get("id") == mc), None)
                if entry and entry.get("url"):
                    vj = SESSION.get(entry["url"], timeout=20)
                    if vj.status_code == 200:
                        vjson.parent.mkdir(parents=True, exist_ok=True)
                        vjson.write_bytes(vj.content)
        if not vjson.exists():
            return
        meta = json.loads(vjson.read_text("utf-8"))
        ai = meta.get("assetIndex")
        if not ai or not ai.get("id") or not ai.get("url"):
            return
        idx_path = GAME_DIR / "assets" / "indexes" / f"{ai['id']}.json"
        idx_path.parent.mkdir(parents=True, exist_ok=True)
        if not idx_path.exists():
            ir = SESSION.get(ai["url"], timeout=25)
            ir.raise_for_status()
            idx_path.write_bytes(ir.content)
        objs = json.loads(idx_path.read_text("utf-8")).get("objects", {})
        missing = []
        obj_root = GAME_DIR / "assets" / "objects"
        for info in objs.values():
            h = info.get("hash", "")
            if not h:
                continue
            dst = obj_root / h[:2] / h
            if not dst.exists() or (info.get("size") and dst.stat().st_size != info["size"]):
                missing.append((h, dst))
        if not missing:
            return
        total = len(missing)
        if q is not None:
            q.put(("max", total))
            q.put(("progress", 0))
            q.put(("status", f"Загрузка ресурсов: 0 / {total}"))
        done_cnt = 0
        lock = threading.Lock()

        def _fetch(item):
            nonlocal done_cnt
            h, dst = item
            dst.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://resources.download.minecraft.net/{h[:2]}/{h}"
            try:
                resp = SESSION.get(url, timeout=(8, 20))
                if resp.status_code == 200:
                    tmp = dst.with_suffix(".part")
                    tmp.write_bytes(resp.content)
                    tmp.replace(dst)
            except Exception:
                pass
            with lock:
                done_cnt += 1
                if q is not None and (done_cnt % 15 == 0 or done_cnt == total):
                    q.put(("progress", done_cnt))
                    q.put(("status", f"Загрузка ресурсов: {done_cnt} / {total}"))

        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(_fetch, missing))
    except Exception:
        pass


def find_installed(mc, kind):
    if not HAS_MCLIB:
        return None
    found = None
    try:
        for v in mclib.utils.get_installed_versions(str(GAME_DIR)):
            vid = v["id"]
            if kind == "Fabric" and vid.startswith("fabric-loader") and vid.endswith(mc):
                found = vid
            if kind == "Forge" and "forge" in vid.lower() and mc in vid:
                found = vid
    except Exception:
        pass
    return found


def install_fabric_fast(mc, d, cb):
    try:
        r = SESSION.get(f"https://meta.fabricmc.net/v2/versions/loader/{mc}", timeout=12)
        if r.status_code == 200 and r.json():
            lver = r.json()[0]["loader"]["version"]
            prof = SESSION.get(
                f"https://meta.fabricmc.net/v2/versions/loader/{mc}/{lver}/profile/json",
                timeout=12,
            )
            if prof.status_code == 200:
                vid = f"fabric-loader-{lver}-{mc}"
                vdir = GAME_DIR / "versions" / vid
                vdir.mkdir(parents=True, exist_ok=True)
                (vdir / f"{vid}.json").write_bytes(prof.content)
                mclib.install.install_minecraft_version(vid, d, callback=cb)
                return vid
    except Exception:
        pass
    mclib.fabric.install_fabric(mc, d, callback=cb)
    return find_installed(mc, "Fabric")


def is_version_ready(mc, loader):
    d = GAME_DIR / "versions"
    if loader == "Vanilla":
        vid = mc
        ok = (d / vid / f"{vid}.json").exists() and (d / vid / f"{vid}.jar").exists()
    else:
        vid = find_installed(mc, loader)
        ok = bool(vid and (d / vid / f"{vid}.json").exists())
    if not ok or not (d / vid / ".astral_ok").exists():
        return False, None
    if _find_temurin_java(mc):
        return True, vid
    return False, None


def find_pvpvision_file():
    mods_dir = GAME_DIR / "mods"
    for folder in (mods_dir, SCRIPT_DIR, HOME_DIR / "Downloads", HOME_DIR / "Desktop"):
        if folder.exists():
            found = sorted(folder.glob("pvpvision*.jar"))
            if found:
                return found[0]
    return None


def remove_embedded_visual_mods():
    """Убирает ранее встроенные astralpulse*.jar и astralvisual*.jar из mods/."""
    mods_dir = GAME_DIR / "mods"
    if not mods_dir.exists():
        return
    for pattern in ("astralpulse*.jar", "astralvisual*.jar"):
        for f in mods_dir.glob(pattern):
            try:
                f.unlink()
            except Exception:
                pass



# ───────────────────────── Автоподхват и ребрендинг локального HappyVisual (.jar) ─────────────────────────
def find_happyvisual_file():
    """Ищет HappyVisual*.jar или уже переименованный AstralVisual_HV.jar на диске."""
    mods_dir = GAME_DIR / "mods"
    patterns = ("AstralVisual_HV*.jar", "HappyVisual*.jar", "happyvisual*.jar")
    for folder in (mods_dir, SCRIPT_DIR, HOME_DIR / "Downloads", HOME_DIR / "Desktop"):
        if not folder.exists():
            continue
        for pat in patterns:
            found = sorted(folder.glob(pat))
            if found:
                return found[0]
    return None


def rebrand_happyvisual_jar(src_jar, dst_jar, new_name="Astral Visual"):
    """Безопасно переименовывает отображаемое имя в fabric.mod.json и lang/*.json (без поломки id и классов)."""
    src_jar = Path(src_jar)
    dst_jar = Path(dst_jar)
    dst_jar.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst_jar.with_suffix(".part")
    changed = 0
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            low = info.filename.lower()
            if info.filename == "fabric.mod.json":
                try:
                    meta = json.loads(data.decode("utf-8"))
                    meta["name"] = new_name
                    meta["description"] = f"{new_name} (Astral OLED Edition — настроено под максимум FPS)"
                    data = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
                    changed += 1
                except Exception:
                    pass
            elif low.startswith("assets/") and "/lang/" in low and low.endswith(".json"):
                try:
                    txt = data.decode("utf-8")
                    new_txt = txt.replace("HappyVisual", new_name).replace("Happy Visual", new_name)
                    if new_txt != txt:
                        data = new_txt.encode("utf-8")
                        changed += 1
                except Exception:
                    pass
            zout.writestr(info, data)
    tmp.replace(dst_jar)
    return changed


def ensure_happyvisual_mod(mc, loader, enabled=True):
    """Подключает локальный HappyVisual / AstralVisual_HV для Fabric 1.21.11 и убирает его на других версиях."""
    mods_dir = GAME_DIR / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    if not enabled or loader != "Fabric" or not str(mc).startswith("1.21.11"):
        for pat in ("AstralVisual_HV*.jar", "HappyVisual*.jar", "happyvisual*.jar"):
            for f in mods_dir.glob(pat):
                try:
                    f.unlink()
                except Exception:
                    pass
        return None
    # Если уже есть переименованная копия в mods/ — используем её
    rebranded = mods_dir / "AstralVisual_HV.jar"
    if rebranded.exists():
        return rebranded.name
    src = find_happyvisual_file()
    if not src:
        return None
    dst = mods_dir / src.name
    if src.resolve() != dst.resolve():
        shutil.copy2(src, dst)
    return dst.name


def ensure_pvpvision_mod(mc, loader):
    mods_dir = GAME_DIR / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    target = mods_dir / "pvpvision-1.0.0.jar"
    existing = sorted(mods_dir.glob("pvpvision*.jar"))
    if loader != "Fabric" or not mc.startswith("1.21.11"):
        for f in existing:
            try:
                f.unlink()
            except Exception:
                pass
        return False
    if target.exists():
        return True
    src = find_pvpvision_file()
    if src and src != target:
        shutil.copy2(src, target)
        return True
    return False


def install_mods_parallel(slugs, mc, q=None):
    mods_dir = GAME_DIR / "mods"
    mods_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    lock = threading.Lock()

    def _fetch_mod(slug):
        try:
            url = f"https://api.modrinth.com/v2/project/{slug}/version"
            params = {"loaders": '["fabric"]', "game_versions": json.dumps([mc])}
            r = SESSION.get(url, params=params, timeout=(8, 15))
            if r.status_code != 200 or not r.json():
                return
            ver = r.json()[0]
            files = ver.get("files") or []
            primary = next((f for f in files if f.get("primary")), files[0] if files else None)
            if not primary or not primary.get("url"):
                return
            fn = primary["filename"]
            dst = mods_dir / fn
            if not dst.exists():
                fr = SESSION.get(primary["url"], timeout=(8, 25))
                if fr.status_code == 200:
                    tmp = dst.with_suffix(".part")
                    tmp.write_bytes(fr.content)
                    tmp.replace(dst)
            with lock:
                downloaded.append(fn)
                if q is not None:
                    q.put(("status", f"Мод готов: {slug}"))
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_fetch_mod, slugs))
    return sorted(set(downloaded))


def launch_worker(q, nick, mc, loader, o, world=None, server=None):
    try:
        if not HAS_REQUESTS or not HAS_MCLIB:
            raise RuntimeError(
                "Не установлены библиотеки!\nВыполни в терминале:\npip install requests minecraft-launcher-lib"
            )
        d = str(GAME_DIR)
        GAME_DIR.mkdir(parents=True, exist_ok=True)

        def _on_status(t):
            if "java runtime" in str(t).lower():
                t = "Скачивание Java (финальные файлы)..."
            q.put(("status", str(t)))

        cb = {
            "setStatus": _on_status,
            "setProgress": lambda v: q.put(("progress", int(v))),
            "setMax": lambda v: q.put(("max", int(v))),
        }

        ready, vid = (False, None) if o.get("recheck") else is_version_ready(mc, loader)

        if ready and vid:
            q.put(("status", f"Быстрый запуск {vid}..."))
            q.put(("max", 100))
            q.put(("progress", 45))
            java_exe = ensure_jvm_runtime(mc, d, cb, q)
        else:
            fast_download_assets(mc, q)
            q.put(("status", f"Установка Minecraft {mc}..."))
            _retry(q, f"Minecraft {mc}", lambda: mclib.install.install_minecraft_version(mc, d, callback=cb))
            vid = mc
            if loader == "Fabric":
                q.put(("status", "Установка Fabric..."))
                q.put(("max", 100))
                q.put(("progress", 25))
                vid = _retry(q, "Fabric", lambda: install_fabric_fast(mc, d, cb))
            elif loader == "Forge":
                fv = mclib.forge.find_forge_version(mc)
                if not fv:
                    raise RuntimeError(f"Forge для {mc} не найден")
                q.put(("status", "Установка Forge..."))
                _retry(q, "Forge", lambda: mclib.forge.install_forge_version(fv, d, callback=cb))
                vid = find_installed(mc, "Forge")
            if not vid:
                raise RuntimeError("Не удалось найти установленную версию")

            q.put(("status", "Проверка Java..."))
            java_exe = ensure_jvm_runtime(mc, d, cb, q)
            marker = GAME_DIR / "versions" / vid / ".astral_ok"
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("ok", "utf-8")

        if not java_exe:
            raise RuntimeError("Java не найдена. Включи «Перепроверить файлы» или установи Java 17/21.")

        q.put(("max", 100))
        q.put(("progress", 60))

        remove_embedded_visual_mods()
        hv_name = ensure_happyvisual_mod(mc, loader, o.get("pvp_visuals", True))
        if hv_name:
            q.put(("status", f"Визуал подключён: {hv_name}"))

        pv_ok = ensure_pvpvision_mod(mc, loader)
        if pv_ok:
            q.put(("status", "PvP Vision 1.0.0 подключён!"))

        cache = load_mods_cache()
        slugs = (["fabric-api"] + FPS_MODS) if o["fps"] else ["fabric-api", "modmenu", "appleskin"]
        if o.get("pvp_visuals", True) and not pv_ok:
            for pm in PVP_VISUAL_MODS:
                if pm not in slugs:
                    slugs.append(pm)

        cache_key = f"{mc}|{loader}|{int(o['fps'])}|{int(o.get('pvp_visuals', True))}"
        cached = cache.get(cache_key)
        mods_dir = GAME_DIR / "mods"
        mods_ok = False
        if cached and cached.get("files") and cached.get("slugs") == slugs and not o.get("recheck"):
            mods_ok = all((mods_dir / fn).exists() for fn in cached["files"])

        if loader == "Fabric" and not mods_ok:
            for old_fn in cache.get("_managed_files", []):
                old_p = mods_dir / old_fn
                if old_p.exists():
                    try:
                        old_p.unlink()
                    except Exception:
                        pass
            q.put(("status", "Скачивание модов оптимизации (Sodium, Lithium...)..."))
            q.put(("progress", 72))
            files = install_mods_parallel(slugs, mc, q)
            if files:
                cache[cache_key] = {"files": files, "slugs": slugs}
                cache["_managed_files"] = sorted(set(files))
                save_mods_cache(cache)

        iris = GAME_DIR / "config" / "iris.properties"
        if iris.exists():
            write_kv(iris, {"enableShaders": "false"}, "=")

        write_perf_configs(o["fps"], o["oled"])

        upd = {}
        if o["fps"]:
            upd.update({
                "renderDistance": o["render"],
                "simulationDistance": min(o["render"], 2),
                "maxFps": 0,
                "enableVsync": "false",
                "graphicsMode": 0,
                "ao": 0,
                "clouds": "false",
                "renderClouds": "false",
                "particles": 2,
                "entityShadows": "false",
                "mipmapLevels": 0,
                "biomeBlendRadius": 0,
                "entityDistanceScaling": "0.5",
                "bobView": "false",
                "glintStrength": "0.5",
                "prioritizeChunkUpdates": 0,
                "telemetryOptInExtra": "false",
            })
        if o.get("pvp_visuals", True):
            upd.update({
                "damageTiltStrength": "0.0",
                "fovEffectScale": "0.0",
                "screenEffectScale": "0.5",
                "hideLightningFlashes": "true",
                "rawMouseInput": "true",
                "autoJump": "false",
                "attackIndicator": 1,
                "showSubtitles": "true",
                "glintStrength": "0.3",
                "glintSpeed": "0.0",
                "bobView": "false",
                "darkMojangStudiosBackground": "true",
            })

        rp_list = ["vanilla"]
        if o["oled"]:
            pack_name = ensure_oled_pack()
            upd.update({
                "gamma": "0.0",
                "darknessEffectScale": "1.0",
                "fovEffectScale": "0.0",
                "screenEffectScale": "0.5",
                "menuBackgroundBlurriness": 0,
            })
            rp_list.append(f"file/{pack_name}")

        vis_sel = o.get("visual_sel") or {}
        if vis_sel:
            vis_name, _ = build_visual_pack(vis_sel)
            if vis_name:
                rp_list.append(f"file/{vis_name}")

        upd["resourcePacks"] = json.dumps(rp_list)
        if upd:
            write_kv(GAME_DIR / "options.txt", upd, ":")

        q.put(("progress", 92))
        opts = {
            "username": nick,
            "uuid": str(uuid.uuid3(uuid.NAMESPACE_OID, "OfflinePlayer:" + nick)),
            "token": "",
            "executablePath": java_exe,
            "jvmArguments": jvm_args(o["ram"], o["jvm"]),
            "launcherName": "AstralLauncher",
        }
        cmd = mclib.command.get_minecraft_command(vid, d, opts)
        if world and mc_tuple(mc) >= (1, 20):
            cmd += ["--quickPlaySingleplayer", world]
        if server:
            host, _, port = server.partition(":")
            port = port or "25565"
            if mc_tuple(mc) >= (1, 20):
                cmd += ["--quickPlayMultiplayer", f"{host}:{port}"]
            else:
                cmd += ["--server", host, "--port", port]

        q.put(("status", "Запуск Minecraft..."))
        flags = 0x08000000 if os.name == "nt" else 0
        log_fp = open(LAUNCH_LOG, "w", encoding="utf-8", errors="replace")
        log_fp.write(f"CMD: {' '.join(cmd)}\n\n")
        log_fp.flush()
        proc = subprocess.Popen(cmd, cwd=d, stdout=log_fp, stderr=subprocess.STDOUT, creationflags=flags)
        q.put(("started", (proc, log_fp)))
    except Exception as e:
        q.put(("error", str(e)))


# ───────────────────────── Красивые кастомные виджеты Canvas ─────────────────────────
def _round_rect(canvas, x1, y1, x2, y2, r=14, **kw):
    r = max(1, min(r, int((x2 - x1) / 2), int((y2 - y1) / 2)))
    pts = [
        x1 + r, y1, x2 - r, y1,
        x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2,
        x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r,
        x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=18, **kw)


class PillButton(tk.Canvas):
    """Закруглённая кнопка с плавным hover-эффектом."""
    def __init__(self, parent, text, command=None, width=180, height=44,
                 bg=C["gold"], hover=C["gold_hi"], fg="#09090F",
                 border=None, radius=14, font_size=11, bold=True, **kw):
        super().__init__(parent, width=width, height=height,
                         bg=kw.pop("canvas_bg", C["bg"]),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self._cmd = command
        self._bg_col = bg
        self._hover = hover
        self._fg = fg
        self._border = border or bg
        self._r = radius
        self._bw = width
        self._bh = height
        self._font = (FONT_UI, font_size, "bold" if bold else "normal")
        self._enabled = True
        self._draw(self._bg_col, self._border)
        self.bind("<Enter>", lambda e: self._enabled and self._draw(self._hover, self._hover if border is None else C["gold"]))
        self.bind("<Leave>", lambda e: self._enabled and self._draw(self._bg_col, self._border))
        self.bind("<Button-1>", lambda e: self._enabled and self._cmd and self._cmd())

    def _draw(self, fill, outline):
        self.delete("all")
        _round_rect(self, 2, 2, self._bw - 2, self._bh - 2, self._r, fill=fill, outline=outline, width=1)
        self.create_text(self._bw / 2, self._bh / 2, text=self._text, fill=self._fg, font=self._font)

    def set_text(self, text):
        self._text = text
        self._draw(self._bg_col if self._enabled else C["card"], self._border if self._enabled else C["border"])

    def set_enabled(self, flag):
        self._enabled = flag
        if flag:
            self.config(cursor="hand2")
            self._draw(self._bg_col, self._border)
        else:
            self.config(cursor="arrow")
            self._draw(C["card_hi"], C["border"])


class ToggleSwitch(tk.Canvas):
    """Гладкий современный переключатель ON/OFF."""
    def __init__(self, parent, var, command=None, bg=C["card"], width=46, height=24):
        super().__init__(parent, width=width, height=height, bg=bg, highlightthickness=0, cursor="hand2")
        self.var = var
        self._cmd = command
        self._bw = width
        self._bh = height
        self.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _=None):
        self.var.set(not self.var.get())
        if self._cmd:
            self._cmd()

    def _draw(self):
        self.delete("all")
        on = bool(self.var.get())
        track = C["gold"] if on else "#26293F"
        _round_rect(self, 1, 2, self._bw - 1, self._bh - 2, 10, fill=track, outline=track, width=1)
        pad = 4
        d = self._bh - pad * 2
        x = (self._bw - pad - d) if on else pad
        knob = "#09090F" if on else C["muted"]
        self.create_oval(x, pad, x + d, pad + d, fill=knob, outline=knob)


# ───────────────────────── Главное окно приложения ─────────────────────────
class AstralLauncherApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = load_cfg()
        self.q = queue.Queue()
        self.audio = AudioPlayer()
        self.active_tab = "play"
        self.launching = False
        self.game_proc = None
        self.game_log_fp = None
        self.stars = []
        self.shooters = []
        self.eq_phase = 0.0

        self.title(f"{APP_NAME}  •  {APP_VERSION}")
        self.geometry("1080x690")
        self.minsize(960, 620)
        self.configure(bg=C["bg"])

        # Переменные интерфейса
        self.var_nick = tk.StringVar(value=self.cfg.get("nick", "AstralPlayer"))
        self.var_mc = tk.StringVar(value=self.cfg.get("mc", "1.21.4"))
        self.var_loader = tk.StringVar(value=self.cfg.get("loader", "Fabric"))
        self.var_ram = tk.IntVar(value=int(self.cfg.get("ram", 4)))
        self.var_render = tk.IntVar(value=int(self.cfg.get("render", 6)))
        self.var_jvm = tk.StringVar(value=self.cfg.get("jvm", "balanced"))
        self.var_fps = tk.BooleanVar(value=bool(self.cfg.get("fps", True)))
        self.var_oled = tk.BooleanVar(value=bool(self.cfg.get("oled", True)))
        self.var_pvp = tk.BooleanVar(value=bool(self.cfg.get("pvp_visuals", True)))
        self.var_recheck = tk.BooleanVar(value=bool(self.cfg.get("recheck", False)))
        self.var_server = tk.StringVar(value=self.cfg.get("server", ""))
        self.var_vol = tk.IntVar(value=int(self.cfg.get("music_vol", 45)))
        self.var_status = tk.StringVar(value="Готов к запуску")
        self.progress_val = 0
        self.progress_max = 100

        self._build_layout()
        self._init_starfield()
        self._show_tab("play")
        self._tick_ui()

        # Автозапуск встроенного эмбиента (если не выключен)
        if not self.cfg.get("music_muted", False):
            self.after(450, self._start_saved_music)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─── Каркас окна ───
    def _build_layout(self):
        # Левая панель навигации
        self.sidebar = tk.Frame(self, bg=C["bg_side"], width=232)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Логотип Astral
        brand = tk.Frame(self.sidebar, bg=C["bg_side"])
        brand.pack(fill="x", padx=20, pady=(24, 18))

        logo_cv = tk.Canvas(brand, width=42, height=42, bg=C["bg_side"], highlightthickness=0)
        logo_cv.pack(side="left")
        _round_rect(logo_cv, 2, 2, 40, 40, 12, fill="#19142B", outline=C["gold"], width=1)
        logo_cv.create_text(21, 21, text="✦", fill=C["gold"], font=(FONT_UI, 18, "bold"))

        bt = tk.Frame(brand, bg=C["bg_side"])
        bt.pack(side="left", padx=(12, 0))
        tk.Label(bt, text="ASTRAL", bg=C["bg_side"], fg=C["text"],
                 font=(FONT_UI, 15, "bold")).pack(anchor="w")
        tk.Label(bt, text="OLED EDITION", bg=C["bg_side"], fg=C["gold"],
                 font=(FONT_UI, 8, "bold")).pack(anchor="w")

        tk.Frame(self.sidebar, bg=C["border"], height=1).pack(fill="x", padx=18, pady=(0, 14))

        # Навигация
        self.nav_btns = {}
        nav_items = [
            ("play", "✦   Играть"),
            ("visuals", "◈   Визуалы"),
            ("perf", "⚡   Оптимизация"),
            ("music", "♫   Музыка"),
            ("log", "▤   Лог запуска"),
        ]
        for key, label in nav_items:
            row = tk.Frame(self.sidebar, bg=C["bg_side"], cursor="hand2")
            row.pack(fill="x", padx=12, pady=3)
            ind = tk.Frame(row, bg=C["bg_side"], width=4, height=34)
            ind.pack(side="left", padx=(0, 6))
            lbl = tk.Label(row, text=label, bg=C["bg_side"], fg=C["muted"],
                           font=(FONT_UI, 10, "bold"), anchor="w", padx=10, pady=8, cursor="hand2")
            lbl.pack(side="left", fill="x", expand=True)
            for w in (row, ind, lbl):
                w.bind("<Button-1>", lambda e, k=key: self._show_tab(k))
            self.nav_btns[key] = (row, ind, lbl)

        # Нижняя карточка профиля в сайдбаре
        prof = tk.Frame(self.sidebar, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        prof.pack(side="bottom", fill="x", padx=14, pady=14)
        tk.Label(prof, text="АККАУНТ", bg=C["card"], fg=C["dim"],
                 font=(FONT_UI, 7, "bold")).pack(anchor="w", padx=12, pady=(9, 1))
        self.lbl_side_nick = tk.Label(prof, text=self.var_nick.get(), bg=C["card"], fg=C["text"],
                                      font=(FONT_UI, 11, "bold"))
        self.lbl_side_nick.pack(anchor="w", padx=12)
        self.var_nick.trace_add("write", lambda *_: self.lbl_side_nick.config(text=self.var_nick.get() or "Player"))
        tk.Label(prof, text="Offline • Готов", bg=C["card"], fg=C["mint"],
                 font=(FONT_UI, 8)).pack(anchor="w", padx=12, pady=(1, 9))

        # Правая часть: контент + нижний бар
        right = tk.Frame(self, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)

        self.content = tk.Frame(right, bg=C["bg"])
        self.content.pack(side="top", fill="both", expand=True)

        # Нижний статус- и музыкальный бар
        self.bottom = tk.Frame(right, bg=C["bg_side"], height=56,
                               highlightthickness=1, highlightbackground=C["border"])
        self.bottom.pack(side="bottom", fill="x")
        self.bottom.pack_propagate(False)

        self.btn_mini_play = tk.Label(self.bottom, text="▶", bg=C["card"], fg=C["gold"],
                                      font=(FONT_UI, 11, "bold"), width=3, pady=5, cursor="hand2")
        self.btn_mini_play.pack(side="left", padx=(16, 8), pady=12)
        self.btn_mini_play.bind("<Button-1>", lambda e: self._toggle_music())

        self.lbl_track = tk.Label(self.bottom, text=self._current_track_label(),
                                  bg=C["bg_side"], fg=C["text"], font=(FONT_UI, 9, "bold"))
        self.lbl_track.pack(side="left", padx=(0, 8))

        btn_pick = tk.Label(self.bottom, text="📂", bg=C["bg_side"], fg=C["muted"],
                            font=(FONT_UI, 11), cursor="hand2")
        btn_pick.pack(side="left", padx=4)
        btn_pick.bind("<Button-1>", lambda e: self._pick_music_file())

        btn_dir = tk.Label(self.bottom, text="Папка игры ↗", bg=C["bg_side"], fg=C["muted"],
                           font=(FONT_UI, 9), cursor="hand2")
        btn_dir.pack(side="right", padx=(10, 18))
        btn_dir.bind("<Button-1>", lambda e: self._open_game_dir())

        self.lbl_bottom_status = tk.Label(self.bottom, textvariable=self.var_status,
                                          bg=C["bg_side"], fg=C["mint"], font=(FONT_UI, 9))
        self.lbl_bottom_status.pack(side="right", padx=12)

        # Страницы
        self.pages = {
            "play": self._build_play_page(),
            "visuals": self._build_visuals_page(),
            "perf": self._build_perf_page(),
            "music": self._build_music_page(),
            "log": self._build_log_page(),
        }

    def _show_tab(self, key):
        self.active_tab = key
        for k, page in self.pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        for k, (row, ind, lbl) in self.nav_btns.items():
            if k == key:
                row.config(bg=C["card_sel"])
                ind.config(bg=C["gold"])
                lbl.config(bg=C["card_sel"], fg=C["gold"])
            else:
                row.config(bg=C["bg_side"])
                ind.config(bg=C["bg_side"])
                lbl.config(bg=C["bg_side"], fg=C["muted"])
        if key == "log":
            self._refresh_log()

    # ─── Вкладка: ИГРАТЬ (с анимированным звёздным небом) ───
    def _build_play_page(self):
        page = tk.Frame(self.content, bg=C["bg"])

        # Верхний Hero-баннер со звёздами
        self.hero_cv = tk.Canvas(page, bg="#070712", height=250, highlightthickness=0)
        self.hero_cv.pack(fill="x", padx=24, pady=(22, 16))
        self.hero_cv.bind("<Configure>", lambda e: self._draw_hero_bg())

        # Нижняя сетка управления: 2 карточки
        grid = tk.Frame(page, bg=C["bg"])
        grid.pack(fill="x", padx=24, pady=(0, 14))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # Карточка запуска (Ник, Версия, Загрузчик, Сервер)
        card_l = tk.Frame(grid, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        card_l.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(card_l, text="ПАРАМЕТРЫ ЗАПУСКА", bg=C["card"], fg=C["gold"],
                 font=(FONT_UI, 8, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(16, 10))

        self._entry_row(card_l, 1, "Никнейм", self.var_nick)
        self._combo_row(card_l, 2, "Версия Minecraft", self.var_mc, POPULAR_VERSIONS)
        self._combo_row(card_l, 3, "Загрузчик", self.var_loader, ["Fabric", "Vanilla", "Forge"])
        self._entry_row(card_l, 4, "Сервер (необяз.)", self.var_server, placeholder="play.example.com")
        tk.Frame(card_l, bg=C["card"], height=12).grid(row=5, column=0)

        # Карточка профилей и быстрой настройки
        card_r = tk.Frame(grid, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        card_r.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(card_r, text="БЫСТРЫЕ РЕЖИМЫ", bg=C["card"], fg=C["violet"],
                 font=(FONT_UI, 8, "bold")).pack(anchor="w", padx=18, pady=(16, 10))

        presets = tk.Frame(card_r, bg=C["card"])
        presets.pack(fill="x", padx=16, pady=(0, 12))
        for title, fn in [
            ("⚡ 200+ FPS", lambda: self._apply_profile("fps")),
            ("✦ OLED PvP", lambda: self._apply_profile("oled")),
            ("◆ Обычный", lambda: self._apply_profile("normal")),
        ]:
            b = PillButton(presets, title, command=fn, width=116, height=34,
                           bg=C["card_hi"], hover="#232744", fg=C["text"],
                           border=C["border_hi"], radius=10, font_size=9, canvas_bg=C["card"])
            b.pack(side="left", padx=4)

        self._switch_row(card_r, "Оптимизация Sodium (200+ FPS)", self.var_fps)
        self._switch_row(card_r, "OLED-ресурспак (чистый чёрный)", self.var_oled)
        self._switch_row(card_r, "PvP-визуалы и быстрый отклик", self.var_pvp)

        # Полоса прогресса и кнопка запуска
        bar_frame = tk.Frame(page, bg=C["bg"])
        bar_frame.pack(fill="x", padx=24, pady=(2, 8))

        self.prog_cv = tk.Canvas(bar_frame, height=10, bg=C["card"], highlightthickness=0)
        self.prog_cv.pack(fill="x", pady=(0, 12))
        self.prog_cv.bind("<Configure>", lambda e: self._draw_progress())

        cta = tk.Frame(bar_frame, bg=C["bg"])
        cta.pack(fill="x")

        self.btn_launch = PillButton(
            cta, "✦  ИГРАТЬ", command=self._on_launch,
            width=250, height=52, bg=C["gold"], hover=C["gold_hi"],
            fg="#09090F", radius=16, font_size=13, bold=True, canvas_bg=C["bg"]
        )
        self.btn_launch.pack(side="left")

        info = tk.Frame(cta, bg=C["bg"])
        info.pack(side="left", padx=(20, 0))
        self.lbl_hero_stat = tk.Label(info, text="Minecraft 1.21.4 • Fabric • 4 ГБ RAM",
                                      bg=C["bg"], fg=C["text"], font=(FONT_UI, 10, "bold"))
        self.lbl_hero_stat.pack(anchor="w")
        _hv_found = find_happyvisual_file()
        _hv_txt = f"Найден визуал: {_hv_found.name}" if _hv_found else "HappyVisual*.jar не найден (положи в Downloads или mods)"
        self.lbl_av_stat = tk.Label(
            info,
            text=_hv_txt,
            bg=C["bg"],
            fg=C["mint"] if _hv_found else C["muted"],
            font=(FONT_UI, 9),
        )
        self.lbl_av_stat.pack(anchor="w", pady=(2, 0))

        for v in (self.var_mc, self.var_loader, self.var_ram):
            v.trace_add("write", lambda *_: self._update_hero_stat())

        return page

    def _entry_row(self, parent, row, label, var, placeholder=""):
        tk.Label(parent, text=label, bg=C["card"], fg=C["muted"],
                 font=(FONT_UI, 9)).grid(row=row, column=0, sticky="w", padx=(18, 8), pady=6)
        ent = tk.Entry(parent, textvariable=var, bg="#080911", fg=C["text"],
                       insertbackground=C["gold"], relief="flat", font=(FONT_UI, 10),
                       highlightthickness=1, highlightbackground=C["border"],
                       highlightcolor=C["gold"])
        ent.grid(row=row, column=1, sticky="ew", padx=(0, 18), pady=6, ipady=4)
        parent.columnconfigure(1, weight=1)

    def _combo_row(self, parent, row, label, var, values):
        tk.Label(parent, text=label, bg=C["card"], fg=C["muted"],
                 font=(FONT_UI, 9)).grid(row=row, column=0, sticky="w", padx=(18, 8), pady=6)
        om = tk.OptionMenu(parent, var, *values)
        om.config(bg="#080911", fg=C["text"], activebackground=C["card_hi"],
                  activeforeground=C["gold"], relief="flat", highlightthickness=1,
                  highlightbackground=C["border"], font=(FONT_UI, 10), bd=0)
        om["menu"].config(bg="#0D0F1B", fg=C["text"], activebackground=C["gold"],
                          activeforeground="#09090F", bd=0)
        om.grid(row=row, column=1, sticky="ew", padx=(0, 18), pady=6, ipady=2)
        parent.columnconfigure(1, weight=1)

    def _switch_row(self, parent, label, var):
        r = tk.Frame(parent, bg=C["card"])
        r.pack(fill="x", padx=18, pady=6)
        tk.Label(r, text=label, bg=C["card"], fg=C["text"], font=(FONT_UI, 9)).pack(side="left")
        ToggleSwitch(r, var, command=self._persist_cfg, bg=C["card"]).pack(side="right")

    # ─── Вкладка: ВИЗУАЛЫ ───
    def _build_visuals_page(self):
        page = tk.Frame(self.content, bg=C["bg"])
        hdr = tk.Frame(page, bg=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(24, 14))
        tk.Label(hdr, text="Визуальный клиент", bg=C["bg"], fg=C["text"],
                 font=(FONT_UI, 18, "bold")).pack(side="left")
        PillButton(hdr, "Собрать пак сейчас", command=self._rebuild_visuals_now,
                   width=165, height=36, bg=C["violet"], hover="#B295FF",
                   fg="#09090F", radius=11, font_size=9, canvas_bg=C["bg"]).pack(side="right")
        PillButton(hdr, "HappyVisual → Astral", command=self._rebrand_happyvisual_ui,
                   width=175, height=36, bg=C["card_hi"], hover="#232744",
                   fg=C["gold"], border=C["gold_dim"], radius=11, font_size=9, canvas_bg=C["bg"]).pack(side="right", padx=(0, 8))

        grid = tk.Frame(page, bg=C["bg"])
        grid.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        self.vis_vars = {}
        sel = self.cfg.get("visual_sel") or {}
        for idx, cat in enumerate(VISUAL_CATEGORIES):
            r, c = divmod(idx, 2)
            card = tk.Frame(grid, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
            card.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 8, 8 if c == 0 else 0), pady=8)

            tk.Label(card, text=cat["name"], bg=C["card"], fg=C["gold"],
                     font=(FONT_UI, 11, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
            tk.Label(card, text=cat["desc"], bg=C["card"], fg=C["muted"],
                     font=(FONT_UI, 8)).pack(anchor="w", padx=16, pady=(0, 10))

            cur_idx = sel.get(cat["id"], 0)
            names = [v[0] for v in cat["v"]]
            var = tk.StringVar(value=names[cur_idx] if 0 <= cur_idx < len(names) else names[0])
            self.vis_vars[cat["id"]] = (var, names)

            om = tk.OptionMenu(card, var, *names, command=lambda *_: self._save_visual_sel())
            om.config(bg="#080911", fg=C["text"], activebackground=C["card_hi"],
                      activeforeground=C["gold"], relief="flat", highlightthickness=1,
                      highlightbackground=C["border_hi"], font=(FONT_UI, 9), bd=0)
            om["menu"].config(bg="#0D0F1B", fg=C["text"], activebackground=C["gold"],
                              activeforeground="#09090F", bd=0)
            om.pack(fill="x", padx=16, pady=(0, 14), ipady=3)

        return page

    # ─── Вкладка: ОПТИМИЗАЦИЯ ───
    def _build_perf_page(self):
        page = tk.Frame(self.content, bg=C["bg"])
        tk.Label(page, text="Производительность и Java", bg=C["bg"], fg=C["text"],
                 font=(FONT_UI, 18, "bold")).pack(anchor="w", padx=24, pady=(24, 14))

        card = tk.Frame(page, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        card.pack(fill="x", padx=24, pady=(0, 14))

        # RAM слайдер
        r1 = tk.Frame(card, bg=C["card"])
        r1.pack(fill="x", padx=20, pady=(18, 10))
        tk.Label(r1, text="Оперативная память (RAM)", bg=C["card"], fg=C["text"],
                 font=(FONT_UI, 10, "bold")).pack(side="left")
        self.lbl_ram = tk.Label(r1, text=f"{self.var_ram.get()} ГБ", bg=C["card"], fg=C["gold"],
                                font=(FONT_UI, 10, "bold"))
        self.lbl_ram.pack(side="right")
        s_ram = tk.Scale(card, from_=2, to=16, orient="horizontal", variable=self.var_ram,
                         showvalue=False, bg=C["card"], fg=C["gold"], troughcolor="#1C2033",
                         activebackground=C["gold_hi"], highlightthickness=0, bd=0,
                         command=lambda v: self.lbl_ram.config(text=f"{v} ГБ"))
        s_ram.pack(fill="x", padx=20, pady=(0, 14))

        # Render Distance слайдер
        r2 = tk.Frame(card, bg=C["card"])
        r2.pack(fill="x", padx=20, pady=(4, 10))
        tk.Label(r2, text="Дальность прорисовки (чанки)", bg=C["card"], fg=C["text"],
                 font=(FONT_UI, 10, "bold")).pack(side="left")
        self.lbl_ren = tk.Label(r2, text=f"{self.var_render.get()} чанков", bg=C["card"], fg=C["violet"],
                                font=(FONT_UI, 10, "bold"))
        self.lbl_ren.pack(side="right")
        s_ren = tk.Scale(card, from_=2, to=24, orient="horizontal", variable=self.var_render,
                         showvalue=False, bg=C["card"], fg=C["violet"], troughcolor="#1C2033",
                         activebackground="#B59CFF", highlightthickness=0, bd=0,
                         command=lambda v: self.lbl_ren.config(text=f"{v} чанков"))
        s_ren.pack(fill="x", padx=20, pady=(0, 16))

        # Профиль JVM
        r3 = tk.Frame(card, bg=C["card"])
        r3.pack(fill="x", padx=20, pady=(0, 16))
        tk.Label(r3, text="Профиль JVM (сборка мусора)", bg=C["card"], fg=C["text"],
                 font=(FONT_UI, 10)).pack(side="left")
        om = tk.OptionMenu(r3, self.var_jvm, "balanced", "low_latency", "minimal")
        om.config(bg="#080911", fg=C["text"], activebackground=C["card_hi"],
                  activeforeground=C["gold"], relief="flat", highlightthickness=1,
                  highlightbackground=C["border"], font=(FONT_UI, 9), bd=0)
        om["menu"].config(bg="#0D0F1B", fg=C["text"], activebackground=C["gold"],
                          activeforeground="#09090F", bd=0)
        om.pack(side="right")

        card2 = tk.Frame(page, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        card2.pack(fill="x", padx=24, pady=(0, 14))
        self._switch_row(card2, "Перепроверить файлы и моды при следующем запуске", self.var_recheck)
        tk.Label(card2,
                 text="Включай галочку один раз, если загрузка прервалась или нужно обновить Java / моды.",
                 bg=C["card"], fg=C["dim"], font=(FONT_UI, 8)).pack(anchor="w", padx=18, pady=(0, 12))

        return page

    # ─── Вкладка: МУЗЫКА ───
    def _build_music_page(self):
        page = tk.Frame(self.content, bg=C["bg"])
        tk.Label(page, text="Космический плеер", bg=C["bg"], fg=C["text"],
                 font=(FONT_UI, 18, "bold")).pack(anchor="w", padx=24, pady=(24, 14))

        card = tk.Frame(page, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        card.pack(fill="x", padx=24, pady=(0, 14))

        self.eq_cv = tk.Canvas(card, height=84, bg="#080912", highlightthickness=0)
        self.eq_cv.pack(fill="x", padx=18, pady=(18, 12))

        ctrl = tk.Frame(card, bg=C["card"])
        ctrl.pack(fill="x", padx=18, pady=(0, 14))
        PillButton(ctrl, "▶ / ❚❚  Пауза", command=self._toggle_music,
                   width=145, height=38, bg=C["gold"], hover=C["gold_hi"],
                   fg="#09090F", radius=12, font_size=9, canvas_bg=C["card"]).pack(side="left")
        PillButton(ctrl, "📂  Выбрать файл (.mp3 / .mp4)", command=self._pick_music_file,
                   width=235, height=38, bg=C["card_hi"], hover="#232744",
                   fg=C["text"], border=C["border_hi"], radius=12, font_size=9, canvas_bg=C["card"]).pack(side="left", padx=10)

        tk.Label(card, text="Встроенные треки (работают без интернета)", bg=C["card"], fg=C["gold"],
                 font=(FONT_UI, 9, "bold")).pack(anchor="w", padx=18, pady=(6, 6))
        for i, (tname, _, _) in enumerate(BUILTIN_TRACKS):
            row = tk.Frame(card, bg="#090A14", highlightthickness=1, highlightbackground=C["border"], cursor="hand2")
            row.pack(fill="x", padx=18, pady=4)
            lbl = tk.Label(row, text=f"♫   {tname}", bg="#090A14", fg=C["text"],
                           font=(FONT_UI, 10), anchor="w", padx=14, pady=9, cursor="hand2")
            lbl.pack(fill="x")
            row.bind("<Button-1>", lambda e, idx=i: self._play_builtin_track(idx))
            lbl.bind("<Button-1>", lambda e, idx=i: self._play_builtin_track(idx))

        vr = tk.Frame(card, bg=C["card"])
        vr.pack(fill="x", padx=18, pady=(12, 16))
        tk.Label(vr, text="Громкость (для MP3/MP4)", bg=C["card"], fg=C["muted"], font=(FONT_UI, 9)).pack(side="left")
        tk.Scale(vr, from_=0, to=100, orient="horizontal", variable=self.var_vol,
                 showvalue=True, bg=C["card"], fg=C["gold"], troughcolor="#1C2033",
                 highlightthickness=0, bd=0, length=200).pack(side="right")

        return page

    # ─── Вкладка: ЛОГ ЗАПУСКА ───
    def _build_log_page(self):
        page = tk.Frame(self.content, bg=C["bg"])
        hdr = tk.Frame(page, bg=C["bg"])
        hdr.pack(fill="x", padx=24, pady=(24, 12))
        tk.Label(hdr, text="Журнал запуска (last_launch.log)", bg=C["bg"], fg=C["text"],
                 font=(FONT_UI, 16, "bold")).pack(side="left")
        PillButton(hdr, "Обновить", command=self._refresh_log, width=110, height=34,
                   bg=C["card_hi"], hover="#232744", fg=C["text"], border=C["border_hi"],
                   radius=10, font_size=9, canvas_bg=C["bg"]).pack(side="right")

        self.log_text = tk.Text(page, bg="#070810", fg="#C9CFE8", font=("Consolas", 9),
                                relief="flat", wrap="word", highlightthickness=1,
                                highlightbackground=C["border"], padx=14, pady=12)
        self.log_text.pack(fill="both", expand=True, padx=24, pady=(0, 18))
        return page

    # ─── Звёздное небо и анимации ───
    def _init_starfield(self):
        rng = random.Random(7)
        self.stars = []
        for _ in range(70):
            self.stars.append([
                rng.random(), rng.random(),
                rng.uniform(0.8, 2.4),
                rng.uniform(0.0, math.pi * 2),
                rng.choice(["#FFFFFF", "#F0C254", "#9D7BFF", "#A7C8FF"]),
            ])

    def _draw_hero_bg(self):
        cv = self.hero_cv
        w = max(200, cv.winfo_width())
        h = max(120, cv.winfo_height())
        cv.delete("all")

        # Рамка и фон
        _round_rect(cv, 2, 2, w - 2, h - 2, 20, fill="#090814", outline=C["border_hi"], width=1)
        # Мягкое космическое сияние (многослойные овалы)
        cv.create_oval(w - 300, -90, w + 90, 260, fill="#191134", outline="")
        cv.create_oval(w - 230, -40, w + 40, 210, fill="#221747", outline="")
        cv.create_oval(-90, h - 130, 220, h + 120, fill="#1E170A", outline="")

        # Звёзды
        t = self.eq_phase
        for sx, sy, sr, ph, col in self.stars:
            if sx * w < 12 or sx * w > w - 12 or sy * h < 12 or sy * h > h - 12:
                continue
            tw = 0.5 + 0.5 * math.sin(t * 2.0 + ph)
            rr = sr * (0.7 + 0.5 * tw)
            x, y = sx * w, sy * h
            cv.create_oval(x - rr, y - rr, x + rr, y + rr, fill=col, outline="")

        # Падающая звезда
        for sh in self.shooters:
            x, y, vx, vy, life = sh
            cv.create_line(x, y, x - vx * 5, y - vy * 5, fill=C["gold"], width=1.6)

        # Заголовок Hero
        cv.create_text(38, 62, text="✦  ASTRAL LAUNCHER  4.0", fill=C["gold"],
                       font=(FONT_UI, 9, "bold"), anchor="w")
        cv.create_text(38, 108, text="Твой космический клиент", fill=C["text"],
                       font=(FONT_UI, 24, "bold"), anchor="w")
        cv.create_text(38, 148,
                       text="Глубокий OLED-чёрный, 200+ FPS через Sodium и встроенный PvP-визуал.\nНикаких лишних настроек — просто нажми «Играть».",
                       fill=C["muted"], font=(FONT_UI, 10), anchor="w")

        # Бейджи характеристик
        badges = [
            (38, "OLED 9-Slice UI", C["gold"]),
            (175, "Sodium 200+ FPS", C["mint"]),
            (325, "Temurin Auto-Java", C["violet"]),
        ]
        for bx, text, col in badges:
            _round_rect(cv, bx, 190, bx + 126, 220, 10, fill="#111324", outline=col, width=1)
            cv.create_text(bx + 63, 205, text=text, fill=col, font=(FONT_UI, 8, "bold"))

    def _draw_progress(self):
        cv = self.prog_cv
        w = max(50, cv.winfo_width())
        h = max(8, cv.winfo_height())
        cv.delete("all")
        _round_rect(cv, 0, 0, w, h, 5, fill="#121423", outline="")
        frac = max(0.0, min(1.0, self.progress_val / max(1, self.progress_max)))
        if frac > 0.01:
            fw = max(10, int(w * frac))
            col = C["mint"] if frac >= 0.99 else C["gold"]
            _round_rect(cv, 0, 0, fw, h, 5, fill=col, outline="")

    def _draw_equalizer(self):
        if not hasattr(self, "eq_cv"):
            return
        cv = self.eq_cv
        w = max(100, cv.winfo_width())
        h = 84
        cv.delete("all")
        bars = 28
        bw = (w - 40) / bars
        for i in range(bars):
            if self.audio.playing:
                amp = 0.25 + 0.7 * abs(math.sin(self.eq_phase * 2.4 + i * 0.48))
            else:
                amp = 0.10
            bh = max(6, int((h - 24) * amp))
            x0 = 20 + i * bw + 3
            x1 = x0 + max(4, bw - 8)
            y0 = h - 12 - bh
            col = C["gold"] if i % 3 == 0 else (C["violet"] if i % 2 == 0 else C["mint"])
            _round_rect(cv, x0, y0, x1, h - 12, 3, fill=col, outline="")

    # ─── Цикл UI и обработка очереди ───
    def _tick_ui(self):
        self.eq_phase += 0.07

        # Редкая падающая звезда
        if self.active_tab == "play":
            if random.random() < 0.03 and len(self.shooters) < 2:
                w = max(400, self.hero_cv.winfo_width())
                self.shooters.append([random.uniform(w * 0.4, w - 20), random.uniform(10, 60), -10, 4.5, 22])
            new_sh = []
            for sh in self.shooters:
                sh[0] += sh[2]
                sh[1] += sh[3]
                sh[4] -= 1
                if sh[4] > 0:
                    new_sh.append(sh)
            self.shooters = new_sh
            self._draw_hero_bg()
        elif self.active_tab == "music":
            self._draw_equalizer()

        # Сообщения от потока запуска
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "status":
                    self.var_status.set(val)
                elif kind == "max":
                    self.progress_max = max(1, int(val))
                elif kind == "progress":
                    self.progress_val = int(val)
                    self._draw_progress()
                elif kind == "started":
                    self.game_proc, self.game_log_fp = val
                    self.launching = False
                    self.progress_val = self.progress_max
                    self._draw_progress()
                    self.var_status.set("Minecraft запущен!")
                    self.btn_launch.set_text("✦  ИГРАТЬ")
                    self.btn_launch.set_enabled(True)
                    self.var_recheck.set(False)
                    self._persist_cfg()
                elif kind == "error":
                    self.launching = False
                    self.var_status.set("Ошибка запуска")
                    self.btn_launch.set_text("✦  ИГРАТЬ")
                    self.btn_launch.set_enabled(True)
                    messagebox.showerror("Astral Launcher — Ошибка", val)
        except queue.Empty:
            pass

        self.after(45, self._tick_ui)

    # ─── Действия ───
    def _apply_profile(self, name):
        if name == "fps":
            self.var_fps.set(True)
            self.var_oled.set(True)
            self.var_render.set(4)
            self.var_jvm.set("low_latency")
            self.var_status.set("Профиль: 200+ FPS")
        elif name == "oled":
            self.var_fps.set(True)
            self.var_oled.set(True)
            self.var_pvp.set(True)
            self.var_render.set(6)
            self.var_jvm.set("balanced")
            self.var_status.set("Профиль: OLED PvP")
        else:
            self.var_fps.set(False)
            self.var_oled.set(False)
            self.var_render.set(10)
            self.var_jvm.set("balanced")
            self.var_status.set("Профиль: Обычный")
        self.lbl_ren.config(text=f"{self.var_render.get()} чанков")
        self._persist_cfg()

    def _update_hero_stat(self):
        mc = self.var_mc.get()
        ldr = self.var_loader.get()
        self.lbl_hero_stat.config(
            text=f"Minecraft {mc} • {ldr} • {self.var_ram.get()} ГБ RAM"
        )
        if hasattr(self, "lbl_av_stat"):
            _hv = find_happyvisual_file()
            if _hv and ldr == "Fabric" and str(mc).startswith("1.21.11"):
                self.lbl_av_stat.config(text=f"Готов визуал: {_hv.name}", fg=C["mint"])
            elif _hv:
                self.lbl_av_stat.config(text=f"{_hv.name} работает на Fabric 1.21.11", fg=C["dim"])
            else:
                self.lbl_av_stat.config(text="Положи HappyVisual*.jar в Downloads или mods/", fg=C["muted"])

    def _save_visual_sel(self):
        sel = {}
        for cid, (var, names) in self.vis_vars.items():
            try:
                sel[cid] = names.index(var.get())
            except ValueError:
                sel[cid] = 0
        self.cfg["visual_sel"] = sel
        save_cfg(self.cfg)
        self.var_status.set("Выбор визуалов сохранён")

    def _rebuild_visuals_now(self):
        self._save_visual_sel()
        name, cnt = build_visual_pack(self.cfg.get("visual_sel") or {})
        if name:
            self.var_status.set(f"Собран {name} ({cnt} текстур)")
            messagebox.showinfo("Astral Visuals", f"Ресурспак {name} успешно собран ({cnt} текстур).")

    def _rebrand_happyvisual_ui(self):
        src = find_happyvisual_file()
        if not src:
            fp = filedialog.askopenfilename(
                title="Выбери HappyVisual*.jar",
                filetypes=[("Java Archive", "*.jar"), ("Все файлы", "*.*")],
            )
            if not fp:
                return
            src = Path(fp)
        mods_dir = GAME_DIR / "mods"
        mods_dir.mkdir(parents=True, exist_ok=True)
        dst = mods_dir / "AstralVisual_HV.jar"
        try:
            self.var_status.set("Переименовываю HappyVisual → Astral Visual...")
            changed = rebrand_happyvisual_jar(src, dst, new_name="Astral Visual")
            # Убираем исходную копию в mods/, чтобы не было дубликата одного мода
            if src.parent.resolve() == mods_dir.resolve() and src.resolve() != dst.resolve():
                try:
                    src.unlink()
                except Exception:
                    pass
            self._update_hero_stat()
            self.var_status.set(f"Готов AstralVisual_HV.jar (изменено файлов: {changed})")
            messagebox.showinfo(
                "Astral Visual",
                f"Готово! Создан мод:\n{dst}\n\nОтображаемое имя изменено на «Astral Visual» (обновлено файлов: {changed}).\nЗапускай Fabric 1.21.11 с оптимизацией FPS!",
            )
        except Exception as ex:
            messagebox.showerror("Astral Visual — Ошибка", f"Не удалось переименовать JAR:\n{ex}")

    def _current_track_label(self):
        mp = self.cfg.get("music_path") or ""
        if mp and Path(mp).exists():
            return f"♫  {Path(mp).stem[:26]}"
        idx = int(self.cfg.get("music_track", 0)) % len(BUILTIN_TRACKS)
        return f"♫  {BUILTIN_TRACKS[idx][0]}"

    def _start_saved_music(self):
        mp = self.cfg.get("music_path") or ""
        if mp and Path(mp).exists():
            ok = self.audio.play(mp, self.var_vol.get())
        else:
            p = ensure_builtin_track(int(self.cfg.get("music_track", 0)))
            ok = self.audio.play(p, self.var_vol.get())
        self.btn_mini_play.config(text="❚❚" if ok else "▶")
        self.lbl_track.config(text=self._current_track_label())

    def _play_builtin_track(self, idx):
        self.cfg["music_track"] = idx
        self.cfg["music_path"] = ""
        self.cfg["music_muted"] = False
        save_cfg(self.cfg)
        p = ensure_builtin_track(idx)
        ok = self.audio.play(p, self.var_vol.get())
        self.btn_mini_play.config(text="❚❚" if ok else "▶")
        self.lbl_track.config(text=self._current_track_label())

    def _toggle_music(self):
        if self.audio.playing:
            self.audio.stop()
            self.cfg["music_muted"] = True
            self.btn_mini_play.config(text="▶")
        else:
            self.cfg["music_muted"] = False
            self._start_saved_music()
        save_cfg(self.cfg)

    def _pick_music_file(self):
        fp = filedialog.askopenfilename(
            title="Выбери музыку для лаунчера",
            filetypes=[
                ("Аудио и видео", "*.mp3 *.wav *.mp4 *.m4a *.aac *.ogg"),
                ("Все файлы", "*.*"),
            ],
        )
        if not fp:
            return
        self.cfg["music_path"] = fp
        self.cfg["music_muted"] = False
        save_cfg(self.cfg)
        ok = self.audio.play(fp, self.var_vol.get())
        self.btn_mini_play.config(text="❚❚" if ok else "▶")
        self.lbl_track.config(text=self._current_track_label())

    def _open_game_dir(self):
        GAME_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(str(GAME_DIR))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(GAME_DIR)])
            else:
                subprocess.Popen(["xdg-open", str(GAME_DIR)])
        except Exception:
            webbrowser.open(GAME_DIR.as_uri())

    def _refresh_log(self):
        self.log_text.delete("1.0", "end")
        if LAUNCH_LOG.exists():
            try:
                content = LAUNCH_LOG.read_text("utf-8", errors="replace")
                self.log_text.insert("1.0", content[-18000:] if len(content) > 18000 else content)
                self.log_text.see("end")
                return
            except Exception as ex:
                self.log_text.insert("1.0", f"Не удалось прочитать лог: {ex}")
                return
        self.log_text.insert("1.0", "Лог пока пуст. Запусти игру, чтобы здесь появились строки last_launch.log.")

    def _persist_cfg(self):
        self.cfg.update({
            "nick": self.var_nick.get().strip() or "AstralPlayer",
            "mc": self.var_mc.get().strip() or "1.21.4",
            "loader": self.var_loader.get(),
            "ram": int(self.var_ram.get()),
            "render": int(self.var_render.get()),
            "jvm": self.var_jvm.get(),
            "fps": bool(self.var_fps.get()),
            "oled": bool(self.var_oled.get()),
            "pvp_visuals": bool(self.var_pvp.get()),
            "recheck": bool(self.var_recheck.get()),
            "server": self.var_server.get().strip(),
            "music_vol": int(self.var_vol.get()),
        })
        save_cfg(self.cfg)

    def _on_launch(self):
        if self.launching:
            return
        self._persist_cfg()
        nick = self.cfg["nick"]
        if len(nick) < 3:
            messagebox.showwarning("Astral Launcher", "Ник должен быть не короче 3 символов.")
            return
        self.launching = True
        self.progress_val = 5
        self.progress_max = 100
        self._draw_progress()
        self.btn_launch.set_text("ЗАПУСК...")
        self.btn_launch.set_enabled(False)
        self.var_status.set("Подготовка к запуску...")
        t = threading.Thread(
            target=launch_worker,
            args=(self.q, nick, self.cfg["mc"], self.cfg["loader"], dict(self.cfg), None, self.cfg["server"] or None),
            daemon=True,
        )
        t.start()

    def _on_close(self):
        self._persist_cfg()
        self.audio.stop()
        self.destroy()


if __name__ == "__main__":
    import traceback
    try:
        app = AstralLauncherApp()
        app.mainloop()
    except Exception:
        err = traceback.format_exc()
        try:
            (DATA_DIR / "crash.log").write_text(err, encoding="utf-8")
        except Exception:
            pass
        print(err)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Astral Launcher — Ошибка запуска", err[-1500:])
            root.destroy()
        except Exception:
            pass
        if os.name == "nt":
            try:
                input("\nНажми Enter чтобы закрыть...")
            except Exception:
                pass