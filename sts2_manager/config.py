from __future__ import annotations

import json
import os
import re
import string
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

STEAM_APP_ID = "2868840"
STEAM64_OFFSET = 76561197960265728


def get_app_dir() -> Path:
    """Returns the persistent directory for config.json and .cache (PyInstaller-safe)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


PROJECT_ROOT = get_app_dir()
CONFIG_FILE = PROJECT_ROOT / "config.json"
CACHE_DIR = PROJECT_ROOT / ".cache"
THUMB_CACHE_DIR = CACHE_DIR / "thumbnails"
LOCAL_THUMB_CACHE_DIR = CACHE_DIR / "local_thumbs"
STEAM_META_CACHE_FILE = CACHE_DIR / "steam_meta.json"


@dataclass
class AppConfig:
    workshop_dir: str = ""
    local_mods_dir: str = ""
    settings_save_path: str = ""
    subscriptions_vdf_path: str = ""
    fetch_steam_thumbnails: bool = True
    prefer_steam_title: bool = False

    def ensure_dirs(self) -> None:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        LOCAL_THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def has_valid_mod_source(self) -> bool:
        return bool(
            (self.workshop_dir and Path(self.workshop_dir).is_dir())
            or (self.local_mods_dir and Path(self.local_mods_dir).is_dir())
        )

    def has_valid_settings_save(self) -> bool:
        return bool(self.settings_save_path and Path(self.settings_save_path).is_file())


def _read_steam_roots_from_registry() -> list[Path]:
    """Reads Steam install path(s) from Windows Registry."""
    roots: list[Path] = []
    if sys.platform != "win32":
        return roots
    try:
        import winreg
    except ImportError:
        return roots

    reg_queries = [
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ]
    for hive, subkey, value_name in reg_queries:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                raw_val, _ = winreg.QueryValueEx(key, value_name)
                if isinstance(raw_val, str) and raw_val.strip():
                    p = Path(os.path.normpath(raw_val.strip()))
                    if p.is_dir() and p not in roots:
                        roots.append(p)
        except OSError:
            continue
    return roots


def _candidate_steam_roots() -> list[Path]:
    """Combines Registry-detected Steam paths with common fallback paths across drives."""
    candidates: list[Path] = _read_steam_roots_from_registry()

    if sys.platform == "win32":
        drives = [f"{d}:" for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
        for drive in drives:
            for sub in (
                "Program Files (x86)\\Steam",
                "Program Files\\Steam",
                "Steam",
                "steam",
                "Games\\Steam",
                "SteamLibrary",
            ):
                p = Path(f"{drive}\\{sub}")
                if p.is_dir() and p not in candidates:
                    candidates.append(p)
    else:
        for sub in (
            Path.home() / ".steam" / "steam",
            Path.home() / ".local" / "share" / "Steam",
        ):
            if sub.is_dir() and sub not in candidates:
                candidates.append(sub)

    return candidates


def _parse_library_folders(steam_root: Path) -> list[tuple[Path, bool]]:
    """
    Parses <steam_root>/steamapps/libraryfolders.vdf.
    Returns list of (library_path, has_sts2_app) sorted with app-2868840 libraries first.
    """
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    libraries: list[tuple[Path, bool]] = []
    seen: set[str] = set()

    if vdf.is_file():
        try:
            txt = vdf.read_text(encoding="utf-8", errors="ignore")
            # Match each numbered library block containing "path" and optional "apps" { ... }
            block_pat = re.compile(
                r'"\d+"\s*\{[^{}]*?"path"\s+"([^"]+)"(.*?)(?=\n\t"\d+"\s*\{|\Z)',
                re.DOTALL,
            )
            for m in block_pat.finditer(txt):
                raw_path = m.group(1).replace("\\\\", "\\")
                lib_path = Path(os.path.normpath(raw_path))
                rest = m.group(2)
                has_sts2 = bool(re.search(rf'"{STEAM_APP_ID}"\s+"', rest))
                norm_key = str(lib_path).lower()
                if lib_path.is_dir() and norm_key not in seen:
                    seen.add(norm_key)
                    libraries.append((lib_path, has_sts2))
        except Exception:
            pass

    norm_root = str(steam_root).lower()
    if steam_root.is_dir() and norm_root not in seen:
        libraries.append((steam_root, False))

    # Prioritize libraries explicitly listing app 2868840
    libraries.sort(key=lambda pair: (0 if pair[1] else 1))
    return libraries


def list_detected_steam_profiles() -> list[tuple[str, Path]]:
    """Returns [(steam64_id, settings_save_path), ...] sorted by most recently modified."""
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return []
    sts2_steam_dir = Path(appdata) / "SlayTheSpire2" / "steam"
    if not sts2_steam_dir.is_dir():
        return []

    found: list[tuple[float, str, Path]] = []
    for child in sts2_steam_dir.iterdir():
        if child.is_dir() and child.name.isdigit():
            save_file = child / "settings.save"
            if save_file.is_file():
                found.append((save_file.stat().st_mtime, child.name, save_file))
    found.sort(key=lambda t: t[0], reverse=True)
    return [(sid, p) for _, sid, p in found]


def detect_default_paths() -> AppConfig:
    """
    Auto-discovers Steam Workshop dir, game local mods dir, settings.save, and
    Steam subscriptions VDF across any Windows installation without hardcoded paths.
    """
    cfg = AppConfig()
    steam_roots = _candidate_steam_roots()

    # Gather all Steam Library folders (app-2868840 library first)
    all_libraries: list[Path] = []
    seen_libs: set[str] = set()
    for root in steam_roots:
        for lib_path, has_sts2 in _parse_library_folders(root):
            key = str(lib_path).lower()
            if key not in seen_libs:
                seen_libs.add(key)
                if has_sts2:
                    all_libraries.insert(0, lib_path)
                else:
                    all_libraries.append(lib_path)

    # 1. Detect workshop_dir
    for lib in all_libraries:
        ws = lib / "steamapps" / "workshop" / "content" / STEAM_APP_ID
        if ws.is_dir():
            cfg.workshop_dir = str(ws)
            break

    # 2. Detect local_mods_dir (next to SlayTheSpire2.exe)
    for lib in all_libraries:
        game_dir = lib / "steamapps" / "common" / "Slay the Spire 2"
        if game_dir.is_dir():
            cfg.local_mods_dir = str(game_dir / "mods")
            # Fallback for workshop_dir if the game is installed here but workshop folder hasn't been created yet
            if not cfg.workshop_dir:
                ws_expected = lib / "steamapps" / "workshop" / "content" / STEAM_APP_ID
                cfg.workshop_dir = str(ws_expected)
            break

    # 3. Detect settings.save in %APPDATA%\SlayTheSpire2\steam\<steam64>\settings.save
    steam64_id: int | None = None
    profiles = list_detected_steam_profiles()
    if profiles:
        steam64_str, save_path = profiles[0]
        cfg.settings_save_path = str(save_path)
        steam64_id = int(steam64_str)

    # 4. Detect 2868840_subscriptions.vdf in Steam userdata
    account_id_str = str(steam64_id - STEAM64_OFFSET) if steam64_id else None
    for root in steam_roots:
        userdata = root / "userdata"
        if not userdata.is_dir():
            continue
        if account_id_str:
            vdf = userdata / account_id_str / "ugc" / f"{STEAM_APP_ID}_subscriptions.vdf"
            if vdf.is_file():
                cfg.subscriptions_vdf_path = str(vdf)
                break
        best_vdf: Path | None = None
        best_mtime = -1.0
        for child in userdata.iterdir():
            if child.is_dir() and child.name.isdigit():
                vdf = child / "ugc" / f"{STEAM_APP_ID}_subscriptions.vdf"
                if vdf.is_file():
                    mtime = vdf.stat().st_mtime
                    if mtime > best_mtime:
                        best_mtime = mtime
                        best_vdf = vdf
        if best_vdf:
            cfg.subscriptions_vdf_path = str(best_vdf)
            break

    return cfg


def has_saved_config() -> bool:
    return CONFIG_FILE.is_file()


def load_config() -> AppConfig:
    defaults = detect_default_paths()
    if not CONFIG_FILE.is_file():
        save_config(defaults)
        defaults.ensure_dirs()
        return defaults
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = AppConfig(
            workshop_dir=raw.get("workshop_dir") or defaults.workshop_dir,
            local_mods_dir=raw.get("local_mods_dir") or defaults.local_mods_dir,
            settings_save_path=raw.get("settings_save_path") or defaults.settings_save_path,
            subscriptions_vdf_path=raw.get("subscriptions_vdf_path") or defaults.subscriptions_vdf_path,
            fetch_steam_thumbnails=bool(raw.get("fetch_steam_thumbnails", True)),
            prefer_steam_title=bool(raw.get("prefer_steam_title", False)),
        )
    except Exception:
        cfg = defaults
    cfg.ensure_dirs()
    return cfg


def save_config(cfg: AppConfig) -> None:
    cfg.ensure_dirs()
    CONFIG_FILE.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
