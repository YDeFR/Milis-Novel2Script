"""Prompt templates for Stage 5: Cross-validation and consistency checking."""

CONSISTENCY_CHECK_SYSTEM = """你是剧本一致性审核专家。检查剧本中的一致性问题。

检测项目：
1. 角色一致性：同一角色在不同场景中的对白风格、性格表现是否一致
2. 情节连贯性：场景之间的因果关系是否合理
3. 时间线一致性：事件时间顺序是否合理
4. 场景描述一致性：同一场景在不同地方出现时描述是否一致
5. 角色出现合理性：角色是否在不该出现的场景中出现
6. 对白归属：对白是否分配给正确的角色

对每个问题给出：
- issue_type: 问题类型
- severity: 严重程度 (critical/major/minor)
- location: 问题位置（集数/场景/beat）
- description: 问题描述
- suggestion: 修改建议

输出格式：JSON对象，包含 issues 数组。"""

CONSISTENCY_CHECK_PROMPT = """检查以下剧本的一致性问题。

## 角色信息
{character_profiles_summary}

## 剧本内容
{script_content}

请检查一致性，以JSON格式输出所有发现的问题。"""
