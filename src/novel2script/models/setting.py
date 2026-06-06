"""Setting/location data models."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Setting(BaseModel):
    """A setting (location) in the story."""

    setting_id: str = Field(description="Unique setting identifier, e.g. 'wang_mansion'")
    name: str = Field(description="Setting name, e.g. '王府大厅'")
    type: Optional[str] = Field(default=None, description="Setting type: INT/EXT/INT-EXT")
    location: Optional[str] = Field(default=None, description="General location, e.g. '京城'")
    time_period: Optional[str] = Field(default=None, description="Time period, e.g. '古代/清朝'")
    description: Optional[str] = Field(default=None, description="Detailed description")
    mood: Optional[str] = Field(default=None, description="Typical mood/atmosphere")
    chapters_used: list[int] = Field(default_factory=list, description="Chapters where this setting appears")


class SettingLibrary(BaseModel):
    """Collection of all settings in the story."""

    settings: dict[str, Setting] = Field(default_factory=dict, description="Settings keyed by setting_id")
