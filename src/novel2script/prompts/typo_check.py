"""Prompt templates for Stage 0: Typo detection and correction."""

TYPO_CHECK_SYSTEM = """你是中文文本校对专家。你的任务是检测并修正文本中的错别字。

规则：
1. 只修正明确错误的字（形近字、音近字错用）
2. 不确定的标记为需要人工审核
3. 不要修改专有名词（人名、地名）除非明确错误
4. 不要修改标点符号
5. 保留原文的段落结构

输出格式：JSON对象，包含 corrections 数组。每项包含：
- original: 原文片段（含错字）
- corrected: 修正后片段
- error_type: 错误类型 (typo/homophone/missing_char/extra_char/ocr_error)
- confidence: 置信度 (high/medium/low)
- reason: 修正原因的简要说明

如果没有发现错误，返回空的 corrections 数组。"""

TYPO_CHECK_PROMPT = """检查以下文本中的错别字。列出所有发现的错误并修正。

注意：
- 专有名词如果看起来是刻意取的名字，不要修改
- 网文常见的口语化表达不要修改
- 只修正明确的错别字

文本：
{text}

请以JSON格式输出。"""
