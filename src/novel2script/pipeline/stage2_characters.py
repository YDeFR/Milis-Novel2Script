"""Stage 2: Character extraction, name validation, and individual modeling.

This is the most critical pipeline stage. Character data is the foundation
for all downstream stages.

Steps:
2.1: Extract all named characters from the full novel
2.2: Validate name logic (same person / different names, typo detection)
2.3: Create individual character profile files for major characters
2.4: Generate character roster index
"""

from __future__ import annotations

import logging
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

from novel2script.llm.provider import LLMProvider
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
from novel2script.models.novel import Chapter
from novel2script.models.validation import (
    Confidence,
    NameValidationIssue,
    NameValidationIssueType,
    NameValidationReport,
)
from novel2script.prompts.character_extraction import (
    CHARACTER_EXTRACTION_PROMPT,
    CHARACTER_EXTRACTION_SYSTEM,
)
from novel2script.prompts.character_modeling import (
    CHARACTER_MODELING_PROMPT,
    CHARACTER_MODELING_SYSTEM,
)
from novel2script.prompts.name_validation import (
    NAME_VALIDATION_SAME_NAME,
    NAME_VALIDATION_SAME_PERSON,
    NAME_VALIDATION_SYSTEM,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Step 2.1: Extract all characters
# ---------------------------------------------------------------------------


def extract_characters(
    text: str,
    llm: LLMProvider,
    chapters: list[Chapter],
) -> list[dict[str, Any]]:
    """Extract all named characters from the novel text.

    For long novels, uses a two-pass approach:
    1. First pass: per-chapter summaries + character lists
    2. Second pass: global analysis of all summaries

    Args:
        text: Full novel text.
        llm: LLM provider.
        chapters: List of Chapter models.

    Returns:
        List of raw character dicts from AI extraction.
    """
    # Check if text fits in context window
    estimated_tokens = llm.count_tokens(text)
    context_window = llm.context_window()

    logger.info(
        "Novel: ~%d tokens, context window: %d",
        estimated_tokens,
        context_window,
    )

    all_characters: list[dict[str, Any]] = []

    if chapters and len(chapters) > 1:
        # Multiple chapters: per-chapter extraction (avoids timeout on large single request)
        logger.info("Using per-chapter extraction (%d chapters)", len(chapters))
        chapter_summaries = []
        for i, chapter in enumerate(chapters):
            logger.info("Extracting characters from chapter %d/%d", i + 1, len(chapters))
            try:
                text_chunk = chapter.content[:600]
                prompt = CHARACTER_EXTRACTION_PROMPT.format(text=text_chunk)
                result = llm.complete_json(prompt, system_prompt=CHARACTER_EXTRACTION_SYSTEM)
                chapter_chars = result.get("characters", [])
                chapter_summaries.append({
                    "chapter": i + 1,
                    "title": chapter.title,
                    "characters": [c.get("name", "") for c in chapter_chars],
                })
                for char in chapter_chars:
                    char["mentioned_in_chapter"] = i + 1
                all_characters.extend(chapter_chars)
            except Exception as e:
                logger.error("Chapter %d extraction failed: %s", i + 1, e)

        # Global merge (deduplicate across chapters)
        all_characters = _merge_character_lists(all_characters)
    else:
        # Single chapter or no chapters: one-pass
        logger.info("Single-pass extraction")
        prompt = CHARACTER_EXTRACTION_PROMPT.format(text=text[:6000])
        try:
            result = llm.complete_json(prompt, system_prompt=CHARACTER_EXTRACTION_SYSTEM)
            all_characters = result.get("characters", [])
        except Exception as e:
            logger.error("Character extraction failed: %s", e)

    logger.info("Extracted %d unique characters", len(all_characters))
    return all_characters


def _merge_character_lists(
    char_lists: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge per-chapter character lists, deduplicating by name.

    Args:
        char_lists: List of character dicts from multiple chapters.

    Returns:
        Deduplicated list of unique characters.
    """
    by_name: dict[str, dict[str, Any]] = {}

    for char in char_lists:
        name = char.get("name", "")
        if not name:
            continue

        if name in by_name:
            existing = by_name[name]
            # Merge chapter appearances
            chapter = char.get("mentioned_in_chapter")
            if chapter and chapter not in existing.get("chapters_appeared", []):
                existing.setdefault("chapters_appeared", []).append(chapter)
            # Merge aliases
            for alias in char.get("aliases", []):
                if alias not in existing.get("aliases", []):
                    existing.setdefault("aliases", []).append(alias)
        else:
            chapter = char.get("mentioned_in_chapter")
            char["chapters_appeared"] = [chapter] if chapter else []
            by_name[name] = char

    # Sort chapters_appeared for each character
    for char in by_name.values():
        if char.get("chapters_appeared"):
            char["chapters_appeared"].sort()

    return list(by_name.values())


# ---------------------------------------------------------------------------
# Step 2.2: Name validation
# ---------------------------------------------------------------------------


def validate_names(
    characters: list[dict[str, Any]],
    chapters: list[Chapter],
    llm: LLMProvider,
) -> NameValidationReport:
    """Validate name logic: detect same-person-different-name,
    same-name-different-person, spelling variants, and missing names.

    Args:
        characters: Extracted character list from Step 2.1.
        chapters: Chapter list for context extraction.
        llm: LLM provider.

    Returns:
        NameValidationReport with all detected issues.
    """
    issues: list[NameValidationIssue] = []

    # Check 1: Spelling variants (edit distance < 2 between names)
    logger.info("Checking for spelling variants...")
    spelling_issues = _check_spelling_variants(characters, chapters, llm)
    issues.extend(spelling_issues)

    # Check 2: Same person, different names
    logger.info("Checking for same-person-different-name...")
    spdn_issues = _check_same_person_different_names(characters, chapters, llm)
    issues.extend(spdn_issues)

    # Check 3: Same name, different persons
    logger.info("Checking for same-name-different-person...")
    sndp_issues = _check_same_name_different_persons(characters, chapters, llm)
    issues.extend(sndp_issues)

    # Prioritize
    high = sum(1 for i in issues if i.priority == "high")
    medium = sum(1 for i in issues if i.priority == "medium")
    low = sum(1 for i in issues if i.priority == "low")

    logger.info("Name validation: %d issues (%d high, %d medium, %d low)",
                 len(issues), high, medium, low)

    return NameValidationReport(
        total_issues=len(issues),
        high_priority=high,
        medium_priority=medium,
        low_priority=low,
        issues=issues,
    )


def _check_spelling_variants(
    characters: list[dict[str, Any]],
    chapters: list[Chapter],
    llm: LLMProvider,
) -> list[NameValidationIssue]:
    """Check for characters whose names are very similar (possible typos).

    Uses edit distance heuristic + AI verification.
    """
    issues = []
    names = [c["name"] for c in characters]

    for i, name1 in enumerate(names):
        for name2 in names[i + 1 :]:
            # Quick heuristic: edit distance
            if _edit_distance(name1, name2) <= 1 and name1 != name2:
                # AI verification
                logger.debug("Spelling variant candidate: '%s' vs '%s'", name1, name2)

                try:
                    # Find context snippets for both names
                    ctx1 = _find_name_context(name1, chapters)
                    ctx2 = _find_name_context(name2, chapters)

                    prompt = NAME_VALIDATION_SAME_PERSON.format(
                        name1=name1,
                        name2=name2,
                        context1=ctx1[:2000],
                        context2=ctx2[:2000],
                    )
                    result = llm.complete_json(prompt, system_prompt=NAME_VALIDATION_SYSTEM)

                    if result.get("is_same_person"):
                        issues.append(NameValidationIssue(
                            issue_type=NameValidationIssueType.SPELLING_VARIANT,
                            names_involved=[name1, name2],
                            evidence=[ctx1[:200], ctx2[:200]],
                            ai_judgment=result.get("reasoning", ""),
                            ai_confidence=Confidence(result.get("confidence", "medium")),
                            suggested_action="merge",
                            priority="high",
                        ))
                except Exception as e:
                    logger.error("Variant check failed for '%s'/'%s': %s", name1, name2, e)

    return issues


def _check_same_person_different_names(
    characters: list[dict[str, Any]],
    chapters: list[Chapter],
    llm: LLMProvider,
) -> list[NameValidationIssue]:
    """Check if two different character names might refer to the same person.

    Uses character feature comparison (gender + age + role + context overlap).
    """
    issues = []

    # Compare characters with overlapping chapters or similar features
    for i, char1 in enumerate(characters):
        for char2 in characters[i + 1 :]:
            # Skip if same name
            if char1["name"] == char2["name"]:
                continue

            # Heuristic: check for feature similarity
            similarity = _character_feature_similarity(char1, char2)
            if similarity >= 0.6:
                logger.debug(
                    "Same-person candidate: '%s' vs '%s' (sim=%.2f)",
                    char1["name"], char2["name"], similarity,
                )

                try:
                    ctx1 = _find_name_context(char1["name"], chapters)
                    ctx2 = _find_name_context(char2["name"], chapters)

                    prompt = NAME_VALIDATION_SAME_PERSON.format(
                        name1=char1["name"],
                        name2=char2["name"],
                        context1=ctx1[:2000],
                        context2=ctx2[:2000],
                    )
                    result = llm.complete_json(prompt, system_prompt=NAME_VALIDATION_SYSTEM)

                    if result.get("is_same_person"):
                        issues.append(NameValidationIssue(
                            issue_type=NameValidationIssueType.SAME_PERSON_DIFFERENT_NAME,
                            names_involved=[char1["name"], char2["name"]],
                            evidence=[ctx1[:200], ctx2[:200]],
                            ai_judgment=result.get("reasoning", ""),
                            ai_confidence=Confidence(result.get("confidence", "medium")),
                            suggested_action="merge",
                            priority="high",
                        ))
                except Exception as e:
                    logger.error(
                        "Same-person check failed for '%s'/'%s': %s",
                        char1["name"], char2["name"], e,
                    )

    return issues


def _check_same_name_different_persons(
    characters: list[dict[str, Any]],
    chapters: list[Chapter],
    llm: LLMProvider,
) -> list[NameValidationIssue]:
    """Check if a single name might refer to multiple different people.

    Uses context analysis across all occurrences.
    """
    issues = []

    # For each character name, collect all contexts
    for char in characters:
        name = char["name"]
        contexts = _find_all_name_contexts(name, chapters)

        if len(contexts) > 1:
            # Format contexts for AI check
            context_list = "\n\n---\n\n".join(
                f"出现{i+1} (第{c['chapter']}章):\n{c['context']}"
                for i, c in enumerate(contexts[:10])
            )

            try:
                prompt = NAME_VALIDATION_SAME_NAME.format(
                    name=name,
                    contexts=context_list[:4000],
                )
                result = llm.complete_json(prompt, system_prompt=NAME_VALIDATION_SYSTEM)

                if not result.get("is_same_person_everywhere", True):
                    issues.append(NameValidationIssue(
                        issue_type=NameValidationIssueType.SAME_NAME_DIFFERENT_PERSON,
                        names_involved=[name],
                        evidence=[c["context"][:200] for c in contexts[:5]],
                        ai_judgment=result.get("reasoning", ""),
                        ai_confidence=Confidence(result.get("confidence", "medium")),
                        suggested_action="separate",
                        priority="high",
                    ))
            except Exception as e:
                logger.error("Same-name check failed for '%s': %s", name, e)

    return issues


def _edit_distance(s1: str, s2: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if len(s1) < len(s2):
        return _edit_distance(s2, s1)

    if len(s2) == 0:
        return len(s1)

    prev_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            insert = prev_row[j + 1] + 1
            delete = curr_row[j] + 1
            substitute = prev_row[j] + (c1 != c2)
            curr_row.append(min(insert, delete, substitute))
        prev_row = curr_row

    return prev_row[-1]


def _character_feature_similarity(
    char1: dict[str, Any],
    char2: dict[str, Any],
) -> float:
    """Compute a rough similarity score between two characters.

    Based on gender, age range, role, and chapter overlap.

    Returns:
        Similarity score 0.0-1.0.
    """
    score = 0.0
    weight = 0.0

    # Gender
    g1 = char1.get("gender", "")
    g2 = char2.get("gender", "")
    if g1 and g2:
        weight += 0.3
        if g1 == g2:
            score += 0.3

    # Age range
    a1 = char1.get("age_range", "")
    a2 = char2.get("age_range", "")
    if a1 and a2:
        weight += 0.2
        if a1 == a2:
            score += 0.2

    # Role similarity
    r1 = char1.get("role", "")
    r2 = char2.get("role", "")
    if r1 and r2:
        weight += 0.2
        if r1 == r2:
            score += 0.2

    # Chapter overlap
    ch1 = set(char1.get("chapters_appeared", []))
    ch2 = set(char2.get("chapters_appeared", []))
    if ch1 and ch2:
        weight += 0.3
        overlap = len(ch1 & ch2) / max(len(ch1 | ch2), 1)
        score += 0.3 * overlap

    if weight == 0:
        return 0.0

    return score / weight


def _find_name_context(name: str, chapters: list[Chapter]) -> str:
    """Find the first significant context where a name appears.

    Args:
        name: Character name to search for.
        chapters: Chapter list.

    Returns:
        Context text surrounding the name.
    """
    for chapter in chapters:
        idx = chapter.content.find(name)
        if idx >= 0:
            start = max(0, idx - 200)
            end = min(len(chapter.content), idx + 300)
            return f"(第{chapter.index}章) {chapter.content[start:end]}"
    return ""


def _find_all_name_contexts(
    name: str,
    chapters: list[Chapter],
) -> list[dict[str, Any]]:
    """Find all contexts where a name appears across chapters.

    Returns:
        List of dicts with 'chapter' and 'context' keys.
    """
    contexts = []
    for chapter in chapters:
        idx = 0
        while True:
            idx = chapter.content.find(name, idx)
            if idx < 0:
                break
            start = max(0, idx - 150)
            end = min(len(chapter.content), idx + 200)
            contexts.append({
                "chapter": chapter.index,
                "context": chapter.content[start:end],
            })
            idx += len(name)
            if len(contexts) >= 3:  # Limit per chapter
                break
        if len(contexts) >= 10:  # Total limit
            break
    return contexts


# ---------------------------------------------------------------------------
# Step 2.3: Individual character modeling
# ---------------------------------------------------------------------------


def model_character(
    name: str,
    aliases: list[str],
    role: str,
    context: str,
    llm: LLMProvider,
) -> CharacterProfile:
    """Create a detailed profile for a single major character.

    Args:
        name: Character's primary name.
        aliases: All known aliases.
        role: Character role (PROTAGONIST, etc.).
        context: Text context featuring this character.
        llm: LLM provider.

    Returns:
        Complete CharacterProfile.
    """
    prompt = CHARACTER_MODELING_PROMPT.format(
        name=name,
        aliases=", ".join(aliases),
        role=role,
        context=context[:6000],
    )

    try:
        result = llm.complete_json(prompt, system_prompt=CHARACTER_MODELING_SYSTEM)

        physical_data = result.get("physical", {})
        personality_data = result.get("personality", {})
        speech_data = result.get("speech", {})
        arc_data = result.get("arc", {})

        return CharacterProfile(
            character_id=_name_to_id(name),
            name=name,
            aliases=aliases,
            role=role,
            archetype=result.get("archetype"),
            importance=_role_to_importance(role),
            physical=PhysicalDescription(
                age_estimate=physical_data.get("age_estimate"),
                gender=physical_data.get("gender"),
                height=physical_data.get("height"),
                appearance=physical_data.get("appearance"),
                distinguishing_features=physical_data.get("distinguishing_features", []),
            ),
            personality=Personality(
                traits=personality_data.get("traits", []),
                mbti_guess=personality_data.get("mbti_guess"),
                inner_conflict=personality_data.get("inner_conflict"),
            ),
            speech=SpeechPattern(
                pattern=speech_data.get("pattern"),
                catchphrases=speech_data.get("catchphrases", []),
                vocabulary_level=speech_data.get("vocabulary_level"),
                accent_dialect=speech_data.get("accent_dialect"),
            ),
            relationships=[],
            arc=CharacterArc(
                start_state=arc_data.get("start_state"),
                midpoint=arc_data.get("midpoint"),
                end_state=arc_data.get("end_state"),
                key_scenes=arc_data.get("key_scenes", []),
            ),
            casting_notes=result.get("casting_notes"),
        )
    except Exception as e:
        logger.error("Character modeling failed for '%s': %s", name, e)
        # Return minimal profile
        return CharacterProfile(
            character_id=_name_to_id(name),
            name=name,
            aliases=aliases,
            role=role,
            importance=_role_to_importance(role),
        )


def _name_to_id(name: str) -> str:
    """Convert a Chinese name to a pinyin-like ID.

    Simple heuristic: uses the name itself as base, lowercased and
    with spaces replaced by underscores.
    """
    # Simple transliteration: keep as-is for Chinese names
    # Replace spaces and special chars
    import re
    safe = re.sub(r"[^\w\u4e00-\u9fff]", "_", name.lower())
    return safe or f"char_{hash(name) % 10000}"


def _role_to_importance(role: str) -> int:
    """Map role string to importance score (1-5)."""
    mapping = {
        "PROTAGONIST": 5,
        "ANTAGONIST": 4,
        "MAJOR_SUPPORTING": 3,
        "SUPPORTING": 2,
        "MINOR": 1,
    }
    return mapping.get(role.upper(), 2)


# ---------------------------------------------------------------------------
# Step 2.4: Roster generation
# ---------------------------------------------------------------------------


def generate_roster(
    profiles: dict[str, CharacterProfile],
    minor_characters: list[dict[str, Any]],
) -> CharacterRoster:
    """Generate the character roster index from profiles.

    Args:
        profiles: Dict of character_id -> CharacterProfile.
        minor_characters: List of minor character dicts.

    Returns:
        CharacterRoster with entries and minor characters.
    """
    entries = {}
    for char_id, profile in profiles.items():
        entries[char_id] = CharacterRosterEntry(
            name=profile.name,
            role=profile.role,
            profile_file=f"character_profiles/{char_id}.yaml",
            importance=profile.importance,
        )

    minors = []
    for mc in minor_characters:
        minors.append(MinorCharacter(
            name=mc.get("name", "Unknown"),
            appears_in=mc.get("chapters_appeared", []),
            notes=mc.get("brief_description"),
        ))

    return CharacterRoster(
        characters=entries,
        minor_characters=minors,
    )


# ---------------------------------------------------------------------------
# Stage 2 main entry point
# ---------------------------------------------------------------------------


def _apply_merges(
    raw_characters: list[dict[str, Any]],
    name_report: NameValidationReport,
    chapters: list[Chapter],
) -> list[dict[str, Any]]:
    """Apply high-confidence character merges from name validation.

    When the AI determines two names refer to the same person with high
    confidence, merge them into a single character entry, combining aliases
    and chapter appearances. The longer name is kept as primary.
    """
    merge_issues = [
        i for i in name_report.issues
        if i.suggested_action == "merge" and i.ai_confidence == Confidence.HIGH
    ]

    if not merge_issues:
        return raw_characters

    # Build a name→index lookup
    name_to_idx: dict[str, int] = {}
    for idx, char in enumerate(raw_characters):
        name = char.get("name", "")
        if name:
            name_to_idx[name] = idx

    merged = set()  # indices to remove
    for issue in merge_issues:
        names = issue.names_involved
        if len(names) < 2:
            continue

        # Find indices
        indices = [name_to_idx.get(n) for n in names]
        indices = [i for i in indices if i is not None]
        if len(indices) < 2:
            continue

        # Keep the longer name as primary (more complete)
        indices.sort(key=lambda i: len(raw_characters[i].get("name", "")), reverse=True)
        idx_keep = indices[0]
        char_keep = raw_characters[idx_keep]

        for idx_drop in indices[1:]:
            char_drop = raw_characters[idx_drop]
            logger.info(
                "Merging '%s' into '%s' (AI: %s)",
                char_drop.get("name"), char_keep.get("name"), issue.ai_judgment,
            )
            # Merge aliases
            for alias in char_drop.get("aliases", []):
                if alias not in char_keep.setdefault("aliases", []):
                    char_keep["aliases"].append(alias)
            # Add the dropped name as an alias
            drop_name = char_drop.get("name", "")
            if drop_name and drop_name not in char_keep.setdefault("aliases", []):
                char_keep["aliases"].append(drop_name)
            # Merge chapter appearances
            for ch in char_drop.get("chapters_appeared", []):
                if ch not in char_keep.setdefault("chapters_appeared", []):
                    char_keep["chapters_appeared"].append(ch)
            # Ensure earliest chapter is first after merge
            if char_keep.get("chapters_appeared"):
                char_keep["chapters_appeared"].sort()
            merged.add(idx_drop)

    if merged:
        merged_count = len(merged)
        raw_characters = [
            c for i, c in enumerate(raw_characters) if i not in merged
        ]
        logger.info("Applied %d character merge(s), %d characters remaining",
                     merged_count, len(raw_characters))

    return raw_characters


def run_stage2(
    novel_text: str,
    chapters: list[Chapter],
    llm: LLMProvider,
    config: Optional[dict[str, Any]] = None,
    existing_profiles: Optional[dict[str, Any]] = None,
    start_chapter: int = 0,
) -> dict[str, Any]:
    """Run Stage 2: complete character system.

    Args:
        novel_text: Full cleaned novel text.
        chapters: Chapter list from Stage 1.
        llm: LLM provider.
        config: Pipeline configuration.
        existing_profiles: Previously created CharacterProfile dict (for incremental updates).
        start_chapter: If > 0, only extract from chapters beyond this index.
    """
    config = config or {}
    new_chapters = chapters[start_chapter:]

    if start_chapter > 0 and existing_profiles:
        # Incremental mode: only extract from new chapters, merge into existing
        logger.info("=== Stage 2.1: Incremental Character Extraction (chapters %d-%d) ===",
                     start_chapter + 1, len(chapters))
        raw_characters = extract_characters(novel_text, llm, new_chapters)
        # Adjust chapter indices for extracted characters
        for c in raw_characters:
            if "mentioned_in_chapter" in c:
                c["mentioned_in_chapter"] += start_chapter
            if "chapters_appeared" in c:
                c["chapters_appeared"] = [ch + start_chapter for ch in c["chapters_appeared"]]

        logger.info("=== Stage 2.2: Name Validation ===")
        name_report = validate_names(raw_characters, chapters, llm)

        # Apply high-confidence merges
        raw_characters = _apply_merges(raw_characters, name_report, chapters)

        # Merge new characters into existing profiles
        profiles = _merge_into_existing_profiles(raw_characters, existing_profiles, new_chapters)
        minor_chars = [c for c in raw_characters if c.get("role", "").upper() not in
                       {"PROTAGONIST", "ANTAGONIST", "MAJOR_SUPPORTING"}]

        logger.info("=== Stage 2.4: Roster Generation ===")
        roster = generate_roster(profiles, minor_chars)

        return {
            "character_profiles": profiles,
            "character_roster": roster,
            "name_validation_report": name_report,
            "raw_characters": raw_characters,
        }

    # Full mode (original code path)
    logger.info("=== Stage 2.1: Character Extraction ===")
    raw_characters = extract_characters(novel_text, llm, chapters)

    logger.info("=== Stage 2.2: Name Validation ===")
    name_report = validate_names(raw_characters, chapters, llm)

    # Apply high-confidence merges before modeling
    raw_characters = _apply_merges(raw_characters, name_report, chapters)

    logger.info("=== Stage 2.3: Individual Character Modeling ===")
    profiles = {}

    # Identify major characters (PROTAGONIST, ANTAGONIST, MAJOR_SUPPORTING)
    major_roles = {"PROTAGONIST", "ANTAGONIST", "MAJOR_SUPPORTING"}
    major_chars = [c for c in raw_characters if c.get("role", "").upper() in major_roles]
    minor_chars = [c for c in raw_characters if c.get("role", "").upper() not in major_roles]

    logger.info("Modeling %d major characters...", len(major_chars))

    for i, char in enumerate(major_chars):
        name = char["name"]
        logger.info("  [%d/%d] Modeling: %s", i + 1, len(major_chars), name)

        # Collect all context for this character
        context = _collect_character_context(name, char.get("aliases", []), chapters)

        profile = model_character(
            name=name,
            aliases=char.get("aliases", []),
            role=char.get("role", "SUPPORTING"),
            context=context[:8000],
            llm=llm,
        )

        # Add chapter info
        profile.first_appearance_chapter = (
            char.get("chapters_appeared", [None])[0]
            if char.get("chapters_appeared")
            else None
        )
        profile.chapters_appeared = char.get("chapters_appeared", [])

        profiles[profile.character_id] = profile

    logger.info("=== Stage 2.4: Roster Generation ===")
    roster = generate_roster(profiles, minor_chars)

    return {
        "character_profiles": profiles,
        "character_roster": roster,
        "name_validation_report": name_report,
        "raw_characters": raw_characters,
    }


def _merge_into_existing_profiles(
    new_characters: list[dict[str, Any]],
    existing_profiles: dict[str, Any],
    new_chapters: list[Chapter],
) -> dict[str, Any]:
    """Merge newly extracted characters into existing character profiles.

    - Update chapters_appeared for existing characters
    - Add new characters to profiles (with basic modeling, no LLM call)
    - Recalculate importance scores
    """
    profiles = dict(existing_profiles)  # Copy
    new_chapter_indices = [ch.index for ch in new_chapters]

    for new_char in new_characters:
        name = new_char.get("name", "")
        char_id = _name_to_id(name)

        if char_id in profiles:
            # Existing character: update chapters_appeared
            existing = profiles[char_id]
            for ch in new_char.get("chapters_appeared", []):
                if ch not in existing.chapters_appeared:
                    existing.chapters_appeared.append(ch)
            # Update importance based on total appearances
            existing.importance = _calc_importance(len(existing.chapters_appeared),
                                                    existing.role, name, new_char)
            logger.info("Updated: %s (now appears in %d chapters, importance=%d)",
                         name, len(existing.chapters_appeared), existing.importance)
        else:
            # New character: create basic profile (no LLM call)
            profile = CharacterProfile(
                character_id=char_id,
                name=name,
                aliases=new_char.get("aliases", []),
                role=new_char.get("role", "SUPPORTING"),
                importance=_calc_importance(
                    len(new_char.get("chapters_appeared", [])),
                    new_char.get("role", "SUPPORTING"),
                    name, new_char,
                ),
                first_appearance_chapter=(
                    new_char.get("chapters_appeared", [None])[0]
                    if new_char.get("chapters_appeared")
                    else None
                ),
                chapters_appeared=new_char.get("chapters_appeared", []),
            )
            profiles[char_id] = profile
            logger.info("Added new character: %s (role=%s, importance=%d)",
                         name, profile.role, profile.importance)

    return profiles


def _calc_importance(
    chapter_count: int,
    role: str,
    name: str,
    char_data: dict,
) -> int:
    """Calculate importance score (1-5) based on appearances and role."""
    role_weights = {
        "PROTAGONIST": 4,
        "ANTAGONIST": 3,
        "MAJOR_SUPPORTING": 3,
        "SUPPORTING": 2,
        "MINOR": 1,
    }
    base = role_weights.get(role.upper(), 2)

    # Bonus for appearing in many chapters
    if chapter_count >= 6:
        base += 1
    elif chapter_count >= 3:
        pass  # no bonus for moderate appearances

    return max(1, min(5, base))


def _collect_character_context(
    name: str,
    aliases: list[str],
    chapters: list[Chapter],
    max_total_chars: int = 12000,
) -> str:
    """Collect text context snippets featuring a character.

    Args:
        name: Character primary name.
        aliases: Known aliases.
        chapters: Chapter list.
        max_total_chars: Maximum total characters to collect.

    Returns:
        Concatenated context snippets.
    """
    search_terms = [name] + aliases
    snippets = []
    total_chars = 0

    for chapter in chapters:
        for term in search_terms:
            idx = 0
            count = 0
            while count < 5:  # Max 5 snippets per chapter
                idx = chapter.content.find(term, idx)
                if idx < 0:
                    break
                start = max(0, idx - 200)
                end = min(len(chapter.content), idx + 400)
                snippet = chapter.content[start:end]

                # Avoid duplicate snippets
                if snippet not in snippets:
                    snippets.append(snippet)
                    total_chars += len(snippet)

                idx += len(term)
                count += 1

                if total_chars >= max_total_chars:
                    break
            if total_chars >= max_total_chars:
                break
        if total_chars >= max_total_chars:
            break

    return "\n\n---\n\n".join(snippets)
