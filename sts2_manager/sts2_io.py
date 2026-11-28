from __future__ import annotations

import hashlib
import heapq
import io
import json
import os
import re
import shutil
import struct
from pathlib import Path
from typing import Any

from PIL import Image

from .config import AppConfig, LOCAL_THUMB_CACHE_DIR, THUMB_CACHE_DIR
from .models import ModDependency, ModItem

IGNORED_JSON_SUFFIXES = (".deps.json", ".runtimeconfig.json")
LOCAL_IMAGE_CANDIDATES = (
    "mod_image.png",
    "mod_image.jpg",
    "mod_image.jpeg",
    "mod_image.webp",
    "preview.png",
    "preview.jpg",
    "preview.jpeg",
    "icon.png",
    "icon.jpg",
)


def _is_mod_manifest(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    mod_id = data.get("id")
    if not isinstance(mod_id, str) or not mod_id.strip():
        return False
    return any(k in data for k in ("name", "version", "has_dll", "has_pck"))


def _parse_dependencies(raw: Any) -> list[ModDependency]:
    deps: list[ModDependency] = []
    if not isinstance(raw, list):
        return deps
    for item in raw:
        if isinstance(item, str) and item.strip():
            deps.append(ModDependency(id=item.strip()))
        elif isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
            deps.append(
                ModDependency(
                    id=item["id"].strip(),
                    min_version=str(item.get("min_version") or ""),
                )
            )
    return deps


def _scan_dir_for_manifests(base_dir: Path, max_depth: int = 2) -> list[tuple[Path, dict[str, Any]]]:
    results: list[tuple[Path, dict[str, Any]]] = []
    if not base_dir.is_dir():
        return results

    base_depth = len(base_dir.parts)
    for root_str, dirs, files in os.walk(base_dir):
        root = Path(root_str)
        depth = len(root.parts) - base_depth
        if depth > max_depth:
            dirs[:] = []
            continue
        dirs[:] = [
            d
            for d in dirs
            if d.lower() not in (".git", "__pycache__", "compat", "viewer", "shared", "lib", "resources", "assets")
        ]
        for fname in sorted(files):
            lower = fname.lower()
            if not lower.endswith(".json") or lower.endswith(IGNORED_JSON_SUFFIXES):
                continue
            fp = root / fname
            try:
                raw = fp.read_text(encoding="utf-8-sig")
                data = json.loads(raw)
            except Exception:
                continue
            if _is_mod_manifest(data):
                results.append((fp, data))
    return results


def parse_subscriptions_vdf(vdf_path: str) -> dict[str, bool]:
    """
    Returns {workshop_id: disabled_locally_bool} for all items listed in Steam's
    2868840_subscriptions.vdf. Empty dict if file is missing/unreadable.
    """
    if not vdf_path:
        return {}
    p = Path(vdf_path)
    if not p.is_file():
        return {}
    try:
        txt = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return {}

    result: dict[str, bool] = {}
    pattern = re.compile(
        r'"publishedfileid"\s+"(\d+)".*?"disabled_locally"\s+"(\d+)"',
        re.DOTALL,
    )
    for match in pattern.finditer(txt):
        wid, disabled_flag = match.group(1), match.group(2)
        result[wid] = disabled_flag == "1"
    return result


def read_settings_save(
    settings_path: str,
) -> tuple[bool, dict[tuple[str, str], bool], dict[tuple[str, str], int], list[dict[str, Any]]]:
    """
    Reads settings.save and returns:
      (mods_enabled, {(id, source): is_enabled}, {(id, source): load_order_index}, raw_mod_list)
    """
    if not settings_path or not Path(settings_path).is_file():
        return True, {}, {}, []
    try:
        raw = json.loads(Path(settings_path).read_text(encoding="utf-8-sig"))
    except Exception:
        return True, {}, {}, []

    mod_settings = raw.get("mod_settings")
    if not isinstance(mod_settings, dict):
        return True, {}, {}, []

    mods_enabled = bool(mod_settings.get("mods_enabled", True))
    raw_list = mod_settings.get("mod_list")
    if not isinstance(raw_list, list):
        raw_list = []

    state_map: dict[tuple[str, str], bool] = {}
    order_map: dict[tuple[str, str], int] = {}
    for idx, entry in enumerate(raw_list):
        if not isinstance(entry, dict):
            continue
        mid = entry.get("id")
        src = entry.get("source")
        if isinstance(mid, str) and isinstance(src, str):
            key = (mid, src)
            if key not in order_map:
                order_map[key] = idx
                state_map[key] = bool(entry.get("is_enabled", True))

    return mods_enabled, state_map, order_map, raw_list


def save_settings_save(
    settings_path: str,
    mods_enabled: bool,
    mods: list[ModItem],
    touched_keys: set[tuple[str, str]] | None = None,
    save_full_order: bool = False,
) -> None:
    """
    Safely updates mod_settings in settings.save while preserving all other game
    settings.
    When save_full_order=True, writes the exact order of `mods` into mod_list
    (matching STS2's manual load order), keeping any unrecognized entries safely
    at the end.
    Creates a one-time backup before first edit and writes atomically.
    """
    if not settings_path:
        raise ValueError("未配置 settings.save 路径")
    path = Path(settings_path)
    if not path.is_file():
        raise FileNotFoundError(f"找不到游戏配置文件: {path}")

    raw_text = path.read_text(encoding="utf-8-sig")
    data = json.loads(raw_text)

    backup_path = path.with_name(path.name + ".sts2mgr.bak")
    if not backup_path.exists():
        shutil.copy2(path, backup_path)

    mod_settings = data.get("mod_settings")
    if not isinstance(mod_settings, dict):
        mod_settings = {}
        data["mod_settings"] = mod_settings

    existing_list = mod_settings.get("mod_list")
    if not isinstance(existing_list, list):
        existing_list = []

    mods_by_key = {m.unique_key: m for m in mods}
    touched = touched_keys or set()
    existing_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    unrecognized_entries: list[dict[str, Any]] = []

    for entry in existing_list:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and isinstance(entry.get("source"), str):
            key = (entry["id"], entry["source"])
            if key in mods_by_key:
                existing_by_key.setdefault(key, entry)
            else:
                unrecognized_entries.append(entry)
        elif isinstance(entry, dict):
            unrecognized_entries.append(entry)

    new_list: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    if save_full_order:
        # Write all managed mods strictly in the UI's list order
        for m in mods:
            key = m.unique_key
            if key in seen_keys:
                continue
            seen_keys.add(key)
            base_entry = dict(existing_by_key.get(key, {}))
            base_entry["id"] = m.id
            base_entry["is_enabled"] = bool(m.is_enabled)
            base_entry["source"] = m.source
            new_list.append(base_entry)
        # Preserve any entries not currently scanned on disk
        new_list.extend(unrecognized_entries)
    else:
        # Preserve existing order, updating managed entries in place
        for entry in existing_list:
            if not isinstance(entry, dict):
                continue
            mid = entry.get("id")
            src = entry.get("source")
            if isinstance(mid, str) and isinstance(src, str):
                key = (mid, src)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                if key in mods_by_key:
                    updated = dict(entry)
                    updated["is_enabled"] = bool(mods_by_key[key].is_enabled)
                    new_list.append(updated)
                else:
                    new_list.append(entry)
            else:
                new_list.append(entry)

        # Append newly disabled or explicitly toggled mods in their list order
        for m in mods:
            key = m.unique_key
            if key in seen_keys:
                continue
            if (not m.is_enabled) or (key in touched):
                new_list.append(
                    {
                        "id": m.id,
                        "is_enabled": bool(m.is_enabled),
                        "source": m.source,
                    }
                )
                seen_keys.add(key)

    mod_settings["mods_enabled"] = bool(mods_enabled)
    mod_settings["mod_list"] = new_list

    tmp_path = path.with_name(path.name + ".tmp")
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    tmp_path.write_text(serialized, encoding="utf-8")
    os.replace(tmp_path, path)


def sort_mods_by_dependencies(mods: list[ModItem]) -> list[ModItem]:
    """
    Topological sort (Kahn's algorithm with a min-heap keyed by current index),
    matching STS2's ModManager.SortModList behavior:
      - Dependencies are placed before mods that depend on them.
      - Mods with no dependency relationship preserve their current relative order.
      - Any cycle members are appended in their original relative order.
    """
    n = len(mods)
    if n <= 1:
        return list(mods)

    # Map mod.id -> list of indices (in case both local & workshop exist for same id)
    id_to_indices: dict[str, list[int]] = {}
    for idx, m in enumerate(mods):
        id_to_indices.setdefault(m.id, []).append(idx)

    in_degree = [0] * n
    dependents: list[list[int]] = [[] for _ in range(n)]

    for idx, m in enumerate(mods):
        seen_dep_idx: set[int] = set()
        for dep in m.dependencies:
            for dep_idx in id_to_indices.get(dep.id, []):
                if dep_idx != idx and dep_idx not in seen_dep_idx:
                    seen_dep_idx.add(dep_idx)
                    dependents[dep_idx].append(idx)
                    in_degree[idx] += 1

    heap: list[int] = [i for i in range(n) if in_degree[i] == 0]
    heapq.heapify(heap)

    ordered_indices: list[int] = []
    visited: set[int] = set()

    while heap:
        cur = heapq.heappop(heap)
        ordered_indices.append(cur)
        visited.add(cur)
        for nxt in dependents[cur]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                heapq.heappush(heap, nxt)

    # Append any cyclic mods in their original relative order
    for i in range(n):
        if i not in visited:
            ordered_indices.append(i)

    return [mods[i] for i in ordered_indices]


def _extract_image_from_pck(pck_path: Path) -> bytes | None:
    """Extract mod_image.png (raw or Godot 4 .ctex PNG/WebP) from a Godot .pck file."""
    try:
        with open(pck_path, "rb") as f:
            magic = f.read(4)
            if magic != b"GDPC":
                return None
            ver, _maj, _min, _pat = struct.unpack("<IIII", f.read(16))
            if ver >= 2:
                _flags = struct.unpack("<I", f.read(4))[0]
                file_base = struct.unpack("<Q", f.read(8))[0]
            else:
                file_base = 0
            if ver >= 3:
                dir_offset = struct.unpack("<Q", f.read(8))[0]
                f.seek(dir_offset)
            else:
                f.read(64)
            count = struct.unpack("<I", f.read(4))[0]
            if count > 200000:
                return None

            raw_png_entry: tuple[int, int] | None = None
            ctex_entry: tuple[int, int] | None = None

            for _ in range(count):
                plen = struct.unpack("<I", f.read(4))[0]
                if plen > 4096:
                    return None
                path_str = f.read(plen).rstrip(b"\x00").decode("utf-8", "ignore")
                offset, size = struct.unpack("<QQ", f.read(16))
                f.read(16)  # md5
                if ver >= 2:
                    f.read(4)  # flags

                low = path_str.lower()
                if low.endswith("mod_image.png") and size <= 10 * 1024 * 1024:
                    raw_png_entry = (offset, size)
                    break
                if "mod_image" in low and low.endswith(".ctex") and size <= 10 * 1024 * 1024:
                    ctex_entry = (offset, size)

            target = raw_png_entry or ctex_entry
            if not target:
                return None

            offset, size = target
            f.seek(file_base + offset)
            blob = f.read(size)

            if raw_png_entry:
                return blob

            png_idx = blob.find(b"\x89PNG\r\n\x1a\n")
            if 0 <= png_idx < 128:
                return blob[png_idx:]
            riff_idx = blob.find(b"RIFF")
            if 0 <= riff_idx < 128 and blob[riff_idx + 8 : riff_idx + 12] == b"WEBP":
                return blob[riff_idx:]
            return None
    except Exception:
        return None


def find_or_extract_local_thumbnail(mod: ModItem) -> str:
    """
    Finds a local image file in the mod directory or extracts mod_image from its .pck,
    normalizing to an atomically cached PNG under .cache/local_thumbs/.
    """
    mod_dir = Path(mod.mod_dir)
    search_dirs = [mod_dir]
    if mod.is_workshop and mod.workshop_id and mod_dir.name != mod.workshop_id:
        if mod_dir.parent.name == mod.workshop_id:
            search_dirs.append(mod_dir.parent)

    cache_key = hashlib.md5(f"{mod.source}:{mod.id}:{mod.mod_dir}".encode("utf-8")).hexdigest()
    cached_png = LOCAL_THUMB_CACHE_DIR / f"{cache_key}.png"
    if cached_png.is_file():
        return str(cached_png)

    for sdir in search_dirs:
        for cname in LOCAL_IMAGE_CANDIDATES:
            cand = sdir / cname
            if cand.is_file():
                try:
                    LOCAL_THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    tmp_png = cached_png.with_suffix(f".{os.getpid()}.tmp")
                    with Image.open(cand) as img:
                        img = img.convert("RGBA")
                        img.thumbnail((320, 320), Image.Resampling.LANCZOS)
                        img.save(tmp_png, format="PNG")
                    os.replace(tmp_png, cached_png)
                    return str(cached_png)
                except Exception:
                    return str(cand)

    if mod.has_pck:
        for pck in sorted(mod_dir.glob("*.pck")):
            raw_bytes = _extract_image_from_pck(pck)
            if raw_bytes:
                try:
                    LOCAL_THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    tmp_png = cached_png.with_suffix(f".{os.getpid()}.tmp")
                    with Image.open(io.BytesIO(raw_bytes)) as img:
                        img = img.convert("RGBA")
                        img.thumbnail((320, 320), Image.Resampling.LANCZOS)
                        img.save(tmp_png, format="PNG")
                    os.replace(tmp_png, cached_png)
                    return str(cached_png)
                except Exception:
                    continue

    return ""


def get_cached_steam_thumbnail(workshop_id: str) -> str:
    if not workshop_id:
        return ""
    p = THUMB_CACHE_DIR / f"{workshop_id}.png"
    if p.is_file():
        return str(p)
    return ""


def scan_all_mods(cfg: AppConfig) -> tuple[bool, list[ModItem]]:
    """
    Scans Steam Workshop dir and local mods dir, merges settings.save & Steam VDF status,
    and orders mods strictly by settings.save's mod_list load order first.
    Returns (global_mods_enabled, mods_list).
    """
    mods_enabled, settings_map, order_map, _ = read_settings_save(cfg.settings_save_path)
    steam_subs = parse_subscriptions_vdf(cfg.subscriptions_vdf_path)
    has_vdf = bool(steam_subs)

    mods: list[ModItem] = []

    # 1. Scan Steam Workshop directory
    if cfg.workshop_dir and Path(cfg.workshop_dir).is_dir():
        ws_root = Path(cfg.workshop_dir)
        for child in sorted(ws_root.iterdir(), key=lambda p: p.name):
            if not child.is_dir():
                continue
            workshop_id = child.name if child.name.isdigit() else ""
            manifests = _scan_dir_for_manifests(child, max_depth=2)
            for mpath, data in manifests:
                mod_id = str(data.get("id", "")).strip()
                key = (mod_id, "steam_workshop")
                in_settings = key in settings_map
                is_enabled = settings_map[key] if in_settings else True

                steam_subscribed: bool | None = None
                steam_disabled_locally: bool | None = None
                if workshop_id and has_vdf:
                    if workshop_id in steam_subs:
                        steam_subscribed = True
                        steam_disabled_locally = steam_subs[workshop_id]
                    else:
                        steam_subscribed = False
                        steam_disabled_locally = None

                item = ModItem(
                    id=mod_id,
                    name=str(data.get("name") or mod_id),
                    source="steam_workshop",
                    manifest_path=str(mpath),
                    mod_dir=str(mpath.parent),
                    author=str(data.get("author") or ""),
                    version=str(data.get("version") or ""),
                    description=str(data.get("description") or ""),
                    min_game_version=str(data.get("min_game_version") or ""),
                    affects_gameplay=data.get("affects_gameplay") if isinstance(data.get("affects_gameplay"), bool) else None,
                    has_dll=bool(data.get("has_dll", False)),
                    has_pck=bool(data.get("has_pck", False)),
                    workshop_id=workshop_id,
                    dependencies=_parse_dependencies(data.get("dependencies")),
                    is_enabled=is_enabled,
                    in_settings_list=in_settings,
                    steam_disabled_locally=steam_disabled_locally,
                    steam_subscribed=steam_subscribed,
                    cached_thumb_path=get_cached_steam_thumbnail(workshop_id),
                )
                mods.append(item)

    # 2. Scan local game mods/ directory
    if cfg.local_mods_dir and Path(cfg.local_mods_dir).is_dir():
        local_root = Path(cfg.local_mods_dir)
        manifests = _scan_dir_for_manifests(local_root, max_depth=2)
        for mpath, data in manifests:
            mod_id = str(data.get("id", "")).strip()
            key = (mod_id, "mods_directory")
            in_settings = key in settings_map
            is_enabled = settings_map[key] if in_settings else True

            item = ModItem(
                id=mod_id,
                name=str(data.get("name") or mod_id),
                source="mods_directory",
                manifest_path=str(mpath),
                mod_dir=str(mpath.parent),
                author=str(data.get("author") or ""),
                version=str(data.get("version") or ""),
                description=str(data.get("description") or ""),
                min_game_version=str(data.get("min_game_version") or ""),
                affects_gameplay=data.get("affects_gameplay") if isinstance(data.get("affects_gameplay"), bool) else None,
                has_dll=bool(data.get("has_dll", False)),
                has_pck=bool(data.get("has_pck", False)),
                workshop_id="",
                dependencies=_parse_dependencies(data.get("dependencies")),
                is_enabled=is_enabled,
                in_settings_list=in_settings,
            )
            mods.append(item)

    # Preserve exact load order from settings.save first; place new/unlisted mods cleanly after
    def _sort_key(m: ModItem):
        if m.unique_key in order_map:
            return (0, order_map[m.unique_key], 0, "", "")
        return (
            1,
            0,
            0 if m.effective_loaded_by_game else (1 if m.is_enabled else 2),
            m.display_name.lower(),
            m.id.lower(),
        )

    mods.sort(key=_sort_key)
    return mods_enabled, mods
