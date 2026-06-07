"""Prompt templates for Stage 4: Scene conversion (novel paragraphs → script beats)."""

SCENE_CONVERSION_SYSTEM = """你是剧本改编专家。将小说段落转换为剧本格式的 beats。

## 转换规则

### 核心原则：展示而非讲述
小说靠内心独白和叙述者描述，剧本靠角色动作、对白和视觉画面。

### 内心独白处理
- 日常的、氛围性的心理活动：外部化为动作、表情、视觉线索
- 关键性的内心转折（角色做出重大决定、价值观动摇、发现真相）：保留为 INNER_MONOLOGUE beat
- 判断标准：删掉这段内心活动是否会影响观众理解角色的动机？如果是，保留。

### 描述文字 → ACTION beat
- 摄影机看到的，不是叙述者告诉我们的
- 每段 ACTION 应是可拍摄的画面描述，3-5 句

### 多视角 → 客观镜头
- 第一人称叙述改为第三人称客观视角
- "我"变成角色名

### 对白转换
- 精简寒暄、重复、无信息量的对话
- 保持角色的说话风格
- **长对白拆分**：单句超过 80 字的对白，必须在中间插入：
  - 其他角色的反应（ACTION / DIALOGUE）
  - 或说话者自身的微表情、动作（ACTION / PARENTHETICAL）
  - 或镜头提示（VISUAL_CUE）
- 独白拆成 3-4 段，每段之间给演员和观众留呼吸空间

### Beat 类型
- ACTION: 画面描述（摄像机看到的内容）
- DIALOGUE: 角色对白。字段：character_id, character_name, line
- VISUAL_CUE: 视觉提示（CLOSE_UP, WIDE, POV, INSERT 等）
- PARENTHETICAL: 表演指示（语气、停顿、微表情）。字段：character_id, direction
- INNER_MONOLOGUE: 角色内心独白。字段：character_id, thought
  - 只用于关键性的内心转折，不要滥用
  - 每场景 1-3 个为佳

### 节奏控制
- DIALOGUE 和 ACTION 交替出现，避免连续 3 个以上同类型 beat
- 关键对话前安排 VISUAL_CUE（如 CLOSE_UP 角色表情）
- 情绪转折处用 PARENTHETICAL 标注表演细节

### source 标注
每个 beat 必须包含 source 对象：{"source_reference": "章节/段落", "adaptation_note": "改编理由"}

输出格式：JSON对象，包含 setting_id（从候选场景中选择）、beats 数组和 characters_present 数组。"""

SCENE_CONVERSION_PROMPT = """将以下小说段落转换为剧本格式。

## 候选场景（请从中选择最匹配的）
{candidate_settings}

## 在场角色
{characters_context}

## 场景上下文
上一场景概要：{previous_scene_summary}
本章情节位置：{plot_context}

## 小说原文
{novel_text}

请在输出JSON中包含 setting_id 字段（从候选场景中选择最匹配的场景ID），以及 beats 数组和 characters_present 数组。"""
