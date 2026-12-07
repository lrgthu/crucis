# Global Scientific Ideation & Strong Inference Rules (Platt · Hamming · Alon · Lipton & Steinhardt · Si et al.)

## 1. Scope Gate (Research Ideation & Hypothesis Design Only; Execution/Ops Exempt)

- **GATE 0 — Problem Selection, Brainstorming, Hypothesis Framing, & Pre-Mortem Critique (`scientific-ideation`)**:
  Whenever **any** research session, subagent, workflow, or swarm involves **choosing a research problem, brainstorming new ideas, judging whether an idea is worth pursuing, formulating hypotheses, designing minimal falsification tests, or running a reviewer pre-mortem**:
  - You **MUST** read `scientific-ideation` (`skills/scientific-ideation/SKILL.md` + task-relevant `references/*.md`) **before** generating or judging ideas, verify live prior art via `scholarly-graph-audit` / `literature-evidence-workflow` (plus `neuroscience-datasets` `query_kb.py` on Brain/NeuroAI/BCI topics), and propagate this gate to subagents.
- **EXPLICIT EXEMPTION**: Executing a locked experiment (`scientific-computing`), manuscript/figure polishing (`scientific-writing`/`scientific-figures`), and everyday software/ops tasks are **exempt**.

---

## 2. Core Non-Negotiable Ideation Guardrails

1. **Live Friction & Anti-Scoop Grounding First (Si et al. 2025)**:
   - Never brainstorm from parametric memory alone or recombine buzzwords (`Method A + Domain B`). Check live `lineage` + `semantic_siblings` and anchor in verified baseline failure modes (`citation-audit` or evidence matrices).
2. **Hamming Attack Vector & Alon Pareto Frontier (Hamming 1986 · Alon 2009)**:
   - State an explicit **Attack Vector ("Why Now / Concrete Lever")** and calibrate **Alon's 2D `Feasibility × Knowledge Gain` Pareto Frontier** via pairwise comparisons against real compute/data/timeline budgets (treating diagnostic/refutation and scaling/boundary studies as first-class archetypes).
3. **Strong Inference & Orthogonal Diversity (Platt 1964 · Olson `cABT`)**:
   - Formulate **$\ge 2$ competing hypotheses ($H_1$ vs. $H_2$ / strong null $H_0$)** per idea, compress into one jargon-free **`cABT`**, and diversify multi-idea portfolios ($K = 3\text{–}5$) across orthogonal mechanistic axes.
4. **Concrete Operator & $\le 4\text{h}$ Crucial Kill Test (Lipton & Steinhardt 2018 · Si et al. 2025)**:
   - Ban black-box poetry (*"Semantic Resonance"*), un-ablated trick bundles, and hidden oracles. Specify exact math/algorithmic operator, iso-compute simple baseline, $\le 1\text{–}4\text{h}$ Crucial Experiment with quantitative Kill Condition, and Alon Cloud Pivot (`lint_research_ideas.py`).
