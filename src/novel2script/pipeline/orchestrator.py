"""Pipeline orchestrator.

Coordinates execution of all pipeline stages, handles checkpointing
and resume, and manages intermediate data flow between stages.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from novel2script.llm.provider import LLMProvider
from novel2script.models.setting import SettingLibrary
from novel2script.utils.io import ensure_dir, read_json, write_json

logger = logging.getLogger(__name__)

# Pipeline state keys
STAGE_COMPLETE = "complete"
STAGE_FAILED = "failed"


class PipelineOrchestrator:
    """Orchestrates the entire novel-to-script pipeline.

    Handles stage execution order, data passing between stages,
    checkpointing for resume support, and error recovery.
    """

    def __init__(
        self,
        llm: LLMProvider,
        config: Optional[dict[str, Any]] = None,
        checkpoint_dir: Optional[str] = None,
        progress_callback: Optional[Callable[[str, str, str], None]] = None,
    ):
        self.llm = llm
        self.config = config or {}
        self.checkpoint_dir = ensure_dir(
            checkpoint_dir
            or self.config.get("checkpoint", {}).get("checkpoint_dir", "checkpoints")
        )
        self.progress_callback = progress_callback
        self.state: dict[str, Any] = {
            "pipeline_version": "0.1.0",
            "started_at": None,
            "stages": {},
        }
        self._data: dict[str, Any] = {}

    def _notify_progress(self, stage: str, status: str, message: str) -> None:
        """Notify progress callback if set. Failures in callback are silently ignored."""
        if self.progress_callback:
            try:
                self.progress_callback(stage, status, message)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Checkpoint management
    # ------------------------------------------------------------------

    def _checkpoint_path(self) -> Path:
        return self.checkpoint_dir / "pipeline_state.json"

    def save_checkpoint(self) -> None:
        """Save current pipeline state to disk."""
        self.state["updated_at"] = datetime.now().isoformat()
        write_json(self._checkpoint_path(), self.state)
        logger.info("Checkpoint saved to %s", self._checkpoint_path())

    def load_checkpoint(self) -> bool:
        """Load pipeline state from disk. Returns True if a checkpoint was found."""
        path = self._checkpoint_path()
        if not path.exists():
            return False
        self.state = read_json(path)
        logger.info("Checkpoint loaded from %s (stages completed: %d)",
                     path, sum(1 for s in self.state.get("stages", {}).values()
                              if s == STAGE_COMPLETE))
        return True

    def stage_completed(self, stage_name: str) -> bool:
        """Check if a stage has been completed."""
        return self.state.get("stages", {}).get(stage_name) == STAGE_COMPLETE

    def mark_stage_complete(self, stage_name: str) -> None:
        """Mark a stage as completed."""
        self.state.setdefault("stages", {})[stage_name] = STAGE_COMPLETE
        self.save_checkpoint()

    def mark_stage_failed(self, stage_name: str, error: str) -> None:
        """Mark a stage as failed with error info."""
        self.state.setdefault("stages", {})[stage_name] = {
            "status": STAGE_FAILED,
            "error": error,
            "failed_at": datetime.now().isoformat(),
        }
        self.save_checkpoint()

    # ------------------------------------------------------------------
    # Data management
    # ------------------------------------------------------------------

    def _save_cleaned_novel(self, output_dir: str) -> str:
        """Save the cleaned full-text novel to the output directory.

        Args:
            output_dir: Output directory path.

        Returns:
            Path to the written file.
        """
        from pathlib import Path
        from novel2script.utils.io import ensure_dir, write_text

        novel_text = self.get_data("novel_text", "")
        if not novel_text:
            logger.warning("No cleaned novel text to save")
            return ""

        out_dir = ensure_dir(Path(output_dir))
        filepath = out_dir / "cleaned_novel.txt"
        write_text(str(filepath), novel_text)
        logger.info("Saved cleaned novel to %s (%d chars)", filepath, len(novel_text))
        return str(filepath)

    def _load_existing_data(self, output_dir: str) -> int:
        """Load existing output data for incremental update or resume mode.

        Returns:
            Number of previously processed chapters (0 if no prior output).
        """
        from pathlib import Path
        from novel2script.utils.io import read_yaml
        from novel2script.models.character import CharacterProfile, CharacterRoster, CharacterRosterEntry
        from novel2script.models.setting import Setting, SettingLibrary
        from novel2script.models.script import Episode, Scene

        out = Path(output_dir)
        loaded = 0

        # Load existing character profiles
        profiles_dir = out / "character_profiles"
        if profiles_dir.is_dir():
            profiles = {}
            for f in profiles_dir.glob("*.yaml"):
                data = read_yaml(str(f))
                if data and "character_id" in data:
                    profile = CharacterProfile(**data)
                    profiles[profile.character_id] = profile
            if profiles:
                self.set_data("character_profiles", profiles)
                logger.info("Loaded %d existing character profiles", len(profiles))
                loaded += 1

        # Load existing character roster
        roster_file = out / "character_roster.yaml"
        if roster_file.exists():
            roster_data = read_yaml(str(roster_file))
            if roster_data:
                self.set_data("character_roster", roster_data)
                logger.info("Loaded existing character roster")

        # Load existing settings
        settings_file = out / "settings.yaml"
        if settings_file.exists():
            settings_data = read_yaml(str(settings_file))
            if settings_data:
                # Handle both wrapped {"settings": {...}} and unwrapped forms
                inner = settings_data.get("settings", settings_data)
                if isinstance(inner, dict):
                    settings_dict = {}
                    for sid, sdata in inner.items():
                        if isinstance(sdata, dict):
                            settings_dict[sid] = Setting(**sdata)
                    if settings_dict:
                        self.set_data("setting_library", SettingLibrary(settings=settings_dict))
                        logger.info("Loaded %d existing settings", len(settings_dict))

        # Load existing script (for episodes, scenes, and metadata)
        script_file = out / "script.yaml"
        if script_file.exists():
            script_data = read_yaml(str(script_file))
            if script_data:
                # Load title from metadata
                if "metadata" in script_data:
                    self.set_data("title", script_data["metadata"].get("title", "Untitled"))

                # Load episodes and scenes
                if "episodes" in script_data:
                    episodes = script_data["episodes"]
                    existing_episodes = []
                    all_scenes = []
                    for ep_data in episodes:
                        scenes = []
                        for sc_data in ep_data.get("scenes", []):
                            scene = Scene(**sc_data)
                            scenes.append(scene)
                            all_scenes.append(scene)
                        ep = Episode(
                            episode_number=ep_data.get("episode_number", 0),
                            title=ep_data.get("title"),
                            logline=ep_data.get("logline"),
                            scenes=scenes,
                            estimated_duration_sec=ep_data.get("estimated_duration_sec", 0),
                        )
                        existing_episodes.append(ep)
                    if existing_episodes:
                        self.set_data("existing_episodes", existing_episodes)
                        self.set_data("episodes", existing_episodes)
                        self.set_data("converted_scenes", all_scenes)
                        logger.info("Loaded %d episodes, %d scenes", len(existing_episodes), len(all_scenes))
                        # Count processed chapters
                        processed = set()
                        for ep in existing_episodes:
                            for sc in ep.scenes:
                                if sc.source_chapter:
                                    processed.add(sc.source_chapter)
                        if processed:
                            start_chapter = max(processed)
                            self.set_data("processed_chapters", start_chapter)
                            logger.info("Previously processed %d chapters", start_chapter)
                            return start_chapter

        # Load reports
        for report_name, data_key in [
            ("typo_report.yaml", "typo_report"),
            ("validation_report.yaml", "validation_report"),
            ("name_validation_report.yaml", "name_validation_report"),
        ]:
            rp = out / report_name
            if rp.exists():
                self.set_data(data_key, read_yaml(str(rp)))
                logger.info("Loaded %s", report_name)

        return 0

    def set_data(self, key: str, value: Any) -> None:
        """Store data for passing between stages."""
        self._data[key] = value

    def get_data(self, key: str, default: Any = None) -> Any:
        """Retrieve data stored by a previous stage."""
        return self._data.get(key, default)

    # ------------------------------------------------------------------
    # Stage execution
    # ------------------------------------------------------------------

    def run_stage0(self, input_file: str, skip: bool = False) -> dict[str, Any]:
        """Stage 0: Text preprocessing and typo checking.

        Args:
            input_file: Path to the novel text file.
            skip: If True, skip typo checking (only do basic preprocessing).

        Returns:
            Dict with cleaned_novel, typo_report, and encoding info.
        """
        from novel2script.pipeline.stage0_preprocess import run_stage0

        result = run_stage0(
            input_file=input_file,
            llm=self.llm if not skip else None,
            config=self.config,
        )
        self.set_data("novel_text", result["cleaned_text"])
        self.set_data("title", result.get("title", "Untitled"))
        self.set_data("typo_report", result.get("typo_report"))
        self.set_data("encoding", result["encoding"])
        self.mark_stage_complete("stage0")
        return result

    def run_stage1(self) -> dict[str, Any]:
        """Stage 1: Chapter segmentation and structure recognition.

        Returns:
            Dict with chapters list.
        """
        from novel2script.pipeline.stage1_segmentation import run_stage1

        novel_text = self.get_data("novel_text", "")
        result = run_stage1(
            text=novel_text,
            config=self.config,
        )
        self.set_data("chapters", result["chapters"])
        self.set_data("chapter_count", len(result["chapters"]))
        self.mark_stage_complete("stage1")
        return result

    def run_stage2(self, start_chapter: int = 0) -> dict[str, Any]:
        """Stage 2: Character extraction, name validation, and individual modeling.

        Args:
            start_chapter: If > 0, only extract from chapters beyond this index.

        Returns:
            Dict with character_profiles, character_roster, name_validation_report.
        """
        from novel2script.pipeline.stage2_characters import run_stage2

        existing = self.get_data("character_profiles") if start_chapter > 0 else None
        result = run_stage2(
            novel_text=self.get_data("novel_text", ""),
            chapters=self.get_data("chapters", []),
            llm=self.llm,
            config=self.config,
            existing_profiles=existing,
            start_chapter=start_chapter,
        )
        self.set_data("character_profiles", result["character_profiles"])
        self.set_data("character_roster", result["character_roster"])
        self.set_data("name_validation_report", result["name_validation_report"])
        self.mark_stage_complete("stage2")
        return result

    def run_stage3(self) -> dict[str, Any]:
        """Stage 3: Setting extraction and plot analysis.

        Returns:
            Dict with setting_library and plot_analysis.
        """
        from novel2script.pipeline.stage3_analysis import run_stage3

        result = run_stage3(
            novel_text=self.get_data("novel_text", ""),
            chapters=self.get_data("chapters", []),
            llm=self.llm,
            config=self.config,
        )
        self.set_data("setting_library", result["setting_library"])
        self.set_data("plot_analysis", result["plot_analysis"])
        self.mark_stage_complete("stage3")
        return result

    def run_stage4(self, start_chapter: int = 0) -> dict[str, Any]:
        """Stage 4: Per-chapter scene conversion.

        Args:
            start_chapter: If > 0, skip chapters 1..start_chapter.

        Returns:
            Dict with converted_scenes list.
        """
        from novel2script.pipeline.stage4_conversion import run_stage4

        result = run_stage4(
            chapters=self.get_data("chapters", []),
            character_profiles=self.get_data("character_profiles", {}),
            setting_library=self.get_data("setting_library") or SettingLibrary(),
            plot_analysis=self.get_data("plot_analysis", {}),
            llm=self.llm,
            config=self.config,
            start_chapter=start_chapter,
            existing_episodes=self.get_data("existing_episodes"),
        )
        self.set_data("converted_scenes", result["scenes"])
        self.set_data("unknown_characters", result.get("unknown_characters", {}))
        self.mark_stage_complete("stage4")
        return result

    def run_stage5(self) -> dict[str, Any]:
        """Stage 5: Cross-validation.

        Returns:
            Dict with validation_report.
        """
        from novel2script.pipeline.stage5_validation import run_stage5

        result = run_stage5(
            scenes=self.get_data("converted_scenes", []),
            character_profiles=self.get_data("character_profiles", {}),
            llm=self.llm,
            config=self.config,
        )
        self.set_data("validation_report", result["validation_report"])
        self.mark_stage_complete("stage5")
        return result

    def run_stage6(self) -> dict[str, Any]:
        """Stage 6: Episode assembly.

        Returns:
            Dict with episodes list.
        """
        from novel2script.pipeline.stage6_episodes import run_stage6

        existing = self.get_data("existing_episodes")
        result = run_stage6(
            scenes=self.get_data("converted_scenes", []),
            plot_analysis=self.get_data("plot_analysis", {}),
            config=self.config,
            existing_episodes=existing,
        )
        self.set_data("episodes", result["episodes"])
        self.mark_stage_complete("stage6")
        return result

    def run_stage7(self, output_dir: Optional[str] = None) -> dict[str, Any]:
        """Stage 7: YAML serialization.

        Returns:
            Dict with output file paths.
        """
        from novel2script.pipeline.stage7_serialize import run_stage7

        result = run_stage7(
            metadata=self._build_metadata(),
            character_roster=self.get_data("character_roster", {}),
            character_profiles=self.get_data("character_profiles", {}),
            setting_library=self.get_data("setting_library") or SettingLibrary(),
            episodes=self.get_data("episodes", []),
            validation_report=self.get_data("validation_report"),
            typo_report=self.get_data("typo_report"),
            name_validation_report=self.get_data("name_validation_report"),
            unknown_characters=self.get_data("unknown_characters", {}),
            output_dir=output_dir or self.config.get("output", {}).get("output_dir", "output"),
            config=self.config,
        )
        self.mark_stage_complete("stage7")
        return result

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------

    def run(self, input_file: str, output_dir: Optional[str] = None, *, skip_typo_override: bool = False, update_mode: bool = False) -> dict[str, Any]:
        """Run the full pipeline.

        Args:
            input_file: Path to the source novel file.
            output_dir: Output directory for results.
            skip_typo_override: Force-skip typo checking.
            update_mode: Incremental update - load existing profiles, only process new chapters.
        """
        self.state["started_at"] = datetime.now().isoformat()
        self.state["input_file"] = input_file

        # Resolve output directory early (needed for update/resume mode)
        resolved_output_dir = output_dir or self.config.get("output", {}).get("output_dir", "output")
        start_chapter = 0

        # Load existing data for update mode or resume
        has_completed_stages = any(
            v == STAGE_COMPLETE for v in self.state.get("stages", {}).values()
        )
        if update_mode or has_completed_stages:
            start_chapter = self._load_existing_data(resolved_output_dir)
            if update_mode:
                logger.info("Update mode: resuming from chapter %d", start_chapter + 1)
            else:
                logger.info("Resume mode: loaded existing data, starting from chapter %d", start_chapter + 1)

        skip_typo = skip_typo_override or not self.config.get("pipeline", {}).get("typo_check", {}).get("enabled", True)

        try:
            # Stage 0: Preprocessing
            if not self.stage_completed("stage0"):
                logger.info("=== Stage 0: Text Preprocessing & Typo Check ===")
                self._notify_progress("stage0", "started", "Text preprocessing & typo check")
                self.run_stage0(input_file, skip=skip_typo)
                # Save the cleaned full-text novel
                self._save_cleaned_novel(resolved_output_dir)
                self._notify_progress("stage0", "completed", "Text preprocessing complete")
            else:
                logger.info("Stage 0 already completed, skipping")
                self._notify_progress("stage0", "completed", "Skipped (already done)")

            # Stage 1: Chapter segmentation
            if not self.stage_completed("stage1"):
                logger.info("=== Stage 1: Chapter Segmentation ===")
                self._notify_progress("stage1", "started", "Chapter segmentation")
                self.run_stage1()
                self._notify_progress("stage1", "completed", "Chapter segmentation complete")
            else:
                logger.info("Stage 1 already completed, skipping")
                self._notify_progress("stage1", "completed", "Skipped (already done)")

            # Stage 2: Character extraction
            if not self.stage_completed("stage2") or update_mode:
                logger.info("=== Stage 2: Character Extraction & Validation ===")
                self._notify_progress("stage2", "started", "Character extraction & validation")
                self.run_stage2(start_chapter=start_chapter)
                self._notify_progress("stage2", "completed", "Character extraction complete")
            else:
                logger.info("Stage 2 already completed, skipping")
                self._notify_progress("stage2", "completed", "Skipped (already done)")

            # Stage 3: Setting & plot analysis
            if not self.stage_completed("stage3"):
                logger.info("=== Stage 3: Setting & Plot Analysis ===")
                self._notify_progress("stage3", "started", "Setting & plot analysis")
                self.run_stage3()
                self._notify_progress("stage3", "completed", "Setting analysis complete")
            else:
                logger.info("Stage 3 already completed, skipping")
                self._notify_progress("stage3", "completed", "Skipped (already done)")

            # Stage 4: Scene conversion
            if not self.stage_completed("stage4") or update_mode:
                logger.info("=== Stage 4: Scene Conversion ===")
                self._notify_progress("stage4", "started", "Scene conversion")
                self.run_stage4(start_chapter=start_chapter)
                self._notify_progress("stage4", "completed", "Scene conversion complete")
            else:
                logger.info("Stage 4 already completed, skipping")
                self._notify_progress("stage4", "completed", "Skipped (already done)")

            # Stage 5: Cross-validation
            if not self.stage_completed("stage5"):
                logger.info("=== Stage 5: Cross-Validation ===")
                self._notify_progress("stage5", "started", "Cross-validation")
                self.run_stage5()
                self._notify_progress("stage5", "completed", "Cross-validation complete")
            else:
                logger.info("Stage 5 already completed, skipping")
                self._notify_progress("stage5", "completed", "Skipped (already done)")

            # Stage 6: Episode assembly
            if not self.stage_completed("stage6"):
                logger.info("=== Stage 6: Episode Assembly ===")
                self._notify_progress("stage6", "started", "Episode assembly")
                self.run_stage6()
                self._notify_progress("stage6", "completed", "Episode assembly complete")
            else:
                logger.info("Stage 6 already completed, skipping")
                self._notify_progress("stage6", "completed", "Skipped (already done)")

            # Stage 7: Serialization
            logger.info("=== Stage 7: YAML Serialization ===")
            self._notify_progress("stage7", "started", "YAML serialization")
            output = self.run_stage7(output_dir)
            self._notify_progress("stage7", "completed", "Output complete")

            # Add cleaned_novel to output_files if it exists
            from pathlib import Path
            cleaned_path = Path(output_dir) / "cleaned_novel.txt"
            if cleaned_path.exists():
                output.setdefault("output_files", {})["cleaned_novel"] = str(cleaned_path)

            logger.info("Pipeline complete! Output: %s", output_dir or "output/")
            return output

        except Exception as e:
            logger.error("Pipeline failed: %s", e, exc_info=True)
            self._notify_progress("pipeline", "failed", str(e))
            raise

    def _build_metadata(self) -> dict[str, Any]:
        """Build metadata for the output script."""
        return {
            "title": self.get_data("title", "Untitled"),
            "author": self.get_data("author", "Unknown"),
            "conversion_date": datetime.now().strftime("%Y-%m-%d"),
            "tool_version": "0.1.0",
            "source_file": self.state.get("input_file", ""),
            "adaptation_notes": [
                "AI 辅助生成，人类作者请审阅编辑",
                "每个场景和对白都可能需要人工调整",
            ],
        }
