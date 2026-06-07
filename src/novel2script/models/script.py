"""Script/screenplay data models.

Core output models: Beat, Scene, Episode, Script.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional, Union

from pydantic import BaseModel, Field


class BeatType(str, Enum):
    """Types of beats in a script."""

    ACTION = "ACTION"  # Visual action description
    DIALOGUE = "DIALOGUE"  # Character dialogue
    VISUAL_CUE = "VISUAL_CUE"  # Visual emphasis (close-up, insert, etc.)
    PARENTHETICAL = "PARENTHETICAL"  # Performance direction
    INNER_MONOLOGUE = "INNER_MONOLOGUE"  # Character's inner thought


class AdaptationNote(BaseModel):
    """Explanation of adaptation choices for traceability."""

    source_reference: str = Field(description="Reference to source text (chapter/paragraph)")
    adaptation_note: str = Field(description="Why this adaptation choice was made")


class ActionBeat(BaseModel):
    """An action beat - what the camera sees."""

    type: BeatType = Field(default=BeatType.ACTION)
    description: str = Field(description="Visual action description")
    source: Optional[AdaptationNote] = Field(default=None)


class DialogueBeat(BaseModel):
    """A dialogue beat - character speech."""

    type: BeatType = Field(default=BeatType.DIALOGUE)
    character_id: str = Field(description="Character ID reference")
    character_name: str = Field(description="Display name for the character")
    line: str = Field(description="The spoken line")
    parenthetical: Optional[str] = Field(default=None, description="Inline performance direction")
    source: Optional[AdaptationNote] = Field(default=None)


class VisualCueBeat(BaseModel):
    """A visual cue beat - camera directions."""

    type: BeatType = Field(default=BeatType.VISUAL_CUE)
    cue_type: str = Field(description="Cue type: CLOSE_UP, WIDE, POV, INSERT, etc.")
    description: str = Field(description="What the cue conveys")
    source: Optional[AdaptationNote] = Field(default=None)


class ParentheticalBeat(BaseModel):
    """A parenthetical beat - performance direction."""

    type: BeatType = Field(default=BeatType.PARENTHETICAL)
    character_id: str = Field(description="Character ID reference")
    direction: str = Field(description="Performance direction")
    source: Optional[AdaptationNote] = Field(default=None)


class InnerMonologueBeat(BaseModel):
    """An inner monologue beat - character's internal thought."""

    type: BeatType = Field(default=BeatType.INNER_MONOLOGUE)
    character_id: str = Field(description="Character ID reference")
    thought: str = Field(description="The inner thought / monologue")
    source: Optional[AdaptationNote] = Field(default=None)


Beat = Union[ActionBeat, DialogueBeat, VisualCueBeat, ParentheticalBeat, InnerMonologueBeat]


class Scene(BaseModel):
    """A single scene in the script."""

    scene_id: str = Field(description="Unique scene identifier")
    scene_number: int = Field(description="Scene number within episode")
    setting_id: str = Field(description="Setting ID reference")
    setting_name: str = Field(description="Display name of the setting")
    type: Optional[str] = Field(default=None, description="Scene type: INT/EXT/INT-EXT")
    heading: str = Field(description="Scene heading/slugline")
    characters_present: list[str] = Field(default_factory=list, description="Character IDs in this scene")
    beats: list[dict] = Field(default_factory=list, description="Scene beats (serialized)")
    estimated_duration_sec: int = Field(default=0, description="Estimated scene duration in seconds")
    source_chapter: int = Field(default=0, description="Source chapter index")
    source_paragraphs: list[str] = Field(
        default_factory=list, description="Source paragraph references"
    )


class Episode(BaseModel):
    """A single episode of the script."""

    episode_number: int = Field(description="Episode number")
    title: Optional[str] = Field(default=None, description="Episode title")
    logline: Optional[str] = Field(default=None, description="One-line episode summary")
    scenes: list[Scene] = Field(default_factory=list, description="Scenes in this episode")
    estimated_duration_sec: int = Field(default=0, description="Estimated episode duration in seconds")


class ReviewNote(BaseModel):
    """A note flagging AI uncertainty or items needing author review."""

    severity: str = Field(description="Severity: critical / major / minor")
    category: str = Field(
        description="Category: character_uncertainty / setting_uncertainty / ai_inference / missing_info"
    )
    description: str = Field(description="What is uncertain or needs review")
    suggestion: str = Field(description="Suggested action for the author")
    location: Optional[str] = Field(
        default=None, description="Scene ID or beat reference where this applies"
    )
    resolution: str = Field(
        default="pending",
        description="Resolution status: pending / accepted / rejected / skipped",
    )
    resolved_at: Optional[str] = Field(
        default=None, description="ISO timestamp when the note was resolved"
    )


class ProductionNotes(BaseModel):
    """Optional production reference (not the primary output)."""

    estimated_total_duration_min: int = Field(default=0)
    estimated_budget_tier: str = Field(default="low", description="Budget tier: low/medium/high")
    actor_count: int = Field(default=0, description="Number of distinct actors needed")
    location_count: int = Field(default=0, description="Number of distinct locations")
    vfx_complexity: str = Field(default="none", description="VFX complexity: none/low/medium/high")
    producibility_score: int = Field(
        default=1, ge=1, le=10, description="Overall producibility score (1-10)"
    )
    notes: list[str] = Field(default_factory=list, description="Production notes and concerns")


class Script(BaseModel):
    """The complete script output — an editable first draft for novel authors."""

    metadata: dict = Field(default_factory=dict, description="Title, author, conversion date, notes")
    character_roster: Optional[dict] = Field(default=None, description="Character roster index")
    settings: Optional[dict] = Field(default=None, description="Setting library")
    episodes: list[Episode] = Field(default_factory=list, description="Episode list")
    review_notes: Optional[list[ReviewNote]] = Field(
        default=None, description="Items flagged for author review"
    )
    production_notes: Optional[ProductionNotes] = Field(default=None)
