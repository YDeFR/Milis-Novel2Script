"""Stage 1: Chapter segmentation and structure recognition.

Detects chapter boundaries using configurable regex patterns,
extracts chapter titles, and produces structured Chapter objects.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from novel2script.models.novel import Chapter

logger = logging.getLogger(__name__)

# Default chapter detection patterns for Chinese novels
DEFAULT_CHAPTER_PATTERNS = [
    # 第X章, 第XX章, 第XXX章
    re.compile(r"^第[0-9零一二三四五六七八九十百千]+章[：:\s]*.*$", re.MULTILINE),
    # Chapter X
    re.compile(r"^Chapter\s+\d+[：:\s]*.*$", re.MULTILINE | re.IGNORECASE),
    # 一、 二、 三、 (numbered sections as chapters)
    re.compile(r"^[一二三四五六七八九十]+、[：:\s]*.*$", re.MULTILINE),
    # 第X节
    re.compile(r"^第[0-9零一二三四五六七八九十百千]+节[：:\s]*.*$", re.MULTILINE),
]

# Patterns that look like chapter markers but aren't
FALSE_POSITIVE_PATTERNS = [
    re.compile(r"^第[0-9]+名"),  # "第一名", not a chapter
    re.compile(r"^第[0-9]+个"),  # "第一个"
    re.compile(r"^第[0-9]+次"),  # "第一次"
]


def _is_false_positive(line: str) -> bool:
    """Check if a line is a false positive chapter marker.

    Args:
        line: Line to check.

    Returns:
        True if this line is NOT a real chapter header.
    """
    for pattern in FALSE_POSITIVE_PATTERNS:
        if pattern.match(line):
            return True
    return False


def detect_chapters(text: str, patterns: list[re.Pattern] | None = None) -> list[tuple[int, str]]:
    """Detect chapter boundaries in text.

    Args:
        text: Full novel text.
        patterns: Regex patterns for chapter detection.
                  Uses DEFAULT_CHAPTER_PATTERNS if not provided.

    Returns:
        List of (position, title, chapter_header) tuples.
    """
    patterns = patterns or DEFAULT_CHAPTER_PATTERNS
    matches = []

    for pattern in patterns:
        for match in pattern.finditer(text):
            line = match.group().strip()
            # Skip matches at position 0 (before any content)
            if match.start() < 10 and match.start() != 0:
                continue
            if not _is_false_positive(line):
                matches.append((match.start(), match.group().strip()))

    # Sort by position and deduplicate
    matches.sort()
    deduped = []
    last_pos = -100  # Minimum distance between chapters
    for pos, title in matches:
        if pos - last_pos > 50:  # At least 50 chars apart
            deduped.append((pos, title))
            last_pos = pos

    return deduped


def split_into_chapters(
    text: str,
    chapter_markers: list[tuple[int, str]],
    min_chapter_length: int = 500,
) -> list[dict[str, Any]]:
    """Split text into chapters based on detected markers.

    Args:
        text: Full novel text.
        chapter_markers: List of (position, title) tuples from detect_chapters.
        min_chapter_length: Minimum characters for a valid chapter.

    Returns:
        List of chapter dicts with title and content.
    """
    if not chapter_markers:
        # No chapters detected, treat entire text as one chapter
        logger.warning("No chapter boundaries detected, treating as single chapter")
        return [{"title": "全文", "content": text.strip()}]

    chapters = []
    for i, (pos, title) in enumerate(chapter_markers):
        start = pos
        end = chapter_markers[i + 1][0] if i + 1 < len(chapter_markers) else len(text)
        content = text[start:end].strip()

        # Skip the chapter header line itself from content
        lines = content.split("\n", 1)
        if len(lines) > 1:
            content = lines[1].strip()

        # Extract clean title
        clean_title = title.strip()

        chapters.append({
            "title": clean_title,
            "content": content,
            "position": pos,
        })

    # Filter out too-short "chapters" (likely false positives)
    valid_chapters = [
        ch for ch in chapters
        if len(ch["content"]) >= min_chapter_length
    ]

    if len(valid_chapters) < len(chapters):
        logger.warning(
            "Filtered out %d short chapters (< %d chars)",
            len(chapters) - len(valid_chapters),
            min_chapter_length,
        )

    return valid_chapters


def run_stage1(
    text: str,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Stage 1: chapter segmentation.

    Args:
        text: Cleaned novel text (from Stage 0).
        config: Pipeline configuration dict.

    Returns:
        Dict with chapters (list of Chapter models).
    """
    config = config or {}
    seg_config = config.get("pipeline", {}).get("segmentation", {})

    min_chapter_length = seg_config.get("min_chapter_length", 500)
    custom_patterns = seg_config.get("chapter_patterns")

    # Compile custom patterns if provided
    patterns = DEFAULT_CHAPTER_PATTERNS
    if custom_patterns:
        patterns = [re.compile(p) for p in custom_patterns]

    # Detect chapter boundaries
    markers = detect_chapters(text, patterns)
    logger.info("Detected %d chapter markers", len(markers))

    # Split into chapters
    raw_chapters = split_into_chapters(text, markers, min_chapter_length)

    # Build Chapter models
    chapters = []
    for i, ch in enumerate(raw_chapters):
        chapter = Chapter(
            index=i + 1,
            title=ch.get("title"),
            content=ch["content"],
            word_count=len(ch["content"]),
        )
        chapters.append(chapter)
        logger.debug(
            "Chapter %d: '%s' - %d chars",
            chapter.index,
            chapter.title or "(untitled)",
            chapter.word_count,
        )

    logger.info("Segmented into %d chapters", len(chapters))

    return {
        "chapters": chapters,
        "chapter_count": len(chapters),
        "total_chars": sum(ch.word_count for ch in chapters),
    }
