"""Pydantic data models for Novel2Script."""

from novel2script.models.character import (
    CharacterProfile,
    CharacterRoster,
    CharacterRosterEntry,
    MinorCharacter,
    PhysicalDescription,
    Personality,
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
    ParentheticalBeat,
    Scene,
    Script,
    VisualCueBeat,
)
from novel2script.models.setting import Setting, SettingLibrary
from novel2script.models.validation import (
    NameValidationIssue,
    NameValidationReport,
    TypoIssue,
    TypoReport,
)

__all__ = [
    # Novel
    "NovelInput",
    "Chapter",
    # Character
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
    "AdaptationNote",
    # Validation
    "TypoIssue",
    "TypoReport",
    "NameValidationIssue",
    "NameValidationReport",
]
