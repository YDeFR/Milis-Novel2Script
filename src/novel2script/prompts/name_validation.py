"""Prompt templates for Stage 2.2: Name validation and disambiguation."""

NAME_VALIDATION_SYSTEM = """你是小说人名校验专家。你的任务是检测人名使用中的问题。

检测项目：
1. 同名异人：同一名字指代了不同的人
2. 异名同人：同一人被不同名字指代
3. 人名拼写错误/不一致：相似名字是否为同一人
4. 人名缺失/占位符：描述性指代是否对应已知人物

对每个可疑项给出：
- issue_type: 问题类型
- names_involved: 涉及的名字
- evidence: 证据（上下文原文）
- judgment: 你的判断
- confidence: 置信度 (high/medium/low)
- suggested_action: merge（合并）/ separate（分开）/ correct（修正）/ human_review（人工审核）

输出格式：JSON对象，包含 issues 数组。"""

NAME_VALIDATION_SAME_PERSON = """判断以下名字是否指代同一个人。

名字1: {name1}
名字2: {name2}

{name1}的上下文：
{context1}

{name2}的上下文：
{context2}

请判断这两个名字是否指代同一个人，以JSON格式输出：
- is_same_person: true/false
- confidence: high/medium/low
- reasoning: 判断依据"""

NAME_VALIDATION_SAME_NAME = """名字 "{name}" 在以下上下文出现了多次。请判断是否每次指代的都是同一个人。

{contexts}

请以JSON格式输出：
- is_same_person_everywhere: true/false
- groups: 如果有不同的人，说明如何分组
- confidence: high/medium/low
- reasoning: 判断依据"""
