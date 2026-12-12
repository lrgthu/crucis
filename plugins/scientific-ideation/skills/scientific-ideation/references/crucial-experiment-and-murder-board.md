# Crucial Experiment Design, Reviewer Murder Board & Cloud Pivot Protocol

Operationalizes the transition from **Stage 0 (`scientific-ideation`)** to **Stage 2 (`scientific-computing`)**, ensuring weak ideas die in hours rather than months, and unexpected empirical findings turn into clean discoveries rather than dead ends.

---

## 1. The 1–4 Hour Crucial Experiment (*Experimentum Crucis*)

Before writing any multi-GPU training pipeline, distill a **minimal falsification experiment** executable in **$\le 1\text{–}4$ hours** (e.g., on local Apple Silicon MPS/MLX, CPU analytical synthetic regime, or a single GPU):

### Mandatory 6-Field Crucial Experiment Contract

1. **Micro-Setup / Toy Oracle**:
   - Construct the smallest controlled setting where the bottleneck provably occurs (e.g., synthetic linear/Gaussian/Markov ground truth with closed-form Bayes optimal score, or a 500-example stratified diagnostic slice of a real benchmark).
2. **Competing Predictions Table**:
   - Explicitly write what $H_1$ predicts vs. what $H_2$ / $H_0$ predicts on the exact same plot or metric.
3. **Iso-Compute / Iso-Tuning Simple Baseline**:
   - Match FLOPs, parameter count, context tokens, and random-search hyperparameter budget fairly (preventing Melis et al.'s hyperparameter illusion).
4. **Two Concrete Test-Case Walkthroughs (`Si et al. Appendix B`)**:
   - **Example 1 (Baseline Failure)**: Concrete input instance where and why the baseline fails.
   - **Example 2 (Mechanism Resolution)**: Exact intermediate trace showing how the proposed operator resolves that failure without an oracle cheat.
5. **Quantitative Kill Condition (Pre-Registered Falsification Threshold)**:
   - State an unambiguous stop rule: *"If `Method` improves `<metric>` by `< delta` over `Compute-Matched Baseline` (or if diagnostic correlation `r < 0.3`), **falsify $H_1$ and trigger the Cloud Pivot** rather than hacking hyperparameters."*
6. **Wall-Clock & Hardware Target**:
   - Explicit runtime budget (e.g., `20 min on laptop CPU/MPS` or `1.5 hr on 1x workstation/cloud GPU`).

---

## 2. Adversarial Reviewer "Murder Board" (Pre-Mortem Before Coding)

Simulate an uncompromising Area Chair + 3 specialist reviewers *before* writing code. Every candidate idea must survive four hostile attacks:

1. **The Scoop / Prior-Art Attack**:
   - *"Isn't this already done in [Frontier Paper X] from 4 months ago under a different name?"*
   - **Defense required**: Cite verified `arXiv`/`DOI` neighbors from `scholarly_graph.py lineage` and state the exact mathematical/regime delta.
2. **The Trivial Baseline Attack**:
   - *"Why not just increase temperature / run best-of-$N$ / tune weight decay / use a linear probe on existing features?"*
   - **Defense required**: Include that exact trivial baseline in the Crucial Experiment!
3. **The Narrow-Regime / Toy-Only Attack**:
   - *"Even if this works on synthetic setup X, why wouldn't it vanish on real noisy distributions?"*
   - **Defense required**: Pair the 1-hour synthetic oracle check with a concrete Phase-2 real-dataset validation path.
4. **The Confounder / Cost Attack**:
   - *"Your method adds 2.4× memory or 3× wall-clock latency—is it Pareto-superior at equal latency?"*
   - **Defense required**: Commit to plotting a **2D Pareto curve (Quality vs. Wall-Clock Latency / FLOPs / Memory)** rather than single-column accuracy tables.

---

## 3. Uri Alon's Cloud Pivot Plan ($A \to \text{Cloud} \to C$)

In real frontier research, initial hypothesis $B$ fails $>60\%$ of the time when entering **The Cloud** *(Alon, 2009)*. Panic and patchwork trick-stacking happen when researchers have no pre-planned $C$:

```text
Textbook Illusion:   Start (A) ──────────────────────────────► Intended Method Works (B)

Frontier Reality:    Start (A) ──► [The Cloud: B Refuted!] ──► Pivot Discovery (C)
```

Every candidate idea card **must** pre-register its **Cloud Pivot ($C$)**:
- **If $H_1$ fails because $H_2$ turns out to be the true bottleneck**: Pivot immediately to testing/solving $H_2$, using the clean Crucial Experiment negative result on $H_1$ as **Section 3 Motivating Diagnostic Evidence** (*"Contrary to natural intuition $H_1$, controlled intervention reveals..."* — an **Assumption-Refutation `ABT`** in `scientific-writing`!).
- **If the proposed mechanism matches (but does not beat) the simple iso-compute baseline**: Pivot to a **Clean Simplification / Strong-Baseline Audit** if existing complex SOTA methods *also* fail to beat that properly tuned iso-compute baseline!

---

## 4. Schema Contract for `scripts/lint_research_ideas.py`

Scaffold a complete valid starter file directly via:
```bash
uv run "<SKILL_DIR>/scripts/lint_research_ideas.py" --init-template ./ideation/ideas_spec.json
```
Stage 0 accepts either an outcome threshold or a valid structured predicate. A sample size, time limit or compute budget alone cannot falsify the hypothesis. Supply a structured predicate for Stage 3, where `check-prereg` requires the same `metric_id` in the registry. Candidates with validation errors cannot affect Pareto tiers. A strict failure writes JSON findings and leaves any previous Markdown brief untouched.

The following fields are checked by `--strict`.

| JSON Path | Type & Hard Validation Contract | How the 6-Field Kill Test & Murder Board Map Here |
| :--- | :--- | :--- |
| `topic` | Non-empty `str` (`--init-template` emits a compliant KV-cache reference exemplar and refuses to overwrite existing files without `--force`) | Scope of the problem exploration |
| `constraints` | `compute_budget` (`str`), `max_crucial_test_hours` (`0 < h <= 24`, `>4h` warns `RELAXED_CRUCIAL_HOUR_BUDGET`), optional `weekly_focus_hours`, `target_venue` (`str`) | Hardware & wall-clock envelope (Field 6) |
| `id`, `title`, `archetype` | Unique `str` ID/title; `archetype` in 7 valid genres (`prescriptive_method`, `algorithmic_mechanism`, `diagnostic_refutation`, `benchmark_audit`, `exact_simplification`, `scaling_or_boundary_law`, `systems_or_regime_shift`) | Maps directly to Stage-3 `paper_genre` on Cloud Pivot |
| `c_abt`, `attack_vector` | Ordered `[AND] -> [BUT] -> [THEREFORE]` logic; zero anthropomorphic/suitcase buzzwords | Hamming lever + Scoop/Confounder Murder-Board defense |
| `competing_hypotheses` | `>= 2` distinct non-empty strings ($H_1$ vs. $H_2 / H_0$) | Competing predictions fork (Field 2) |
| `false_compromise_targeted`, `secondary_liabilities` | Prescriptive archetypes state `"Parameter X vs. Parameter Y"` (only `diagnostic_refutation` and `scaling_or_boundary_law` may use `"No false compromise detected"`) + honest `secondary_liabilities` (`>=10` chars) | TRIZ trade-off resolution vs. invariant honesty |
| `proposed_operator`, `compute_matched_baseline` | Concrete math/algorithmic operator (`>=20` chars) + matched-budget trivial baseline (`>=20` chars) | Micro-setup & Trivial-Baseline defense (Fields 1, 3, 4) |
| `verified_prior_art`, `scoop_window_months` | Live `arXiv:...`, `10....`, `oa:W...` / `https://openalex.org/works/W...`, 40-hex `s2:...`, `openreview:...`, `pmid:...`, or `PMCID:PMC...`; `scoop_window_months > 0` | Anti-scoop grounding (`scholarly_graph.py` / `unpack_paper_corpus.py`) |
| `crucial_experiment` | `setup`, `metric`, outcome-bound `kill_condition` such as `recall gain < 5 pp` or structured `kill_criteria` (`metric_id`, `operator`, `threshold`), `estimated_hours <= max_crucial_test_hours` | Falsification protocol & Stage-3 executable pre-reg stop rule (Fields 1–6) |
| `cloud_pivot_plan`, `scores` | Concrete fallback discovery $C$ (`>=20` chars, zero buzzword slop); `knowledge_gain`, `feasibility`, `attack_clarity`, `scoop_safety` in `[1, 10]` | Alon $A \to \text{Cloud} \to C$ pivot & 2D Pareto frontier (`LOW_GAIN_COMMODITY_IDEA` if `feasibility >= 8` & `knowledge_gain <= 4`) |

### Minimal Discriminating Crucial-Experiment Example ($H_1$ vs. $H_2$)
- **$H_1$ (Dormant High-Frequency Key Collapse)**: Dropping low-initial-attention keys erases dormant retrieval anchors; a rank-16 Frequent-Directions key sketch recovers `>=95%` 2-hop recall at `16%` KV budget.
- **$H_2$ (Recency Window Artifact)**: Errors come purely from local window truncation; matching the `16%` budget with strided recency + sink tokens matches or beats rank-16 sketching (`Delta recall < +3.0 pp`).
- **Kill Condition**: *"If rank-16 sketching improves 64k 2-hop passkey recall by `< +3.0` percentage points over iso-memory strided sink+recency (`1.2h` on `1x GPU`, `500` probes), falsify $H_1$ and pivot to `diagnostic_refutation`."*
