"""Character-related Pydantic data models.

Core models for character profiles, relationships, and roster.
Each major character gets an independent YAML file for diffability and
injectability into downstream pipeline stages.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class PhysicalDescription(BaseModel):
    """Physical description of a character."""

    age_estimate: Optional[str] = Field(default=None, description="Estimated age range, e.g. '25-28'")
    gender: Optional[str] = Field(default=None, description="Gender")
    height: Optional[str] = Field(default=None, description="Height description or null")
    appearance: Optional[str] = Field(default=None, description="General appearance description")
    distinguishing_features: list[str] = Field(
        default_factory=list, description="Distinguishing marks, scars, etc."
    )


class Personality(BaseModel):
    """Personality traits and inner conflict."""

    traits: list[str] = Field(default_factory=list, description="Personality trait labels")
    mbti_guess: Optional[str] = Field(default=None, description="Inferred MBTI type")
    inner_conflict: Optional[str] = Field(default=None, description="Core inner conflict description")


class SpeechPattern(BaseModel):
    """Speech pattern characteristics."""

    pattern: Optional[str] = Field(default=None, description="General speech pattern description")
    catchphrases: list[str] = Field(default_factory=list, description="Catchphrases or verbal tics")
    vocabulary_level: Optional[str] = Field(default=None, description="Vocabulary complexity: 低/中/中高/高")
    accent_dialect: Optional[str] = Field(default=None, description="Accent or dialect notes")


class Relationship(BaseModel):
    """Relationship to another character."""

    with_: str = Field(alias="with", description="Character ID of the related character")
    type: str = Field(description="Relationship type, e.g. '青梅竹马', '杀父仇人'")
    dynamic: Optional[str] = Field(default=None, description="Relationship dynamic description")
    first_interaction_chapter: Optional[int] = Field(
        default=None, description="Chapter index of first interaction"
    )

    class Config:
        populate_by_name = True


class CharacterArc(BaseModel):
    """Character arc description."""

    start_state: Optional[str] = Field(default=None, description="Initial character state")
    midpoint: Optional[str] = Field(default=None, description="Mid-story turning point")
    end_state: Optional[str] = Field(default=None, description="Final character state")
    key_scenes: list[str] = Field(default_factory=list, description="Key scene IDs for this arc")


class CharacterProfile(BaseModel):
    """Complete character profile for a major character.

    One YAML file per character, stored in character_profiles/.
    """

    character_id: str = Field(description="Unique character identifier, e.g. 'wang_ling'")
    name: str = Field(description="Primary name")
    aliases: list[str] = Field(default_factory=list, description="Alternative names, nicknames, titles")
    role: str = Field(description="Role: PROTAGONIST / ANTAGONIST / MAJOR_SUPPORTING / SUPPORTING")
    archetype: Optional[str] = Field(default=None, description="Character archetype, e.g. '复仇型主角'")
    importance: int = Field(default=3, ge=1, le=5, description="Importance score (1-5)")

    physical: PhysicalDescription = Field(default_factory=PhysicalDescription)
    personality: Personality = Field(default_factory=Personality)
    speech: SpeechPattern = Field(default_factory=SpeechPattern)
    relationships: list[Relationship] = Field(default_factory=list)
    arc: CharacterArc = Field(default_factory=CharacterArc)
    casting_notes: Optional[str] = Field(default=None, description="Casting/directing notes")

    # Traceability
    first_appearance_chapter: Optional[int] = Field(default=None)
    chapters_appeared: list[int] = Field(default_factory=list)
    source_evidence: list[str] = Field(
        default_factory=list,
        description="Raw text snippets that support this profile (for verification)",
    )


class CharacterRosterEntry(BaseModel):
    """Entry in the character roster index."""

    name: str = Field(description="Character primary name")
    role: str = Field(description="Character role")
    profile_file: Optional[str] = Field(default=None, description="Path to profile YAML file")
    importance: int = Field(default=1, ge=1, le=5, description="Importance score (1-5)")


class MinorCharacter(BaseModel):
    """A minor character that doesn't warrant a full profile."""

    name: str = Field(description="Character name or description")
    appears_in: list[int] = Field(default_factory=list, description="Chapters where they appear")
    notes: Optional[str] = Field(default=None, description="Brief notes")


class CharacterRoster(BaseModel):
    """Complete character roster.

    Contains an index of major characters (with links to their profile files)
    and a flat list of minor characters.
    """

    characters: dict[str, CharacterRosterEntry] = Field(
        default_factory=dict,
        description="Major characters keyed by character_id",
    )
    minor_characters: list[MinorCharacter] = Field(
        default_factory=list,
        description="Minor characters without full profiles",
    )
