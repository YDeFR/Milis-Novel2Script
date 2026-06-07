# Novel2Script

AI 驱动的剧本初稿工具，面向小说作者。将中文小说（3 章以上）自动转换为可编辑的 YAML 剧本初稿，
让你快速获得一个可以继续打磨的剧本框架。

## 核心功能

- **自动文本清洗**：编码检测、格式清理、错别字检测修正
- **人物智能提取**：全本人物提取 → 人名校验 → 独立角色建模
- **场景与情节分析**：场景库提取、情节线识别、节奏分析
- **逐章剧本转换**：小说段落 → 剧本 beats（ACTION/DIALOGUE/VISUAL_CUE/PARENTHETICAL）
- **交叉验证**：启发式 + AI 一致性检查
- **复核清单**：AI 自动标记不确定的角色、场景和推断内容，帮助作者快速定位需要修改的地方

## 安装

```bash
# 从源码安装
cd Novel2Script
pip install -e .

# 或安装开发依赖
pip install -e ".[dev]"
```

## 快速开始

```bash
# 基本用法
novel2script convert my_novel.txt -o output/

# 指定模型
novel2script convert my_novel.txt --model gpt-4o

# 使用自定义 API 端点
novel2script convert my_novel.txt --api-base http://localhost:11434/v1

# 跳过错字检测
novel2script convert my_novel.txt --skip-typo

# 断点续跑
novel2script convert my_novel.txt --resume

# 验证文件（不调用 LLM）
novel2script validate my_novel.txt

# 单角色分析
novel2script profile-character my_novel.txt "王凌"

# 查看管道阶段
novel2script stages
```

## 配置

复制 `config.example.yaml` 为 `config.yaml` 并根据需要修改：

```yaml
llm:
  provider: openai
  model: gpt-4o
  api_key: ${OPENAI_API_KEY}
  temperature: 0.3
```

## 管道架构

```
[小说输入]
    |
    v
[Stage 0: 文本预处理 & 错字校验]
    |
    v
[Stage 1: 章节分割 & 结构识别]
    |
    v
[Stage 2: 全本人物提取 & 人名逻辑校验]
    |
    v
[Stage 3: 场景/地点提取 & 情节分析]
    |
    v
[Stage 4: 逐章场景转换 (AI, 可并行)]
    |
    v
[Stage 5: 交叉验证] → [Stage 6: 剧集组装] → [Stage 7: YAML 序列化输出]
```

## 输出结构

```
output/
├── script.yaml                    # 完整剧本
├── character_roster.yaml          # 角色花名册索引
├── settings.yaml                  # 场景库
├── character_profiles/            # 独立角色档案
│   ├── wang_ling.yaml
│   ├── zhang_wei.yaml
│   └── ...
├── typo_report.yaml               # 错字修正报告
├── validation_report.yaml         # 交叉验证报告
└── name_validation_report.yaml    # 人名校验报告
```

## 核心设计原则

1. **先校验，后处理**：错字校验是第一道关卡，脏数据不进管道
2. **人物优先，独立建模**：人物提取在场景/情节分析之前完成，每个人物独立建模
3. **管道可插拔**：每个 Stage 独立输入/输出，可单独运行、测试、替换
4. **可追溯**：每个 beat 标注 source_reference 和 adaptation_note

## 文档

- [YAML Schema 文档](docs/schema.md) — 输出格式详细说明与设计原理
- [AI 短剧生产指南](docs/ai-short-drama.md) — 可选的高级用法：将剧本初稿用于 AI 短剧制作

## 演示视频

【Novel2Script】 https://www.bilibili.com/video/BV1nGEb6YEAr/?share_source=copy_web&vd_source=4257a3df884f875da673bfa3e549f7e3

## 许可证

MIT
