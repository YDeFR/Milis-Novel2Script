"""Stage 0: Text preprocessing and typo checking.

Handles:
1. Encoding detection and normalization (UTF-8/GBK/GB2312 → UTF-8)
2. Format cleaning (web scrap artifacts, newline normalization, dedup)
3. Typo detection via AI (optional, can be skipped)
4. Typo correction with confidence scoring
5. Custom dictionary support for proper nouns
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Optional

import chardet

from novel2script.llm.provider import LLMProvider
from novel2script.models.validation import Confidence, TypoIssue, TypoReport
from novel2script.prompts.typo_check import TYPO_CHECK_PROMPT, TYPO_CHECK_SYSTEM

logger = logging.getLogger(__name__)

# Patterns for web scraping artifacts
WEB_ARTIFACT_PATTERNS = [
    re.compile(r"本章未完.*?请点击下一页继续阅读", re.DOTALL),
    re.compile(r"手机用户请浏览.*?阅读", re.DOTALL),
    re.compile(r"转载请注明出处.*", re.DOTALL),
    re.compile(r"【.+?】"),  # Common web novel markers
    re.compile(r"PS:.*?(?=\n\n|\Z)", re.DOTALL),  # Author notes
    re.compile(r"\ufeff"),  # BOM
    re.compile(r"&nbsp;|&lt;|&gt;|&amp;|&quot;"),  # HTML entities
]

# Common Chinese typo patterns (homophone/visual similarity)
COMMON_TYPOS = {
    "的": ["地", "得"],
    "在": ["再"],
    "做": ["作"],
    "到": ["倒"],
    "象": ["像"],
    "己": ["已", "巳"],
    "未": ["末"],
    "侯": ["候"],
    "即": ["既"],
    "哪": ["那"],
    "买": ["卖"],
}


def detect_encoding(filepath: str) -> str:
    """Detect file encoding using chardet.

    Args:
        filepath: Path to the text file.

    Returns:
        Detected encoding string (normalized to utf-8/gbk/gb2312).
    """
    with open(filepath, "rb") as f:
        raw = f.read(100000)  # Sample first 100KB for detection

    result = chardet.detect(raw)
    encoding = result.get("encoding", "utf-8") or "utf-8"
    confidence = result.get("confidence", 0)

    # Normalize encoding names
    encoding_lower = encoding.lower()
    if "gb" in encoding_lower or "gbk" in encoding_lower or "gb2312" in encoding_lower:
        encoding = "gbk"
    elif encoding_lower in ("utf-8", "utf8", "ascii"):
        encoding = "utf-8"

    logger.info("Detected encoding: %s (confidence: %.2f)", encoding, confidence)
    return encoding


def load_custom_dictionary(dict_path: Optional[str]) -> set[str]:
    """Load custom dictionary of words to skip during typo checking.

    Args:
        dict_path: Path to custom word list file (one word per line).

    Returns:
        Set of words to protect from correction.
    """
    if not dict_path or not Path(dict_path).exists():
        return set()

    words = set()
    with open(dict_path, "r", encoding="utf-8") as f:
        for line in f:
            word = line.strip()
            if word and not word.startswith("#"):
                words.add(word)
    logger.info("Loaded %d words from custom dictionary", len(words))
    return words


def clean_text(text: str) -> str:
    """Clean formatting artifacts from the text.

    - Removes web scraping residues (ads, navigation, "read more" prompts)
    - Normalizes newlines
    - Removes duplicate paragraphs

    Args:
        text: Raw input text.

    Returns:
        Cleaned text.
    """
    # Remove BOM
    text = text.replace("\ufeff", "")

    # Remove web scraping artifacts
    for pattern in WEB_ARTIFACT_PATTERNS:
        text = pattern.sub("", text)

    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Collapse multiple blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Remove HTML entities
    text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&amp;", "&").replace("&quot;", '"')

    # Deduplicate paragraphs (common in web novels due to copy-paste errors)
    lines = text.split("\n")
    deduped = []
    prev = None
    for line in lines:
        stripped = line.strip()
        if stripped and stripped == prev:
            logger.debug("Removed duplicate line: %s", stripped[:50])
            continue
        deduped.append(line)
        prev = stripped if stripped else None

    return "\n".join(deduped)


def _extract_sentence(text: str, target: str) -> str:
    """Extract the sentence containing the target text.

    Chinese sentences are delimited by 。！？!? or newlines.

    Args:
        text: The full text to search in.
        target: The word/phrase to find.

    Returns:
        The sentence containing the target, or a snippet around it if no
        sentence boundary is found.
    """
    idx = text.find(target)
    if idx == -1:
        # Fallback: return first 200 chars
        return text[:200]

    SENTENCE_ENDS = {"。", "！", "？", "!", "?", "\n"}

    # Find sentence start
    start = idx
    while start > 0:
        if text[start - 1] in SENTENCE_ENDS:
            break
        start -= 1
    # Skip the delimiter itself (unless it's a newline)
    if start > 0 and text[start - 1] != "\n":
        pass  # start is already at the right position (right after the delimiter)

    # Find sentence end
    end = idx + len(target)
    while end < len(text):
        if text[end] in SENTENCE_ENDS:
            # Include the punctuation as sentence end
            if text[end] != "\n":
                end += 1
            break
        end += 1

    return text[start:end].strip()


def split_text_for_typo_check(text: str, max_chunk_size: int = 2000) -> list[str]:
    """Split text into chunks for AI typo checking.

    Tries to split at paragraph boundaries.

    Args:
        text: Text to split.
        max_chunk_size: Maximum characters per chunk.

    Returns:
        List of text chunks.
    """
    paragraphs = text.split("\n\n")
    chunks = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 > max_chunk_size and current:
            chunks.append(current)
            current = para
        else:
            current = current + "\n\n" + para if current else para

    if current:
        chunks.append(current)

    return chunks


def run_typo_check(
    text: str,
    llm: LLMProvider,
    custom_dict: Optional[set[str]] = None,
    mode: str = "conservative",
) -> TypoReport:
    """Run AI typo checking on the text.

    Args:
        text: Text to check.
        llm: LLM provider instance.
        custom_dict: Words to protect from correction.
        mode: 'conservative' or 'aggressive'.
        min_confidence: Minimum confidence for auto-correction.

    Returns:
        TypoReport with all detected issues.
    """
    chunks = split_text_for_typo_check(text)
    all_issues: list[TypoIssue] = []
    auto_corrected = 0
    needs_review = 0

    for i, chunk in enumerate(chunks):
        logger.info("Typo checking chunk %d/%d (%d chars)", i + 1, len(chunks), len(chunk))

        try:
            prompt = TYPO_CHECK_PROMPT.format(text=chunk)
            result = llm.complete_json(prompt, system_prompt=TYPO_CHECK_SYSTEM)

            corrections = result.get("corrections", [])
            for corr in corrections:
                confidence_str = corr.get("confidence", "medium")
                confidence = Confidence(confidence_str)

                original = corr.get("original", "")
                issue = TypoIssue(
                    original_text=original,
                    corrected_text=corr.get("corrected", ""),
                    error_type=corr.get("error_type", "typo"),
                    confidence=confidence,
                    context=_extract_sentence(chunk, original),
                    needs_review=confidence != Confidence.HIGH,
                )

                # Check against custom dictionary
                if custom_dict and issue.original_text in custom_dict:
                    issue.needs_review = True
                    logger.debug("Protected word found: %s", issue.original_text)

                if mode == "aggressive" and confidence in (Confidence.HIGH, Confidence.MEDIUM):
                    issue.needs_review = False
                elif mode == "conservative" and confidence != Confidence.HIGH:
                    issue.needs_review = True

                if not issue.needs_review:
                    auto_corrected += 1
                else:
                    needs_review += 1

                all_issues.append(issue)

        except Exception as e:
            logger.error("Typo check failed for chunk %d: %s", i + 1, e)
            continue

    return TypoReport(
        total_errors=len(all_issues),
        auto_corrected=auto_corrected,
        needs_review=needs_review,
        issues=all_issues,
    )


def apply_typo_corrections(text: str, report: TypoReport) -> str:
    """Apply high-confidence typo corrections to the text.

    Args:
        text: Original text.
        report: Typo report with corrections.

    Returns:
        Corrected text.
    """
    corrected = text
    # Apply corrections from highest confidence to lowest
    sorted_issues = sorted(
        [i for i in report.issues if not i.needs_review],
        key=lambda x: (x.confidence != Confidence.HIGH, len(x.original_text)),
        reverse=True,
    )
    for issue in sorted_issues:
        if issue.original_text in corrected:
            corrected = corrected.replace(issue.original_text, issue.corrected_text, 1)
            logger.debug("Applied correction: '%s' → '%s'", issue.original_text, issue.corrected_text)

    return corrected


def run_stage0(
    input_file: str,
    llm: Optional[LLMProvider] = None,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Run Stage 0: text preprocessing and optional typo checking.

    Args:
        input_file: Path to the novel text file.
        llm: LLM provider (None to skip typo checking).
        config: Pipeline configuration dict.

    Returns:
        Dict with keys: cleaned_text, typo_report, encoding, title.
    """
    config = config or {}
    pipeline_config = config.get("pipeline", {})
    typo_config = pipeline_config.get("typo_check", {})

    # Step 1: Detect encoding
    encoding = detect_encoding(input_file)
    logger.info("Step 1: Detected encoding = %s", encoding)

    # Step 2: Read and normalize
    with open(input_file, "r", encoding=encoding, errors="replace") as f:
        raw_text = f.read()

    # Step 3: Clean formatting
    cleaned = clean_text(raw_text)
    logger.info("Step 2: Cleaned text (%d → %d chars)", len(raw_text), len(cleaned))

    # Try to extract title from first lines
    title = "Untitled"
    first_lines = cleaned.strip().split("\n")[:5]
    for line in first_lines:
        line = line.strip()
        if line and not line.startswith("第") and len(line) < 50:
            title = line
            break

    typo_report = None

    # Step 4: Typo checking (optional)
    if llm is not None and typo_config.get("enabled", True):
        logger.info("Step 3: Running typo check...")

        custom_dict_path = typo_config.get("custom_dictionary")
        custom_dict = load_custom_dictionary(custom_dict_path)

        mode = typo_config.get("mode", "conservative")

        typo_report = run_typo_check(
            text=cleaned,
            llm=llm,
            custom_dict=custom_dict,
            mode=mode,
        )

        logger.info(
            "Typo check complete: %d errors found, %d auto-corrected, %d need review",
            typo_report.total_errors,
            typo_report.auto_corrected,
            typo_report.needs_review,
        )

        # Step 5: Apply corrections
        cleaned = apply_typo_corrections(cleaned, typo_report)

    return {
        "cleaned_text": cleaned,
        "typo_report": typo_report,
        "encoding": encoding,
        "title": title,
        "input_file": input_file,
    }
