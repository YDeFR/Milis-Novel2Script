"""Tests for Pydantic data models."""

import pytest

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
from novel2script.models.novel import Chapter, NovelInput
from novel2script.models.script import (
    ActionBeat,
    BeatType,
    DialogueBeat,
    Episode,
    ParentheticalBeat,
    ProductionNotes,
    Scene,
    Script,
    VisualCueBeat,
)
from novel2script.models.setting import Setting, SettingLibrary
from novel2script.models.validation import (
    Confidence,
    NameValidationIssue,
    NameValidationIssueType,
    NameValidationReport,
    TypoIssue,
    TypoReport,
)


class TestNovelModels:
    def test_chapter_creation(self):
        ch = Chapter(index=1, title="第一章", content="测试内容")
        assert ch.index == 1
        assert ch.title == "第一章"
        assert ch.content == "测试内容"

    def test_novel_input(self):
        chapters = [
            Chapter(index=1, title="第一章", content="内容1"),
            Chapter(index=2, title="第二章", content="内容2"),
        ]
        novel = NovelInput(title="测试小说", chapters=chapters)
        assert novel.title == "测试小说"
        assert len(novel.chapters) == 2


class TestCharacterModels:
    def test_character_profile_full(self):
        profile = CharacterProfile(
            character_id="wang_ling",
            name="王凌",
            aliases=["阿凌", "王少"],
            role="PROTAGONIST",
            archetype="复仇型主角",
            importance=5,
            physical=PhysicalDescription(
                age_estimate="25-28",
                gender="男",
                appearance="剑眉星目",
                distinguishing_features=["左手伤疤"],
            ),
            personality=Personality(
                traits=["果断", "隐忍", "重情义"],
                mbti_guess="INTJ",
                inner_conflict="复仇与不愿牵连无辜之间的挣扎",
            ),
            speech=SpeechPattern(
                pattern="简洁有力",
                catchphrases=["有趣"],
                vocabulary_level="中高",
            ),
            relationships=[
                Relationship(
                    **{"with": "li_xiaomei", "type": "青梅竹马", "dynamic": "互相试探"}
                )
            ],
            arc=CharacterArc(
                start_state="隐姓埋名的复仇者",
                end_state="放下仇恨",
            ),
            casting_notes="需要能表现冷峻外表的演员",
        )
        assert profile.character_id == "wang_ling"
        assert profile.importance == 5
        assert len(profile.personality.traits) == 3

    def test_character_roster(self):
        roster = CharacterRoster(
            characters={
                "wang_ling": CharacterRosterEntry(
                    name="王凌",
                    role="PROTAGONIST",
                    profile_file="character_profiles/wang_ling.yaml",
                    importance=5,
                )
            },
            minor_characters=[
                MinorCharacter(name="路人甲", appears_in=[1, 5])
            ],
        )
        assert "wang_ling" in roster.characters
        assert len(roster.minor_characters) == 1


class TestScriptModels:
    def test_action_beat(self):
        beat = ActionBeat(description="王凌推门而入")
        assert beat.type == BeatType.ACTION
        assert beat.description == "王凌推门而入"

    def test_dialogue_beat(self):
        beat = DialogueBeat(
            character_id="wang_ling",
            character_name="王凌",
            line="张大人，好久不见。",
        )
        assert beat.type == BeatType.DIALOGUE
        assert beat.character_name == "王凌"

    def test_visual_cue_beat(self):
        beat = VisualCueBeat(cue_type="CLOSE_UP", description="左手伤疤特写")
        assert beat.type == BeatType.VISUAL_CUE
        assert beat.cue_type == "CLOSE_UP"

    def test_parenthetical_beat(self):
        beat = ParentheticalBeat(
            character_id="zhang_wei",
            direction="强作镇定，手指微微颤抖",
        )
        assert beat.type == BeatType.PARENTHETICAL

    def test_scene_creation(self):
        scene = Scene(
            scene_id="ch1_sc1",
            scene_number=1,
            setting_id="wang_mansion",
            setting_name="王府大厅",
            heading="INT. 王府大厅 - 日",
            characters_present=["wang_ling", "zhang_wei"],
            beats=[
                {"type": "ACTION", "description": "王凌推门而入"}
            ],
            source_chapter=1,
        )
        assert scene.scene_id == "ch1_sc1"
        assert len(scene.beats) == 1

    def test_episode_creation(self):
        scene = Scene(
            scene_id="ch1_sc1",
            scene_number=1,
            setting_id="wang_mansion",
            setting_name="王府大厅",
            heading="INT. 王府大厅 - 日",
            beats=[],
            source_chapter=1,
        )
        episode = Episode(
            episode_number=1,
            title="归来",
            scenes=[scene],
            estimated_duration_sec=180,
        )
        assert episode.episode_number == 1
        assert len(episode.scenes) == 1

    def test_script_creation(self):
        script = Script(
            metadata={"title": "测试", "conversion_date": "2026-06-06"},
            episodes=[],
            production_notes=ProductionNotes(
                producibility_score=7,
                estimated_budget_tier="medium",
            ),
        )
        assert script.metadata["title"] == "测试"

    def test_production_notes(self):
        notes = ProductionNotes(
            estimated_total_duration_min=90,
            estimated_budget_tier="medium",
            actor_count=12,
            location_count=6,
            vfx_complexity="low",
            producibility_score=7,
        )
        assert notes.producibility_score == 7
        assert 1 <= notes.producibility_score <= 10


class TestSettingModels:
    def test_setting_creation(self):
        setting = Setting(
            setting_id="wang_mansion",
            name="王府大厅",
            type="INT",
            location="京城",
            description="宽敞的大厅",
            mood="庄重威严",
        )
        assert setting.setting_id == "wang_mansion"
        assert setting.type == "INT"

    def test_setting_library(self):
        lib = SettingLibrary(settings={
            "wang_mansion": Setting(setting_id="wang_mansion", name="王府大厅"),
        })
        assert "wang_mansion" in lib.settings


class TestValidationModels:
    def test_typo_issue(self):
        issue = TypoIssue(
            original_text="在见",
            corrected_text="再见",
            error_type="typo",
            confidence=Confidence.HIGH,
        )
        assert issue.confidence == Confidence.HIGH
        assert not issue.needs_review  # High confidence should be auto-corrected

    def test_typo_report(self):
        report = TypoReport(
            total_errors=10,
            auto_corrected=8,
            needs_review=2,
            issues=[
                TypoIssue(
                    original_text="测试错字",
                    corrected_text="测试正确",
                    error_type="typo",
                    confidence=Confidence.HIGH,
                )
            ],
        )
        assert report.total_errors == 10
        assert report.auto_corrected == 8

    def test_name_validation_issue(self):
        issue = NameValidationIssue(
            issue_type=NameValidationIssueType.SPELLING_VARIANT,
            names_involved=["王林", "王琳"],
            chapters=[3, 7],
            evidence=["第3章上下文", "第7章上下文"],
            ai_judgment="判断为同一人",
            ai_confidence=Confidence.HIGH,
            suggested_action="merge",
            priority="high",
        )
        assert issue.issue_type == NameValidationIssueType.SPELLING_VARIANT
        assert len(issue.names_involved) == 2
        assert issue.priority == "high"

    def test_name_validation_report(self):
        issue = NameValidationIssue(
            issue_type=NameValidationIssueType.SAME_PERSON_DIFFERENT_NAME,
            names_involved=["张主任", "老张"],
            ai_confidence=Confidence.MEDIUM,
            suggested_action="merge",
            priority="medium",
        )
        report = NameValidationReport(
            total_issues=1,
            high_priority=0,
            medium_priority=1,
            low_priority=0,
            issues=[issue],
        )
        assert report.total_issues == 1
        assert report.medium_priority == 1
