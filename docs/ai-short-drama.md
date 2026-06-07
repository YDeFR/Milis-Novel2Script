# AI 短剧生产指南

> **注意**：本文档描述可选的 AI 短剧制作流程，**不是** Novel2Script 的主要使用场景。
> Novel2Script 的核心定位是面向小说作者的 AI 辅助剧本初稿工具。
> 如果你是小说的作者，请先阅读 [README](../README.md) 和 [Schema 文档](schema.md)。

## 从剧本到拍摄

Novel2Script 的输出可以作为 AI 短剧生产流水线的输入。本文档说明
如何将生成的 YAML 剧本初稿用于 AI 短剧制作。

---

## 输出物用途

### 1. 剧本 (script.yaml)

编剧/导演可以用 YAML 剧本：
- **阅读评价**：YAML 格式比传统剧本格式更适合程序化处理
- **分镜生成**：每个 ACTION beat 可以作为 AI 图像生成的 prompt
- **配音录制**：每个 DIALOGUE beat 包含角色引用，可以匹配角色语音模型
- **字幕生成**：对话行可以直接提取为字幕文件

### 2. 角色档案 (character_profiles/*.yaml)

角色档案用于：
- **选角指导**：casting_notes 提供选角方向
- **AI 角色一致性**：将角色档案注入 AI 视频生成，保持角色视觉一致
- **配音指导**：speech.pattern 提供配音风格参考
- **服装/化妆**：physical.appearance 提供造型方向

### 3. 制作评估 (production_notes)

production_notes 直接服务于立项决策：
- **预算判断**：estimated_budget_tier + actor_count + location_count
- **可制作性**：producibility_score 综合评分
- **VFX 评估**：vfx_complexity 判断是否需要特效团队

---

## AI 短剧生产流水线

```
[script.yaml]
    |
    ├─→ [分镜脚本生成] → AI 图像生成 (Midjourney/Stable Diffusion)
    │                    每个 ACTION beat → 静态画面
    │
    ├─→ [角色视觉锚定] → AI 角色一致性 (IP-Adapter/LoRA)
    │                    角色档案 → 一致的角色外观
    │
    ├─→ [对白配音] → TTS 引擎 (GPT-SoVITS/Bark)
    │                speech.pattern → 角色声线
    │
    ├─→ [视频合成] → AI 视频生成 (Runway/Sora/Kling)
    │                ACTION beats → 动态画面
    │
    └─→ [后期剪辑] → 传统剪辑工具
                     配音 + 画面 + 字幕 → 成片
```

---

## 生产考虑

### budget_tier 判定标准

| Tier | 演员数 | 场景数 | 剧集数 | 单集预算范围 |
|------|--------|--------|--------|------------|
| low | ≤5 | ≤3 | ≤5 | ¥500-2000 |
| medium | ≤15 | ≤8 | ≤12 | ¥2000-10000 |
| high | >15 | >8 | >12 | ¥10000+ |

### producibility_score 解读

- **8-10**: 极易制作，适合快速试水
- **5-7**: 正常制作，需要基本团队
- **2-4**: 有一定挑战，建议有经验团队
- **1**: 非常复杂，需要专业制作能力

### VFX 复杂度影响

| 级别 | 说明 | 对预算的影响 |
|------|------|------------|
| none | 无需特效 | 无影响 |
| low | 简单转场/字幕特效 | 轻微 |
| medium | 抠像合成/简单CG | 显著 |
| high | 大量CG/动作特效 | 2-5x |

---

## 最佳实践

1. **先评估后制作**：先看 producibility_score 和 budget_tier，
   确认项目在预算范围内再进入制作

2. **角色先行**：在视频生成前，先基于 character_profiles 生成
   角色概念图，确保视觉方向统一

3. **场景库复用**：settings.yaml 中的场景描述可以直接作为
   背景生成的 prompt，保持场景一致性

4. **逐集迭代**：先制作第一集，验证流水线后再批量生产

5. **人工审核**：AI 生成的剧本在拍摄前应经过人工审核，
   重点关注角色台词是否符合性格、情节是否有断层
