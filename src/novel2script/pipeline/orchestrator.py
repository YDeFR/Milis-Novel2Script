"""Pipeline orchestrator.

Coordinates execution of all pipeline stages, handles checkpointing
and resume, and manages intermediate data flow between stages.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from novel2script.llm.provider import LLMProvider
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
    ):
        self.llm = llm
        self.config = config or {}
        self.checkpoint_dir = ensure_dir(
            checkpoint_dir
            or self.config.get("checkpoint", {}).get("checkpoint_dir", "checkpoints")
        )
        self.state: dict[str, Any] = {
            "pipeline_version": "0.1.0",
            "started_at": None,
            "stages": {},
        }
        self._data: dict[str, Any] = {}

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

    def run_stage2(self) -> dict[str, Any]:
        """Stage 2: Character extraction, name validation, and individual modeling.

        Returns:
            Dict with character_profiles, character_roster, name_validation_report.
        """
        from novel2script.pipeline.stage2_characters import run_stage2

        result = run_stage2(
            novel_text=self.get_data("novel_text", ""),
            chapters=self.get_data("chapters", []),
            llm=self.llm,
            config=self.config,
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

    def run_stage4(self) -> dict[str, Any]:
        """Stage 4: Per-chapter scene conversion.

        Returns:
            Dict with converted_scenes list.
        """
        from novel2script.pipeline.stage4_conversion import run_stage4

        result = run_stage4(
            chapters=self.get_data("chapters", []),
            character_profiles=self.get_data("character_profiles", {}),
            setting_library=self.get_data("setting_library", {}),
            plot_analysis=self.get_data("plot_analysis", {}),
            llm=self.llm,
            config=self.config,
        )
        self.set_data("converted_scenes", result["scenes"])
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

        result = run_stage6(
            scenes=self.get_data("converted_scenes", []),
            plot_analysis=self.get_data("plot_analysis", {}),
            config=self.config,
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
            setting_library=self.get_data("setting_library", {}),
            episodes=self.get_data("episodes", []),
            validation_report=self.get_data("validation_report"),
            typo_report=self.get_data("typo_report"),
            name_validation_report=self.get_data("name_validation_report"),
            output_dir=output_dir or self.config.get("output", {}).get("output_dir", "output"),
            config=self.config,
        )
        self.mark_stage_complete("stage7")
        return result

    # ------------------------------------------------------------------
    # Full pipeline
    # ------------------------------------------------------------------

    def run(self, input_file: str, output_dir: Optional[str] = None) -> dict[str, Any]:
        """Run the full pipeline.

        Args:
            input_file: Path to the source novel file.
            output_dir: Output directory for results.

        Returns:
            Dict with all pipeline outputs.
        """
        self.state["started_at"] = datetime.now().isoformat()
        self.state["input_file"] = input_file

        pipeline_config = self.config.get("pipeline", {})
        skip_typo = not pipeline_config.get("typo_check", {}).get("enabled", True)

        try:
            # Stage 0: Preprocessing
            if not self.stage_completed("stage0"):
                logger.info("=== Stage 0: Text Preprocessing & Typo Check ===")
                self.run_stage0(input_file, skip=skip_typo)
            else:
                logger.info("Stage 0 already completed, skipping")

            # Stage 1: Chapter segmentation
            if not self.stage_completed("stage1"):
                logger.info("=== Stage 1: Chapter Segmentation ===")
                self.run_stage1()
            else:
                logger.info("Stage 1 already completed, skipping")

            # Stage 2: Character extraction
            if not self.stage_completed("stage2"):
                logger.info("=== Stage 2: Character Extraction & Validation ===")
                self.run_stage2()
            else:
                logger.info("Stage 2 already completed, skipping")

            # Stage 3: Setting & plot analysis
            if not self.stage_completed("stage3"):
                logger.info("=== Stage 3: Setting & Plot Analysis ===")
                self.run_stage3()
            else:
                logger.info("Stage 3 already completed, skipping")

            # Stage 4: Scene conversion
            if not self.stage_completed("stage4"):
                logger.info("=== Stage 4: Scene Conversion ===")
                self.run_stage4()
            else:
                logger.info("Stage 4 already completed, skipping")

            # Stage 5: Cross-validation
            if not self.stage_completed("stage5"):
                logger.info("=== Stage 5: Cross-Validation ===")
                self.run_stage5()
            else:
                logger.info("Stage 5 already completed, skipping")

            # Stage 6: Episode assembly
            if not self.stage_completed("stage6"):
                logger.info("=== Stage 6: Episode Assembly ===")
                self.run_stage6()
            else:
                logger.info("Stage 6 already completed, skipping")

            # Stage 7: Serialization
            logger.info("=== Stage 7: YAML Serialization ===")
            output = self.run_stage7(output_dir)

            logger.info("Pipeline complete! Output: %s", output_dir or "output/")
            return output

        except Exception as e:
            logger.error("Pipeline failed: %s", e, exc_info=True)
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
                "Auto-generated by Novel2Script pipeline",
                "Review all character profiles and beats before production",
            ],
        }
