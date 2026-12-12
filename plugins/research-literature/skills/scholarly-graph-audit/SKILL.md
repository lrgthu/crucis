---
name: scholarly-graph-audit
description: >-
  Maps seed-based scholarly citation lineages (co-cited roots, active frontier,
  SPECTER2 positive/negative neighbors), renders interactive HTML citation maps,
  audits in-text citing stance and Crossref/OpenAlex retractions, and verifies
  or upgrades .bib/.tex files. Escalate to citation-checker +
  citation-check-viewer for full-PDF claim-entailment auditing.
---

# Scholarly Graph, Citation Stance Audit & `.bib` Verification Skill

Operates a **100% open scholarly graph stack** (Semantic Scholar Graph + SPECTER2, OpenAlex, Crossref + Retraction Watch, OpenReview API v2, and arXiv `.tar.gz`/single-`.tex` LaTeX source parsing) backed by a 7-day SQLite HTTP cache (`~/.cache/research-literature/http_cache.sqlite3`; pass `--no-cache` to use `:memory:` SQLite and auto-cleaned ephemeral TeX extraction directories with zero persistent cache writes).

- **Works Keyless Out of the Box**: Scripts load `~/.env` only (never untrusted `./.env`) and fall back across Semantic Scholar $\to$ OpenAlex $\to$ Crossref (DOI) $\to$ arXiv $\to$ OpenReview API v2 when public pools throttle. Never block on unset keys, and never print secret values from `~/.env`.
- **Script Root & `Artifact-First` Delivery**: Set `SCRIPT_DIR="<SKILL_DIR>/scripts"` and write JSON/HTML/`.bib` outputs directly to `./literature/` or your session scratch directory (**never `/tmp`**), reporting concise summary counts and clickable paths rather than dumping raw BibTeX or JSON blobs into chat.

---

## Core Subcommands & Workflows

### 1. Seed-to-Lineage Discovery (`lineage`)
```bash
uv run "$SCRIPT_DIR/scholarly_graph.py" lineage \
  --seeds "arXiv:1706.03762" "arXiv:2005.14165" \
  --negatives "arXiv:2010.11929" \
  --max-per-group 15 \
  --output ./literature/lineage_graph.json
```
- Returns **`foundational_ancestors`** (specificity-weighted co-citation roots), **`active_frontier`** (recent/influential works citing seeds), **`semantic_siblings`** (SPECTER2 / OpenAlex related works catching concurrent preprints with different terminology), and **`key_authors`**.
- Use `uv run "$SCRIPT_DIR/scholarly_graph.py" resolve "<DOI|arXiv|OpenReview|title>"` for fast single-paper canonical ID resolution.
- Check `summary.unresolved_seeds` and `summary.unresolved_negatives` before interpreting a partial graph. Records without shared strong IDs need at least 0.75 title similarity and compatible author and year evidence to merge.

### 2. Interactive HTML Citation Map (`render_citation_map.py`)
```bash
uv run "$SCRIPT_DIR/render_citation_map.py" ./literature/lineage_graph.json \
  --mode standalone \
  --title "Topic Citation Lineage Map" \
  --output ./literature/citation_map.html
```
- Renders an offline-capable interactive HTML map (**Timeline `X = Year`** + **Force Network**, role filters, search, and click-to-copy BibTeX drawer).
- **Host-Optional Inline View**: Use `--mode standalone` by default across CLI/IDE hosts; in Antigravity IDE, you may pass `--mode inline`, write to the conversation artifact directory with `ArtifactMetadata`, and embed via `<agent-embed>`.

### 3. In-Text Citation Stance & Retraction Audit (`citation-audit` & `tex-context`)
```bash
# Corpus-wide citing contexts + Crossref/OpenAlex retraction check (auto-falls back to arXiv .tex citers)
uv run "$SCRIPT_DIR/scholarly_graph.py" citation-audit "arXiv:2305.18290" \
  --max-citing 80 --output ./literature/citation_audit.json

# Direct verbatim \cite{} sentence extraction from any arXiv paper's LaTeX source
uv run "$SCRIPT_DIR/scholarly_graph.py" tex-context \
  --arxiv "2402.03300" --query "rafailov" --output ./literature/tex_contexts.json
```
- **Interpretation Rules**: Read verbatim `contexts` (never rely on raw cue counts alone) to separate *(a) empirical reproduction*, *(b) exposed failure/boundary regimes* (prime `Introduction` gap evidence), *(c) methodological adoption*, and *(d) passing background mentions*.
- **Retraction Gate**: Surface `integrity_status.is_retracted == true` or `crossref_updates` expressions of concern prominently at the top of your reply; note when `retraction_checked` is `false` (preprint without Crossref/OpenAlex coverage).

### 4. Deterministic `.bib` Verifier & Preprint Upgrader (`bib-verify`)
```bash
# Audit existing .bib + cross-check manuscript .tex citations; fail non-zero on blocking defects
uv run "$SCRIPT_DIR/scholarly_graph.py" bib-verify \
  --bib path/to/references.bib \
  --tex-dir path/to/manuscript_dir \
  --output-bib path/to/references_verified.bib \
  --report ./literature/bib_audit_report.json \
  --strict

# Or generate verified BibTeX directly from DOIs / arXiv IDs / OpenReview URLs / exact titles
uv run "$SCRIPT_DIR/scholarly_graph.py" bib-verify \
  --ids "arXiv:2305.18290" "https://openreview.net/forum?id=ljNZyrAlaa" \
  --output-bib ./literature/new_refs.bib --strict
```

| `bib-verify` Status Code | Exported to `--output-bib`? | Action Required |
| :--- | :---: | :--- |
| `VERIFIED_PUBLISHED` / `VERIFIED_PREPRINT` | Yes | Metadata matched. Check retraction coverage and inspect the source for claim support. |
| `UPGRADE_AVAILABLE_TO_PUBLISHED` | Yes (upgraded) | Adopts peer-reviewed `@inproceedings`/`@article` (Crossref/OpenAlex/OpenReview) keeping original key. |
| `TRUNCATED_AUTHOR_LIST` | Yes (expanded) | Replaces truncated `.bib` author list (`and others` / `et al.`) with full canonical authors. |
| `DOI_TARGET_MISMATCH` / `EPRINT_TARGET_MISMATCH` | **No (Blocked)** | Input `doi` or `eprint`/`arxivid` resolves to a different paper than `title`; fix mis-pasted identifier. |
| `METADATA_AUTHOR_MISMATCH` / `METADATA_YEAR_MISMATCH` / `METADATA_VENUE_MISMATCH` | **No (Blocked)** | Blocks fabricated co-authors, wrong year, or tampered journal/conference venue; inspect `resolved` record. |
| `RETRACTED_OR_WITHDRAWN` | **No (Blocked)** | Retracted or OpenReview-withdrawn work; remove or cite explicitly as retracted. |
| `UNVERIFIED_HALLUCINATION_RISK` | **No (Blocked)** | Unresolvable across all indices (`>=0.65` title match required); **never** include in `.bib`. |

- Review `retraction_unchecked_keys`. An entry with `retraction_checked: false` carries `RETRACTION_NOT_CHECKED` even if its metadata matched. Confirm these entries separately.
- Use distinct input, report and output paths. A failed `--strict` run still writes the report and leaves `--output-bib` untouched.
- When `--tex-dir` is passed, `manuscript_cross_check` flags `undefined_cite_keys_in_tex`, `unverified_or_excluded_cite_keys_in_tex` (cited keys blocked from verified `.bib`), `duplicate_work_keys`, `duplicate_bib_keys`, and `unused_bib_keys`.

---

## Companion Skill Division of Labor (When Installed)
- **Full-PDF Claim-Entailment Audit**: Use `bib-verify` as the fast deterministic metadata/`.tex` gate; escalate to `citation-checker` (+ `citation-check-viewer` when supported by host IDE) when verifying whether full-text PDFs substantiate specific attributed manuscript claims.
- **Domain Recall**: Pair with `pubmed-database`, `literature-search-biorxiv`, `literature-search-europepmc`, and `clinical-trials-database` for biomedical topics, and pull verified neural dataset BibTeX keys via `neuroscience-datasets` (`query_kb.py --ids <id> --bibtex`).
