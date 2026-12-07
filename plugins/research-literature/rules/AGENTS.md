# Global Research Literature Intelligence & Citation Integrity Rules

## 1. Dual-Skill Literature Scope Gate (Research Only; Everyday Ops Exempt)

- **GATE L1 — Citation Lineage, Interactive Maps, Stance/Retractions, & `.bib` Verification (`scholarly-graph-audit`)**:
  Whenever **any** research session or subagent maps seed-based lineages, renders interactive citation maps, audits in-text citing stance or retractions, or verifies/upgrades `.bib` files:
  - Read `scholarly-graph-audit` (`skills/scholarly-graph-audit/SKILL.md`) before ad-hoc web searches or writing `.bib` entries, and propagate it to subagents. (Escalate to `citation-checker` + `citation-check-viewer` sidecar only when full-PDF manuscript claim-entailment fact-checking is requested.)
- **GATE L2 — Deep Literature Pursuit, Corpus Unpacking, & Evidence Matrices (`literature-evidence-workflow`)**:
  Whenever **any** task pursues mechanism-specific multi-hop recall, batch-screens candidate papers, unpacks local paper corpora, or compiles multi-paper comparison matrices:
  - Read `literature-evidence-workflow` (`skills/literature-evidence-workflow/SKILL.md`), unpacking arXiv `.tar.gz` LaTeX first (`unpack_paper_corpus.py`) and chaining into `paper-finder` + `paper-processing` (when installed) for non-arXiv PDFs, figures, and supplements.
- **EXPLICIT EXEMPTION**: Everyday coding, debugging, `README.md`/PRs/commits, ops tasks, and pure math derivations without bibliography claims are **exempt**.

---

## 2. Ironclad Citation & Evidence Integrity Guardrails

1. **Zero Unverified `\cite{}` or `.bib` Entries**: Never invent or emit BibTeX entries, DOIs, arXiv IDs, authors, years, venues, or baseline numbers from memory. Verify every citation via `scholarly_graph.py bib-verify --strict` (flagging unresolvable items `[UNVERIFIED — DO NOT CITE]`).
2. **Published-Venue Upgrade & Retraction Gate**: Upgrade stale preprints to peer-reviewed venue records (Crossref/OpenAlex/OpenReview), check `is_retracted == false` + Crossref Retraction Watch, and inspect `citation-audit` contrasting contexts before resting core claims on prior work.
3. **Full-Text / LaTeX Provenance Anchors**: Never treat abstract skims, chunked RAG, or raw `.pdf` skims as ground truth for equations or ablations; unpack exact arXiv LaTeX (`fulltext.tex` + `tables.tex`) or `paper-processing` segments, record verbatim provenance anchors per row, and stamp unavailable full texts `abstract_only` or `metadata_only` (`[not reported in abstract]`).
