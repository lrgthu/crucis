#!/usr/bin/env python3
r"""Unified ML & Neuroscience Figure 1 Layout, Parametric TikZ, Vector Icon & Render QA CLI.

Provides six deterministic subcommands:
1. `route`: Classifies a figure request (ML vs. Neuroscience/NeuroAI; Figure 1
   schematic vs. brain ROI/surface vs. electrophysiology vs. quantitative plot).
2. `fig1`: Searches Fig1-Atlas (17,563 accepted ICLR/ICML/NeurIPS 2026 papers)
   by rhetorical role, boosting Oral/Spotlight exemplars and flagging rivals.
3. `tikz`: Searches and pulls compiling standalone LaTeX/TikZ templates and
   `edit_contract` metadata from OpenTikZ (MIT + CC0-1.0).
4. `bioicons`: Searches and pulls pure vector `.svg` neuroscience, animal, and
   apparatus icons from Bioicons with license attribution strings.
5. `audit-render`: Audits effective rendered `.pdf`/`.svg` physical font sizes
   (via PDF `CTM x Tm` / SVG physical width) and Type-3 bitmap font hazards.
6. `audit-palette`: Audits WCAG white-background contrast, qualitative CVD/CIE
   perceptual separability, or sequential CIE `L*` grayscale spacing.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx>=0.27.0",
# ]
# ///

from __future__ import annotations

import argparse
import dataclasses
import importlib.util
import json
import math
import os
import pathlib
import re
import sys
import time
import types
import urllib.parse
import xml.etree.ElementTree as et
import zlib
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

FIG1_SITE_DEFAULT = "https://pengzhangzhi.github.io/Fig1-Atlas"
OPENTIKZ_RAW_DEFAULT = "https://raw.githubusercontent.com/opentikz/opentikz/HEAD"
BIOICONS_RAW_DEFAULT = "https://raw.githubusercontent.com/duerrsimon/bioicons/HEAD/static/icons"

CACHE_TTL_SECONDS = 7 * 24 * 3600

VALID_FIG1_ROLES = frozenset({
    "prior-vs-ours",
    "problem-setup",
    "concept",
    "analysis-finding",
    "before-after",
    "teaser-result",
    "overview-framework",
    "pipeline",
})

# Normative Doumont/Schimel role weights: prefer `[BUT -> THEREFORE]` contrasts over pure Bizzwidget pipelines.
NORMATIVE_ROLE_BONUS: Mapping[str, float] = types.MappingProxyType({
    "prior-vs-ours": 1.5,
    "problem-setup": 1.2,
    "concept": 1.2,
    "analysis-finding": 1.2,
    "before-after": 1.0,
    "teaser-result": 0.6,
    "overview-framework": 0.2,
    "pipeline": -0.6,
})

TIER_BONUS: Mapping[str, float] = types.MappingProxyType({
    "oral": 2.5,
    "spotlight": 1.5,
    "poster": 0.0,
})

STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "into", "is", "it", "of", "on", "or", "our", "paper",
    "that", "the", "to", "using", "via", "we", "with",
})

NEURO_KEYWORDS = frozenset({
    "allen", "axon", "bci", "bold", "brain", "calcium", "ccf", "connectome",
    "connectomics", "cortex", "cortical", "dendrite", "dendritic", "ecog",
    "eeg", "electrophysiology", "erp", "fmri", "hippocampus", "ieeg", "lfp",
    "macaque", "meg", "monkey", "mouse", "mua", "neural", "neuron", "neuronal",
    "neuroai", "neuropixels", "neuroscience", "parcellation", "psth", "roi",
    "seeg", "sensory", "spike", "spiking", "subcortical", "synapse", "synaptic",
    "tract", "tractography", "utah", "visual", "voxel",
})

ML_KEYWORDS = frozenset({
    "agent", "alignment", "attention", "autoregressive", "backbone", "cache",
    "checkpoint", "compiler", "contrastive", "decoder", "diffusion",
    "distillation", "embedding", "encoder", "finetuning", "flops", "gpu",
    "gradient", "inference", "kernel", "kv", "latency", "llm",
    "lora", "loss", "mlp", "moe", "multimodal", "optimizer", "perplexity",
    "pretraining", "quantization", "rag", "reasoning", "reward", "rl",
    "router", "routing", "scaling", "sparse", "token", "transformer", "vlm",
})

CC0_LICENSES = frozenset({"cc-0", "cc0", "cc0-1.0"})
PERMISSIVE_NOTICE_LICENSES = frozenset({"mit", "bsd", "bsd-2-clause", "bsd-3-clause"})
ZERO_ATTRIBUTION_LICENSES = CC0_LICENSES | PERMISSIVE_NOTICE_LICENSES

_OKABE_ITO_DEFAULT_CSV = "#0072B2,#D55E00,#009E73,#CC79A7,#E69F00,#56B4E9,#595959,#000000"


def _load_shared_palette_module() -> Any:
    """Loads shared pure-stdlib `../resources/palette_accessibility.py` module."""
    mod_path = (
        pathlib.Path(__file__).resolve().parent.parent / "resources" / "palette_accessibility.py"
    )
    spec = importlib.util.spec_from_file_location("_crucis_palette_accessibility", mod_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load shared palette accessibility module: {mod_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_SHARED_PALETTE_MOD = _load_shared_palette_module()


@dataclasses.dataclass(frozen=True)
class Fig1Query:
    """Configuration for searching Fig1-Atlas entries."""

    roles: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    query: str = ""
    venue: str = ""
    tiers: tuple[str, ...] = ()
    hosted_only: bool = False
    neuro_only: bool = False
    rivals_mode: bool = False
    limit: int = 12


@dataclasses.dataclass(frozen=True)
class AssetQuery:
    """Configuration for searching OpenTikZ or Bioicons catalogs."""

    query: str = ""
    category_or_type: str = ""
    free_only: bool = False
    limit: int = 15


def default_cache_dir() -> pathlib.Path:
    """Returns the resolved local metadata cache directory."""
    env_dir = os.environ.get("SCIENTIFIC_FIGURES_CACHE_DIR", "").strip()
    if env_dir:
        return pathlib.Path(env_dir).expanduser().resolve()
    return pathlib.Path.home() / ".cache" / "scientific-figures" / "atlas_cache"


def tokenize(text: str) -> set[str]:
    """Extracts lowercase alphanumeric tokens excluding stop words."""
    raw = set(re.findall(r"[a-z0-9]+", (text or "").lower()))
    return raw - STOP_WORDS


def fetch_cached_json(
    url: str,
    cache_file: pathlib.Path,
    refresh: bool = False,
) -> Any:
    """Loads JSON from disk cache if fresh, otherwise fetches via HTTPS.

    Args:
        url: Remote HTTPS JSON endpoint.
        cache_file: Local cache file path.
        refresh: Whether to bypass fresh local cache.

    Returns:
        Parsed JSON payload (list or dict).
    """
    if not refresh and cache_file.is_file():
        age_s = time.time() - cache_file.stat().st_mtime
        if age_s <= CACHE_TTL_SECONDS:
            with cache_file.open("r", encoding="utf-8") as fh:
                return json.load(fh)

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "CrucisFigureAssetAtlas/1.0.1"}
    with httpx.Client(timeout=45.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()

    tmp_path = cache_file.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    tmp_path.replace(cache_file)
    return payload


def _is_trusted_hf_https_url(url: str) -> bool:
    """Returns True iff `url` uses HTTPS and resolves to an official Hugging Face host."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    is_hf = host in {"huggingface.co", "hf.co"} or host.endswith((".huggingface.co", ".hf.co"))
    return parsed.scheme == "https" and is_hf


def _safe_child_path(base_dir: pathlib.Path, *parts: str) -> pathlib.Path:
    """Resolves `parts` under `base_dir` and rejects path traversal or symlink escape."""
    resolved_base = base_dir.expanduser().resolve()
    if not parts or any(not p or p in {".", ".."} or "/" in p or "\\" in p for p in parts):
        raise ValueError(f"Unsafe relative asset path segment(s): {parts!r}")
    candidate = (resolved_base.joinpath(*parts)).resolve()
    if candidate == resolved_base or not candidate.is_relative_to(resolved_base):
        raise ValueError(f"Blocked path traversal outside {resolved_base}: {parts!r}")
    return candidate


def download_binary(url: str, dest_path: pathlib.Path, refresh: bool = False) -> pathlib.Path:
    """Downloads a remote asset file to `dest_path` unless cached and `refresh` is False."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if not refresh and dest_path.is_file() and dest_path.stat().st_size > 0:
        return dest_path
    headers = {"User-Agent": "CrucisFigureAssetAtlas/1.0.1"}
    hf_tok = os.environ.get("HF_TOKEN", "").strip()
    if hf_tok and _is_trusted_hf_https_url(url):
        headers["Authorization"] = f"Bearer {hf_tok}"
    with httpx.Client(timeout=60.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        dest_path.write_bytes(resp.content)
    return dest_path


def is_neuro_entry(record: Mapping[str, Any]) -> bool:
    """Checks whether a Fig1-Atlas record involves neuroscience or NeuroAI."""
    blob = " ".join([
        str(record.get("title", "")),
        str(record.get("claim", "")),
        " ".join(str(t) for t in record.get("tags", [])),
    ]).lower()
    words = set(re.findall(r"[a-z0-9]+", blob))
    if words & (NEURO_KEYWORDS - {"visual"}):
        return True
    return "visual cortex" in blob or "brain" in blob or "neural coding" in blob


def score_fig1_entry(record: Mapping[str, Any], cfg: Fig1Query) -> float | None:
    """Computes relevance + normative quality score for one Fig1-Atlas record."""
    if cfg.venue and cfg.venue.lower() not in str(record.get("venue", "")).lower():
        return None
    tier = str(record.get("tier", "poster")).lower()
    if cfg.tiers and tier not in cfg.tiers:
        return None
    if cfg.hosted_only and str(record.get("img", "none")) == "none":
        return None
    if cfg.neuro_only and not is_neuro_entry(record):
        return None

    rec_role = str(record.get("role", ""))
    rec_role2 = str(record.get("role2", ""))
    role_score = 0.0
    if cfg.roles:
        if rec_role in cfg.roles:
            role_score = 4.5
        elif rec_role2 in cfg.roles:
            role_score = 2.5
        elif not cfg.rivals_mode:
            return None

    rtags = {str(t).lower() for t in record.get("tags", [])}
    rtag_words: set[str] = set()
    for tg in rtags:
        rtag_words |= tokenize(tg)
    text_words = (
        tokenize(str(record.get("title", "")))
        | tokenize(str(record.get("claim", "")))
        | tokenize(str(record.get("layout", "")))
    )

    q_tags = {t.lower() for t in cfg.tags}
    q_tag_words: set[str] = set()
    for tg in q_tags:
        q_tag_words |= tokenize(tg)
    q_words = tokenize(cfg.query)

    topic_score = 3.0 * len(q_tags & rtags)
    topic_score += 1.0 * len(q_tag_words & rtag_words)
    topic_score += 0.6 * len(q_tag_words & text_words)
    topic_score += 1.6 * len(q_words & (text_words | rtag_words))

    if (q_tags or q_words) and topic_score <= 0.0:
        return None

    if cfg.rivals_mode:
        # Rivals mode ranks strictly by topical proximity to catch visual collision risks.
        return topic_score + 0.3 * TIER_BONUS.get(tier, 0.0)

    normative = NORMATIVE_ROLE_BONUS.get(rec_role, 0.0)
    if cfg.roles and "pipeline" in cfg.roles and rec_role == "pipeline":
        normative = 0.0
    return role_score + topic_score + TIER_BONUS.get(tier, 0.0) + normative


def search_fig1_records(
    records: Sequence[Mapping[str, Any]],
    cfg: Fig1Query,
) -> list[dict[str, Any]]:
    """Filters and ranks Fig1-Atlas entries according to `cfg`."""
    if not 1 <= cfg.limit <= 200:
        raise ValueError(f"limit must be in [1, 200], got {cfg.limit!r}")
    bad_roles = [r for r in cfg.roles if r not in VALID_FIG1_ROLES]
    if bad_roles:
        raise ValueError(f"Unknown Fig1 role(s): {bad_roles!r}")

    scored: list[tuple[float, str, Mapping[str, Any]]] = []
    for rec in records:
        sc = score_fig1_entry(rec, cfg)
        if sc is not None:
            scored.append((sc, str(rec.get("id", "")), rec))

    scored.sort(key=lambda item: (-item[0], item[1]))
    results: list[dict[str, Any]] = []
    for sc, _, rec in scored[: cfg.limit]:
        results.append({
            "id": rec.get("id"),
            "score": round(sc, 2),
            "venue": rec.get("venue"),
            "tier": rec.get("tier"),
            "role": rec.get("role"),
            "role2": rec.get("role2"),
            "title": rec.get("title"),
            "claim": rec.get("claim"),
            "layout": rec.get("layout"),
            "tags": rec.get("tags", []),
            "image_hosted": str(rec.get("img", "none")) != "none",
        })
    return results


def search_opentikz_catalog(
    catalog: Sequence[Mapping[str, Any]],
    cfg: AssetQuery,
) -> list[dict[str, Any]]:
    """Searches OpenTikZ templates, examples, and icons."""
    if not 1 <= cfg.limit <= 200:
        raise ValueError(f"limit must be in [1, 200], got {cfg.limit!r}")
    q_words = tokenize(cfg.query)
    kind_filter = cfg.category_or_type.strip().lower()
    scored: list[tuple[float, str, Mapping[str, Any]]] = []

    for item in catalog:
        itype = str(item.get("type", "")).lower()
        if kind_filter and itype != kind_filter:
            continue
        lic = str(item.get("license", "")).lower()
        if cfg.free_only and lic not in ZERO_ATTRIBUTION_LICENSES:
            continue

        haystack = " ".join([
            str(item.get("id", "")),
            str(item.get("name", "")),
            str(item.get("description", "")),
            " ".join(str(t) for t in item.get("tags", [])),
            " ".join(str(d) for d in item.get("domain", [])),
        ])
        h_words = tokenize(haystack)
        if q_words:
            overlap = len(q_words & h_words)
            substr_hits = sum(1 for w in q_words if w in haystack.lower())
            score = 2.0 * overlap + 0.8 * substr_hits
            if score <= 0.0:
                continue
        else:
            score = 1.0
        if item.get("featured"):
            score += 0.5
        scored.append((score, str(item.get("id", "")), item))

    scored.sort(key=lambda t: (-t[0], t[1]))
    return [
        {
            "id": it.get("id"),
            "type": it.get("type"),
            "name": it.get("name"),
            "path": it.get("path"),
            "license": it.get("license"),
            "requires": it.get("requires", []),
            "tags": it.get("tags", []),
            "description": str(it.get("description", ""))[:260],
        }
        for _, _, it in scored[: cfg.limit]
    ]


def format_bioicon_attribution(item: Mapping[str, Any]) -> str:
    """Formats figure-caption attribution vs. source-redistribution notice requirements."""
    lic = str(item.get("license", "")).lower()
    name = str(item.get("name", "icon"))
    author = str(item.get("author", "unknown"))
    if lic in CC0_LICENSES:
        return f"No attribution required (CC0; source: Bioicons/{author})"
    if lic in PERMISSIVE_NOTICE_LICENSES:
        return (
            f"No figure-caption attribution required; retain copyright/license notice if "
            f"redistributing SVG source ({lic.upper()}; source: Bioicons/{author})"
        )
    return f"Icon '{name}' by {author} via Bioicons.com ({lic.upper()})"


def search_bioicons_catalog(
    icons: Sequence[Mapping[str, Any]],
    cfg: AssetQuery,
) -> list[dict[str, Any]]:
    """Searches the Bioicons 2,804-item vector SVG index."""
    if not 1 <= cfg.limit <= 200:
        raise ValueError(f"limit must be in [1, 200], got {cfg.limit!r}")
    q_words = tokenize(cfg.query)
    cat_filter = cfg.category_or_type.strip().lower()
    scored: list[tuple[float, str, Mapping[str, Any]]] = []

    for item in icons:
        cat = str(item.get("category", ""))
        lic = str(item.get("license", "")).lower()
        if cat_filter and cat_filter not in cat.lower():
            continue
        if cfg.free_only and lic not in ZERO_ATTRIBUTION_LICENSES:
            continue

        name = str(item.get("name", ""))
        hay = f"{name} {cat}".replace("_", " ").replace("-", " ").lower()
        h_words = tokenize(hay)
        if q_words:
            exact = len(q_words & h_words)
            sub = sum(1 for w in q_words if w in hay)
            score = 2.5 * exact + 1.0 * sub
            if score <= 0.0:
                continue
        else:
            score = 1.0
        if lic in ZERO_ATTRIBUTION_LICENSES:
            score += 0.4
        scored.append((score, name.lower(), item))

    scored.sort(key=lambda t: (-t[0], t[1]))
    results: list[dict[str, Any]] = []
    for _, _, it in scored[: cfg.limit]:
        lic = str(it.get("license", ""))
        cat = str(it.get("category", ""))
        author = str(it.get("author", ""))
        name = str(it.get("name", ""))
        results.append({
            "name": name,
            "category": cat,
            "license": lic,
            "author": author,
            "attribution": format_bioicon_attribution(it),
            "svg_rel_path": f"{lic}/{cat}/{author}/{name}.svg",
        })
    return results


def _detect_task_signals(task_text: str) -> tuple[str, bool, bool, bool, bool]:
    """Extracts word-bounded domain and visual-archetype boolean signals from `task_text`."""
    low = (task_text or "").lower()
    words = set(re.findall(r"[a-z0-9]+", low))
    has_neuro = bool(words & NEURO_KEYWORDS) or bool(
        re.search(r"\b(?:2-photon|2p|two-photon|allen\s+ccf|visual\s+cortex|neural\s+coding)\b", low)
    ) or any(kw in low for kw in ("脑区", "皮层", "切片", "连接组", "脉冲", "地形图"))
    has_ml = bool(words & ML_KEYWORDS)
    domain = "neuroai" if (has_neuro and has_ml) else ("neuroscience" if has_neuro else ("ml" if has_ml else "general_science"))
    fig1_words = {"teaser", "overview", "architecture", "schematic", "paradigm", "pipeline", "framework", "concept"}
    is_fig1 = (
        bool(re.search(r"\b(?:fig\.?|figure)\s*1\b|\bmethod\s+diagram\b", low))
        or bool(words & fig1_words)
        or any(kw in low for kw in ("主图", "框架图", "示意图", "范式图", "架构图", "流程图"))
    )
    brain_words = {"surface", "flatmap", "cortex", "cortical", "roi", "parcellation", "schaefer", "glasser", "subcortical", "tract", "slice"}
    is_brain_map = has_neuro and (
        bool(words & brain_words)
        or bool(re.search(r"\ballen\s+ccf\b", low))
        or any(kw in low for kw in ("脑区", "皮层", "切片", "连接组"))
    )
    ephys_words = {"raster", "psth", "spike", "neuropixels", "utah", "mua", "trajectory", "manifold", "dpca", "topomap", "erp", "ersp", "eeg", "meg", "ieeg"}
    is_ephys = has_neuro and (
        bool(words & ephys_words)
        or any(kw in low for kw in ("脉冲", "群体", "流形", "地形图"))
    )
    return domain, has_neuro, is_fig1, is_brain_map, is_ephys


def route_figure_task(task_text: str) -> dict[str, Any]:
    """Classifies a figure task by content and returns automatic routing steps.

    Args:
        task_text: User request or manuscript visual description.

    Returns:
        Dictionary specifying detected domain, visual archetype, recommended
        open-source libraries, and automatic CLI invocations.
    """
    domain, has_neuro, is_fig1_or_schematic, is_brain_map, is_ephys_pop = _detect_task_signals(task_text)

    if is_fig1_or_schematic:
        visual_kind = "conceptual_figure1_or_schematic"
        tools = ["Fig1-Atlas (prior-vs-ours / problem-setup / concept)", "OpenTikZ (parametric vector TikZ)"]
        if has_neuro:
            tools.append("Bioicons (CC0/CC-BY vector macaque/mouse/neuron/rig SVGs)")
            tools.append("neuroscience-datasets query_kb.py (verify N, split, & modality details)")
        advice = (
            "Run `fig1` search (--tier oral,spotlight, avoiding pure Bizzwidget pipelines) + `--include-rivals` anti-clone check; "
            "pair `[BUT] baseline failure / paradigm setup` on Left with `[THEREFORE] mechanism` on Right; "
            "render pure editable vector (TikZ / Matplotlib / SVG, NEVER raster text-to-image)."
        )
    elif is_brain_map:
        visual_kind = "neuro_anatomical_or_cortical_map"
        tools = [
            "python-ggseg (2D pure-Matplotlib vector ROI polygons — zero headless OpenGL issues)",
            "yabplot / nilearn (3D cortical + subcortical + white-matter tracts)",
            "pycortex (high-res whole-cortex fMRI flatmaps)",
            "brainglobe-heatmap (2D Matplotlib Allen CCF rodent/NHP coronal/sagittal slice heatmaps)",
        ]
        advice = (
            "Prefer `python-ggseg` or `brainglobe-heatmap` for multi-panel GridSpec vector plates at exact 3.5/7.0 in width; "
            "use `TwoSlopeNorm(vcenter=0)` for ΔR² maps and `viridis`/`cividis` for positive R²; include Noise Ceiling context."
        )
    elif is_ephys_pop:
        visual_kind = "neuro_electrophysiology_or_population_dynamics"
        tools = [
            "Optimal-leaf-ordered population raster + shaded stimulus window + PSTH",
            "mne-python (`plot_joint` butterfly + scalp topomaps)",
            "dPCA / state-space neural trajectories with onset/decision markers",
            "Noise-Ceiling (`NC`) shaded upper-bound band + Raincloud/Sina across-subject plots",
        ]
        advice = (
            "Sort single-unit/MUA rasters via `scipy.cluster.hierarchy.leaves_list`; mark stimulus onset (`t = 0 ms`) explicitly; "
            "plot individual subjects/animals (`N <= 30`) as paired points alongside group CIs."
        )
    else:
        visual_kind = "quantitative_scientific_chart_or_table"
        tools = [
            "publication_rcparams.py (exact column width + Okabe–Ito + Type-42 PDF)",
            "adjustText / matplotlib-label-lines (collision-free direct labeling, Wilke Law 4)",
            "Hero-Panel GridSpec layout + Booktabs tables",
        ]
        advice = (
            "Pass 5-Gate Assertion-Evidence Audit first; replace split metric tables with 2D Pareto plots and tall baseline bars "
            "with Δ contrast dot plots; use direct labeling (`adjustText` if tight) and inspect rendered PNG via `read_file`."
        )

    return {
        "domain": domain,
        "visual_kind": visual_kind,
        "recommended_stack": tools,
        "execution_guidance": advice,
    }


def _run_fig1_cli(args: argparse.Namespace, cache_dir: pathlib.Path) -> dict[str, Any]:
    site = os.environ.get("FIG1_ATLAS_SITE", FIG1_SITE_DEFAULT).rstrip("/")
    index_data = fetch_cached_json(f"{site}/index.json", cache_dir / "fig1_atlas_index.json", refresh=args.refresh)

    if args.fetch:
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else cache_dir / "fig1_atlas_refs"
        fetched: list[dict[str, Any]] = []
        for raw_pid in args.fetch.split(","):
            pid = raw_pid.strip()
            if not pid:
                continue
            meta_cache = _safe_child_path(cache_dir / "fig1_meta", f"{pid}.json")
            encoded_pid = urllib.parse.quote(pid, safe="")
            meta = fetch_cached_json(f"{site}/p/{encoded_pid}.json", meta_cache, refresh=args.refresh)
            img_url = meta.get("thumb_url") if args.thumb else meta.get("image_url")
            local_img = None
            if img_url:
                ext = ".webp" if args.thumb else ".png"
                dest_img = _safe_child_path(out_dir, f"{pid}{ext}")
                local_img = str(download_binary(str(img_url), dest_img, refresh=args.refresh))
            fetched.append({
                "id": pid,
                "title": meta.get("title"),
                "venue": meta.get("venue"),
                "tier": meta.get("tier"),
                "role": meta.get("role"),
                "claim": meta.get("claim"),
                "layout": meta.get("layout"),
                "description": meta.get("description"),
                "caption": meta.get("caption"),
                "license": meta.get("license"),
                "links": meta.get("links", {}),
                "local_image": local_img,
            })
        return {"fetched": fetched}

    roles = tuple(r.strip() for r in args.role.split(",") if r.strip())
    tags = tuple(t.strip() for t in args.tags.split(",") if t.strip())
    tiers = tuple(t.strip().lower() for t in args.tier.split(",") if t.strip())
    cfg = Fig1Query(
        roles=roles,
        tags=tags,
        query=args.q,
        venue=args.venue,
        tiers=tiers,
        hosted_only=args.hosted,
        neuro_only=args.neuro,
        rivals_mode=False,
        limit=args.limit,
    )
    exemplars = search_fig1_records(index_data, cfg)
    out: dict[str, Any] = {"count": len(exemplars), "exemplars": exemplars}
    if args.include_rivals:
        rival_cfg = dataclasses.replace(cfg, roles=(), tiers=(), rivals_mode=True, limit=5)
        out["closest_rivals_avoid_cloning"] = search_fig1_records(index_data, rival_cfg)
    return out


def _run_tikz_cli(args: argparse.Namespace, cache_dir: pathlib.Path) -> dict[str, Any]:
    raw_base = os.environ.get("OPENTIKZ_RAW_BASE", OPENTIKZ_RAW_DEFAULT).rstrip("/")
    catalog = fetch_cached_json(f"{raw_base}/catalog.json", cache_dir / "opentikz_catalog.json", refresh=args.refresh)

    if args.pull:
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else cache_dir / "opentikz_pulled"
        by_id = {str(it.get("id")): it for it in catalog}
        pulled: list[dict[str, Any]] = []
        for raw_tid in args.pull.split(","):
            tid = raw_tid.strip()
            if not tid:
                continue
            if tid not in by_id:
                raise ValueError(f"OpenTikZ id {tid!r} not found in catalog")
            rec = by_id[tid]
            rel_path = str(rec.get("path", "")).strip("/")
            itype = str(rec.get("type", "template")).lower()
            if itype == "example":
                stem = "figure"
            elif itype == "template":
                stem = "template"
            else:
                stem = pathlib.Path(rel_path).name
            preview_name = pathlib.Path(str(rec.get("preview") or f"{stem}.svg")).name
            tex_dest = _safe_child_path(out_dir, tid, f"{stem}.tex")
            meta_dest = _safe_child_path(out_dir, tid, f"{stem}.meta.json")
            svg_dest = _safe_child_path(out_dir, tid, preview_name)
            tex_file = download_binary(f"{raw_base}/{rel_path}/{stem}.tex", tex_dest, refresh=args.refresh)
            meta_file = download_binary(f"{raw_base}/{rel_path}/{stem}.meta.json", meta_dest, refresh=args.refresh)
            svg_file = download_binary(f"{raw_base}/{rel_path}/{preview_name}", svg_dest, refresh=args.refresh)
            with meta_file.open("r", encoding="utf-8") as fh:
                meta_json = json.load(fh)
            pulled.append({
                "id": tid,
                "type": itype,
                "license": rec.get("license"),
                "tex_path": str(tex_file),
                "meta_path": str(meta_file),
                "preview_svg_path": str(svg_file),
                "edit_contract": meta_json.get("edit_contract"),
                "requires": rec.get("requires", []),
            })
        return {"pulled": pulled}

    hits = search_opentikz_catalog(
        catalog,
        AssetQuery(query=args.q, category_or_type=args.type, free_only=False, limit=args.limit),
    )
    return {"count": len(hits), "items": hits}


def _run_bioicons_cli(args: argparse.Namespace, cache_dir: pathlib.Path) -> dict[str, Any]:
    raw_base = os.environ.get("BIOICONS_RAW_BASE", BIOICONS_RAW_DEFAULT).rstrip("/")
    icons = fetch_cached_json(f"{raw_base}/icons.json", cache_dir / "bioicons_index.json", refresh=args.refresh)

    if args.pull:
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else cache_dir / "bioicons_pulled"
        by_name: dict[str, Mapping[str, Any]] = {}
        for it in icons:
            lic_low = str(it.get("license", "")).lower()
            if args.free_only and lic_low not in ZERO_ATTRIBUTION_LICENSES:
                continue
            key = str(it.get("name", "")).lower()
            prev = by_name.get(key)
            if prev is None or (
                str(prev.get("license", "")).lower() not in ZERO_ATTRIBUTION_LICENSES
                and lic_low in ZERO_ATTRIBUTION_LICENSES
            ):
                by_name[key] = it
        pulled: list[dict[str, Any]] = []
        for raw_name in args.pull.split(","):
            nm = raw_name.strip().lower()
            if not nm:
                continue
            if nm not in by_name:
                raise ValueError(f"Bioicon {raw_name!r} not found in eligible icons.json records")
            it = by_name[nm]
            lic = str(it.get("license", ""))
            cat = str(it.get("category", ""))
            author = str(it.get("author", ""))
            exact_name = str(it.get("name", ""))
            dest_svg = _safe_child_path(out_dir, f"{exact_name}.svg")
            svg_url = "/".join([
                raw_base,
                urllib.parse.quote(lic, safe=""),
                urllib.parse.quote(cat, safe=""),
                urllib.parse.quote(author, safe=""),
                f"{urllib.parse.quote(exact_name, safe='')}.svg",
            ])
            dest = download_binary(svg_url, dest_svg, refresh=args.refresh)
            pulled.append({
                "name": exact_name,
                "svg_path": str(dest),
                "license": lic,
                "author": author,
                "attribution": format_bioicon_attribution(it),
            })
        return {"pulled": pulled}

    hits = search_bioicons_catalog(
        icons,
        AssetQuery(query=args.q, category_or_type=args.category, free_only=args.free_only, limit=args.limit),
    )
    return {"count": len(hits), "icons": hits}


_hex_to_lin_rgb = _SHARED_PALETTE_MOD.hex_to_lin_rgb
_lin_rgb_to_lab = _SHARED_PALETTE_MOD.linear_rgb_to_lab
_simulate_brettel_dichromacy = _SHARED_PALETTE_MOD.simulate_brettel_dichromacy


def audit_palette_hex(
    colors: Sequence[str],
    min_delta_lstar: float | None = None,
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """Audits palette WCAG contrast, CVD dichromacy safety, and sequential/qualitative spacing."""
    return dict(
        _SHARED_PALETTE_MOD.audit_palette_accessibility(
            colors, min_delta_lstar=min_delta_lstar, mode=mode
        )
    )


def _mat2d_mul(
    m1: tuple[float, float, float, float, float, float],
    m2: tuple[float, float, float, float, float, float],
) -> tuple[float, float, float, float, float, float]:
    """Multiplies two 2D PDF/SVG affine matrices `(a, b, c, d, e, f)`."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def _mask_pdf_literals_and_comments(stream_text: str) -> str:
    """Replaces balanced PDF `(...)` strings, `[...]` arrays, and `%` comments with inert tokens."""
    out: list[str] = []
    i, n = 0, len(stream_text)
    while i < n:
        ch = stream_text[i]
        if ch == "%":
            while i < n and stream_text[i] not in "\r\n":
                i += 1
        elif ch == "(":
            depth = 1
            i += 1
            while i < n and depth > 0:
                if stream_text[i] == "\\":
                    i += 2
                    continue
                if stream_text[i] == "(":
                    depth += 1
                elif stream_text[i] == ")":
                    depth -= 1
                i += 1
            out.append(" () ")
        elif ch == "[":
            depth = 1
            i += 1
            while i < n and depth > 0:
                if stream_text[i] == "(":
                    p_depth = 1
                    i += 1
                    while i < n and p_depth > 0:
                        if stream_text[i] == "\\":
                            i += 2
                            continue
                        p_depth += (1 if stream_text[i] == "(" else (-1 if stream_text[i] == ")" else 0))
                        i += 1
                    continue
                depth += (1 if stream_text[i] == "[" else (-1 if stream_text[i] == "]" else 0))
                i += 1
            out.append(" [] ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _expand_indirect_xobject_map(
    direct_xmap: Mapping[str, int], obj_xmaps: Mapping[int, Mapping[str, int]]
) -> dict[str, int]:
    """Resolves indirect `/Resources N 0 R` and `/XObject M 0 R` dictionaries per page/form."""
    merged: dict[str, int] = {}
    res_oid = direct_xmap.get("Resources")
    if res_oid is not None and res_oid in obj_xmaps:
        res_map = obj_xmaps[res_oid]
        xobj_oid = res_map.get("XObject")
        if xobj_oid is not None and xobj_oid in obj_xmaps:
            merged.update(obj_xmaps[xobj_oid])
        merged.update(res_map)
    direct_xobj_oid = direct_xmap.get("XObject")
    if direct_xobj_oid is not None and direct_xobj_oid in obj_xmaps:
        merged.update(obj_xmaps[direct_xobj_oid])
    merged.update(direct_xmap)
    for skip_k in ("Parent", "Contents", "Pages", "Root", "Info", "Metadata", "Resources", "XObject"):
        merged.pop(skip_k, None)
    return merged


_PDF_NUM_RE = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"


def _decompress_bounded_stream(chunk: bytes, max_bytes: int) -> tuple[bytes, bool]:
    """Decompresses a candidate `/FlateDecode` stream chunk with an output byte cap."""
    for wbits in (15, -15):
        try:
            decomp = zlib.decompressobj(wbits)
            dec = decomp.decompress(chunk, max_bytes)
            truncated = bool(decomp.unconsumed_tail)
            return dec, truncated
        except zlib.error:
            continue
    return chunk, False


def _parse_pdf_xobject_graph(
    raw: bytes, max_total_bytes: int = 32 * 1024 * 1024
) -> tuple[
    dict[int, str],
    dict[int, tuple[float, float, float, float, float, float]],
    dict[int, dict[str, int]],
    list[tuple[list[int], dict[str, int]]],
    dict[str, int],
    bool,
    bool,
]:
    """Parses PDF streams, Form XObject matrices, `/XObject` maps, and Page `/Contents` roots."""
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    streams: dict[int, str] = {}
    form_matrices: dict[int, tuple[float, float, float, float, float, float]] = {}
    obj_xmaps: dict[int, dict[str, int]] = {}
    pages: list[tuple[list[int], dict[str, int]]] = []
    global_xmap: dict[str, int] = {}
    has_type3 = bool(re.search(rb"/Subtype\s*/Type3\b", raw))
    budget_hit = False
    used = 0
    obj_re = re.compile(rb"(\d+)\s+\d+\s+obj\b(.*?)endobj", flags=re.DOTALL)
    matched_spans: list[tuple[int, int]] = []
    for om in obj_re.finditer(raw):
        matched_spans.append((om.start(), om.end()))
        oid = int(om.group(1))
        body = om.group(2)
        sm = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, flags=re.DOTALL)
        header = body[: sm.start()] if sm else body
        xmap = {
            xm.group(1).decode("latin-1"): int(xm.group(2))
            for xm in re.finditer(rb"/([A-Za-z0-9_.+-]+)\s+(\d+)\s+\d+\s+R\b", header)
        }
        for xk, xv in xmap.items():
            if xk not in {"Parent", "Contents", "Pages", "Root", "Info", "Metadata"}:
                global_xmap.setdefault(xk, xv)
        obj_xmaps[oid] = xmap
        if re.search(rb"/Subtype\s*/Form\b", header):
            mm = re.search(
                rf"/Matrix\s*\[\s*({_PDF_NUM_RE})\s+({_PDF_NUM_RE})\s+({_PDF_NUM_RE})\s+({_PDF_NUM_RE})\s+({_PDF_NUM_RE})\s+({_PDF_NUM_RE})\s*\]".encode(),
                header,
            )
            form_matrices[oid] = (
                tuple(float(mm.group(k)) for k in range(1, 7)) if mm else identity  # type: ignore[assignment]
            )
        if re.search(rb"/Type\s*/Page\b(?!s)", header):
            cm_arr = re.search(rb"/Contents\s*\[(.*?)\]", header, flags=re.DOTALL)
            cm_one = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R\b", header)
            c_ids = (
                [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R\b", cm_arr.group(1))]
                if cm_arr
                else ([int(cm_one.group(1))] if cm_one else [])
            )
            if c_ids:
                pages.append((c_ids, xmap))
        if sm is not None:
            rem = max_total_bytes - used
            if rem <= 0:
                budget_hit = True
                continue
            dec, trunc = _decompress_bounded_stream(sm.group(1), min(4 * 1024 * 1024, rem))
            used += len(dec)
            budget_hit = budget_hit or trunc
            if not has_type3 and re.search(rb"/Subtype\s*/Type3\b", dec):
                has_type3 = True
            streams[oid] = dec.decode("latin-1", errors="ignore")

    extra_hit = _collect_orphan_pdf_streams(raw, matched_spans, streams, used, max_total_bytes)
    res_obj = {oid: _expand_indirect_xobject_map(xm, obj_xmaps) for oid, xm in obj_xmaps.items()}
    res_pages = [(c_ids, _expand_indirect_xobject_map(pxm, obj_xmaps)) for c_ids, pxm in pages]
    return streams, form_matrices, res_obj, res_pages, global_xmap, has_type3, (budget_hit or extra_hit)


def _collect_orphan_pdf_streams(
    raw: bytes,
    matched_spans: Sequence[tuple[int, int]],
    streams: dict[int, str],
    used: int,
    max_total_bytes: int,
) -> bool:
    """Decompresses bare PDF `stream ... endstream` blocks outside indirect `obj ... endobj` wrappers."""
    budget_hit = False
    fake_id = -1
    for sm in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, flags=re.DOTALL):
        if any(a <= sm.start() and sm.end() <= b for a, b in matched_spans):
            continue
        rem = max_total_bytes - used
        if rem <= 0:
            return True
        dec, trunc = _decompress_bounded_stream(sm.group(1), min(4 * 1024 * 1024, rem))
        used += len(dec)
        budget_hit = budget_hit or trunc
        streams[fake_id] = dec.decode("latin-1", errors="ignore")
        fake_id -= 1
    return budget_hit


def _extract_pdf_stream_font_pts(
    stream_text: str,
    initial_ctm: tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0),
    xobject_ctx: tuple[
        Mapping[int, str],
        Mapping[int, tuple[float, float, float, float, float, float]],
        Mapping[int, Mapping[str, int]],
        Mapping[str, int],
        set[int],
        int,
    ]
    | None = None,
) -> list[float]:
    """Computes effective rendered font sizes (pt) propagating CTM across `/Do` Form XObjects."""
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm = initial_ctm
    stack: list[tuple[tuple[float, float, float, float, float, float], float]] = []
    tm = identity
    tf_size = 0.0
    last_name = ""
    sizes: list[float] = []
    sanitized = _mask_pdf_literals_and_comments(stream_text)
    tok_re = re.compile(
        rf"\[\]|\(\)|<[0-9A-Fa-f\s]*>|/[A-Za-z0-9_.+-]+|{_PDF_NUM_RE}|[A-Za-z'\"]+"
    )
    nums: list[float] = []
    for match in tok_re.finditer(sanitized):
        tok = match.group(0)
        if re.fullmatch(_PDF_NUM_RE, tok):
            nums.append(float(tok))
            continue
        if tok.startswith("/"):
            last_name = tok[1:]
            continue
        if tok == "q":
            stack.append((ctm, tf_size))
        elif tok == "Q" and stack:
            ctm, tf_size = stack.pop()
        elif tok == "cm" and len(nums) >= 6:
            ctm = _mat2d_mul((nums[-6], nums[-5], nums[-4], nums[-3], nums[-2], nums[-1]), ctm)
        elif tok == "BT":
            tm = identity
        elif tok == "Tm" and len(nums) >= 6:
            tm = (nums[-6], nums[-5], nums[-4], nums[-3], nums[-2], nums[-1])
        elif tok == "Tf" and nums:
            tf_size = abs(nums[-1])
        elif tok in {"Tj", "TJ", "'", '"'} and tf_size > 0.0:
            comb = _mat2d_mul(tm, ctm)
            eff = tf_size * min(math.hypot(comb[0], comb[1]), math.hypot(comb[2], comb[3]))
            if eff > 1e-6:
                sizes.append(round(eff, 4))
        elif tok == "Do" and last_name and xobject_ctx is not None:
            streams, f_mats, o_xmaps, local_xmap, visited, depth = xobject_ctx
            target_oid = local_xmap.get(last_name)
            if target_oid is not None and depth < 8 and target_oid in streams:
                visited.add(target_oid)
                f_mat = f_mats.get(target_oid, identity)
                merged_xmap = {**local_xmap, **o_xmaps.get(target_oid, {})}
                sizes.extend(
                    _extract_pdf_stream_font_pts(
                        streams[target_oid],
                        _mat2d_mul(f_mat, ctm),
                        (streams, f_mats, o_xmaps, merged_xmap, visited, depth + 1),
                    )
                )
        nums.clear()
        last_name = ""
    return sizes


def audit_pdf_vector_typography(
    pdf_path: pathlib.Path, min_pt: float = 5.0
) -> dict[str, Any]:
    """Audits effective rendered font sizes (via CTM x Form x Tm) and Type-3 fonts in a PDF."""
    if not 1.0 <= min_pt <= 36.0:
        raise ValueError(f"min_pt must lie in [1.0, 36.0], got {min_pt!r}.")
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    raw = pdf_path.read_bytes()
    if not raw.lstrip().startswith(b"%PDF-"):
        raise ValueError(f"Invalid PDF file (missing %PDF- header): {pdf_path}")
    streams, form_mats, obj_xmaps, pages, global_xmap, has_type3, budget_hit = _parse_pdf_xobject_graph(raw)
    visited: set[int] = set()
    sizes: list[float] = []
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for c_ids, page_xmap in pages:
        combined_stream = "\n".join(streams[cid] for cid in c_ids if cid in streams)
        visited.update(cid for cid in c_ids if cid in streams)
        merged_map = {**global_xmap, **page_xmap}
        sizes.extend(
            _extract_pdf_stream_font_pts(
                combined_stream, identity, (streams, form_mats, obj_xmaps, merged_map, visited, 0)
            )
        )
    for oid, st_txt in streams.items():
        if oid in visited or oid in form_mats:
            continue
        if ("BT" in st_txt and "Tf" in st_txt) or "Do" in st_txt:
            visited.add(oid)
            merged_map = {**global_xmap, **obj_xmaps.get(oid, {})}
            sizes.extend(
                _extract_pdf_stream_font_pts(
                    st_txt, identity, (streams, form_mats, obj_xmaps, merged_map, visited, 0)
                )
            )
    for oid, st_txt in streams.items():
        if oid not in visited and "BT" in st_txt and "Tf" in st_txt:
            sizes.extend(_extract_pdf_stream_font_pts(st_txt, form_mats.get(oid, identity)))

    warnings: list[str] = []
    if budget_hit:
        warnings.append("PDF_STREAM_DECOMPRESSION_TRUNCATED: PDF exceeded stream decompression budget; typography scan incomplete.")
    if has_type3:
        warnings.append("BITMAP_TYPE3_FONT_DETECTED: PDF contains Type-3 bitmap fonts; set pdf.fonttype=42.")
    if not sizes:
        warnings.append("NO_VECTOR_TEXT_OPERATORS: No editable PDF text operators found (rasterized or outlined).")
    small = [s for s in sizes if s < min_pt - 1e-6]
    if small:
        warnings.append(
            f"SUB_MINIMUM_FONT_PT: {len(small)} text run(s) render below {min_pt:.1f} pt (min={min(small):.2f} pt)."
        )
    return {
        "file": str(pdf_path),
        "format": "pdf",
        "clean": len(warnings) == 0,
        "text_run_count": len(sizes),
        "min_effective_font_pt": min(sizes) if sizes else None,
        "max_effective_font_pt": max(sizes) if sizes else None,
        "has_type3_font": has_type3,
        "warnings": warnings,
    }


_SVG_NON_RENDERED_TAGS = frozenset({
    "defs", "symbol", "clippath", "mask", "pattern", "marker", "metadata", "title", "desc", "style",
})
_SVG_POS_NUM_RE = r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_SVG_SIMPLE_TOKEN_RE = re.compile(r"^(?:\*|[A-Za-z_][\w-]*)?(?:[.#][A-Za-z_][\w-]*)*$")


def _parse_svg_transform_matrix(
    transform_str: str,
) -> tuple[float, float, float, float, float, float]:
    """Composes SVG/CSS `scale`, `matrix`, `rotate`, and `translate` operations into a 2D CTM."""
    ctm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not transform_str.strip():
        return ctm
    op_re = re.compile(r"(matrix|scale|rotate|translate|skewX|skewY)\s*\(([^)]*)\)", re.IGNORECASE)
    for m in op_re.finditer(transform_str):
        kind = m.group(1).lower()
        nums = [float(x) for x in re.findall(_PDF_NUM_RE, m.group(2))]
        op_mat = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        if kind == "scale" and nums:
            sx = nums[0]
            sy = nums[1] if len(nums) >= 2 else sx
            op_mat = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif kind == "matrix" and len(nums) >= 6:
            op_mat = (nums[0], nums[1], nums[2], nums[3], nums[4], nums[5])
        elif kind == "translate" and nums:
            tx = nums[0]
            ty = nums[1] if len(nums) >= 2 else 0.0
            op_mat = (1.0, 0.0, 0.0, 1.0, tx, ty)
        elif kind == "rotate" and nums:
            rad = math.radians(nums[0])
            c_v, s_v = math.cos(rad), math.sin(rad)
            op_mat = (c_v, s_v, -s_v, c_v, 0.0, 0.0)
        elif kind == "skewx" and nums:
            op_mat = (1.0, 0.0, math.tan(math.radians(nums[0])), 1.0, 0.0, 0.0)
        elif kind == "skewy" and nums:
            op_mat = (1.0, math.tan(math.radians(nums[0])), 0.0, 1.0, 0.0, 0.0)
        ctm = _mat2d_mul(op_mat, ctm)
    return ctm


def _extract_css_transform(style_attr: str) -> str:
    """Extracts the last CSS `transform: ...` declaration from a resolved style string."""
    matches = list(re.finditer(r"(?:^|;)\s*transform\s*:\s*([^;]+)", style_attr, re.IGNORECASE))
    return matches[-1].group(1).strip() if matches else ""


def _parse_svg_width_pt(width_attr: str) -> tuple[float | None, str]:
    """Parses `<svg width='...'>` / `height='...'` into `(points, unit_lowercase)`."""
    m = re.match(rf"^\s*({_PDF_NUM_RE})\s*(pt|mm|cm|in|px|)\s*$", width_attr.strip(), re.IGNORECASE)
    if not m:
        return None, ""
    val = float(m.group(1))
    unit = m.group(2).lower()
    if val <= 0.0:
        return None, ""
    factors = {"pt": 1.0, "in": 72.0, "mm": 72.0 / 25.4, "cm": 72.0 / 2.54, "px": 0.75, "": 0.75}
    return val * factors[unit], unit


def _selector_specificity(sel: str) -> tuple[int, int, int]:
    """Computes `(id_count, class_count, tag_count)` CSS specificity for simple/combinator selectors."""
    n_id = len(re.findall(r"#[A-Za-z_][\w-]*", sel))
    n_cls = len(re.findall(r"\.[A-Za-z_][\w-]*", sel))
    stripped = re.sub(r"[.#][A-Za-z_][\w-]*", " ", sel.replace(">", " "))
    n_tag = sum(1 for tok in stripped.split() if tok and tok != "*")
    return (n_id, n_cls, n_tag)


def _collect_svg_css_rules(
    root: et.Element,
) -> tuple[list[tuple[tuple[int, int, int], str, str]], list[str]]:
    """Extracts `(specificity, selector, declarations)` triples and unsupported-selector warnings."""
    raw_css = "\n".join(
        (el.text or "") for el in root.iter() if el.tag.split("}")[-1].lower() == "style"
    )
    if not raw_css.strip():
        return [], []
    no_comments = re.sub(r"/\*.*?\*/", " ", raw_css, flags=re.DOTALL)
    rules: list[tuple[tuple[int, int, int], str, str]] = []
    unsupported: list[str] = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", no_comments):
        decls = m.group(2).strip()
        if not decls:
            continue
        affects_typo = bool(
            re.search(r"\b(?:font(?:-size)?|transform|display|visibility)\s*:", decls, re.IGNORECASE)
        )
        for raw_sel in m.group(1).split(","):
            sel = re.sub(r"\s*>\s*", " > ", raw_sel.strip())
            sel = re.sub(r"\s+", " ", sel)
            if not sel or sel.startswith("@"):
                continue
            tokens = [t for t in sel.split(" ") if t != ">"]
            if any(ch in sel for ch in "[+~:") or not all(_SVG_SIMPLE_TOKEN_RE.match(t) for t in tokens):
                if affects_typo:
                    unsupported.append(
                        f"UNSUPPORTED_SVG_CSS_SELECTOR: Selector '{sel}' uses unsupported combinators/pseudo-classes."
                    )
                continue
            rules.append((_selector_specificity(sel), sel, decls))
    return rules, unsupported


def _match_single_compound_selector(
    token: str, item: tuple[str, str, frozenset[str]]
) -> bool:
    """Matches one compound CSS selector (`tag#id.cls1.cls2`) against `(tag_low, id, classes)`."""
    tag_low, node_id, classes = item
    if token == "*":
        return True
    m_tag = re.match(r"^([A-Za-z_][\w-]*|\*)", token)
    if m_tag and m_tag.group(1) != "*" and m_tag.group(1).lower() != tag_low:
        return False
    req_ids = re.findall(r"#([A-Za-z_][\w-]*)", token)
    if any(rid != node_id for rid in req_ids):
        return False
    req_cls = re.findall(r"\.([A-Za-z_][\w-]*)", token)
    return all(rc in classes for rc in req_cls)


def _match_css_chain(
    parts: Sequence[str], chain: Sequence[tuple[str, str, frozenset[str]]]
) -> bool:
    """Matches normalized selector tokens (`['g', '>', 'text']` or `['g', 'text']`) against ancestor chain."""
    if not parts or not chain:
        return False
    if not _match_single_compound_selector(parts[-1], chain[-1]):
        return False
    if len(parts) == 1:
        return True
    if parts[-2] == ">":
        return len(chain) >= 2 and _match_css_chain(parts[:-2], chain[:-1])
    rem = parts[:-1]
    return any(_match_css_chain(rem, chain[:k]) for k in range(1, len(chain)))


def _matched_css_style_for_chain(
    node: et.Element,
    chain: Sequence[tuple[str, str, frozenset[str]]],
    css_rules: Sequence[tuple[tuple[int, int, int], str, str]],
) -> str:
    """Combines matching `<style>` rules and inline `style` in CSS specificity order."""
    matched: list[tuple[tuple[int, int, int], int, str]] = []
    for idx, (spec, sel, decls) in enumerate(css_rules):
        if _match_css_chain(sel.split(" "), chain):
            matched.append((spec, idx, decls))
    matched.sort(key=lambda t: (t[0], t[1]))
    parts = [d for _, _, d in matched]
    inline = node.attrib.get("style", "").strip()
    if inline:
        parts.append(inline)
    # Specificity and source order break ties within each importance level.
    ordered: dict[str, str] = {}
    important: dict[str, str] = {}
    for block in parts:
        for entry in re.sub(r"/\*.*?\*/", " ", block, flags=re.DOTALL).split(";"):
            name, sep, value = entry.partition(":")
            name = name.strip().lower()
            if not sep or not value.strip():
                continue
            val, priority = re.subn(r"!\s*important\s*$", "", value, flags=re.IGNORECASE)
            slot = "font-size" if name == "font" else name
            (important if priority else ordered)[slot] = f"{name}: {val.strip()}"
    return "; ".join((ordered | important).values())


def _parse_svg_font_size(
    style_attr: str, fs_attr: str, inherited_uu: float, pt_to_uu: float
) -> float:
    """Resolves CSS `style` (`font-size` / `font` shorthand) or `font-size` attribute into SVG user units."""
    m_fs = list(
        re.finditer(
            rf"(?:^|;)\s*font-size\s*:\s*({_SVG_POS_NUM_RE})\s*(px|pt|mm|cm|in|em|rem|%)?(?=\s*(?:;|!|$))",
            style_attr,
            re.IGNORECASE,
        )
    )
    m_sh = list(
        re.finditer(
            rf"(?:^|;)\s*font\s*:[^;]*?(?<![/\d.eE+-])({_SVG_POS_NUM_RE})\s*(px|pt|mm|cm|in|em|rem|%)(?:\s*/\s*[^\s;]+)?\s+['\"A-Za-z_-]",
            style_attr,
            re.IGNORECASE,
        )
    )
    if m_fs:
        val, unit = float(m_fs[-1].group(1)), (m_fs[-1].group(2) or "px").lower()
    elif m_sh:
        val, unit = float(m_sh[-1].group(1)), (m_sh[-1].group(2) or "px").lower()
    else:
        token = fs_attr.strip()
        m_at = re.match(rf"^({_SVG_POS_NUM_RE})\s*(px|pt|mm|cm|in|em|rem|%)?$", token, re.IGNORECASE)
        if not m_at:
            return inherited_uu
        val, unit = float(m_at.group(1)), (m_at.group(2) or "px").lower()
    if unit == "px":
        return val
    if unit == "pt":
        return val * pt_to_uu
    if unit == "%":
        return inherited_uu * (val / 100.0)
    if unit in {"em", "rem"}:
        return inherited_uu * val
    phys_pt = {"in": 72.0, "cm": 72.0 / 2.54, "mm": 72.0 / 25.4}[unit] * val
    return phys_pt * pt_to_uu


def _sanitize_svg_doctype(svg_txt: str) -> str:
    """Blocks XML entities/internal DTD subsets while allowing standard entity-free W3C SVG DOCTYPE."""
    upper = svg_txt.upper()
    if "<!ENTITY" in upper:
        raise ValueError("Blocked unsafe XML ENTITY declaration in SVG.")
    for m_dt in re.finditer(r"<!DOCTYPE\b([^>]*)>", svg_txt, flags=re.IGNORECASE | re.DOTALL):
        body = m_dt.group(1)
        if "[" in body or not re.match(r"^\s+svg\b", body, flags=re.IGNORECASE):
            raise ValueError("Blocked unsafe XML DOCTYPE declaration in SVG.")
    if "<!DOCTYPE" in upper and not re.search(r"<!DOCTYPE\s+svg\b[^>\[]*>", svg_txt, flags=re.IGNORECASE):
        raise ValueError("Blocked malformed XML DOCTYPE declaration in SVG.")
    return re.sub(r"<!DOCTYPE\s+svg\b[^>\[]*>", "", svg_txt, flags=re.IGNORECASE)


def _compute_svg_viewport_geometry(
    root: et.Element, target_width_mm: float | None
) -> tuple[float, float, float]:
    """Computes `(eff_width_mm, unit_to_pt, pt_to_uu)` honoring `viewBox` and native `width`."""
    explicit_pt, width_unit = _parse_svg_width_pt(root.attrib.get("width", ""))
    explicit_h_pt, _ = _parse_svg_width_pt(root.attrib.get("height", ""))
    phys_width_pt = (
        target_width_mm * 72.0 / 25.4
        if target_width_mm is not None
        else (explicit_pt if explicit_pt is not None else 183.0 * 72.0 / 25.4)
    )
    eff_width_mm = phys_width_pt * 25.4 / 72.0
    vb_parts = [float(x) for x in re.findall(_PDF_NUM_RE, root.attrib.get("viewBox", ""))]
    has_vb = len(vb_parts) >= 4 and vb_parts[2] > 0.0 and vb_parts[3] > 0.0
    if has_vb:
        vb_width = vb_parts[2]
    elif explicit_pt is not None:
        vb_width = explicit_pt / 0.75
    else:
        vb_width = phys_width_pt / 0.75
    unit_to_pt = phys_width_pt / vb_width
    if has_vb and target_width_mm is None and explicit_h_pt is not None:
        unit_to_pt = min(unit_to_pt, explicit_h_pt / vb_parts[3])
    is_pt_space = width_unit == "pt" and explicit_pt is not None and abs(explicit_pt - vb_width) <= 0.5
    pt_to_uu = 1.0 if is_pt_space else (96.0 / 72.0)
    return eff_width_mm, unit_to_pt, pt_to_uu


def _is_svg_hidden(node: et.Element, style_attr: str) -> bool:
    """Returns True when `display:none` or `visibility:hidden` hides an SVG subtree."""
    disp = re.search(r"(?:^|;)\s*display\s*:\s*([^;]+)", style_attr)
    vis = re.search(r"(?:^|;)\s*visibility\s*:\s*([^;]+)", style_attr)
    display = disp[1] if disp else node.attrib.get("display", "")
    visibility = vis[1] if vis else node.attrib.get("visibility", "")
    return display.strip().lower() == "none" or visibility.strip().lower() in {"hidden", "collapse"}


def _symbol_scale(
    use: et.Element, symbol: et.Element, style: str, warnings: list[str]
) -> tuple[float, float, float, float, float, float]:
    """Scales symbol coordinates into the use instance's viewport, omitting translation."""
    box = [float(x) for x in re.findall(_PDF_NUM_RE, symbol.attrib.get("viewBox", ""))]
    identity = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not box:
        return identity
    if len(box) != 4 or not (box[2] > 0 and box[3] > 0):
        warnings.append("UNVERIFIED_SYMBOL_VIEWPORT: invalid symbol viewBox.")
        return identity
    ratios: list[float] = []
    for key, span in zip(("width", "height"), box[2:]):
        css = re.search(rf"(?:^|;)\s*{key}\s*:\s*([^;]+)", style)
        size = css[1] if css else use.attrib.get(key, symbol.attrib.get(key, ""))
        if not size or size == "auto":
            continue
        points, _ = _parse_svg_width_pt(size)
        if points is None:
            warnings.append(f"UNVERIFIED_SYMBOL_VIEWPORT: unsupported {key}={size!r}.")
        else:
            ratios.append(points / (0.75 * span))
    if not ratios:
        warnings.append("UNVERIFIED_SYMBOL_VIEWPORT: no resolvable instance dimensions.")
        return identity
    aspect = symbol.attrib.get("preserveAspectRatio", "xMidYMid meet").split()
    if "none" in aspect and len(ratios) == 2:
        return (ratios[0], 0.0, 0.0, ratios[1], 0.0, 0.0)
    scale = max(ratios) if "slice" in aspect else min(ratios)
    return (scale, 0.0, 0.0, scale, 0.0, 0.0)


def _walk_svg_rendered_tree(
    node: et.Element,
    ctx: tuple[
        Mapping[str, et.Element],
        Sequence[tuple[tuple[int, int, int], str, str]],
        float,
        float,
        list[float],
        list[str],
    ],
    state: tuple[
        tuple[float, float, float, float, float, float],
        float,
        tuple[tuple[str, str, frozenset[str]], ...],
        bool,
        frozenset[str],
    ],
) -> None:
    """Recursively evaluates visible SVG text runs, `<use>` clones, and composed 2D CTMs."""
    id_map, css_rules, unit_to_pt, pt_to_uu, eff_pts, warnings = ctx
    cur_ctm, inherited_uu, ancestors, in_text_ctx, active_uses = state
    tag_low = node.tag.split("}")[-1].lower()
    if tag_low in {"foreignobject", "script"}:
        warnings.append(f"SVG_FORBIDDEN_TAG: <{node.tag.split('}')[-1]}> breaks print/PDF pipelines.")
    instance = tag_low == "symbol" and node.attrib.get("id") in active_uses
    if tag_low in _SVG_NON_RENDERED_TAGS and not instance:
        return
    chain = (*ancestors, (tag_low, node.attrib.get("id", "").strip(), frozenset(node.attrib.get("class", "").split())))
    eff_style = _matched_css_style_for_chain(node, chain, css_rules)
    if _is_svg_hidden(node, eff_style):
        return
    transform = _extract_css_transform(eff_style) or node.attrib.get("transform", "")
    next_ctm = _mat2d_mul(_parse_svg_transform_matrix(transform), cur_ctm)
    local_uu = _parse_svg_font_size(eff_style, node.attrib.get("font-size", ""), inherited_uu, pt_to_uu)
    now_in_text = in_text_ctx or tag_low in {"text", "tspan", "textpath"}
    children = list(node)
    has_own_glyphs = bool((node.text or "").strip()) or any((c.tail or "").strip() for c in children)
    if now_in_text and has_own_glyphs:
        scale_f = min(math.hypot(next_ctm[0], next_ctm[1]), math.hypot(next_ctm[2], next_ctm[3]))
        eff_pts.append(round(local_uu * scale_f * unit_to_pt, 3))
    if tag_low == "use":
        href = (
            node.attrib.get("href")
            or node.attrib.get("{http://www.w3.org/1999/xlink}href")
            or ""
        ).strip()
        ref_id = href[1:] if href.startswith("#") else ""
        if ref_id and ref_id in id_map and ref_id not in active_uses:
            target_el = id_map[ref_id]
            t_tag = target_el.tag.split("}")[-1].lower()
            if t_tag in {"symbol", "svg"}:
                next_ctm = _mat2d_mul(_symbol_scale(node, target_el, eff_style, warnings), next_ctm)
            _walk_svg_rendered_tree(target_el, ctx, (next_ctm, local_uu, chain, now_in_text, active_uses | {ref_id}))
        else:
            warnings.append(f"UNRESOLVED_SVG_USE: missing or cyclic reference {href!r}")
        return
    for child in children:
        _walk_svg_rendered_tree(child, ctx, (next_ctm, local_uu, chain, now_in_text, active_uses))


def audit_svg_schematic(
    svg_path: pathlib.Path,
    min_pt: float = 5.0,
    target_width_mm: float | None = None,
) -> dict[str, Any]:
    """Audits SVG schematics safely (blocking XXE) for print-unsafe tags and effective pt sizes."""
    if isinstance(min_pt, bool) or not 1.0 <= min_pt <= 36.0:
        raise ValueError(f"min_pt must lie in [1.0, 36.0], got {min_pt!r}.")
    if target_width_mm is not None and (isinstance(target_width_mm, bool) or not 20.0 <= target_width_mm <= 600.0):
        raise ValueError(f"target_width_mm must lie in [20, 600], got {target_width_mm!r}.")
    if not svg_path.is_file():
        raise FileNotFoundError(f"SVG file not found: {svg_path}")
    clean_svg = _sanitize_svg_doctype(svg_path.read_text(encoding="utf-8", errors="ignore"))
    try:
        root = et.fromstring(clean_svg)
    except et.ParseError as exc:
        raise ValueError(f"Malformed SVG XML in {svg_path}: {exc}") from exc

    eff_width_mm, unit_to_pt, pt_to_uu = _compute_svg_viewport_geometry(root, target_width_mm)
    css_rules, css_warnings = _collect_svg_css_rules(root)
    id_map = {el.attrib["id"].strip(): el for el in root.iter() if el.attrib.get("id", "").strip()}
    warnings: list[str] = list(css_warnings)
    eff_pts: list[float] = []
    _walk_svg_rendered_tree(
        root,
        (id_map, css_rules, unit_to_pt, pt_to_uu, eff_pts, warnings),
        ((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), 12.0, (), False, frozenset()),
    )
    if not eff_pts:
        warnings.append("NO_SVG_TEXT_ELEMENTS: SVG contains zero rendered <text> nodes (outlined or empty).")
    small = [s for s in eff_pts if s < min_pt - 1e-6]
    if small:
        warnings.append(
            f"SUB_MINIMUM_FONT_PT: {len(small)} SVG text node(s) scale below {min_pt:.1f} pt at {eff_width_mm:.0f} mm width (min={min(small):.2f} pt)."
        )
    return {
        "file": str(svg_path),
        "format": "svg",
        "clean": len(warnings) == 0,
        "text_run_count": len(eff_pts),
        "min_effective_font_pt": min(eff_pts) if eff_pts else None,
        "warnings": warnings,
    }


def _register_qa_subparsers(sub: Any) -> None:
    """Registers `audit-render` and `audit-palette` QA subparsers on `sub`."""
    p_aud = sub.add_parser("audit-render", help="Audit rendered .pdf or .svg effective font sizes and vector hygiene")
    p_aud.add_argument("target_file", type=pathlib.Path, help="Path to rendered .pdf or .svg figure")
    p_aud.add_argument("--min-pt", type=float, default=5.0, help="Minimum physical font size in pt (default: 5.0)")
    p_aud.add_argument("--width-mm", type=float, default=None, help="Override target print width in mm for SVG scaling")
    p_aud.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_aud.add_argument("--strict", action="store_true", help="Exit 1 if any render hygiene warning is found")

    p_pal = sub.add_parser("audit-palette", help="Audit hex palette WCAG contrast and qualitative/sequential separability")
    p_pal.add_argument(
        "--colors",
        default=_OKABE_ITO_DEFAULT_CSV,
        help="Comma-separated #RRGGBB hex colors (default: Okabe-Ito 8-color palette)",
    )
    p_pal.add_argument("--mode", choices=("qualitative", "sequential"), default="qualitative", help="Palette type (default: qualitative)")
    p_pal.add_argument(
        "--min-delta-lstar",
        type=float,
        default=None,
        help="Min pairwise grayscale ΔL* in sequential mode (default: adaptive per stop count)",
    )
    p_pal.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_pal.add_argument("--strict", action="store_true", help="Exit 1 if palette fails checks")


def build_parser() -> argparse.ArgumentParser:
    """Constructs the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Unified ML & Neuroscience Figure 1 layout, OpenTikZ, and Bioicons retrieval CLI."
    )
    parser.add_argument("--cache-dir", default="", help="Optional custom metadata cache directory")
    parser.add_argument("--refresh", action="store_true", help="Force refresh cached remote indexes")
    sub = parser.add_subparsers(dest="command", required=True)

    p_route = sub.add_parser("route", help="Auto-classify a visual task and output recommended stack")
    p_route.add_argument("--task", required=True, help="Description of the figure or manuscript visual")

    p_fig1 = sub.add_parser("fig1", help="Search Fig1-Atlas (17.5k ML + 300 NeuroAI Figure 1s)")
    p_fig1.add_argument("--role", default="", help="Comma-separated roles (e.g. prior-vs-ours,concept,analysis-finding)")
    p_fig1.add_argument("--tags", default="", help="Comma-separated argument/domain tags")
    p_fig1.add_argument("-q", "--q", "--query", dest="q", default="", help="Free-text search keywords")
    p_fig1.add_argument("--venue", default="", help="Venue filter (ICLR, ICML, NeurIPS)")
    p_fig1.add_argument("--tier", default="", help="Comma-separated tiers (e.g. oral,spotlight)")
    p_fig1.add_argument("--hosted", action="store_true", help="Only entries with CC-hosted images")
    p_fig1.add_argument("--neuro", action="store_true", help="Filter to Neuroscience / Brain / NeuroAI papers")
    p_fig1.add_argument("--include-rivals", action="store_true", help="Also return closest topical rivals to avoid cloning")
    p_fig1.add_argument("--limit", type=int, default=10, help="Max results (1..200)")
    p_fig1.add_argument("--fetch", default="", help="Comma-separated Fig1-Atlas IDs to fetch full meta + image")
    p_fig1.add_argument("--thumb", action="store_true", help="Fetch lightweight WebP thumbnail instead of full PNG")
    p_fig1.add_argument("--out-dir", default="", help="Directory for fetched images")

    p_tikz = sub.add_parser("tikz", help="Search & pull compiling LaTeX/TikZ templates from OpenTikZ (CC0+MIT)")
    p_tikz.add_argument("-q", "--q", "--query", dest="q", default="", help="Search query (e.g. transformer, attention, lora, pipeline)")
    p_tikz.add_argument("--type", default="", help="Filter by type: template | example | icon")
    p_tikz.add_argument("--limit", type=int, default=12, help="Max results (1..200)")
    p_tikz.add_argument("--pull", default="", help="Comma-separated OpenTikZ IDs to download (.tex + edit_contract)")
    p_tikz.add_argument("--out-dir", default="", help="Destination directory for pulled TikZ files")

    p_bio = sub.add_parser("bioicons", help="Search & pull vector SVG neuroscience/bio icons from Bioicons")
    p_bio.add_argument("-q", "--q", "--query", dest="q", default="", help="Search query (e.g. macaque, mouse, neuron, cortex, eeg)")
    p_bio.add_argument("--category", default="", help="Category substring (e.g. Animals, Human_physiology, Lab_apparatus)")
    p_bio.add_argument(
        "--free-only",
        action="store_true",
        help="Restrict to CC0 / MIT / BSD icons (no caption attribution; retain MIT/BSD notice if redistributing SVG source)",
    )
    p_bio.add_argument("--limit", type=int, default=15, help="Max results (1..200)")
    p_bio.add_argument("--pull", default="", help="Comma-separated exact icon names to download as .svg")
    p_bio.add_argument("--out-dir", default="", help="Destination directory for pulled SVGs")
    _register_qa_subparsers(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    cache_dir = pathlib.Path(args.cache_dir).expanduser().resolve() if args.cache_dir else default_cache_dir()

    try:
        if args.command == "route":
            result = route_figure_task(args.task)
        elif args.command == "fig1":
            result = _run_fig1_cli(args, cache_dir)
        elif args.command == "tikz":
            result = _run_tikz_cli(args, cache_dir)
        elif args.command == "bioicons":
            result = _run_bioicons_cli(args, cache_dir)
        elif args.command == "audit-render":
            tpath = args.target_file.expanduser().resolve()
            ext = tpath.suffix.lower()
            if ext == ".svg":
                result = audit_svg_schematic(tpath, min_pt=args.min_pt, target_width_mm=args.width_mm)
            elif ext == ".pdf":
                result = audit_pdf_vector_typography(tpath, min_pt=args.min_pt)
            else:
                raise ValueError(f"Unsupported figure format {tpath.suffix!r}; expected .pdf or .svg.")
        elif args.command == "audit-palette":
            cols = [c.strip() for c in args.colors.split(",") if c.strip()]
            result = audit_palette_hex(cols, min_delta_lstar=args.min_delta_lstar, mode=args.mode)
        else:
            raise ValueError(f"Unsupported command: {args.command!r}")
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    out_text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if getattr(args, "output", None) is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(out_text, encoding="utf-8")
    sys.stdout.write(out_text)
    if getattr(args, "strict", False) and not result.get("clean", True):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
