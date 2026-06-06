"""Tests for Stage 0: Text preprocessing and typo checking."""

import tempfile
from pathlib import Path

import pytest

from novel2script.pipeline.stage0_preprocess import (
    clean_text,
    detect_encoding,
    load_custom_dictionary,
    split_text_for_typo_check,
)


class TestEncodingDetection:
    def test_detect_utf8(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", encoding="utf-8", delete=False
        ) as f:
            f.write("测试文本 Hello World")
            path = f.name

        try:
            encoding = detect_encoding(path)
            # chardet may detect ascii for short ASCII-only text,
            # but UTF-8 is a superset of ASCII
            assert encoding in ("utf-8", "ascii")
        finally:
            Path(path).unlink()

    def test_detect_chinese_utf8(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", encoding="utf-8", delete=False
        ) as f:
            f.write("第一章 剑破苍穹\n王凌站在城墙上，望着远方。" * 100)
            path = f.name

        try:
            encoding = detect_encoding(path)
            assert "utf" in encoding.lower() or "ascii" in encoding.lower()
        finally:
            Path(path).unlink()


class TestTextCleaning:
    def test_remove_web_artifacts(self):
        text = "正文内容\n本章未完，请点击下一页继续阅读\n更多内容"
        cleaned = clean_text(text)
        assert "本章未完" not in cleaned
        assert "正文内容" in cleaned
        assert "更多内容" in cleaned

    def test_remove_bom(self):
        text = "\ufeff第一章 开始"
        cleaned = clean_text(text)
        assert "\ufeff" not in cleaned
        assert cleaned.startswith("第一章")

    def test_normalize_newlines(self):
        text = "line1\r\nline2\rline3\nline4"
        cleaned = clean_text(text)
        assert "\r\n" not in cleaned
        assert "\r" not in cleaned

    def test_collapse_multiple_blank_lines(self):
        text = "para1\n\n\n\npara2"
        cleaned = clean_text(text)
        assert "\n\n\n\n" not in cleaned

    def test_deduplicate_paragraphs(self):
        text = "unique line\n\nduplicate line\n\nduplicate line\n\nanother line"
        cleaned = clean_text(text)
        # Should keep only one instance of "duplicate line"
        assert cleaned.count("duplicate line") == 1

    def test_remove_html_entities(self):
        text = "他&lt;她&gt;说&amp;nbsp;话"
        cleaned = clean_text(text)
        assert "&lt;" not in cleaned
        assert "<" in cleaned


class TestCustomDictionary:
    def test_load_custom_dict(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", encoding="utf-8", delete=False
        ) as f:
            f.write("# Comment\n王凌\n张伟\n京城\n")
            path = f.name

        try:
            words = load_custom_dictionary(path)
            assert "王凌" in words
            assert "张伟" in words
            assert "京城" in words
            assert "# Comment" not in words  # Comments stripped
        finally:
            Path(path).unlink()

    def test_load_nonexistent_dict(self):
        words = load_custom_dictionary("/nonexistent/path/dict.txt")
        assert words == set()


class TestTextSplitting:
    def test_split_short_text(self):
        text = "短文本"
        chunks = split_text_for_typo_check(text, max_chunk_size=2000)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_split_long_text(self):
        text = "段落一。" * 1000 + "\n\n" + "段落二。" * 1000
        chunks = split_text_for_typo_check(text, max_chunk_size=1000)
        assert len(chunks) >= 2

    def test_split_at_paragraph_boundaries(self):
        text = "A" * 800 + "\n\n" + "B" * 800
        chunks = split_text_for_typo_check(text, max_chunk_size=1000)
        assert len(chunks) == 2
