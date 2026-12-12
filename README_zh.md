<div align="center">
  <img src="./assets/crucis-logo.svg" alt="Crucis v1.0.1 — 强推论开源科研智能体技能套件" width="840">

  <p>
    <a href="./README.md">English Documentation (README.md)</a> · <strong>中文文档</strong>
  </p>

  <p>
    <a href="https://github.com/lrgthu/crucis/releases"><img src="https://img.shields.io/badge/Crucis-v1.0.1-0EA5E9.svg" alt="Crucis v1.0.1"></a>
    <a href="./tests/test_suite.py"><img src="https://img.shields.io/badge/Verification-124%2F124%20Offline%20Tests-10B981.svg" alt="Verification: 124/124 Offline Tests"></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
    <a href="https://docs.astral.sh/uv/"><img src="https://img.shields.io/badge/Python-3.10%2B%20(uv%20PEP%20723)-3776AB.svg" alt="Python 3.10+ (uv)"></a>
    <a href="#安装与确定性分发打包"><img src="https://img.shields.io/badge/Agents-Antigravity%20%C2%B7%20Claude%20%C2%B7%20Codex%20%C2%B7%20Gemini%20%C2%B7%20Cursor-10B981.svg" alt="Supported Agents"></a>
  </p>

  <p>
    <a href="#为什么选择-crucis">设计哲学</a> ·
    <a href="#全生命周期架构">生命周期架构</a> ·
    <a href="#5-大插件7-个核心技能与-3-个隔离子智能体">插件与子智能体</a> ·
    <a href="#安装与确定性分发打包">安装与打包</a> ·
    <a href="#全流程命令行快速上手零-api-key">CLI 快速上手</a> ·
    <a href="#领域知识库与官方科学插件协同路由">领域协同生态</a> ·
    <a href="#方法论致谢与开源协议">方法论致谢</a>
  </p>
</div>

---

**Crucis**（**v1.0.1**）是一套面向 **Google Antigravity**、**Claude Code**、**OpenAI Codex CLI**、**Gemini CLI** 与 **Cursor** 的**零订阅费、端到端强推论科研智能体技能套件（*Experimentum Crucis* Skill Suite）**。

**Crucis** 得名于培根与牛顿的**关键判决实验（*Experimentum Crucis*）**——即在十字路口用一次最小判决性实验将相互竞争的假说 $H_1$ 与 $H_2/H_0$ 彻底分流——同时也指代南天导航星座**南十字座（*Crux*）**。Crucis 用贯穿科研全周期的**确定性代码证伪门禁**，系统性取代凭空拍脑袋的 AI 选题、割裂昂贵的商业文献 SaaS、缺乏随机流与地板校准的实验脚本、打补丁式改稿以及唯唯诺诺的多轮大模型审稿退化循环。

---

## 为什么选择 Crucis？

当前主流 AI 辅助科研流程普遍死于四大断层：
1. **Stage 0 拍脑袋热词拼贴**：无约束的大模型“头脑风暴”热衷拼凑流行词（`Method A + Domain B`），用科幻黑盒名词掩盖未解 Oracle 前提，漏掉等算力极简基线，并对自身点子盲目打高分 *(Si, Yang & Hashimoto, ICLR 2025)*。
2. **Stage 1 商业 SaaS 割裂与 PDF 切片失真**：研究者被迫在 **Undermind**、**ResearchRabbit**、**Scite**、**Elicit**、**SciSpace** 等付费工具间手工搬运，而基于 PDF 切片的 RAG 极易丢失数学符号定义、附录消融边界与撤稿记录。
3. **Stage 2/3 实验与论文静默漂移及硬地板失守**：多轮迭代后代码、图表与正文数字互相脱节；连**精确均匀随机期望（Uniform Random）**或**零参数先验（0-Param Prior）**都未能击败的模型（或 $t=0$ 初始尺度失衡伪影）被包装成方法改进。
4. **多轮 AI 模拟审稿的防御性退化**：反复把整库源码喂给同族推理大模型“找茬”，会导致诚实披露的外部局限被当成靶子反咬（*Limitation Boomerang*）、跨轮意见前后翻烧饼，并把锋利的学术论断磨成堆叠限定词的免责声明。

Crucis 以 **MIT 开源协议、零 API Key 开箱即用** 的统一架构打通上述全部断点：包含 **5 个解耦插件**、**7 个自然语义核心 Skill**、**3 个 `crucis-*` 上下文隔离子智能体**（2 个只读防剧透 Worker + 1 个 Artifact-First 并行协调合成器）、**12 个 PEP-723 `uv` 零配置 Python CLI + 1 个四目标确定性运行时打包器**、**2 个出版级绘图与色觉无障碍共享模块**以及 **1 个并行证据抽取工作流模板**。

### 开源原生架构对标商业文献与写作 SaaS（`$0` 订阅费）

| 科研核心环节 | 典型商业 SaaS | Crucis 的开源确定性解法 |
| :--- | :--- | :--- |
| **细粒度防漏检深挖** | *Undermind* | 检索前锁定纳入/排除准则 → 三正交术语扩展 + 奠基文献回溯 → SPECTER2 正/负样本滚雪球直至边际命中率 `<10%` 收敛。 |
| **种子演进主线与可视化** | *ResearchRabbit / Litmaps* | `scholarly_graph.py lineage` + `render_citation_map.py`：计算特异性加权共引奠基文献、正向施引活跃前沿与 SPECTER2 语义近邻，编译离线可交互 Timeline（`X = 年份`）+ Force 双视图 HTML。 |
| **施引褒贬语境与撤稿审计** | *Scite* | `scholarly_graph.py citation-audit` 与 `tex-context`：拉取 S2 施引上下文，**直接从施引 arXiv `.tar.gz` LaTeX 源码提取逐字 `\cite{}` 原句**，并联查 OpenAlex + Crossref Retraction Watch 撤稿库。 |
| **全文解包与结构化对比表** | *Elicit* | `unpack_paper_corpus.py` 优先解包 arXiv LaTeX 源码（`fulltext.tex` + `tables.tex`）与 OA PDF 并锁死溯源等级；并行只读子智能体 + `compile_evidence_matrix.py` 编译 `CSV`、`Markdown` 与 Booktabs `.tex`（严格区分 `not_run != 0 findings`）。 |
| **综述成文与定稿双轨门禁** | *SciSpace / Overleaf AI* | 将核验后的流派失效边界无缝接入 Schimel `OCAR`/`ABT` 叙事、单源 `\Metric{...}` 宏编译（`compile_manuscript_metrics.py`）、五门断言图表工程（`figure_asset_atlas.py`）与仓库外纯 PDF 冷启动盲审（`lint_manuscript_visuals.py`）。 |

---

## 全生命周期架构

```mermaid
flowchart LR
    S0["<b>Stage 0 · 选题与强推论</b><br/><code>scientific-ideation</code><br/>Hamming 抓手 · Platt H1 vs H2<br/>TRIZ 假妥协 · ≤4h 证伪 · Cloud Pivot"]
    S1["<b>Stage 1 · 文献图谱与证据</b><br/><code>research-literature</code><br/>演进 HTML 图谱 · 施引语境/撤稿<br/>LaTeX 源码解包 · Booktabs 矩阵 · bib-verify"]
    S2["<b>Stage 2 · 可复现科学计算</b><br/><code>scientific-computing</code><br/>data/raw 只读 (0444) · Tidy Data<br/>Google 规范 · NaN/RNG AST 审计 · 硬地板"]
    S3["<b>Stage 3 · 论文架构与出版图表</b><br/><code>scientific-writing</code> + <code>scientific-figures</code><br/>check-prereg · 单源 \\Metric{} · statcheck<br/>五门图表检视 · 仓库外纯 PDF 盲审包"]
    RT["<b>按需独立激活 · AI 外审分诊盾</b><br/><code>llm-review-triage</code> (0 B 常驻规则)<br/>Q1–Q5 交叉质证 · 锚点 CONTEST<br/>Settled/Fixed/Churn · 防限定词退化"]

    S0 <-->|"防撞车检索 &amp;<br/>基线真实痛点"| S1
    S0 -->|"预注册关键<br/>证伪实验"| S2
    S2 -->|"溯源 JSON &amp;<br/>8 元组 P1/P2"| S3
    S1 <-->|"Intro / Related Work,<br/>H1→H2 转向 &amp; .bib"| S3
    S3 -.->|"外部大模型审稿意见<br/>或冷启动 PDF 盲审"| RT
    RT -.->|"仅放行经核实的<br/>一阶幸存问题"| S3
```

---

## 5 大插件、7 个核心技能与 3 个隔离子智能体

> **零破坏品牌层命名架构**：`Crucis` 作为套件品牌（`v1.0.1`）与子智能体命名空间（`crucis-*`），同时完整保留 5 个插件目录名与 7 个自然意图技能名（如 `scientific-ideation`、`scholarly-graph-audit`、`scientific-writing`），确保各宿主 Agent 基于自然语言意图自动触发时保持 100% 向下兼容。

### 插件、技能与常驻上下文预算表

| 阶段 | 插件目录 (`v1.0.1`) | 技能 (`SKILL.md`) | 常驻规则体积 | 确定性 CLI 工具 (`uv run`) |
| :--- | :--- | :--- | :---: | :--- |
| **Stage 0** | [`scientific-ideation`](./plugins/scientific-ideation/README.md) | `scientific-ideation` | `2,596 B` | `lint_research_ideas.py` · `research_status.py` |
| **Stage 1** | [`research-literature`](./plugins/research-literature/README.md) | `scholarly-graph-audit`<br/>`literature-evidence-workflow` | `2,509 B` | `scholarly_graph.py` · `render_citation_map.py`<br/>`unpack_paper_corpus.py` · `compile_evidence_matrix.py` |
| **Stage 2** | [`scientific-computing`](./plugins/scientific-computing/README.md) | `scientific-computing` | `3,260 B` | `scaffold_research_project.py` · `audit_scientific_python.py` |
| **Stage 3** | [`scientific-writing`](./plugins/scientific-writing/README.md) | `scientific-writing` *(自动级联 `scientific-figures`)*<br/>`scientific-figures` | `3,732 B` | `compile_manuscript_metrics.py` · `lint_manuscript_visuals.py`<br/>`figure_asset_atlas.py` *(+ `publication_rcparams.py`)* |
| **按需独立** | [`llm-review-triage`](./plugins/llm-review-triage/README.md) | `llm-review-triage` | **`0 B`** *(零常驻)* | `audit_review_and_hedging.py` |

*（可选全局路由器 [`rules/GLOBAL_RESEARCH_ROUTER.md`](./rules/GLOBAL_RESEARCH_ROUTER.md) 仅 `3,700 B` `< 4,000 B`；4 个核心插件 `AGENTS.md` 合计 `12,097 B` `<= 18,500 B`；全部 YAML `description` 均 `<= 355` 字符。）*

### 3 个 `crucis-*` 上下文隔离子智能体（2 个只读 Worker + 1 个可写协调合成器）

`.claude-plugin/agents/`（供 `install.sh --target claude` 安装）与 `plugins/*/agents/`（供 `/plugin marketplace add` 发现）采用**完全一致的安全 Frontmatter 与单源协议正文**；针对 Google Antigravity 打包或安装时，会自动转换为原生 `subagent: true` + `tools: [...]` 格式。各宿主隔离机制详见 [`docs/harnesses.md`](./docs/harnesses.md)、[`docs/claude.md`](./docs/claude.md) 与 [`docs/codex.md`](./docs/codex.md)。

| 子智能体名称 | 角色定位与权限级别 | 强制工具白名单与隔离策略 | 核心科研防伪契约 |
| :--- | :--- | :--- | :--- |
| **`crucis-blind-referee`** | **只读冷启动纯 PDF 盲审员** (`scientific-writing`) | `tools: [Read, Grep, Glob]` · `disallowedTools: [Write, Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` · Antigravity `[read_file]` | **锁死在仓库外部独立盲审目录 `../<project>_blind_pdf_pack`** 并使用异族模型；一旦检测到宿主仓库剧透标记立即报 `CONTAMINATED_BLIND_CONTEXT` 终止；强制先输出 Step-0 `Paraphrase-First`（`0A`/`0B` 独立复述）再执行四项数理/跨表审计。 |
| **`crucis-evidence-extractor`** | **只读单篇文献证据抽取员** (`research-literature`) | `tools: [Read, Grep, Glob]` · `disallowedTools: [Write, Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` · Antigravity `[read_file]` | 先读 `tables.tex`，再按 800 行分块通读 `fulltext.tex` / `fulltext.txt` / `abstract_only.txt` / `metadata_only.txt`；输出带 `canonical_id`、`status`、锁定 `provenance_tier` 与逐字原句引用的 JSON，严禁在摘要级条目上脑补实验超参。 |
| **`crucis-synthesizer`** | **Artifact-First 并行协调与合成器** (`research-literature`) | `tools: [Agent, Read, Grep, Glob, Write]` · `disallowedTools: [Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` | 按 `<= 8` 并发批次调度抽取 Worker，超时/异常最多重试 1 次，仍失败条目强制记为 `"status": "not_run"`（铁律 **`not_run != 0 findings`**）；完整报告直接落盘，向主会话仅返回 不超过 12 行的摘要。 |

---

## 仓库目录结构

```text
crucis/
├── assets/crucis-logo.svg               # Crucis v1.0.1 矢量主视觉徽标（自适应 GitHub 亮/暗色主题）
├── .claude-plugin/{marketplace.json, agents/crucis-*.md} # Claude Code 市场清单与 `omitClaudeMd: true` 子智能体
├── .codex-plugin/marketplace.json       # Codex CLI / OpenAI 技能与子智能体目录清单
├── docs/{harnesses.md, claude.md, codex.md} # 跨宿主防剧透上下文隔离与 Artifact-First 交付规范
├── rules/GLOBAL_RESEARCH_ROUTER.md      # 可选全局常驻 Stage 0–3 科研路由 (--pin-global)
├── scripts/{install.sh, install_runtime.py, pack_runtime.py}  # 信号安全原子安装器与四目标确定性运行时打包器
├── tests/test_suite.py                  # 全量离线回归测试套件（Python 3.10+ 双版本验证）
└── plugins/
    ├── scientific-ideation/             # Stage 0: 选题品味、强推论、TRIZ 假妥协分离与关键证伪预检
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md
    │   └── skills/scientific-ideation/{SKILL.md, agents/openai.yaml, references/*, scripts/{lint_research_ideas.py, research_status.py}}
    ├── research-literature/             # Stage 1: 开放学术图谱、施引/撤稿审计与源码级证据矩阵
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md · agents/{crucis-evidence-extractor.md, crucis-synthesizer.md}
    │   └── skills/
    │       ├── scholarly-graph-audit/{SKILL.md, agents/openai.yaml, scripts/{scholarly_graph.py, render_citation_map.py}}
    │       └── literature-evidence-workflow/{SKILL.md, agents/openai.yaml, references/{ml_extraction_schemas.md, evidence_matrix_workflow_template.py}, scripts/{unpack_paper_corpus.py, compile_evidence_matrix.py}}
    ├── scientific-computing/            # Stage 2: 可复现科学计算工程与 Google 规范 AST 静态审计
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md
    │   └── skills/scientific-computing/{SKILL.md, agents/openai.yaml, references/*, scripts/{scaffold_research_project.py, audit_scientific_python.py}}
    ├── scientific-writing/              # Stage 3: 反补丁论文重构、单源指标编译、出版图表与纯 PDF 盲审门禁
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md · agents/crucis-blind-referee.md
    │   └── skills/
    │       ├── scientific-writing/{SKILL.md, agents/openai.yaml, references/*, scripts/{compile_manuscript_metrics.py, lint_manuscript_visuals.py}}
    │       └── scientific-figures/{SKILL.md, agents/openai.yaml, references/*, resources/{publication_rcparams.py, palette_accessibility.py}, scripts/figure_asset_atlas.py}
    └── llm-review-triage/               # 按需独立插件: AI 外审 Area-Chair 分诊与防限定词退化盾 (0 B 常驻)
        ├── plugin.json · README.md · assets/logo.svg
        └── skills/llm-review-triage/{SKILL.md, agents/openai.yaml, references/*, scripts/audit_review_and_hedging.py}
```

---

## 安装与确定性分发打包

### 1. 前置依赖：`uv`
仓库内全部 12 个技能 CLI 与 `scripts/pack_runtime.py` 均采用 [PEP 723](https://peps.python.org/pep-0723/) 内联依赖声明，由 `uv` 自动按需构建隔离环境，无需手工配置虚拟环境或 `pip install`：
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. 跨宿主安全安装（`scripts/install.sh`）
`scripts/install.sh` 内置信号中断自动回滚保护（`EXIT/INT/TERM` 恢复原备份）、拒绝无 `--force` 覆盖未受管或含用户自定义修改的本地目录、自动剔除开发态 `test_scenarios.yaml`，并为 Antigravity 自动转换原生子智能体配置头：

```bash
git clone https://github.com/lrgthu/crucis.git
cd crucis

# 安装到 Google Antigravity (~/.gemini/config/plugins/ + 原生子智能体 + 全局常驻路由)
./scripts/install.sh --target antigravity --pin-global

# 安装到 Claude Code (~/.claude/skills/ + ~/.claude/agents/crucis-*.md + ~/.claude/CLAUDE.md 路由)
./scripts/install.sh --target claude --pin-global

# 安装到 OpenAI Codex CLI (~/.codex/skills/)、Gemini CLI (~/.gemini/skills/) 或 Cursor (~/.cursor/skills/)
./scripts/install.sh --target codex
./scripts/install.sh --target gemini
./scripts/install.sh --target cursor

# 一键同步至本机全部环境并执行全量运行时文件与 JSON 清单完整性自检
./scripts/install.sh --target all --pin-global
./scripts/install.sh --target all --pin-global --check
```

安装器以 SHA-256 清单保护技能、插件和 Claude 子智能体。旧安装缺少有效清单时，只有内容与新版一致才能直接升级。遇到本地改动，请先备份，再决定是否用 `--force` 替换。单独运行 `--target codex --pin-global --check` 时，超出 32,768 B 上限将返回非零退出码。`--target all` 会报告 `SKIPPED BY CAP` 并继续检查其他目标。

**Claude Code 插件市场**用户也可直接注册本仓库（获得与脚本安装完全一致的 `omitClaudeMd: true` 及只读工具白名单隔离）：
```text
/plugin marketplace add lrgthu/crucis
```

### 3. 四目标确定性运行时打包（`scripts/pack_runtime.py`）
支持面向 `antigravity`、`claude`、`codex`（自动重写扁平化 `./skills/*` 与 `./agents/*` 清单路径）和 `openai` 构建字节级可复现 `.zip` 分发包，并强制执行全祖先链软链逃逸拦截、`0755`/`0644` 相对路径权限归一化、清单目标存在性校验及去代码块 Markdown 链接/`#锚点` 校验：

```bash
uv run python scripts/pack_runtime.py --check-only
uv run python scripts/pack_runtime.py --target all --output ./dist
```

---

## 全流程命令行快速上手（零 API Key）

`research-literature` 所有联网子命令均支持**零 API Key 开箱即用**：默认使用 `~/.cache/research-literature/http_cache.sqlite3` 本地缓存（传 `--no-cache` 切换为 `:memory:` SQLite 与自动销毁的临时 TeX 解包目录，零持久化缓存落盘），遇公共匿名池限流时自动沿 **Semantic Scholar → OpenAlex → Crossref (DOI) → arXiv `.tar.gz` LaTeX → OpenReview API v2** 无缝回退。如需大批量加速，可在 `~/.env` 中可选配置免费的 `S2_API_KEY`、`OPENALEX_API_KEY` 与 `CROSSREF_MAILTO`（脚本绝不读取不可信工作区下的 `./.env`）。

### Stage 0 — 多态工作区阶段探针、强推论/TRIZ 选题校验与 Murder Board
```bash
IDEATION_DIR="plugins/scientific-ideation/skills/scientific-ideation/scripts"

# 1. 多态探测当前工作区所处 Stage 0 -> 3 阶段、检测未跑完的文献 not_run 并输出 Shell 安全引用的下一步命令
uv run "$IDEATION_DIR/research_status.py" . --markdown

# 2. 生成符合强推论与 TRIZ 规范的候选课题模板（默认拒绝覆盖已有文件，除非显式传 --force）
uv run "$IDEATION_DIR/lint_research_ideas.py" --init-template ./ideation/ideas_spec.json

# 3. 校验双竞争假说 (H1 vs H2/H0)、TRIZ 假妥协 (`false_compromise_targeted` + `secondary_liabilities`)、数值化 Kill Rule 与帕累托分层
uv run "$IDEATION_DIR/lint_research_ideas.py" ./ideation/ideas_spec.json \
  --markdown-out ./ideation/murder_board.md \
  --strict
```

### Stage 1 — 演进图谱、施引语境/撤稿核查、`.bib` 防篡改升级与源码证据矩阵
```bash
GRAPH_CLI="plugins/research-literature/skills/scholarly-graph-audit/scripts"
WF_CLI="plugins/research-literature/skills/literature-evidence-workflow/scripts"

# 1. 从种子论文构建演进图谱（共引奠基祖先、正向施引活跃前沿、SPECTER2 近邻）并渲染离线交互式 HTML
uv run "$GRAPH_CLI/scholarly_graph.py" lineage \
  --seeds "arXiv:2305.18290" "arXiv:2203.02155" \
  --max-per-group 12 \
  --output ./literature/dpo_lineage.json

uv run "$GRAPH_CLI/render_citation_map.py" ./literature/dpo_lineage.json \
  --mode standalone \
  --title "RLHF & DPO Citation Lineage" \
  --output ./literature/dpo_citation_map.html

# 2. 审计后续文献施引态度、Crossref Retraction Watch 撤稿状态及 arXiv .tar.gz 源码逐字 \cite{} 原句
uv run "$GRAPH_CLI/scholarly_graph.py" citation-audit "arXiv:2305.18290" \
  --max-citing 50 \
  --output ./literature/dpo_audit.json

uv run "$GRAPH_CLI/scholarly_graph.py" tex-context \
  --arxiv "2305.18290" \
  --query "ouyang" \
  --output ./literature/dpo_tex_cites.json

# 3. 递归追踪 \input{} 核验 .bib 与文稿：拦截伪造文献、合著者/期刊卷页篡改、撤稿论文，并自动将预印本升级为正式发表版
uv run "$GRAPH_CLI/scholarly_graph.py" bib-verify \
  --bib references.bib \
  --tex-dir ./manuscript \
  --output-bib references_verified.bib \
  --report ./literature/bib_audit_report.json \
  --strict

# 4. 解包候选论文 LaTeX/PDF 语料，经一对一 ID 对账与溯源等级锁死后编译 CSV + Markdown + Booktabs .tex 矩阵
uv run "$WF_CLI/unpack_paper_corpus.py" \
  --from-json ./literature/dpo_lineage.json \
  --max-papers 15 \
  --out-dir ./literature/corpus

# 先让抽取 Worker 在 ./literature/extractions.json 中为每篇论文写入一行。
# 已判定用 status=ok 和 included=true/false，未执行用 status=not_run 和 included=null。
uv run "$WF_CLI/compile_evidence_matrix.py" \
  ./literature/extractions.json \
  --manifest ./literature/corpus/corpus_manifest.json \
  --out-dir ./literature/matrix \
  --strict
```

### Stage 2 — 可复现科学计算脚手架与 Google 规范 AST 静态审计
```bash
SCICOMP_CLI="plugins/scientific-computing/skills/scientific-computing/scripts"

# 生成含只读 data/raw/ 写入拦截、src/ 模块分离、并发安全原子溯源 JSON 与 Google 风格 Ruff/pytest 的标准实验工程
uv run "$SCICOMP_CLI/scaffold_research_project.py" ./my-experiment --author "Your Lab"

# 静态扫描整个代码库：拦截漏放 NaN 的区间比较、全局随机流、未关闭 Figure/文件句柄、数组隐式布尔判空及 >65 行超长函数
uv run "$SCICOMP_CLI/audit_scientific_python.py" --strict ./my-experiment
```

### Stage 3 — 预注册漂移对账、单源 `\Metric{...}` 宏编译、矢量图表路由与纯 PDF 盲审包
```bash
METRICS_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/compile_manuscript_metrics.py"
FIG_CLI="plugins/scientific-writing/skills/scientific-figures/scripts/figure_asset_atlas.py"
LINT_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/lint_manuscript_visuals.py"

# 1. Stage 0 <-> Stage 3 预注册漂移对账（校验同一研究领域/数据集对应关系、等算力基线完整性、主终点 Kill Rule 与 Cloud Pivot）
# kv 示例与 Stage 0 的指标和预算一致。省略 --domain kv 会生成独立的 NSD 示例。
uv run "$METRICS_CLI" init-template ./results/metrics_registry.json --domain kv
uv run "$METRICS_CLI" check-prereg ./ideation/ideas_spec.json ./results/metrics_registry.json \
  --candidate-id idea_1_mechanism \
  --strict

# 2. 编译无碰撞 \Metric{<id>} 宏，强制校验 8 元组协议、均匀随机/零参先验硬地板、留一法 (LOCO) 稳健性及 statcheck 统计核验
# 以下命令需已有稿件及编译产物。diff 需要两个独立的注册表快照。
# statcheck --strict 未检测到统计元组时会失败。确认无需检查时可加 --allow-empty。
uv run "$METRICS_CLI" compile ./results/metrics_registry.json \
  --tex ./manuscript \
  --tex-macros ./manuscript/generated/metrics_macros.tex \
  --strict
uv run "$METRICS_CLI" statcheck ./manuscript --check-grim --strict
uv run "$METRICS_CLI" diff ./results/metrics_round1.json ./results/metrics_round2.json

# 3. 零记忆自动路由可视化方案、检索顶会 Oral/Spotlight 构图/TikZ/Bioicons，并审计色盲无障碍对比度与物理印刷字号
uv run "$FIG_CLI" route --task "画一张猕猴 V4 Utah array 与人类 7T fMRI 脑编码对比的 Figure 1 范式主图"
uv run "$FIG_CLI" fig1 --query "sparse routing" --tier oral,spotlight --include-rivals --limit 5
uv run "$FIG_CLI" tikz --query "attention" --limit 5
uv run "$FIG_CLI" bioicons --query "macaque cortex" --free-only
uv run "$FIG_CLI" audit-palette --mode qualitative --strict
uv run "$FIG_CLI" audit-render ./manuscript/figures/fig1_overview.pdf --strict

# 4. 审计正文+图注跨表一致性、附表 S* 语义对应、同列未解释更优基线、PDF 字体/页树，并在仓库外部生成纯 PDF 盲审包
uv run "$LINT_CLI" ./manuscript \
  --pdf ./manuscript/main.pdf \
  --tex-log ./manuscript/main.log \
  --stage-blind-pdf-pack ../crucis_blind_pdf_pack \
  --strict
```
*（注意：`--stage-blind-pdf-pack` 必须指向**文稿仓库及任何含 `AGENTS.md`/`CLAUDE.md`/`.git` 祖先目录之外**的独立路径，如 `../crucis_blind_pdf_pack`，以通过 `outside_repo_context_verified` 物理防剧透认证。）*

盲审工具通过 `uv` 加载 `pypdf`，核验页面树并使用匿名文件名。旧盲审包没有 SHA-256 清单时，请另选空目录重新生成。

### 按需独立激活 — AI 外审意见 Area-Chair 分诊与防限定词退化盾（`/llm-review-triage`）
```bash
TRIAGE_CLI="plugins/llm-review-triage/skills/llm-review-triage/scripts/audit_review_and_hedging.py"

# 1. 核查外审引文与原文引号是否捏造，生成并校验两阶段分诊账本（强制 CONTEST 附正文定位锚点，COMPREHENSION_GAP 走结构化澄清）
uv run "$TRIAGE_CLI" verify-review ./reviews/llm_review.md --tex ./manuscript --bib references.bib --strict
uv run "$TRIAGE_CLI" init-ledger ./reviews/round1_ledger.json
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/round1_ledger.json \
  --markdown-out ./reviews/round1_brief.md \
  --strict

# 2. Round >= 2 传入 --prev-ledger 启动 Settled/Fixed/Churn 状态机拦截跨轮翻烧饼退改，并对改稿前后做双语限定词与公式/引文锁审计
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/round2_ledger.json \
  --prev-ledger ./reviews/round1_ledger.json \
  --markdown-out ./reviews/round2_brief.md \
  --strict
uv run "$TRIAGE_CLI" diff-audit ./manuscript/before.tex ./manuscript/after.tex --lock-invariants --strict
```

---

## 领域知识库与官方科学插件协同路由

当宿主环境中同时安装了领域知识库或 Google Antigravity 官方科学插件时，`GLOBAL_RESEARCH_ROUTER.md` 与各阶段 `SKILL.md` 会执行零重叠分工协同：

| 协同插件 / 领域知识库 | Crucis 跨阶段联动分工机制 |
| :--- | :--- |
| **`neuroscience-datasets`** *(神经科学数据集知识库)* | 在 **Stage 0 → 3** 全链路自动调用 `query_kb.py`，锁死经核实的样本量（$N$）、标准留出测试集（`NSD shared1000`、`wheretheressmoke`、`TVSD`、`FALCON`）、防混淆/防预训练泄漏红线、噪声上限公式（`ncsnr`、`SPE`、`cvPCA`、`co-bps`）及权威数据集 BibTeX。 |
| **`scientific-literature`** *(官方文献套件与交互侧边栏)* | arXiv 论文优先由 `unpack_paper_corpus.py` 解包 `.tex` 源码，常规 `.bib`/OpenReview 核验走 `scholarly_graph.py bib-verify`；遇到非 arXiv 期刊 PDF、300-PPI 配图或 `.xlsx`/`.csv` 补充材料拆解时串联 **`paper-finder` + `paper-processing`**，生物医学检索联查 **`pubmed-database` / `literature-search-biorxiv` / `literature-search-europepmc`**，全文 PDF 逐句证据核查联动 **`citation-checker`**（支持宿主下打开 `citation-check-viewer`），交互式量化数据表导出联动 **`dataset-curator`**（支持宿主下打开 `curated-dataset-viewer`）。 |
| **`genomics` · `chemistry` · `structural-biology`** | 按研究对象自动分流基因组变异与调控（`alphagenome-*`、`gnomad`、`clinvar`、`ensembl`、`gtex`）、化学信息学与分子建模（`chembl`、`pubchem`、`rdkit`、`cheminformatics-*`）以及三维生物大分子结构可视化（支持宿主下优先打开 **`biomolecular-structure-viewer` Mol\*** 交互视图，`pymol` 作静态渲染回退）。 |

---

## 方法论致谢与开源协议

Crucis 中的规则、提示词契约、JSON Schema 与 Python CLI 均为 Clean-Room `MIT` 原创实现，核心方法论致谢以下经典著作与开放学术基础设施：

- **选题品味、强推论与科研构思（Stage 0）**：
  - John R. Platt, *"Strong Inference,"* *Science* 146(3642), 347–353 (1964, `10.1126/science.146.3642.347`).
  - Richard W. Hamming, *"You and Your Research,"* Bellcore Colloquium Seminar (1986).
  - Uri Alon, *"How To Choose a Good Scientific Problem,"* *Molecular Cell* 35(6), 726–728 (2009, `10.1016/j.molcel.2009.09.013`).
  - Zachary C. Lipton & Jacob Steinhardt, *"Troubling Trends in Machine Learning Scholarship,"* *ICML Debates* (2018) / *ACM Queue* 17(1), 45–77 (2019, `arXiv:1807.03341`).
  - Chenglei Si, Diyi Yang & Tatsunori Hashimoto, *"Can LLMs Generate Novel Research Ideas? A Large-Scale Human Study with 100+ NLP Researchers,"* *ICLR* (2025, `arXiv:2409.04109`).
- **可复现科学计算与 Python 工程规范（Stage 2）**：
  - Greg Wilson et al., *"Best Practices for Scientific Computing,"* *PLOS Biology* 12(1): e1001745 (2014, `arXiv:1210.0530`, CC BY).
  - Greg Wilson et al., *"Good Enough Practices in Scientific Computing,"* *PLOS Computational Biology* 13(6): e1005510 (2017, `arXiv:1609.00037`, CC BY).
  - Google, *[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)* (CC BY 3.0).
- **学术叙事、断言式图表检视与数据可视化（Stage 3）**：
  - Joshua Schimel, *Writing Science: How to Write Papers That Get Cited and Proposals That Get Funded* (Oxford University Press, 2012).
  - Margaret Cargill & Patrick O'Connor, *Writing Scientific Research Articles: Strategy and Steps* (3rd ed., Wiley-Blackwell, 2021).
  - Randy Olson, *Houston, We Have a Narrative: Why Science Needs Story* (University of Chicago Press, 2015).
  - George D. Gopen & Judith A. Swan, *"The Science of Scientific Writing,"* *American Scientist* 78(6), 550–558 (1990).
  - Jean-luc Doumont, *Trees, Maps, and Theorems: Effective Communication for Rational Minds* (Principiae, 2009).
  - Michael Alley, *The Craft of Scientific Writing* (4th ed., Springer, 2018) & *The Craft of Scientific Presentations* (2nd ed., Springer, 2013).
  - Felice C. Frankel & Angela H. DePace, *Visual Strategies: A Practical Guide to Graphics for Scientists and Engineers* (Yale University Press, 2012).
  - Claus O. Wilke, *Fundamentals of Data Visualization* (O'Reilly Media, 2019).
  - Nicolas P. Rougier, Michael Droettboom & Philip E. Bourne, *"Ten Simple Rules for Better Figures,"* *PLOS Computational Biology* 10(9): e1003833 (2014, CC BY 4.0).
  - Masataka Okabe & Kei Ito, *Color Universal Design (CUD)* 色觉安全调色板 (2008).
- **开放学术数据基础设施（Stage 1）**：
  - [Semantic Scholar Academic Graph & Recommendations API](https://www.semanticscholar.org/product/api) (AI2 / SPECTER2)、[OpenAlex](https://openalex.org/)、[Crossref REST API & Retraction Watch](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)、[OpenReview API v2](https://docs.openreview.net/) 与 [arXiv](https://info.arxiv.org/help/api/index.html)（请遵守各平台 API 服务条款及所检索论文自身的版权许可）。

---

## 本地全量验证与开源协议

提交修改前可在本地一键运行全套离线质量门禁：
```bash
bash -n scripts/install.sh
uvx ruff check plugins scripts tests
uv run python plugins/scientific-computing/skills/scientific-computing/scripts/audit_scientific_python.py --strict plugins/
uv run python scripts/pack_runtime.py --check-only
uv run tests/test_suite.py
```

本项目基于 [MIT License](./LICENSE) 开源发布。
