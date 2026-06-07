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

### 为什么区分 ACTION / DIALOGUE / VISUAL_CUE / PARENTHETICAL？

这四种 beat 类型分别对应剧本的四个基本维度：

1. **ACTION**（画面）— "摄影机看到什么"。小说描述转换为可直接拍摄的视觉画面。
2. **DIALOGUE**（对白）— "角色说什么"。精炼后的人物对话，保留角色说话风格。
3. **VISUAL_CUE**（镜头提示）— "怎么拍"。特写、全景、POV 等镜头方向，帮助导演和摄影师理
   解视觉意图。
4. **PARENTHETICAL**（表演指示）— "怎么演"。语气、停顿、微表情等表演细节，帮助演员把握
   情感节奏。
5. **INNER_MONOLOGUE**（内心独白）— "角色在想什么"。保留关键心理转折时刻（重大决定、
   价值观动摇、发现真相），让作者自己决定如何处理。

把它们分开而不是混在一个纯文本里，是因为：
- 每种类型有独立的结构化字段（如 DIALOGUE 需要 character_id + character_name + line）
- 方便交叉验证（如检查同一角色 ID 的台词是否风格一致）
- 方便后续工具链处理（如提取所有 DIALOGUE 给配音演员、提取所有 VISUAL_CUE 给摄影师）

### 为什么每个 beat 标注 source_reference 和 adaptation_note？

- **source_reference**：指向原始小说的章节/段落，让作者可以快速回到原文对照
- **adaptation_note**：解释 AI 为什么做了这个改编决定（如"将内心独白改为动作暗示"）

这两个字段是 Novel2Script 区别于"黑箱 AI 输出"的关键设计。作者可以：
- 相信标注了 source 的 beat
- 怀疑没有明确原文支撑的推断
- 直接定位到原文段落，做自己的判断和修改

---

## 顶层结构

```yaml
metadata:         # 元数据
character_roster: # 角色花名册索引
settings:         # 场景库
episodes:         # 剧集列表
review_notes:     # 需要作者复核的条目
production_notes: # 可选参考信息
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

5. **INNER_MONOLOGUE** — 内心独白，保留关键心理转折
   - `character_id`: 角色引用
   - `thought`: 内心独白/思考内容

   **用途**：保留关键内心转折时刻——重大决定、价值观动摇、发现真相。不是所有内心独白都该
   外部化。关键心理时刻如果强行转换为动作或对白会丢失信息，保留 INNER_MONOLOGUE 让作者
   自己决定如何处理。

   **使用约束**：每场景 1-3 个，不滥用。仅用于真正关键的心理时刻，非关键内心活动仍应外部化
   为 ACTION / DIALOGUE / PARENTHETICAL。

---

## review_notes（复核清单）

每一份 AI 生成的剧本初稿都包含 `review_notes` 条目——这是 AI 主动标出的"我不确定"的地方。
作者应该逐条审核，确认或修改后再进入下一步。

```yaml
review_notes:
  - severity: critical
    category: character_uncertainty
    description: "场景 ch3_sc1 中的'老者'无法匹配到已知角色档案"
    suggestion: "请确认该角色身份。若为主要角色，请在 character_profiles/ 中补充档案"
    location: "ch3_sc1"
  - severity: major
    category: ai_inference
    description: "角色'王凌'的内心独白被外部化为动作，可能改变了原意"
    suggestion: "请确认改编后的画面描述是否忠于原著的表达意图"
    location: "ch1_sc2 beat 3"
  - severity: minor
    category: missing_info
    description: "场景'后院'缺少详细描述"
    suggestion: "可在 settings.yaml 中补充场景描述，帮助 AI 生成更准确的画面"
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| severity | string | 严重程度：critical（必须改）/ major（建议改）/ minor（可选） |
| category | string | 类别：character_uncertainty / setting_uncertainty / ai_inference / missing_info |
| description | string | 具体问题描述 |
| suggestion | string | 建议的修改方向 |
| location | string/null | 相关场景或 beat 的位置引用 |

### severity 解读

- **critical**：可能影响后续所有场景的理解（如主角身份不确定），必须立即确认
- **major**：需要关注和修改，但不影响整体结构
- **minor**：锦上添花的改进建议，可以后续再处理

### category 解读

- **character_uncertainty**：角色身份、名称或档案不确定
- **setting_uncertainty**：场景地点、时间或描述不确定
- **ai_inference**：AI 做了推断性改编，原作者应确认是否忠于原意
- **missing_info**：缺少关键信息，补充后能获得更好的转换质量

---

## production_notes（可选参考）

```yaml
production_notes:
  estimated_total_duration_min: 90
  actor_count: 12
  location_count: 6
  notes:
    - "Total estimated duration: 90 minutes"
    - "Actors needed: 12"
    - "Locations: 6"
    - "Episodes: 6 (35 scenes)"
```

`production_notes` 提供的是可选的规模参考信息，不构成制作建议。
如果你的目标是将剧本用于实际拍摄，请自行评估预算和资源需求。

---

## 辅助文件

### typo_report.yaml
自动错字检测报告，包含原文→修正→置信度→人工审核标记。

### validation_report.yaml
交叉验证报告，包含角色一致性、情节连贯性、时间线检查结果。

### name_validation_report.yaml
人名校验报告，包含同名异人、异名同人、拼写错误的检测结果。
