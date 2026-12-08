# Crucis — 全流程开源强推论科研技能套件（Scientific Research Skills）

[English Documentation (README.md)](./README.md) | **中文文档**

[![CI](https://github.com/lrgthu/scientific-research-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/lrgthu/scientific-research-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20(uv)-3776AB.svg)](https://docs.astral.sh/uv/)
[![Agent Skills](https://img.shields.io/badge/Standard-SKILL.md%20%2B%20AGENTS.md-10B981.svg)](#安装方式)

面向 **Google Antigravity**、**Claude Code**、**OpenAI Codex CLI**、**Gemini CLI** 与 **Cursor** 的**零订阅费、端到端强推论科研智能体技能套件（*Experimentum Crucis* Skill Suite）**。

当前大多数 AI 辅助科研工具存在明显的链路断层：起点依赖大模型凭空“拍脑袋”拼凑热词，文献层被迫依赖多个割裂且昂贵的商业 SaaS（**Undermind**、**ResearchRabbit**、**Scite**、**Elicit**、**SciSpace**），实验代码缺乏可复现性与数值防错规范，终点则是“打补丁式”润色，且在引入外部推理大模型模拟审稿时极易陷入“诚实局限被当靶子打、为找茬而找茬、多轮防御性加限定词导致文章不像人话”的陷阱。**`Crucis`**（`scientific-research-skills`）将**「Stage 0 选题与强推论 → Stage 1 文献图谱与源码证据 → Stage 2 可复现科学计算 → Stage 3 论文重构与出版级图表」**四段闭环外加**「独立按需插件 `/llm-review-triage`（外审意见分诊与护魂盾）」**沉淀为 **5 个解耦插件**（共 `7` 个自然语义核心 Skill、`3` 个 `crucis-*` 无剧透只读子智能体、`12` 个基于 `uv` 的零配置 Python CLI + `1` 个确定性运行时打包器、`1` 个出版级 Matplotlib 辅助模块与 `1` 个并行证据抽取工作流模板）：

```text
原始好奇心 / 种子论文 / 实验反常现象
 │
 ├──► [0. scientific-ideation]   （Stage 0：选题品味、强推论竞争假说与快速证伪预检）
 │     └── scientific-ideation:
 │          • Hamming 破局抓手（Attack Vector）与 Alon 二维「可行性 × 知识增量」帕累托前沿筛选
 │          • Platt 强推论双竞争假说（H1 vs. H2/H0）、TRIZ 假妥协 vs. 理论不变量边界校验与 AI 选题七大翻车防御（Si et al. ICLR 2025）
 │          • 精确算子 + 等算力极简基线 + <=4h 关键证伪实验（Kill Condition）+ 迷雾转向预案（`lint_research_ideas.py`, `research_status.py`）
 │
 ├──► [1. research-literature]   （Stage 1：100% 开源学术图谱与源码级证据层 —— 零商业订阅）
 │     ├── scholarly-graph-audit:
 │     │    • 种子演进主线测绘（共引奠基祖先 + 耦合活跃前沿 + SPECTER2 正负样本语义近邻）
 │     │    • 交互式引文图谱编译（Timeline 年份轴 / Force 力导向双视图，支持离线浏览器直开）
 │     │    • 施引褒贬语境与撤稿审计（S2 施引原句 + arXiv .tex 源码 \cite{} 抽取 + Crossref 撤稿库）
 │     │    • 零幻觉 .bib 核验器（拦截伪造引用、预警撤稿论文、预印本自动升级正式发表版）
 │     └── literature-evidence-workflow:
 │          • 多视角迭代深挖检索与正/负种子滚雪球收敛协议（吸收 Undermind 方法论）
 │          • 本地 arXiv .tar.gz LaTeX 源码解包 + 只读并行子智能体结构化证据矩阵（`crucis-evidence-extractor` / `crucis-synthesizer` / `not_run != 0 findings`）
 │
 ├──► [2. scientific-computing]  （Stage 2：可复现科学计算工程与 Google 规范科研 Python）
 │     └── scientific-computing:
 │          • 标准目录与数据洁癖（`data/raw/` 不可变 `0444` 文件 + 只读纪律 -> `src/` 核心算法库 -> `scripts/` 驱动脚本 -> `results/`）
 │          • Tidy Data 规范、配置哈希语义化命名（禁 `fig3a.png`/`result1.csv`）与实验溯源 JSON（`scaffold_research_project.py`）
 │          • 面向 NumPy/SciPy/PyTorch/JAX 适配的 Google Python Style（防 `NaN` 漏检区间校验、`.size` 判空、§3.16.5 论文公式命名豁免）
 │          • 解析极限/守恒律测试预言机、独立 `default_rng(seed)` 随机流与 AST 静态审计器（`audit_scientific_python.py`）
 │
 └──► [3. scientific-writing]    （Stage 3：学术论文架构重构与出版级图表工程 —— 与上游双向联动 ⇄）
       ├── scientific-writing:   （每次激活自动级联调用 `scientific-figures`，实现图文一体同步重构与检视）
       │    • 反向文献按需联动（写 Intro/Related Work、H1->H2 主线转向及定稿 .bib 核验时自动拉起 [1]，纯润色走零延迟快车道）
       │    • 反补丁全局复盘重写协议（新实验迭代后零数据/公式/引文退化的整体重构）
       │    • 叙事光谱诊断（Olson `AAA/ABT/DHY`）、Dobzhansky 核心母题、`iABT->cABT->kABT` 浓缩、阴性结果重构与学术报告编排
       │    • Stage 0 -> Stage 3 预注册漂移对账（`check-prereg`）、全文 `P1/P2` 协议、随机/零参数硬地板体裁熔断与 $t=0$ 尺度/概念双向锁（`compile_manuscript_metrics.py`）
       │    • 多根 `Companion Table~S*` 跨表语义核验、同列更优基线扫描与 `Paraphrase-First` 无剧透纯 PDF 盲审（`crucis-blind-referee`, `lint_manuscript_visuals.py`）
       │    • 宏观叙事结构（Schimel OCAR / 预示型 OCAR / 基金 ABDCE / Nature LDR / 沙漏对称 / Rebuttal 回复）
       │    • 读者预期句法力学（Gopen & Swan Topic -> 强动作动词 -> Stress 闭合 + SCFL + De-Slop 去 AI 腔）
       └── scientific-figures:
            • 逐图逐表五门论证检视协议（Doumont 一句话结论 + Alley Assertion-Evidence + Frankel & DePace 视觉推演链 + Cargill 图先行）
            • 零记忆 ML + Neuroscience 自动路由（`figure_asset_atlas.py`：Fig1-Atlas 顶会构图 + OpenTikZ 矢量模板 + Bioicons 脑/动物图标 + ggseg/yabplot/pycortex/mne）
            • 视觉感知与标度铁律（Wilke 第 1–29 章 + Rougier《十诫》+ Hero-Panel 主次权重 + `adjustText` 防碰撞标注）
            • Okabe–Ito 色觉安全配色、期刊精确栏宽预设与无竖线 Booktabs 三线表规范

 [独立按需插件: llm-review-triage] （插件自身 0 常驻规则文件 —— 仅在面对外部大模型审稿意见或调用 `/llm-review-triage` 时激活）
  └── llm-review-triage:
       • Pre-Gate -1 附表反证掀桌预检 + 灵魂锚点锁死 + 读者理解鸿沟（`COMPREHENSION_GAP`）不可抗辩规则 + `CONTEST` 正文证据锚点与 `ESCALATE_TO_AUTHOR` 升级分流
       • 跨轮 `Settled / Fixed / Churn` 状态机（`--prev-ledger` 拦截多轮翻烧饼退改）+ Round >= 3 硬停损 + 中英双语防御性限定词 Diff 审计（`audit_review_and_hedging.py`）
```

---

## 核心能力与商业工具对照

| 科研痛点环节 | 常见商业 SaaS | 本套件的开源原生解法 |
| :--- | :--- | :--- |
| **细粒度防漏检追踪** | *Undermind* | 检索前锁定纳入/排除准则 → 三正交术语扩展 → 将易混错分论文作为 `--negatives` 负样本喂入 SPECTER2 滚雪球，直至边际命中率 $<10\%$ 收敛。 |
| **新课题找学术主线** | *ResearchRabbit 2.0 / Litmaps* | `scholarly_graph.py lineage` + `render_citation_map.py`：计算特异性加权的共引祖先与活跃前沿，一键生成带时间轴与力导向切换的交互式图谱 HTML。 |
| **施引褒贬与撤稿核查** | *Scite* | `citation-audit` 与 `tex-context`：获取 S2 施引原句/意图，**并支持直接从施引 arXiv 论文的 `.tex` 源码中精准提取 `\cite{}` 原句与章节名**，联查 OpenAlex + Crossref (Retraction Watch) 撤稿状态。 |
| **批量精读与对比矩阵** | *Elicit* | `unpack_paper_corpus.py` 优先拉取 arXiv LaTeX 源码展开为 `fulltext.tex` 与独立 `tables.tex`（零 PDF 切片丢失），由并行子智能体抽取带原文锚点的 `CSV`、`Markdown` 与 Booktabs `.tex` 对比表。 |
| **文献库问答与找 Gap** | *SciSpace* | 摒弃容易丢失数学符号与跨表脚注的 PDF 切片 RAG，直接从结构化证据矩阵的“各流派隐含假设与失效边界”映射为 Schimel 漏斗式具体未知问题（Knowledge Gap）与流派化 `Related Work`。 |

---

## 仓库目录结构

```text
scientific-research-skills/
├── .claude-plugin/{marketplace.json, agents/crucis-*.md} # Claude Code 市场清单与 `omitClaudeMd: true` 只读子智能体适配层
├── .codex-plugin/marketplace.json       # Codex CLI / OpenAI 技能与子智能体目录清单
├── docs/{harnesses.md, claude.md, codex.md} # 跨运行时子智能体防剧透隔离与 Artifact-First 交付指南
├── rules/GLOBAL_RESEARCH_ROUTER.md      # 可选全局常驻 Stage 0–3 科研路由 (--pin-global)
├── scripts/{install.sh, pack_runtime.py}# 跨宿主安装脚本与确定性白名单 ZIP 打包器
└── plugins/
    ├── scientific-ideation/             # Plugin 0: 选题品味、强推论与帕累托筛选
    │   ├── plugin.json · rules/AGENTS.md
    │   └── skills/scientific-ideation/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, scripts/{lint_research_ideas.py, research_status.py}}
    ├── research-literature/             # Plugin 1: 学术引文图谱、撤稿审计与源码证据矩阵
    │   ├── plugin.json · rules/AGENTS.md · agents/{crucis-evidence-extractor.md, crucis-synthesizer.md}
    │   └── skills/
    │       ├── scholarly-graph-audit/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, scripts/{scholarly_graph.py, render_citation_map.py}}
    │       └── literature-evidence-workflow/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, scripts/{unpack_paper_corpus.py, compile_evidence_matrix.py}}
    ├── scientific-computing/            # Plugin 2: 可复现科学计算与 Google 规范 Python
    │   ├── plugin.json · rules/AGENTS.md
    │   └── skills/scientific-computing/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, scripts/{scaffold_research_project.py, audit_scientific_python.py}}
    ├── scientific-writing/              # Plugin 3: 学术论文架构重构与出版级图表工程
    │   ├── plugin.json · rules/AGENTS.md · agents/crucis-blind-referee.md
    │   └── skills/
    │       ├── scientific-writing/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, scripts/{compile_manuscript_metrics.py, lint_manuscript_visuals.py}}
    │       └── scientific-figures/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, resources/publication_rcparams.py, scripts/figure_asset_atlas.py}
    └── llm-review-triage/               # 独立按需插件: AI 外审意见 Area-Chair 分诊与护魂盾
        ├── plugin.json                  # (无 rules/AGENTS.md -> 插件自身 0 常驻规则文件)
        └── skills/llm-review-triage/{SKILL.md, agents/openai.yaml, test_scenarios.yaml, references/*, scripts/audit_review_and_hedging.py}
```

---

## 安装方式

### 前置依赖：`uv`
所有 12 个独立技能 Python CLI 脚本（外加 `scripts/pack_runtime.py` 运行时打包器）均采用 [PEP 723](https://peps.python.org/pep-0723/) 内联依赖声明，通过 `uv` 自动隔离运行，无需手动建虚拟环境或 `pip install`（`evidence_matrix_workflow_template.py` 专供支持 `run_workflow` 的宿主并行编排调用；跨宿主子智能体防剧透隔离参数详见 [docs/harnesses.md](./docs/harnesses.md)）：
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 一键安装到主流 Agent

```bash
git clone https://github.com/lrgthu/scientific-research-skills.git
cd scientific-research-skills

# 安装到 Google Antigravity (~/.gemini/config/plugins/) 并全局钉死（Pin）科研默认路由规则
./scripts/install.sh --target antigravity --pin-global

# 安装到 Claude Code (~/.claude/skills/)、Codex (~/.codex/skills/)、Gemini CLI (~/.gemini/skills/) 或 Cursor (~/.cursor/skills/)
./scripts/install.sh --target claude --pin-global
./scripts/install.sh --target codex
./scripts/install.sh --target gemini
./scripts/install.sh --target cursor

# 或一次性同步到全部环境、开启全局科研默认调度并自检安装状态
./scripts/install.sh --target all --pin-global
./scripts/install.sh --target all --pin-global --check
```

**Claude Code 插件市场**用户也可直接添加：
```text
/plugin marketplace add lrgthu/scientific-research-skills
```

---

## 命令行快速上手（无需任何 API Key）

`research-literature` 内置 `~/.cache/research-literature/http_cache.sqlite3` 本地持久化缓存（传 `--no-cache` 可纯内存零落盘运行）；当 Semantic Scholar 公共匿名池触发限流时，会自动无缝回退至 **OpenAlex → Crossref (DOI) → arXiv LaTeX 源码 → OpenReview API v2**。

```bash
GRAPH_CLI="plugins/research-literature/skills/scholarly-graph-audit/scripts"
WF_CLI="plugins/research-literature/skills/literature-evidence-workflow/scripts"

# 1. 从种子论文构建演进图谱并生成可交互 HTML 视图
uv run "$GRAPH_CLI/scholarly_graph.py" lineage \
  --seeds "arXiv:2305.18290" "arXiv:2203.02155" \
  --max-per-group 12 \
  --output ./literature/dpo_lineage.json

uv run "$GRAPH_CLI/render_citation_map.py" ./literature/dpo_lineage.json \
  --mode standalone \
  --output ./literature/dpo_citation_map.html

# 2. 审计论文被后续文献如何引用（含自动 arXiv .tex 源码 \cite{} 回退）及撤稿检查
uv run "$GRAPH_CLI/scholarly_graph.py" citation-audit "arXiv:2305.18290" \
  --output ./literature/dpo_audit.json
uv run "$GRAPH_CLI/scholarly_graph.py" tex-context \
  --arxiv "2305.18290" --query "ouyang" --output ./literature/dpo_tex_cites.json

# 3. 核验 references.bib 与 LaTeX 稿件：拦截幻觉/错配、检查撤稿、扫除 [?] 漏引、升级 arXiv/OpenReview 正式版
uv run "$GRAPH_CLI/scholarly_graph.py" bib-verify \
  --bib references.bib \
  --tex-dir ./manuscript \
  --output-bib references_verified.bib \
  --report ./literature/bib_report.json

# 4. 批量解包候选论文 arXiv LaTeX 源码，经结构化 JSON 抽取后按 manifest 锁死证据等级并编译 Booktabs 对比表
uv run "$WF_CLI/unpack_paper_corpus.py" --from-json ./literature/dpo_lineage.json --out-dir ./literature/corpus
uv run "$WF_CLI/compile_evidence_matrix.py" ./literature/extractions.json --manifest ./literature/corpus/corpus_manifest.json --out-dir ./literature/matrix

# 5. 一键初始化可复现科研 Python 仓库 + 静态审计数值隐患与 Google 风格违规
SCICOMP_CLI="plugins/scientific-computing/skills/scientific-computing/scripts"
uv run "$SCICOMP_CLI/scaffold_research_project.py" ./my-experiment --author "Your Lab"
uv run "$SCICOMP_CLI/audit_scientific_python.py" --strict ./my-experiment

# 6. 工作区全生命周期阶段自动探测 + 第 0 环候选 Idea 强推论/TRIZ 校验与 Alon 帕累托决策表生成
IDEATION_DIR="plugins/scientific-ideation/skills/scientific-ideation/scripts"
uv run "$IDEATION_DIR/research_status.py" . --markdown
uv run "$IDEATION_DIR/lint_research_ideas.py" --init-template ./ideation/candidate_ideas.json
uv run "$IDEATION_DIR/lint_research_ideas.py" ./ideation/candidate_ideas.json --markdown-out ./ideation/ideation_murder_board.md --strict

# 7. 独立外审意见原文/引文核查、Area-Chair 分诊（多轮传 --prev-ledger 防翻烧饼）与改稿前后中英双语 Diff 审计
TRIAGE_CLI="plugins/llm-review-triage/skills/llm-review-triage/scripts/audit_review_and_hedging.py"
uv run "$TRIAGE_CLI" verify-review ./reviews/llm_review.md --tex ./manuscript --bib references.bib --strict
uv run "$TRIAGE_CLI" init-ledger ./reviews/triage_ledger.json
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/triage_ledger.json --markdown-out ./reviews/review_triage_brief.md --strict
uv run "$TRIAGE_CLI" diff-audit ./manuscript/before.tex ./manuscript/after.tex --lock-invariants --strict

# 8. Stage 0 -> Stage 3 预注册对账、单源编译 LaTeX \Metric{...} 宏、statcheck/GRIM、图表路由与纯 PDF 盲审隔离打包
METRICS_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/compile_manuscript_metrics.py"
FIG_CLI="plugins/scientific-writing/skills/scientific-figures/scripts/figure_asset_atlas.py"
LINT_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/lint_manuscript_visuals.py"
uv run "$METRICS_CLI" init-template ./results/metrics_registry.json
uv run "$METRICS_CLI" check-prereg ./ideation/candidate_ideas.json ./results/metrics_registry.json --candidate-id idea_1_mechanism --tex ./manuscript --strict
uv run "$METRICS_CLI" compile ./results/metrics_registry.json --tex ./manuscript --tex-macros ./manuscript/generated/metrics_macros.tex --strict
uv run "$METRICS_CLI" statcheck ./manuscript --check-grim --strict
uv run "$METRICS_CLI" diff ./results/metrics_round1.json ./results/metrics_round2.json
uv run "$FIG_CLI" route --task "画一张猕猴 V4 Utah array 与人类 7T fMRI 脑编码对比的 Figure 1 范式主图"
uv run "$FIG_CLI" fig1 --query "sparse routing" --tier oral,spotlight --include-rivals --limit 5
uv run "$FIG_CLI" tikz --query "attention" --limit 5
uv run "$FIG_CLI" bioicons --query "macaque cortex" --free-only
uv run "$FIG_CLI" audit-palette --mode qualitative
uv run "$FIG_CLI" audit-render ./manuscript/figures/fig1_overview.pdf --strict
uv run "$LINT_CLI" ./manuscript --pdf ./manuscript/main.pdf --tex-log ./manuscript/main.log --stage-blind-pdf-pack ./scratch/blind_pdf_pack --strict
```

*（可选提速配置：如需在超大规模批处理下获得更高专属配额，可在 `~/.env` 中按需配置免费的 `S2_API_KEY`、`OPENALEX_API_KEY` 与 `CROSSREF_MAILTO`，脚本会自动静默读取。）*

---

## 领域知识库与官方科学插件协同路由

当环境中同时安装了领域知识库或 Google Antigravity 官方科学插件时，`GLOBAL_RESEARCH_ROUTER.md` 与各 `SKILL.md` 会自动执行无重叠分工路由：
- **`neuroscience-datasets`（神经科学数据集知识库）**：在 Stage 0 证伪实验设计、Stage 1 数据集引文核验、Stage 2 数据加载器编写及 Stage 3 脑科学绘图中自动调用 `query_kb.py`，锁死样本量、标准留出划分（如 `NSD shared1000`、`TVSD`、`FALCON`）、防混淆/防预训练泄漏红线与噪声上限（Noise Ceiling）口径。
- **`scientific-literature`（官方文献套件与交互视图）**：arXiv 论文优先由 `unpack_paper_corpus.py` 解包 `.tex` 源码，常规 `.bib`/OpenReview 核验走零成本的 `scholarly_graph.py bib-verify`；遇到非 arXiv 期刊 PDF、高清配图或 `.xlsx`/`.csv` 补充材料拆解时串联 `paper-finder` + `paper-processing`，生物医学检索联查 `pubmed-database` / `literature-search-biorxiv` / `literature-search-europepmc`，需要全文 PDF 逐句证据核查或交互式数据表导出时联动 `citation-checker`（支持宿主下打开 `citation-check-viewer`）与 `dataset-curator`（支持宿主下打开 `curated-dataset-viewer`）。
- **`genomics` · `chemistry` · `structural-biology`**：按领域自动分流基因组变异（`alphagenome-*`、`gnomad`、`clinvar`）、化学信息学（`chembl`、`pubchem`、`rdkit`、`cheminformatics-*`）及三维生物大分子可视化（支持宿主下优先调用 `biomolecular-structure-viewer` Mol\* 交互视图，`pymol` 作静态出图回退）。

---

## 方法论致谢与开源协议

本套件中的规则、工作流与代码均为 Clean-Room 原创工程实现，方法论体系致谢以下经典著作与开放学术基础设施：
- **选题品味、强推论与科研构思（Stage 0）**：John R. Platt, *"Strong Inference"* (*Science*, 1964)；Richard W. Hamming, *"You and Your Research"* (1986)；Uri Alon, *"How To Choose a Good Scientific Problem"* (*Molecular Cell*, 2009)；Zachary C. Lipton & Jacob Steinhardt, *"Troubling Trends in Machine Learning Scholarship"* (*ICML Debates*, 2018 / *ACM Queue*, 2019, `arXiv:1807.03341`)；Chenglei Si, Diyi Yang & Tatsunori Hashimoto, *"Can LLMs Generate Novel Research Ideas?"* (*ICLR*, 2025, `arXiv:2409.04109`)。
- **科学计算工程与 Python 编码规范**：Greg Wilson et al., *"Best Practices for Scientific Computing"* (*PLOS Biology*, 2014, `arXiv:1210.0530`, CC BY)；Greg Wilson et al., *"Good Enough Practices in Scientific Computing"* (*PLOS Computational Biology*, 2017, `arXiv:1609.00037`, CC BY)；Google, *[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)* (CC BY 3.0)。
- **学术叙事与句法结构**：Joshua Schimel, *Writing Science* (2012)；Margaret Cargill & Patrick O'Connor, *Writing Scientific Research Articles* (3rd ed., 2021)；Randy Olson, *Houston, We Have a Narrative: Why Science Needs Story* (2015)；George D. Gopen & Judith A. Swan, *"The Science of Scientific Writing"* (1990)。
- **图表论证检视、可视化与制表规范**：Jean-luc Doumont, *Trees, Maps, and Theorems* (2009)；Michael Alley, *The Craft of Scientific Writing* / *Presentations* (Assertion-Evidence)；Felice C. Frankel & Angela H. DePace, *Visual Strategies* (2012)；Claus O. Wilke, *Fundamentals of Data Visualization* (2019)；Nicolas P. Rougier et al., *"Ten Simple Rules for Better Figures"* (*PLOS Computational Biology*, 2014, CC BY 4.0)；Okabe & Ito 色觉安全调色板。
- **开放学术数据源**：Semantic Scholar (AI2 / SPECTER2)、OpenAlex、Crossref (Retraction Watch)、OpenReview API v2 与 arXiv（请遵守各平台 API 服务条款及所检索论文自身的版权许可）。

本项目基于 [MIT License](./LICENSE) 开源发布。
