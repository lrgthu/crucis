# Anti-Sycophancy Cross-Examination & Frontier Reasoning-Critic Pathologies

Modern Large Reasoning Models (LRMs) do not fail like early short-context chatbots—they read your entire LaTeX repository, trace equation indices accurately, and write fluent, authoritative critiques. That very fluency triggers **reflexive sycophancy** in both human authors and AI coding/writing assistants (*"Oh, the reviewer raised a subtle point about non-isotropic variance—let's add a caveat and run an ablation!"*).

**Core Principle — Burden of Proof Reversal**: A generated review comment is an **unverified adversarial hypothesis**, never an authoritative ruling. You must try to **falsify the reviewer's critique first** before ever considering changing a single character of the paper.

---

## 0. Mandatory Stage-A Per-Comment Adversarial Cross-Examination

Before **any** comment is allowed into solution/response planning, interrogate it sequentially against five falsification gates:

| Gate | Critical Question to Ask Against the Reviewer | How Intimidating-Sounding LRM Critiques Fail Here |
| :--- | :--- | :--- |
| **Q1. Manuscript Fact-Check** | *Did the reviewer cite our exact equations, protocols, and Appendix accurately?* | LRM claims *"Baseline B was not tuned at matched learning rate,"* when Appendix C.2 Table 6 explicitly reports the 5-point LR grid for Baseline B. |
| **Q2. Reviewer Premise Falsification** | *Is the reviewer's own mathematical or mechanistic counter-claim actually true here?* | LRM argues *"Rank-$r$ sketching violates causal masking because SVD uses future keys,"* overlooking that our operator is a **prefix-streaming** Frequent-Directions update $S_t = \text{FD}(S_{t-1}, k_t)$ that strictly depends on $j \le t$! *(An uncritical agent would have panicked and hedged; cross-examination proves the reviewer's math wrong!)* |
| **Q3. Disclosed Scope & Genre Immunity** | *Did we already state this boundary honestly in `Limitations`, or does it violate our paper's Genre Contract?* | Paper explicitly targets single-turn diagnostic attribution; LRM demands multi-agent RL deployment benchmarks or a decorative convex toy theorem. |
| **Q4. First-Order Causal Flip Test** | *Could this realistically ($>10\%$ chance) reverse our main ranking or invalidate our mechanism?* | LRM flags floating-point accumulation order in `bfloat16` softmax reduction when our main effect size is $+38\text{ pp}$ (`10^4x` larger than numerical rounding noise). |
| **Q5. Soul & Signal-to-Cost ROI** | *Does fixing this sharpen the paper's core truth without blunting `kABT` or wasting massive compute?* | LRM asks for 5 extra datasets testing the exact same regime already proven across 4 standard benchmarks. |

> **Hard Gate Rule**: While executing Q1–Q5, **ban all solution brainstorming** (no *"we could briefly mention..."*, no *"maybe add a footnote..."*). Only comments passing **100% of Q1–Q5** receive `survives_scrutiny = true` and enter Stage B.

---

## 1. Anatomy of the Six Frontier LRM Critic Pathologies

### P1. Adversarial Limitation Weaponization (`LIMITATION_BOOMERANG`)
- **Mechanism**: When prompted to *"critique this paper like a strict top-tier reviewer,"* a reasoning model searches its context window for claims that are **provably vulnerable**. An author's own honest `Limitations` or `Scope` paragraph is a goldmine for the model's chain-of-thought: because *you* already admitted *"our exact equivalence assumes stationary noise / we evaluate up to 14B models,"* the model knows with 100% certainty that attacking non-stationary noise or 70B models cannot be factually wrong! It then elaborates a multi-paragraph technical indictment around the exact boundary you transparently reported.
- **Why Obeying It Is Toxic**: If reporting an honest limitation causes you either to run months of out-of-scope experiments or to litter the main text with apologetic disclaimers, you punish scientific honesty and turn a focused paper into an unfocused sprawl.
- **Area-Chair Rule**: **Honest external scope disclosure is a shield; internal self-contradiction NEVER is.**
  - **Valid Shield (External Scope)**: Draft claims 99% recall on 7B–14B text decoders and states in `Limitations` that 70B multimodal video LLMs are future work $\rightarrow$ **reject** demands for 70B video LLMs (`0` edits needed).
  - **Illegal Boomerang (`ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION`)**: Draft's Abstract claims a positive prescriptive method gain, while a caption/appendix table quietly admits worse-than-random / 0-parameter ties, `p_Holm = 1.00` on the primary endpoint, unstandardized `t=0` temperature asymmetry, or inverted target metrics (`I{r >= 1}`). A footnote confessing a fatal flaw does **not** rescue a falsified Abstract—accept as `DO_NOW_SUBSTANCE` or `PIVOT_GENRE_OR_THESIS`!

### P2. Test-Time Overthinking & Confounder Inflation (`OVERTHINKING_NITPICK`)
- **Mechanism**: Reasoning models trained with reinforcement learning allocate deep CoT budgets to "find flaws" and suffer from **inability to stop early on clean inputs** (*harmful overthinking*). When no first-order flaw exists, the model keeps digging into second- and third-order hypotheticals:
  - Measure-zero pathological inputs (*"What if the covariance matrix has exact multiplicity $k$ eigenvalues at initialization?"*),
  - Unbounded confounder lists (*"Did you sweep optimizer $\beta_2 \in \{0.95, 0.98, 0.999\}$ jointly with warmup schedule?"*),
  - Microscopic notation nitpicks elevated to "Major Technical Concerns."
- **Area-Chair Diagnostic**: Apply the **First-Order Flip Test**:
  > *"Is there a realistic (>10% prior probability) chance that controlling for this variable would **reverse or nullify** our primary conclusion?"*
  - If **Yes** $\rightarrow$ `DO_NOW_SUBSTANCE` (worth testing/checking!).
  - If **No** (at most shifts numbers by $O(\epsilon)$ without changing rankings or mechanism) $\rightarrow$ `REJECTED_AT_AUDIT` (**Discard as Overthinking Noise**).

### P3. Uncalibrated Effort-to-Information Asymmetry (`LOW_ROI_SCOPE_CREEP`)
- **Mechanism**: An LRM pays `0` GPU-hours to write *"It would strengthen the paper to also evaluate on video generation, RL control, and 70B pretraining from scratch."* It has zero internal cost model weighting **marginal bits of scientific insight** against **weeks of engineering/compute and manuscript dilution**.
- **Area-Chair Diagnostic**: Compute **`ROI = Marginal Falsification Power / (Compute + Prose Dilution Cost)`**. An additional experiment is worthwhile *only* when it **excludes a rival mechanistic explanation ($H_2$)** for your core thesis—never merely to pad dataset count $N \to N+3$.

### P4. Formalist Epistemic Perfectionism (`DEFENSIVE_HEDGING_TRAP`)
- **Mechanism**: Frontier models are heavily post-trained to avoid overclaiming and pass literal factuality verifiers. Consequently, they attack **scientific inductive generalization** itself: whenever you state a clean conceptual takeaway (*" Dormant-subspace sketching prevents multi-hop collapse"*), the critic demands you reduce it to a narrow, hyper-qualified empirical observation (*"On the two tested benchmarks with 8B models under RULER-32k, the proposed heuristic partially mitigates recall degradation relative to two baselines"*).
- **Why Obeying It Kills the Paper**: Science is not a court transcript of raw CSV cells (`Data`); science is `Data → Information → Knowledge → Understanding` *(Schimel)*. Stripping every generalizable mechanism statement down to a timid empirical log erases the paper's intellectual contribution.

### P5. Genre Blindness & Decorative "Mathiness" Demands (`GENRE_MISMATCH`)
- **Mechanism**: Critic prompts pull models toward a homogenized " prototypical NeurIPS/ICML checklist" (new algorithm + convergence theorem + 8 SOTA tables + scaling law + ablation grid).
  - Give it a crisp **Empirical Diagnostic / Assumption-Refutation paper**, and it demands a novel SOTA architecture.
  - Give it a clean **Systems / Algorithmic paper**, and it demands a decorative toy convex convergence bound (*spurious mathiness*, Lipton & Steinhardt 2018).
- **Area-Chair Rule**: Judge every critique strictly against the paper's **chosen Genre Contract**. Never bolt a fake toy theorem onto an empirical paper or bolt a half-baked heuristic onto a clean diagnostic study.

### P6. Multi-Round Contractive Relaxation (`RECURSIVE_SOUL_DRIFT`)
- **Mechanism**: Every round of `Draft -> LRM Critic -> Revise` applies a risk-minimizing smoothing operator:
  - **Round 1** surfaces the primary real mathematical typos, missing baseline controls, and genuine clarity gaps.
  - **Round 2** catches residual inconsistencies from Round-1 edits or cold-start pure-PDF comprehension gaps, while starting to nitpick stylistic edges.
  - **Round 3+** enters **contractive drift**: because the first-order flaws are gone, the fresh stateless critic attacks your remaining bold hooks, demands caveats on the caveats you added in Round 2, and nudges your terminology toward generic LLM-preferred phrasing.
- **Hard Stopping & Anti-Monoculture Protocol**:
  - Cap proactive full-manuscript AI review at **1 substantive round + 1 cold-start cross-family pure-PDF blind review (`--stage-blind-pdf-pack`) + 1 deterministic CLI pass**—never run 5–20 rounds of a single model family reading full source + JSON macros (which induces decimal-auditor tunnel vision and shared blind spots).
  - Enforce strict round progression: `round_index == 1` accepts surviving high-ROI substance; `round_index == 2` freezes stylistic/hedging prose and accepts **only** verifiable objective bugs (`objective_bug = true`), cold-start `COMPREHENSION_GAP` clarifications (`CLARIFY_STRUCTURALLY`), or verified fatal self-falsification pivots (`ROUND_2_NON_BUG_EDIT` / `UNGROUNDED_LATE_ROUND_PIVOT`); `round_index >= 3` enforces a **hard convergence stop** (`ROUND_3_DRIFT_RISK`), overridden **only** by `objective_bug = true`, `COMPREHENSION_GAP` in `CLARIFY_STRUCTURALLY`, or `fatal_falsification = true` / `PIVOT_GENRE_OR_THESIS`.

---

## 2. The Four High-Leverage Signals Worth Mining (`The 20% Gold`)

Frontier reasoning models *are* extraordinary at specific analytical tasks where exhaustive attention beats tired human eyes. Prioritize comments that hit these four targets:

1. **`[G1] Exact Mathematical, Dimensional, or Algorithmic Bugs`**:
   - Missing transpose/normalization factor, boundary index off-by-one, division-by-zero / `NaN` regime, theorem conclusion that requires an unstated Lipschitz/convexity condition, or subtle train-test / prompt-template leakage.
2. **`[G2] Missing Iso-Compute / Iso-Tuning Simple Baselines`**:
   - Pointing out a concrete, cheap baseline that spends the **same** test-time tokens, memory bytes, or hyperparameter trials (e.g., *"Does your 3-pass router actually beat simple best-of-3 sampling at equal latency?"*). Answering this makes the paper **dramatically stronger** against real human reviewers!
3. **`[G3] Cross-Artifact Numeric, Symbol, or Sign Contradictions`**:
   - Catching that Section 4 calls $\tau$ a temperature while Algorithm 1 uses $\tau$ as a threshold, or that Table 2's subgroup rank contradicts a generalization in Figure 3's caption.
4. **`[G4] True Reader-Expectation Bottlenecks`**:
   - Identifying a genuine logical leap between two paragraphs where an unstated step existed only in the author's head, or an acronym/notation used 2 pages before its definition.

---

## 3. Ledger Disposition Contract & Minimal 2-Round `--prev-ledger` Example

`audit_review_and_hedging.py summarize-ledger --strict` enforces three hard disposition invariants plus a cross-round `Settled / Fixed / Churn` state machine:

1. **`COMPREHENSION_GAP` Is Uncontestable (`ILLEGAL_CONTEST_OF_COMPREHENSION_GAP`)**:
   - Cold-start Step-0 (`0A`/`0B`) paraphrase misreads must set `survives_scrutiny: true` and `bucket: "CLARIFY_STRUCTURALLY"` (or `"PIVOT_GENRE_OR_THESIS"`), including in `round_index >= 2`.
2. **In-Manuscript Anchor Required on Every Rejection (`UNANCHORED_CONTEST_REJECTION`)**:
   - Any rejected/ignored/contested critique (`bucket` in `{"REJECTED_AT_AUDIT", "IGNORE_OVERTHINKING"}` or `disposition: "CONTEST"`) requires a concrete `manuscript_evidence_anchor` citing an in-paper locator (`Section 3.2`, `Eq. (4)`, `Table S2`, `Fig. 2b`, `Line 148`).
3. **Out-of-Manuscript Facts & Cross-Round Flip-Flops Escalate (`ESCALATE_TO_AUTHOR`)**:
   - When refuting evidence lives only in local training logs or when Round 2 demands undoing a Round-1 fix (`CROSS_ROUND_CHURN_DETECTED`), set `bucket: "ESCALATE_TO_AUTHOR"` and state an explicit decision question (`?` or `whether ...`) in `planned_action`.

### Minimal Runnable 2-Round Ledger Pair (`--prev-ledger`)
Link comments across rounds via `prior_comment_id` (explicit ID in prior round), shared `scope_locus` (`"Section 4.1 / Table 2"`), or preserved comment `id` (`"C1"`):

```json
{
  "round_1_comment": {
    "id": "C1",
    "scope_locus": "Table 2 / Baseline Grid",
    "summary": "Add matched 5-point LR sweep for SnapKV in Table 2.",
    "critical_audit": {
      "manuscript_fact_check": "Verified Table 2 used default LR for SnapKV.",
      "premise_validity_challenge": "Premise holds; fair iso-tuning requires matched LR grid.",
      "first_order_impact": "Could shift baseline recall by 2-4 pp.",
      "survives_scrutiny": true
    },
    "pathology_tag": "NONE_GENUINE_ISSUE",
    "objective_bug": true,
    "bucket": "DO_NOW_SUBSTANCE",
    "planned_action": "Run 5-point LR grid for SnapKV and update Table 2."
  },
  "round_2_flip_flop_comment": {
    "id": "C1_r2",
    "prior_comment_id": "C1",
    "scope_locus": "Table 2 / Baseline Grid",
    "summary": "Remove the tuned SnapKV grid and revert Table 2 to author defaults.",
    "critical_audit": {
      "manuscript_fact_check": "Table 2 reports tuned SnapKV per Round-1 fix C1.",
      "premise_validity_challenge": "Reverting tuned baseline contradicts Round-1 C1.",
      "first_order_impact": "Creates cross-round revision churn.",
      "survives_scrutiny": false
    },
    "pathology_tag": "GENRE_MISMATCH",
    "manuscript_evidence_anchor": "Section 4.1, Table 2 caption",
    "bucket": "ESCALATE_TO_AUTHOR",
    "planned_action": "Confirm whether to keep the Round-1 iso-tuned SnapKV grid in Table 2 and report default-LR numbers in Table S2?"
  }
}
```
