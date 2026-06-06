"""Novel input data models."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Chapter(BaseModel):
    """A single chapter of the novel."""

    index: int = Field(description="1-based chapter index")
    title: Optional[str] = Field(default=None, description="Chapter title")
    content: str = Field(description="Chapter text content")
    word_count: int = Field(default=0, description="Word count")
    summary: Optional[str] = Field(default=None, description="Chapter summary (generated)")


class NovelInput(BaseModel):
    """Full novel input with metadata."""

    title: Optional[str] = Field(default=None, description="Novel title")
    author: Optional[str] = Field(default=None, description="Novel author")
    source_file: Optional[str] = Field(default=None, description="Original file path")
    encoding: str = Field(default="utf-8", description="Detected encoding")
    chapters: list[Chapter] = Field(default_factory=list, description="Chapter list")
    total_word_count: int = Field(default=0, description="Total word count")
