# Global Scientific Ideation & Strong Inference Rules (Platt · Hamming · Alon · Lipton & Steinhardt · Si et al.)

## 1. Scope Gate (Research Ideation & Hypothesis Design Only; Execution/Ops Exempt)

- **GATE 0 — Problem Selection, Brainstorming, Hypothesis Framing, & Pre-Mortem Critique (`scientific-ideation`)**:
  Whenever **any** research session, subagent, workflow, or swarm involves **choosing a research problem, brainstorming new ideas, judging whether an idea is worth pursuing, formulating hypotheses, designing minimal falsification tests, or running a reviewer pre-mortem**:
  - You **MUST** read `scientific-ideation` (`skills/scientific-ideation/SKILL.md` + relevant `references/*.md`) **before** generating or judging ideas, chain into `scholarly-graph-audit` / `literature-evidence-workflow` to verify live prior art (plus `neuroscience-datasets` `query_kb.py` on Brain/NeuroAI/BCI topics), and propagate this gate to subagents.
- **EXPLICIT EXEMPTION**: Pure execution of a locked experiment (`scientific-computing`), pure manuscript/figure polishing (`scientific-writing`/`scientific-figures`), and everyday software/ops tasks are **exempt**.

---

## 2. Core Non-Negotiable Scientific Ideation Guardrails

1. **Zero Armchair Brainstorming — Live Friction & Anti-Scoop Grounding First (Si et al. 2025)**:
   - **Never** invent ideas from parametric memory alone or mash up trendy buzzwords (`Method A + Domain B`) without causal bottleneck grounding. Verify the live frontier (`scholarly_graph.py lineage` + `semantic_siblings` scoop check) and anchor in **verified baseline failure modes** (`citation-audit` contrasting contexts or assumption matrices).
2. **Hamming Attack Vector & Alon Pareto Frontier (Hamming 1986 · Alon 2009)**:
   - State an explicit **Attack Vector ("Why Now / Concrete Lever")** making a previously blocked bottleneck tractable now, and rank candidates on **Alon's 2D `Feasibility × Knowledge Gain` Pareto Frontier** calibrated to real compute/data/timeline (pruning Hard + Low-Gain traps; treating diagnostic/refutation and scaling/boundary studies as first-class archetypes).
3. **Strong Inference & Orthogonal Diversity (Platt 1964 · Olson `cABT`)**:
   - Formulate **$\ge 2$ competing mechanistic hypotheses ($H_1$ vs. $H_2$ / strong null $H_0$)** per idea, compress into one jargon-free **`cABT`** (`Agreement [AND] → Sharp Bottleneck [BUT] → Falsifiable Mechanism [THEREFORE]`), and force multi-idea portfolios ($K = 3\text{–}5$) onto **orthogonal mechanistic axes**.
4. **Anti-Slop Concrete Operator & $\le 4\text{h}$ Crucial Kill Test (Lipton & Steinhardt 2018 · Si et al. 2025)**:
   - Ban black-box poetry (*"Semantic Resonance"*), bundle-of-tricks soups, and hidden oracles. Specify **(a) exact math/algorithmic operator**, **(b) iso-compute/tuning-matched simple baseline**, **(c) $\le 1\text{–}4\text{h}$ Crucial Experiment with quantitative Kill Condition**, and **(d) Alon Cloud Pivot ($A \to \text{Cloud} \to C$)** (`lint_research_ideas.py`).
