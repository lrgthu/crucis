#!/usr/bin/env python3
r"""Offline deterministic regression test suite for scientific-research-skills.

Covers:
1. Plugin & Skill manifest validity (plugin.json, marketplace.json, SKILL.md YAML frontmatter, zero hardcoded user paths)
2. Arbitrary-depth nested-brace BibTeX parsing, LaTeX diacritic/Greek normalization, author-surname extraction, OpenReview ID parsing, & .tex citation cross-checking
3. Booktabs LaTeX evidence matrix compilation (`tabularx` wrapping, preserved `$...$` math & `\cite{}`, Unicode `Δ`/`±` conversion, Wilke Rule 4 right-aligned numeric headers)
4. Interactive HTML citation map compilation (standalone + inline modes, offline fallback styles, Copy BibTeX button)
"""

# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx>=0.27.0",
#   "matplotlib>=3.8.0",
#   "pypdf>=4.0.0",
#   "python-dotenv>=1.0.0",
# ]
# ///

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GRAPH_SCRIPT = REPO_ROOT / "plugins/research-literature/skills/scholarly-graph-audit/scripts/scholarly_graph.py"
MAP_SCRIPT = REPO_ROOT / "plugins/research-literature/skills/scholarly-graph-audit/scripts/render_citation_map.py"
MATRIX_SCRIPT = REPO_ROOT / "plugins/research-literature/skills/literature-evidence-workflow/scripts/compile_evidence_matrix.py"
VISUAL_LINT_SCRIPT = REPO_ROOT / "plugins/scientific-writing/skills/scientific-writing/scripts/lint_manuscript_visuals.py"
METRICS_COMPILE_SCRIPT = REPO_ROOT / "plugins/scientific-writing/skills/scientific-writing/scripts/compile_manuscript_metrics.py"
FIG_ATLAS_SCRIPT = REPO_ROOT / "plugins/scientific-writing/skills/scientific-figures/scripts/figure_asset_atlas.py"
SCAFFOLD_SCRIPT = REPO_ROOT / "plugins/scientific-computing/skills/scientific-computing/scripts/scaffold_research_project.py"
PY_AUDIT_SCRIPT = REPO_ROOT / "plugins/scientific-computing/skills/scientific-computing/scripts/audit_scientific_python.py"
IDEA_LINT_SCRIPT = REPO_ROOT / "plugins/scientific-ideation/skills/scientific-ideation/scripts/lint_research_ideas.py"
REVIEW_TRIAGE_SCRIPT = REPO_ROOT / "plugins/llm-review-triage/skills/llm-review-triage/scripts/audit_review_and_hedging.py"
UNPACK_SCRIPT = REPO_ROOT / "plugins/research-literature/skills/literature-evidence-workflow/scripts/unpack_paper_corpus.py"
RCPARAMS_MODULE = REPO_ROOT / "plugins/scientific-writing/skills/scientific-figures/resources/publication_rcparams.py"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sg = load_module("scholarly_graph", GRAPH_SCRIPT)
rcm = load_module("render_citation_map", MAP_SCRIPT)
cem = load_module("compile_evidence_matrix", MATRIX_SCRIPT)
lmv = load_module("lint_manuscript_visuals", VISUAL_LINT_SCRIPT)
cmm = load_module("compile_manuscript_metrics", METRICS_COMPILE_SCRIPT)
faa = load_module("figure_asset_atlas", FIG_ATLAS_SCRIPT)
srp = load_module("scaffold_research_project", SCAFFOLD_SCRIPT)
asp = load_module("audit_scientific_python", PY_AUDIT_SCRIPT)
lri = load_module("lint_research_ideas", IDEA_LINT_SCRIPT)
arh = load_module("audit_review_and_hedging", REVIEW_TRIAGE_SCRIPT)
upc = load_module("unpack_paper_corpus", UNPACK_SCRIPT)
prc = load_module("publication_rcparams", RCPARAMS_MODULE)


class TestPluginAndSkillManifests(unittest.TestCase):
    def test_plugin_manifests_and_skill_frontmatter(self) -> None:
        allowed_plugin_keys = {
            "name",
            "displayName",
            "version",
            "description",
            "logo",
            "suggestedPrompts",
            "author",
            "homepage",
            "repository",
            "disabled",
        }
        for pdir in (
            REPO_ROOT / "plugins/scientific-ideation",
            REPO_ROOT / "plugins/research-literature",
            REPO_ROOT / "plugins/scientific-computing",
            REPO_ROOT / "plugins/scientific-writing",
            REPO_ROOT / "plugins/llm-review-triage",
        ):
            manifest = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
            self.assertTrue(set(manifest.keys()).issubset(allowed_plugin_keys))
            self.assertLessEqual(len(manifest.get("suggestedPrompts", [])), 3)
            logo_p = pdir / manifest["logo"]
            self.assertTrue(logo_p.exists(), f"Missing logo: {logo_p}")

        for skill_md in (REPO_ROOT / "plugins").rglob("SKILL.md"):
            txt = skill_md.read_text(encoding="utf-8")
            self.assertTrue(txt.startswith("---\n"), f"Missing YAML frontmatter in {skill_md}")
            self.assertIn("\nname:", f"\n{txt}")
            self.assertIn("\ndescription:", f"\n{txt}")

    def test_zero_hardcoded_personal_paths(self) -> None:
        router = REPO_ROOT / "rules/GLOBAL_RESEARCH_ROUTER.md"
        self.assertTrue(router.is_file(), "Missing rules/GLOBAL_RESEARCH_ROUTER.md")
        router_txt = router.read_text(encoding="utf-8")
        self.assertIn("<!-- scientific-research-skills:start -->", router_txt)
        self.assertNotIn("/Users/", router_txt)
        self.assertLess(len(router_txt.encode("utf-8")), 4000)

        for f in (REPO_ROOT / "plugins").rglob("*"):
            if f.is_file() and f.suffix in {".md", ".py", ".json", ".svg"}:
                content = f.read_text(encoding="utf-8")
                self.assertNotIn("/Users/", content, f"Hardcoded /Users/ path leaked in {f}")

    def test_scientific_writing_mandates_automatic_figures_coinvocation(self) -> None:
        writing_skill = REPO_ROOT / "plugins/scientific-writing/skills/scientific-writing/SKILL.md"
        figures_target = (writing_skill.parent / "../scientific-figures/SKILL.md").resolve()
        self.assertTrue(figures_target.is_file(), f"Broken relative sibling path: {figures_target}")

        writing_txt = writing_skill.read_text(encoding="utf-8")
        self.assertIn("Mandatory Automatic Co-Invocation", writing_txt)
        self.assertIn("MUST immediately read [`../scientific-figures/SKILL.md`](../scientific-figures/SKILL.md)", writing_txt)

        writing_rules = (REPO_ROOT / "plugins/scientific-writing/rules/AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("MUST** read **BOTH** `scientific-writing`", writing_rules)
        self.assertNotIn("pure prose tasks load `scientific-writing` only", writing_rules)

    def test_always_on_plugin_rules_stay_compact_and_versions_sync(self) -> None:
        marketplace = json.loads((REPO_ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        mp_versions = {entry["name"]: entry["version"] for entry in marketplace["plugins"]}
        total_rule_bytes = 0
        for pdir in (REPO_ROOT / "plugins").iterdir():
            if not pdir.is_dir():
                continue
            pjson = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(
                mp_versions.get(pjson["name"]),
                pjson["version"],
                f"Version drift between marketplace.json and {pdir}/plugin.json",
            )
            preadme = (pdir / "README.md").read_text(encoding="utf-8")
            self.assertIn(
                f"`v{pjson['version']}`",
                preadme,
                f"Version drift between {pdir}/plugin.json ({pjson['version']}) and {pdir}/README.md",
            )
            rule_file = pdir / "rules" / "AGENTS.md"
            if pjson["name"] == "llm-review-triage":
                self.assertFalse(rule_file.exists(), "llm-review-triage must stay 0 B Always-On")
            else:
                self.assertTrue(rule_file.is_file(), f"Missing Always-On rule file: {rule_file}")
                rbytes = len(rule_file.read_bytes())
                self.assertLessEqual(
                    rbytes,
                    8000,
                    f"Always-On rule file {rule_file} ({rbytes} B) exceeds 8 KB per-plugin budget",
                )
                total_rule_bytes += rbytes
        self.assertLessEqual(
            total_rule_bytes,
            18500,
            f"Combined Always-On plugin rules ({total_rule_bytes} B) exceed 18.5 KB suite budget",
        )

    def test_ecosystem_cross_skill_routing_wired(self) -> None:
        ideation_md = (REPO_ROOT / "plugins/scientific-ideation/skills/scientific-ideation/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("neuroscience-datasets", ideation_md)
        self.assertIn("query_kb.py", ideation_md)

        graph_md = (REPO_ROOT / "plugins/research-literature/skills/scholarly-graph-audit/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("citation-checker", graph_md)
        self.assertIn("citation-check-viewer", graph_md)

        wf_md = (REPO_ROOT / "plugins/research-literature/skills/literature-evidence-workflow/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("paper-finder", wf_md)
        self.assertIn("paper-processing", wf_md)
        self.assertIn("curated-dataset-viewer", wf_md)

        comp_md = (REPO_ROOT / "plugins/scientific-computing/skills/scientific-computing/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("neuroscience-datasets", comp_md)

        writing_md = (REPO_ROOT / "plugins/scientific-writing/skills/scientific-writing/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("llm-review-triage", writing_md)

        triage_md = (REPO_ROOT / "plugins/llm-review-triage/skills/llm-review-triage/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("lint_manuscript_visuals.py", triage_md)

    def test_zero_broken_markdown_links_and_zero_tmp_paths_in_docs(self) -> None:
        link_re = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
        for md in REPO_ROOT.rglob("*.md"):
            txt = md.read_text(encoding="utf-8")
            self.assertNotIn(
                "/tmp/",
                txt,
                f"Ephemeral /tmp/ path found in {md.relative_to(REPO_ROOT)}; use workspace or artifact scratch paths",
            )
            for m in link_re.finditer(txt):
                target = m.group(1).strip()
                if target.startswith(("http://", "https://", "mailto:", "file://", "sidecar://", "conversation://", "customization://")):
                    continue
                resolved = (md.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken Markdown link in {md.relative_to(REPO_ROOT)}: {target} -> {resolved}",
                )

    def test_markdown_script_paths_and_no_stdlib_shadowing(self) -> None:
        all_script_names = {
            p.name for p in REPO_ROOT.rglob("*.py") if ".git" not in p.parts
        } | {p.name for p in REPO_ROOT.rglob("*.sh") if ".git" not in p.parts}
        companion_external_scripts = {
            "query_kb.py", "build_catalog.py", "get_papers.py", "process_paper.py",
            "evaluate_encoding.py",
        }
        script_ref_re = re.compile(
            r"(?:\$[A-Z_]+|<[^>]+>|plugins/[A-Za-z0-9_/-]+)/scripts/([A-Za-z0-9_-]+\.(?:py|sh))\b"
        )
        for md in (REPO_ROOT / "plugins").rglob("*.md"):
            txt = md.read_text(encoding="utf-8")
            for m in script_ref_re.finditer(txt):
                sname = m.group(1)
                if sname in companion_external_scripts or sname.startswith("your_"):
                    continue
                self.assertIn(
                    sname,
                    all_script_names,
                    f"Unknown script `{sname}` referenced in {md.relative_to(REPO_ROOT)}",
                )

        stdlib_names = getattr(sys, "stdlib_module_names", set())
        for py in (REPO_ROOT / "plugins").rglob("scripts/*.py"):
            self.assertNotIn(
                py.stem,
                stdlib_names,
                f"Script {py.relative_to(REPO_ROOT)} shadows Python stdlib module `{py.stem}`",
            )


class TestBibtexAndIdentifierEdgeCases(unittest.TestCase):
    def test_identifier_classification_including_openreview(self) -> None:
        self.assertEqual(sg.classify_identifier("arXiv:2305.18290v3"), ("arxiv", "2305.18290"))
        self.assertEqual(sg.classify_identifier("https://doi.org/10.48550/arXiv.2203.02155"), ("arxiv", "2203.02155"))
        self.assertEqual(sg.classify_identifier("https://openreview.net/forum?id=ljNZyrAlaa"), ("openreview", "ljNZyrAlaa"))
        self.assertEqual(sg.classify_identifier("10.1038/s41586-021-03819-2"), ("doi", "10.1038/s41586-021-03819-2"))

    def test_nested_brace_bibtex_and_diacritics(self) -> None:
        tricky_bib = r"""
@inproceedings{wu2024betadpo,
  title = {{{$\beta$-{DPO}}: {Direct Preference Optimization} with {Dynamic} {$\beta$}}},
  author = {M{\"u}ller, Karl and V{\"o}lske, Michael and Wu, Junkang},
  booktitle = {Advances in {Neural Information Processing Systems}},
  year = {2024}
}
"""
        parsed = sg.parse_bibtex_file(tricky_bib)
        self.assertEqual(len(parsed), 1)
        fields = parsed[0]["fields"]
        self.assertIn("Direct Preference Optimization", fields["title"])
        # Greek \beta-DPO matches Unicode β-DPO!
        sim = sg.title_similarity(fields["title"], "β-DPO: Direct Preference Optimization with Dynamic β")
        self.assertGreaterEqual(sim, 0.95)
        surnames = sg.extract_author_surnames(fields["author"])
        self.assertEqual(surnames, {"muller", "volske", "wu"})

    def test_tex_citation_scanner_ignores_comments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tex_p = Path(tmp) / "main.tex"
            tex_p.write_text(
                r"""
                We build on \citep{rafailov2023dpo, ouyang2022training} and \citet{jiang2026ddpo} vs. \cite{extra2024}.
                % \cite{commented_out_ghost_key}
                100\% improvement \citet[Sec.~2][p.~4]{schulz2025new}.
                """,
                encoding="utf-8",
            )
            keys = sg.scan_tex_cited_keys(str(tex_p))
            self.assertEqual(
                keys,
                {"rafailov2023dpo", "ouyang2022training", "jiang2026ddpo", "extra2024", "schulz2025new"},
            )

    def test_curran_print_shell_doi_backfile_years_and_unknown_citations(self) -> None:
        # 1. Unknown != 0 when merging two unindexed records (arXiv + OpenReview)
        ax_rec = {"title": "New Preprint", "arxiv_id": "2601.12345", "url": "https://arxiv.org/abs/2601.12345", "citation_count": None}
        or_rec = {"title": "New Preprint", "venue": "ICLR 2026", "is_published_venue": True, "citation_count": None}
        merged_unindexed = sg.merge_paper_records(ax_rec, or_rec)
        self.assertIsNone(merged_unindexed["citation_count"])
        self.assertTrue(merged_unindexed["is_published_venue"])

        # 2. Curran 10.52202/* low-citation print shell upgrades venue without clobbering canonical URL/DOI or 40x citations
        base_high = {
            "title": "MindEye fMRI Reconstruction",
            "arxiv_id": "2305.17804",
            "url": "https://arxiv.org/abs/2305.17804",
            "citation_count": 42,
            "is_published_venue": False,
        }
        curran_shell = {
            "title": "MindEye fMRI Reconstruction",
            "doi": "10.52202/079017-0123",
            "url": "https://doi.org/10.52202/079017-0123",
            "venue": "Advances in Neural Information Processing Systems",
            "year": 2023,
            "citation_count": 9,
            "is_published_venue": True,
        }
        merged_curran = sg.merge_paper_records(base_high, curran_shell)
        self.assertIsNone(merged_curran.get("doi"))
        self.assertEqual(merged_curran["skipped_print_shell_doi"], "10.52202/079017-0123")
        self.assertEqual(merged_curran["citation_count"], 42)
        self.assertTrue(merged_curran["is_published_venue"])

        # 3. Wiley backfile digitization year conflict (Lorenz 1943 deposited as 2010; Seyfarth 1991 deposited as 2008)
        self.assertEqual(
            sg.detect_backfile_true_year(None, 2010, "10.1111/j.1439-0310.1943.tb00655.x"),
            1943,
        )
        self.assertEqual(sg.detect_backfile_true_year(1991, 2008, "10.1159/000114363"), 1991)
        self.assertIsNone(sg.detect_backfile_true_year(2023, 2024, "10.1038/s41586-024-00001-1"))

    def test_doi_target_mismatch_and_truncated_author_list(self) -> None:
        class _MockClient:
            s2_throttled = True
        mock_http = _MockClient()
        orig_resolve = sg.resolve_paper
        orig_cr = sg.check_crossref_integrity

        def _fake_resolve(_http, query: str):
            if "10.1038/wrong-doi" in query:
                return {
                    "canonical_id": "doi:10.1038/wrong-doi",
                    "title": "Completely Unrelated Quantum Photonics Experiment",
                    "authors": ["Bob Laser"],
                    "year": 2024,
                    "venue": "Nature Physics",
                    "doi": "10.1038/wrong-doi",
                    "is_published_venue": True,
                }
            return {
                "canonical_id": "doi:10.1038/true-doi",
                "title": "Scaling Laws for Cortical Population Decoding",
                "authors": ["Alice Lin", "Ben Chen", "Cara Wu", "Dan Li", "Eva Xu", "Frank Zhou"],
                "year": 2025,
                "venue": "Nature Neuroscience",
                "doi": "10.1038/true-doi",
                "is_published_venue": True,
            }

        try:
            sg.resolve_paper = _fake_resolve
            sg.check_crossref_integrity = lambda _h, _d: {}
            with tempfile.TemporaryDirectory() as tmp:
                bib_p = Path(tmp) / "refs.bib"
                bib_p.write_text(
                    "@article{lin2025wrongdoi,\n"
                    "  title = {Scaling Laws for Cortical Population Decoding},\n"
                    "  author = {Lin, Alice and Chen, Ben and Wu, Cara and Li, Dan and Xu, Eva and Zhou, Frank},\n"
                    "  doi = {10.1038/wrong-doi},\n"
                    "  year = {2025}\n"
                    "}\n"
                    "@article{lin2025trunc,\n"
                    "  title = {Scaling Laws for Cortical Population Decoding},\n"
                    "  author = {Lin, Alice and Chen, Ben},\n"
                    "  journal = {Nature Neuroscience},\n"
                    "  year = {2025}\n"
                    "}\n",
                    encoding="utf-8",
                )
                rep = sg.verify_bibliography(mock_http, str(bib_p), [])
                by_key = {r["key"]: r for r in rep["entries"]}
                self.assertEqual(by_key["lin2025wrongdoi"]["status"], "DOI_TARGET_MISMATCH")
                self.assertIn("Quantum Photonics", by_key["lin2025wrongdoi"]["doi_misdirected_to_title"])
                self.assertEqual(by_key["lin2025wrongdoi"]["resolved"]["doi"], "10.1038/true-doi")
                self.assertEqual(by_key["lin2025trunc"]["status"], "TRUNCATED_AUTHOR_LIST")
                self.assertEqual(by_key["lin2025trunc"]["truncated_author_list"]["canonical_count"], 6)
        finally:
            sg.resolve_paper = orig_resolve
            sg.check_crossref_integrity = orig_cr


class TestMatrixAndCitationMapCompilers(unittest.TestCase):
    def test_booktabs_tabularx_math_and_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_json = Path(tmp) / "rows.json"
            in_json.write_text(
                json.dumps(
                    {
                        "rows": [
                            {
                                "included": True,
                                "citation_label": r"Rafailov et al. \citep{rafailov2023dpo}",
                                "core_mechanism": "Closed-form mapping from optimal policy $\\pi^*$ to implicit reward without PPO rollouts in long-horizon settings",
                                "win_rate": "61.4 ± 1.2%",
                                "provenance_tier": "latex_source",
                                "provenance_anchor": "Table 1",
                                "verbatim_quote": "Outperforms PPO.",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            out_dir = Path(tmp) / "out"
            subprocess.run(
                [
                    sys.executable,
                    str(MATRIX_SCRIPT),
                    str(in_json),
                    "--out-dir",
                    str(out_dir),
                    "--columns",
                    "citation_label:Study,core_mechanism:Core Mechanism,win_rate:Win Rate (Δ)",
                ],
                check=True,
                capture_output=True,
            )
            tex = (out_dir / "comparison_table.tex").read_text(encoding="utf-8")
            self.assertIn(r"\begin{tabularx}{\textwidth}", tex)
            self.assertIn(r">{\raggedright\arraybackslash}X", tex)
            self.assertIn(r"\multicolumn{1}{r}{Win Rate ($\Delta$)}", tex)
            self.assertIn(r"\citep{rafailov2023dpo}", tex)
            self.assertIn(r"$\pi^*$", tex)
            self.assertIn(r"61.4 $\pm$ 1.2\%", tex)
            self.assertNotIn("|", tex.split(r"\toprule")[1])

    def test_citation_map_offline_html_and_copy_bibtex(self) -> None:
        sample_graph = {
            "seeds": [{"canonical_id": "doi:10.1/seed"}],
            "nodes": [
                {
                    "canonical_id": "doi:10.1/seed",
                    "role": "seed",
                    "title": "Seed Paper",
                    "authors": ["Alice Zhang"],
                    "year": 2024,
                    "venue": "ICLR",
                    "is_published_venue": True,
                    "doi": "10.1/seed",
                    "citation_count": 120,
                }
            ],
            "edges": [],
        }
        html = rcm.render_html(sample_graph, mode="standalone", title="Test Map")
        self.assertIn("btnCopyBib", html)
        self.assertIn("Copy BibTeX", html)
        self.assertIn('[class*="bg-[var(--card)]"]', html)
        self.assertIn("Unknown != 0", html)
        self.assertIn("'Unknown'", html)


class TestProseVisualSymbiosisLinter(unittest.TestCase):
    def test_detects_orphans_out_of_order_pointer_topics_and_weak_captions(self) -> None:
        bad_tex = r"""
        Figure~\ref{fig:second} shows that loss decreases.
        Later we mention accuracy (Fig.~\ref{fig:first}) and a missing ref (Tab.~\ref{tab:ghost}).

        \begin{figure}[t]
          \caption{Relationship between width and validation loss.}
          \label{fig:first}
        \end{figure}

        \begin{figure}[t]
          \caption{Spectral gating preserves constant validation loss up to 128k tokens.}
          \label{fig:second}
        \end{figure}

        \begin{table}[t]
          \caption{Ablation across tokenization granularities.}
          \label{tab:orphan}
        \end{table}
        """
        rep = lmv.lint_tex_source(bad_tex)
        self.assertFalse(rep["clean"])
        self.assertEqual([o["label"] for o in rep["orphan_visuals"]], ["tab:orphan"])
        self.assertEqual([o["label"] for o in rep["out_of_order_callouts"]], ["fig:first"])
        self.assertEqual(rep["undefined_visual_refs"], ["tab:ghost"])
        self.assertEqual(len(rep["pointer_topic_sentences"]), 1)
        self.assertEqual([w["label"] for w in rep["weak_descriptive_figure_captions"]], ["fig:first"])

    def test_clean_manuscript_passes(self) -> None:
        good_tex = r"""
        Spectral gating preserved constant loss up to 128k tokens (Fig.~\ref{fig:scaling}),
        cutting decoding latency 3.1-fold over Flash-2 (Table~\ref{tab:latency}).

        \begin{figure}[t]
          \caption{\textbf{Spectral gating preserves constant loss up to 128k tokens.} Validation perplexity across context lengths ($n=5$ seeds, 95\% CI).}
          \label{fig:scaling}
        \end{figure}

        \begin{table}[t]
          \caption{Wall-clock decoding latency across sequence lengths.}
          \label{tab:latency}
        \end{table}
        """
        rep = lmv.lint_tex_source(good_tex)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))

    def test_abstract_abt_explicit_and_implicit_scaffolding_pass(self) -> None:
        explicit_abt_tex = r"""
        \begin{abstract}
        Long-context language models rely on key-value caches during autoregressive decoding.
        At 128k tokens, cache memory exceeds model weights, and uniform token eviction erases rare retrieval anchors.
        However, existing importance scorers recompute dense attention weights at quadratic cost.
        To preserve retrieval anchors in linear time, we introduce spectral anchor routing, reducing cache memory 4.2-fold with zero recall loss.
        \end{abstract}
        """
        rep_exp = lmv.lint_tex_source(explicit_abt_tex)
        self.assertTrue(rep_exp["clean"], msg=json.dumps(rep_exp, indent=2))
        self.assertTrue(rep_exp["abstract_narrative"]["present"])
        self.assertEqual(rep_exp["counts"]["abstract_narrative_warnings"], 0)

        # Removable-scaffolding ABT (no literal 'but'/'however', uses concrete bottleneck/failure verb)
        implicit_abt_tex = r"""
        \abstract{
          Mixture-of-experts transformers scale parameter capacity at constant per-token FLOPs.
          Under domain shift, top-k token routing collapses onto two dominant experts and degrades tail-class accuracy by 14\%.
          To restore balanced utilization without auxiliary loss tuning, we introduce sinkhorn Sink-Gate routing.
          Across six benchmarks, Sink-Gate recovers full dense accuracy at 1.9x higher throughput.
        }
        """
        rep_imp = lmv.lint_tex_source(implicit_abt_tex)
        self.assertTrue(rep_imp["clean"], msg=json.dumps(rep_imp, indent=2))
        self.assertEqual(rep_imp["counts"]["abstract_narrative_warnings"], 0)

    def test_abstract_aaa_dhy_and_premature_openers_flagged(self) -> None:
        aaa_tex = r"""
        \begin{abstract}
        Graph neural networks aggregate neighborhood representations across molecular topologies.
        Message passing layers compute permutation-equivariant node embeddings at each hop.
        Readout pooling combines node vectors into graph-level molecular descriptors.
        Benchmark evaluations report validation scores across twelve quantum chemistry properties.
        \end{abstract}
        """
        rep_aaa = lmv.lint_tex_source(aaa_tex)
        self.assertFalse(rep_aaa["clean"])
        codes_aaa = [w["code"] for w in rep_aaa["abstract_narrative"]["warnings"]]
        self.assertIn("NO_CONTRADICTION_AAA_ABSTRACT", codes_aaa)

        dhy_tex = r"""
        \begin{abstract}
        We measured expert activation entropy across sixteen sparse language models.
        Despite auxiliary load-balancing penalties, routing entropy drops during mid-training.
        However, increasing the balance coefficient degrades perplexity on code tokens.
        Yet freezing router logits early prevents specialization on reasoning benchmarks.
        \end{abstract}
        """
        rep_dhy = lmv.lint_tex_source(dhy_tex)
        self.assertFalse(rep_dhy["clean"])
        codes_dhy = [w["code"] for w in rep_dhy["abstract_narrative"]["warnings"]]
        self.assertIn("ZERO_CONTEXT_ACTION_OPENER", codes_dhy)
        self.assertIn("CONSECUTIVE_CONTRADICTION_ZIGZAG", codes_dhy)

        bare_s1_tex = r"""
        \begin{abstract}
        However, sparse attention kernels underutilize tensor cores at batch size one.
        To saturate memory bandwidth, we tile key-value blocks across warp groups.
        \end{abstract}
        """
        rep_bare = lmv.lint_tex_source(bare_s1_tex)
        self.assertFalse(rep_bare["clean"])
        codes_bare = [w["code"] for w in rep_bare["abstract_narrative"]["warnings"]]
        self.assertIn("PREMATURE_CONTRADICTION_OPENER", codes_bare)

        # --no-abstract-lint bypasses abstract warnings
        rep_suppressed = lmv.lint_tex_source(bare_s1_tex, check_abstract=False)
        self.assertTrue(rep_suppressed["clean"])
        self.assertEqual(rep_suppressed["counts"]["abstract_narrative_warnings"], 0)

    def test_assertion_evidence_visual_inventory_and_topic_captions(self) -> None:
        tex = r"""
        \section{Introduction}
        Standard eviction drops dormant keys, whereas spectral sketching preserves them (Fig.~\ref{fig:overview}).

        \begin{figure}[t]
          \caption{Overview of Spectral Anchor Routing comparing dense eviction and rank-16 sketching.}
          \label{fig:overview}
        \end{figure}

        \section{Experiments}
        Rank-16 sketches recover 99.1\% recall across distances (Fig.~\ref{fig:mech}a--b).
        Ablation sweeps are reported in Fig.~\ref{fig:ablation}.

        \begin{figure}[t]
          \caption{\textbf{Rapid singular-value decay enables compact key sketches.} (a) Dormant-head recall vs. distance. (b) Key spectrum decay. (c) Uncited warmup loss curve.}
          \label{fig:mech}
        \end{figure}

        \begin{figure}[t]
          \caption{Ablation study on routing temperature and sketch rank.}
          \label{fig:ablation}
        \end{figure}
        """
        rep = lmv.lint_tex_source(tex)
        self.assertFalse(rep["clean"])
        # Overview schematic is allowed; empirical topic-label 'Ablation study on...' is flagged!
        self.assertEqual([w["label"] for w in rep["weak_descriptive_figure_captions"]], ["fig:ablation"])
        inv_by_label = {item["label"]: item for item in rep["visual_inventory"]}
        self.assertEqual(inv_by_label["fig:overview"]["section"], "Introduction")
        self.assertEqual(inv_by_label["fig:mech"]["section"], "Experiments")
        self.assertEqual(inv_by_label["fig:mech"]["subpanels_declared"], ["a", "b", "c"])
        self.assertEqual(inv_by_label["fig:mech"]["subpanels_explicitly_cited"], ["a", "b"])
        self.assertEqual(inv_by_label["fig:mech"]["uncited_subpanels_hint"], ["c"])
        self.assertIn("Rank-16 sketches recover", inv_by_label["fig:mech"]["first_callout_sentence"])

    def test_cross_table_silent_drift_flagged_and_protocol_badges_allowed(self) -> None:
        tex = r"""
        \section{Results}
        Main benchmark scores appear in Table~\ref{tab:main}, supplementary breakdowns in Table~\ref{tab:supp_drift} and Table~\ref{tab:supp_p2},
        and single-cohort checks in Table~\ref{tab:cohort_x} and Table~\ref{tab:cohort_y}.

        \begin{table}[t]
          \caption{Cross-cohort outer-fold $R^2$ under full-rank inputs.}
          \label{tab:main}
          \begin{tabular}{lrr}
            \toprule
            Method & Bench-Alpha & Bench-Beta V4 \\
            \midrule
            Div. Norm. & \textbf{0.2106} & 0.2911 \\
            Spectral Gate & 0.2240 & 0.3055 \\
            \bottomrule
          \end{tabular}
        \end{table}

        \begin{table}[t]
          \caption{Supplementary multirow table with silent pooled-vs-macro drift on Bench-Alpha and valid 2-digit rounding on Bench-Beta V4.}
          \label{tab:supp_drift}
          \begin{tabular}{llrr}
            \toprule
            Cohort & Method & Test $R^2$ & Latency (ms) \\
            \midrule
            \multirow{2}{*}{Bench-Alpha} & Div. Norm. & 0.2071 & 12.4 \\
             & Spectral Gate & 0.2240 & 14.1 \\
            Bench-Beta V4 & Div. Norm. & 0.29 & 18.2 \\
            \bottomrule
          \end{tabular}
        \end{table}

        \begin{table}[t]
          \caption{Dimension-matched SVD ablation (Protocol P2: rank-96 native SVD).}
          \label{tab:supp_p2}
          \begin{tabular}{lrr}
            \toprule
            Method & Bench-Alpha & Bench-Beta V4 \\
            \midrule
            Div. Norm. & 0.1995 & 0.2724 \\
            \bottomrule
          \end{tabular}
        \end{table}

        \begin{table}[t]
          \caption{Accuracy on Cohort-X.}
          \label{tab:cohort_x}
          \begin{tabular}{lr}
            \toprule
            Method & Accuracy \\
            \midrule
            Spectral Gate & 84.2 \\
            \bottomrule
          \end{tabular}
        \end{table}

        \begin{table}[t]
          \caption{Accuracy on Cohort-Y.}
          \label{tab:cohort_y}
          \begin{tabular}{lr}
            \toprule
            Method & Accuracy \\
            \midrule
            Spectral Gate & 71.9 \\
            \bottomrule
          \end{tabular}
        \end{table}
        """
        rep = lmv.lint_tex_source(tex)
        self.assertFalse(rep["clean"])
        # Exactly 1 conflict: Bench-Alpha + Div. Norm. (0.2106 vs 0.2071); Protocol P2, 0.29 rounding, and Cohort-X/Y do NOT false-flag!
        self.assertEqual(len(rep["cross_table_conflicts"]), 1, msg=json.dumps(rep["cross_table_conflicts"], indent=2))
        conflict = rep["cross_table_conflicts"][0]
        self.assertEqual(conflict["table_a"], "tab:main")
        self.assertEqual(conflict["table_b"], "tab:supp_drift")
        self.assertAlmostEqual(conflict["abs_diff"], 0.0035, places=6)

    def test_abstract_body_stale_metric_flagged_and_derived_delta_allowed(self) -> None:
        tex = r"""
        \begin{abstract}
        Long-context retrieval models rely on cached keys.
        However, uniform eviction degrades multi-hop accuracy at 128k tokens.
        To preserve dormant cues, we introduce Spectral Gate, reaching 91.5\% accuracy (+3.2 percentage points over eviction) and 0.2189 mean $R^2$.
        \end{abstract}

        \section{Experiments}
        Spectral Gate improved accuracy over eviction across benchmarks (Table~\ref{tab:res}).

        \begin{table}[t]
          \caption{Retrieval accuracy and $R^2$ across models.}
          \label{tab:res}
          \begin{tabular}{lrr}
            \toprule
            Method & Retrieval Acc. & Test $R^2$ \\
            \midrule
            Eviction & 88.3 & 0.1950 \\
            Spectral Gate & 91.5 & 0.2106 \\
            \bottomrule
          \end{tabular}
        \end{table}
        """
        rep = lmv.lint_tex_source(tex)
        self.assertFalse(rep["clean"])
        # 91.5 matches directly, 3.2 matches 91.5 - 88.3, while stale 0.2189 is flagged!
        self.assertEqual([u["number"] for u in rep["abstract_unmatched_numbers"]], ["0.2189"])

    def test_priority_order_uncited_origin_overlap_and_dropped_citations(self) -> None:
        # Self-contribution origin claims are exempt
        self_tex = r"""
        \section{Introduction}
        In this paper, we introduce the first linear-time anchor router for long-context decoding.
        """
        self.assertTrue(lmv.lint_tex_source(self_tex)["clean"])

        # Inverted priority citation order + uncited historical origin claim + 8-key section overlap + dropped baseline cite
        shared_cites = r"\citep{r1, r2, r3, r4, r5, r6, r7, r8}"
        flawed_tex = (
            "\\section{Introduction}\n"
            "Object selectivity in inferotemporal cortex was first shown in macaques \\citep{tanaka1996, desimone1984}.\n"
            "Non-invasive magnetic cortex stimulation was pioneered in human motor cortex.\n"
            f"Prior work explored routing {shared_cites}.\n"
            "\\section{Related Work}\n"
            f"The same argument is repeated with identical citations {shared_cites}.\n"
        )
        baseline_tex = flawed_tex + "\nEarlier foundation \\citep{barker1985tms}.\n"
        rep = lmv.lint_tex_source(
            flawed_tex,
            bib_years={"tanaka1996": 1996, "desimone1984": 1984},
            baseline_tex=baseline_tex,
        )
        self.assertFalse(rep["clean"])
        p_codes = {it["code"] for it in rep["priority_claim_issues"]}
        self.assertEqual(p_codes, {"OUT_OF_ORDER_PRIORITY_CITATIONS", "UNCITED_ORIGIN_CLAIM"})
        inv = next(it for it in rep["priority_claim_issues"] if it["code"] == "OUT_OF_ORDER_PRIORITY_CITATIONS")
        self.assertEqual(inv["expected_oldest_first"], ["desimone1984", "tanaka1996"])
        self.assertEqual(len(rep["section_citation_overlaps"]), 1)
        self.assertEqual(rep["section_citation_overlaps"][0]["shared_count"], 8)
        self.assertEqual(rep["dropped_baseline_citations"], ["barker1985tms"])

    def test_multi_root_companion_supplement_mismatch_rivals_and_blind_pdf_pack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "manuscript"
            pdir.mkdir()
            main_tex = (
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "\\section{Results}\n"
                "Capped-Ratio improves ranking slightly (Table~\\ref{tab:ranking}).\n"
                "Within-item fixed-effects endorsement slopes remain positive across cohorts (Companion Table~S2).\n"
                "Additional diagnostics appear in Companion Table~S5.\n"
                "\\begin{table}[t]\n"
                "  \\caption{Slate ranking z-scores across methods.}\n"
                "  \\label{tab:ranking}\n"
                "  \\begin{tabular}{lr}\n"
                "    \\toprule\n"
                "    Method & Ranking z \\\\\n"
                "    \\midrule\n"
                "    Uncapped-MSE & 1.12 \\\\\n"
                "    Capped-Ratio & \\textbf{1.90} \\\\\n"
                "    Binary-Overplay & 3.55 \\\\\n"
                "    \\bottomrule\n"
                "  \\end{tabular}\n"
                "\\end{table}\n"
                "\\end{document}\n"
            )
            supp_tex = (
                "\\documentclass{article}\n"
                "\\begin{document}\n"
                "\\begin{table}[t]\n"
                "  \\caption{Cohort sample sizes and duration quantiles.}\n"
                "  \\label{tab:s1_cohorts}\n"
                "\\end{table}\n"
                "\\begin{table}[t]\n"
                "  \\caption{Exposure-slot and rank-inflation scale localization.}\n"
                "  \\label{tab:s2_scale_loc}\n"
                "  \\begin{tabular}{lr}\n"
                "    \\toprule\n"
                "    Diagnostic & Value \\\\\n"
                "    \\midrule\n"
                "    Slot exposure inflation & 0.42 \\\\\n"
                "    \\bottomrule\n"
                "  \\end{tabular}\n"
                "\\end{table}\n"
                "\\end{document}\n"
            )
            (pdir / "main.tex").write_text(main_tex, encoding="utf-8")
            (pdir / "supplementary.tex").write_text(supp_tex, encoding="utf-8")
            (pdir / "main.pdf").write_bytes(b"%PDF-1.4 mock main")
            (pdir / "supplementary.pdf").write_bytes(b"%PDF-1.4 mock supp")
            (pdir / "metrics.json").write_text("{}", encoding="utf-8")

            full_t, supp_t, roots = lmv.discover_manuscript_roots(pdir)
            self.assertIsNotNone(supp_t)
            rep = lmv.lint_tex_source(full_t, check_abstract=False, supplement_tex=supp_t)
            self.assertFalse(rep["clean"])
            supp_codes = {it["code"] for it in rep["companion_supplement_issues"]}
            self.assertEqual(
                supp_codes,
                {"GHOST_SUPPLEMENT_CALLOUT", "SUPPLEMENT_CALLOUT_TOPIC_MISMATCH"},
                msg=json.dumps(rep["companion_supplement_issues"], indent=2),
            )
            # Undiscussed Binary-Overplay (3.55) strictly beats bolded/discussed Capped-Ratio (1.90)!
            self.assertEqual(len(rep["unexplained_superior_rows"]), 1)
            self.assertEqual(rep["unexplained_superior_rows"][0]["winning_row"], "Binary-Overplay")

            # Physical zero-source Blind PDF Packager copies ONLY main.pdf + supplementary.pdf + prompt
            pack_dir = Path(tmp) / "isolated_blind_pack"
            pack_rep = lmv.stage_blind_pdf_pack(pdir, pack_dir, roots)
            self.assertTrue(pack_rep["zero_source_leakage_verified"])
            self.assertEqual(sorted(pack_rep["staged_pdfs"]), ["main.pdf", "supplementary.pdf"])
            self.assertFalse((pack_dir / "main.tex").exists())
            self.assertFalse((pack_dir / "metrics.json").exists())
            self.assertTrue((pack_dir / "BLIND_REFEREE_PROMPT.md").is_file())

    def test_surface_linkage_pdf_log_and_three_way_rebuttal_verifier(self) -> None:
        flawed_surface = (
            "\\section{Results}\n"
            "Prior work \\citep{smith2020} established baselines, whereas newer studies [12] failed.\n"
            "Accuracy gains appear in Figure~\\ref{tab:scores} [claim: C1].\n"
            "Archive link: https://doi.org/10.1002/(SICI)1097-0258(1998).\n"
            "\\begin{table}[t]\\caption{Scores across splits.}\\label{tab:scores}\\end{table}\n"
        )
        rep = lmv.lint_tex_source(flawed_surface, check_abstract=False)
        self.assertFalse(rep["clean"])
        surf_codes = {it["code"] for it in rep["surface_and_linkage_issues"]}
        self.assertEqual(
            surf_codes,
            {"CROSS_TYPE_REF_MISMATCH", "UNLINKED_LITERAL_CITATION", "WORKFLOW_NARRATION_LEAK", "UNENCODED_PAREN_DOI"},
        )

        # Compiled PDF + .log + 3-way rebuttal package checks
        with tempfile.TemporaryDirectory() as tmp:
            pdf_p = Path(tmp) / "main.pdf"
            log_p = Path(tmp) / "main.log"
            pdf_p.write_bytes(
                b"%PDF-1.4\n<< /Type /Pages /Count 5 >>\n<< /Type /Page >>\n"
                b"<< /Subtype /Type3 >>\n<< /Type /FontDescriptor /FontName /CustomSans >>\n"
            )
            log_p.write_text(
                "Missing character: There is no \u2260 in font cmr10!\n"
                "Overfull \\hbox (24.5pt too wide) in paragraph at lines 40--45\n",
                encoding="utf-8",
            )
            pdf_rep = lmv.audit_compiled_pdf_and_log(pdf_p, log_p)
            p_codes = {it["code"] for it in pdf_rep["issues"]}
            self.assertEqual(
                p_codes,
                {"MISSING_GLYPH_IN_TEX_LOG", "SEVERE_OVERFULL_HBOX", "BITMAP_TYPE3_FONT_DETECTED", "UNEMBEDDED_PDF_FONT", "PDF_PAGE_COUNT_CORRUPTION"},
            )

            clean_ms = r"Rank-16 sketching preserves 99.1\% recall across all 8 subjects."
            marked_bad = r"Rank-16 sketching \deleted{old} \added{preserves 98.0\% recall} across all 8 subjects."
            resp_bad = (
                "\\ReviewerComment{ clarify recall }\n"
                "\\AuthorResponse{Updated.}\n"
                "\\AuthorResponse{Extra unmatched block.}\n"
                "\\RevisedExcerpt{Rank-16 sketching preserves 99.9\\% recall across all 12 subjects.}\n"
            )
            rev_rep = lmv.audit_revision_package(clean_ms, resp_bad, marked_bad)
            r_codes = {it["code"] for it in rev_rep["issues"]}
            self.assertEqual(
                r_codes,
                {"QUOTE_NOT_IN_MANUSCRIPT", "COMMENT_RESPONSE_COUNT_MISMATCH", "CLEAN_MARKED_TEXT_MISMATCH"},
            )


class TestScientificComputingTools(unittest.TestCase):
    def test_scaffold_project_passes_strict_audit_and_rejects_bad_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_dir = Path(tmp) / "2026-spectral-solver"
            pkg_name = srp.derive_package_name(proj_dir.name)
            self.assertEqual(pkg_name, "proj_2026_spectral_solver")
            spec = srp.ScaffoldSpec(
                project_dir=proj_dir,
                dist_name="spectral-solver",
                pkg_name=pkg_name,
                author="🧪 Unit Test Lab",
                license_id="MIT",
                python_req=">=3.11",
            )
            written = srp.scaffold_project(spec)
            self.assertEqual(len(written), 20)
            self.assertTrue((proj_dir / "CITATION.cff").is_file())
            self.assertTrue((proj_dir / "data/raw/README.md").is_file())
            self.assertTrue((proj_dir / "doc/manuscript/.gitkeep").is_file())
            self.assertTrue((proj_dir / "tests/fixtures/.gitkeep").is_file())
            import tomllib
            parsed_toml = tomllib.loads((proj_dir / "pyproject.toml").read_text(encoding="utf-8"))
            self.assertEqual(parsed_toml["project"]["authors"][0]["name"], "🧪 Unit Test Lab")
            with self.assertRaises(ValueError):
                srp.derive_package_name("numpy")

            report = asp.audit_target(proj_dir)
            self.assertTrue(report["clean"], msg=json.dumps(report, indent=2))

            # Provenance writer must reject manuscript-numbered placeholder filenames
            prov_mod = load_module(
                "scaffolded_prov",
                proj_dir / "src" / pkg_name / "provenance.py",
            )
            with self.assertRaises(ValueError):
                prov_mod.write_provenance_json(
                    proj_dir / "results" / "fig_3a.json",
                    {"seed": 1},
                )

    def test_python_auditor_catches_google_style_and_numerical_hazards(self) -> None:
        bad_code = """
import os, sys
from math import exp
from .helpers import *

np.random.seed(42)

def run_sim(x: np.ndarray, p: float, a, b, c, d, e, f, cache=[]):
    assert p > 0
    if p < 0.0 or p > 1.0:
        raise ValueError("bad p")
    if not x:
        return None
    if p == 0.1:
        logger.info(f"hit {p}")
    fh = open("results/fig_2b.csv", "w")
    plt.savefig("results/plot.jpg")
    try:
        fh.write("x")
    except:
        pass
    try:
        fh.close()
    except Exception:
        pass
    return exp(p)
"""
        with tempfile.TemporaryDirectory() as tmp:
            bad_py = Path(tmp) / "bad_sim.py"
            bad_py.write_text(bad_code, encoding="utf-8")
            rep = asp.audit_target(bad_py)
            self.assertFalse(rep["clean"])
            rules = set(rep["counts"]["by_rule"].keys())
            expected_rules = {
                "missing_docstring",
                "multiple_imports_on_line",
                "symbol_import_instead_of_module",
                "relative_import",
                "wildcard_import",
                "unprotected_top_level_exec",
                "legacy_global_rng",
                "mutable_default_arg",
                "too_many_arguments",
                "assert_public_precondition",
                "nan_unsafe_range_check",
                "ambiguous_array_truthiness",
                "exact_float_equality",
                "fstring_in_logging",
                "unclosed_resource",
                "non_semantic_artifact_path",
                "jpeg_scientific_figure",
                "bare_except",
                "swallowed_broad_except",
            }
            self.assertTrue(
                expected_rules.issubset(rules),
                msg=f"Missing rules: {expected_rules - rules}",
            )

            # Targeted inline suppression silences single lines cleanly
            suppressed_py = Path(tmp) / "suppressed.py"
            suppressed_py.write_text(
                '"""Clean module."""\n\nimport random\n\n\ndef sample() -> float:\n'
                '    """Samples with explicit noqa."""\n'
                "    return random.random()  # noqa: legacy_global_rng\n",
                encoding="utf-8",
            )
            rep_sup = asp.audit_target(suppressed_py)
            self.assertTrue(rep_sup["clean"], msg=json.dumps(rep_sup, indent=2))

            fit_plot_py = Path(tmp) / "fit_plot_hazards.py"
            fit_plot_py.write_text(
                '"""Fit and plot checks."""\n\nimport scipy.optimize as opt\n\n\n'
                "def fit_and_label(ax, fn, x, y, yerr):\n"
                '    """Runs weighted curve fit and rotated annotation."""\n'
                "    popt, pcov = opt.curve_fit(fn, x, y, sigma=yerr)\n"
                '    ax.text(0.1, 0.2, "tag", rotation=35, ha="right")\n'
                "    return popt, pcov\n",
                encoding="utf-8",
            )
            rep_fp = asp.audit_target(fit_plot_py)
            fp_rules = set(rep_fp["counts"]["by_rule"].keys())
            self.assertIn("curve_fit_missing_absolute_sigma", fp_rules)
            self.assertIn("rotated_text_missing_anchor_mode", fp_rules)


class TestScientificIdeationTools(unittest.TestCase):
    def test_starter_template_passes_cleanly_and_ranks_pareto_front(self) -> None:
        rep = lri.audit_portfolio(lri._STARTER_TEMPLATE)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))
        self.assertEqual(rep["counts"]["pareto_optimal"], 2)
        md = lri.render_markdown_brief(lri._STARTER_TEMPLATE, rep)
        self.assertIn("Tier 1 (Optimal)", md)
        self.assertIn("Experimentum Crucis", md)

    def test_ideation_linter_flags_slop_pet_hypothesis_and_dominated_traps(self) -> None:
        flawed_portfolio = {
            "topic": "Test topic",
            "constraints": {"max_crucial_test_hours": 4.0},
            "candidates": [
                {
                    "id": "slop_1",
                    "title": "Semantic Resonance Pivot Constellation for Reasoning",
                    "archetype": "algorithmic_mechanism",
                    "c_abt": "Large language models use transformers and we add a new module and benchmark it.",
                    "attack_vector": "too short",
                    "competing_hypotheses": ["Only my pet hypothesis H1 works."],
                    "proposed_operator": "Compute quantum resonance thought lattice across layers.",
                    "compute_matched_baseline": "Greedy decoding baseline with matched tokens.",
                    "verified_prior_art": ["Some paper I vaguely remember from 2023"],
                    "crucial_experiment": {
                        "setup": "Full benchmark",
                        "metric": "Accuracy",
                        "kill_condition": "none",
                        "estimated_hours": 48.0,
                    },
                    "cloud_pivot_plan": "Analyze failure modes carefully and adjust.",
                    "scores": {
                        "knowledge_gain": 3.5,
                        "feasibility": 4.0,
                        "attack_clarity": 4.0,
                        "scoop_safety": 5.0,
                    },
                },
                {
                    "id": "slop_2",
                    "title": "Semantic Resonance Pivot Constellation for Better Reasoning",
                    "archetype": "algorithmic_mechanism",
                    "c_abt": "Models struggle on hard tasks, however our module fixes it.",
                    "attack_vector": "Valid twenty-plus character attack description here.",
                    "competing_hypotheses": ["H1: works", "H2: baseline works"],
                    "proposed_operator": "Compute quantum resonance thought lattice across transformer layers.",
                    "compute_matched_baseline": "Matched token budget self-consistency.",
                    "verified_prior_art": ["arXiv:2203.11171"],
                    "crucial_experiment": {
                        "setup": "100 GSM8K items",
                        "metric": "Exact match",
                        "kill_condition": "Kill if <2% gain over self-consistency at k=5.",
                        "estimated_hours": 1.0,
                    },
                    "cloud_pivot_plan": "Pivot to error taxonomy of self-consistency votes.",
                    "scores": {
                        "knowledge_gain": 8.0,
                        "feasibility": 8.5,
                        "attack_clarity": 8.0,
                        "scoop_safety": 7.5,
                    },
                },
            ],
        }
        rep = lri.audit_portfolio(flawed_portfolio)
        self.assertFalse(rep["clean"])
        codes = {iss["code"] for iss in rep["issues"]}
        expected = {
            "MISSING_ABT_CONTRADICTION",
            "SINGLE_PET_HYPOTHESIS",
            "VAGUE_OR_MISSING_SPEC",
            "UNGROUNDED_PRIOR_ART",
            "MISSING_KILL_CONDITION",
            "CRUCIAL_TEST_TOO_SLOW",
            "ANTHROPOMORPHIC_OR_BUZZWORD_SLOP",
            "HARD_LOW_GAIN_TRAP",
            "DUPLICATE_IDEA_PAIR",
        }
        self.assertTrue(expected.issubset(codes), msg=f"Missing codes: {expected - codes}")
        # slop_2 (8.5, 8.0) strictly dominates slop_1 (4.0, 3.5) -> tiers 1 and 2!
        by_id = {r["id"]: r for r in rep["ranked_candidates"]}
        self.assertEqual(by_id["slop_2"]["pareto_tier"], 1)
        self.assertEqual(by_id["slop_1"]["pareto_tier"], 2)

        # Fast-moving scoop window (<6 mo) paired with low weekly bandwidth (<15h/wk) warns
        scoop_p = json.loads(json.dumps(lri._STARTER_TEMPLATE))
        scoop_p["constraints"]["weekly_focus_hours"] = 8.0
        scoop_p["candidates"][0]["scoop_window_months"] = 4
        rep_sc = lri.audit_portfolio(scoop_p)
        self.assertIn("SCOOP_TIMELINE_MISMATCH", {iss["code"] for iss in rep_sc["issues"]})


class TestLLMReviewTriageTools(unittest.TestCase):
    def test_plugin_remains_decoupled_without_always_on_rules(self) -> None:
        self.assertFalse(
            (REPO_ROOT / "plugins/llm-review-triage/rules").exists(),
            "llm-review-triage must stay on-demand without an Always-On rules/ directory.",
        )

    def test_ledger_flags_defensive_plans_round3_drift_and_appeasement(self) -> None:
        rep_clean = arh.summarize_triage_ledger(arh._STARTER_LEDGER)
        self.assertTrue(rep_clean["clean"], msg=json.dumps(rep_clean, indent=2))
        md_brief = arh.render_ledger_markdown(arh._STARTER_LEDGER, rep_clean)
        self.assertIn("Stage-A Item-by-Item Critical Cross-Examination Log", md_brief)

        bad_ledger = {
            "manuscript_title": "Drift & Sycophancy Test",
            "soul_anchor": {
                "core_thesis_kabt": "Valid core thesis with clear [BUT] and [THEREFORE] structure.",
                "paper_archetype": "diagnostic_refutation",
                "disclosed_limitations": ["7B-14B text decoders only."],
                "round_index": 3,
            },
            "comments": [
                {
                    "id": "C1_no_audit",
                    "summary": "Accepted without running Stage-A critical audit",
                    "bucket": "CLARIFY_STRUCTURALLY",
                    "objective_bug": False,
                    "planned_action": "Soften claims and add qualifiers in the abstract.",
                },
                {
                    "id": "C2_sycophancy",
                    "summary": "Sycophantic agreement phrase",
                    "critical_audit": {
                        "manuscript_fact_check": "Checked Section 3 lines 120-140 of the draft.",
                        "premise_validity_challenge": "The reviewer makes a great point about variance.",
                        "first_order_impact": "Moderate impact on bounds.",
                        "survives_scrutiny": True,
                    },
                    "bucket": "CLARIFY_STRUCTURALLY",
                    "objective_bug": False,
                    "planned_action": "Define variance bound explicitly.",
                },
                {
                    "id": "C3_unaudited_accept",
                    "summary": "Failed scrutiny yet still accepted into Stage B",
                    "critical_audit": {
                        "manuscript_fact_check": "Checked Appendix B: baseline grid already present.",
                        "premise_validity_challenge": "Premise is factually wrong; grid was already run.",
                        "first_order_impact": "Zero causal impact.",
                        "survives_scrutiny": False,
                    },
                    "bucket": "CLARIFY_STRUCTURALLY",
                    "objective_bug": False,
                    "planned_action": "Add extra apology footnote anyway.",
                },
                {
                    "id": "C4_sneaky_compromise",
                    "summary": "Rejected bucket yet sneaks a compromise edit",
                    "critical_audit": {
                        "manuscript_fact_check": "Checked Section 6: limitation already stated.",
                        "premise_validity_challenge": "Out-of-scope multimodal request.",
                        "first_order_impact": "Zero impact on text-decoder claim.",
                        "survives_scrutiny": False,
                    },
                    "bucket": "IGNORE_LIMITATION_BOOMERANG",
                    "objective_bug": False,
                    "planned_action": "Add a brief caveat in the Introduction just in case.",
                },
                {
                    "id": "C5_extra_accept",
                    "summary": "Extra non-bug accept in Round 3",
                    "critical_audit": {
                        "manuscript_fact_check": "Checked Section 2 notation definitions.",
                        "premise_validity_challenge": "Symbol k_t was introduced two lines late.",
                        "first_order_impact": "Minor readability stumble.",
                        "survives_scrutiny": True,
                    },
                    "bucket": "CLARIFY_STRUCTURALLY",
                    "objective_bug": False,
                    "planned_action": "Define k_t before Eq. (2).",
                },
            ],
        }
        rep_bad = arh.summarize_triage_ledger(bad_ledger)
        self.assertFalse(rep_bad["clean"])
        codes = {iss["code"] for iss in rep_bad["issues"]}
        expected_codes = {
            "MISSING_CRITICAL_AUDIT",
            "SYCOPHANTIC_AGREEMENT_PHRASE",
            "UNAUDITED_ACCEPTANCE",
            "COMPROMISE_EDIT_ON_REJECTED_COMMENT",
            "DEFENSIVE_ACTION_PLAN",
            "ROUND_3_DRIFT_RISK",
            "UNFILTERED_APPEASEMENT_RISK",
        }
        self.assertTrue(
            expected_codes.issubset(codes),
            msg=f"Missing expected error codes: {expected_codes - codes}",
        )

    def test_diff_audit_catches_bilingual_stacked_hedges_and_allows_exact_scoping(self) -> None:
        before_tex = (
            "\\begin{abstract}\n"
            "Rank-16 sketching eliminates multi-hop retrieval collapse.\n"
            "\\end{abstract}\n"
            "实验表明该方法显著降低了延迟。\n"
        )
        # Clean revision: exact domain scope, zero cowardly qualifier chains!
        after_clean = (
            "\\begin{abstract}\n"
            "Across 7B--14B decoders up to 128k tokens, rank-16 sketching recovers 99.1\\% multi-hop recall.\n"
            "\\end{abstract}\n"
            "在 128k 上下文内，该方法将解码延迟降低了 3.1 倍。\n"
        )
        rep_ok = arh.run_diff_audit(before_tex, after_clean)
        self.assertTrue(rep_ok["clean"], msg=json.dumps(rep_ok, indent=2))

        # Defensive revision: stacked English + Chinese hedges, abstract dilution, & scar tissue!
        after_defensive = (
            "\\begin{abstract}\n"
            "Under certain specific configurations, rank-16 sketching might potentially appear to mitigate collapse.\n"
            "\\end{abstract}\n"
            "It is worth noting that our method is not a panacea.\n"
            "在一定程度上该框架或许可能有望缓解特定场景下的退化。\n"
        )
        rep_bad = arh.run_diff_audit(before_tex, after_defensive)
        self.assertFalse(rep_bad["clean"])
        codes = {f["code"] for f in rep_bad["findings"]}
        self.assertIn("STACKED_HEDGE_CHAIN", codes)
        self.assertIn("APOLOGETIC_SCAR_TISSUE", codes)
        self.assertIn("ABSTRACT_HOOK_HEDGED", codes)

    def test_pre_gate_blocks_illegal_boomerang_on_self_falsification_and_allows_round4_pivot(self) -> None:
        falsified_ledger = {
            "manuscript_title": "Prescriptive Method Contradicted by Supplement",
            "soul_anchor": {
                "core_thesis_kabt": "Bounded surrogate fixes ranking bias [BUT]; three operators lift NDCG [THEREFORE].",
                "paper_archetype": "algorithmic_mechanism",
                "appendix_vs_abstract_verified": False,
                "disclosed_limitations": ["Caption notes p_H = 1.00 on unseen items."],
                "round_index": 4,
            },
            "comments": [
                {
                    "id": "C1_worse_than_random",
                    "summary": "Table S11 shows trained models are worse than uniform random expectation (0.2478 vs 0.2678) on clamped strata.",
                    "critical_audit": {
                        "manuscript_fact_check": "Verified Table S11: zero-parameter prior beats all 22 trained models and p_H = 1.00.",
                        "premise_validity_challenge": "Caption already noted constant duration tie.",
                        "first_order_impact": "Dismissed as already disclosed.",
                        "survives_scrutiny": False,
                    },
                    "bucket": "IGNORE_LIMITATION_BOOMERANG",
                    "objective_bug": False,
                    "planned_action": "None (0 edits).",
                },
                {
                    "id": "C2_genre_pivot",
                    "summary": "Reframe paper as a diagnostic benchmark-invalidity refutation.",
                    "critical_audit": {
                        "manuscript_fact_check": "Confirmed collider selection inversion across all logged slates.",
                        "premise_validity_challenge": "Mathematically sound: clamped strata equal analytical uniform random tie.",
                        "first_order_impact": "Flips paper from self-contradictory method to flagship diagnostic refutation.",
                        "survives_scrutiny": True,
                    },
                    "bucket": "PIVOT_GENRE_OR_THESIS",
                    "fatal_falsification": True,
                    "objective_bug": False,
                    "planned_action": "Execute Tier-3 Cloud Pivot to diagnostic_refutation genre.",
                },
            ],
        }
        rep = arh.summarize_triage_ledger(falsified_ledger)
        self.assertFalse(rep["clean"])
        codes = {iss["code"] for iss in rep["issues"]}
        self.assertIn("UNVERIFIED_SOUL_LOCK_AGAINST_APPENDIX", codes)
        self.assertIn("ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION", codes)
        # C2_genre_pivot in Round 4 with fatal_falsification=True must NOT trigger ROUND_3_DRIFT_RISK!
        self.assertNotIn("ROUND_3_DRIFT_RISK", codes)

    def test_revision_token_conservation_self_undermining_and_review_verifier(self) -> None:
        before = (
            "Rank-16 sketching \\citep{dao2022flash, kwon2023vllm} reaches 99.1\\% recall "
            "(Table~\\ref{tab:main})\\label{sec:res}.\n"
        )
        after_drift = (
            "Unfortunately, rank-8 sketching \\citep{dao2022flash} only achieves 98.4\\% recall.\n"
        )
        rep_drift = arh.run_diff_audit(
            before, after_drift, lock_invariants=True, protected_terms=["rank-16"]
        )
        self.assertFalse(rep_drift["clean"])
        d_codes = {f["code"] for f in rep_drift["findings"]}
        self.assertIn("SELF_UNDERMINING_PHRASE", d_codes)
        self.assertIn("INVARIANT_TOKEN_DRIFT", d_codes)
        self.assertEqual(rep_drift["token_conservation"]["dropped_citations"], ["kwon2023vllm"])
        self.assertEqual(rep_drift["token_conservation"]["dropped_protected_terms"], ["rank-16"])

        rev_txt = (
            'The abstract claims "universal optimality across infinite-horizon reinforcement tasks". '
            "The authors also fail to cite arXiv:2205.14135 and 10.1234/new-work-2026."
        )
        v_rep = arh.verify_external_review(rev_txt, before, bib_text="eprint = {2205.14135}")
        self.assertFalse(v_rep["clean"])
        self.assertEqual(len(v_rep["unverified_reviewer_quotes"]), 1)
        self.assertEqual(v_rep["already_cited_in_manuscript"], ["arXiv:2205.14135"])
        self.assertEqual(v_rep["external_recommended_ids_to_verify"], ["10.1234/new-work-2026"])


class TestFigureAssetAtlasAndDeslopRouter(unittest.TestCase):
    def test_figure_asset_atlas_passes_scientific_python_audit(self) -> None:
        rep = asp.audit_target(FIG_ATLAS_SCRIPT)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))

    def test_auto_router_classifies_ml_neuro_brain_maps_and_ephys(self) -> None:
        r_ml_fig1 = faa.route_figure_task("Design Figure 1 architecture diagram for sparse KV-cache transformer routing")
        self.assertEqual(r_ml_fig1["domain"], "ml")
        self.assertEqual(r_ml_fig1["visual_kind"], "conceptual_figure1_or_schematic")
        self.assertTrue(any("OpenTikZ" in s for s in r_ml_fig1["recommended_stack"]))

        r_neuro_fig1 = faa.route_figure_task("画一张猕猴 V4 Utah array 与人类 7T fMRI 脑编码对比的 Figure 1 范式主图")
        self.assertIn(r_neuro_fig1["domain"], {"neuroscience", "neuroai"})
        self.assertEqual(r_neuro_fig1["visual_kind"], "conceptual_figure1_or_schematic")
        self.assertTrue(any("Bioicons" in s for s in r_neuro_fig1["recommended_stack"]))

        r_brain_map = faa.route_figure_task("Plot Schaefer cortical parcellation R2 across visual cortex ROIs")
        self.assertEqual(r_brain_map["visual_kind"], "neuro_anatomical_or_cortical_map")
        self.assertTrue(any("python-ggseg" in s for s in r_brain_map["recommended_stack"]))

        r_ephys = faa.route_figure_task("Plot Neuropixels single-unit spike raster, PSTH, and MEG scalp topomap")
        self.assertEqual(r_ephys["visual_kind"], "neuro_electrophysiology_or_population_dynamics")
        self.assertTrue(any("mne-python" in s for s in r_ephys["recommended_stack"]))

        r_quant = faa.route_figure_task("Plot latency vs accuracy trade-off across eight quantization baselines")
        self.assertEqual(r_quant["visual_kind"], "quantitative_scientific_chart_or_table")
        self.assertTrue(any("adjustText" in s for s in r_quant["recommended_stack"]))

    def test_fig1_normative_ranking_neuro_filter_and_rivals_mode(self) -> None:
        mock_records = [
            {
                "id": "neurips26-0001",
                "venue": "NeurIPS 2026",
                "tier": "poster",
                "role": "pipeline",
                "title": "Generic Sparse Routing Pipeline",
                "claim": "Our pipeline routes tokens in four stages.",
                "layout": "boxes and arrows",
                "tags": ["sparse-routing", "kv-cache"],
                "img": "cc-by",
            },
            {
                "id": "icml26-0002",
                "venue": "ICML 2026",
                "tier": "oral",
                "role": "prior-vs-ours",
                "title": "Reversible Token Sketching Under Budget Constraints",
                "claim": "Eviction drops dormant keys permanently; sketching retains them.",
                "layout": "2 panels left-to-right",
                "tags": ["sparse-routing", "memory"],
                "img": "cc-by",
            },
            {
                "id": "iclr26-0003",
                "venue": "ICLR 2026",
                "tier": "spotlight",
                "role": "analysis-finding",
                "title": "Cortical fMRI Encoding Under Naturalistic Speech",
                "claim": "Language cortex tracks multi-timescale predictive residuals.",
                "layout": "stimulus timeline + flatmap",
                "tags": ["fmri", "cortex", "sparse-routing"],
                "img": "cc-by",
            },
        ]
        # Normative ranking boosts Oral prior-vs-ours above Poster Bizzwidget pipeline
        hits = faa.search_fig1_records(mock_records, faa.Fig1Query(query="sparse routing", limit=5))
        self.assertEqual(hits[0]["id"], "icml26-0002")

        # --neuro filters strictly to brain/neuroscience entries
        neuro_hits = faa.search_fig1_records(mock_records, faa.Fig1Query(neuro_only=True, limit=5))
        self.assertEqual([h["id"] for h in neuro_hits], ["iclr26-0003"])

        # Rivals mode ranks closest exact tag overlap ("sparse-routing" + "kv-cache") first
        rivals = faa.search_fig1_records(
            mock_records,
            faa.Fig1Query(tags=("sparse-routing", "kv-cache"), rivals_mode=True, limit=2),
        )
        self.assertEqual(rivals[0]["id"], "neurips26-0001")

    def test_opentikz_bioicons_and_deslop_linter(self) -> None:
        mock_tikz = [
            {
                "id": "flash-attention",
                "type": "example",
                "name": "FlashAttention",
                "path": "examples/flash-attention",
                "license": "CC0-1.0",
                "featured": True,
                "requires": ["tikz"],
                "tags": ["attention", "hbm"],
                "domain": ["ml"],
                "description": "SRAM vs HBM tiled attention.",
            }
        ]
        thits = faa.search_opentikz_catalog(mock_tikz, faa.AssetQuery(query="attention", limit=5))
        self.assertEqual(len(thits), 1)
        self.assertEqual(thits[0]["id"], "flash-attention")

        mock_icons = [
            {"name": "Macaque", "category": "Animals", "license": "cc-0", "author": "Ben-Murrell"},
            {"name": "Motor_neuron", "category": "Human_physiology", "license": "cc-by-4.0", "author": "DBCLS"},
        ]
        free_icons = faa.search_bioicons_catalog(mock_icons, faa.AssetQuery(query="macaque neuron", free_only=True))
        self.assertEqual([ic["name"] for ic in free_icons], ["Macaque"])
        self.assertIn("No attribution required", free_icons[0]["attribution"])

        all_icons = faa.search_bioicons_catalog(mock_icons, faa.AssetQuery(query="neuron", free_only=False))
        self.assertIn("via Bioicons.com (CC-BY-4.0)", all_icons[0]["attribution"])

        sloppy_tex = r"""
        \section{Introduction}
        This work delves into the intricate tapestry of sparse attention, highlighting its pivotal importance.
        """
        rep_slop = lmv.lint_tex_source(sloppy_tex)
        self.assertFalse(rep_slop["clean"])
        self.assertGreaterEqual(rep_slop["counts"]["ai_slop_tells"], 2)
        rep_suppressed = lmv.lint_tex_source(sloppy_tex, check_deslop=False)
        self.assertTrue(rep_suppressed["clean"])

    def test_figure_asset_atlas_cli_accepts_both_q_and_query_flags(self) -> None:
        parser = faa.build_parser()
        for subcmd in ("fig1", "tikz", "bioicons"):
            args_short = parser.parse_args([subcmd, "--q", "sparse"])
            args_long = parser.parse_args([subcmd, "--query", "sparse"])
            self.assertEqual(args_short.q, "sparse")
            self.assertEqual(args_long.q, "sparse")

    def test_pdf_svg_effective_font_pt_and_palette_grayscale_audit(self) -> None:
        import zlib

        pal_bad = faa.audit_palette_hex(["#F0E442", "#0072B2", "#0075B0"], min_delta_lstar=10.0)
        self.assertFalse(pal_bad["clean"])
        self.assertTrue(any("LOW_WCAG_CONTRAST" in w for w in pal_bad["warnings"]))
        self.assertTrue(any("GRAYSCALE_COLLISION" in w for w in pal_bad["warnings"]))

        with tempfile.TemporaryDirectory() as tmp:
            # PDF stream scaling 9 pt font by 0.5x CTM -> 4.5 pt (< 5.0 pt threshold)
            stream_bytes = zlib.compress(b"q 0.5 0 0 0.5 0 0 cm BT /F1 9 Tf 1 0 0 1 10 20 Tm (R2) Tj ET Q")
            pdf_p = Path(tmp) / "shrunk.pdf"
            pdf_p.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Length 99 >>\nstream\n" + stream_bytes + b"\nendstream\nendobj\n")
            rep_pdf = faa.audit_pdf_vector_typography(pdf_p, min_pt=5.0)
            self.assertFalse(rep_pdf["clean"])
            self.assertAlmostEqual(rep_pdf["min_effective_font_pt"], 4.5, places=2)

            svg_p = Path(tmp) / "schem.svg"
            svg_p.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 200">'
                '<foreignObject width="10" height="10"/>'
                '<g transform="scale(0.25)"><text font-size="10">tiny</text></g></svg>',
                encoding="utf-8",
            )
            rep_svg = faa.audit_svg_schematic(svg_p, min_pt=5.0, target_width_mm=183.0)
            self.assertFalse(rep_svg["clean"])
            self.assertTrue(any("SVG_FORBIDDEN_TAG" in w for w in rep_svg["warnings"]))
            self.assertTrue(any("SUB_MINIMUM_FONT_PT" in w for w in rep_svg["warnings"]))


class TestManuscriptMetricsCompilerAndDecomposer(unittest.TestCase):
    def test_compiler_passes_strict_scientific_python_audit(self) -> None:
        rep = asp.audit_target(METRICS_COMPILE_SCRIPT)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))

    def test_starter_template_compiles_clean_latex_macros(self) -> None:
        rep = cmm.compile_registry(cmm._STARTER_TEMPLATE)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))
        tex = cmm.render_latex_macros(rep)
        self.assertIn(r"\providecommand{\Metric}[1]", tex)
        self.assertIn(r"\csname srsmetric@nsd_v4_delta_r2\endcsname{0.0180}", tex)
        self.assertIn(r"\csname srsmetric@nsd_v4_delta_r2:pooled\endcsname", tex)
        codes = {w["code"] for w in rep["warnings"]}
        self.assertIn("SINGLE_COHORT_EVIDENCE_MONOCULTURE", codes)

    def test_kitagawa_weight_covariance_sign_reversal_and_loco_leverage(self) -> None:
        # Exact 9:1 trial-weight Simpson reversal (+0.04 on S1, -0.06 on S2 -> pooled +0.03 vs macro -0.01)
        dec = cmm.decompose_unit_effects([0.04, -0.06], [900.0, 100.0])
        self.assertAlmostEqual(dec.macro_mean, -0.01, places=9)
        self.assertAlmostEqual(dec.pooled_weighted, 0.03, places=9)
        self.assertAlmostEqual(dec.weight_covariance_shift, 0.04, places=9)
        self.assertTrue(dec.pooled_vs_macro_sign_flip)
        self.assertEqual(dec.diagnosis, "ARITHMETIC_WEIGHT_REVERSAL")

        # Single-subject outlier driving positive mean while 3 others are negative -> LOCO flips sign!
        dec_loco = cmm.decompose_unit_effects([0.20, -0.02, -0.02, -0.02])
        self.assertGreater(dec_loco.pooled_weighted, 0.0)
        self.assertLess(dec_loco.loco_min_pooled, 0.0)
        self.assertTrue(dec_loco.loco_sign_flip)
        self.assertEqual(dec_loco.diagnosis, "SINGLE_UNIT_OUTLIER_LEVERAGE")

    def test_diff_registries_auto_triages_tier1_vs_tier3_and_harking(self) -> None:
        old_reg = json.loads(json.dumps(cmm._STARTER_TEMPLATE))
        # Minor shift keeping all claims True -> TIER_1_NUMERIC_SYNC
        new_tier1 = json.loads(json.dumps(cmm._STARTER_TEMPLATE))
        new_tier1["provenance"]["git_sha"] = "b2c3d4e"
        new_tier1["metrics"][0]["unit_deltas"] = [0.025, 0.018, 0.014, 0.022, 0.012, 0.019, 0.017, 0.021]
        d_t1 = cmm.diff_registries(old_reg, new_tier1)
        self.assertEqual(d_t1["recommended_revision_tier"], "TIER_1_NUMERIC_SYNC")
        self.assertEqual(len(d_t1["flipped_claims"]), 0)

        # Round-2 reveals negative effect on Subject 5 -> C2_universal_subject_gain flips -> TIER_3!
        new_tier3 = json.loads(json.dumps(cmm._STARTER_TEMPLATE))
        new_tier3["provenance"]["git_sha"] = "c3d4e5f"
        new_tier3["metrics"][0]["unit_deltas"] = [0.024, 0.019, 0.015, 0.021, -0.008, 0.018, 0.016, 0.020]
        new_tier3["claims"][0]["exploratory_post_hoc"] = True
        rep_t3 = cmm.compile_registry(new_tier3)
        self.assertTrue(any(w["code"] == "POST_HOC_EXPLORATORY_CLAIM" for w in rep_t3["warnings"]))
        d_t3 = cmm.diff_registries(old_reg, new_tier3)
        self.assertEqual(d_t3["recommended_revision_tier"], "TIER_3_HOLISTIC_RECONSTRUCTION")
        self.assertEqual([fc["id"] for fc in d_t3["flipped_claims"]], ["C2_universal_subject_gain"])

    def test_floor_genre_meltdown_t0_scale_artifact_and_construct_overclaim_gates(self) -> None:
        prescriptive_flawed = {
            "paper_genre": "prescriptive_method",
            "provenance": {"git_sha": "deadbeef"},
            "protocols": {"P_main": {"cohort_id": "clamped_slate"}},
            "metrics": [
                {
                    "id": "slate_ndcg10",
                    "protocol_id": "P_main",
                    "digits": 4,
                    "value": 0.2514,
                    "primary_benchmark": True,
                    "uniform_random_floor": 0.2678,
                    "zero_param_prior_floor": 0.2678,
                    "holm_p_vs_floor": 1.0,
                    "feature_iqr": 0.0,
                },
                {
                    "id": "closed_loop_entropy",
                    "protocol_id": "P_main",
                    "digits": 2,
                    "value": 3.23,
                    "primary_benchmark": True,
                    "t0_gap": 1.52,
                    "tend_gap": 1.74,
                    "unstandardized_shared_temperature": True,
                    "heldout_endpoint_ci95": [-2.71, 6.48],
                    "heldout_holm_p": 1.0,
                },
                {
                    "id": "clipped_ratio_gain",
                    "protocol_id": "P_main",
                    "digits": 2,
                    "value": 2.40,
                    "math_formula": "E[min(r, 1)]",
                    "forbidden_prose_terms": ["completion lift", "binary completion gain"],
                },
            ],
            "claims": [],
        }
        draft_tex = r"\begin{abstract}Our operator delivers a 2.4x completion lift in closed-loop rollouts.\end{abstract}"
        rep_bad = cmm.compile_registry(prescriptive_flawed, tex_text=draft_tex)
        self.assertFalse(rep_bad["clean"])
        self.assertEqual(rep_bad["recommended_genre_pivot"], "diagnostic_refutation")
        bad_codes = {w["code"] for w in rep_bad["warnings"]}
        self.assertEqual(
            bad_codes,
            {
                "DEGENERATE_CONSTANT_FEATURE_RANDOM_TIE",
                "GENRE_MELTDOWN_TO_DIAGNOSTIC",
                "PRE_EXISTING_T0_SCALE_ARTIFACT",
                "NULL_HELDOUT_DYNAMICAL_ENDPOINT",
                "CONSTRUCT_NAMING_OVERCLAIM",
            },
        )
        macros = cmm.render_latex_macros(rep_bad)
        self.assertIn(r"\csname srsmetric@slate_ndcg10:random_floor\endcsname{0.2678}", macros)

        # Flipping paper_genre to 'diagnostic_refutation' and fixing prose construct name passes cleanly!
        diag_clean = json.loads(json.dumps(prescriptive_flawed))
        diag_clean["paper_genre"] = "diagnostic_refutation"
        rep_diag = cmm.compile_registry(
            diag_clean,
            tex_text=r"\begin{abstract}Curated slates invert clipped ratio E[min(r,1)] below uniform random.\end{abstract}",
        )
        self.assertTrue(rep_diag["clean"], msg=json.dumps(rep_diag, indent=2))
        self.assertIsNone(rep_diag["recommended_genre_pivot"])

    def test_statcheck_p_value_recomputation_and_grim_rational_granularity(self) -> None:
        # GRIM: N=12 integer counts cannot average to 3.45 (41/12=3.4167, 42/12=3.50)
        self.assertFalse(cmm.check_grim_mean("3.45", 12)["reachable"])
        self.assertTrue(cmm.check_grim_mean("3.50", 12)["reachable"])

        prose_ok = "Gain was significant (z = 1.96, p = 0.05; F(2, 27) = 4.20, p = 0.026; chi2(1) = 3.84, p = 0.05)."
        rep_ok = cmm.audit_statistical_prose(prose_ok)
        self.assertTrue(rep_ok["clean"], msg=json.dumps(rep_ok, indent=2))
        self.assertEqual(rep_ok["checked_count"], 3)

        # Decision error: t(18) = 1.50 has two-sided p = 0.1509 (> 0.05), NOT p = 0.02!
        prose_bad = "We observed a strong effect (t(18) = 1.50, p = 0.02)."
        rep_bad = cmm.audit_statistical_prose(prose_bad)
        self.assertFalse(rep_bad["clean"])
        self.assertEqual(rep_bad["issues"][0]["code"], "STATCHECK_DECISION_ERROR")
        self.assertGreater(rep_bad["issues"][0]["recomputed_p"], 0.14)


class TestAuditRegressionSuiteV27(unittest.TestCase):
    def test_all_13_repo_python_files_pass_strict_scientific_audit(self) -> None:
        rep = asp.audit_target(REPO_ROOT / "plugins")
        self.assertEqual(rep["files_scanned"], 13)
        self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))
        self.assertEqual(rep["counts"]["errors"], 0)
        self.assertEqual(rep["counts"]["warnings"], 0)

    def test_yaml_description_under_1024_and_marketplace_descriptions_match(self) -> None:
        for skill_md in sorted((REPO_ROOT / "plugins").rglob("SKILL.md")):
            txt = skill_md.read_text(encoding="utf-8")
            fm = re.match(r"^---\n(.*?)\n---\n", txt, flags=re.DOTALL)
            self.assertIsNotNone(fm, f"Missing YAML frontmatter in {skill_md}")
            fm_block = fm.group(1) + "\n"
            dm = re.search(r"description:\s*>[-+]?\n((?:  .*\n)+)", fm_block)
            if dm:
                desc = " ".join(line.strip() for line in dm.group(1).splitlines())
            else:
                sm = re.search(r"description:\s*(.+)", fm_block)
                desc = sm.group(1).strip() if sm else ""
            self.assertGreater(len(desc), 40, f"Empty description in {skill_md}")
            self.assertLessEqual(len(desc), 1024, f"Description >1024 chars in {skill_md}: {len(desc)}")

        mp = json.loads((REPO_ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(mp["metadata"]["version"], "2.8.0")
        for entry in mp["plugins"]:
            pjson = json.loads((REPO_ROOT / "plugins" / entry["name"] / "plugin.json").read_text(encoding="utf-8"))
            self.assertEqual(entry["description"], pjson["description"], f"Description drift on {entry['name']}")
            self.assertEqual(entry["version"], "2.8.0")

    def test_bib_verify_rejects_short_hallucinated_titles_gates_export_and_upgrades_doi(self) -> None:
        class FakeHttp:
            s2_throttled = False

            def request_json(self, method: str, url: str, params=None, json_body=None, extra_headers=None):
                if "paper/search" in url or "api.openalex.org/works" in url:
                    if "paper/search" in url:
                        return {"data": [{"paperId": "s2_wrong", "title": "Quantum Computing Hardware Survey", "year": 2024, "authors": [{"name": "Alice Smith"}]}]}
                    return {"results": [{"id": "https://openalex.org/W999", "display_name": "Quantum Computing Hardware Survey", "publication_year": 2024, "authorships": [{"author": {"display_name": "Alice Smith"}}]}]}
                return None

        fake_http = FakeHttp()
        self.assertIsNone(sg.resolve_paper(fake_http, "Quantum Marshmallows"))
        rep_halluc = sg.verify_bibliography(fake_http, None, ["Quantum Marshmallows"])
        self.assertFalse(rep_halluc["clean"])
        self.assertEqual(rep_halluc["entries"][0]["status"], "UNVERIFIED_HALLUCINATION_RISK")
        self.assertEqual(rep_halluc["verified_bibtex_bundle"], "")

        with tempfile.TemporaryDirectory() as tmp:
            bib_p = Path(tmp) / "refs.bib"
            tex_p = Path(tmp) / "main.tex"
            bib_p.write_text("@article{fake2025,\n  title={Quantum Marshmallows},\n  author={Doe, Jane},\n  year={2025}\n}\n", encoding="utf-8")
            tex_p.write_text(r"\documentclass{article}\begin{document}See \cite{fake2025}.\end{document}", encoding="utf-8")
            rep_tex = sg.verify_bibliography(fake_http, str(bib_p), [], tex_target=str(tex_p))
            self.assertFalse(rep_tex["clean"])
            self.assertEqual(rep_tex["manuscript_cross_check"]["unverified_or_excluded_cite_keys_in_tex"], ["fake2025"])

        # Published DOI promotion over arXiv 10.48550 DOI + JMLR word-boundary @article preservation
        pre = {"title": "Direct Preference Optimization", "doi": "10.48550/arXiv.2305.18290", "url": "https://arxiv.org/abs/2305.18290", "venue": "arXiv", "is_published_venue": False, "authors": ["Rafael Rafailov"], "year": 2023}
        pub = {"title": "Direct Preference Optimization", "doi": "10.5555/neurips.2023.999", "url": "https://doi.org/10.5555/neurips.2023.999", "venue": "Journal of Machine Learning Research", "is_published_venue": True, "authors": ["Rafael Rafailov"], "year": 2024}
        merged = sg.merge_paper_records(pre, pub)
        self.assertEqual(merged["doi"], "10.5555/neurips.2023.999")
        bib_jmlr = sg.format_canonical_bibtex("rafailov2024dpo", merged)
        self.assertTrue(bib_jmlr.startswith("@article{"), msg=bib_jmlr)

    def test_unpack_corpus_blocks_input_traversal_selects_main_tex_and_preserves_arxiv_url(self) -> None:
        self.assertEqual(upc.extract_arxiv_id("https://arxiv.org/pdf/2305.18290v2.pdf"), "2305.18290v2")
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            secret = troot / "secret.tex"
            secret.write_text("TOP_SECRET_LEAK", encoding="utf-8")
            pdir = troot / "paper"
            pdir.mkdir()
            (pdir / "appendix_a.tex").write_text(r"\documentclass{article}\begin{document}" + ("main result " * 80) + r"\end{document}", encoding="utf-8")
            main_f = pdir / "main.tex"
            main_f.write_text(r"\documentclass{article}\begin{document}Intro \input{../secret}\end{document}", encoding="utf-8")
            flat = upc.flatten_tex_tree(main_f, pdir)
            self.assertNotIn("TOP_SECRET_LEAK", flat)

            import io
            import tarfile
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                for name in ("appendix_a.tex", "main.tex"):
                    data = (pdir / name).read_bytes()
                    ti = tarfile.TarInfo(name=name)
                    ti.size = len(data)
                    tf.addfile(ti, io.BytesIO(data))
            dest = troot / "unpacked"
            extracted = upc._extract_safe_tex_archive(buf.getvalue(), dest / "raw_tex")
            self.assertEqual(upc._select_primary_root_tex(extracted).name, "main.tex")

    def test_evidence_matrix_latex_escapes_and_citation_map_script_xss_guard(self) -> None:
        esc_bracket = cem.latex_escape(r"[abstract-only] costs $100 at C:\data with \textbf{x}", protect_leading_bracket=True)
        self.assertTrue(esc_bracket.startswith("{}[abstract-only]"), msg=esc_bracket)
        self.assertIn(r"\$100", esc_bracket)
        self.assertIn(r"C:\textbackslash{}data", esc_bracket)
        self.assertIn(r"\textbf{x}", esc_bracket)

        with tempfile.TemporaryDirectory() as tmp:
            in_j = Path(tmp) / "empty.json"
            out_d = Path(tmp) / "mat"
            in_j.write_text(json.dumps({"rows": [{"included": False, "citation_label": "Drop", "exclusion_reason": "Off-topic"}]}), encoding="utf-8")
            rc = cem.main([str(in_j), "--out-dir", str(out_d)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_d / "comparison_table.tex").is_file())

        xss_graph = {
            "nodes": [{"canonical_id": "s1", "role": "seed", "title": "Evil </script><script>alert(1)</script>", "year": 1948, "authors": [f"A{i}" for i in range(10)], "citation_count": None}],
            "edges": [],
        }
        html_doc = rcm.render_html(xss_graph, title="Map </title><script>alert(2)</script>", mode="standalone")
        self.assertNotIn("</script><script>alert(1)", html_doc)
        self.assertNotIn("</title><script>alert(2)", html_doc)
        self.assertIn("1948", html_doc)
        self.assertIn("A9", html_doc)

    def test_statcheck_strict_inequality_large_df_chi2_latex_norm_and_inline_grim(self) -> None:
        # Strict inequality: z = 1.93 has p = 0.0536 (> 0.05), so 'p < .05' MUST fail!
        rep_strict = cmm.audit_statistical_prose("Marginal claim (z = 1.93, p < .05).")
        self.assertFalse(rep_strict["clean"])
        self.assertEqual(rep_strict["issues"][0]["code"], "STATCHECK_DECISION_ERROR")

        # Scientific notation & LaTeX math mode
        rep_sci = cmm.audit_statistical_prose(r"Strong effect ($t(24) = 2.50, p \le .05$; z = 5.73, p = 1.0e-8).")
        self.assertTrue(rep_sci["clean"], msg=json.dumps(rep_sci, indent=2))

        # Malformed F(10) single-df
        rep_mal = cmm.audit_statistical_prose("Broken F-test (F(10) = 4.50, p = 0.04).")
        self.assertFalse(rep_mal["clean"])
        self.assertEqual(rep_mal["issues"][0]["code"], "STATCHECK_MALFORMED_DF")

        # Large-df chi2(100000) = 100000 -> p ~ 0.499405 (no OverflowError / 0.0 underflow)
        p_big = cmm.recompute_two_sided_p("chi2", 100000.0, 100000.0)
        self.assertAlmostEqual(p_big, 0.4994, places=3)

        # Inline GRIM check
        rep_grim = cmm.audit_statistical_prose("Likert score improved (M = 3.45, N = 12).", check_grim=True)
        self.assertFalse(rep_grim["clean"])
        self.assertEqual(rep_grim["issues"][0]["code"], "GRIM_GRANULARITY_IMPOSSIBLE")

    def test_metrics_compiler_colon_ban_detokenize_unnormalized_loco_and_diff_deletions(self) -> None:
        with self.assertRaises(ValueError):
            cmm.compile_registry({"protocols": {"P1": {}}, "metrics": [{"id": "bad:colon", "protocol_id": "P1", "value": 1.0}]})

        reg = {
            "paper_genre": "prescriptive_method",
            "provenance": {"git_sha": "111aaaa"},
            "protocols": {"P1": {"cohort_id": "c1"}},
            "metrics": [
                {
                    "id": "m_main",
                    "protocol_id": "P1",
                    "value": 0.40,
                    "ci95_lo": 0.35,
                    "ci95_hi": 0.45,
                    "primary_benchmark": True,
                    "uniform_random_floor": 0.10,
                    "holm_p_vs_floor": 0.001,
                    "feature_iqr": 0.0,
                    "feature_n_unique": 42,
                    "unit_deltas": [0.50, -0.20, 0.30],
                    "unit_weights": [1e14, 1.0, 1.0],
                }
            ],
            "claims": [
                {"id": "c_upper", "metric_id": "m_main", "predicate": "ci95_hi_lt_threshold", "threshold": 0.50, "statement": "Bounded."}
            ],
        }
        compiled = cmm.compile_registry(reg)
        self.assertTrue(compiled["clean"], msg=json.dumps(compiled, indent=2))
        self.assertTrue(any(w["code"] == "SPARSE_ZERO_IQR_FEATURE_NOTE" and not w["blocking"] for w in compiled["warnings"]))
        loco = compiled["metrics"]["m_main"]["decomposition"]
        self.assertLess(loco["loco_min_pooled"], 0.10)  # Dropping unit 0 (weight 1e14) shifts pooled mean from 0.50 to 0.05!
        macros_tex = cmm.render_latex_macros(compiled)
        self.assertIn(r"\detokenize{??#1??}", macros_tex)

        reg_deleted_claim = json.loads(json.dumps(reg))
        reg_deleted_claim["provenance"]["git_sha"] = "222bbbb"
        reg_deleted_claim["claims"] = []
        diff_rep = cmm.diff_registries(reg, reg_deleted_claim)
        self.assertEqual(diff_rep["removed_claims"], ["c_upper"])
        self.assertEqual(diff_rep["recommended_revision_tier"], "TIER_3_HOLISTIC_RECONSTRUCTION")

    def test_visual_linter_macro_expansion_sign_sensitivity_lower_arrows_and_blind_pack(self) -> None:
        macros = "\\expandafter\\def\\csname srsmetric@m_acc\\endcsname{84.2}\n\\newcommand{\\Metric}[1]{\\csname srsmetric@#1\\endcsname}\n"
        tex_macro_ok = r"""
        \begin{abstract}
        Prior routers stall under skew, and static caches overflow memory. However, dynamic paging drops tokens.
        Therefore, we introduce elastic mirroring, reaching \Metric{m_acc}\% accuracy.
        \end{abstract}
        \section{Results}
        Elastic mirroring reached 84.2\% accuracy (Table~\ref{tab:res}).
        \begin{table}[t]\caption{Main results.}\label{tab:res}
        \begin{tabular}{lr}\toprule
        Model & Eval Score \\
        Family & Error $\downarrow$ \\
        \midrule
        PriorRouter & 0.550 \\
        \textbf{ElasticMirror} & 0.420 \\
        UndiscussedHeuristic & 0.310 \\
        \bottomrule\end{tabular}\end{table}
        """
        rep = lmv.lint_tex_source(tex_macro_ok, lmv.LintOptions(macros_tex=macros))
        self.assertEqual(rep["abstract_unmatched_numbers"], [])
        self.assertEqual(len(rep["unexplained_superior_rows"]), 1)
        self.assertEqual(rep["unexplained_superior_rows"][0]["winning_row"], "UndiscussedHeuristic")

        # Sign mismatch (-0.25 vs +0.25) MUST be caught!
        tex_sign_flip = r"\begin{abstract}Context works, but fails. Therefore our gain is +0.25.\end{abstract}\section{Results}Gain was -0.25."
        rep_sign = lmv.lint_tex_source(tex_sign_flip)
        self.assertEqual(len(rep_sign["abstract_unmatched_numbers"]), 1)

        # Nested-brace revision markup stripping
        rev = lmv.audit_revision_package(
            "We improved \\textbf{rank} stability.",
            None,
            "We \\deleted{hurt \\emph{old}}improved \\added{\\textbf{rank}} stability.",
        )
        self.assertTrue(rev["clean"], msg=json.dumps(rev, indent=2))

        # CLI exit codes & blind-PDF pack guards
        self.assertEqual(lmv.main(["/nonexistent/path/main.tex"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp) / "paper"
            pdir.mkdir()
            (pdir / "main.tex").write_text(tex_macro_ok, encoding="utf-8")
            (pdir / "macros.tex").write_text(macros, encoding="utf-8")
            self.assertEqual(lmv.main([str(pdir / "main.tex"), "--macros-tex", str(pdir / "macros.tex"), "--strict"]), 1)
            # Missing compiled PDF -> stage_blind_pdf_pack must mark clean=False
            pack_dir = Path(tmp) / "blind_pack"
            pack_no_pdf = lmv.stage_blind_pdf_pack(pdir, pack_dir, [pdir / "main.tex"])
            self.assertFalse(pack_no_pdf["clean"])
            # Now add main.pdf + response.pdf (rebuttal leak candidate) and verify ONLY main.pdf is copied!
            (pdir / "main.pdf").write_bytes(b"%PDF-1.4 mock main")
            (pdir / "response.pdf").write_bytes(b"%PDF-1.4 secret rebuttal")
            pack_ok = lmv.stage_blind_pdf_pack(pdir, pack_dir, [pdir / "main.tex"])
            self.assertTrue(pack_ok["clean"], msg=json.dumps(pack_ok, indent=2))
            self.assertEqual(pack_ok["staged_pdfs"], ["main.pdf"])
            self.assertFalse((pack_dir / "response.pdf").exists())

    def test_figure_atlas_hf_host_guard_palette_modes_pdf_zlib_and_svg_pt_width(self) -> None:
        self.assertTrue(faa._is_trusted_hf_https_url("https://huggingface.co/datasets/foo"))
        self.assertTrue(faa._is_trusted_hf_https_url("https://cdn-lfs.hf.co/bar"))
        self.assertFalse(faa._is_trusted_hf_https_url("https://evil.example/huggingface.co/steal"))
        self.assertFalse(faa._is_trusted_hf_https_url("http://huggingface.co/insecure"))

        # Matplotlib geometry QA must not false-positive on clean plots with points near spines
        import matplotlib.pyplot as plt
        prc.apply_publication_style()
        fig, ax = plt.subplots(figsize=prc.figsize_for("single"))
        ax.plot([0.0, 0.5, 1.0], [0.0, 0.4, 0.9], marker="o")
        ax.set_xlabel("Normalized Step")
        ax.set_ylabel("Validation Score")
        geom = prc.audit_matplotlib_figure(fig)
        plt.close(fig)
        self.assertTrue(geom["clean"], msg=json.dumps(geom, indent=2))

        # OKABE_ITO_CYCLE passes qualitative mode on both faa and prc while sequential mode enforces strict ΔL* >= 10
        qual_faa = faa.audit_palette_hex(list(prc.OKABE_ITO_CYCLE), mode="qualitative")
        qual_prc = prc.audit_palette_accessibility(list(prc.OKABE_ITO_CYCLE), mode="qualitative")
        self.assertTrue(qual_faa["clean"], msg=json.dumps(qual_faa, indent=2))
        self.assertTrue(qual_prc["clean"], msg=json.dumps(qual_prc, indent=2))
        seq = faa.audit_palette_hex(["#1B1B1B", "#4A4A4A", "#767676"], mode="sequential")
        self.assertTrue(seq["clean"], msg=json.dumps(seq, indent=2))

        with tempfile.TemporaryDirectory() as tmp:
            import zlib
            stream_body = zlib.compress(b"BT /F1 8.0 Tf (Axis Label) Tj ET")
            pdf_bytes = (
                b"%PDF-1.4\n1 0 obj << /Type /Page /MediaBox [0 0 252 180] >> endobj\n"
                b"2 0 obj << /Length " + str(len(stream_body)).encode("ascii") + b" /Filter /FlateDecode >>\nstream\n"
                + stream_body + b"\nendstream\nendobj\n%%EOF"
            )
            pdf_f = Path(tmp) / "compressed.pdf"
            pdf_f.write_bytes(pdf_bytes)
            pdf_audit = faa.audit_pdf_vector_typography(pdf_f)
            self.assertTrue(pdf_audit["clean"], msg=json.dumps(pdf_audit, indent=2))
            self.assertEqual(pdf_audit["min_effective_font_pt"], 8.0)

            svg_f = Path(tmp) / "scaled.svg"
            # Explicit physical width 250.3pt with 500.6 user-unit viewBox -> 0.5x scale -> 16px * 0.5 * 0.75 = 6.0pt (clean!)
            svg_f.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="250.3pt" height="100pt" viewBox="0 0 500.6 200">'
                '<text x="20" y="40" font-size="16">Scaled Vector Label</text></svg>',
                encoding="utf-8",
            )
            svg_audit = faa.audit_svg_schematic(svg_f)
            self.assertTrue(svg_audit["clean"], msg=json.dumps(svg_audit, indent=2))

    def test_python_auditor_ndarray_annotations_frozen_dataclass_and_scaffold_provenance(self) -> None:
        code = '''"""Clean modern scientific module."""
from __future__ import annotations
from collections.abc import Sequence
import dataclasses
from pathlib import Path
import numpy as np


@dataclasses.dataclass(frozen=True)
class SolverConfig:
    """Immutable solver config."""

    step_size: float = 0.01


def summarize_batches(
    batches: Sequence[np.ndarray],
    cfg: SolverConfig = SolverConfig(),
) -> Path:
    """Summarizes batch list without false-positive array truthiness warning."""
    if not batches:
        return Path("empty.json")
    if not 0.0 < cfg.step_size <= 1.0:
        raise ValueError(f"Bad step {cfg.step_size=!r}")
    return Path("ok.json")
'''
        with tempfile.TemporaryDirectory() as tmp:
            mod_p = Path(tmp) / "modern_clean.py"
            mod_p.write_text(code, encoding="utf-8")
            rep = asp.audit_target(mod_p)
            self.assertTrue(rep["clean"], msg=json.dumps(rep, indent=2))

            bad_arr_p = Path(tmp) / "bad_ndarray_truthiness.py"
            bad_arr_p.write_text(
                '"""Array check."""\nimport numpy as np\n\n'
                'def scale(arr: np.typing.NDArray[np.float64]) -> float:\n'
                '    """Sums all input array entries."""\n'
                '    if not arr:\n'
                '        return 0.0\n'
                '    return float(arr.sum())\n',
                encoding="utf-8",
            )
            rep_bad = asp.audit_target(bad_arr_p)
            self.assertTrue(any(f["rule"] == "ambiguous_array_truthiness" for f in rep_bad["findings"]))

        with self.assertRaises(ValueError):
            srp.derive_package_name("class")

    def test_review_triage_cli_strict_md_percents_negated_self_falsification_and_install_sh(self) -> None:
        # Negation guard on self-falsification phrase
        self.assertFalse(arh._has_affirmative_self_falsification("Our model is never worse than random across splits."))
        self.assertTrue(arh._has_affirmative_self_falsification("On clamped slates, the model is worse than random (p_H = 1.00)."))
        self.assertIn("REJECTED_AT_AUDIT", arh.VALID_BUCKETS)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # Markdown '%' signs must NOT strip trailing text on the line!
            before_md = tdir / "before.md"
            after_md = tdir / "after.md"
            before_md.write_text("# Results\n\nAccuracy reached 90% across 2 cohorts and 94% on held-out.\n", encoding="utf-8")
            after_md.write_text("# Results\n\nAccuracy reached 90% across 2 cohorts and 94% on held-out.\n", encoding="utf-8")
            md_diff = arh.run_diff_audit(
                before_md.read_text(encoding="utf-8"),
                after_md.read_text(encoding="utf-8"),
                lock_invariants=True,
                is_tex=False,
            )
            self.assertTrue(md_diff["clean"], msg=json.dumps(md_diff, indent=2))

            # verify-review --strict via subprocess returns exit code 1 on hallucinated citation
            tex_f = tdir / "main.tex"
            bib_f = tdir / "refs.bib"
            rev_f = tdir / "review.md"
            tex_f.write_text(r"\section{Intro}We evaluate prefix sketching \cite{smith2023sketch}.", encoding="utf-8")
            bib_f.write_text("@article{smith2023sketch, author={Smith, John}, title={Prefix Sketching}, year={2023}}\n", encoding="utf-8")
            rev_f.write_text('The authors ignore ImaginaryAuthor et al. (2025) and state "completely fabricated quote here".\n', encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(REVIEW_TRIAGE_SCRIPT), "verify-review", str(rev_f), "--tex", str(tex_f), "--bib", str(bib_f), "--strict"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1, msg=proc.stderr + proc.stdout)

            # Test install.sh --target all --pin-global and --check inside an isolated fake HOME
            fake_home = tdir / "fake_home"
            fake_home.mkdir()
            env = {**dict(subprocess.os.environ), "HOME": str(fake_home)}
            # Before install, --check must exit non-zero
            chk_before = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/install.sh"), "--check"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(chk_before.returncode, 0)

            inst = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/install.sh"), "--target", "all", "--pin-global"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(inst.returncode, 0, msg=inst.stderr + inst.stdout)
            self.assertTrue((fake_home / ".gemini/skills/scientific-writing/SKILL.md").is_file())

            chk_after = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/install.sh"), "--target", "all", "--pin-global", "--check"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk_after.returncode, 0, msg=chk_after.stderr + chk_after.stdout)


class TestAuditRegressionSuiteV28(unittest.TestCase):
    def test_install_sh_preserves_unmanaged_skills_symlinks_0600_and_gemini_pin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp) / "home"
            unmanaged = fake_home / ".claude/skills/scientific-writing"
            unmanaged.mkdir(parents=True)
            custom_md = unmanaged / "SKILL.md"
            custom_md.write_text("# User Custom Skill\n", encoding="utf-8")
            env = {**dict(subprocess.os.environ), "HOME": str(fake_home)}

            blocked = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/install.sh"), "--target", "claude"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(custom_md.read_text(encoding="utf-8"), "# User Custom Skill\n")

            # Remove unmanaged dir, test symlink + 0600 preservation on global rule pin
            import shutil as sh_mod
            sh_mod.rmtree(unmanaged)
            real_target = fake_home / "dotfiles_claude.md"
            real_target.write_text("# Dotfiles Rules\n", encoding="utf-8")
            real_target.chmod(0o600)
            symlink_claude = fake_home / ".claude/CLAUDE.md"
            symlink_claude.symlink_to(real_target)

            ok = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/install.sh"), "--target", "all", "--pin-global"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, msg=ok.stderr + ok.stdout)
            self.assertTrue(symlink_claude.is_symlink())
            self.assertEqual(real_target.stat().st_mode & 0o777, 0o600)
            self.assertIn("<!-- scientific-research-skills:start -->", real_target.read_text(encoding="utf-8"))
            self.assertTrue((fake_home / ".gemini/GEMINI.md").is_file())
            cursor_mdc = (fake_home / ".cursor/rules/scientific-research-skills.mdc").read_text(encoding="utf-8")
            self.assertTrue(cursor_mdc.startswith("---\n"))
            self.assertIn("\nalwaysApply: true\n---\n", cursor_mdc)

    def test_blind_pdf_pack_safety_doc_roots_deanonymization_and_pdf_parser(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            foreign = tdir / "foreign_pdfs"
            foreign.mkdir()
            precious = foreign / "camera_ready.pdf"
            precious.write_bytes(b"%PDF-1.4 precious")
            ms_dir = tdir / "ms"
            ms_dir.mkdir()
            (ms_dir / "main.tex").write_text(r"\documentclass{article}\begin{document}Hi\end{document}", encoding="utf-8")
            (ms_dir / "supplementary.tex").write_text(r"\documentclass{article}\begin{document}S\end{document}", encoding="utf-8")
            (ms_dir / "main.pdf").write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Pages /Count 1 >> endobj\n2 0 obj << /Type /Page >> endobj\n")

            with self.assertRaises(ValueError):
                lmv.stage_blind_pdf_pack(ms_dir, foreign, [ms_dir / "main.tex"])
            self.assertTrue(precious.is_file())

            # Missing supplementary.pdf must fail blind-pack staging
            pack_dir = tdir / "pack"
            missing_supp = lmv.stage_blind_pdf_pack(
                ms_dir, pack_dir, [ms_dir / "main.tex", ms_dir / "supplementary.tex"]
            )
            self.assertFalse(missing_supp["clean"])
            self.assertIn("MISSING_PDF:supplementary.pdf", missing_supp["error"])

            # Deanonymized /Author in PDF must be caught
            (ms_dir / "supplementary.pdf").write_bytes(b"%PDF-1.4\n<< /Author (Alice Smith) /Type /Page >>\n")
            deanon = lmv.stage_blind_pdf_pack(
                ms_dir, pack_dir, [ms_dir / "main.tex", ms_dir / "supplementary.tex"]
            )
            self.assertFalse(deanon["clean"])
            self.assertIn("DEANONYMIZED_PDF_METADATA", deanon["error"])

            # Non-PDF text file rejected; nested dict << ... /Type /Page >> parsed cleanly
            not_pdf = tdir / "LICENSE"
            not_pdf.write_text("MIT License", encoding="utf-8")
            bad_pdf_rep = lmv.audit_compiled_pdf_and_log(not_pdf)
            self.assertFalse(bad_pdf_rep["clean"])
            self.assertEqual(bad_pdf_rep["issues"][0]["code"], "INVALID_OR_CORRUPT_PDF")

            nested_pdf = tdir / "nested.pdf"
            nested_pdf.write_bytes(
                b"%PDF-1.5\n1 0 obj << /Type /Pages /Count 1 /Kids [2 0 R] >> endobj\n"
                b"2 0 obj << /Resources << /Font << /F1 3 0 R >> >> /Parent 1 0 R /Type /Page >> endobj\n"
            )
            nested_rep = lmv.audit_compiled_pdf_and_log(nested_pdf)
            self.assertTrue(nested_rep["clean"], msg=json.dumps(nested_rep, indent=2))

    def test_visual_linter_input_traversal_companion_callout_unpaired_diff_and_multirow_rival(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "secret.tex").write_text("SECRET_OUTSIDE_ROOT", encoding="utf-8")
            sub = tdir / "paper"
            sub.mkdir()
            root_tex = sub / "main.tex"
            root_tex.write_text(r"\documentclass{article}\begin{document}\input{../secret}\end{document}", encoding="utf-8")
            with self.assertRaises(ValueError):
                lmv.flatten_manuscript(root_tex)

        tex = (
            "\\begin{abstract}\n"
            "Models scale well, and memory stays bounded. However, routing stalls. "
            "Therefore, our method achieves -0.40 score.\n"
            "\\end{abstract}\n"
            "\\section{Results}\n"
            "Baseline reached 0.20 in setup A. Another task reached 0.60. "
            "See Companion Table~S99 and \\texttt{\\detokenize{??missing_m??}} (Table~\\ref{tab:mr}).\n"
            "\\begin{table}[t]\\caption{Unlabeled float.}\\end{table}\n"
            "\\begin{table}[t]\\caption{Multirow rival check.}\\label{tab:mr}\n"
            "\\begin{tabular}{llr}\\toprule\n"
            "Family & Method & Score \\\\\n\\midrule\n"
            "\\multirow{3}{*}{Learned} & BaselineA & 1.10 \\\\\n"
            " & \\textbf{OurMethod} & 1.90 \\\\\n"
            " & RivalHeuristic & 3.55 \\\\\n"
            "\\bottomrule\\end{tabular}\\end{table}\n"
        )
        rep = lmv.lint_tex_source(tex)
        self.assertFalse(rep["clean"])
        self.assertEqual([x["number"] for x in rep["abstract_unmatched_numbers"]], ["-0.40"])
        self.assertEqual(rep["companion_supplement_issues"][0]["code"], "GHOST_SUPPLEMENT_CALLOUT")
        surf_codes = {x["code"] for x in rep["surface_and_linkage_issues"]}
        self.assertIn("UNLABELED_VISUAL_FLOAT", surf_codes)
        self.assertIn("UNRESOLVED_METRIC_MACRO", surf_codes)
        self.assertEqual(rep["unexplained_superior_rows"][0]["winning_row"], "RivalHeuristic")

    def test_figure_rcparams_double_width_cvd_matrices_sequential_monotonicity_and_svg_pdf_typography(self) -> None:
        self.assertEqual(prc.figsize_for("double")[0], 7.0)
        with self.assertRaises(ValueError):
            prc.figsize_for("nonexistent_journal")

        # Pure red/green fails Deuteranopia/Protanopia CVD; non-monotonic ramp fails sequential
        self.assertFalse(prc.audit_palette_accessibility(["#CC0000", "#008800"], mode="qualitative")["clean"])
        self.assertFalse(faa.audit_palette_hex(["#CC0000", "#008800"], mode="qualitative")["clean"])
        seq_bad = faa.audit_palette_hex(["#111111", "#EEEEEE", "#222222"], mode="sequential")
        self.assertFalse(seq_bad["clean"])
        self.assertTrue(any("NON_MONOTONIC_LUMINANCE" in w for w in seq_bad["warnings"]))
        self.assertEqual(faa.main(["audit-palette"]), 0)

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            svg_p = tdir / "mpl.svg"
            svg_p.write_text(
                '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">'
                '<g transform="scale(0.25 0.25)"><text font-size="24" style="font: 8px sans-serif">Tiny</text></g></svg>',
                encoding="utf-8",
            )
            svg_rep = faa.audit_svg_schematic(svg_p)
            self.assertFalse(svg_rep["clean"])
            self.assertTrue(any("SVG_FONT_BELOW_5PT" in w or "below" in w.lower() for w in svg_rep["warnings"]))

            pdf_p = tdir / "aniso.pdf"
            pdf_p.write_bytes(
                b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n"
                b"2 0 obj << /Length 44 >>\nstream\nq 4 0 0 0.25 0 0 cm BT /F1 8 Tf (Hi) Tj ET Q\nendstream\nendobj\n"
            )
            pdf_rep = faa.audit_pdf_vector_typography(pdf_p)
            self.assertFalse(pdf_rep["clean"])
            self.assertAlmostEqual(pdf_rep["min_effective_font_pt"], 2.0, places=2)
            bad_png = tdir / "bad.png"
            bad_png.write_bytes(b"not a vector")
            self.assertNotEqual(faa.main(["audit-render", str(bad_png), "--strict"]), 0)

    def test_metrics_compiler_md_comments_statcheck_paulson_f_rounding_strict_types_and_tiers(self) -> None:
        # Markdown '%' preserved -> catches z=0, p<.001 after '35%'
        md_rep = cmm.audit_statistical_prose("Accuracy hit 35% overall; z = 0.00, p < .001.", is_tex=False)
        self.assertFalse(md_rep["clean"])
        # Large-df F(1e7, 1e7) = 1.0 -> ~0.50 via Paulson normal approximation
        self.assertAlmostEqual(cmm.recompute_two_sided_p("f", 1.0, 1e7, 1e7), 0.50, places=2)
        # Nuijten rounding envelope allows chi2(1)=3.84, p<.05, but blocks z=1.94, p<=.05, z=0, p<1, and z=8, p<1e-25
        self.assertTrue(cmm.audit_statistical_prose("chi2(1) = 3.84, p < .05")["clean"])
        self.assertFalse(cmm.audit_statistical_prose("z = 1.94, p <= .05")["clean"])
        self.assertFalse(cmm.audit_statistical_prose("z = 0.00, p < 1")["clean"])
        self.assertFalse(cmm.audit_statistical_prose("z = 8.00, p < 1e-25")["clean"])

        # Overflow-safe [1e308, 1e308] unit weights
        dec = cmm.decompose_unit_effects([0.2, 0.4], [1e308, 1e308])
        self.assertAlmostEqual(dec.pooled_weighted, 0.30, places=6)

        # Strict boolean, inverted CI, and missing primary_benchmark / floor gates
        base_reg = {
            "paper_genre": "prescriptive_method",
            "provenance": {"git_sha": "abc1"},
            "protocols": {"P1": {"cohort_id": "c1"}},
            "metrics": [{
                "id": "m1",
                "protocol_id": "P1",
                "value": 0.50,
                "primary_benchmark": True,
                "uniform_random_floor": 0.25,
                "holm_p_vs_floor": 0.001,
            }],
            "claims": [],
        }
        self.assertTrue(cmm.compile_registry(base_reg)["clean"])
        bad_bool = json.loads(json.dumps(base_reg))
        bad_bool["metrics"][0]["primary_benchmark"] = "false"
        with self.assertRaises(ValueError):
            cmm.compile_registry(bad_bool)

        bad_ci = json.loads(json.dumps(base_reg))
        bad_ci["metrics"][0]["ci95_lo"] = 0.60
        bad_ci["metrics"][0]["ci95_hi"] = 0.40
        with self.assertRaises(ValueError):
            cmm.compile_registry(bad_ci)

        no_floor = json.loads(json.dumps(base_reg))
        del no_floor["metrics"][0]["uniform_random_floor"]
        self.assertFalse(cmm.compile_registry(no_floor)["clean"])

        # Tier-2 on added metric vs Tier-3 on modified protocol; --strict gates --tex-macros write
        reg_t2 = json.loads(json.dumps(base_reg))
        reg_t2["provenance"]["git_sha"] = "abc2"
        reg_t2["metrics"].append({"id": "m2", "protocol_id": "P1", "value": 0.60})
        self.assertEqual(cmm.diff_registries(base_reg, reg_t2)["recommended_revision_tier"], "TIER_2_SECTION_REWRITE")
        reg_t3 = json.loads(json.dumps(base_reg))
        reg_t3["protocols"]["P1"]["split"] = "changed_split"
        self.assertEqual(cmm.diff_registries(base_reg, reg_t3)["recommended_revision_tier"], "TIER_3_HOLISTIC_RECONSTRUCTION")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            reg_f = tdir / "bad_reg.json"
            mac_f = tdir / "macros.tex"
            mac_f.write_text("%EXISTING\n", encoding="utf-8")
            reg_f.write_text(json.dumps(no_floor), encoding="utf-8")
            self.assertEqual(cmm.main(["compile", str(reg_f), "--tex-macros", str(mac_f), "--strict"]), 1)
            self.assertEqual(mac_f.read_text(encoding="utf-8"), "%EXISTING\n")

    def test_scholarly_graph_diacritics_404_doi_bib_syntax_venue_word_bounds_and_crossref_update_to(self) -> None:
        self.assertEqual(sg.extract_author_surnames(["Karl Müller", "Erwin Schrödinger", "Łukasz Gödel"]), {"muller", "schrodinger", "godel"})
        self.assertFalse(sg.is_preprint_venue("Ophthalmology"))
        self.assertTrue(sg.is_preprint_venue("ICLR 2025 Conference Submission"))

        # @article(...) paren syntax + % commented @article ignored
        parsed = sg.parse_bibtex_file("% @article{ghost, title={Fake}}\n@article(real2024, title={Real Paper}, author={Müller, Karl}, year={2024})\n")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["key"], "real2024")

        class MockHttp:
            s2_throttled = False

            def request_json(self, method: str, url: str, params=None, json_body=None, extra_headers=None, **kwargs):
                if "crossref.org/works/10.1000%2Fnotice" in url:
                    return {"message": {"DOI": "10.1000/notice", "title": ["Retraction Notice"], "update-to": [{"type": "retraction", "DOI": "10.1000/original"}]}}
                if "10.9999" in url:
                    return None
                if "paper/search" in url:
                    return {"data": [{"paperId": "s2_att", "title": "Attention Is All You Need", "year": 2017, "authors": [{"name": "Ashish Vaswani"}]}]}
                return None

        mhttp = MockHttp()
        # Crossref retraction notice itself must NOT be marked retracted
        cr = sg.check_crossref_integrity(mhttp, "10.1000/notice")
        self.assertFalse(cr["is_retracted"])
        self.assertTrue(cr["is_retraction_notice"])

        # Dead 404 DOI must NOT launder via title fallback!
        with tempfile.TemporaryDirectory() as tmp:
            bib_f = Path(tmp) / "dead_doi.bib"
            bib_f.write_text(
                "@inproceedings{vaswani2017, title={Attention Is All You Need}, author={Vaswani, Ashish}, year={2017}, doi={10.9999/nonexistent.doi}}\n",
                encoding="utf-8",
            )
            rep_dead = sg.verify_bibliography(mhttp, str(bib_f), [])
            self.assertFalse(rep_dead["clean"])
            self.assertEqual(rep_dead["entries"][0]["status"], "DOI_TARGET_MISMATCH")
            self.assertEqual(rep_dead["verified_bibtex_bundle"], "")

            empty_f = Path(tmp) / "empty.bib"
            empty_f.write_text("% comment only\n", encoding="utf-8")
            self.assertFalse(sg.verify_bibliography(mhttp, str(empty_f), [])["clean"])

    def test_evidence_matrix_strict_types_nested_escapes_map_url_xss_and_unpack_privacy(self) -> None:
        esc = cem.latex_escape(r"Gain \textbf{+12.4%} costs $50-$100")
        self.assertIn(r"\textbf{+12.4\%}", esc)
        self.assertIn(r"\$50-\$100", esc)
        with self.assertRaises(ValueError):
            cem._validate_extraction_rows([{"included": "false", "citation_label": "BadBool"}])
        with self.assertRaises(ValueError):
            cem._validate_extraction_rows([{"included": True, "citation_label": "NoAnchor"}])

        html_doc = rcm.render_html(
            {"nodes": [{"canonical_id": "n1", "role": "seed", "title": "Paper", "url": "javascript:alert(1)", "authors": ["A"], "year": 2024}], "edges": []},
            title="Test __GRAPH_JSON__ Title",
            mode="standalone",
        )
        self.assertNotIn("javascript:alert", html_doc)
        self.assertIn("<title>Test __GRAPH_JSON__ Title</title>", html_doc)

        self.assertTrue(upc._looks_like_local_path_arg("./typo_local_file.pdf"))
        with tempfile.TemporaryDirectory() as tmp:
            import io
            import tarfile
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                ti = tarfile.TarInfo(name="main.tex")
                ti.size = 0
                tf.addfile(ti, io.BytesIO(b""))
            extracted = upc._extract_safe_tex_archive(buf.getvalue(), Path(tmp) / "raw")
            self.assertEqual(len(extracted), 1)
            flat = upc.flatten_tex_tree(extracted[0], Path(tmp) / "raw").strip()
            self.assertLess(len(flat), 64)

    def test_ideation_nan_inf_python_auditor_relative_paths_and_review_triage_round2_and_invariants(self) -> None:
        bad_ideas = {
            "topic": "Long-context KV compression",
            "candidates": [{
                "id": "I1",
                "title": "Prefix Frequent-Directions KV Sketching",
                "archetype": "algorithmic_mechanism",
                "cabt": "Dense KV works AND memory explodes past 128k BUT rank-16 prefix sketching bounds error THEREFORE recall holds.",
                "attack_vector": "Streaming Frequent-Directions on keys.",
                "Literature": [],
                "hypotheses": {"H1_mechanism": "Same text here for duplicate check.", "H2_rival_or_null": "Same text here for duplicate check."},
                "concrete_operator": "S_t = FD(S_{t-1}, K_t) with rank 16.",
                "iso_compute_baseline": "Uniform token eviction at equal 16-rank memory.",
                "crucial_experiment": {"setup": "RULER 64k 2-hop", "metric": "Recall@1", "estimated_hours": 1.5, "kill_condition": "Recall < 95%"},
                "cloud_pivot": "Publish negative rank-collapse diagnostic.",
                "scores": {"feasibility": float("nan"), "knowledge_gain": 8, "attack_clarity": 8, "scoop_safety": 8},
            }],
        }
        id_rep = lri.audit_portfolio(bad_ideas)
        self.assertFalse(id_rep["clean"])
        id_codes = {i["code"] for i in id_rep["issues"]}
        self.assertIn("INVALID_SCORE", id_codes)
        self.assertIn("SINGLE_PET_HYPOTHESIS", id_codes)

        # audit_scientific_python scans inside parent directory named 'build' and rejects non-Python file
        with tempfile.TemporaryDirectory() as tmp:
            broot = Path(tmp) / "build" / "repo"
            broot.mkdir(parents=True)
            (broot / "clean.py").write_text('"""Doc."""\n\ndef f() -> int:\n    """Returns 1."""\n    return 1\n', encoding="utf-8")
            rep_b = asp.audit_target(broot)
            self.assertEqual(rep_b["files_scanned"], 1)
            self.assertTrue(rep_b["clean"])
            readme = broot / "README.md"
            readme.write_text("# Docs\n", encoding="utf-8")
            rep_empty = asp.audit_target(readme)
            self.assertFalse(rep_empty["clean"])
            self.assertIn("no_python_files_scanned", rep_empty["counts"]["by_rule"])

        # Review triage: standalone Author (Year), Chinese quote, .04 -> .94 & \Metric -> \label drift, Round 2 block, & Cloud Pivot
        v_rep = arh.verify_external_review(
            'Reviewer cites Nobody (2099) and quotes “完全不存在的中文原句引述内容”.',
            "正文研究了前缀低秩矩阵近似在长上下文推理中的稳定性。",
            "@article{real2023, author={Zhang, Wei}, title={Real}, year={2023}}",
        )
        self.assertEqual([x["citation"] for x in v_rep["unverified_author_year_citations"]], ["Nobody (2099)"])
        self.assertEqual(len(v_rep["unverified_reviewer_quotes"]), 1)

        d_rep = arh.run_diff_audit(
            r"Error dropped to .04 with \Metric{m1}.",
            r"Error dropped to .94 with \label{m1}.",
            lock_invariants=True,
            is_tex=True,
        )
        self.assertFalse(d_rep["clean"])
        d_codes = {i["code"] for i in d_rep["findings"]}
        self.assertIn("INVARIANT_TOKEN_DRIFT", d_codes)
        tc = d_rep["token_conservation"]
        self.assertEqual(tc["removed_numbers"], [".04"])
        self.assertEqual(tc["added_numbers"], [".94"])
        self.assertEqual(tc["dropped_metrics"], ["m1"])

        r2_non_bug = {
            "manuscript_title": "Test",
            "soul_anchor": {
                "core_thesis_kabt": "Prefix rank-16 sketching bounds multi-hop eviction error at fixed KV budget.",
                "paper_archetype": "algorithmic_mechanism",
                "appendix_vs_abstract_verified": True,
                "round_index": 2,
            },
            "comments": [{
                "id": "C1",
                "summary": "Polish phrasing in Section 2.",
                "objective_bug": False,
                "critical_audit": {
                    "manuscript_fact_check": "Checked Section 2 notation: already defined on line 42.",
                    "premise_validity_challenge": "Pure stylistic preference in Round 2.",
                    "first_order_impact": "Zero change to claims or equations.",
                    "survives_scrutiny": True,
                },
                "bucket": "CLARIFY_STRUCTURALLY",
                "planned_action": "Rephrase Section 2 opening sentence.",
            }],
        }
        r2_rep = arh.summarize_triage_ledger(r2_non_bug)
        self.assertFalse(r2_rep["clean"])
        self.assertIn("ROUND_2_NON_BUG_EDIT", {i["code"] for i in r2_rep["issues"]})

        pivot_ledger = {
            "manuscript_title": "Watch-Time Benchmark Audit",
            "soul_anchor": {
                "core_thesis_kabt": "Curated watch-time slates suffer collider inversion below uniform random expectation.",
                "paper_archetype": "diagnostic_refutation",
                "appendix_vs_abstract_verified": False,
                "round_index": 2,
            },
            "comments": [{
                "id": "C1",
                "summary": "Table S11 models perform worse than random expectation (0.2478 vs 0.2678).",
                "fatal_falsification": True,
                "critical_audit": {
                    "manuscript_fact_check": "Verified in Table S11: clamped 60s cohort ties exact uniform random 0.2678.",
                    "premise_validity_challenge": "Referee deduction from d=60.0s quantiles is 100% mathematically sound.",
                    "first_order_impact": "Flips prescriptive thesis into benchmark-validity refutation.",
                    "survives_scrutiny": True,
                },
                "bucket": "PIVOT_GENRE_OR_THESIS",
                "planned_action": "Execute Tier-3 pivot to Benchmark-Validity & Selection-Inversion Audit.",
            }],
        }
        self.assertTrue(arh.summarize_triage_ledger(pivot_ledger)["clean"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
