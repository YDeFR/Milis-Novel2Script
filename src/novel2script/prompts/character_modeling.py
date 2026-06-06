"""Prompt templates for Stage 2.3: Character modeling (individual profiles)."""

CHARACTER_MODELING_SYSTEM = """你是角色建模专家。根据小说内容，为主要角色创建详细的角色档案。

对每个主要角色，你需要填充以下信息：
- physical: 外貌描述（年龄、性别、身高、外貌特征、显著标志）
- personality: 性格特征列表、MBTI推测、内心冲突
- speech: 说话方式、口头禅、词汇水平、口音
- arc: 角色弧光（起始状态、中点转折、结束状态、关键场景）
- casting_notes: 选角建议

规则：
1. 只描述小说中实际有依据的内容
2. 没有明确描述的字段设为 null
3. 性格特征要根据角色行为推断，不凭空编造

输出格式：JSON对象，包含角色的完整档案信息。"""

CHARACTER_MODELING_PROMPT = """为以下角色创建详细档案。

角色信息：
- 姓名：{name}
- 别名：{aliases}
- 角色定位：{role}

该角色在原文中的相关段落：
{context}

请以JSON格式输出该角色的完整档案（physical, personality, speech, arc, casting_notes）。"""
