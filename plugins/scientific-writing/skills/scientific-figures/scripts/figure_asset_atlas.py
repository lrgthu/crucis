#!/usr/bin/env python3
r"""Unified ML & Neuroscience Figure 1 Layout, Parametric TikZ & Vector Icon CLI.

Provides zero-bloat, on-demand cached retrieval and routing across three open
repositories without cluttering project workspaces:
1. `route`: Classifies a figure request (ML vs. Neuroscience/NeuroAI; Figure 1
   schematic vs. brain ROI/surface vs. electrophysiology vs. quantitative plot)
   and recommends the normative toolchain + search commands.
2. `fig1`: Searches Fig1-Atlas (17,563 accepted ICLR/ICML/NeurIPS 2026 papers,
   including 300+ NeuroAI/brain papers) by rhetorical argument role, boosting
   Oral/Spotlight exemplars, flagging close-competitor rivals to avoid visual
   cloning, and fetching CC-licensed reference thumbnails.
3. `tikz`: Searches and pulls compiling standalone LaTeX/TikZ templates, icons,
   and `edit_contract` metadata from OpenTikZ (MIT code + CC0-1.0 content).
4. `bioicons`: Searches and pulls pure vector `.svg` neuroscience, animal
   (macaque, mouse), neuron, physiology, and apparatus icons from Bioicons
   (CC0 / MIT / CC-BY with automatic attribution strings).
"""

# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx>=0.27.0",
# ]
# ///

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import json
import os
import pathlib
import re
import sys
import tempfile
import time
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
NORMATIVE_ROLE_BONUS: Mapping[str, float] = {
    "prior-vs-ours": 1.5,
    "problem-setup": 1.2,
    "concept": 1.2,
    "analysis-finding": 1.2,
    "before-after": 1.0,
    "teaser-result": 0.6,
    "overview-framework": 0.2,
    "pipeline": -0.6,
}

TIER_BONUS: Mapping[str, float] = {
    "oral": 2.5,
    "spotlight": 1.5,
    "poster": 0.0,
}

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
    "gradient", "inference", "kernel", "kv", "lantency", "latency", "llm",
    "lora", "loss", "mlp", "moe", " multimodal", "optimizer", "perplexity",
    "pretraining", "quantization", "rag", "reasoning", "reward", "rl",
    "router", "routing", "scaling", "sparse", "token", "transformer", "vlm",
})

ZERO_ATTRIBUTION_LICENSES = frozenset({"cc-0", "cc0", "cc0-1.0", "mit", "bsd"})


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
    headers = {"User-Agent": "scientific-figures-atlas/1.0"}
    with httpx.Client(timeout=45.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()

    tmp_path = cache_file.with_suffix(".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    tmp_path.replace(cache_file)
    return payload


def download_binary(url: str, dest_path: pathlib.Path) -> pathlib.Path:
    """Downloads a remote asset file to `dest_path` if not already cached."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    if dest_path.is_file() and dest_path.stat().st_size > 0:
        return dest_path
    headers = {"User-Agent": "scientific-figures-atlas/1.0"}
    hf_tok = os.environ.get("HF_TOKEN", "").strip()
    if hf_tok and "huggingface.co" in url:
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
    """Formats required license attribution string for a Bioicons SVG entry."""
    lic = str(item.get("license", "")).lower()
    name = str(item.get("name", "icon"))
    author = str(item.get("author", "unknown"))
    if lic in ZERO_ATTRIBUTION_LICENSES:
        return f"No attribution required ({lic.upper()}; source: Bioicons/{author})"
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
    """Extracts domain and visual-archetype boolean signals from `task_text`."""
    low = (task_text or "").lower()
    words = set(re.findall(r"[a-z0-9]+", low))
    has_neuro = bool(words & NEURO_KEYWORDS) or any(
        kw in low for kw in ("brain", "fmri", "eeg", "meg", "cortex", "macaque", "mouse", "neuron", "2-photon", "2p")
    )
    has_ml = bool(words & ML_KEYWORDS)
    domain = "neuroai" if (has_neuro and has_ml) else ("neuroscience" if has_neuro else ("ml" if has_ml else "general_science"))
    is_fig1 = any(
        kw in low
        for kw in (
            "fig 1", "fig. 1", "figure 1", "teaser", "overview", "architecture",
            "schematic", "paradigm", "pipeline", "framework", "concept", "method diagram",
            "主图", "框架图", "示意图", "范式图", "架构图", "流程图",
        )
    )
    is_brain_map = has_neuro and any(
        kw in low
        for kw in (
            "surface", "flatmap", "cortex", "cortical", "roi", "parcellation",
            "schaefer", "glasser", "subcortical", "tract", "slice", "allen ccf",
            "脑区", "皮层", "切片", "连接组",
        )
    )
    is_ephys = has_neuro and any(
        kw in low
        for kw in (
            "raster", "psth", "spike", "neuropixels", "utah", "mua", "trajectory",
            "manifold", "dpca", "topomap", "erp", "ersp", "eeg", "meg", "ieeg",
            "脉冲", "群体", "流形", "地形图",
        )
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
            "Run `fig1` search (--tier oral,spotlight, avoiding pure Bizzwidget pipelines) + `--rivals` anti-clone check; "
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
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else pathlib.Path(tempfile.gettempdir()) / "fig1_atlas_refs"
        fetched: list[dict[str, Any]] = []
        for raw_pid in args.fetch.split(","):
            pid = raw_pid.strip()
            if not pid:
                continue
            meta = fetch_cached_json(f"{site}/p/{pid}.json", cache_dir / "fig1_meta" / f"{pid}.json", refresh=args.refresh)
            img_url = meta.get("thumb_url") if args.thumb else meta.get("image_url")
            local_img = None
            if img_url:
                ext = ".webp" if args.thumb else ".png"
                local_img = str(download_binary(str(img_url), out_dir / f"{pid}{ext}"))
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
    if args.include_rivals and (tags or args.q):
        rival_cfg = dataclasses.replace(cfg, roles=(), tiers=(), rivals_mode=True, limit=5)
        out["closest_rivals_avoid_cloning"] = search_fig1_records(index_data, rival_cfg)
    return out


def _run_tikz_cli(args: argparse.Namespace, cache_dir: pathlib.Path) -> dict[str, Any]:
    raw_base = os.environ.get("OPENTIKZ_RAW_BASE", OPENTIKZ_RAW_DEFAULT).rstrip("/")
    catalog = fetch_cached_json(f"{raw_base}/catalog.json", cache_dir / "opentikz_catalog.json", refresh=args.refresh)

    if args.pull:
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else pathlib.Path(tempfile.gettempdir()) / "opentikz_pulled"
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
            preview_name = str(rec.get("preview") or f"{stem}.svg")
            target_sub = out_dir / tid
            tex_file = download_binary(f"{raw_base}/{rel_path}/{stem}.tex", target_sub / f"{stem}.tex")
            meta_file = download_binary(f"{raw_base}/{rel_path}/{stem}.meta.json", target_sub / f"{stem}.meta.json")
            svg_file = download_binary(f"{raw_base}/{rel_path}/{preview_name}", target_sub / preview_name)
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
        out_dir = pathlib.Path(args.out_dir).expanduser().resolve() if args.out_dir else pathlib.Path(tempfile.gettempdir()) / "bioicons_pulled"
        by_name = {str(it.get("name", "")).lower(): it for it in icons}
        pulled: list[dict[str, Any]] = []
        for raw_name in args.pull.split(","):
            nm = raw_name.strip().lower()
            if not nm:
                continue
            if nm not in by_name:
                raise ValueError(f"Bioicon {raw_name!r} not found in icons.json")
            it = by_name[nm]
            lic = str(it.get("license", ""))
            cat = str(it.get("category", ""))
            author = str(it.get("author", ""))
            exact_name = str(it.get("name", ""))
            svg_url = f"{raw_base}/{lic}/{cat}/{author}/{exact_name}.svg"
            dest = download_binary(svg_url, out_dir / f"{exact_name}.svg")
            pulled.append({
                "name": exact_name,
                "svg_path": str(dest),
                "license": lic,
                "attribution": format_bioicon_attribution(it),
            })
        return {"pulled": pulled}

    hits = search_bioicons_catalog(
        icons,
        AssetQuery(query=args.q, category_or_type=args.category, free_only=args.free_only, limit=args.limit),
    )
    return {"count": len(hits), "icons": hits}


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
    p_fig1.add_argument("--q", default="", help="Free-text search keywords")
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
    p_tikz.add_argument("--q", default="", help="Search query (e.g. transformer, attention, lora, pipeline)")
    p_tikz.add_argument("--type", default="", help="Filter by type: template | example | icon")
    p_tikz.add_argument("--limit", type=int, default=12, help="Max results (1..200)")
    p_tikz.add_argument("--pull", default="", help="Comma-separated OpenTikZ IDs to download (.tex + edit_contract)")
    p_tikz.add_argument("--out-dir", default="", help="Destination directory for pulled TikZ files")

    p_bio = sub.add_parser("bioicons", help="Search & pull vector SVG neuroscience/bio icons from Bioicons")
    p_bio.add_argument("--q", default="", help="Search query (e.g. macaque, mouse, neuron, cortex, eeg)")
    p_bio.add_argument("--category", default="", help="Category substring (e.g. Animals, Human_physiology, Lab_apparatus)")
    p_bio.add_argument("--free-only", action="store_true", help="Restrict to CC0 / MIT / BSD icons requiring zero attribution")
    p_bio.add_argument("--limit", type=int, default=15, help="Max results (1..200)")
    p_bio.add_argument("--pull", default="", help="Comma-separated exact icon names to download as .svg")
    p_bio.add_argument("--out-dir", default="", help="Destination directory for pulled SVGs")

    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    cache_dir = pathlib.Path(args.cache_dir).expanduser().resolve() if args.cache_dir else default_cache_dir()

    if args.command == "route":
        result = route_figure_task(args.task)
    elif args.command == "fig1":
        result = _run_fig1_cli(args, cache_dir)
    elif args.command == "tikz":
        result = _run_tikz_cli(args, cache_dir)
    elif args.command == "bioicons":
        result = _run_bioicons_cli(args, cache_dir)
    else:
        raise ValueError(f"Unsupported command: {args.command!r}")

    sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
