from __future__ import annotations

import io
import json
import os
import threading
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from PIL import Image
from PyQt5.QtCore import QThread, pyqtSignal

from .config import STEAM_META_CACHE_FILE, THUMB_CACHE_DIR
from .models import ModItem, SteamWorkshopMeta
from .sts2_io import find_or_extract_local_thumbnail

STEAM_DETAILS_URL = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
USER_AGENT = "STS2ModManager/1.0"


def load_steam_meta_cache() -> dict[str, SteamWorkshopMeta]:
    if not STEAM_META_CACHE_FILE.is_file():
        return {}
    try:
        raw = json.loads(STEAM_META_CACHE_FILE.read_text(encoding="utf-8"))
        out: dict[str, SteamWorkshopMeta] = {}
        for wid, entry in raw.items():
            if isinstance(entry, dict):
                out[wid] = SteamWorkshopMeta(
                    workshop_id=wid,
                    title=str(entry.get("title") or ""),
                    preview_url=str(entry.get("preview_url") or ""),
                    time_updated=int(entry.get("time_updated") or 0),
                    file_size=int(entry.get("file_size") or 0),
                )
        return out
    except Exception:
        return {}


def save_steam_meta_cache(cache: dict[str, SteamWorkshopMeta]) -> None:
    STEAM_META_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        wid: {
            "title": m.title,
            "preview_url": m.preview_url,
            "time_updated": m.time_updated,
            "file_size": m.file_size,
        }
        for wid, m in cache.items()
    }
    STEAM_META_CACHE_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def fetch_workshop_details_batch(workshop_ids: list[str], timeout: float = 12.0) -> dict[str, SteamWorkshopMeta]:
    """Fetches Steam Workshop metadata (title, preview_url) using the public Steam Web API."""
    results: dict[str, SteamWorkshopMeta] = {}
    unique_ids = sorted({w for w in workshop_ids if w.isdigit()})
    if not unique_ids:
        return results

    chunk_size = 50
    for i in range(0, len(unique_ids), chunk_size):
        chunk = unique_ids[i : i + chunk_size]
        form: dict[str, str | int] = {"itemcount": len(chunk)}
        for idx, wid in enumerate(chunk):
            form[f"publishedfileids[{idx}]"] = wid
        encoded = urllib.parse.urlencode(form).encode("utf-8")
        req = urllib.request.Request(
            STEAM_DETAILS_URL,
            data=encoded,
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        details = data.get("response", {}).get("publishedfiledetails", [])
        for item in details:
            wid = str(item.get("publishedfileid") or "")
            if not wid:
                continue
            # result == 1 means OK
            if item.get("result") != 1:
                continue
            results[wid] = SteamWorkshopMeta(
                workshop_id=wid,
                title=str(item.get("title") or ""),
                preview_url=str(item.get("preview_url") or ""),
                time_updated=int(item.get("time_updated") or 0),
                file_size=int(item.get("file_size") or 0),
            )
    return results


def download_thumbnail(workshop_id: str, preview_url: str, timeout: float = 12.0) -> str:
    """Downloads a Steam Workshop preview image and atomically caches it as PNG."""
    if not preview_url:
        return ""
    THUMB_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out_path = THUMB_CACHE_DIR / f"{workshop_id}.png"
    tmp_path = THUMB_CACHE_DIR / f"{workshop_id}.{threading.get_ident()}.tmp"
    req = urllib.request.Request(preview_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        blob = resp.read()
    with Image.open(io.BytesIO(blob)) as img:
        img = img.convert("RGBA")
        img.thumbnail((320, 320), Image.Resampling.LANCZOS)
        img.save(tmp_path, format="PNG")
    os.replace(tmp_path, out_path)
    return str(out_path)


class ThumbnailWorker(QThread):
    """
    Background worker that:
      1. Extracts local thumbnails (mod_image.png or Godot .pck .ctex) for offline fallback.
      2. Fetches Steam Workshop metadata (titles & preview URLs) in batch.
      3. Downloads & caches missing Steam thumbnails in parallel.
    Emits incremental updates so the GUI remains instant and responsive.
    """

    meta_updated = pyqtSignal(dict)  # {workshop_id: SteamWorkshopMeta}
    thumb_ready = pyqtSignal(str, str, str)  # (mod_id, source, local_file_path)
    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(str)

    def __init__(
        self,
        mods: list[ModItem],
        fetch_steam: bool = True,
        force_refresh: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._mods = list(mods)
        self._fetch_steam = fetch_steam
        self._force_refresh = force_refresh
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        # Step 1: Load existing local thumbnails for mods without Steam cache yet
        for mod in self._mods:
            if self._cancelled:
                return
            if not mod.cached_thumb_path or self._force_refresh:
                local_path = find_or_extract_local_thumbnail(mod)
                if local_path:
                    self.thumb_ready.emit(mod.id, mod.source, local_path)

        if not self._fetch_steam:
            self.finished_ok.emit("已加载本地缩略图")
            return

        # Step 2: Steam Workshop metadata
        workshop_mods = [m for m in self._mods if m.is_workshop and m.workshop_id.isdigit()]
        if not workshop_mods:
            self.finished_ok.emit("无工坊模组")
            return

        cache = load_steam_meta_cache()
        if cache and not self._force_refresh:
            self.meta_updated.emit(cache)

        needed_meta_ids = [
            m.workshop_id
            for m in workshop_mods
            if self._force_refresh or m.workshop_id not in cache or not cache[m.workshop_id].preview_url
        ]

        if needed_meta_ids:
            self.progress.emit(f"正在获取 {len(set(needed_meta_ids))} 个工坊模组信息...")
            try:
                fetched = fetch_workshop_details_batch(needed_meta_ids)
                cache.update(fetched)
                save_steam_meta_cache(cache)
                self.meta_updated.emit(cache)
            except Exception as exc:
                self.finished_ok.emit(f"工坊信息获取失败（已使用本地缓存）: {exc}")
                return

        if self._cancelled:
            return

        # Step 3: Download missing thumbnails in parallel
        # Map workshop_id -> list of mods (e.g., BaseLib has 2 manifests in 1 workshop item)
        wid_to_mods: dict[str, list[ModItem]] = {}
        for m in workshop_mods:
            wid_to_mods.setdefault(m.workshop_id, []).append(m)

        to_download: list[tuple[str, str]] = []
        for wid, mod_group in wid_to_mods.items():
            out_path = THUMB_CACHE_DIR / f"{wid}.png"
            if out_path.is_file() and not self._force_refresh:
                for m in mod_group:
                    self.thumb_ready.emit(m.id, m.source, str(out_path))
                continue
            meta = cache.get(wid)
            if meta and meta.preview_url:
                to_download.append((wid, meta.preview_url))

        if not to_download:
            self.finished_ok.emit("工坊缩略图已全部缓存")
            return

        self.progress.emit(f"正在下载缩略图 0/{len(to_download)}...")
        done_count = 0
        fail_count = 0

        def _dl(pair: tuple[str, str]) -> tuple[str, str]:
            return pair[0], download_thumbnail(pair[0], pair[1])

        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(_dl, pair): pair[0] for pair in to_download}
            for fut in as_completed(futures):
                if self._cancelled:
                    pool.shutdown(wait=False, cancel_futures=True)
                    return
                wid = futures[fut]
                done_count += 1
                try:
                    _wid, saved_path = fut.result()
                    if saved_path:
                        for m in wid_to_mods.get(wid, []):
                            self.thumb_ready.emit(m.id, m.source, saved_path)
                except Exception:
                    fail_count += 1
                self.progress.emit(f"正在下载缩略图 {done_count}/{len(to_download)}...")

        if fail_count:
            self.finished_ok.emit(f"缩略图同步完成（{len(to_download) - fail_count} 成功，{fail_count} 失败）")
        else:
            self.finished_ok.emit(f"缩略图同步完成（共 {len(to_download)} 张）")
