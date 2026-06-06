"""Tests for Stage 1: Chapter segmentation."""

from novel2script.pipeline.stage1_segmentation import (
    DEFAULT_CHAPTER_PATTERNS,
    detect_chapters,
    split_into_chapters,
)


class TestChapterDetection:
    def test_detect_chinese_chapter_numbers(self):
        text = """
第1章 归来

王凌站在城墙上。

第2章 密谋

张伟在暗室中等待。
"""
        markers = detect_chapters(text)
        assert len(markers) >= 2

    def test_detect_chinese_character_numbers(self):
        text = """
第一章 序章

正文内容。

第二章 开始

更多内容。
"""
        markers = detect_chapters(text)
        assert len(markers) >= 2

    def test_detect_numbered_sections(self):
        text = """
一、序言

内容一

二、正文

内容二
"""
        markers = detect_chapters(text)
        assert len(markers) >= 2

    def test_false_positive_filtering(self):
        text = "他获得了第一名。\n\n第一个人走了。\n\n这是第一次尝试。"
        markers = detect_chapters(text)
        # These are NOT chapter headers
        chapter_markers = [(pos, title) for pos, title in markers
                          if "第" in title and ("名" in title or "个" in title or "次" in title)]
        assert len(chapter_markers) == 0

    def test_no_chapters_found(self):
        text = "这是一段没有章节标题的文本。"
        markers = detect_chapters(text)
        assert len(markers) == 0


class TestChapterSplitting:
    def test_split_basic(self):
        text = """
第1章 开始

第一章的内容。

第2章 继续

第二章的内容。
"""
        markers = detect_chapters(text)
        chapters = split_into_chapters(text, markers, min_chapter_length=10)
        assert len(chapters) == 2
        assert "第一章的内容" in chapters[0]["content"]

    def test_filter_short_chapters(self):
        text = """
第1章 开始

第一章的内容在这里。

第2章

很短

第3章 继续

第三章有足够的内容所以应该保留下来作为有效章节。
""" * 20
        markers = detect_chapters(text)
        chapters = split_into_chapters(text, markers, min_chapter_length=500)
        # Short chapter should be filtered
        for ch in chapters:
            assert len(ch["content"]) >= 500

    def test_single_chapter_fallback(self):
        text = "这是没有章节标记的全文内容。" * 50
        markers = detect_chapters(text)
        chapters = split_into_chapters(text, markers)
        assert len(chapters) == 1
        assert chapters[0]["title"] == "全文"
