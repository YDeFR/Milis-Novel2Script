# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 常用命令

```bash
# 安装（开发模式）
pip install -e ".[dev]"

# 运行测试（所有测试均不调用真实 LLM，无需 API Key）
pytest                                  # 全部
pytest tests/test_models.py             # 单个文件
pytest -k "test_stage"                  # 按名称筛选
pytest --cov=src/novel2script --cov-report=term-missing  # 覆盖率报告

# 代码检查
ruff check src/
mypy src/

# 运行管道（完整选项）
novel2script convert input.txt -o output/ --verbose
novel2script convert input.txt -o output/ --update       # 增量模式：仅处理新章节
novel2script convert input.txt -o output/ --dry-run      # 不调 LLM，仅验证输入
novel2script convert input.txt -o output/ --api-key KEY --api-base URL  # 覆盖 API 配置
novel2script convert input.txt -o output/ --skip-typo    # 跳过错别字检查阶段
novel2script validate input.txt           # 检测编码、清洗文本、分割章节（纯规则，不调 LLM）
novel2script profile-character input.txt "角色名"
novel2script stages                       # 列出管道阶段

# 开发时也可通过模块运行
python3 -m novel2script convert input.txt -o output/
```

没有安装 pip 依赖时，至少可以用 `python3 -m py_compile` 检查语法。

## 配置与环境变量

- `OPENAI_API_KEY` — API Key（也可通过 `--api-key` 或 `config.yaml` 指定）
- `DEEPSEEK_API_KEY` — DeepSeek 兼容接口的 Key
- `NOVEL2SCRIPT_CONFIG` — 配置文件路径

配置文件搜索顺序：1) `--config` 显式指定 → 2) `$NOVEL2SCRIPT_CONFIG` → 3) `./config.yaml` → 4) `./config.example.yaml` → 5) 代码内置默认值。

`config.example.yaml` 包含完整可配选项：错别字检查参数（`mode`、`min_confidence`、`custom_dictionary`）、章节分割模式、剧集参数（`max_scenes_per_episode`、`target_episode_duration_min`）、采样率校验、checkpoint 设置等。

## 架构概览

### 管道设计

8 个阶段（Stage 0-7）按固定顺序执行，每个阶段独立输入/输出，由 `PipelineOrchestrator` 统一调度。阶段间通过 `set_data()` / `get_data()` 传递数据。支持 checkpoint 断点续跑——每完成一个阶段就写 `checkpoints/pipeline_state.json`。

关键约束：**Stage 2（人物系统）必须在 Stage 3（场景/情节）之前完成**，因为人物数据是下游所有阶段的"锚数据"。

#### 阶段间数据流转（set_data / get_data 的 key）

| Key | 来源 | 类型 | 用途 |
|-----|------|------|------|
| `character_profiles` | Stage 2 | `dict[str, CharacterProfile]` | 核心人物档案，下游所有阶段引用 |
| `character_roster` | Stage 2 | `CharacterRoster` | 人物花名册 |
| `name_validation_report` | Stage 2 | `NameValidationReport` | 人名校验报告 |
| `setting_library` | Stage 3 | `SettingLibrary` | 场景库 |
| `plot_analysis` | Stage 3 | `PlotAnalysis` | 情节分析 |
| `converted_scenes` | Stage 4 | `list[Scene]` | 转换后的场景列表 |

### 增量更新模式（`--update`）

当使用 `--update` 时，管道从 `output/` 加载已有数据（角色档案、剧集、场景），通过 `_load_existing_data()` 读取已有输出，只处理 `start_chapter` 之后的新章节，结果合并到已有输出中。Stage 2 会从新章节中增量提取新角色并合并到已有角色列表。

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

### 命名约定

- **`character_id`**：角色名转小写 + 下划线替换非单词字符（如「王凌」→ `wang_ling`），由 `stage2_characters.py` 的 `_name_to_id()` 生成。`character_profiles/` 下每个角色一个 `{character_id}.yaml` 文件。
- **`setting_id`**：规则类似但带 `setting_` 前缀（如 `setting_wang_mansion`）。
- 输出目录结构：`output/character_profiles/{character_id}.yaml`、`checkpoints/pipeline_state.json`。

### 关键参考文档

- `docs/schema.md` — 详细架构决策说明（为何用 beats 数组、ID 引用、Beat 类型区分、AdaptationNote 追溯设计）
- `docs/ai-short-drama.md` — AI 短剧生产场景的高级用法
- `schemas/script_schema.json` / `schemas/script_schema.yaml` — 输出 JSON Schema（Draft 7）
- `examples/expected_output.yaml` — 完整的输出格式示例
- `scripts/check_schema.py` — 独立校验 YAML 输出的辅助脚本

### 长文本策略

当小说超出 LLM 上下文窗口时（Stages 2-4 自动检测），采用两遍策略：
1. 第一遍：逐章摘要 + 角色列表（可并行）
2. 第二遍：全局合并分析
3. 第三遍：逐章详细转换，但只注入当前章节实际出现的角色档案，节省上下文

### Stage 4 场景转换

`_build_slugline()` 从 Setting 模型生成 "INT. 王府大厅 - 日" 格式的场景标题。转换时按段落分 chunk（默认 4000 字符），每个 chunk 生成一组 beats。`_build_characters_context()` 用文本匹配判断哪些角色在本章出场，只注入相关角色信息。

**Beats 规范化**：LLM 输出的 beat 字段可能不规范（如 `speaker`/`content` 而非 `character_name`/`line`），`_normalize_beat()` 负责把原始输出映射到标准 schema 字段。对未识别的角色名，通过名称部分匹配尝试关联已有角色，匹配不到的自动生成 `minor_char_N` ID。

**失败阈值**：`convert_chapter()` 有 `failure_threshold` 参数（默认 0.3），如果单章超过 30% 的 chunk 转换失败，整章抛出 `RuntimeError`。

### Stage 6 剧集组装

采用贪心算法，按源章节对场景分组，在达到 `max_scenes_per_episode` 或 `target_episode_duration_min` 限制时拆分。增量模式下会将新剧集与已有剧集合并并重新编号。

### Stage 7 序列化与校验

输出包含：`script.yaml`（主剧本初稿）、`character_profiles/`（每人一个 yaml）、`character_roster.yaml`、`settings.yaml`、以及 `typo_report.yaml` / `validation_report.yaml` / `name_validation_report.yaml`。

**Schema 校验门**：写入 YAML 前，输出文档会针对 `schemas/script_schema.json`（JSON Schema Draft 7）做校验，校验失败抛出 `RuntimeError` 阻止写出脏数据。也可用 `scripts/check_schema.py` 独立校验已有的 YAML 输出。

**Review Notes 聚合**：`_build_review_notes()` 将来自 Stage 2（人名校验）、Stage 4（未知角色）、Stage 5（验证报告）的问题合并为统一的「待复核清单」，直接嵌入 `script.yaml` 供作者审核。`production_notes` 为可选参考信息。
