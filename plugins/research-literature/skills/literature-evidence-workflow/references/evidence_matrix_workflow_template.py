"""Reference workflow script for parallel Elicit-style evidence matrix extraction.

Usage:
1. Run `unpack_paper_corpus.py` to create `<corpus_dir>/corpus_manifest.json`.
2. In hosts supporting `run_workflow`, adapt or pass this script with `Args`:
   `{"manifest_path": "...", "research_question": "...", "inclusion_rubric": "...", "output_json_path": "..."}`
   (in CLI/IDE hosts without `run_workflow`, dispatch equivalent parallel subagents per batch).
3. Pass the resulting JSON output and `--manifest <corpus_dir>/corpus_manifest.json` to `compile_evidence_matrix.py`.
"""
# ruff: noqa: F704, F821, PLE1142

import json
import pathlib

EXTRACTION_SCHEMA = {
    "type": "object",
    "required": [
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
        "provenance_anchor",
        "verbatim_quote",
    ],
    "properties": {
        "included": {"type": "boolean"},
        "exclusion_reason": {"type": "string"},
        "citation_label": {"type": "string"},
        "method_family": {"type": "string"},
        "problem_regime": {"type": "string"},
        "core_mechanism": {"type": "string"},
        "key_assumptions": {"type": "string"},
        "datasets_and_scale": {"type": "string"},
        "underlying_cohort_id": {"type": "string"},
        "intervention_axis": {"type": "string"},
        "split_and_inference_unit": {"type": "string"},
        "primary_metric_delta": {"type": "string"},
        "compute_or_complexity": {"type": "string"},
        "verified_limitation": {"type": "string"},
        "provenance_anchor": {"type": "string"},
        "verbatim_quote": {"type": "string"},
    },
}

manifest_path = pathlib.Path(args["manifest_path"])
research_question = args["research_question"]
inclusion_rubric = args["inclusion_rubric"]
output_json_path = pathlib.Path(args["output_json_path"])
batch_size = int(args.get("batch_size", 8))

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
papers = manifest["papers"]

phase(f"Screen & Extract {len(papers)} Papers in Batches of {batch_size}")
log(f"Loaded corpus manifest with {len(papers)} papers: {manifest['tier_counts']}")


def build_extractor(paper):
    """Builds one parallel `agent(...)` extractor call for a corpus item."""
    prompt = f"""Screen and extract structured evidence for ONE paper from our local unpacked corpus.

Research Question:
{research_question}

Strict Screening Rubric (Inclusion / Exclusion):
{inclusion_rubric}

Paper Metadata (Authoritative — Do Not Alter Provenance Tier):
- Canonical ID: {paper['canonical_id']}
- Title: {paper.get('title')}
- Authors: {', '.join((paper.get('authors') or [])[:6])}
- Year / Venue: {paper.get('year')} / {paper.get('venue')}
- DOI / arXiv: {paper.get('doi')} / {paper.get('arxiv_id')}
- Authoritative Provenance Tier: {paper['provenance_tier']}
- Primary Text File: {paper['primary_text_path']}
- Extracted Tables File: {paper.get('tables_path')}

Instructions:
1. Inspect `{paper.get('tables_path')}` first (if present), then read `{paper['primary_text_path']}` in 800-line chunks (`StartLine`/`EndLine`) if the file exceeds 800 lines.
2. Evaluate against the Screening Rubric first. If excluded, set `included: false`, populate `exclusion_reason`, and set `provenance_anchor: ""` and `verbatim_quote: ""`. If included, set `exclusion_reason: ""`.
3. Never invent numbers or hyperparameters. If `provenance_tier` is `abstract_only` or `metadata_only`, write `[not reported in abstract]` for unstated details.
4. For included papers, record the exact `provenance_anchor` (e.g. `Sec. 4.1, Table 2` or `[Page 5]`) and a 1-2 sentence `verbatim_quote`.
"""
    short_title = (paper.get("title") or paper["canonical_id"])[:42]
    return agent(
        prompt=prompt,
        schema=EXTRACTION_SCHEMA,
        role=f"Extract: {short_title}",
        model="flash",
    )


async def _extract_with_single_retry(paper):
    """Runs one paper extractor with 1 automatic retry; stamps failures `status='not_run'` (`not_run != 0 findings`)."""
    last_err = "worker returned empty result"
    for attempt in (1, 2):
        try:
            res = await build_extractor(paper)
            if isinstance(res, dict) and isinstance(res.get("included"), bool):
                locked = dict(res)
                locked["status"] = "completed"
                locked["canonical_id"] = paper["canonical_id"]
                locked["provenance_tier"] = paper["provenance_tier"]
                return locked
        except (RuntimeError, TimeoutError, ValueError, TypeError, KeyError, OSError) as exc:
            last_err = f"attempt {attempt} failed: {exc}"
            log(f"Extractor retry warning for {paper['canonical_id']}: {last_err}")
    return {
        "status": "not_run",
        "included": None,
        "canonical_id": paper["canonical_id"],
        "citation_label": paper.get("title") or paper["canonical_id"],
        "provenance_tier": paper["provenance_tier"],
        "failure_reason": f"Worker did not complete ({last_err}); not_run != excluded.",
    }


async def _run_batched_extractions():
    """Executes bounded parallel extraction batches and preserves explicit `not_run` accounting."""
    collected = []
    for offset in range(0, len(papers), batch_size):
        batch_papers = papers[offset : offset + batch_size]
        batch_rows = await parallel(batch_papers, _extract_with_single_retry)
        collected.extend(batch_rows)
    return collected


EXTRACTED_ROWS = await _run_batched_extractions()
NOT_RUN_COUNT = sum(1 for r in EXTRACTED_ROWS if r.get("status") == "not_run")

output_json_path.parent.mkdir(parents=True, exist_ok=True)
output_json_path.write_text(
    json.dumps(
        {"rows": EXTRACTED_ROWS, "not_run_count": NOT_RUN_COUNT},
        indent=2,
        ensure_ascii=False,
    )
    + "\n",
    encoding="utf-8",
)
log(f"Saved {len(EXTRACTED_ROWS)} records ({NOT_RUN_COUNT} not_run) -> {output_json_path}")
print(str(output_json_path))  # sci-lint: ignore
