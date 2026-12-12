# Structured Evidence Matrix Extraction Schemas (Elicit++ Pattern)

Use these strict JSON schemas inside `crucis-evidence-extractor` subagent prompts or `run_workflow` `agent(..., schema=EXTRACTION_SCHEMA)` calls (`./evidence_matrix_workflow_template.py`) so every parallel paper-reading worker outputs uniform, provenance-anchored records with 1-to-1 `canonical_id` reconciliation. Always pass `--manifest corpus_manifest.json --strict` to `compile_evidence_matrix.py` so `provenance_tier` is locked from the unpacked corpus manifest and incomplete workers (`status: "not_run"`) are never confused with excluded papers.

---

## 1. Machine Learning / Computational Research Schema (Default)

```json
{
  "type": "object",
  "required": [
    "canonical_id",
    "provenance_tier",
    "status",
    "included"
  ],
  "properties": {
    "canonical_id": {
      "type": "string",
      "description": "Exact canonical_id copied verbatim from corpus_manifest.json (e.g., 'arxiv:2305.18290', 'doi:10.5555/...', or 'local:paper_a1b2c3d4')."
    },
    "status": {
      "type": "string",
      "enum": [
        "ok",
        "not_run"
      ],
      "description": "'ok' when screening/extraction completed; 'not_run' (with failure_reason) if the unpacked source was missing or unreadable."
    },
    "included": {
      "type": [
        "boolean",
        "null"
      ],
      "description": "Boolean after successful screening. Use null when status is not_run."
    },
    "exclusion_reason": {
      "type": "string",
      "description": "Required non-empty reason when included is false; empty string '' when included is true."
    },
    "citation_label": {
      "type": "string",
      "description": "Compact label with verified BibTeX key, e.g. 'Rafailov et al. (2023) [\\cite{rafailov2023direct}]'."
    },
    "method_family": {
      "type": "string",
      "description": "Taxonomic school/camp (2-5 words) for grouping Related Work by mechanism rather than chronology."
    },
    "problem_regime": {
      "type": "string",
      "description": "Exact task setting, supervision assumption, or data regime."
    },
    "core_mechanism": {
      "type": "string",
      "description": "Objective, architecture, or algorithmic mechanism in 1 crisp phrase."
    },
    "key_assumptions": {
      "type": "string",
      "description": "Explicit or implicit assumptions required for the method/theory to hold."
    },
    "datasets_and_scale": {
      "type": "string",
      "description": "Benchmarks, model parameter scales, or sample sizes evaluated."
    },
    "underlying_cohort_id": {
      "type": "string",
      "description": "Canonical shared cohort/subject pool identifier if applicable (e.g., 'NSD-8subj', 'ADNI-1', 'OpenWebText') to expose multi-paper pseudo-replication."
    },
    "intervention_axis": {
      "type": "string",
      "description": "Exact isolated variable or ablation manipulated in key controls (to check whether a decisive H1-vs-H2 control was already run)."
    },
    "split_and_inference_unit": {
      "type": "string",
      "description": "Holdout split and unit of statistical inference (e.g., 'shared1000, paired across N=8 subjects' or '5 seeds on standard test')."
    },
    "primary_metric_delta": {
      "type": "string",
      "description": "Headline effect size / delta over named baseline (or '[not reported in abstract]' if abstract_only / metadata_only)."
    },
    "compute_or_complexity": {
      "type": "string",
      "description": "Asymptotic complexity, GPU hours, or memory overhead if stated; else '[not reported in abstract]' or 'Not stated'."
    },
    "verified_limitation": {
      "type": "string",
      "description": "Failure mode, boundary condition, or limitation stated inside the paper's own text, tables, or appendix (external citing-paper limitation contexts are audited separately via `scholarly_graph.py citation-audit`)."
    },
    "provenance_tier": {
      "type": "string",
      "enum": [
        "latex_source",
        "oa_pdf_fulltext",
        "abstract_only",
        "metadata_only"
      ]
    },
    "provenance_anchor": {
      "type": "string",
      "description": "Required non-empty section/table/equation/page anchor when included is true (e.g. 'Sec. 4.2, Table 2' or '[Page 6]'); '' when included is false."
    },
    "verbatim_quote": {
      "type": "string",
      "description": "Required non-empty 1-2 verbatim sentences from unpacked source text when included is true; '' when included is false."
    },
    "failure_reason": {
      "type": "string",
      "minLength": 1
    }
  },
  "oneOf": [
    {
      "required": [
        "canonical_id",
        "status",
        "included",
        "exclusion_reason",
        "citation_label",
        "method_family",
        "problem_regime",
        "core_mechanism",
        "key_assumptions",
        "datasets_and_scale",
        "underlying_cohort_id",
        "intervention_axis",
        "split_and_inference_unit",
        "primary_metric_delta",
        "compute_or_complexity",
        "verified_limitation",
        "provenance_tier",
        "provenance_anchor",
        "verbatim_quote"
      ],
      "properties": {
        "status": {
          "const": "ok"
        },
        "included": {
          "type": "boolean"
        }
      }
    },
    {
      "required": [
        "failure_reason"
      ],
      "properties": {
        "status": {
          "const": "not_run"
        },
        "included": {
          "type": "null"
        }
      }
    }
  ]
}
```

---

## 2. Empirical / Natural & Biomedical Science Schema

Swap display columns via `--columns "citation_label:Study,system_or_cohort:System,intervention:Intervention,effect_size:Effect Size,confounders:Caveats"` in `compile_evidence_matrix.py`, while retaining the mandatory identity and provenance keys:

- `canonical_id`, `status` (`"ok" | "not_run"`), `included`, `exclusion_reason`
- `citation_label`: First author, year, and verified BibTeX key
- `study_design`: Experimental / observational / simulation / clinical phase
- `system_or_cohort`: Organism, cell line, dataset, or patient sample size $N$
- `intervention`: Perturbation, assay, or treatment variable
- `effect_size`: Fold-change, $R^2$, hazard ratio, or $\Delta$ with CI (never bare $p$-values alone)
- `confounders`: Controls, batch effects, or author-reported scope limitations
- `provenance_tier`, `provenance_anchor`, `verbatim_quote`
