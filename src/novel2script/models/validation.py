"""Validation-related data models.

Models for typo detection reports and name validation reports.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Confidence(str, Enum):
    """Confidence level for auto-corrections."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TypoIssue(BaseModel):
    """A single typo/error found in the source text."""

    chapter_index: Optional[int] = Field(default=None, description="Chapter index (0-based)")
    paragraph_index: Optional[int] = Field(default=None, description="Paragraph index within chapter")
    original_text: str = Field(description="Original text with error")
    corrected_text: str = Field(description="Corrected text")
    error_type: str = Field(
        default="typo", description="Error type: typo/homophone/missing_char/extra_char/ocr_error"
    )
    confidence: Confidence = Field(default=Confidence.HIGH)
    context: str = Field(default="", description="Surrounding text for context")
    needs_review: bool = Field(default=False, description="Whether human review is needed")


class TypoReport(BaseModel):
    """Complete typo correction report."""

    source_file: str = Field(default="", description="Original source file")
    total_errors: int = Field(default=0)
    auto_corrected: int = Field(default=0, description="High-confidence auto-corrections applied")
    needs_review: int = Field(default=0, description="Items flagged for human review")
    issues: list[TypoIssue] = Field(default_factory=list)
    custom_dictionary_used: Optional[str] = Field(default=None)


class NameValidationIssueType(str, Enum):
    """Types of name validation issues."""

    SAME_NAME_DIFFERENT_PERSON = "same_name_different_person"
    SAME_PERSON_DIFFERENT_NAME = "same_person_different_name"
    SPELLING_VARIANT = "spelling_variant"
    MISSING_NAME_PLACEHOLDER = "missing_name_placeholder"


class NameValidationIssue(BaseModel):
    """A single name validation issue found."""

    issue_type: NameValidationIssueType = Field(description="Type of name issue detected")
    names_involved: list[str] = Field(description="Names involved in the issue")
    chapters: list[int] = Field(default_factory=list, description="Chapters where this occurs")
    evidence: list[str] = Field(default_factory=list, description="Context evidence snippets")
    ai_judgment: Optional[str] = Field(default=None, description="AI's conclusion about the issue")
    ai_confidence: Optional[Confidence] = Field(default=None)
    suggested_action: str = Field(
        default="human_review", description="Suggested action: merge/separate/correct/human_review"
    )
    priority: str = Field(default="medium", description="Priority: high/medium/low")


class NameValidationReport(BaseModel):
    """Complete name validation report."""

    total_issues: int = Field(default=0)
    high_priority: int = Field(default=0)
    medium_priority: int = Field(default=0)
    low_priority: int = Field(default=0)
    issues: list[NameValidationIssue] = Field(default_factory=list)
