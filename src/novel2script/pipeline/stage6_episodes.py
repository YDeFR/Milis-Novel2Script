"""Stage 6: Episode assembly.

Groups converted scenes into episodes based on:
- Target episode duration
- Scene count limits
- Plot structure (act breaks, chapter boundaries)
- Pacing curve from plot analysis
"""

from __future__ import annotations

import logging
from typing import Any

from novel2script.models.script import Episode, Scene

logger = logging.getLogger(__name__)

# Default seconds per beat for duration estimation
SECONDS_PER_BEAT = 30
DEFAULT_MAX_SCENES = 8
DEFAULT_TARGET_MINUTES = 20
DEFAULT_MAX_MINUTES = 45


def estimate_scene_duration(scene: Scene) -> int:
    """Estimate scene duration in seconds based on beat count.

    Args:
        scene: Scene with beats.

    Returns:
        Estimated duration in seconds.
    """
    beat_count = len(scene.beats)
    # Action beats take longer than dialogue
    action_beats = sum(1 for b in scene.beats if b.get("type") == "ACTION")
    dialogue_beats = beat_count - action_beats

    return action_beats * 45 + dialogue_beats * 20


def assemble_episodes(
    scenes: list[Scene],
    plot_analysis: dict[str, Any],
    max_scenes_per_episode: int = DEFAULT_MAX_SCENES,
    target_duration_min: int = DEFAULT_TARGET_MINUTES,
    max_duration_min: int = DEFAULT_MAX_MINUTES,
) -> list[Episode]:
    """Assemble scenes into episodes.

    Uses a greedy algorithm:
    1. Group scenes by chapter (natural breaks)
    2. Merge groups to fill target episode duration
    3. Respect max_scenes_per_episode and max_duration constraints

    Args:
        scenes: All converted scenes in order.
        plot_analysis: Plot analysis data.
        max_scenes_per_episode: Maximum scenes per episode.
        target_duration_min: Target episode duration in minutes.
        max_duration_min: Maximum episode duration in minutes.

    Returns:
        List of Episode models.
    """
    if not scenes:
        return []

    # Get pacing curve for act break detection
    pacing_curve = plot_analysis.get("pacing_curve", [])
    turning_points = plot_analysis.get("key_turning_points", [])

    target_duration_sec = target_duration_min * 60
    max_duration_sec = max_duration_min * 60

    # Group scenes by source chapter for natural break points
    chapter_groups: dict[int, list[Scene]] = {}
    for scene in scenes:
        ch = scene.source_chapter
        chapter_groups.setdefault(ch, []).append(scene)

    # Sort by chapter
    sorted_chapters = sorted(chapter_groups.keys())

    episodes: list[Episode] = []
    current_scenes: list[Scene] = []
    current_duration = 0
    episode_num = 0

    for ch_idx in sorted_chapters:
        ch_scenes = chapter_groups[ch_idx]

        for scene in ch_scenes:
            scene_duration = estimate_scene_duration(scene)

            # Check if adding this scene would exceed limits
            would_exceed_scenes = len(current_scenes) >= max_scenes_per_episode
            would_exceed_duration = (
                current_duration + scene_duration > max_duration_sec
                and current_duration > target_duration_sec * 0.5
            )

            if would_exceed_scenes or would_exceed_duration:
                # Finalize current episode
                if current_scenes:
                    episode_num += 1
                    episodes.append(_build_episode(episode_num, current_scenes, current_duration))
                    current_scenes = []
                    current_duration = 0

            current_scenes.append(scene)
            current_duration += scene_duration

    # Finalize last episode
    if current_scenes:
        episode_num += 1
        episodes.append(_build_episode(episode_num, current_scenes, current_duration))

    # Assign titles based on content
    for episode in episodes:
        if episode.scenes:
            first_scene = episode.scenes[0]
            episode.title = f"第{episode.episode_number}集"
            # Try to create a logline from the first scene's content
            if first_scene.beats:
                first_beat = first_scene.beats[0]
                desc = first_beat.get("description", first_beat.get("line", ""))
                episode.logline = desc[:100] if desc else None

    logger.info("Assembled %d episodes from %d scenes", len(episodes), len(scenes))
    for ep in episodes:
        logger.info(
            "  Episode %d: %d scenes, ~%d min",
            ep.episode_number,
            len(ep.scenes),
            ep.estimated_duration_sec // 60,
        )

    return episodes


def _build_episode(
    number: int,
    scenes: list[Scene],
    duration_sec: int,
) -> Episode:
    """Build an Episode model from a list of scenes.

    Args:
        number: Episode number.
        scenes: List of scenes.
        duration_sec: Estimated total duration in seconds.

    Returns:
        Episode model.
    """
    # Re-number scenes within episode
    for i, scene in enumerate(scenes):
        scene.scene_number = i + 1

    return Episode(
        episode_number=number,
        scenes=scenes,
        estimated_duration_sec=duration_sec,
    )


def run_stage6(
    scenes: list[Scene],
    plot_analysis: dict[str, Any],
    config: dict[str, Any] | None = None,
    existing_episodes: list | None = None,
) -> dict[str, Any]:
    """Run Stage 6: Episode assembly.

    Args:
        scenes: Converted scenes from Stage 4.
        plot_analysis: Plot analysis from Stage 3.
        config: Pipeline configuration.
        existing_episodes: Previously generated episodes to prepend.
    """
    config = config or {}
    ep_config = config.get("pipeline", {}).get("episodes", {})

    max_scenes = ep_config.get("max_scenes_per_episode", DEFAULT_MAX_SCENES)
    target_min = ep_config.get("target_episode_duration_min", DEFAULT_TARGET_MINUTES)
    max_min = ep_config.get("max_episode_duration_min", DEFAULT_MAX_MINUTES)

    logger.info("Assembling episodes (max %d scenes, target %d min, max %d min)",
                 max_scenes, target_min, max_min)

    new_episodes = assemble_episodes(
        scenes=scenes,
        plot_analysis=plot_analysis,
        max_scenes_per_episode=max_scenes,
        target_duration_min=target_min,
        max_duration_min=max_min,
    )

    # In incremental mode, prepend existing episodes and renumber
    if existing_episodes:
        last_num = existing_episodes[-1].episode_number if existing_episodes else 0
        for ep in new_episodes:
            last_num += 1
            ep.episode_number = last_num
        episodes = existing_episodes + new_episodes
        logger.info("Prepend %d existing episodes, total %d", len(existing_episodes), len(episodes))
    else:
        episodes = new_episodes

    return {"episodes": episodes}
