from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ModDependency:
    id: str
    min_version: str = ""


@dataclass
class SteamWorkshopMeta:
    workshop_id: str
    title: str = ""
    preview_url: str = ""
    time_updated: int = 0
    file_size: int = 0


@dataclass
class ModItem:
    id: str
    name: str
    source: str  # "steam_workshop" or "mods_directory"
    manifest_path: str
    mod_dir: str
    author: str = ""
    version: str = ""
    description: str = ""
    min_game_version: str = ""
    affects_gameplay: Optional[bool] = None
    has_dll: bool = False
    has_pck: bool = False
    workshop_id: str = ""
    dependencies: list[ModDependency] = field(default_factory=list)

    # State derived from settings.save & Steam subscriptions
    is_enabled: bool = True
    in_settings_list: bool = False
    steam_disabled_locally: Optional[bool] = None  # None if local mod or unknown
    steam_subscribed: Optional[bool] = None

    # Enriched metadata
    steam_title: str = ""
    steam_preview_url: str = ""
    local_thumb_path: str = ""
    cached_thumb_path: str = ""

    @property
    def unique_key(self) -> tuple[str, str]:
        return (self.id, self.source)

    @property
    def display_name(self) -> str:
        return self.name or self.steam_title or self.id

    @property
    def is_workshop(self) -> bool:
        return self.source == "steam_workshop"

    @property
    def effective_loaded_by_game(self) -> bool:
        """Whether STS2 will actually load this mod on next launch (assuming global mods_enabled=True)."""
        if not self.is_enabled:
            return False
        if self.is_workshop and self.steam_disabled_locally is True:
            return False
        if self.is_workshop and self.steam_subscribed is False:
            return False
        return True
