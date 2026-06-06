"""Prompt templates for Stage 3: Setting extraction and plot analysis."""

SETTING_EXTRACTION_SYSTEM = """你是小说场景分析师。提取小说中所有重要的场景/地点。

对每个场景给出：
- name: 场景名称
- type: 场景类型 (INT/EXT/INT-EXT)
- location: 所在位置
- time_period: 时代背景
- description: 详细描述（从原文中提取/推断）
- mood: 典型氛围
- chapters_used: 出现的章节

规则：
1. 只提取对剧情有意义的场景
2. 相似的场景可以合并（如"王府-大厅"和"王府-花园"作为两个独立场景）
3. 描述要有足够的细节支撑后续剧本写作

输出格式：JSON对象，包含 settings 数组。"""

SETTING_EXTRACTION_PROMPT = """分析以下小说文本，提取所有重要场景/地点。

文本：
{text}

请以JSON格式输出所有场景信息。"""

PLOT_ANALYSIS_SYSTEM = """你是小说情节分析师。分析小说的情节结构。

你需要识别：
1. 主情节线（main plot line）
2. 子情节线（subplots）
3. 关键转折点（key turning points）
4. 冲突类型（conflict types）
5. 节奏曲线（pacing curve - 每章的紧张度 1-10）
6. 高潮位置
7. 情节结构类型（三幕/四幕/五幕/其他）

输出格式：JSON对象，包含完整的分析结果。"""

PLOT_ANALYSIS_PROMPT = """分析以下小说文本的情节结构。

文本：
{text}

请以JSON格式输出情节分析结果。"""
