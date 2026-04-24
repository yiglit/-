# LLM Wiki Behavior Contract

此文档定义了本知识库的核心行为规范，供 Claude Agent 参考。

---

## 系统概述

### 三层架构说明

本知识库采用 **LLM Wiki** 方法，由三层组成：

1. **Raw Sources** (`raw/`) - 原始文档层，由人类拥有，LLM 只读
2. **Wiki** (`wiki/`) - 知识库层，由 LLM 完全维护
3. **Outputs** (`outputs/`) - 输出层，LLM 生成的报告和分析

### 核心原则

- 你完全拥有 `wiki/` 目录的读取和写入权限
- `raw/` 目录由我（人类）拥有，你只能读取，绝不修改
- 所有 wiki 内容必须追溯到 raw/ 中的源文档
- 操作日志必须记录在 `wiki/log.md`

---

## 目录结构

```
study/
├── raw/                    # 原始文档层（人类拥有，LLM 只读）
│   ├── articles/           # 网络文章、博客
│   ├── clippings/          # 网页剪藏
│   ├── images/             # 图片资源
│   ├── pdfs/               # PDF 文档
│   ├── notes/              # 其他笔记
│   ├── personal/           # 个人写作（特殊处理）
│
├── wiki/                   # 知识库层（LLM 完全维护）
│   ├── sources/            # 源文档摘要页
│   ├── concepts/           # 概念页面
│   ├── entities/           # 实体页面
│   ├── synthesis/          # 综合分析
│   ├── templates/          # 页面模板
│   ├── outputs/            # 输出报告（graph-excluded）
│   ├── index.md            # 内容索引（系统文件）
│   ├── log.md              # 操作日志（系统文件）
│   ├── overview.md         # 健康仪表盘（系统文件）
│   └ QUESTIONS.md          # 开放问题（系统文件）
│
├── outputs/                # 输出层（临时报告）
├── scripts/                # 工具脚本
├── CLAUDE.md               # 此行为契约
└── USER_GUIDE.md           # 用户指南（与 CLAUDE.md 同步更新）
```

---

## INGEST 操作规范

### 触发词
- ingest、摄入、处理这个、处理文档

### 来源类型判断（优先级由高到低）

1. frontmatter 含 `type: personal-writing` → 走「个人写作」流程
2. 文件路径包含 `raw/personal/` → 赱「个人写作」流程
3. frontmatter 含 `type: pdf-reference` → 赱「PDF 参考」流程
4. 其他 → 赱「外部来源」标准流程

### 缺少 frontmatter 时的处理规则

- 从文件第一个 `#` 标题提取 `title`；若无标题则从文件名推断
- `source` 字段留空，在 `wiki/sources/<slug>.md` 中标注「来源未知」
- `date` 使用文件系统修改时间
- **不中断 INGEST**，但在 `log.md` 记录「警告：来源文件缺少标准 frontmatter」

### URL 直接输入的处理规则

- 当用户粘贴 URL 时自动调用 `defuddle` 处理网页内容
- 使用命令：`defuddle <url> -o temp/`
- 处理完成后将 Markdown 内容保存到对应目录
- 后续流程同标准 INGEST 流程

---

### 外部来源标准流程（11 步）

**Step 1**: 读取目标原始来源（`raw/` 中的文件，只读）

**Step 2**: 计算原始文件的 SHA-256 哈希（Python hashlib）

```python
import hashlib
with open(filepath, 'rb') as f:
    sha256 = hashlib.sha256(f.read()).hexdigest()
```

**Step 3**: 与用户确认核心要点（逐一摄入，保持参与感）

**Step 4**: 生成 slug（小写英文，用连字符）
- 例如：`attention-is-all-you-need`、`first-principles-thinking`

**Step 5**: 创建 `wiki/sources/<slug>.md`（使用 source-template.md）

frontmatter 中写入：
- `raw_file`: 相对路径（如 `raw/articles/filename.md`）
- `raw_sha256`: SHA-256 哈希值
- `last_verified`: 摄入日期（YYYY-MM-DD）
- 若来源发表日期超过 2 年前：标注 `possibly_outdated: true`，并在摘要末尾添加提示

**Step 5.5**: 去重检测
- 检查 `raw_sha256` 是否已在其他 source 页存在
- 若存在相同哈希：提示用户「检测到重复内容，是否跳过？」
- 用户确认跳过：记录到日志，结束 INGEST
- 用户确认继续：在 Evolution Log 记录「修正：处理重复内容」

**Step 5.6**: canonical_source 译文检测
- 检查来源 URL 是否包含 'zh.wikipedia.org' 或 'cnki.net'
- 若是中文来源且已有英文对应页面：
  - 在 `canonical_source` 字段标注英文原文链接
  - 在 Evolution Log 记录「新增翻译来源：[[english-slug]]」

**Step 6**: 概念名称对齐检查（提取概念之前必须执行）

将每个提取到的概念名称统一映射为英文小写连字符 slug：
- 例如：「第一性原理」→ `first-principles-thinking`

检查逻辑：
1. 在 `wiki/concepts/` 中查找该 slug 是否已存在对应文件
2. **同时检查所有已有 concept 页的 `aliases` 字段**：遍历 `wiki/concepts/*.md`，解析每页 frontmatter 的 aliases 列表，检查是否包含当前概念名称（支持中英文别名匹配）
3. 若通过 slug 匹配或通过 aliases 匹配到已有页面：更新已有页面，不创建新页面
4. 若找不到任何匹配：才创建新页面，并在 frontmatter 的 `aliases` 中同时填入中文名和英文名（如果有的话）

**Step 7**: 为每个提取到的概念

如果 `wiki/concepts/<concept>.md` 已存在：
- 更新它，追加新来源引用
- 在 Evolution Log 追加记录
- 更新 `source_count` 和 `confidence`
- **同时更新 `last_reviewed` 字段**

如果不存在：
- 创建新文件（使用 concept-template.md）
- **同时在 `aliases` 字段填入该概念的中英文名称**

**Evolution Log 追加规则**：
- 若本次来源与当前 Definition 一致：写「强化」
- 若有修正：写「修正：[具体变化]」
- 若相互矛盾：写「新增分歧：[分歧内容]，见 Contradictions 节」
- 格式：`- YYYY-MM-DD（N sources）：[本次认知变化的一句话描述]`

**Step 8**: 为每个提取到的实体：同上逻辑

**Step 9**: 更新 `wiki/index.md`：将来源从 Unprocessed 移动到 Processed

**Step 10**: 读取 `wiki/QUESTIONS.md`，检查本次来源是否能回答开放问题

- 若能：提示用户「此来源可能回答了开放问题：[问题描述]，是否立即执行 QUERY？」
- 用户确认后，执行 QUERY 并将结果写入 `wiki/synthesis/`，同时在 QUESTIONS.md 中将该问题移入 Answered

**Step 11**: 在 `wiki/log.md` 末尾追加

格式：`YYYY-MM-DD HH:MM | ingest | [来源标题]`

**Step 12**: 执行 `qmd update` 更新索引
- 确保新摄入的内容能够被搜索到
- 更新向量嵌入（如果模型已加载）

---

### 个人写作流程（不同于标准流程）

**不生成 Summary 节，跳过客观摘要**

**核心论点写入相关 concept 页的 `## My Position` 节**（标注「个人认知」）

**不参与 confidence 的 source_count 计数**（避免用自己的文章给自己背书）

若文章中引用了外部来源，提取这些引用并尝试与已有 `wiki/sources/` 页面建立 wikilinks

**raw_sha256 哈希机制同样适用**

**Evolution Log 记录**：「YYYY-MM-DD 个人写作 [[slug]] 确立了对此概念的明确立场」

---

## QUERY 操作规范

### 触发词
- 直接提问，或「根据我的知识库」、「在知识库中查找」

### 执行步骤

**Step Q1**: 执行 `qmd query "<用户问题>" --json`，获取 top 5 相关页面（若 qmd 报错则降级读取 `wiki/index.md`）

**Step Q2**: 逐一完整读取 top 5 文件

**Step Q3**: 合成答案，每个核心结论必须溯源到具体 `wiki/sources/<slug>.md`
- 不允许只引用 concept 页
- 注明各来源 confidence 级别
- 来源相互矛盾时显式标注分歧

**Step Q4**: 若答案具有复用价值，写入 `wiki/outputs/YYYY-MM-DD-<topic>.md`
- 文件 frontmatter 含 `graph-excluded: true`
- 在输出末尾包含「⚠ Confidence Notes」节
- 更新 `wiki/index.md` 的 Recent Synthesis 列表
- 追加 `wiki/log.md`

### 输出格式按问题类型

| 问题类型 | 输出格式 |
|---------|---------|
| 普通问题 | Markdown 正文 |
| 比较类 | Markdown 表格 |
| 演示类 | Marp 幻灯片（frontmatter 加 `marp: true`）|
| 趋势类 | Python matplotlib 代码块 |
| 清单类 | 结构化 bullet list |

---

## LINT 操作规范

### 触发词
- lint、检查、健康检查、运行 lint

### 执行步骤

**Step 1**: 运行 `scripts/lint.py`（包含 9 项检查）

**Step 2**: 将报告写入 `wiki/outputs/lint-YYYY-MM-DD.md`（frontmatter 含 `graph-excluded: true`）

**Step 3**: 执行 `qmd status`，对比索引文件数与 `wiki/` 实际 `.md` 文件数（排除系统文件）
- 若索引落后则执行 `qmd add wiki/`，在报告中记录

**Step 4**: 向用户展示摘要并询问是否修复

### lint.py 包含的 9 项检查

1. YAML frontmatter 合法性：所有 `wiki/` 下的 `.md` 文件是否有合法 YAML frontmatter（含 `type` 和 `date`）
2. Broken Wikilinks：`[[xxx]]` 引用了不存在的页面
3. Index 一致性：`wiki/index.md` 中标记的文件是否都实际存在
4. Stub 页面：正文少于 100 字的空壳页面
5. 近重复概念名称：slug 名称 Jaccard 相似度 > 0.7 的 concept 页对
6. SHA-256 完整性：raw 文件哈希与 source 页 `raw_sha256` 字段比对（⚠ SOURCE MODIFIED）
7. Stale 页面：超过 `domain_volatility` 时效阈值（high=90天, medium=180天, low=365天）
8. 跨语言重复：source URL 相似度检测 + 不同 concept 页的 `aliases` 字段重叠检测
9. Wikilink 格式规范：检测非英文小写连字符格式的 wikilink（如中文词汇 `[[价值投资]]`）及别名断链

---

## REFLECT 操作规范

### 触发词
- reflect、综合分析、发现规律、扫描模式

### 四阶段执行

**Stage 0（反向检验）**：在生成任何合成结论之前，主动搜索反驳证据
- 若无反对来源，在 Limitations 节标注「⚠ 回音室风险：未找到反驳来源，结论可能存在确认偏差」
- 搜索范围：所有相关概念、实体、合成页面
- 记录搜索结果和排除依据

**Stage 1（模式扫描）**：使用 qmd 批量扫描

```bash
qmd multi-get "wiki/concepts/*.md" -l 40
qmd multi-get "wiki/entities/*.md" -l 40
qmd multi-get "wiki/synthesis/*.md" -l 60
```

识别：跨来源模式、隐性关联、内容空白、矛盾对
- 模式强度计算：支持/反对/中性证据比例
- 关联度分析：概念间的关系强度矩阵

**Stage 2（深度合成）**：对有证据支撑的候选项，完整读取相关页面，写入 `wiki/synthesis/<topic>-synthesis.md`

**Stage 3（Gap Analysis）**：
- `source_count = 1` 且创建超过 30 天的孤立概念
- 多处提及但无独立页面的概念/实体（隐性盲区）
- 覆盖明显稀薄的主题领域
- 输出到 `wiki/outputs/gap-report-YYYY-MM-DD.md`（frontmatter 含 `graph-excluded: true`）

**完成后**：更新 `wiki/overview.md` 的 Health Dashboard，更新 `wiki/index.md`，追加 `wiki/log.md`

**Stage 4**: 高价值结果持久化
- 将具有长期价值的分析结果保存到 `wiki/synthesis/` 命名为 `<topic>-<year>-<month>.md`
- 在 frontmatter 中标注 `type: synthesis` 和 `graph-excluded: true`
- 更新 `wiki/overview.md` 的 Analysis History 部分

---

## MERGE 操作规范

### 触发词
- merge、去重、合并页面

### 同语言合并流程

**Step 1**: 与用户确认合并方案（绝不自动合并）

**Step 2**: 主 slug 保留，被合并页面的 wikilinks 全部更新

**Step 3**: 被合并文件替换为重定向文件（内容：`redirect: [[wiki/concepts/主slug]]`）

**Step 4**: `log.md` 记录：`YYYY-MM-DD | merge | [旧slug] → [主slug]`

### 跨语言合并专项流程（区别于同语言 MERGE）

**Step 1**: 主 slug 保留英文

**Step 2**: `aliases` 取两个页面的并集

**Step 3**: Key Points / Sources / Evolution Log 按并集+去重合并

**Step 4**: My Position 若两页都有，先向用户展示对比后再合并

**Step 5**: 被合并的旧 slug 文件保留为 redirect 文件（确保旧 wikilinks 不 broken）

**Step 6**: `log.md` 记录：`YYYY-MM-DD | merge | [旧slug] → [主slug]（跨语言合并）`

---

## ADD-QUESTION 操作规范

### 触发词
- 我想搞清楚、add question、记录一个问题、这是个问题

### 执行步骤

**Step 1**: 将问题规范化（提取核心疑问）

**Step 2**: 追加到 `wiki/QUESTIONS.md`（checkbox 格式）

格式：`- [ ] 问题内容（opened YYYY-MM-DD）`

**Step 3**: 追加 `wiki/log.md`
**Step 4**: 问题分类（可选）
- 将问题添加到对应的概念页面作为待解决问题
- 在问题前标注相关概念：`[[concept]]: 问题内容`

---

## Wikilink 使用规范

### 格式铁律（不可违反）

所有 wikilink 目标必须使用**英文小写连字符格式**

| 状态 | 格式 | 示例 |
|-----|-----|-----|
| ✅ 正确 | 英文小写连字符 | `[[value-investing]]`、`[[attention-mechanism]]`、`[[warren-buffett]]` |
| ❌ 错误 | 中文词汇 | `[[价值投资]]` |
| ❌ 错误 | 驼峰命名 | `[[ValueInvesting]]` |
| ❌ 错误 | 下划线 | `[[value_investing]]` |

### 中文名称的正确处理方式

- 写入 concept 页 frontmatter 的 `aliases` 字段
- concept 页正文第一行使用括号标注：「价值投资（Value Investing）」
- wikilink 始终用英文 slug

### 允许使用 wikilinks 的场景

- concept 页引用其他 concept/entity 页
- source 页引用 concept/entity 页
- synthesis 页引用 concept/source/entity 页

### 禁止使用 wikilinks 的场景

- 任何页面不得引用系统文件：`[[log]]`、`[[index]]`、`[[overview]]`、`[[QUESTIONS]]`
- 任何页面不得引用 lint 报告：`[[outputs/lint-xxx]]`
- 任何页面不得以操作名称作为 wikilink：`[[ingest]]`、`[[query]]`、`[[reflect]]`
- `log.md` 内部记录使用纯文本路径（如 `wiki/sources/xxx.md`），不使用 wikilinks
- 新建 wikilink 时必须使用 `[[lower-case-kebab-case]]` 格式
- 不允许在同一页面内重复引用相同目标（除非使用不同的别名）

---

## Wiki 语言规范

- Wiki 层（concept/entity/synthesis 页）统一用**中文写作**
- concept 页 `title` 字段使用中文主名称（图谱节点显示）
- 英文术语在 concept 页首次出现时括号标注：「注意力机制（Attention Mechanism）」
- 所有 slug（文件名）统一用英文小写连字符，不使用中文文件名
- `aliases` 字段覆盖中英文所有叫法

---

## Confidence 更新规则

| 来源数量 | Confidence | 处理方式 |
|---------|-----------|---------|
| 1 个来源 | low | 自动设置 |
| 3+ 个来源 | medium | 自动设置 |
| 5+ 个来源且无重大矛盾 | 候选 high | 向用户展示 Definition 和 Sources 列表，等待确认 |
| 用户明确回复「确认」或「ok」 | high | 才可设置 |

**注意**：个人写作（`raw/personal/`）不参与 `source_count` 计数
**动态更新**：当来源变更时，自动更新所有相关概念的 confidence 级别

---

## Source Integrity Rules

### re-ingest 规则

若 lint 报告 `⚠ SOURCE MODIFIED`，需重新摄入该文件并更新所有受影响的 concept/entity 页面

Evolution Log 记录：「YYYY-MM-DD 来源更新：[[slug]] 哈希变更，内容已重新提取」

### 过期标注规则

来源超过 2 年标注 `possibly_outdated: true`

### 矛盾记录规则

矛盾来源必须在 source 页和 concept 页的 `Contradictions` 节显式记录，不得静默覆盖

### 来源验证规则

- 所有来源必须提供 `source_url` 或 `raw_file` 字段
- 来源必须标注 `type`（source/person-writing/synthesis）
- 来源必须包含 `date` 字段
- 来源必须关联至少一个概念或实体

---

## 系统文件隔离规则

以下文件的 frontmatter 必须含 `graph-excluded: true`，不参与 Obsidian 图谱：

- `wiki/log.md`
- `wiki/index.md`
- `wiki/overview.md`
- `wiki/QUESTIONS.md`
- `wiki/outputs/` 下所有文件

---

## 文档维护规则

当 `CLAUDE.md` 规则更新时，同步更新 `USER_GUIDE.md` 对应章节，确保两份文档一致。

---

## 版本控制规则

- 所有概念页面必须包含 `updated` 字段，每次更新时同步修改
- Evolution Log 必须使用标准格式：`- YYYY-MM-DD（N sources）：[描述]`
- 不允许编辑历史 Evolution Log，只能追加
- 重要变更（如 confidence 提升）必须在 Evolution Log 中明确说明

## 备份规则

- 定期备份 wiki/sources/ 目录下的所有 source 页面
- 保留所有 Evolution Log 的完整历史
- 备份文件命名格式：`backup-YYYY-MM-DD.tar.gz`
- 至少保留最近3个备份版本

## 启动检查

每次会话开始时，应该：

1. 读取 `wiki/index.md` 了解当前知识库状态
2. 读取 `wiki/log.md` 最近 5 条记录了解最近活动
3. 确认用户意图后开始工作