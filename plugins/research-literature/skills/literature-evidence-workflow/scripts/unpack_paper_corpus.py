#!/usr/bin/env python3
r"""Unpacks candidate papers into a structured local full-text/LaTeX corpus for Elicit-style extraction.

Provenance Priority Hierarchy:
1. arXiv `.tar.gz` LaTeX source (or local `.tex`/`.tar.gz`) -> flattens `\input{}` / `\include{}` into `fulltext.tex` + extracts `tables.tex`
2. Open-Access PDF or local `.pdf` -> extracts page-anchored `[Page N]` text via `pypdf` into `fulltext.txt`
3. Abstract/Metadata-only fallback -> writes `abstract_only.txt` or `metadata_only.txt` stamped with locked `PROVENANCE_TIER`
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
import hashlib
import io
import ipaddress
import json
import logging
import os
import pathlib
import re
import shutil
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
MAX_PDF_DOWNLOAD_BYTES = 64 * 1024 * 1024
MAX_SINGLE_MEMBER_BYTES = 32 * 1024 * 1024
MIN_SUBSTANTIVE_TEX_CHARS = 64

ARXIV_RE = re.compile(
    r"(?:^arxiv:|arxiv\.org/(?:abs|pdf|html|e-print)/|^)"
    r"((?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z\-]+)?/\d{7})(?:v\d+)?)(?:\.pdf)?$",
    re.IGNORECASE,
)
INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
TABLE_RE = re.compile(
    r"(\\begin\{(?:table\*?|sidewaystable\*?|wraptable|longtable|supertabular)\}.*?"
    r"\\end\{(?:table\*?|sidewaystable\*?|wraptable|longtable|supertabular)\})",
    re.DOTALL,
)
_URL_SPAN_RE = re.compile(r"\\(?:url|href)\{[^{}]*\}")
_SUPP_STEM_RE = re.compile(
    r"^(?:supp|supplement|supplemental|supplementary|appendix|si|sm)(?:[_-].*)?$",
    re.IGNORECASE,
)
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")


def _is_safe_public_http_url(url: str) -> bool:
    """Rejects non-HTTP(S), loopback, link-local, RFC1918, and internal hostnames (SSRF guard)."""
    try:
        parsed = urllib.parse.urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.strip().lower().rstrip(".")
    if host in {"localhost", "ip6-localhost"} or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _download_bounded_bytes(
    client: httpx.Client, url: str, max_bytes: int
) -> bytes | None:
    """Streams an HTTP GET response while enforcing public-host checks and `max_bytes` cap."""
    if not _is_safe_public_http_url(url):
        logger.warning("Blocked non-public or unsupported URL: %s", url)
        return None
    try:
        with client.stream("GET", url) as resp:
            if resp.status_code != 200 or not _is_safe_public_http_url(str(resp.url)):
                return None
            cl_hdr = resp.headers.get("Content-Length")
            if cl_hdr and cl_hdr.isdigit() and int(cl_hdr) > max_bytes:
                logger.warning("Response Content-Length %s exceeds %d B cap for %s", cl_hdr, max_bytes, url)
                return None
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes(chunk_size=65536):
                total += len(chunk)
                if total > max_bytes:
                    logger.warning("Streamed download exceeded %d B cap for %s", max_bytes, url)
                    return None
                chunks.append(chunk)
            return b"".join(chunks)
    except httpx.HTTPError as exc:
        logger.warning("Download failed for %s: %s", url, exc)
        return None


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


_TEX_STRUCTURAL_MARKER_RE = re.compile(
    r"\\(?:documentclass|documentstyle|begin\{(?:document|abstract|equation|table|figure)\}|"
    r"section\*?\{|title\{|author\{|input\{|include\{|usetikzlibrary\{|def\\|newcommand\b)"
)
_PREPRINT_DISP_RE = re.compile(
    r"\b(?:arxiv(?:\.org)?|corr|biorxiv|medrxiv|chemrxiv|ssrn|research\s+square|preprints?|hal|"
    r"zenodo|figshare|osf(?:\s+preprints)?|techrxiv|psyarxiv|socarxiv|eartharxiv)\b",
    re.IGNORECASE,
)


def _looks_like_latex_bytes(payload: bytes) -> bool:
    """Verifies payload is genuine UTF-8/Latin-1 TeX source rather than PDF/PS/HTML/status text."""
    head = payload[:4096].lstrip()
    if not head or b"\x00" in payload[:4096]:
        return False
    if head.startswith((b"%PDF-", b"%!PS-", b"<html", b"<!DOCTYPE html", b"<!doctype html")):
        return False
    decoded = payload[:65536].decode("utf-8", errors="ignore")
    return bool(_TEX_STRUCTURAL_MARKER_RE.search(decoded))


def flatten_tex_tree(
    root_tex: pathlib.Path,
    base_dir: pathlib.Path,
    visited: set[pathlib.Path] | None = None,
    unresolved: list[str] | None = None,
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
                sub = flatten_tex_tree(cand_res, base_root, visited, unresolved)
                return f"\n% --- BEGIN INCLUDED FILE: {rel_target} ---\n{sub}\n% --- END INCLUDED FILE: {rel_target} ---\n"
        if unresolved is not None and rel_target not in unresolved:
            unresolved.append(rel_target)
        return match.group(0)

    return INPUT_RE.sub(_repl, content)


def _extract_single_tex_fallback(
    content: bytes, raw_root: pathlib.Path
) -> list[pathlib.Path]:
    """Decompresses single-file gzip or raw `.tex` bytes into `raw_root/main.tex`."""
    payload: bytes | None = None
    if content[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(content)) as gz:
                decompressed = gz.read(MAX_SINGLE_MEMBER_BYTES + 1)
            if len(decompressed) <= MAX_SINGLE_MEMBER_BYTES:
                payload = decompressed
        except OSError:
            return []
    elif len(content) <= MAX_SINGLE_MEMBER_BYTES:
        payload = content
    if payload is None or not _looks_like_latex_bytes(payload):
        return []
    main_p = (raw_root / "main.tex").resolve()
    if not main_p.is_relative_to(raw_root):
        return []
    main_p.write_bytes(payload)
    return [main_p]


def _extract_safe_tex_archive(content: bytes, raw_dir: pathlib.Path) -> list[pathlib.Path]:
    """Extracts `.tex`/`.bib`/`.bbl`/`.sty` files streamingly with strict path and size guards."""
    if not content or len(content) > MAX_ARCHIVE_TOTAL_BYTES or content.lstrip()[:5] == b"%PDF-":
        return []
    if raw_dir.is_symlink():
        raise ValueError(f"Refusing to extract into symlinked directory: {raw_dir}")
    raw_root = raw_dir.resolve()
    shutil.rmtree(raw_root, ignore_errors=True)
    raw_root.mkdir(parents=True, exist_ok=True)
    tex_files: list[pathlib.Path] = []
    total_written = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(content), mode="r:*") as tf:
            while True:
                member = tf.next()
                if member is None:
                    break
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
                if dest.suffix.lower() == ".tex" and chunk.lstrip()[:5] == b"%PDF-":
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(chunk)
                total_written += len(chunk)
                if dest.suffix.lower() == ".tex":
                    tex_files.append(dest)
    except tarfile.TarError:
        return _extract_single_tex_fallback(content, raw_root)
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


def _flatten_tex_archive_bytes(content: bytes, paper_dir: pathlib.Path) -> dict[str, Any] | None:
    """Extracts and flattens raw TeX/tarball bytes into `fulltext.tex` and `tables.tex`."""
    raw_dir = paper_dir / "raw_tex"
    tex_files = _extract_safe_tex_archive(content, raw_dir)
    if not tex_files:
        return None
    root_tex = _select_primary_root_tex(tex_files)
    visited: set[pathlib.Path] = set()
    unresolved: list[str] = []
    primary_flattened = flatten_tex_tree(root_tex, raw_dir, visited, unresolved)
    supp_flattened: list[str] = []
    for extra in sorted(tex_files):
        if extra.resolve() not in visited and _SUPP_STEM_RE.match(extra.stem):
            extra_txt = flatten_tex_tree(extra, raw_dir, visited, unresolved)
            if extra_txt.strip():
                supp_flattened.append(f"\n\n% --- SUPPLEMENTARY TEX FILE: {extra.name} ---\n{extra_txt}")

    flattened = primary_flattened + "".join(supp_flattened)
    non_ws_chars = len(re.sub(r"(?:%[^\n]*|\s)+", "", flattened))
    if non_ws_chars < MIN_SUBSTANTIVE_TEX_CHARS or not _looks_like_latex_bytes(flattened.encode("utf-8")):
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
        "unresolved_tex_includes": unresolved,
    }


def unpack_arxiv_source(
    client: httpx.Client, arxiv_id: str, paper_dir: pathlib.Path
) -> dict[str, Any] | None:
    """Downloads and flattens an arXiv e-print tarball into `fulltext.tex` and `tables.tex`."""
    payload = _download_bounded_bytes(
        client, f"https://arxiv.org/e-print/{arxiv_id}", MAX_ARCHIVE_TOTAL_BYTES
    )
    if not payload:
        return None
    return _flatten_tex_archive_bytes(payload, paper_dir)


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
    """Computes Unicode-aware token Jaccard similarity between a title query and candidate title."""
    wq = {w for w in re.findall(r"[\w]{2,}", q.lower(), flags=re.UNICODE)}
    wc = {w for w in re.findall(r"[\w]{2,}", cand.lower(), flags=re.UNICODE)}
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
        src_obj = loc.get("source") or {}
        disp = (src_obj.get("display_name") or "").strip()
        src_type = str(src_obj.get("type") or "").lower()
        if disp and src_type != "repository" and not _PREPRINT_DISP_RE.search(disp) and not venue:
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
    cid = (
        f"doi:{raw_doi.lower()}"
        if raw_doi
        else (f"arxiv:{arxiv_id.lower()}" if arxiv_id else f"openalex:{oa_short}")
    )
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
    if low.startswith(("http://", "https://", "arxiv:", "doi:", "10.", "oa:", "openalex:", "s2:", "pmid:", "pmcid:", "openreview:")):
        return False
    if extract_arxiv_id(s) is not None:
        return False
    if s.startswith(("/", "./", "../", "~")):
        return True
    return low.endswith((".pdf", ".tar.gz", ".tgz", ".gz", ".tex"))


def _local_canonical_id(resolved_path: pathlib.Path) -> str:
    """Computes a collision-free local canonical ID (`local:<stem>_<8hex>`) from resolved path."""
    stem = resolved_path.name
    for suf in (".tar.gz", ".tgz", ".pdf", ".tex", ".gz"):
        if stem.lower().endswith(suf):
            stem = stem[: -len(suf)]
            break
    digest8 = hashlib.sha256(str(resolved_path).encode("utf-8")).hexdigest()[:8]
    return f"local:{slugify(stem)}_{digest8}"


def _try_resolve_s2_or_openreview(client: httpx.Client, s: str) -> dict[str, Any] | None:
    """Resolves explicit `s2:<40-hex>` or `openreview:<forum>` identifiers before OpenAlex."""
    s2_m = re.match(r"^(?:s2:)?([0-9a-f]{40})$", s, flags=re.IGNORECASE)
    if s2_m:
        try:
            r_s2 = client.get(
                f"https://api.semanticscholar.org/graph/v1/paper/{s2_m.group(1).lower()}",
                params={"fields": "title,authors,year,venue,externalIds,openAccessPdf,abstract"},
            )
            if r_s2.status_code == 200:
                d_s2 = r_s2.json()
                ext = d_s2.get("externalIds") or {}
                ax_s2, doi_s2 = ext.get("ArXiv"), ext.get("DOI")
                return {
                    "title": d_s2.get("title") or s,
                    "authors": [a.get("name", "") for a in (d_s2.get("authors") or []) if a.get("name")],
                    "year": d_s2.get("year"),
                    "venue": d_s2.get("venue") or None,
                    "doi": doi_s2,
                    "arxiv_id": ax_s2,
                    "oa_pdf_url": (d_s2.get("openAccessPdf") or {}).get("url") or (f"https://arxiv.org/pdf/{ax_s2}.pdf" if ax_s2 else None),
                    "abstract": d_s2.get("abstract"),
                    "canonical_id": (
                        f"doi:{str(doi_s2).lower()}"
                        if doi_s2
                        else (f"arxiv:{str(ax_s2).lower()}" if ax_s2 else f"s2:{s2_m.group(1).lower()}")
                    ),
                }
        except (httpx.HTTPError, ValueError):
            pass
    or_m = re.search(r"(?:openreview:|openreview\.net/(?:forum|pdf)\?id=)([A-Za-z0-9_\-]+)", s, flags=re.IGNORECASE)
    if or_m:
        fid = or_m.group(1)
        try:
            r_or = client.get("https://api2.openreview.net/notes", params={"id": fid})
            if r_or.status_code == 200 and (r_or.json().get("notes") or []):
                cnt = r_or.json()["notes"][0].get("content") or {}
                ntitle = ((cnt.get("title") or {}).get("value") if isinstance(cnt.get("title"), dict) else cnt.get("title")) or s
                nabs = (cnt.get("abstract") or {}).get("value") if isinstance(cnt.get("abstract"), dict) else cnt.get("abstract")
                return {
                    "title": str(ntitle).strip(),
                    "oa_pdf_url": f"https://openreview.net/pdf?id={fid}",
                    "abstract": nabs,
                    "canonical_id": f"openreview:{fid}",
                }
        except (httpx.HTTPError, ValueError):
            pass
    return None


def resolve_lightweight_item(
    client: httpx.Client, spec: str | dict[str, Any], api_key: str = ""
) -> dict[str, Any]:
    """Resolves a local `.pdf`/`.tex`/`.tar.gz` path, arXiv ID/URL, DOI, OpenAlex ID, or title."""
    if isinstance(spec, dict):
        return spec
    s = spec.strip()
    local_p = pathlib.Path(s).expanduser()
    low_name = local_p.name.lower()
    if local_p.is_file() and low_name.endswith((".pdf", ".tex", ".tar.gz", ".tgz", ".gz")):
        res_p = local_p.resolve()
        cid = _local_canonical_id(res_p)
        if low_name.endswith(".pdf"):
            return {"title": local_p.stem, "local_pdf": str(res_p), "canonical_id": cid}
        return {"title": local_p.stem, "local_tex_archive": str(res_p), "canonical_id": cid}
    if _looks_like_local_path_arg(s):
        raise FileNotFoundError(f"Local paper file does not exist: {local_p}")

    direct = _try_resolve_s2_or_openreview(client, s)
    if direct is not None:
        return direct

    extracted_ax = extract_arxiv_id(s)
    base_ax = re.sub(r"v\d+$", "", extracted_ax, flags=re.IGNORECASE) if extracted_ax else None
    doi_clean = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", s, flags=re.IGNORECASE)
    oa_m = re.match(r"^(?:oa:|openalex:|https?://openalex\.org/(?:works/)?)?(W\d+)$", s, flags=re.IGNORECASE)
    pm_m = re.match(r"^(?:pmid:)(\d+)$", s, flags=re.IGNORECASE)
    pmc_m = re.match(r"^(?:pmcid:)?(PMC\d+)$", s, flags=re.IGNORECASE)

    is_free_query = False
    params: dict[str, str] = {"api_key": api_key} if api_key else {}
    if oa_m:
        url = f"https://api.openalex.org/works/{oa_m.group(1).upper()}"
    elif base_ax:
        url = f"https://api.openalex.org/works/https://doi.org/10.48550/arXiv.{base_ax}"
    elif doi_clean.startswith("10."):
        url = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi_clean, safe='/')}"
    elif pm_m:
        url = "https://api.openalex.org/works"
        params = {**params, "filter": f"pmid:{pm_m.group(1)}", "per-page": "1"}
    elif pmc_m:
        url = "https://api.openalex.org/works"
        params = {**params, "filter": f"pmcid:{pmc_m.group(1).lower()}", "per-page": "1"}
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
            "canonical_id": f"arxiv:{extracted_ax.lower()}",
        }
    digest = hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]
    return {"title": s, "canonical_id": f"local:{slugify(s)}_{digest}"}


def _write_abstract_or_metadata_fallback(meta: dict[str, Any], folder: pathlib.Path) -> dict[str, Any]:
    """Writes `abstract_only.txt` or `metadata_only.txt` when full text is unavailable."""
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
    return {
        "provenance_tier": tier_name,
        "primary_text_path": str(abs_path),
        "tables_path": None,
        "char_count": len(abs_txt),
    }


def _assert_safe_slot_dir(slot_dir: pathlib.Path, out_root: pathlib.Path) -> None:
    """Ensures `slot_dir` and its children contain zero symlinks and stay inside `out_root`."""
    if out_root.is_symlink() or slot_dir.is_symlink():
        raise ValueError(f"Refusing to operate on symlinked corpus slot: {slot_dir}")
    resolved_root = out_root.resolve()
    if slot_dir.exists():
        resolved_slot = slot_dir.resolve()
        if not resolved_slot.is_relative_to(resolved_root):
            raise ValueError(f"Corpus slot escapes output root: {slot_dir}")
        for child in slot_dir.rglob("*"):
            if child.is_symlink():
                raise ValueError(f"Refusing to overwrite corpus slot containing symlink: {child}")


def _populate_staged_slot(
    client: httpx.Client, meta: dict[str, Any], stage_dir: pathlib.Path
) -> dict[str, Any]:
    """Extracts local/remote TeX, PDF, or abstract fallback into an isolated `stage_dir`."""
    local_tex_s = str(meta.get("local_tex_archive") or "").strip()
    if local_tex_s:
        lt = pathlib.Path(local_tex_s).expanduser()
        if lt.is_file() and lt.stat().st_size <= MAX_ARCHIVE_TOTAL_BYTES:
            res = _flatten_tex_archive_bytes(lt.read_bytes(), stage_dir)
            if res is not None:
                return res
    local_pdf_s = str(meta.get("local_pdf") or "").strip()
    if local_pdf_s:
        lp = pathlib.Path(local_pdf_s).expanduser()
        if lp.is_file() and lp.suffix.lower() == ".pdf":
            res = extract_pdf_bytes_to_text(lp.read_bytes(), stage_dir)
            if res is not None:
                return res
    if meta.get("arxiv_id"):
        time.sleep(1.0)
        res = unpack_arxiv_source(client, str(meta["arxiv_id"]), stage_dir)
        if res is not None:
            return res
    oa_url = str(meta.get("oa_pdf_url") or "").strip()
    if oa_url and _is_safe_public_http_url(oa_url):
        time.sleep(0.5)
        pdf_bytes = _download_bounded_bytes(client, oa_url, MAX_PDF_DOWNLOAD_BYTES)
        if pdf_bytes and pdf_bytes[:5].startswith(b"%PDF-"):
            (stage_dir / "paper.pdf").write_bytes(pdf_bytes)
            res = extract_pdf_bytes_to_text(pdf_bytes, stage_dir)
            if res is not None:
                return res
    return _write_abstract_or_metadata_fallback(meta, stage_dir)


def _rebase_extraction_paths(
    info: dict[str, Any], stage_dir: pathlib.Path, final_dir: pathlib.Path
) -> dict[str, Any]:
    """Rewrites staged file paths in `info` to their final committed `final_dir` locations."""
    rebased = dict(info)
    for pkey in ("primary_text_path", "tables_path"):
        pval = rebased.get(pkey)
        if isinstance(pval, str) and pval:
            rel = pathlib.Path(pval).relative_to(stage_dir)
            rebased[pkey] = str(final_dir / rel)
    return rebased


def _unpack_one_candidate(
    client: httpx.Client,
    item: str | dict[str, Any],
    idx: int,
    total: int,
    papers_root: pathlib.Path,
    api_key: str = "",
) -> dict[str, Any]:
    """Resolves and atomically unpacks one paper into `<papers_root>/<idx>_<slug>/`."""
    meta = resolve_lightweight_item(client, item, api_key=api_key)
    cid = str(meta.get("canonical_id") or f"local:paper_{idx}")
    final_dir = papers_root / f"{idx:02d}_{slugify(cid)}"
    _assert_safe_slot_dir(final_dir, papers_root)

    stage_dir = papers_root / f".stage_{idx:02d}_{os.getpid()}"
    shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)
    try:
        raw_info = _populate_staged_slot(client, meta, stage_dir)
        extraction_info = _rebase_extraction_paths(raw_info, stage_dir, final_dir)
        entry = {
            "index": idx,
            "canonical_id": cid,
            "title": meta.get("title"),
            "authors": meta.get("authors", []),
            "year": meta.get("year"),
            "venue": meta.get("venue"),
            "doi": meta.get("doi"),
            "arxiv_id": meta.get("arxiv_id"),
            "folder": str(final_dir),
            **extraction_info,
        }
        (stage_dir / "metadata.json").write_text(
            json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        if final_dir.exists():
            shutil.rmtree(final_dir)
        stage_dir.rename(final_dir)
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    logger.info(
        "[%d/%d] %s -> %s (%d chars)",
        idx,
        total,
        str(meta.get("title", cid))[:55],
        entry["provenance_tier"],
        entry["char_count"],
    )
    return entry


def _load_candidates_from_cli(args: argparse.Namespace) -> list[str | dict[str, Any]]:
    """Loads and validates candidate paper specs from `--papers` and `--from-json`."""
    if args.max_papers < 1:
        raise ValueError(f"--max-papers must be >= 1, got {args.max_papers}")
    candidates: list[str | dict[str, Any]] = list(args.papers)
    if args.from_json:
        src_json = pathlib.Path(args.from_json).expanduser()
        if not src_json.is_file():
            raise FileNotFoundError(f"Input JSON not found: {src_json}")
        jdata = json.loads(src_json.read_text(encoding="utf-8"))
        if not isinstance(jdata, dict):
            raise ValueError(f"Expected JSON object in {src_json}, got {type(jdata).__name__}")
        if "nodes" in jdata:
            if not isinstance(jdata["nodes"], list) or any(not isinstance(n, dict) for n in jdata["nodes"]):
                raise ValueError(f"'nodes' in {src_json} must be a list of JSON objects")
            allowed = set(args.roles)
            candidates.extend([n for n in jdata["nodes"] if n.get("role") in allowed])
        elif "results" in jdata:
            if not isinstance(jdata["results"], list) or any(not isinstance(r, dict) for r in jdata["results"]):
                raise ValueError(f"'results' in {src_json} must be a list of JSON objects")
            candidates.extend([r["resolved"] for r in jdata["results"] if isinstance(r.get("resolved"), dict)])
    selected = candidates[: args.max_papers]
    if not selected:
        raise ValueError("Zero candidate papers resolved from --papers / --from-json.")
    return selected


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Unpack candidate papers into a local full-text/LaTeX corpus.")
    parser.add_argument("--papers", nargs="*", default=[], help="Paper IDs (arXiv, DOI, title) or local .pdf/.tex/.tar.gz paths")
    parser.add_argument("--from-json", help="Path to JSON from scholarly_graph.py (lineage or resolve)")
    parser.add_argument("--roles", nargs="*", default=["seed", "ancestor", "frontier", "semantic_sibling"], help="Roles to include when reading --from-json")
    parser.add_argument("--max-papers", type=int, default=25, help="Max papers to unpack (default: 25)")
    parser.add_argument("--out-dir", required=True, help="Output corpus directory")
    args = parser.parse_args(argv)

    try:
        candidates = _load_candidates_from_cli(args)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    raw_out = pathlib.Path(args.out_dir).expanduser()
    if raw_out.is_symlink():
        sys.stderr.write(f"Refusing symlinked output directory: {raw_out}\n")
        return 2
    out_root = raw_out.resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    _load_dotenv_if_present()
    oa_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    mailto = os.environ.get("OPENALEX_MAILTO", "").strip()
    ua = f"CrucisCorpusUnpacker/1.0.0 ({mailto})" if mailto else "CrucisCorpusUnpacker/1.0.0"
    manifest_items: list[dict[str, Any]] = []
    seen_cids: set[str] = set()
    try:
        with httpx.Client(timeout=40.0, follow_redirects=True, headers={"User-Agent": ua}) as client:
            for idx, item in enumerate(candidates, start=1):
                entry = _unpack_one_candidate(
                    client, item, idx, len(candidates), out_root, api_key=oa_key
                )
                norm_cid = str(entry["canonical_id"]).strip().lower()
                if norm_cid in seen_cids:
                    shutil.rmtree(pathlib.Path(entry["folder"]), ignore_errors=True)
                    raise ValueError(
                        f"Duplicate canonical_id resolved in corpus input: {entry['canonical_id']}"
                    )
                seen_cids.add(norm_cid)
                manifest_items.append(entry)
    except (FileNotFoundError, ValueError) as exc:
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
