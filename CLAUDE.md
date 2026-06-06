# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 常用命令

```bash
# 安装（开发模式）
pip install -e ".[dev]"

# 运行测试
pytest                          # 全部
pytest tests/test_models.py     # 单个文件
pytest -k "test_stage"          # 按名称筛选

# 代码检查
ruff check src/
mypy src/

# 运行管道
novel2script convert input.txt -o output/ --verbose
novel2script validate input.txt           # 离线验证（不调 LLM）
novel2script profile-character input.txt "角色名"
novel2script stages                       # 列出管道阶段
```

没有安装 pip 依赖时，至少可以用 `python3 -m py_compile` 检查语法。

## 架构概览

### 管道设计

8 个阶段（Stage 0-7）按固定顺序执行，每个阶段独立输入/输出，由 `PipelineOrchestrator` 统一调度。阶段间通过 `set_data()` / `get_data()` 传递数据。支持 checkpoint 断点续跑——每完成一个阶段就写 `checkpoints/pipeline_state.json`。

关键约束：**Stage 2（人物系统）必须在 Stage 3（场景/情节）之前完成**，因为人物数据是下游所有阶段的"锚数据"。

### 数据模型层 (`models/`)

全部用 Pydantic v2 定义，两个最重要的模型：

- **`CharacterProfile`**：一个主要角色一个文件，包含 physical / personality / speech / relationships / arc / casting_notes。`character_id` 是唯一标识符（姓名拼音），其他模型通过它引用角色。
- **Beat 类型**：`ACTION`（画面）、`DIALOGUE`（对白）、`VISUAL_CUE`（镜头提示）、`PARENTHETICAL`（表演指示）。每个 beat 可选挂 `AdaptationNote`（source_reference + adaptation_note）实现可追溯。

`Relationship` 模型用 `alias="with"` 绕开 Python 关键字（`with_` 字段），序列化时需要 `populate_by_name=True`。

### LLM 抽象层 (`llm/`)

`LLMProvider` 是抽象基类，`OpenAIProvider` 兼容 OpenAI / Anthropic / Ollama / vLLM。关键方法：
- `complete()` — 发 prompt，支持 `json_mode` 参数强制 JSON 输出
- `complete_json()` — `complete()` + JSON 解析，自动处理 markdown 包裹
- `count_tokens()` — 优先用 tiktoken，降级到启发式估算（中文 ~2 chars/token）

`TokenBucketRateLimiter` 是线程安全的令牌桶，同时限制请求频率和 token 消耗。

### 提示模板 (`prompts/`)

每个 AI 调用对应一个模块，每个模块导出 `*_SYSTEM`（系统提示）和 `*_PROMPT`（用户提示模板，用 `{variable}` 占位）。Stage 4 的 `scene_conversion.py` 包含核心转换规则——内心独白外部化、描述变画面、多视角改客观镜头、对白精简。

### 长文本策略

当小说超出 LLM 上下文窗口时（Stages 2-4 自动检测），采用两遍策略：
1. 第一遍：逐章摘要 + 角色列表（可并行）
2. 第二遍：全局合并分析
3. 第三遍：逐章详细转换，但只注入当前章节实际出现的角色档案，节省上下文

### Stage 4 场景转换

`_build_slugline()` 从 Setting 模型生成 "INT. 王府大厅 - 日" 格式的场景标题。转换时按段落分 chunk（默认 4000 字符），每个 chunk 生成一组 beats。`_build_characters_context()` 用文本匹配判断哪些角色在本章出场，只注入相关角色信息。

### Stage 7 序列化

输出包含：`script.yaml`（主剧本）、`character_profiles/`（每人一个 yaml）、`character_roster.yaml`、`settings.yaml`、以及 `typo_report.yaml` / `validation_report.yaml` / `name_validation_report.yaml`。`production_notes` 自动计算预算层级、可制作性评分（1-10）、VFX 复杂度。
