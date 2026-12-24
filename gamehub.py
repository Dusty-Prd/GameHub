# GAMEHUB 3.0 — PREMIUM PURPLE PC GAME LAUNCHER
# Python 3.10+
# Install: py -m pip install customtkinter pillow
# Run:     py gamehub.py

from __future__ import annotations

import os
import re
import sys
import json
import time
import hashlib
import threading
import subprocess
import urllib.request
import webbrowser
import queue
import shlex
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, messagebox
from urllib.parse import urlencode

import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageOps

APP_NAME = "GameHub"
VERSION = "3.1"
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_DIR = ROOT / "mdt" / "data"
GAMES_DIR = DATA_DIR / "games"
APPDATA = Path(os.environ.get("APPDATA", str(Path.home()))) / "GameHub"
COVERS_DIR = APPDATA / "covers"
SETTINGS_FILE = APPDATA / "settings.json"
STATS_FILE = APPDATA / "stats.json"

for folder in (GAMES_DIR, COVERS_DIR):
    folder.mkdir(parents=True, exist_ok=True)

# Theme
BG = "#080712"
SIDEBAR = "#100C20"
SURFACE = "#171329"
CARD = "#201B35"
CARD_HOVER = "#30264D"
BORDER = "#382E55"
TEXT = "#F8F6FF"
MUTED = "#B4ABC9"
DIM = "#817797"
GREEN = "#62D6A5"
RED = "#FF718A"
# GameHub 3.0 uses a consistent Dark Purple identity.
ACCENTS = ["#9B6BFF", "#6D5BFF", "#D05BFF", "#35B8D4", "#FF8A4C"]
SOURCE_COLORS = {"steam": "#79B9E8", "epic": "#E8EAF0", "custom": GREEN}


# Home-page featured carousel. Covers are loaded and cached by GameHub.
FEATURED_GAMES = [
    {"id": "rdr2", "name": "Red Dead Redemption 2", "tag": "OPEN WORLD • WESTERN",
     "description": "A story-driven open-world adventure set in the American frontier.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/1174180/header.jpg"},
    {"id": "gta5", "name": "Grand Theft Auto V", "tag": "OPEN WORLD • ACTION",
     "description": "Explore Los Santos in a large open-world action adventure.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/271590/header.jpg"},
    {"id": "invaders", "name": "Invaders", "tag": "GAMEHUB ORIGINAL • STRATEGY",
     "description": "An strategic war game, where you can be te soldier, commander or just simulate the world. • Coming soon!",
     "cover": None},
    {"id": "cyberpunk2077", "name": "Cyberpunk 2077", "tag": "SCI-FI • OPEN WORLD",
     "description": "A futuristic role-playing adventure in the sprawling Night City.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/1091500/header.jpg"},
    {"id": "forzahorizon5", "name": "Forza Horizon 5", "tag": "RACING • OPEN WORLD",
     "description": "Drive through a vibrant open-world version of Mexico.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/1551360/header.jpg"},
    {"id": "beamng", "name": "BeamNG.drive", "tag": "DRIVING • SIMULATION",
     "description": "A vehicle sandbox built around detailed driving and soft-body physics.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/284160/header.jpg"},
    {"id": "ets2", "name": "Euro Truck Simulator 2", "tag": "DRIVING • SIMULATION",
     "description": "Travel across Europe as a truck driver and build your own transport business.",
     "cover": "https://cdn.cloudflare.steamstatic.com/steam/apps/227300/header.jpg"},
]
USER_AGENT = {
    "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {APP_NAME}/{VERSION}",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "fi-FI,fi;q=0.9,en;q=0.8",
    "Referer": "https://store.steampowered.com/",
}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")  # Purple styling is defined by the GameHub palette above.


def read_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return default


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(temp, path)


def fmt_time(seconds):
    seconds = max(0, int(seconds or 0))
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    return f"{h} h {m} min" if h else f"{m} min"


def tint(name):
    digest = hashlib.sha256(name.encode("utf-8", errors="ignore")).hexdigest()
    hue = int(digest[:4], 16) % 360
    import colorsys
    rgb = colorsys.hsv_to_rgb(hue / 360, .48, .42)
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in rgb)


def shade(color, factor=.84):
    try:
        vals = [int(color[i:i+2], 16) for i in (1, 3, 5)]
        return "#%02x%02x%02x" % tuple(max(0, min(255, int(v*factor))) for v in vals)
    except Exception:
        return color


def get_json(url):
    req = urllib.request.Request(url, headers=USER_AGENT)
    with urllib.request.urlopen(req, timeout=12) as response:
        raw = response.read(4_000_000)
    return json.loads(raw.decode("utf-8"))


def open_url(url):
    if not isinstance(url, str):
        raise ValueError("Invalid launching address.")
    url = url.strip()
    if not url.lower().startswith(("steam:", "com.epicgames.launcher:", "https://", "http://")):
        raise ValueError("Only Steam, Epic and HTTP(S) addresses are supported.")
    if os.name == "nt":
        os.startfile(url)
    else:
        webbrowser.open(url)


def open_folder(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def steam_roots():
    home = Path.home()
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam",
        Path(r"C:\Program Files\Steam"),
        home / ".steam" / "steam",
        home / ".local" / "share" / "Steam",
    ]
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                candidates.insert(0, Path(winreg.QueryValueEx(key, "SteamPath")[0]))
        except (ImportError, OSError):
            pass
    result = []
    for path in candidates:
        try:
            path = path.expanduser().resolve()
            if path.is_dir() and path not in result:
                result.append(path)
        except OSError:
            pass
    return result


def discover_steam():
    games, seen = [], set()
    for root in steam_roots():
        libraries = [root]
        try:
            vdf = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="ignore")
            for raw in re.findall(r'"path"\s+"([^"]+)"', vdf):
                p = Path(raw.replace("\\\\", "\\"))
                if p not in libraries:
                    libraries.append(p)
        except OSError:
            pass
        for library in libraries:
            try:
                manifests = (library / "steamapps").glob("appmanifest_*.acf")
                for manifest in manifests:
                    try:
                        content = manifest.read_text(encoding="utf-8", errors="ignore")
                    except OSError:
                        continue
                    app = re.search(r'"appid"\s+"(\d+)"', content)
                    name = re.search(r'"name"\s+"([^"]+)"', content)
                    if not app or not name:
                        continue
                    app_id, title = app.group(1), name.group(1)
                    if app_id in seen or re.search(r"Steamworks Common|Steam Linux Runtime|^Proton", title, re.I):
                        continue
                    seen.add(app_id)
                    games.append({
                        "id": f"steam-{app_id}", "name": title, "source": "steam",
                        "cover": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/library_600x900.jpg",
                        "launch": {"url": f"steam://rungameid/{app_id}"},
                    })
            except OSError:
                continue
    return games


def discover_epic():
    if os.name != "nt":
        return []
    folder = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    result = []
    try:
        paths = list(folder.glob("*.item"))
    except OSError:
        return result
    for path in paths:
        data = read_json(path, {})
        name, app = data.get("DisplayName"), data.get("AppName")
        if not name or not app:
            continue
        namespace = data.get("CatalogNamespace", "")
        catalog = data.get("CatalogItemId", "")
        launch_url = f"com.epicgames.launcher://apps/{namespace}%3A{catalog}%3A{app}?action=launch&silent=true"
        launch_executable = data.get("LaunchExecutable", "")
        result.append({
            "id": f"epic-{app}", "name": name, "source": "epic",
            "cover": None, "launch": {
                "url": launch_url,
                "process_name": Path(launch_executable.replace("\\", "/")).name if launch_executable else "",
            },
        })
    return result


class EpicProcessMonitor:
    """Wait for the game started by the Epic protocol, then track its runtime."""

    def __init__(self, process_name):
        self.process_name = process_name

    def _is_running(self):
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {self.process_name}", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, timeout=5, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            first_column = result.stdout.split(",", 1)[0].strip().strip('"')
            return first_column.casefold() == self.process_name.casefold()
        except (OSError, subprocess.SubprocessError):
            return False

    def wait(self):
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if self._is_running():
                started = time.monotonic()
                while self._is_running():
                    time.sleep(2)
                return int(time.monotonic() - started)
            time.sleep(2)
        return 0


def discover_custom():
    result = []
    for path in sorted(GAMES_DIR.glob("*.json")):
        if path.name.startswith("_"):
            continue
        data = read_json(path, {})
        if not data.get("name"):
            continue
        launch = {"url": data["url"]} if data.get("url") else {
            "exe": data.get("exe"),
            "args": data.get("args", []) if isinstance(data.get("args", []), list) else [],
            "cwd": data.get("cwd")
        }
        cover = data.get("cover")
        if cover and not str(cover).lower().startswith(("http://", "https://")):
            cover = str((GAMES_DIR / cover).resolve())
        result.append({
            "id": f"custom-{path.stem}", "name": data["name"], "source": "custom",
            "genre": data.get("genre", ""), "description": data.get("description", ""),
            "cover": cover, "launch": launch, "config_file": str(path),
        })
    return result


def launch_game(game):
    launch = game.get("launch") or {}
    if launch.get("url"):
        open_url(launch["url"])
        process_name = launch.get("process_name")
        return EpicProcessMonitor(process_name) if process_name and os.name == "nt" else None
    target = launch.get("exe")
    if not target:
        raise ValueError("Invalid executable: Doesn't exist.")
    exe = Path(target).expanduser()
    if not exe.is_absolute():
        exe = (ROOT / exe).resolve()
    if not exe.is_file():
        raise FileNotFoundError(f"Could not find the executable:\n{exe}")
    args = launch.get("args", [])
    if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
        raise ValueError("Launch arguments are invalid.")
    cwd = Path(launch.get("cwd")).expanduser() if launch.get("cwd") else exe.parent
    if not cwd.is_absolute():
        cwd = (ROOT / cwd).resolve()
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    return subprocess.Popen([str(exe), *args], cwd=str(cwd), creationflags=flags)


class GameEditor(ctk.CTkToplevel):
    def __init__(self, master, on_save, existing=None):
        super().__init__(master)
        self.on_save = on_save
        self.existing = existing or {}
        self.title("Muokkaa peliä" if existing else "Lisää peli")
        self.geometry("590x650")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.transient(master)
        self.grab_set()

        self.vars = {
            "name": tk.StringVar(value=self.existing.get("name", "")),
            "exe": tk.StringVar(value=self.existing.get("exe", "")),
            "url": tk.StringVar(value=self.existing.get("url", "")),
            "cwd": tk.StringVar(value=self.existing.get("cwd", "")),
            "cover": tk.StringVar(value=self.existing.get("cover", "")),
            "genre": tk.StringVar(value=self.existing.get("genre", "")),
            "description": tk.StringVar(value=self.existing.get("description", "")),
            "args": tk.StringVar(value=" ".join(self.existing.get("args", []))),
        }
        ctk.CTkLabel(self, text="OMA PELIKIRJASTO", text_color=ACCENTS[0],
                     font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=28, pady=(22, 3))
        ctk.CTkLabel(self, text="Lisää peli GameHubiin", text_color=TEXT,
                     font=("Segoe UI", 25, "bold")).pack(anchor="w", padx=28, pady=(0, 15))
        body = ctk.CTkScrollableFrame(self, fg_color=SURFACE, corner_radius=16)
        body.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        fields = [
            ("PELIN NIMI", "name", None), ("EXECUTABLE (.EXE)", "exe", "exe"),
            ("KÄYNNISTYSOSOITE", "url", None), ("FOLDER", "cwd", "folder"),
            ("KANSIKUVA", "cover", "image"), ("GENRE", "genre", None),
            ("KÄYNNISTYSARGUMENTIT", "args", None), ("DESCRIPTION", "description", None),
        ]
        for label, key, browse in fields:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", padx=15, pady=(10, 0))
            ctk.CTkLabel(row, text=label, text_color=MUTED,
                         font=("Segoe UI", 9, "bold")).pack(anchor="w")
            line = ctk.CTkFrame(row, fg_color="transparent")
            line.pack(fill="x", pady=(4, 0))
            ctk.CTkEntry(line, textvariable=self.vars[key], height=36,
                         fg_color=CARD, border_color=BORDER, text_color=TEXT).pack(
                             side="left", fill="x", expand=True)
            if browse:
                ctk.CTkButton(line, text="...", width=42, height=36, fg_color=CARD_HOVER,
                              command=lambda v=self.vars[key], k=browse: self.browse(v, k)).pack(side="right", padx=(6, 0))
        ctk.CTkButton(self, text="TALLENNA PELI", height=44, fg_color=ACCENTS[0],
                      hover_color=shade(ACCENTS[0]), text_color="#11151B",
                      font=("Segoe UI", 12, "bold"), command=self.save).pack(fill="x", padx=20, pady=(0, 18))

    def browse(self, variable, kind):
        if kind == "exe":
            value = filedialog.askopenfilename(filetypes=[("Programs", "*.exe"), ("All files", "*.*")])
        elif kind == "image":
            value = filedialog.askopenfilename(filetypes=[("Photos", "*.png *.jpg *.jpeg *.webp")])
        else:
            value = filedialog.askdirectory()
        if value:
            variable.set(value)

    def save(self):
        name, exe, url = (self.vars[k].get().strip() for k in ("name", "exe", "url"))
        if not name:
            messagebox.showwarning("Invalid game name", "Give the game a name.", parent=self)
            return
        if not exe and not url:
            messagebox.showwarning("No executable selected", "Choose an executable file or enter a launch address.", parent=self)
            return
        if url and not url.lower().startswith(("steam:", "com.epicgames.launcher:", "https://", "http://")):
            messagebox.showwarning("Invalid launch address", "Use Steam, Epic or HTTP(S) address.", parent=self)
            return
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_").lower() or "game"
        target = GAMES_DIR / f"{slug}.json"
        n = 2
        old = self.existing.get("config_file")
        while target.exists() and str(target) != old:
            target = GAMES_DIR / f"{slug}_{n}.json"
            n += 1
        data = {
            "name": name, "exe": exe, "url": url,
            "cwd": self.vars["cwd"].get().strip(),
            "cover": self.vars["cover"].get().strip(),
            "genre": self.vars["genre"].get().strip(),
            "description": self.vars["description"].get().strip(),
            "args": shlex.split(self.vars["args"].get().strip(), posix=False) if self.vars["args"].get().strip() else [],
        }
        write_json(target, data)
        if old and old != str(target):
            try:
                Path(old).unlink(missing_ok=True)
            except OSError:
                pass
        self.on_save()
        self.destroy()


class GameHub(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.settings = read_json(SETTINGS_FILE, {})
        self.stats = read_json(STATS_FILE, {})
        self.settings.setdefault("accent", 0)
        self.settings.setdefault("favorites", [])
        self.settings.setdefault("fullscreen", False)
        self.games = []
        self.offers = []
        self.store_loading = False
        self.store_error = ""
        self.page = "Home"
        self.source_filter = "All"
        self.genre_filter = "All genres"
        self.install_filter = "All games"
        self.favorites_only = False
        self.search_var = tk.StringVar()
        self.sort_var = tk.StringVar(value="Last played")
        self.carousel_hovered = False
        self.settings.setdefault("carousel_enabled", True)
        self.settings.setdefault("carousel_pause_hover", True)
        self.image_cache = {}
        self.image_requests = set()
        self.queue = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=5)
        self.render_job = None
        self.toast_job = None
        self.fullscreen = bool(self.settings.get("fullscreen", False))
        self.featured_index = 0
        self.featured_job = None
        self.settings.setdefault("featured_saved", [])

        self.title(f"{APP_NAME} {VERSION}")
        self.geometry("1680x1000")
        self.minsize(1280, 820)
        self.configure(fg_color=BG)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.build_sidebar()
        self.build_workspace()
        self.bind("<Control-f>", lambda _e: self.search_entry.focus_set())
        self.bind("<F11>", lambda _e: self.toggle_fullscreen())
        self.bind("<Escape>", self.escape)
        self.search_var.trace_add("write", lambda *_: self.defer_render())
        self.attributes("-fullscreen", self.fullscreen)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_games(False)
        self.after(120, self.poll_queue)
        self.featured_job = self.after(10000, self.rotate_featured)

    @property
    def accent(self):
        try:
            return ACCENTS[int(self.settings.get("accent", 0)) % len(ACCENTS)]
        except (ValueError, TypeError):
            return ACCENTS[0]

    def font(self, size=13, weight="normal"):
        return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)

    def save(self):
        write_json(SETTINGS_FILE, self.settings)
        write_json(STATS_FILE, self.stats)

    def build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=224, fg_color=SIDEBAR, corner_radius=0,
                                    border_width=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(24, 26))
        logo = ctk.CTkFrame(brand, width=48, height=48, fg_color=self.accent, corner_radius=16)
        logo.pack(side="left")
        logo.pack_propagate(False)
        ctk.CTkLabel(logo, text="G", text_color="#FFFFFF", font=self.font(27, "bold")).pack(expand=True)
        words = ctk.CTkFrame(brand, fg_color="transparent")
        words.pack(side="left", padx=11)
        ctk.CTkLabel(words, text="GameHub", text_color=TEXT, font=self.font(18, "bold")).pack(anchor="w")
        ctk.CTkLabel(words, text="DUSTY PRODUCTIONS", text_color=DIM, font=self.font(8, "bold")).pack(anchor="w", pady=(3, 0))

        ctk.CTkLabel(self.sidebar, text="COMMAND CENTER", text_color=DIM,
                     font=self.font(9, "bold")).pack(anchor="w", padx=22, pady=(0, 8))
        self.nav = {}
        for page, icon, label in [
            ("Home", "⌂", "Home"), ("Library", "▦", "Library"),
            ("Favorites", "★", "Favorites"), ("Store", "⌕", "Discover"),
            ("Statistics", "▥", "Statistics"), ("Settings", "⚙", "Settings")
        ]:
            btn = ctk.CTkButton(self.sidebar, text=f"  {icon}   {label}", anchor="w",
                                height=46, corner_radius=12, fg_color="transparent",
                                hover_color=CARD_HOVER, text_color=MUTED,
                                font=self.font(12, "bold"), command=lambda p=page: self.show_page(p))
            btn.pack(fill="x", padx=12, pady=2)
            self.nav[page] = btn

        ctk.CTkFrame(self.sidebar, height=1, fg_color=BORDER).pack(fill="x", padx=20, pady=18)

        collection = ctk.CTkFrame(self.sidebar, fg_color=CARD, corner_radius=14,
                                  border_width=1, border_color=BORDER)
        collection.pack(fill="x", padx=14, pady=(0, 12), ipady=6)
        ctk.CTkLabel(collection, text="YOUR COLLECTION", text_color=DIM,
                     font=self.font(8, "bold")).pack(anchor="w", padx=14, pady=(10, 4))
        self.side_games = ctk.CTkLabel(collection, text="0 GAMES", text_color=TEXT,
                                       font=self.font(15, "bold"))
        self.side_games.pack(anchor="w", padx=14)
        self.side_time = ctk.CTkLabel(collection, text="0 min played", text_color=MUTED,
                                      font=self.font(9))
        self.side_time.pack(anchor="w", padx=14, pady=(3, 10))

        bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=12, pady=14)
        ctk.CTkButton(bottom, text="＋  Add game", command=self.add_game, anchor="w",
                      height=42, fg_color=self.accent, hover_color=shade(self.accent),
                      text_color="#FFFFFF", corner_radius=12,
                      font=self.font(11, "bold")).pack(fill="x", pady=(0, 7))
        ctk.CTkButton(bottom, text="↻  Refresh library", command=self.refresh_games, anchor="w",
                      height=38, fg_color="transparent", hover_color=CARD_HOVER,
                      text_color=MUTED, corner_radius=10,
                      font=self.font(10, "bold")).pack(fill="x")
        ctk.CTkLabel(bottom, text=f"GAMEHUB  •  v{VERSION}", text_color=DIM,
                     font=self.font(8, "bold")).pack(anchor="w", padx=10, pady=(10, 0))

    def side_action(self, parent, label, command):
        ctk.CTkButton(parent, text=label, command=command, anchor="w", height=36,
                      fg_color="transparent", hover_color=CARD_HOVER,
                      text_color=MUTED, font=self.font(11, "bold")).pack(fill="x", pady=2)

    def build_workspace(self):
        self.workspace = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.workspace.grid(row=0, column=1, sticky="nsew")
        self.workspace.grid_columnconfigure(0, weight=1)
        self.workspace.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self.workspace, fg_color=BG, corner_radius=0,
                           height=82)
        top.grid(row=0, column=0, sticky="ew", padx=28, pady=(12, 8))
        top.grid_columnconfigure(1, weight=1)
        top.pack_propagate(False)

        title_box = ctk.CTkFrame(top, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(title_box, text="GAMEHUB", text_color=DIM,
                     font=self.font(8, "bold")).pack(anchor="w")
        self.page_title = ctk.CTkLabel(title_box, text="Welcome back", text_color=TEXT,
                                       font=self.font(24, "bold"))
        self.page_title.pack(anchor="w", pady=(2, 0))

        self.search_entry = ctk.CTkEntry(top, textvariable=self.search_var, width=360, height=44,
                                         placeholder_text="Search your universe…  (Ctrl+F)",
                                         fg_color=SURFACE, border_color=BORDER,
                                         text_color=TEXT, corner_radius=14)
        self.search_entry.grid(row=0, column=2, sticky="e", padx=(12, 8))

        status = ctk.CTkFrame(top, fg_color=CARD, corner_radius=14,
                              border_width=1, border_color=BORDER,
                              width=44, height=44)
        status.grid(row=0, column=3, sticky="e")
        status.grid_propagate(False)
        ctk.CTkLabel(status, text="●", text_color=GREEN,
                     font=self.font(13, "bold")).pack(expand=True)

        ctk.CTkButton(top, text="⟳", width=44, height=44, fg_color=SURFACE,
                      border_width=1, border_color=BORDER, corner_radius=14,
                      hover_color=CARD_HOVER, text_color=TEXT,
                      command=self.refresh_games).grid(row=0, column=4, padx=(8, 0))

        self.content = ctk.CTkScrollableFrame(self.workspace, fg_color=BG, corner_radius=0,
                                              scrollbar_button_color=BORDER)
        self.content.grid(row=1, column=0, sticky="nsew", padx=(22, 12), pady=(0, 14))
        self.content.grid_columnconfigure(0, weight=1)

    def escape(self, _event=None):
        if self.fullscreen:
            self.toggle_fullscreen()
        else:
            self.search_var.set("")

    def update_nav(self):
        for page, btn in self.nav.items():
            active = page == self.page
            btn.configure(fg_color=self.accent if active else "transparent",
                          text_color="#FFFFFF" if active else MUTED,
                          hover_color=shade(self.accent) if active else CARD_HOVER)

    def clear(self):
        for widget in self.content.winfo_children():
            widget.destroy()

    def show_page(self, page):
        self.page = page
        self.search_var.set("")
        self.update_nav()
        titles = {"Home": "Welcome back", "Library": "Library",
                  "Favorites": "Favorites", "Store": "Store",
                  "Statistics": "Statistics", "Settings": "Settings"}
        self.page_title.configure(text=titles.get(page, page))
        self.render()

    def render(self):
        self.clear()
        self.update_nav()
        if self.page == "Home":
            self.render_home()
        elif self.page == "Library":
            self.render_library()
        elif self.page == "Favorites":
            self.render_favorites()
        elif self.page == "Store":
            self.render_store()
        elif self.page == "Statistics":
            self.render_statistics()
        elif self.page == "Settings":
            self.render_settings()

    def defer_render(self):
        if self.render_job:
            try:
                self.after_cancel(self.render_job)
            except tk.TclError:
                pass
        self.render_job = self.after(180, self.render)

    def refresh_games(self, show_toast=True):
        self.games = discover_steam() + discover_epic() + discover_custom()
        self.games.sort(key=lambda g: g["name"].casefold())
        self.side_games.configure(text=f"{len(self.games)} PELIÄ")
        total = sum(int(s.get("seconds", 0)) for s in self.stats.values())
        self.side_time.configure(text=f"{fmt_time(total)} pelattu")
        self.render()
        if show_toast:
            self.toast(f"Kirjasto päivitetty • {len(self.games)} peliä")

    def section(self, title, subtitle="", action=None, command=None):
        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=(18, 10))
        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text=title, text_color=TEXT, font=self.font(19, "bold")).pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(left, text=subtitle, text_color=MUTED, font=self.font(10)).pack(anchor="w", pady=(3, 0))
        if action:
            ctk.CTkButton(row, text=action, command=command, height=32, width=115,
                          fg_color=SURFACE, hover_color=CARD_HOVER,
                          text_color=TEXT, font=self.font(10, "bold")).pack(side="right")
        return row

    def stat_card(self, parent, label, value, note):
        card = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=15, border_width=1, border_color=BORDER)
        card.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkLabel(card, text=label, text_color=MUTED, font=self.font(9, "bold")).pack(
            anchor="w", padx=15, pady=(13, 3))
        ctk.CTkLabel(card, text=value, text_color=TEXT, font=self.font(22, "bold")).pack(anchor="w", padx=15)
        ctk.CTkLabel(card, text=note, text_color=DIM, font=self.font(9)).pack(
            anchor="w", padx=15, pady=(3, 13))

    def empty(self, title, desc, button, command):
        panel = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=18)
        panel.pack(fill="x", padx=4, pady=15)
        ctk.CTkLabel(panel, text="◇", text_color=self.accent, font=self.font(42, "bold")).pack(pady=(22, 3))
        ctk.CTkLabel(panel, text=title, text_color=TEXT, font=self.font(18, "bold")).pack()
        ctk.CTkLabel(panel, text=desc, text_color=MUTED, font=self.font(11),
                     wraplength=600, justify="center").pack(pady=(6, 15))
        ctk.CTkButton(panel, text=button, command=command, height=38, width=190,
                      fg_color=self.accent, hover_color=shade(self.accent),
                      text_color="#FFFFFF", font=self.font(10, "bold")).pack(pady=(0, 22))

    def render_home(self):
        total = len(self.games)
        total_time = sum(int(s.get("seconds", 0)) for s in self.stats.values())
        played = [g for g in self.games if self.stats.get(g["id"], {}).get("last_played")]
        latest = max(played, key=lambda g: self.stats[g["id"]]["last_played"]) if played else None

        intro = ctk.CTkFrame(self.content, fg_color="transparent")
        intro.pack(fill="x", padx=4, pady=(6, 10))
        ctk.CTkLabel(intro, text="YOUR GAMES. YOUR WORLD.", text_color=self.accent,
                     font=self.font(10, "bold")).pack(anchor="w")
        ctk.CTkLabel(intro, text="Ready for your next session?", text_color=TEXT,
                     font=self.font(28, "bold")).pack(anchor="w", pady=(5, 0))

        self.carousel_host = ctk.CTkFrame(self.content, fg_color="transparent")
        self.carousel_host.pack(fill="x", padx=4)
        self.render_featured_carousel()

        stats = ctk.CTkFrame(self.content, fg_color="transparent")
        stats.pack(fill="x", padx=4, pady=(5, 13))
        self.stat_card(stats, "GAMES IN LIBRARY", str(total), "all launchers")
        self.stat_card(stats, "GAMETIME", fmt_time(total_time), "launched on GameHub")
        self.stat_card(stats, "FAVORITES", str(len(self.settings["favorites"])), "favorites")

        if latest:
            self.hero(latest, "Continue from where you left to", fmt_time(self.stats[latest["id"]].get("seconds", 0)) + " played",
                      "Play now", lambda g=latest: self.play(g))
        elif self.games:
            self.hero(self.games[0], "Your library is ready", "Start your gaming session.",
                      "Open library", lambda: self.show_page("Library"))
        else:
            self.empty("GameHub is ready for updates", "Install games from Steam or Epic Games, or import your own EXE-file.",
                       "Import your first game", self.add_game)

        recent = sorted(played, key=lambda g: self.stats[g["id"]].get("last_played", 0), reverse=True) if played else self.games[:6]
        self.section("Last played", "Favorites", "Whole library", lambda: self.show_page("Library"))
        if recent:
            self.grid_games(recent[:6], columns=3, compact=True)

        self.section("Manage", "Manage your gaming world.")
        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=(0, 18))
        self.action_tile(row, "＋", "Import a game", "Import your own game", self.add_game)
        self.action_tile(row, "▦", "Library", "Start your gaming session", lambda: self.show_page("Library"))

    def rotate_featured(self):
        """Advance the home-page feature every ten seconds when enabled."""
        enabled = bool(self.settings.get("carousel_enabled", True))
        pause_hover = bool(self.settings.get("carousel_pause_hover", True))
        if enabled and self.page == "Home" and not (pause_hover and self.carousel_hovered):
            if len(FEATURED_GAMES) > 1:
                self.featured_index = (self.featured_index + 1) % len(FEATURED_GAMES)
                self.render_featured_carousel()
        try:
            self.featured_job = self.after(10000, self.rotate_featured)
        except tk.TclError:
            self.featured_job = None

    def bind_carousel_hover(self, widget):
        """Pause rotation while the pointer is anywhere inside the carousel."""
        widget.bind("<Enter>", lambda _event: setattr(self, "carousel_hovered", True), add="+")
        widget.bind("<Leave>", lambda _event: self.after_idle(self.check_carousel_pointer), add="+")
        for child in widget.winfo_children():
            self.bind_carousel_hover(child)

    def check_carousel_pointer(self):
        try:
            widget = self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery())
            panel = getattr(self, "carousel_panel", None)
            inside = False
            while widget is not None:
                if widget is panel:
                    inside = True
                    break
                widget = getattr(widget, "master", None)
            self.carousel_hovered = inside
        except (tk.TclError, AttributeError):
            self.carousel_hovered = False

    def set_carousel_option(self, key, value):
        self.settings[key] = bool(value)
        self.save()
        self.toast("Carousel settings saved")

    def change_featured(self, step):
        self.featured_index = (self.featured_index + step) % len(FEATURED_GAMES)
        self.render_featured_carousel()

    def select_featured(self, index):
        self.featured_index = index % len(FEATURED_GAMES)
        self.render_featured_carousel()

    def save_featured(self, game):
        saved = self.settings.setdefault("featured_saved", [])
        if game["id"] in saved:
            saved.remove(game["id"])
            self.toast(f"{game['name']} removed from your wishlist")
        else:
            saved.append(game["id"])
            self.toast(f"{game['name']} saved to your wishlist")
        self.save()
        self.render_featured_carousel()

    def render_featured_carousel(self):
        """Refresh only the featured banner, not the whole home page."""
        host = getattr(self, "carousel_host", None)
        if host is None or not host.winfo_exists():
            return
        for child in host.winfo_children():
            child.destroy()
        game = FEATURED_GAMES[self.featured_index % len(FEATURED_GAMES)]
        saved = game["id"] in self.settings.get("featured_saved", [])

        panel = ctk.CTkFrame(
            host, fg_color=SURFACE, corner_radius=19,
            border_width=1, border_color=BORDER, height=285
        )
        panel.pack(fill="x", pady=(8, 15))
        panel.pack_propagate(False)
        self.carousel_panel = panel

        art = ctk.CTkFrame(
            panel, width=420, fg_color=tint(game["name"]), corner_radius=14
        )
        art.pack(side="left", fill="y", padx=11, pady=11)
        art.pack_propagate(False)
        cover_label = ctk.CTkLabel(
            art, text=game["name"][:1].upper(), text_color=TEXT,
            font=self.font(66, "bold")
        )
        cover_label.pack(expand=True)
        self.load_image(game.get("cover"), (420, 263), cover_label)

        info = ctk.CTkFrame(panel, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=(22, 8), pady=22)
        ctk.CTkLabel(
            info, text="Featured • GameHub Picks", text_color=self.accent,
            font=self.font(9, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            info, text=game["name"], text_color=TEXT,
            font=self.font(27, "bold"), wraplength=560, justify="left"
        ).pack(anchor="w", pady=(7, 3))
        ctk.CTkLabel(
            info, text=game["tag"], text_color=MUTED,
            font=self.font(9, "bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            info, text=game["description"], text_color=MUTED,
            font=self.font(12), wraplength=560, justify="left"
        ).pack(anchor="w", pady=(8, 8))

        controls = ctk.CTkFrame(info, fg_color="transparent")
        controls.pack(anchor="w", fill="x", pady=(3, 0))
        ctk.CTkButton(
            controls,
            text="★  SAVED" if saved else "☆  Save to wishlist",
            command=lambda g=game: self.save_featured(g),
            height=36, width=180, corner_radius=9,
            fg_color=self.accent, hover_color=shade(self.accent),
            text_color="#FFFFFF", font=self.font(9, "bold")
        ).pack(side="left")

        nav = ctk.CTkFrame(panel, fg_color="transparent")
        nav.pack(side="right", padx=12, pady=12, anchor="se")
        ctk.CTkButton(
            nav, text="‹", width=34, height=34, corner_radius=9,
            fg_color=CARD, hover_color=CARD_HOVER, text_color=TEXT,
            font=self.font(19, "bold"),
            command=lambda: self.change_featured(-1)
        ).pack(side="left", padx=(0, 5))
        ctk.CTkButton(
            nav, text="›", width=34, height=34, corner_radius=9,
            fg_color=CARD, hover_color=CARD_HOVER, text_color=TEXT,
            font=self.font(19, "bold"),
            command=lambda: self.change_featured(1)
        ).pack(side="left")

        dots = ctk.CTkFrame(info, fg_color="transparent")
        dots.pack(anchor="w", pady=(9, 0))
        for index in range(len(FEATURED_GAMES)):
            ctk.CTkButton(
                dots, text="", width=18 if index == self.featured_index else 8,
                height=5, corner_radius=4,
                fg_color=self.accent if index == self.featured_index else BORDER,
                hover_color=self.accent,
                command=lambda i=index: self.select_featured(i)
            ).pack(side="left", padx=(0, 5))
        self.bind_carousel_hover(panel)

    def hero(self, game, eyebrow, detail, button, command):
        panel = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=20, height=235,
                             border_width=1, border_color=BORDER)
        panel.pack(fill="x", padx=4, pady=(5, 14))
        panel.pack_propagate(False)
        art = ctk.CTkFrame(panel, width=285, fg_color=tint(game["name"]), corner_radius=14)
        art.pack(side="left", fill="y", padx=12, pady=12)
        art.pack_propagate(False)
        label = ctk.CTkLabel(art, text=game["name"][:1].upper(), text_color=TEXT, font=self.font(68, "bold"))
        label.pack(expand=True)
        self.load_image(game.get("cover"), (285, 210), label)
        info = ctk.CTkFrame(panel, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, padx=22, pady=22)
        ctk.CTkLabel(info, text=eyebrow, text_color=self.accent, font=self.font(10, "bold")).pack(anchor="w")
        ctk.CTkLabel(info, text=game["name"], text_color=TEXT, font=self.font(27, "bold"),
                     wraplength=550).pack(anchor="w", pady=(8, 5))
        ctk.CTkLabel(info, text=detail, text_color=MUTED, font=self.font(12)).pack(anchor="w")
        ctk.CTkButton(info, text=button, command=command, height=40, width=155,
                      fg_color=self.accent, hover_color=shade(self.accent),
                      text_color="#FFFFFF", font=self.font(11, "bold")).pack(anchor="w", pady=(18, 0))

    def action_tile(self, parent, icon, title, subtitle, command):
        ctk.CTkButton(parent, text=f"{icon}   {title}\n      {subtitle}", command=command,
                      height=78, anchor="w", fg_color=SURFACE, hover_color=CARD_HOVER,
                      text_color=TEXT, corner_radius=14, font=self.font(12, "bold")).pack(
                          side="left", fill="x", expand=True, padx=(0, 9))

    def filtered(self, games):
        query = self.search_var.get().strip().casefold()
        result = [g for g in games if not query or query in g["name"].casefold()]
        if self.source_filter != "All":
            source = self.source_filter.lower()
            result = [g for g in result if g.get("source", "custom") == source]
        if self.genre_filter != "All genres":
            result = [g for g in result if (g.get("genre") or "Other").casefold() == self.genre_filter.casefold()]
        if self.install_filter == "Installed":
            result = [g for g in result if self.is_installed(g)]
        elif self.install_filter == "Not installed":
            result = [g for g in result if not self.is_installed(g)]
        if self.favorites_only:
            favorites = set(self.settings.get("favorites", []))
            result = [g for g in result if g["id"] in favorites]
        order = self.sort_var.get()
        if order == "Name Z–A":
            result.sort(key=lambda g: g["name"].casefold(), reverse=True)
        elif order == "Most played":
            result.sort(key=lambda g: self.stats.get(g["id"], {}).get("seconds", 0), reverse=True)
        elif order == "Last played":
            result.sort(key=lambda g: self.stats.get(g["id"], {}).get("last_played", 0), reverse=True)
        elif order == "Playtime: low to high":
            result.sort(key=lambda g: self.stats.get(g["id"], {}).get("seconds", 0))
        else:
            result.sort(key=lambda g: g["name"].casefold())
        return result

    def is_installed(self, game):
        launch = game.get("launch", {})
        if launch.get("exe"):
            exe = Path(launch["exe"]).expanduser()
            if not exe.is_absolute():
                exe = (ROOT / exe).resolve()
            return exe.is_file()
        # Steam and Epic entries are discovered from their installed-game manifests.
        return game.get("source") in ("steam", "epic")

    def filter_bar(self):
        bar = ctk.CTkFrame(self.content, fg_color="transparent")
        bar.pack(fill="x", padx=4, pady=(0, 9))
        source_values = ["All", "Steam", "Epic", "Custom"]
        for value in source_values:
            selected = value == self.source_filter
            ctk.CTkButton(bar, text=value, command=lambda v=value: self.set_filter(v),
                          height=31, width=70, corner_radius=15,
                          fg_color=self.accent if selected else SURFACE,
                          hover_color=shade(self.accent) if selected else CARD_HOVER,
                          text_color="#FFFFFF" if selected else MUTED,
                          font=self.font(10, "bold")).pack(side="left", padx=(0, 6))
        genres = sorted({(g.get("genre") or "Other").strip() for g in self.games if (g.get("genre") or "").strip()}, key=str.casefold)
        genre_values = ["All genres", *genres]
        if self.genre_filter not in genre_values:
            self.genre_filter = "All genres"
        ctk.CTkOptionMenu(bar, variable=tk.StringVar(value=self.genre_filter), values=genre_values,
                          width=130, height=31, fg_color=SURFACE, button_color=CARD_HOVER,
                          dropdown_fg_color=SURFACE, font=self.font(10),
                          command=self.set_genre_filter).pack(side="left", padx=(4, 6))
        ctk.CTkOptionMenu(bar, variable=tk.StringVar(value=self.install_filter),
                          values=["All games", "Installed", "Not installed"],
                          width=125, height=31, fg_color=SURFACE, button_color=CARD_HOVER,
                          dropdown_fg_color=SURFACE, font=self.font(10),
                          command=self.set_install_filter).pack(side="left", padx=3)
        ctk.CTkButton(bar, text="★ Favorites" if self.favorites_only else "☆ Favorites",
                      command=self.toggle_favorites_filter, height=31, width=105,
                      corner_radius=15, fg_color=self.accent if self.favorites_only else SURFACE,
                      hover_color=CARD_HOVER, text_color=TEXT, font=self.font(10, "bold")).pack(side="left", padx=5)
        ctk.CTkOptionMenu(bar, variable=self.sort_var,
                          values=["Last played", "Name A–Z", "Name Z–A", "Most played", "Playtime: low to high"],
                          width=165, height=31, fg_color=SURFACE, button_color=CARD_HOVER,
                          dropdown_fg_color=SURFACE, font=self.font(10),
                          command=lambda _: self.render()).pack(side="right")

    def set_filter(self, value):
        self.source_filter = value
        self.render()

    def set_genre_filter(self, value):
        self.genre_filter = value
        self.render()

    def set_install_filter(self, value):
        self.install_filter = value
        self.render()

    def toggle_favorites_filter(self):
        self.favorites_only = not self.favorites_only
        self.render()

    def render_library(self):
        self.section("Your library", f"{len(self.games)} games detected • cinematic library", "Add game", self.add_game)
        self.filter_bar()
        games = self.filtered(self.games)
        ctk.CTkLabel(self.content, text=f"SHOWING {len(games)} / {len(self.games)} GAMES",
                     text_color=DIM, font=self.font(9, "bold")).pack(anchor="w", padx=8, pady=(0, 5))
        if games:
            self.grid_games(games, columns=4)
        else:
            self.empty("No games match these filters", "Try changing the platform, genre, installation status or search.",
                       "Reset filters", self.reset_library_filters)

    def reset_library_filters(self):
        self.source_filter = "All"
        self.genre_filter = "All genres"
        self.install_filter = "All games"
        self.favorites_only = False
        self.search_var.set("")
        self.sort_var.set("Last played")
        self.render()

    def render_favorites(self):
        favorites = set(self.settings["favorites"])
        games = self.filtered([g for g in self.games if g["id"] in favorites])
        self.section("Favorites", f"{len(games)} games in favorites")
        if games:
            self.grid_games(games, columns=4)
        else:
            self.empty("No favorites yet", "Press the star in the games info board.",
                       "Browse library", lambda: self.show_page("Library"))

    def grid_games(self, games, columns=4, compact=False):
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 14))
        for col in range(columns):
            grid.grid_columnconfigure(col, weight=1, uniform="gamecards")
        for index, game in enumerate(games):
            self.game_card(grid, game, compact).grid(row=index // columns, column=index % columns,
                                                     padx=5, pady=6, sticky="nsew")

    def game_card(self, parent, game, compact=False):
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=15,
                            border_width=1, border_color=BORDER)
        height = 125 if compact else 170
        art = ctk.CTkFrame(card, height=height, fg_color=tint(game["name"]), corner_radius=11)
        art.pack(fill="x", padx=8, pady=(8, 7))
        art.pack_propagate(False)
        image = ctk.CTkLabel(art, text=game["name"][:1].upper(), text_color=TEXT,
                             font=self.font(43, "bold"))
        image.pack(expand=True)
        self.load_image(game.get("cover"), (340, height * 2), image)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(fill="x", padx=11)
        ctk.CTkLabel(info, text=game["name"], text_color=TEXT, font=self.font(12, "bold"),
                     anchor="w", justify="left", wraplength=190).pack(fill="x", anchor="w")
        source = game["source"]
        ctk.CTkLabel(info, text=source.upper(), text_color=SOURCE_COLORS.get(source, MUTED),
                     font=self.font(9, "bold")).pack(anchor="w", pady=(3, 0))
        stat = self.stats.get(game["id"], {})
        if stat.get("seconds"):
            ctk.CTkLabel(info, text=fmt_time(stat["seconds"]) + " played",
                         text_color=MUTED, font=self.font(9)).pack(anchor="w", pady=(3, 0))

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(fill="x", padx=8, pady=(9, 9))
        ctk.CTkButton(actions, text="▶  Launch", command=lambda g=game: self.play(g),
                      height=33, fg_color=self.accent, hover_color=shade(self.accent),
                      text_color="#FFFFFF", font=self.font(10, "bold")).pack(
                          side="left", fill="x", expand=True)
        fav = game["id"] in self.settings["favorites"]
        ctk.CTkButton(actions, text="★" if fav else "☆", width=37, height=33,
                      fg_color=SURFACE, hover_color=CARD_HOVER, text_color=self.accent,
                      font=self.font(15), command=lambda g=game: self.favorite(g)).pack(side="right", padx=(6, 0))
        ctk.CTkButton(actions, text="···", width=37, height=33, fg_color=SURFACE,
                      hover_color=CARD_HOVER, text_color=TEXT,
                      command=lambda g=game: self.details(g)).pack(side="right", padx=(6, 0))
        return card

    def details(self, game):
        win = ctk.CTkToplevel(self)
        win.title(game["name"])
        win.geometry("650x520")
        win.configure(fg_color=BG)
        win.transient(self)
        body = ctk.CTkScrollableFrame(win, fg_color=BG)
        body.pack(fill="both", expand=True, padx=18, pady=18)
        self.section_in(body, game["name"], game["source"].upper())
        stat = self.stats.get(game["id"], {})
        for label, value in [
            ("Playtime", fmt_time(stat.get("seconds", 0))),
            ("Launches", str(stat.get("launches", 0))),
            ("Genre", game.get("genre") or "No genre set"),
            ("Executable", game.get("launch", {}).get("exe") or game.get("launch", {}).get("url") or "No executable selected"),
            ("Description", game.get("description") or "No description."),
        ]:
            row = ctk.CTkFrame(body, fg_color=SURFACE, corner_radius=10)
            row.pack(fill="x", pady=4)
            ctk.CTkLabel(row, text=label.upper(), width=125, anchor="w",
                         text_color=MUTED, font=self.font(9, "bold")).pack(side="left", padx=12, pady=12)
            ctk.CTkLabel(row, text=value, anchor="w", justify="left", wraplength=400,
                         text_color=TEXT, font=self.font(10)).pack(side="left", fill="x", expand=True, padx=8)
        ctk.CTkButton(body, text="Play now", command=lambda: self.play(game),
                      fg_color=self.accent, hover_color=shade(self.accent),
                      text_color="#FFFFFF").pack(anchor="w", pady=12)
        if game["source"] == "custom":
            ctk.CTkButton(body, text="Edit", command=lambda: (win.destroy(), self.edit_game(game)),
                          fg_color=SURFACE, hover_color=CARD_HOVER).pack(anchor="w", pady=4)
            ctk.CTkButton(body, text="Remove",
                          command=lambda: self.remove_game(game, win),
                          fg_color="#512532", hover_color="#713344").pack(anchor="w", pady=4)

    def section_in(self, parent, title, subtitle):
        ctk.CTkLabel(parent, text=title, text_color=TEXT, font=self.font(24, "bold")).pack(anchor="w")
        ctk.CTkLabel(parent, text=subtitle, text_color=self.accent, font=self.font(10, "bold")).pack(anchor="w", pady=(3, 15))

    def render_statistics(self):
        total = sum(int(s.get("seconds", 0)) for s in self.stats.values())
        launches = sum(int(s.get("launches", 0)) for s in self.stats.values())
        played = [g for g in self.games if self.stats.get(g["id"], {}).get("seconds", 0) > 0]
        self.section("GameHub Replay", "Events recorded in this account / computer")
        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=8)
        self.stat_card(row, "TOTAL PLAYTIME", fmt_time(total), "All games")
        self.stat_card(row, "LAUNCHES", str(launches), "Within GameHub")
        self.stat_card(row, "PLAYED GAMES", str(len(played)), "Within GameHub")
        self.section("Most played", "Sorted within the playtime")
        ordered = sorted(self.games, key=lambda g: self.stats.get(g["id"], {}).get("seconds", 0), reverse=True)
        if not played:
            self.empty("No stats yet", "Launch a game in GameHub to start the tracking.",
                       "Open library", lambda: self.show_page("Library"))
            return
        for index, game in enumerate(ordered[:15], 1):
            seconds = self.stats.get(game["id"], {}).get("seconds", 0)
            line = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=11)
            line.pack(fill="x", padx=5, pady=4)
            ctk.CTkLabel(line, text=f"#{index}", width=45, text_color=self.accent,
                         font=self.font(12, "bold")).pack(side="left", padx=10, pady=12)
            ctk.CTkLabel(line, text=game["name"], text_color=TEXT,
                         font=self.font(11, "bold")).pack(side="left", padx=8)
            ctk.CTkLabel(line, text=fmt_time(seconds), text_color=MUTED,
                         font=self.font(10, "bold")).pack(side="right", padx=18)

    def load_offers(self):
        if self.store_loading:
            return
        self.store_loading = True
        self.store_error = ""
        self.toast("Searching for offers...")
        if self.page == "Store":
            self.render()

        def worker():
            result = []
            error = ""
            endpoints = (
                "https://store.steampowered.com/api/featuredcategories/?cc=fi&l=finnish&filters=specials",
                "https://store.steampowered.com/api/featuredcategories/?cc=fi&l=english&filters=specials",
                "https://store.steampowered.com/api/featured/?cc=fi&l=english",
            )
            for endpoint in endpoints:
                try:
                    data = get_json(endpoint)
                    items = data.get("specials", {}).get("items", [])
                    if not items:
                        items = data.get("specials", [])
                    if not items:
                        for key in ("top_sellers", "new_releases", "coming_soon"):
                            section = data.get(key)
                            if isinstance(section, dict):
                                items = section.get("items", [])
                            elif isinstance(section, list):
                                items = section
                            if items:
                                break
                    for item in items:
                        appid = item.get("id") or item.get("appid")
                        if not appid:
                            continue
                        if any(str(o["url"].rsplit("/", 1)[-1]) == str(appid) for o in result):
                            continue
                        name = item.get("name") or item.get("localized_name") or "Unknown"
                        result.append({
                            "name": name,
                            "cover": item.get("header_image") or item.get("large_capsule_image") or
                                     f"https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{appid}/header.jpg",
                            "discount": int(item.get("discount_percent", 0) or 0),
                            "price": int(item.get("final_price", 0) or 0) / 100,
                            "original": int(item.get("original_price", 0) or 0) / 100,
                            "url": f"https://store.steampowered.com/app/{appid}",
                        })
                    if result:
                        break
                except Exception as exc:
                    error = str(exc)
            if not result:
                error = error or "Steam did not return any offers. Check your connection and try again."
            self.queue.put(("offers", (result, error)))
        threading.Thread(target=worker, daemon=True).start()

    def render_store(self):
        self.section("Games and Offers", "Discover deals and new games",
                     "Refresh", self.load_offers)
        ctk.CTkLabel(self.content, text="GameHub is reponsible only for GameHub Originals game payments.",
                     text_color=MUTED, font=self.font(10)).pack(anchor="w", padx=7, pady=(0, 12))
        if self.store_loading:
            self.empty("Loading offers", "Fetching current discounts and prices.",
                       "LOADING...", lambda: None)
            return
        if not self.offers:
            if self.store_error:
                self.empty("Could not load offers", self.store_error,
                           "TRY AGAIN", self.load_offers)
            else:
                self.empty("Find your next favorite game", "Load current offers.",
                           "LOAD OFFERS", self.load_offers)
            return
        query = self.search_var.get().strip().casefold()
        offers = [o for o in self.offers if not query or query in o["name"].casefold()]
        if offers:
            featured = offers[0]
            banner = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=17,
                                  border_width=1, border_color=BORDER, height=220)
            banner.pack(fill="x", padx=4, pady=(0, 12))
            banner.pack_propagate(False)
            artwork = ctk.CTkLabel(banner, text="", width=390, height=200,
                                   fg_color=tint(featured["name"]), corner_radius=12)
            artwork.pack(side="left", padx=10, pady=10)
            self.load_image(featured.get("cover"), (390, 200), artwork)
            details = ctk.CTkFrame(banner, fg_color="transparent")
            details.pack(side="left", fill="both", expand=True, padx=20, pady=20)
            ctk.CTkLabel(details, text="FEATURED DEAL", text_color=self.accent,
                         font=self.font(10, "bold")).pack(anchor="w")
            ctk.CTkLabel(details, text=featured["name"], text_color=TEXT,
                         font=self.font(23, "bold"), wraplength=570,
                         justify="left").pack(anchor="w", pady=(7, 5))
            ctk.CTkLabel(details,
                         text=f"-{featured['discount']}%   €{featured['price']:.2f}   (was €{featured['original']:.2f})",
                         text_color=GREEN, font=self.font(13, "bold")).pack(anchor="w", pady=(0, 11))
            ctk.CTkButton(details, text="View deal", height=38, width=190,
                          fg_color=self.accent, hover_color=shade(self.accent),
                          text_color="#FFFFFF",
                          command=lambda u=featured["url"]: open_url(u)).pack(anchor="w")
            offers = offers[1:]
            if not offers:
                return
            self.section("More offers", f"{len(self.offers) - 1} more games on sale")
        grid = ctk.CTkFrame(self.content, fg_color="transparent")
        grid.pack(fill="x")
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1, uniform="offers")
        if not offers:
            self.empty("No matching offers", "Try another game name or clear the search.",
                       "CLEAR SEARCH", lambda: self.search_var.set(""))
            return
        for i, offer in enumerate(offers):
            card = ctk.CTkFrame(grid, fg_color=CARD, corner_radius=14)
            card.grid(row=i//3, column=i%3, padx=5, pady=6, sticky="nsew")
            art = ctk.CTkLabel(card, text="", height=110, fg_color=tint(offer["name"]), corner_radius=10)
            art.pack(fill="x", padx=8, pady=8)
            self.load_image(offer.get("cover"), (320, 110), art)
            ctk.CTkLabel(card, text=offer["name"], text_color=TEXT,
                         font=self.font(11, "bold"), wraplength=190).pack(anchor="w", padx=11)
            ctk.CTkLabel(card, text=f"-{offer['discount']}%   €{offer['price']:.2f}  (ennen €{offer['original']:.2f})",
                         text_color=GREEN, font=self.font(10, "bold")).pack(anchor="w", padx=11, pady=5)
            ctk.CTkButton(card, text="View offer", height=31,
                          fg_color=self.accent, hover_color=shade(self.accent),
                          text_color="#FFFFFF", command=lambda u=offer["url"]: open_url(u)).pack(
                              fill="x", padx=9, pady=(3, 10))

    def render_settings(self):
        self.section("Customize GameHub", "Select your preferred launcher theme and display settings")
        panel = ctk.CTkFrame(self.content, fg_color=SURFACE, corner_radius=16)
        panel.pack(fill="x", padx=4, pady=6)
        ctk.CTkLabel(panel, text="THEME COLOR", text_color=MUTED,
                     font=self.font(10, "bold")).pack(anchor="w", padx=20, pady=(19, 10))
        swatches = ctk.CTkFrame(panel, fg_color="transparent")
        swatches.pack(anchor="w", padx=16, pady=(0, 18))
        for i, color in enumerate(ACCENTS):
            ctk.CTkButton(swatches, text="✓" if i == int(self.settings.get("accent", 0)) else "",
                          width=42, height=42, corner_radius=13, fg_color=color,
                          hover_color=shade(color), text_color="#FFFFFF",
                          command=lambda n=i: self.set_accent(n)).pack(side="left", padx=5)
        ctk.CTkFrame(panel, height=1, fg_color=BORDER).pack(fill="x", padx=20)
        ctk.CTkLabel(panel, text="DISPLAY", text_color=MUTED,
                     font=self.font(10, "bold")).pack(anchor="w", padx=20, pady=(17, 8))
        ctk.CTkButton(panel, text="Change to fullscreen (F11)", command=self.toggle_fullscreen,
                      height=38, fg_color=CARD, hover_color=CARD_HOVER,
                      text_color=TEXT).pack(anchor="w", padx=20, pady=(0, 17))
        ctk.CTkFrame(panel, height=1, fg_color=BORDER).pack(fill="x", padx=20)
        ctk.CTkLabel(panel, text="HOME CAROUSEL", text_color=MUTED,
                     font=self.font(10, "bold")).pack(anchor="w", padx=20, pady=(17, 8))
        carousel_var = ctk.BooleanVar(value=bool(self.settings.get("carousel_enabled", True)))
        ctk.CTkSwitch(panel, text="Automatic featured-game rotation", variable=carousel_var,
                      progress_color=self.accent, command=lambda: self.set_carousel_option("carousel_enabled", carousel_var.get())).pack(anchor="w", padx=20, pady=5)
        hover_var = ctk.BooleanVar(value=bool(self.settings.get("carousel_pause_hover", True)))
        ctk.CTkSwitch(panel, text="Pause rotation while hovering", variable=hover_var,
                      progress_color=self.accent, command=lambda: self.set_carousel_option("carousel_pause_hover", hover_var.get())).pack(anchor="w", padx=20, pady=(5, 16))
        ctk.CTkFrame(panel, height=1, fg_color=BORDER).pack(fill="x", padx=20)
        ctk.CTkLabel(panel, text="LIBRARY", text_color=MUTED,
                     font=self.font(10, "bold")).pack(anchor="w", padx=20, pady=(17, 8))
        ctk.CTkButton(panel, text="Open your games folder", command=lambda: open_folder(GAMES_DIR),
                      height=38, fg_color=CARD, hover_color=CARD_HOVER,
                      text_color=TEXT).pack(anchor="w", padx=20, pady=(0, 8))
        ctk.CTkButton(panel, text="Refresh recognized games", command=self.refresh_games,
                      height=38, fg_color=CARD, hover_color=CARD_HOVER,
                      text_color=TEXT).pack(anchor="w", padx=20, pady=(0, 18))
        ctk.CTkLabel(self.content, text=f"GameHub {VERSION} • Your library and settings are stored locally.",
                     text_color=DIM, font=self.font(10)).pack(anchor="w", padx=8, pady=14)

    def add_game(self):
        GameEditor(self, self.refresh_games)

    def edit_game(self, game):
        data = read_json(Path(game["config_file"]), {})
        data["config_file"] = game["config_file"]
        GameEditor(self, self.refresh_games, data)

    def remove_game(self, game, window=None):
        if not messagebox.askyesno("Remove Game", f"Remove {game['name']} from GameHub?\nThis will not delete the game from your computer."):
            return
        try:
            Path(game["config_file"]).unlink(missing_ok=True)
        except OSError as exc:
            messagebox.showerror("Error", str(exc))
            return
        if window:
            window.destroy()
        self.refresh_games()
        self.toast("Game removed from GameHub")

    def favorite(self, game):
        favs = self.settings.setdefault("favorites", [])
        if game["id"] in favs:
            favs.remove(game["id"])
            msg = "Removed from favorites"
        else:
            favs.append(game["id"])
            msg = "Added to favorites"
        self.save()
        self.toast(msg)
        self.render()

    def play(self, game):
        try:
            process = launch_game(game)
        except Exception as exc:
            messagebox.showerror("Failed to launch game", str(exc))
            return
        stat = self.stats.setdefault(game["id"], {"seconds": 0, "launches": 0, "last_played": 0})
        stat["launches"] = int(stat.get("launches", 0)) + 1
        stat["last_played"] = time.time()
        self.save()
        self.toast(f"Launching: {game['name']}")
        if process is not None:
            def tracker():
                start = time.time()
                try:
                    runtime = process.wait()
                    elapsed = runtime if isinstance(process, EpicProcessMonitor) else int(time.time() - start)
                    stat["seconds"] = int(stat.get("seconds", 0)) + elapsed
                    write_json(STATS_FILE, self.stats)
                    self.queue.put(("stats", None))
                except Exception:
                    pass
            threading.Thread(target=tracker, daemon=True).start()
        self.side_games.configure(text=f"{len(self.games)} GAMES")

    def set_accent(self, index):
        self.settings["accent"] = index
        self.save()
        self.show_page("Settings")
        self.toast("Background color updated")

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.attributes("-fullscreen", self.fullscreen)
        self.settings["fullscreen"] = self.fullscreen
        self.save()

    def load_image(self, reference, size, label):
        if not reference:
            return
        key = (str(reference), size)
        if key in self.image_cache:
            label.configure(image=self.image_cache[key], text="")
            return
        if key in self.image_requests:
            return
        self.image_requests.add(key)
        try:
            self.pool.submit(self.fetch_image, str(reference), size, label)
        except RuntimeError:
            self.image_requests.discard(key)

    def fetch_image(self, reference, size, label):
        key = (str(reference), size)
        try:
            source = reference
            if reference.lower().startswith(("http://", "https://")):
                cache = COVERS_DIR / (hashlib.sha256(reference.encode()).hexdigest() + ".img")
                if not cache.exists():
                    req = urllib.request.Request(reference, headers=USER_AGENT)
                    with urllib.request.urlopen(req, timeout=12) as response:
                        data = response.read(8_000_000)
                    cache.write_bytes(data)
                source = cache
            with Image.open(source) as img:
                result = ImageOps.fit(img.convert("RGB"), size, method=Image.Resampling.LANCZOS)
            self.queue.put(("image", (reference, size, result, label)))
        except Exception:
            pass
        finally:
            self.image_requests.discard(key)

    def poll_queue(self):
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "image":
                    ref, size, img, label = payload
                    cimg = ctk.CTkImage(light_image=img, dark_image=img, size=size)
                    self.image_cache[(ref, size)] = cimg
                    try:
                        if label.winfo_exists():
                            label.configure(image=cimg, text="")
                    except tk.TclError:
                        pass
                elif kind == "stats":
                    self.side_time.configure(text=fmt_time(sum(int(s.get("seconds", 0)) for s in self.stats.values())) + " played")
                    if self.page == "Statistics":
                        self.render()
                elif kind == "offers":
                    result, error = payload
                    self.offers = result or []
                    self.store_loading = False
                    self.store_error = error or ""
                    if self.page == "Store":
                        self.render()
                    if self.offers:
                        self.toast(f"{len(self.offers)} offers loaded")
                    else:
                        self.toast("Offers could not be loaded")
        except queue.Empty:
            pass
        try:
            self.after(140, self.poll_queue)
        except tk.TclError:
            pass

    def toast(self, message):
        try:
            if hasattr(self, "toast_label"):
                self.toast_label.destroy()
        except tk.TclError:
            pass
        self.toast_label = ctk.CTkLabel(self, text=f"  ✓  {message}  ",
                                        fg_color="#202D3E", text_color=TEXT,
                                        corner_radius=11, height=39, font=self.font(10, "bold"))
        self.toast_label.place(relx=1, rely=1, x=-24, y=-20, anchor="se")
        if self.toast_job:
            try:
                self.after_cancel(self.toast_job)
            except tk.TclError:
                pass
        self.toast_job = self.after(2600, self.hide_toast)

    def hide_toast(self):
        try:
            self.toast_label.destroy()
        except (AttributeError, tk.TclError):
            pass
        self.toast_job = None

    def close(self):
        self.save()
        if self.featured_job:
            try:
                self.after_cancel(self.featured_job)
            except tk.TclError:
                pass
        try:
            self.pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    app = GameHub()
    app.mainloop()
