"""Pydantic data models for Novel2Script."""

from novel2script.models.character import (
    CharacterArc,
    CharacterProfile,
    CharacterRoster,
    CharacterRosterEntry,
    MinorCharacter,
    Personality,
    PhysicalDescription,
    Relationship,
    SpeechPattern,
)
from novel2script.models.novel import Chapter, NovelInput
from novel2script.models.script import (
    AdaptationNote,
    ActionBeat,
    Beat,
    BeatType,
    DialogueBeat,
    Episode,
    InnerMonologueBeat,
    ParentheticalBeat,
    ProductionNotes,
    ReviewNote,
    Scene,
    Script,
    VisualCueBeat,
)
from novel2script.models.setting import Setting, SettingLibrary
from novel2script.models.validation import (
    Confidence,
    NameValidationIssue,
    NameValidationIssueType,
    NameValidationReport,
    TypoIssue,
    TypoReport,
)

__all__ = [
    # Novel
    "NovelInput",
    "Chapter",
    # Character
    "CharacterArc",
    "CharacterProfile",
    "CharacterRoster",
    "CharacterRosterEntry",
    "MinorCharacter",
    "PhysicalDescription",
    "Personality",
    "Relationship",
    "SpeechPattern",
    # Setting
    "Setting",
    "SettingLibrary",
    # Script
    "Script",
    "Episode",
    "Scene",
    "Beat",
    "BeatType",
    "ActionBeat",
    "DialogueBeat",
    "VisualCueBeat",
    "ParentheticalBeat",
    "InnerMonologueBeat",
    "ProductionNotes",
    "ReviewNote",
    "AdaptationNote",
    # Validation
    "TypoIssue",
    "TypoReport",
    "NameValidationIssue",
    "NameValidationIssueType",
    "NameValidationReport",
    "Confidence",
]
