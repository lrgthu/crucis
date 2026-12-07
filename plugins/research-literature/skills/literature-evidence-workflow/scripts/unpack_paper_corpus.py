#!/usr/bin/env python3
r"""Unpacks candidate papers into a structured local full-text/LaTeX corpus for Elicit-style extraction.

Provenance Priority Hierarchy:
1. arXiv `.tar.gz` LaTeX source -> flattens `\input{}` / `\include{}` into `fulltext.tex` + extracts `tables.tex`
2. Open-Access PDF or local `.pdf` -> extracts page-anchored `[Page N]` text via `pypdf` into `fulltext.txt`
3. Abstract-only fallback -> writes `abstract_only.txt` stamped `PROVENANCE_TIER: abstract_only`
"""

# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx>=0.27.0",
#   "pypdf>=4.2.0",
# ]
# ///

from __future__ import annotations

import argparse
import gzip
import io
import json
import logging
import os
import pathlib
import re
import sys
import tarfile
import time
import urllib.parse
from collections.abc import Sequence
from typing import Any

import httpx
from pypdf import PdfReader

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("unpack_corpus")

MAX_ARCHIVE_TOTAL_BYTES = 150 * 1024 * 1024
MAX_SINGLE_MEMBER_BYTES = 32 * 1024 * 1024
MIN_SUBSTANTIVE_TEX_CHARS = 64

ARXIV_RE = re.compile(
    r"(?:^arxiv:|arxiv\.org/(?:abs|pdf|html|e-print)/|^)"
    r"((?:\d{4}\.\d{4,5}|[a-z\-]+/\d{7})(?:v\d+)?)(?:\.pdf)?$",
    re.IGNORECASE,
)
INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
TABLE_RE = re.compile(
    r"(\\begin\{(?:table\*?|wraptable|longtable|supertabular)\}.*?\\end\{(?:table\*?|wraptable|longtable|supertabular)\})",
    re.DOTALL,
)
_URL_SPAN_RE = re.compile(r"\\(?:url|href)\{[^{}]*\}")
_SUPP_STEM_RE = re.compile(
    r"^(?:supp|supplement|supplemental|supplementary|appendix|si|sm)(?:[_-].*)?$",
    re.IGNORECASE,
)


def _load_dotenv_if_present() -> None:
    """Loads missing `OPENALEX_*` keys from `~/.env` without overriding environment vars."""
    env_file = pathlib.Path.home() / ".env"
    if not env_file.is_file():
        return
    for raw_ln in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("#") or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        key = k.removeprefix("export ").strip()
        if key in {"OPENALEX_API_KEY", "OPENALEX_MAILTO"} and not os.environ.get(key):
            os.environ[key] = v.strip().strip("'\"")


def slugify(text: str) -> str:
    """Normalizes an identifier string into a filesystem-safe folder slug."""
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip()).strip("_")
    return s[:64] or "paper"


def extract_arxiv_id(spec: str) -> str | None:
    """Extracts a clean arXiv identifier (preserving explicit `vN` version if given)."""
    cleaned = spec.strip().rstrip("/")
    if "arxiv.org/" in cleaned.lower():
        parsed = urllib.parse.urlparse(cleaned)
        cleaned = f"arxiv.org{parsed.path.rstrip('/')}"
    m = ARXIV_RE.search(cleaned)
    return m.group(1) if m else None


def strip_tex_comments(tex: str) -> str:
    """Strips unescaped LaTeX `%` comments while preserving `%` inside `\\url`/`\\href`."""
    out_lines: list[str] = []
    for ln in tex.splitlines():
        stash: list[str] = []

        def _mask(match: re.Match[str], bucket: list[str] = stash) -> str:
            bucket.append(match.group(0))
            return f"@@U{len(bucket) - 1}@@"

        masked = _URL_SPAN_RE.sub(_mask, ln)
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@U{idx}@@", orig)
        out_lines.append(stripped)
    return "\n".join(out_lines)


def flatten_tex_tree(
    root_tex: pathlib.Path,
    base_dir: pathlib.Path,
    visited: set[pathlib.Path] | None = None,
) -> str:
    """Recursively flattens `\\input`/`\\include` files strictly confined inside `base_dir`."""
    if visited is None:
        visited = set()
    base_root = base_dir.resolve()
    resolved = root_tex.resolve()
    if resolved in visited or not resolved.is_file() or not resolved.is_relative_to(base_root):
        return ""
    visited.add(resolved)
    content = strip_tex_comments(resolved.read_text(encoding="utf-8", errors="ignore"))

    def _repl(match: re.Match[str]) -> str:
        rel_target = match.group(1).strip()
        candidates = (
            resolved.parent / rel_target,
            resolved.parent / f"{rel_target}.tex",
            base_root / rel_target,
            base_root / f"{rel_target}.tex",
        )
        for cand in candidates:
            cand_res = cand.resolve()
            if cand_res.is_relative_to(base_root) and cand_res.is_file():
                sub = flatten_tex_tree(cand_res, base_root, visited)
                return f"\n% --- BEGIN INCLUDED FILE: {rel_target} ---\n{sub}\n% --- END INCLUDED FILE: {rel_target} ---\n"
        return match.group(0)

    return INPUT_RE.sub(_repl, content)


def _extract_safe_tex_archive(content: bytes, raw_dir: pathlib.Path) -> list[pathlib.Path]:
    """Extracts `.tex`/`.bib`/`.bbl`/`.sty` files with strict path and byte-bomb limits."""
    if len(content) > MAX_ARCHIVE_TOTAL_BYTES:
        return []
    raw_root = raw_dir.resolve()
    raw_root.mkdir(parents=True, exist_ok=True)
    tex_files: list[pathlib.Path] = []
    total_written = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile() or member.size < 0 or member.size > MAX_SINGLE_MEMBER_BYTES:
                    continue
                rel = pathlib.Path(member.name)
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                if rel.suffix.lower() not in {".tex", ".bib", ".bbl", ".sty"}:
                    continue
                dest = (raw_root / rel).resolve()
                if dest == raw_root or not dest.is_relative_to(raw_root):
                    continue
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                with fobj:
                    chunk = fobj.read(MAX_SINGLE_MEMBER_BYTES + 1)
                if len(chunk) > MAX_SINGLE_MEMBER_BYTES or (total_written + len(chunk)) > MAX_ARCHIVE_TOTAL_BYTES:
                    return []
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(chunk)
                total_written += len(chunk)
                if dest.suffix.lower() == ".tex":
                    tex_files.append(dest)
    except tarfile.TarError:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(content)) as gz:
                decompressed = gz.read(MAX_SINGLE_MEMBER_BYTES + 1)
            if len(decompressed) > MAX_SINGLE_MEMBER_BYTES:
                return []
            main_p = (raw_root / "main.tex").resolve()
            if not main_p.is_relative_to(raw_root):
                return []
            main_p.write_bytes(decompressed)
            tex_files.append(main_p)
        except OSError:
            return []
    return tex_files


def _select_primary_root_tex(tex_files: Sequence[pathlib.Path]) -> pathlib.Path:
    """Selects primary manuscript root `.tex`, preferring main stems over supplement roots."""
    doc_roots = [
        p for p in tex_files if "\\documentclass" in p.read_text(encoding="utf-8", errors="ignore")
    ]
    pool = doc_roots or list(tex_files)
    preferred = {"main", "paper", "manuscript", "article", "iclr", "neurips", "icml"}
    return max(
        pool,
        key=lambda p: (
            0 if _SUPP_STEM_RE.match(p.stem) else 1,
            1 if p.stem.lower() in preferred else 0,
            p.stat().st_size,
        ),
    )


def unpack_arxiv_source(
    client: httpx.Client, arxiv_id: str, paper_dir: pathlib.Path
) -> dict[str, Any] | None:
    """Downloads and flattens an arXiv e-print tarball into `fulltext.tex` and `tables.tex`."""
    url = f"https://arxiv.org/e-print/{arxiv_id}"
    try:
        resp = client.get(url)
        if resp.status_code != 200 or not resp.content:
            return None
    except httpx.HTTPError as exc:
        logger.warning("arXiv e-print download failed for %s: %s", arxiv_id, exc)
        return None

    raw_dir = paper_dir / "raw_tex"
    raw_dir.mkdir(parents=True, exist_ok=True)
    tex_files = _extract_safe_tex_archive(resp.content, raw_dir)
    if not tex_files:
        return None

    root_tex = _select_primary_root_tex(tex_files)
    visited: set[pathlib.Path] = set()
    primary_flattened = flatten_tex_tree(root_tex, raw_dir, visited)
    supp_flattened: list[str] = []
    for extra in sorted(tex_files):
        if extra.resolve() not in visited and _SUPP_STEM_RE.match(extra.stem):
            extra_txt = flatten_tex_tree(extra, raw_dir, visited)
            if extra_txt.strip():
                supp_flattened.append(f"\n\n% --- SUPPLEMENTARY TEX FILE: {extra.name} ---\n{extra_txt}")

    flattened = primary_flattened + "".join(supp_flattened)
    non_ws_chars = len(re.sub(r"(?:%[^\n]*|\s)+", "", flattened))
    if non_ws_chars < MIN_SUBSTANTIVE_TEX_CHARS:
        return None

    full_tex_path = paper_dir / "fulltext.tex"
    full_tex_path.write_text(flattened, encoding="utf-8")

    tables = TABLE_RE.findall(flattened)
    tables_path = paper_dir / "tables.tex"
    tables_body = (
        "\n\n% ==========================================\n\n".join(tables)
        if tables
        else "% Zero table environments found in flattened LaTeX source.\n"
    )
    tables_path.write_text(tables_body, encoding="utf-8")

    return {
        "provenance_tier": "latex_source",
        "primary_text_path": str(full_tex_path),
        "tables_path": str(tables_path),
        "table_count": len(tables),
        "char_count": len(flattened),
    }


def extract_pdf_bytes_to_text(pdf_bytes: bytes, paper_dir: pathlib.Path) -> dict[str, Any] | None:
    """Extracts page-indexed `[Page N]` plain text from PDF bytes using `pypdf`."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages_out: list[str] = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages_out.append(f"=== [Page {idx}] ===\n{txt}")
        if not pages_out:
            return None
        joined = "\n\n".join(pages_out)
        out_path = paper_dir / "fulltext.txt"
        out_path.write_text(joined, encoding="utf-8")
        return {
            "provenance_tier": "oa_pdf_fulltext",
            "primary_text_path": str(out_path),
            "tables_path": None,
            "page_count": len(reader.pages),
            "char_count": len(joined),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("PDF parsing failed: %s", exc)
        return None


def _title_word_overlap(q: str, cand: str) -> float:
    """Computes token Jaccard similarity between a title query and candidate title."""
    wq = {w for w in re.findall(r"[a-z0-9]{2,}", q.lower())}
    wc = {w for w in re.findall(r"[a-z0-9]{2,}", cand.lower())}
    if not wq or not wc:
        return 0.0
    return len(wq & wc) / len(wq | wc)


def _parse_openalex_work(
    w: dict[str, Any], fallback_str: str, extracted_ax: str | None
) -> dict[str, Any]:
    """Converts an OpenAlex work JSON object into normalized corpus item metadata."""
    oa_url = (w.get("open_access") or {}).get("oa_url")
    raw_doi = (w.get("doi") or "").replace("https://doi.org/", "")
    arxiv_id = extracted_ax
    if raw_doi.lower().startswith("10.48550/arxiv."):
        arxiv_id = arxiv_id or re.sub(r"^10\.48550/arxiv\.", "", raw_doi, flags=re.IGNORECASE)
        raw_doi = ""
    venue = ""
    for loc in [w.get("primary_location")] + (w.get("locations") or []):
        if not loc:
            continue
        lp = loc.get("landing_page_url") or ""
        if "arxiv.org/" in lp and not arxiv_id:
            arxiv_id = extract_arxiv_id(lp)
        disp = ((loc.get("source") or {}).get("display_name") or "").strip()
        if disp and "arxiv" not in disp.lower() and not venue:
            venue = disp
    authors = [
        ((a.get("author") or {}).get("display_name") or "").strip()
        for a in (w.get("authorships") or [])
        if (a.get("author") or {}).get("display_name")
    ]
    inv = w.get("abstract_inverted_index") or {}
    pos = {p: word for word, plist in inv.items() for p in plist}
    abstract = " ".join(pos[i] for i in sorted(pos)) if pos else None
    oa_short = str(w.get("id") or "").split("/")[-1]
    cid = f"doi:{raw_doi}" if raw_doi else (f"arxiv:{arxiv_id}" if arxiv_id else f"oa:{oa_short}")
    return {
        "title": w.get("title") or (f"arXiv:{arxiv_id}" if arxiv_id else fallback_str),
        "authors": authors,
        "year": w.get("publication_year"),
        "venue": venue or ("arXiv" if arxiv_id else None),
        "doi": raw_doi or None,
        "arxiv_id": arxiv_id,
        "oa_pdf_url": oa_url or (f"https://arxiv.org/pdf/{arxiv_id}.pdf" if arxiv_id else None),
        "abstract": abstract,
        "canonical_id": cid,
    }


def _looks_like_local_path_arg(s: str) -> bool:
    """Detects local filesystem path arguments so typos are never sent to external APIs."""
    low = s.lower()
    if low.startswith(("http://", "https://", "arxiv:", "doi:", "10.")):
        return False
    if extract_arxiv_id(s) is not None:
        return False
    if s.startswith(("/", "./", "../", "~")):
        return True
    return low.endswith((".pdf", ".tar.gz", ".tgz", ".gz", ".tex"))


def resolve_lightweight_item(
    client: httpx.Client, spec: str | dict[str, Any], api_key: str = ""
) -> dict[str, Any]:
    """Resolves a local PDF path, arXiv ID/URL, DOI, or title via OpenAlex."""
    if isinstance(spec, dict):
        return spec
    s = spec.strip()
    local_p = pathlib.Path(s).expanduser()
    if local_p.is_file() and local_p.suffix.lower() == ".pdf":
        return {"title": local_p.stem, "local_pdf": str(local_p.resolve()), "canonical_id": f"local:{local_p.stem}"}
    if _looks_like_local_path_arg(s):
        raise FileNotFoundError(f"Local paper file does not exist: {local_p}")

    extracted_ax = extract_arxiv_id(s)
    base_ax = re.sub(r"v\d+$", "", extracted_ax, flags=re.IGNORECASE) if extracted_ax else None
    doi_clean = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", s, flags=re.IGNORECASE)
    is_free_query = False
    params: dict[str, str] = {"api_key": api_key} if api_key else {}
    if base_ax:
        url = f"https://api.openalex.org/works/https://doi.org/10.48550/arXiv.{base_ax}"
    elif doi_clean.startswith("10."):
        url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi_clean, safe='/')}"
    else:
        is_free_query = True
        url = "https://api.openalex.org/works"
        params = {**params, "search": s, "per-page": "3"}

    try:
        r = client.get(url, params=params)
        if r.status_code == 200:
            data = r.json()
            cands = data.get("results") if isinstance(data, dict) and "results" in data else ([data] if isinstance(data, dict) and "id" in data else [])
            for w in cands or []:
                if is_free_query and _title_word_overlap(s, str(w.get("title") or "")) < 0.60:
                    continue
                return _parse_openalex_work(w, s, extracted_ax)
    except (httpx.HTTPError, ValueError):
        pass

    if extracted_ax:
        return {
            "title": f"arXiv:{extracted_ax}",
            "arxiv_id": extracted_ax,
            "oa_pdf_url": f"https://arxiv.org/pdf/{extracted_ax}.pdf",
            "canonical_id": f"arxiv:{extracted_ax}",
        }
    return {"title": s, "canonical_id": slugify(s)}


def _unpack_one_candidate(
    client: httpx.Client,
    item: str | dict[str, Any],
    idx: int,
    total: int,
    out_root: pathlib.Path,
    api_key: str = "",
) -> dict[str, Any]:
    """Resolves and unpacks one paper into `<out_root>/<idx>_<slug>/`."""
    meta = resolve_lightweight_item(client, item, api_key=api_key)
    cid = meta.get("canonical_id") or f"paper_{idx}"
    folder = out_root / f"{idx:02d}_{slugify(cid)}"
    folder.mkdir(parents=True, exist_ok=True)

    extraction_info: dict[str, Any] | None = None
    local_pdf_s = str(meta.get("local_pdf") or "").strip()
    if local_pdf_s:
        lp = pathlib.Path(local_pdf_s).expanduser()
        if lp.is_file() and lp.suffix.lower() == ".pdf":
            extraction_info = extract_pdf_bytes_to_text(lp.read_bytes(), folder)
    if not extraction_info and meta.get("arxiv_id"):
        time.sleep(1.0)
        extraction_info = unpack_arxiv_source(client, str(meta["arxiv_id"]), folder)
    oa_url = str(meta.get("oa_pdf_url") or "").strip()
    if not extraction_info and re.match(r"^https?://", oa_url, flags=re.IGNORECASE):
        try:
            time.sleep(0.5)
            resp = client.get(oa_url)
            if resp.status_code == 200 and resp.content[:5].startswith(b"%PDF-"):
                (folder / "paper.pdf").write_bytes(resp.content)
                extraction_info = extract_pdf_bytes_to_text(resp.content, folder)
        except httpx.HTTPError:
            pass
    if not extraction_info:
        raw_abs = str(meta.get("abstract") or "").strip()
        tier_name = "abstract_only" if raw_abs else "metadata_only"
        abs_path = folder / f"{tier_name}.txt"
        abs_txt = (
            f"PROVENANCE_TIER: {tier_name}\n"
            "WARNING: Full text was not openly accessible. Do NOT guess experimental hyperparameters or ablation numbers not stated below.\n\n"
            f"Title: {meta.get('title')}\n"
            f"Year: {meta.get('year')}\n"
            f"Abstract:\n{raw_abs or 'No abstract available.'}\n"
        )
        abs_path.write_text(abs_txt, encoding="utf-8")
        extraction_info = {
            "provenance_tier": tier_name,
            "primary_text_path": str(abs_path),
            "tables_path": None,
            "char_count": len(abs_txt),
        }

    entry = {
        "index": idx,
        "canonical_id": cid,
        "title": meta.get("title"),
        "authors": meta.get("authors", []),
        "year": meta.get("year"),
        "venue": meta.get("venue"),
        "doi": meta.get("doi"),
        "arxiv_id": meta.get("arxiv_id"),
        "folder": str(folder),
        **extraction_info,
    }
    (folder / "metadata.json").write_text(json.dumps(entry, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info(
        "[%d/%d] %s -> %s (%d chars)",
        idx,
        total,
        str(meta.get("title", cid))[:55],
        entry["provenance_tier"],
        entry["char_count"],
    )
    return entry


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Unpack candidate papers into a local full-text/LaTeX corpus.")
    parser.add_argument("--papers", nargs="*", default=[], help="Paper IDs (arXiv, DOI, title) or local .pdf paths")
    parser.add_argument("--from-json", help="Path to JSON from scholarly_graph.py (lineage or resolve)")
    parser.add_argument("--roles", nargs="*", default=["seed", "ancestor", "frontier", "semantic_sibling"], help="Roles to include when reading --from-json")
    parser.add_argument("--max-papers", type=int, default=25, help="Max papers to unpack (default: 25)")
    parser.add_argument("--out-dir", required=True, help="Output corpus directory")
    args = parser.parse_args(argv)

    out_root = pathlib.Path(args.out_dir).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    candidates: list[str | dict[str, Any]] = list(args.papers)
    if args.from_json:
        src_json = pathlib.Path(args.from_json).expanduser()
        if not src_json.is_file():
            sys.stderr.write(f"Input JSON not found: {src_json}\n")
            return 2
        jdata = json.loads(src_json.read_text(encoding="utf-8"))
        if "nodes" in jdata:
            allowed = set(args.roles)
            candidates.extend([n for n in jdata["nodes"] if n.get("role") in allowed])
        elif "results" in jdata:
            candidates.extend([r["resolved"] for r in jdata["results"] if r.get("resolved")])

    candidates = candidates[: args.max_papers]
    _load_dotenv_if_present()
    oa_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    mailto = os.environ.get("OPENALEX_MAILTO", "").strip()
    ua = f"ResearchLiteratureCorpusUnpacker/1.0 ({mailto})" if mailto else "ResearchLiteratureCorpusUnpacker/1.0"
    manifest_items: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=40.0, follow_redirects=True, headers={"User-Agent": ua}) as client:
            for idx, item in enumerate(candidates, start=1):
                manifest_items.append(
                    _unpack_one_candidate(client, item, idx, len(candidates), out_root, api_key=oa_key)
                )
    except FileNotFoundError as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    manifest = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "corpus_dir": str(out_root),
        "paper_count": len(manifest_items),
        "tier_counts": {
            tier: sum(1 for x in manifest_items if x["provenance_tier"] == tier)
            for tier in ("latex_source", "oa_pdf_fulltext", "abstract_only", "metadata_only")
        },
        "papers": manifest_items,
    }
    manifest_path = out_root / "corpus_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.info("Wrote corpus manifest -> %s", manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
