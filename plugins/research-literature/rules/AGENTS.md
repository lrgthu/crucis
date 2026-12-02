# Global Research Literature Intelligence & Citation Integrity Rules

## 1. Dual-Skill Literature Scope Gate & Ecosystem Routing (Research Only; Everyday Ops Exempt)

- **GATE L1 — Citation Lineage, Interactive Maps, Stance/Retractions, & `.bib` Verification (`scholarly-graph-audit`)**:
  Whenever **any** research session or subagent/workflow explores a topic from seed papers, maps lineages (co-cited roots / active frontier / SPECTER2 siblings), renders interactive citation maps, audits in-text citing stance or retractions, or generates/verifies `.bib` files:
  - You **MUST** read `scholarly-graph-audit` (`skills/scholarly-graph-audit/SKILL.md`) before ad-hoc web searches or writing `.bib` entries, and propagate it to subagents.
- **GATE L2 — Deep Literature Pursuit, Corpus Unpacking, & Evidence Matrices (`literature-evidence-workflow`)**:
  Whenever **any** task tracks fine-grained mechanism questions, batch-screens candidate papers, extracts multi-paper comparison matrices, builds a local paper corpus, or synthesizes literature for `Intro` / `Related Work`:
  - You **MUST** read `literature-evidence-workflow` (`skills/literature-evidence-workflow/SKILL.md`), coordinating downstream prose with `scientific-writing` and tables with `scientific-figures`.
- **Complementary Official `scientific-literature` Routing (When Installed)**:
  - **arXiv `.tar.gz` LaTeX first** via `unpack_paper_corpus.py`; for **non-arXiv PDFs/XMLs, cropped figures, or `.xlsx`/`.csv` supplements**, chain into `paper-finder` + `paper-processing`.
  - For **biomedical/clinical recall**, pair with `pubmed-database`, `literature-search-biorxiv`, `literature-search-europepmc`, and `clinical-trials-database`.
  - Use `scholarly_graph.py bib-verify` as the fast `.bib`/`.tex`/preprint-upgrade gate; escalate to `citation-checker` + `citation-check-viewer` sidecar when full-PDF manuscript claim-entailment auditing is requested, and `dataset-curator` + `curated-dataset-viewer` sidecar when interactive table filtering/XLSX export is needed.
- **EXPLICIT EXEMPTION**: Everyday coding, debugging, `README.md`/PRs/commits, ops tasks, and pure math derivations without bibliography claims are **exempt**.

---

## 2. Ironclad Citation & Evidence Integrity Guardrails

1. **Zero Unverified `\cite{}` or `.bib` Entries**: Never invent or emit BibTeX entries, DOIs, arXiv IDs, authors, years, venues, or baseline numbers from memory. Verify every citation via `scholarly_graph.py bib-verify` (flagging unresolvable items `[UNVERIFIED — DO NOT CITE]`).
2. **Published-Venue Upgrade & Retraction Gate**: Upgrade stale `arXiv`/`bioRxiv` preprints to peer-reviewed venue records (Crossref/OpenAlex/OpenReview), verify `is_retracted == false` + Crossref Retraction Watch, and check `citation-audit` contrasting contexts before resting core claims on prior work.
3. **Full-Text / LaTeX Provenance Anchors**: Never treat abstract skims or chunked RAG as ground truth for equations or ablations; unpack LaTeX source (`fulltext.tex` + `tables.tex`) or full text, record `section_or_table` + verbatim evidence per row, and mark unavailable texts `[abstract-only]`.
