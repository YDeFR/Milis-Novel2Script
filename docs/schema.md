# Novel2Script YAML Schema 文档

## 设计原因

小说与剧本是两种截然不同的媒介：
- **小说**靠内心独白、描述性文字、多视角叙事
- **剧本**靠视觉/听觉呈现，"展示而非讲述"

Novel2Script 通过分阶段 AI 管道克服上下文窗口限制、长文本一致性问题和 AI 幻觉问题。

### 为什么用 YAML 而非 JSON？

1. **人类可读**：剧本需要编剧和导演阅读、编辑，YAML 更直观
2. **多行字符串**：对白、描述通常多行，YAML 天然支持
3. **注释支持**：YAML 允许添加注释，方便标注
4. **无括号噪音**：减少视觉干扰

### 为什么用 beats 数组而非纯文本？

- 保持对话与动作描述的穿插顺序
- 每个 beat 可独立标注 source_reference 和 adaptation_note
- 支持结构化标签（类型、角色引用、表演指示）
- 方便做一致性检查和统计分析

### 为什么 character_id/setting_id 做引用？

- 避免同名歧义（小说中可能有重名角色）
- 支持跨场景交叉引用
- 修改角色信息时不需要修改每个引用
- 支持角色独立建模文件

---

## 顶层结构

```yaml
metadata:      # 元数据
character_roster:  # 角色花名册索引
settings:      # 场景库
episodes:      # 剧集列表
production_notes:  # 制作评估
```

---

## metadata

```yaml
metadata:
  title: "剑破苍穹"
  author: "作者名"
  conversion_date: "2026-06-06"
  tool_version: "0.1.0"
  source_file: "input/jian_po_cang_qiong.txt"
  adaptation_notes:
    - "删减了支线角色张三的戏份"
    - "合并了第5章和第6章的场景"
    - "将内心独白转换为动作暗示"
```

---

## character_roster

```yaml
character_roster:
  characters:
    wang_ling:
      name: 王凌
      role: PROTAGONIST
      profile_file: character_profiles/wang_ling.yaml
      importance: 5
    zhang_wei:
      name: 张伟
      role: ANTAGONIST
      profile_file: character_profiles/zhang_wei.yaml
      importance: 4

  minor_characters:
    - name: 路人甲
      appears_in: [1, 5]
      notes: 街边小贩，提供关键信息
```

---

## character_profiles/{character_id}.yaml

每个主要角色一个独立文件。详细字段说明：

### 基本信息

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| character_id | string | 是 | 唯一标识符，如 `wang_ling` |
| name | string | 是 | 角色主名 |
| aliases | list[string] | 否 | 别名、昵称、尊称 |
| role | string | 是 | PROTAGONIST/ANTAGONIST/MAJOR_SUPPORTING/SUPPORTING/MINOR |
| archetype | string | 否 | 角色原型，如"复仇型主角" |
| importance | int (1-5) | 是 | 重要程度评分 |

### physical (外貌)

| 字段 | 类型 | 说明 |
|------|------|------|
| age_estimate | string/null | 年龄范围，如 "25-28" |
| gender | string/null | 性别 |
| height | string/null | 身高描述 |
| appearance | string/null | 外貌文字描述 |
| distinguishing_features | list[string] | 显著特征，如伤疤、胎记 |

### personality (性格)

| 字段 | 类型 | 说明 |
|------|------|------|
| traits | list[string] | 性格标签，如 ["果断", "隐忍"] |
| mbti_guess | string/null | 推测的 MBTI 类型 |
| inner_conflict | string/null | 核心内心冲突 |

### speech (说话方式)

| 字段 | 类型 | 说明 |
|------|------|------|
| pattern | string/null | 说话方式描述 |
| catchphrases | list[string] | 口头禅 |
| vocabulary_level | string/null | 词汇水平：低/中/中高/高 |
| accent_dialect | string/null | 口音/方言 |

### relationships (关系)

| 字段 | 类型 | 说明 |
|------|------|------|
| with | string | 关系对象的 character_id |
| type | string | 关系类型说明 |
| dynamic | string/null | 关系动态描述 |
| first_interaction_chapter | int/null | 首次互动章节 |

### arc (角色弧光)

| 字段 | 类型 | 说明 |
|------|------|------|
| start_state | string/null | 初始状态 |
| midpoint | string/null | 中点转折 |
| end_state | string/null | 结束状态 |
| key_scenes | list[string] | 关键场景标识 |

### casting_notes

选角/导演备注，多行文本，描述对演员的要求。

---

## settings

```yaml
settings:
  wang_mansion:
    setting_id: wang_mansion
    name: 王府大厅
    type: INT
    location: 京城
    time_period: 古代
    description: |
      宽敞的大厅，正中是一张紫檀木太师椅。
      两侧排列着八张客座。墙上挂着山水画。
    mood: 庄重威严
    chapters_used: [1, 3, 7, 12]
```

---

## episodes

```yaml
episodes:
  - episode_number: 1
    title: "归来"
    logline: "王凌回到京城，发现家族已灭"
    estimated_duration_sec: 1200
    scenes:
      - scene_id: ch1_sc1
        scene_number: 1
        setting_id: wang_mansion
        setting_name: 王府大厅
        heading: "INT. 王府大厅 - 日"
        characters_present: [wang_ling, zhang_wei]
        estimated_duration_sec: 180
        source_chapter: 1
        beats:
          - type: ACTION
            description: |
              王府大厅内，烛光摇曳。
              王凌推门而入，左手伤疤在月光下隐约可见。
            source:
              source_reference: "第1章 第3段"
              adaptation_note: "将叙述者的环境描述转换为摄像机视角的画面"

          - type: DIALOGUE
            character_id: wang_ling
            character_name: 王凌
            line: "张大人，好久不见。"
            source:
              source_reference: "第1章 第5段"
              adaptation_note: "原文对话直接转换，语气保持简洁有力"

          - type: VISUAL_CUE
            cue_type: CLOSE_UP
            description: "王凌左手伤疤特写"
            source:
              source_reference: "第1章 第4段"
              adaptation_note: "突出关键视觉特征，暗示过去"

          - type: PARENTHETICAL
            character_id: zhang_wei
            direction: "强作镇定，手指微微颤抖"
            source:
              source_reference: "第1章 第7段"
              adaptation_note: "将叙述者视角'张伟心中一惊'外部化为表演指示"
```

### Beat 类型详解

1. **ACTION** — 画面描述，摄影机看到的内容
   - `description`: 可拍摄的画面描述，3-5 句
   - 内心独白不允许直接出现在 ACTION 中

2. **DIALOGUE** — 角色对白
   - `character_id`: 角色引用
   - `character_name`: 显示名
   - `line`: 对白内容
   - `parenthetical`: 内联表演指示（可选）

3. **VISUAL_CUE** — 视觉提示/摄影机方向
   - `cue_type`: CLOSE_UP / WIDE / POV / INSERT / SLOW_MOTION
   - `description`: 提示含义

4. **PARENTHETICAL** — 表演指示（在角色名下）
   - `character_id`: 角色引用
   - `direction`: 表演说明

---

## production_notes (制作评估)

```yaml
production_notes:
  estimated_total_duration_min: 90
  estimated_budget_tier: medium
  actor_count: 12
  location_count: 6
  vfx_complexity: low
  producibility_score: 7
  notes:
    - "Total estimated duration: 90 minutes"
    - "Actors needed: 12"
    - "Locations: 6"
    - "Episodes: 6 (35 scenes)"
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| estimated_total_duration_min | int | 预估总时长（分钟） |
| estimated_budget_tier | string | 预算层级：low/medium/high |
| actor_count | int | 需要不同演员数 |
| location_count | int | 需要不同场景数 |
| vfx_complexity | string | VFX 复杂度：none/low/medium/high |
| producibility_score | int (1-10) | 综合可制作性评分 |
| notes | list[string] | 制作建议 |

---

## 辅助文件

### typo_report.yaml
自动错字检测报告，包含原文→修正→置信度→人工审核标记。

### validation_report.yaml
交叉验证报告，包含角色一致性、情节连贯性、时间线检查结果。

### name_validation_report.yaml
人名校验报告，包含同名异人、异名同人、拼写错误的检测结果。
