# Macro Structure, ABT Narrative Spectrum, Sections, Proposals, Rebuttals & Talks

Distilled from Joshua Schimel's *Writing Science* (2012) and Randy Olson's *Houston, We Have a Narrative: Why Science Needs Story* (2015), integrated with Gopen & Swan (1990).

---

## 1. The Scientific Storytelling Chain (`Data → Understanding`), Dobzhansky Theme & `Agon`

Raw results never speak for themselves (*"Truths cannot walk on their own legs"*). Scientific communication moves rightward along a four-stage chain (five for public/applied audiences):

```text
Data ──► Information ──► Knowledge ──► Understanding (──► Application)
```

- **Data**: Raw instrument readings, logs, or benchmark tables (interpretable only by specialists).
- **Information**: Processed facts or empirical patterns extracted from data (`"Model A outperforms Model B by 4.2% on long-context tasks"`).
- **Knowledge**: Mechanistic models, syntheses, or testable theories explaining *how* and *why* the system works (`"why attention-sink dynamics govern long-context degradation"`).
- **Understanding**: Broader insight into how that model explains larger phenomena and reshapes future questions.
- **Application** *(Public, Clinical, Engineering, & Policy)*: Concrete real-world decisions or capabilities unlocked by that understanding.

### Bottom-Up Discovery, Top-Down Telling
1. **Never impose `PLOT` on your characters**: Listen to both primary trends and anomalies before choosing a thesis.
2. **Singularity ("Power of One")**: Explore alternative mechanisms thoroughly, then pare away tangents to tell **one singular core story** top-down. Reader retention collapses when papers juggle competing storylines.
3. **The Dobzhansky Core-Theme Template (Olson Ch. 6)**:
   > **`"Nothing in [system / dataset / anomalies] makes sense except in the light of [core unifying mechanism / governing variable]."`**
   Passing this test prevents Bernard Forscher's *"Chaos in the Brickyard"* (piling ablation bricks without an explanatory edifice) and answers the reviewer's `#1` question: **`"Why should we care?"`**
4. **Novelty Audit**: Old question + new dataset/architecture = **Information** (incremental); new question exposing *where/why* dogma breaks = **Knowledge & Understanding**.
5. **Epistemic Integrity (`Agon`) & Reframing Null / Boundary Results (`Archplot` vs. `Miniplot`, Olson Ch. 11–14)**:
   - Narrative is value-free logical contest (Greek **`agon`**), never embellishing noisy data into a false-positive **`Archplot`**.
   - Rigorous **null results** and **regime-dependent boundaries** (`Miniplot`) suffer file-drawer bias only when written as flat `AAA` (`"We tested X and found p = 0.42"`). Anchor them in an active **Assumption-Refutation** or **Precedent-Contrast `ABT`**:
     - *Assumption-Refutation*: `"Alignment pipelines assume reward-margin scaling monotonically improves reasoning [AND], BUT sweeps across four model families show <0.2% Δ once KL drift exceeds 0.15 nats [BUT], THEREFORE compute must shift to reference-policy regularization [THEREFORE]."`
     - *Precedent-Contrast*: `"Mechanism M solved bottleneck X in dense vision backbones [AND], BUT collapses under sparse autoregressive routing [BUT], THEREFORE we isolate how sparsity inverts gradient flow [THEREFORE]."`

---

## 2. Making Ideas Sticky: `SUCCES` in Science

| Factor | Scientific Meaning | Pitfall to Avoid |
| :--- | :--- | :--- |
| **S — Simple** | Distill the core essence of a complex system into a compact principle, equation, or model (*"Simplicity is the ultimate sophistication"*, never "dumbed down"). | **Simplistic**: Dodging complexity, overstating claims, or reporting unanalyzed `"inconsistency"` instead of finding the governing variable. |
| **U — Unexpected** | Highlight a concrete **Knowledge Gap** or anomaly (`BUT`) bounded by existing knowledge to spark curiosity. | Reinforcing textbook dogma or claiming `"little is known"` without specifying the exact unknown. |
| **C — Concrete** | **Power of Specifics**: Ground claims in tangible mechanisms, specific failure cases, and exact numbers across Clark's **Ladder of Abstraction**. | Floating in specialist buzzwords and vague generalities (`"improves performance across settings"`). |
| **C — Credible** | Unbroken chain: fair citations → transparent methods → concrete data + honest statistics → conclusions bounded by the method's resolution. | Overselling, confirmation bias, or false-positive press-release hype. |
| **E — Emotional** | Engage authentic scientific emotions: **Curiosity** (via a sharp question) and **Excitement** (by resolving it—turning reviewers into advocates). | Appealing to trivia accumulation (`AAA` data dumps) or artificial melodrama. |
| **S — Stories** | Package arguments and experimental modules into discrete, self-contained **nested `ABT` / `OCAR` arcs** threaded in series. | Presenting an undifferentiated chronological lab log (`"and then we ran..."`). |

---

## 3. Macro Structures (`OCAR`, `ABDCE`, `LDR`, `LD`), The Fractal `ABT` Engine & Narrative Spectrum

### A. Unifying `OCAR`, `IMRaD`, `"They Say / I Say"`, & Hegelian `ABT`
Across millennia—from Aristotle and Hegel (`Thesis → Antithesis → Synthesis`) to `IMRaD` (`Intro → Methods & Results → Discussion`), Graff & Birkenstein (`They Say → I Say`), Barbara Minto (`Situation → Complication → Resolution`), and Schimel (`OCAR`)—effective scientific narrative runs on a single fractal **3-part DNA (`ABT` — Olson Ch. 7)**:

```text
[AND] Agreement / Setup        ──► Opening ("Ordinary World" / Shared Facts / "They Say")
[BUT] Single Contradiction     ──► Funnel Gap & Challenge (Anomaly / Conflict / Inciting Question)
[THEREFORE] Consequence        ──► Action & Resolution (Investigation / Synthesis / Upgraded Understanding)
```

### B. The Narrative Spectrum Diagnostic (`AAA` ↔ `ABT` ↔ `DHY`, Olson Ch. 7 & Ch. 9)

Place every draft abstract, introduction, section, or talk script on the **Narrative Spectrum**:

| Mode | Structural Signature | Cognitive Effect on Reviewers | How to Fix |
| :--- | :--- | :--- | :--- |
| **`AAA` (*And, And, And*)** — Non-Narrative | `"X happens, AND Y happens, AND we measured Z, AND we also ablated W..."` Zero central contradiction. | **Boring & Exhausting**: Forces the reader to invent the story or misinterpret why the facts matter. | Find the single tension (`BUT`) via the Dobzhansky test; subordinate supporting facts under `1–2` setup beats and drive toward `THEREFORE`. |
| **`ABT` (*And, But, Therefore*)** — Optimal Singular Narrative | `1–2` `AND` setup statements → **1 decisive `BUT` turn** → forward `THEREFORE` action & resolution. | **Engaging & Unifying**: Synchronizes reader focus on a single clear problem–solution trajectory. | **Scaffolding Rule**: Once the triad stands firm, vary or remove the literal words *and / but / therefore* using natural academic transitions! |
| **`DHY` (*Despite, However, Yet*)** — Overly Narrative | Firing `3+` contradiction turns in rapid succession (`Despite... However... Yet...`), opening Sentence 1 with `However` before setup, or dumping `We measured...` before any context. | **Confusing**: Whiplashes readers in 3–4 competing directions (~50% of academic abstracts fail here!). | Collapse competing micro-caveats into **one** primary `BUT` gap in the abstract/opening; move secondary nuances to `Methods` / `Discussion` (`"But, yes"`). |

- **Interchangeable `ABT` Scaffolding Lexicon (Remove or Vary Once Structure Stands)**:
  - **Agreement (`AND`)**: *also, similarly, likewise, moreover, furthermore, in addition, equally*.
  - **Contradiction (`BUT`)**: *however, yet, despite, although, whereas, instead, conversely, rather, nevertheless* (or concrete failure verbs: *fails, degrades, collapses, erases, remains unsolved*).
  - **Consequence (`THEREFORE`)**: *thus, consequently, hence, so, as a result, accordingly, for this reason, to address/determine this*.

### C. Goldilocks 3-Step `ABT` Calibration (`iABT → cABT → kABT`, Olson Ch. 7)

1. **`iABT` (Informational — All Facts)**: One unconstrained `AND / BUT / THEREFORE` sentence packing methods, regimes, and findings.
2. **`cABT` (Conversational — Jargon-Free Logic Test)**: Strip 100% of technical nouns/metrics until bare problem-solving logic remains (if no sensible `cABT` exists, the story lacks a coherent core!).
3. **`kABT` (Keeper — ~`250–350` Chars)**: Add back *only* indispensable domain specifics:
   - *`iABT`*: *Transformers cache KV states AND eviction drops low-attention tokens, BUT retrieval heads dynamically attend to tokens with near-zero early attention, collapsing recall past 64k, THEREFORE we project keys into a low-rank spectral sketch within a 16% budget.*
   - *`cABT`*: *We keep past records to work fast AND usually discard items ignored early on, BUT crucial clues often look unimportant until much later, THEREFORE we retain a compact distinguishing signature of every item instead of discarding it.*
   - *`kABT`*: *Standard KV eviction drops low-initial-attention tokens, **but** dormant retrieval cues routinely reactivate tens of thousands of tokens later; **consequently**, spectral key sketching preserves full 128k recall within a 16% cache budget.*

### D. Selecting Macro Structure by Audience Patience

1. **`OCAR` (Slowest — Specialist Journals)**: `Opening → Funnel → Challenge` (Intro), `Action` (Methods, Results, Discussion), `Resolution` (Conclusions).
   - **Telegraphed `OCAR`** *(ML/CS Conferences: NeurIPS, ICML, ICLR, CVPR, ACL & Biomedical)*: Full `O → C` Intro (`ABT` arc) ending with a crisp `"In this paper, we show / make three contributions..."` preview, closing with full `R`.
2. **`ABDCE` (Fast — Grant Proposals: NSF, NIH, DOE, DARPA)**: `Action/Hook` (Dobzhansky stakes + `kABT` in pages 1–2) → `Background` → `Development` (Aims/work packages) → `Climax` (integration) → `Ending` (mandatory ~0.5-page synthesis Resolution).
3. **`LDR` (Faster — *Nature*/*Science*/*PNAS*, Abstracts, Public Articles)**: `Lead` (`O + C + headline kABT`) → `Development` → `Resolution`.
4. **`LD` (Fastest — Inverted Pyramid)**: Point in Sentence 1–2 + details (Methods subsections, Results paragraphs, Right-Opening sentences, policy briefs; *never* use bare `LD` without `R` for whole papers/proposals).

### E. The Hourglass Width Rule

```text
  \‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾/   Opening (Wide: targets intended community)
    \           /     Funnel  (Narrows via single BUT Knowledge Gap)
      |=======|       Challenge (Neck: specific questions/hypotheses)
      |       |       Action: Methods & Results (Nested ABT pillars)
    /           \     Discussion (Widens via synthesis & implications)
  /_______________\   Resolution (MUST match Opening width!)
```

- **`Opening > Resolution`**: Overpromising / bait-and-switch.
- **`Opening < Resolution`**: Underselling (broad readers quit at Sentence 1).
- **`Opening == Resolution`**: On target (use a brisk **Two-Step Opening** within Paragraph 1 when bridging a broad panel to a specific mechanism).

---

## 4. Section-by-Section Engineering Rules

### A. The Opening
Accomplish three goals in the opening power position: **(1) define the driving problem, (2) introduce the central characters, and (3) signal the target audience.**
- **Master's Pawn-Push vs. Queen-Launch**:
  - *Master's Pawn-Push*: A deliberate positioning sentence (`AND` setup) placing the bridge character in its Stress position so Sentence 2 narrows immediately (*"Mountain range relief reflects a dynamic tug-of-war between tectonic uplift and bedrock erosion. Channel incision governs the pace of that erosion..."*). Never write an empty beginner's platitude!
  - *Queen-Launch*: Dive straight into tension, anomaly, or contrast in Sentence 1 (mandatory for *Nature*/*Science* and grant proposals—ensure shared context + contrast coexist inside Sentence 1 rather than starting with a dangling `"However,"`!).
- **Two-Step Opening (Interdisciplinary / Review Panels)**:
  - Step 1: Open with a schema shared by the entire panel/readership (e.g., scaling laws for an ML area chair; ecosystem carbon flux for an ecology panel).
  - Step 2: Pivot briskly within 2–4 sentences (quick like the dance!) to your specific mechanism.
- **Tailor to Agency / Venue Mission**: Match the opening character to the funder or journal (fundamental mechanism for basic-science panels vs. societal/engineering bottleneck for mission-driven agencies).
- **Kill Misdirection & No-Direction**:
  - *Misdirection*: Discussing Mechanism A for a whole paragraph and ambushing Paragraph 2 with `"However, Mechanism B also..."` → fix with an umbrella positioning lead (`"X governs Y via two distinct pathways..."`).
  - *No Direction*: Delete textbook warm-up paragraphs until you hit where the real story starts.

### B. The Funnel: Connecting `O` and `C`
An Introduction is **not** a literature review:
- **Literature Review = Solid Wall** (`AAA` summary of everything known about a topic).
- **Introduction = Hole in the Wall** (`AND` boundaries citing prior work *solely* to define the exact `BUT` Knowledge Gap and prove why answering `C` resolves `O`).
- **Three Mandatory Funnel Diagnostics**:
  1. **Ban `"Little is known about X"`**: Factually dubious and linguistically fuzzy. State **concretely** the missing regime, scale, or mechanism (`"Zero studies have characterized rate constant k1 below 240 K, where secondary pathways dominate"`).
  2. **Ban the "Bizzwidget" Fallacy**: Never pitch your architecture, theory, or tool before establishing the concrete problem and why existing approaches fail (**to sell a solution, first sell the problem**).
  3. **Ban `"Smith (2003) found X"` Researcher-Subject Lists**: Make natural/computational phenomena the grammatical Subject (`"X occurs [cite]"`), *except* when contrasting rival camps (`"While Camp A argues X, Camp B demonstrates Y"`).
  4. **Ban Naive-Strawman-First & Abstract-Only Novelty Illusions**: Never open your technical pitch by inventing a naive strawman of your own and patching it (makes even strong work look like a low-score incremental patch), and never hide a clean, simple operator behind vague abstract buzzwords without stating its concrete mechanism in the Introduction.
  5. **`Introduction-Twice` & `>50%` Crisis Compression Diagnostic**: Treat any pre-experiment `Draft 0` Introduction purely as disposable design scaffolding—once real empirical boundaries emerge, rewrite the Introduction clean-slate from scratch. Requiring `>50%` text deletion during late revision signals a fundamental narrative-identity shift (**trigger `Tier-3` Holistic Reconstruction**).

### C. The Challenge (`THEREFORE` Launchpad)
- **Questions First, Objectives Second**: Never write `"Our objectives were to measure A and compare B"` (`"we did Y"` without `"to learn X"`).
- **Canonical Template**:
  > `"To determine/test [Question or falsifiable Hypothesis X], we evaluated/measured/constructed [Approach & specific Objectives Y]."`
- **Questions vs. Hypotheses**: Use a formal hypothesis when testing whether a causal mechanism exists; keep a direct question when quantifying an unknown rate, regime, or scaling law.
- **Intellectual Ordering**: Place primary intellectual questions **first** (with strong verbs) and methodological calibration/validation **second**—never order goals chronologically just because calibration ran first!

### D. Action: Methods, Nested `ABT` Results, Benchmark Genre, Visual Symbiosis, & Stats
- **Methods (`LD` + Pipeline-Sketch 1:1 Module Triad)**:
  - Sketch the technical pipeline figure *first* and map `Section 3.1..3.K` 1-to-1 to its load-bearing modules (using **assertion-style `So-What` subsection headings** where helpful).
  - Build each module subsection on the **3-Element Triad**: **(1) Problem-Driven Motivation** (including the **`Negative-Result "Why" Move`** explaining why simpler linear/naive alternatives fail), **(2) Concrete Forward Design** (`Data Structure / Representation` $\to$ strict `Input → Step 1 → Step 2 → Output` execution), and **(3) Measurable Technical Advantage & Primary Trade-Off Knob**.
- **Benchmark / Dataset & Evaluation Paper Archetype (NeurIPS E&D / ICLR Track)**:
  - Benchmark papers win via **exposing an unmeasured capability blind spot + reproducible scalable construction + diagnostic insight**—not bolted-on toy heuristics:
    1. **Construction Paradigm**: Anchor in **Reverse Synthesis** (synthesize from exact ground-truth structures first so labels are unambiguous by construction), **Controlled Severity-Gradient Injection**, or **Multi-Stage Expert QC** (reporting inter-annotator agreement $\kappa$ / ICC). Annotate **exact sample-attrition counts** (`N_raw → QC gate → N_final`) directly on the construction pipeline figure arrows.
    2. **4-Way Contamination & Difficulty Calibration**: Audit pretraining overlap, **Contamination Laundering** (synthetic items distilled from an already-contaminated frontier LLM!), template memorization, and **hardest-subset calibration** (frontier models `<10%` on the hardest tier at release so the benchmark does not saturate immediately); ship valid **Croissant** metadata when targeting dataset tracks.
    3. **Disaggregated Evaluation & `Finding X.` Takeaways**: Pair leaderboard tables with **Honest Disaggregation** (where models excel vs. collapse) and close each RQ subsection with a bold **`Finding N.`** callout box stating the counter-intuitive empirical law, concrete effect size, and forward implication.
- **Nested `ABT` Results & Inculcation (Not Repetition)**:
  - Strictly separate **Data** (first) → **Inference** (direct logical deduction from data) → **Interpretation** (broader synthesis).
  - Avoid turning Results into an `AAA` chronological lab log (`"Next we ran ablation 2, and next we tested dataset 3"`). Structure each subsection as a **nested mini-`ABT`** (`Expectation/Question [AND] → Critical Observation/Contrast [BUT] → Mechanistic Takeaway [THEREFORE]`) that illuminates your Dobzhansky core theme from an orthogonal angle (**inculcation** $\neq$ monotonous repetition).
- **Prose ⇄ Visual Symbiosis** (full 5-Gate rules in [`figure-table-assertion-evidence-audit.md`](../../scientific-figures/references/figure-table-assertion-evidence-audit.md)):
  1. **Zero Table-Echoing**: Synthesize point-first effect sizes (`"Spectral gating improved accuracy by 3.2–4.1 pp across all three benchmarks (Table 1)"`) instead of reciting cells row-by-row.
  2. **Finding in Topic**: Write `"Cortical rank collapsed within 40 ms of onset (Fig. 2b)"`—ban `"Figure 2 shows..."` on empirical results (*reserve `"Figure 1 illustrates..."` strictly for conceptual architecture/pipeline schematics*).
  3. **Order & Symbol Lock**: Cite 100% of figures, sub-panels, and tables in appearance order (`lint_manuscript_visuals.py`), placing baselines/context on the **left** and new discoveries/$\Delta$s on the **right**, with identical symbols across prose, equations, legends, and headers.
- **Statistics and Stories (Effect Size > $p$-Value)**:
  - Lead with **effect sizes, magnitudes, and variance explained ($R^2$, fold-change, $\Delta$)**; use $p$-values/CIs for credibility. **Never** write bare `"significantly increased (p < 0.05)"` or Type-II-blind `"no effect (p > 0.05)"`:
    - *Strong & clear*: `"Thermal annealing increased carrier mobility 3.4-fold (95% CI [2.9, 3.9], p = 0.002)."`
    - *Small & consistent*: `"Regularization improved validation accuracy by only 0.6 percentage points, though consistently across seeds (p = 0.01)."`
    - *Large & noisy*: `"Peak throughput averaged 2.1-fold higher under bursty load, but high tail variance precluded firm separation (p = 0.08)."`
    - *Weak noisy fit*: `"Token frequency weakly tracked gradient norm (R^2 = 0.09, p < 0.001)."`
- **Discussion Structure**: Build as an independent **`LDR`** or **`OCAR`** arc synthesizing across experimental pillars.

### E. The Resolution
- **Walk Backward Through `OCAR` (`A → C → O`)**: (1) Synopsize the core finding (`A`), (2) synthesize the conceptual model (`C`), and (3) widen to the Opening's exact Hourglass width (`O`). Ending with a question works *only* when posing a **concrete new frontier question born directly from your results**.
- **Ban the 3 Resolution Killers**:
  1. **Weak**: `"These findings may provide new insights into..."` without stating *what* the insight is.
  2. **Distracting**: Ending with textbook truisms or **surprise topics** absent from the Opening (weave late discoveries back into the Opening!).
  3. **Undermining**: Ending with `"More research is needed"` or trailing clinical/scaling caveats (flip caveats early via `"But, yes"`).
- **Proposal Resolutions**: Always reserve a final ~0.5-page synthesis paragraph reiterating the big problem, how your aims integrate to solve it, and how the field changes—handing panelists the exact words to argue `"Must Fund."`

---

## 5. Dealing with Limitations & Main-Text Discipline: `"But, Yes"` + Anti-Accretion

Never end on defensive `"Yes, but"` caveats, and never hand reviewers a gratuitous attack surface (*"unfortunately"`, `"merely"`, `"still lags"`, or smuggled final-paragraph self-negations). Address genuine boundaries **early, openly, and unapologetically** via the **5-Step Claim-Boundary Formula** (`Affected Claim → Unmeasured Boundary → Quantitative Impact → Validated Core That Holds → Concrete Discriminating Next Test`), and enforce **Anti-Accretion Main-Text Discipline** (every reviewer-requested main-text addition must trigger a deletion or SI-demotion check in the same section; keep defensive control checks in the Supplement/Rebuttal rather than bloating main Results):

| Location | When to Use | How to Execute `"But, Yes"` |
| :--- | :--- | :--- |
| **Introduction / Challenge** | Method cannot answer an overly broad question | Narrow the promised Knowledge Gap upfront to match the method's true resolution. |
| **Methods / Proposal "Potential Pitfalls"** | Proxy assays, synthetic benchmarks, model assumptions, omitted scales | Address immediately in Methods (or a dedicated Proposal *Potential Pitfalls* subsection): state the constraint plainly, explain *why* it is unavoidable, show how controls bound it, and move on. |
| **Discussion Body** | Caveats affecting quantitative interpretation (e.g., domain shift, hardware ceiling) | Tuck into early/mid-Discussion (the middle `3`-position of an `LD` paragraph)—never in the final Resolution! |
| **Conclusions** | Unavoidable overarching scope constraint | Place detailed limitation caveats in the **next-to-last paragraph**; open the final paragraph with `"Despite these limitations, [strong concrete synthesis and forward contribution]."` |

---

## 6. Nancy Baron's Message Box (`Issue + Audience` → `Problem / So What? / Solutions / Benefits`)

Pair the **Message Box** with your **`kABT`** to crystallize any proposal, abstract, executive summary, policy brief, or public article:

```text
               1. PROBLEM?
    (Specific unknown / broken state — BUT)
          ┌───────────────────┐
4. BENEFITS?  │   ISSUE (Topic)   │  2. SO WHAT?
(Resolution / │ ───────────────── │  (Why THIS audience
 payoff)      │ TARGET AUDIENCE   │   cares right now)
          └───────────────────┘
              3. SOLUTIONS?
   (Your core discovery / plan — THEREFORE)
```

- **Writing for the Public**: Assume readers are **intelligent but lack specialist schemas** (use *more* `ABT` story and `SUCCES`, *less* jargon). Use **`LDR`**, highlight curiosity or real-world application, and **never** place a specialist term in a sentence's Topic position.
- **Writing for Policy / Decision Makers**: ~5-minute budget; use ultra-tight **`LD`/`LDR`**, strip technical filler, and place the concrete actionable decision in the final Stress position.

---

## 7. Peer Review & Author Rebuttal Architecture (Conferences & Journals)

Your primary reader is the **Area Chair / Action Editor** judging resolution without re-reading 30 pages:
1. **Top-Level AC Executive Summary (`LD`)**: 1-paragraph synthesis covering **(a) Shared Strengths**, **(b) Cross-Cutting Concerns Resolved** (2–3 themes with headline new metrics upfront), and **(c) Revision Map**.
2. **Point-by-Point Reply (`LD` per `W1/Q1`)**: **(1) Direct Sentence-1 Answer** $\to$ **(2) Compact Booktabs table or exact $\Delta$** $\to$ **(3) Manuscript Section/Table Diff Pointer** (obeying Anti-Patchwork Triage).
3. **No Empty Promises + 3-Way Revision Lock**: Never punt to *"we will clarify in camera-ready"* or *"future work"* ($d \approx -0.80$); run 1 decisive minimal control over multi-page debate, and verify `lint_manuscript_visuals.py main.tex --response-tex response.tex --marked-tex marked.tex` (verbatim `\RevisedExcerpt{...}` quotes, `clean == strip(marked)`, equal comment/response counts).
4. **Reviewer-Suggested Citations**: Verify every suggested reference via `scholarly_graph.py bib-verify` (+ `audit_review_and_hedging.py verify-review` on AI reviews) before weaving verified works into the proper **mechanistic camp**.
5. **Calibrated `"But, Yes"` Tone**: Concede external boundaries cleanly (`"But"`), bound them quantitatively, and reaffirm the validated core (`"Yes"`).

---

## 8. Oral Research Talks, Keynotes, & Elevator Pitches (Olson Ch. 7, 10, 13)

1. **Kill the Lab-Log `"And Then"` Deck (`AAA`)**: Anchor the talk in **1 Dobzhansky Theme**, **1 Master `kABT`**, and **`2–3` Nested Pillar `ABT`s** (`Setup [AND] → Bottleneck [BUT] → Breakthrough [THEREFORE]`).
2. **"Arouse and Fulfill" + Alley's Assertion-Evidence Slides**:
   - **Arouse**: Open with `cABT` relatability and **one concrete failure case or paradoxical outlier** before showing equations.
   - **Fulfill**: Build every slide on a **`1–2` line (`8–14` word) full-sentence Assertion headline** + rebuilt `16:9` visual evidence (**zero bullet lists**, never copy-paste paper plots!). Brief candor about an initial experimental surprise is welcome in talks (*never* invent artificial drama in manuscripts).
3. **Inculcation $\ne$ Repetition**: Reinforce the Dobzhansky theme across **3–5 orthogonal angles** (theory → synthetic oracle → real-world scale).
