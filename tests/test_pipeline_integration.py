"""Integration tests for the pipeline (without LLM calls)."""

import pytest

from novel2script.models.novel import Chapter
from novel2script.models.script import Scene
from novel2script.pipeline.stage1_segmentation import run_stage1
from novel2script.pipeline.stage6_episodes import assemble_episodes, estimate_scene_duration


class TestPipelineIntegration:
    """Integration tests using fake data (no LLM)."""

    def test_stage1_end_to_end(self):
        text = """
第一章 序章

这是第一章的内容。王凌站在城墙上，望着远方的京城。
他已经在外面漂泊了十年，如今终于回来了。

第二章 重逢

王凌走进王府，看到了熟悉的景象。
一切都变了，又好像什么都没变。
"""
        result = run_stage1(text)
        assert result["chapter_count"] >= 2
        assert len(result["chapters"]) >= 2

    def test_episode_assembly_empty(self):
        episodes = assemble_episodes([], {})
        assert episodes == []

    def test_episode_assembly_single_scene(self):
        scene = Scene(
            scene_id="ch1_sc1",
            scene_number=1,
            setting_id="test_setting",
            setting_name="测试场景",
            heading="INT. 测试场景 - 日",
            beats=[
                {"type": "ACTION", "description": "测试动作"},
                {"type": "DIALOGUE", "character_id": "test", "character_name": "测试", "line": "测试台词"},
            ],
            source_chapter=1,
        )
        episodes = assemble_episodes([scene], {})
        assert len(episodes) == 1
        assert len(episodes[0].scenes) == 1

    def test_episode_assembly_max_scenes(self):
        scenes = []
        for i in range(20):
            scenes.append(Scene(
                scene_id=f"test_sc{i}",
                scene_number=i + 1,
                setting_id="test",
                setting_name="测试",
                heading="INT. 测试 - 日",
                beats=[{"type": "ACTION", "description": f"动作{i}"}],
                source_chapter=i // 5 + 1,
            ))
        episodes = assemble_episodes(
            scenes, {},
            max_scenes_per_episode=5,
            target_duration_min=1,
            max_duration_min=60,
        )
        assert len(episodes) >= 2  # Should split into multiple episodes

    def test_episode_numbering(self):
        scenes = []
        for i in range(3):
            scenes.append(Scene(
                scene_id=f"test_sc{i}",
                scene_number=0,  # Will be renumbered
                setting_id="test",
                setting_name="测试",
                heading="INT. 测试 - 日",
                beats=[],
                source_chapter=1,
            ))
        episodes = assemble_episodes([scenes[0]], {})
        assert episodes[0].episode_number == 1

    def test_scene_duration_estimation(self):
        scene = Scene(
            scene_id="test",
            scene_number=1,
            setting_id="test",
            setting_name="测试",
            heading="INT. 测试 - 日",
            beats=[
                {"type": "ACTION", "description": "动作"},
                {"type": "ACTION", "description": "动作2"},
                {"type": "DIALOGUE", "character_id": "c1", "character_name": "角色1", "line": "你好"},
            ],
            source_chapter=1,
        )
        duration = estimate_scene_duration(scene)
        assert duration > 0  # Should have some duration
