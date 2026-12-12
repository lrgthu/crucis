#!/usr/bin/env python3
r"""Open-stack scholarly graph, citation stance/retraction audit, and .bib verifier.

Combines Semantic Scholar (Academic Graph + SPECTER2 Recommendations + Citation
Contexts/Intents), OpenAlex (Works Graph + Retraction flags + OA locations),
Crossref (Retraction Watch `update-to` notices + publisher metadata), and arXiv
(API + direct `.tar.gz` LaTeX `\cite{}` sentence extraction) with local SQLite
HTTP caching and automatic multi-provider fallback.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "httpx>=0.27.0",
#   "python-dotenv>=1.0.0",
# ]
# ///

from __future__ import annotations

import argparse
import contextlib
import datetime
import difflib
import gzip
import hashlib
import html
import io
import itertools
import json
import logging
import math
import os
import pathlib
import re
import sqlite3
import sys
import tarfile
import tempfile
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from typing import Self

import dotenv
import httpx

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("scholarly_graph")

CACHE_DIR = pathlib.Path.home() / ".cache" / "research-literature"
CACHE_DB_PATH = CACHE_DIR / "http_cache.sqlite3"
ARXIV_SRC_CACHE = CACHE_DIR / "arxiv_src"
DEFAULT_TTL_SECS = 7 * 24 * 3600
MAX_TAR_TOTAL_BYTES = 150 * 1024 * 1024
MAX_TAR_MEMBER_BYTES = 32 * 1024 * 1024


def _load_env_files() -> None:
    """Loads `~/.env` silently without reading untrusted working-directory `.env` files."""
    dotenv.load_dotenv(pathlib.Path.home() / ".env")

S2_GRAPH_BASE = "https://api.semanticscholar.org/graph/v1"
S2_REC_BASE = "https://api.semanticscholar.org/recommendations/v1"
OPENALEX_BASE = "https://api.openalex.org"
CROSSREF_BASE = "https://api.crossref.org"
ARXIV_API_URL = "https://export.arxiv.org/api/query"

S2_PAPER_FIELDS = (
    "paperId,externalIds,url,title,abstract,venue,publicationVenue,year,"
    "citationCount,influentialCitationCount,isOpenAccess,openAccessPdf,"
    "fieldsOfStudy,authors,tldr,publicationTypes"
)

PREPRINT_VENUES = frozenset({
    "arxiv",
    "arxiv.org",
    "corr",
    "biorxiv",
    "medrxiv",
    "chemrxiv",
    "ssrn",
    "research square",
    "preprints",
    "hal",
    "zenodo",
    "figshare",
    "osf",
    "osf preprints",
    "techrxiv",
    "psyarxiv",
    "socarxiv",
    "eartharxiv",
})

CONTRAST_PATTERNS = (
    r"\bhowever\b",
    r"\bunlike\b",
    r"\bcontrary to\b",
    r"\bin contrast\b",
    r"\bfails? to\b",
    r"\blimitation",
    r"\bdrawback",
    r"\bsuffer[s]? from\b",
    r"\bunderperform",
    r"\boutperform(?:ed|s|ing)?\s+(?:their|prior|previous|existing|baseline|original|\\cite)",
    r"\bdegrad",
    r"\binstabilit",
    r"\bcannot\b",
    r"\boverfit",
    r"\bcall[s]?\s+into\s+question\b|\bquestion(?:ed|s|ing)\s+(?:whether|the\s+validity)\b",
    r"\brefut",
    r"\bdisagrees?\b",
    r"\bbreak[s]? down\b",
    r"\bexpensive\b",
    r"\bbottleneck\b",
)
ADOPTION_PATTERNS = (
    r"\bfollowing\b",
    r"\bwe adopt\b",
    r"\bwe use\b",
    r"\bbuild[s]? (?:upon|on)\b",
    r"\bbased on\b",
    r"\bextend[s]?\b",
    r"\binspired by\b",
    r"\badapted from\b",
    r"\busing the .* of\b",
)
SUPPORT_PATTERNS = (
    r"\bconsistent with\b",
    r"\bconfirm[s]?\b",
    r"\bcorroborat",
    r"\bin agreement with\b",
    r"\bdemonstrated by\b",
    r"\bas shown in\b",
    r"\bvalidat",
    r"\bsupport[s]?\b",
)


class CachedHttpClient:
    """Polite HTTP client with SQLite response caching and backoff."""

    def __init__(self, use_cache: bool = True, ttl_secs: int = DEFAULT_TTL_SECS) -> None:
        _load_env_files()
        self.use_cache = use_cache
        self.ttl_secs = ttl_secs
        if use_cache:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(str(CACHE_DB_PATH), timeout=10.0)
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA busy_timeout=5000")
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS http_cache (
                    cache_key TEXT PRIMARY KEY,
                    status_code INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                )
                """
            )
            self.conn.commit()
        else:
            self.conn = sqlite3.connect(":memory:")
        self._last_req_ts: dict[str, float] = defaultdict(float)
        self.s2_throttled = False

        mailto = os.environ.get("CROSSREF_MAILTO") or os.environ.get("USER_EMAIL") or ""
        ua = "CrucisScholarlyGraph/1.0.1 (Antigravity"
        if mailto:
            ua += f"; mailto:{mailto}"
        ua += ")"
        self.client = httpx.Client(
            timeout=30.0,
            follow_redirects=False,
            headers={"User-Agent": ua},
        )

    def close(self) -> None:
        """Closes underlying HTTP client and SQLite cache connection."""
        self.client.close()
        self.conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _make_key(self, method: str, url: str, params: dict[str, Any] | None, json_body: Any) -> str:
        raw = json.dumps(
            {
                "m": method.upper(),
                "u": url,
                "p": params or {},
                "b": json_body,
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _pace(self, host: str, min_interval: float) -> None:
        elapsed = time.time() - self._last_req_ts[host]
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._last_req_ts[host] = time.time()

    def _read_cached(self, cache_key: str) -> tuple[bool, dict[str, Any] | list[Any] | None]:
        """Looks up a fresh JSON response from SQLite cache."""
        if not self.use_cache:
            return False, None
        row = self.conn.execute(
            "SELECT status_code, body, fetched_at FROM http_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if not row or (time.time() - row[2]) >= self.ttl_secs:
            return False, None
        if row[0] == 404:
            return True, None
        try:
            return True, json.loads(row[1])
        except ValueError:
            return False, None

    def _prepare_host_auth(
        self, host: str, params: dict[str, Any] | None, headers: dict[str, str] | None, min_interval: float
    ) -> tuple[dict[str, Any] | None, dict[str, str], float]:
        """Applies optional S2 / OpenAlex API keys and polite pacing intervals."""
        req_headers = dict(headers or {})
        out_params = dict(params) if params is not None else None
        if host == "api.semanticscholar.org":
            s2_key = os.environ.get("S2_API_KEY") or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
            if s2_key:
                req_headers["x-api-key"] = s2_key
                min_interval = max(min_interval, 0.35)
            else:
                min_interval = max(min_interval, 0.95)
        elif host == "api.openalex.org":
            oa_key = os.environ.get("OPENALEX_API_KEY")
            if oa_key:
                out_params = dict(out_params or {})
                out_params["api_key"] = oa_key
        return out_params, req_headers, min_interval

    def request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        min_interval: float = 0.2,
        max_retries: int = 3,
    ) -> dict[str, Any] | list[Any] | None:
        """Executes a paced HTTP JSON request with SQLite caching and safe JSON validation."""
        cache_key = self._make_key(method, url, params, json_body)
        hit, cached_val = self._read_cached(cache_key)
        if hit:
            return cached_val

        host = urllib.parse.urlparse(url).netloc
        if host == "api.semanticscholar.org" and self.s2_throttled:
            return None
        params, req_headers, min_interval = self._prepare_host_auth(host, params, headers, min_interval)

        for attempt in range(max_retries):
            self._pace(host, min_interval)
            try:
                resp = self.client.request(method, url, params=params, json=json_body, headers=req_headers)
            except httpx.HTTPError as exc:
                logger.warning("HTTP transport error on %s (attempt %d): %s", host, attempt + 1, exc)
                time.sleep(1.5 * (attempt + 1))
                continue

            if resp.status_code == 200:
                try:
                    parsed = resp.json()
                except ValueError:
                    logger.warning("Non-JSON HTTP 200 response from %s; skipping cache.", host)
                    return None
                if self.use_cache:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?, ?)",
                        (cache_key, 200, resp.text, time.time()),
                    )
                    self.conn.commit()
                return parsed

            if resp.status_code == 404:
                if self.use_cache:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO http_cache VALUES (?, ?, ?, ?)",
                        (cache_key, 404, "{}", time.time()),
                    )
                    self.conn.commit()
                return None

            if resp.status_code in (429, 500, 502, 503, 504):
                try:
                    retry_after = float(resp.headers.get("Retry-After", 2.0 * (attempt + 1)))
                except ValueError:
                    retry_after = 2.0 * (attempt + 1)
                if host == "api.semanticscholar.org" and resp.status_code == 429 and attempt >= 1:
                    logger.warning("Semantic Scholar returned 429; activating OpenAlex + Crossref fallback.")
                    self.s2_throttled = True
                    return None
                time.sleep(min(retry_after, 6.0))
                continue

            logger.debug("Non-200 status %d from %s: %s", resp.status_code, url, resp.text[:200])
            return None
        return None

    def request_bytes(
        self, url: str, min_interval: float = 1.0, max_bytes: int = 150 * 1024 * 1024
    ) -> bytes | None:
        """Streams raw binary content with per-host polite pacing and strict byte caps."""
        host = urllib.parse.urlparse(url).netloc
        self._pace(host, min_interval)
        try:
            with self.client.stream("GET", url) as resp:
                if resp.status_code != 200:
                    return None
                cl_hdr = resp.headers.get("Content-Length")
                if cl_hdr and cl_hdr.isdigit() and int(cl_hdr) > max_bytes:
                    logger.warning("Content-Length %s exceeds %d B cap for %s", cl_hdr, max_bytes, url)
                    return None
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > max_bytes:
                        logger.warning("Download exceeded %d B cap for %s", max_bytes, url)
                        return None
                    chunks.append(chunk)
                return b"".join(chunks)
        except httpx.HTTPError as exc:
            logger.warning("Download failed from %s: %s", url, exc)
        return None


# ---------------------------------------------------------------------------
# Identifier Normalization & Record Merging
# ---------------------------------------------------------------------------

ARXIV_RE = re.compile(
    r"^(?:arxiv:)?(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z\-]+)?/\d{7})(?:v\d+)?$",
    re.IGNORECASE,
)
DOI_RE = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi:)?(10\.\d{4,9}/[-._;,()/:<>A-Z0-9]+)$",
    re.IGNORECASE,
)
OPENALEX_RE = re.compile(r"^(?:oa:|openalex:|https?://openalex\.org/(?:works/)?)?(W\d+)$", re.IGNORECASE)
OPENREVIEW_RE = re.compile(r"openreview\.net/(?:forum|pdf)\?id=([A-Za-z0-9_\-]+)", re.IGNORECASE)
PMCID_RE = re.compile(r"^(?:pmcid:)?(PMC\d+)$", re.IGNORECASE)
CITE_HEAD_RE = re.compile(
    r"\\("
    r"citeauthor|Citeauthor|citeyearpar|Citeyearpar|citeyear|Citeyear|"
    r"citealp|Citealp|citealt|Citealt|citet|Citet|citep|Citep|"
    r"autocites|Autocites|autocite|Autocite|parencites|Parencites|parencite|Parencite|"
    r"textcites|Textcites|textcite|Textcite|footcitetexts|footcitetext|footcites|footcite|"
    r"smartcites|smartcite|supercites|supercite|nocite|cites|Cites|cite|Cite"
    r")\*?"
)
_MULTICITE_CMDS = frozenset({
    "cites", "parencites", "textcites", "autocites",
    "footcites", "footcitetexts", "smartcites", "supercites",
})
_CITE_ARG_STEP_RE = re.compile(r"\s*(?:\[[^\]]*\]\s*)*\{([^}]*)\}")
_TEX_INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
_URL_SPAN_RE = re.compile(r"\\(?:url|href)\{[^{}]*\}")
_PREPRINT_VENUE_WORD_RE = re.compile(
    r"\b(?:arxiv(?:\.org)?|corr|biorxiv|medrxiv|chemrxiv|ssrn|research\s+square|preprints?|hal|"
    r"zenodo|figshare|osf(?:\s+preprints)?|techrxiv|psyarxiv|socarxiv|eartharxiv)\b",
    flags=re.IGNORECASE,
)


def _extract_cite_keys_from_tex(tex: str) -> list[str]:
    """Extracts citation keys across single-list (`\\cite{a}`) and multi-list (`\\cites{a}{b}`) calls."""
    keys: list[str] = []
    for mh in CITE_HEAD_RE.finditer(tex):
        is_multi = mh.group(1).lower() in _MULTICITE_CMDS
        pos = mh.end()
        groups_read = 0
        while pos < len(tex) and (is_multi or groups_read == 0):
            ma = _CITE_ARG_STEP_RE.match(tex, pos)
            if not ma:
                break
            for raw_k in ma.group(1).split(","):
                k = raw_k.strip()
                if k and k != "*":
                    keys.append(k)
            pos = ma.end()
            groups_read += 1
    return keys


def _strip_tex_line_comments(tex: str) -> str:
    """Strips unescaped LaTeX `%` comments while preserving `%` inside `\\url`/`\\href`."""
    lines: list[str] = []
    for raw in tex.splitlines():
        stash: list[str] = []

        def _mask(match: re.Match[str], bucket: list[str] = stash) -> str:
            bucket.append(match.group(0))
            return f"@@U{len(bucket) - 1}@@"

        masked = _URL_SPAN_RE.sub(_mask, raw)
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@U{idx}@@", orig)
        lines.append(stripped)
    return "\n".join(lines)


def classify_identifier(raw: str) -> tuple[str, str]:
    """Classifies a paper query string into `(kind, normalized_id)`."""
    s = raw.strip()
    m_or = OPENREVIEW_RE.search(s)
    if m_or:
        return ("openreview", m_or.group(1))
    if s.lower().startswith("openreview:"):
        return ("openreview", s.split(":", 1)[1].strip())
    m_arxiv = ARXIV_RE.match(s)
    if m_arxiv:
        return ("arxiv", m_arxiv.group(1))
    if "arxiv.org/" in s.lower():
        path = urllib.parse.urlparse(s).path.rstrip("/")
        tail = re.sub(r"^/(?:abs|pdf|html|e-print)/", "", path).replace(".pdf", "")
        m2 = ARXIV_RE.match(tail)
        if m2:
            return ("arxiv", m2.group(1))
    m_doi = DOI_RE.match(s)
    if m_doi:
        doi = m_doi.group(1)
        if doi.lower().startswith("10.48550/arxiv."):
            return ("arxiv", re.sub(r"^10\.48550/arxiv\.", "", doi, flags=re.IGNORECASE))
        return ("doi", doi)
    m_oa = OPENALEX_RE.match(s)
    if m_oa:
        return ("openalex", m_oa.group(1).upper())
    if s.lower().startswith("s2:") and re.fullmatch(r"[0-9a-f]{40}", s[3:].strip().lower()):
        return ("s2", s[3:].strip().lower())
    if re.fullmatch(r"[0-9a-f]{40}", s.lower()):
        return ("s2", s.lower())
    if s.upper().startswith("PMID:"):
        return ("pmid", s.split(":", 1)[1].strip())
    m_pmc = PMCID_RE.match(s)
    if m_pmc:
        return ("pmcid", m_pmc.group(1).upper())
    return ("query", s)


def is_preprint_venue(venue: str | None) -> bool:
    """Returns True when `venue` is empty, unreviewed, withdrawn, or a preprint server."""
    if not venue:
        return True
    v = venue.strip().lower()
    if not v:
        return True
    if any(
        k in v
        for k in (
            "submitted to",
            "conference submission",
            "anonymous submission",
            "withdrawn",
            "rejected",
            "under review",
            "desk reject",
        )
    ):
        return True
    return bool(_PREPRINT_VENUE_WORD_RE.search(v))


def _fold_diacritics_to_ascii(text: str) -> str:
    """Decomposes UTF-8 accented characters (`Müller`, `Schrödinger`, `ß`, `ø`, `ł`) to base ASCII."""
    mapped = (
        text.replace("ß", "ss")
        .replace("ø", "o")
        .replace("Ø", "O")
        .replace("ł", "l")
        .replace("Ł", "L")
        .replace("æ", "ae")
        .replace("Æ", "AE")
        .replace("œ", "oe")
        .replace("Œ", "OE")
    )
    decomposed = unicodedata.normalize("NFKD", mapped)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def clean_latex_text(text: str) -> str:
    """Strips BibTeX/LaTeX formatting macros, diacritics, and braces for accurate matching."""
    s = text or ""
    s = re.sub(
        r"\$?\\(alpha|beta|gamma|delta|epsilon|zeta|eta|theta|kappa|lambda|mu|nu|xi|pi|rho|sigma|tau|phi|chi|psi|omega)\b\$?",
        r"\1",
        s,
        flags=re.IGNORECASE,
    )
    for pat, repl in (
        (r"\\ss\b", "ss"),
        (r"\\[oO]\b", "o"),
        (r"\\[lL]\b", "l"),
        (r"\\ae\b", "ae"),
        (r"\\oe\b", "oe"),
        (r"\\aa\b", "a"),
    ):
        s = re.sub(pat, repl, s)
    s = re.sub(r"\\[\"'`^~=.]\s*\{?\s*([a-zA-Z])\s*\}?", r"\1", s)
    s = re.sub(r"\\[uvHckbd]\s*\{\s*([a-zA-Z])\s*\}", r"\1", s)
    s = re.sub(r"\\(?:textbf|textit|emph|textrm|textsc|mathbf|mathrm|mathcal)\{([^{}]*)\}", r"\1", s)
    s = s.replace("{", "").replace("}", "").replace("$", "")
    return re.sub(r"\s+", " ", s).strip()


def _clean_provider_text(raw: str | None) -> str:
    """Strips inline HTML/XML markup (`<sub>`, `<i>`) and unescapes entities from API strings."""
    if not raw:
        return ""
    unesc = html.unescape(re.sub(r"<[^>]+>", "", str(raw)))
    return re.sub(r"\s+", " ", unesc).strip()


def normalize_title(title: str) -> str:
    """Normalizes Latin and Unicode/CJK titles into whitespace-separated tokens."""
    cleaned = clean_latex_text(_clean_provider_text(title))
    greek_map = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "λ": "lambda", "μ": "mu", "σ": "sigma"}
    for uni, name in greek_map.items():
        cleaned = cleaned.replace(uni, name)
    folded = _fold_diacritics_to_ascii(cleaned)
    cjk_spaced = re.sub(r"([\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af])", r" \1 ", folded)
    norm = re.sub(r"[^\w]+", " ", cjk_spaced.lower(), flags=re.UNICODE).replace("_", " ")
    return re.sub(r"\s+", " ", norm).strip()


def extract_author_surnames(authors_raw: str | list[str]) -> set[str]:
    """Extracts normalized lowercase author surnames from BibTeX or UTF-8/Unicode lists."""
    if isinstance(authors_raw, str):
        parts = [p.strip() for p in re.split(r"\band\b", clean_latex_text(authors_raw)) if p.strip()]
    else:
        parts = [clean_latex_text(p) for p in authors_raw if p and str(p).strip()]
    surnames: set[str] = set()
    for p in parts:
        folded_p = _fold_diacritics_to_ascii(p)
        if re.fullmatch(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af\s,]+", folded_p):
            # Keep the family name first even when a provider inserts a space.
            sur = re.split(r"[,\s]+", folded_p.strip())[0]
            if sur == folded_p.strip():
                sur = sur[:1]
        elif "," in folded_p:
            sur = folded_p.split(",", 1)[0].strip()
        else:
            toks = folded_p.split()
            sur = toks[-1] if toks else ""
        norm = re.sub(r"[^\w]", "", sur.lower(), flags=re.UNICODE).replace("_", "")
        has_cjk = bool(re.search(r"[\u4e00-\u9fff]", norm))
        if (len(norm) >= 2 or has_cjk) and norm not in {"others", "etal"}:
            surnames.add(norm)
    return surnames


_CJK_CHAR = re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")


def _title_features(words: list[str]) -> Counter[str]:
    """Retains word unigrams and adjacent CJK character pairs, including multiplicity."""
    pairs = [a + b for a, b in itertools.pairwise(words) if _CJK_CHAR.fullmatch(a) and _CJK_CHAR.fullmatch(b)]
    # Weight each ordered pair twice so opposite directions sharing the same
    # individual characters have less than half overlap.
    return Counter(words + pairs + pairs)


def title_similarity(t1: str, t2: str) -> float:
    """Compares ordinary title words and order-sensitive CJK title fragments."""
    left, right = normalize_title(t1).split(), normalize_title(t2).split()
    if not left or not right:
        return 0.0
    if any(_CJK_CHAR.search(w) for w in left + right):
        if max(len(left), len(right)) <= 2:
            return difflib.SequenceMatcher(None, left, right, autojunk=False).ratio()
        a, b = _title_features(left), _title_features(right)
        return sum((a & b).values()) / sum((a | b).values())
    return len(set(left) & set(right)) / len(set(left) | set(right))


def canonical_key(paper: dict[str, Any]) -> str:
    """Computes a stable, non-empty canonical identifier key for a paper metadata record."""
    if paper.get("doi") and not str(paper["doi"]).lower().startswith("10.48550/arxiv."):
        return f"doi:{paper['doi'].lower()}"
    if paper.get("arxiv_id"):
        return f"arxiv:{paper['arxiv_id'].lower()}"
    if paper.get("openalex_id"):
        return f"oa:{paper['openalex_id'].upper()}"
    if paper.get("s2_id"):
        return f"s2:{paper['s2_id']}"
    norm_t = normalize_title(paper.get("title", ""))[:80]
    if norm_t:
        return f"title:{norm_t}"
    raw_sig = json.dumps(paper, sort_keys=True, ensure_ascii=False, default=str)
    return f"anon:{hashlib.sha256(raw_sig.encode('utf-8')).hexdigest()[:12]}"


def from_s2_paper(data: dict[str, Any]) -> dict[str, Any]:
    """Converts a Semantic Scholar Graph API paper object into canonical schema."""
    ext = data.get("externalIds") or {}
    doi = ext.get("DOI")
    arxiv_id = ext.get("ArXiv")
    pub_venue = (data.get("publicationVenue") or {}).get("name") or data.get("venue") or ""
    oa_pdf = (data.get("openAccessPdf") or {}).get("url")
    if not oa_pdf and arxiv_id:
        oa_pdf = f"https://arxiv.org/pdf/{arxiv_id}.pdf"
    tldr = (data.get("tldr") or {}).get("text")
    authors = [a.get("name", "") for a in (data.get("authors") or []) if a.get("name")]
    return {
        "title": (data.get("title") or "").strip(),
        "authors": authors,
        "year": data.get("year"),
        "venue": pub_venue,
        "is_published_venue": not is_preprint_venue(pub_venue),
        "doi": doi,
        "arxiv_id": arxiv_id,
        "s2_id": data.get("paperId"),
        "openalex_id": None,
        "pmid": ext.get("PubMed"),
        "pmcid": ext.get("PubMedCentral"),
        "citation_count": int(data["citationCount"]) if data.get("citationCount") is not None else None,
        "influential_citation_count": data.get("influentialCitationCount") or 0,
        "is_retracted": False,
        "tldr": tldr,
        "abstract": data.get("abstract"),
        "oa_pdf_url": oa_pdf,
        "url": data.get("url") or (f"https://doi.org/{doi}" if doi else (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else None)),
    }


def reconstruct_openalex_abstract(inv_idx: dict[str, list[int]] | None) -> str | None:
    if not inv_idx:
        return None
    pos_map: dict[int, str] = {}
    for word, positions in inv_idx.items():
        for p in positions:
            pos_map[p] = word
    if not pos_map:
        return None
    return " ".join(pos_map[i] for i in sorted(pos_map))


def _extract_openalex_venue_and_arxiv(
    work: Mapping[str, Any], initial_arxiv: str | None
) -> tuple[str, str | None, bool]:
    """Resolves `(best_venue, arxiv_id, is_published_venue)` across OpenAlex locations."""
    work_type = str(work.get("type") or work.get("type_crossref") or "").lower()
    is_preprint_work_type = work_type in {"preprint", "submitted-content", "posted-content"}
    arxiv_id = initial_arxiv
    best_venue = ""
    published_loc_found = False
    for loc in [work.get("primary_location")] + list(work.get("locations") or []):
        if not loc:
            continue
        src = loc.get("source") or {}
        src_type = str(src.get("type") or "").lower()
        disp = (src.get("display_name") or "").strip()
        landing = loc.get("landing_page_url") or ""
        if "arxiv.org/abs/" in landing and not arxiv_id:
            cand = re.sub(r"v\d+$", "", landing.split("arxiv.org/abs/")[-1].strip("/"), flags=re.IGNORECASE)
            if ARXIV_RE.match(cand):
                arxiv_id = cand
        if disp and src_type != "repository" and not is_preprint_venue(disp) and not published_loc_found:
            best_venue = disp
            published_loc_found = True
    if not best_venue:
        best_venue = ((work.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    is_pub = bool(published_loc_found and not (is_preprint_work_type and not published_loc_found))
    return best_venue, arxiv_id, is_pub


def from_openalex_work(work: dict[str, Any]) -> dict[str, Any]:
    """Converts an OpenAlex Work object into canonical schema."""
    oa_id = (work.get("id") or "").split("/")[-1] or None
    raw_doi = work.get("doi") or ""
    doi = raw_doi.replace("https://doi.org/", "").strip() or None
    arxiv_id = None
    if doi and doi.lower().startswith("10.48550/arxiv."):
        arxiv_id = re.sub(r"^10\.48550/arxiv\.", "", doi, flags=re.IGNORECASE)
        doi = None

    best_venue, arxiv_id, is_pub_oa = _extract_openalex_venue_and_arxiv(work, arxiv_id)

    ids = work.get("ids") or {}
    pmid_url = ids.get("pmid") or ""
    pmid = pmid_url.split("/")[-1] if pmid_url else None

    authors = [
        ((a.get("author") or {}).get("display_name") or "").strip()
        for a in (work.get("authorships") or [])
        if (a.get("author") or {}).get("display_name")
    ]
    oa_url = (work.get("open_access") or {}).get("oa_url")
    if not oa_url and arxiv_id:
        oa_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

    return {
        "title": (work.get("title") or work.get("display_name") or "").strip(),
        "authors": authors,
        "year": work.get("publication_year"),
        "venue": best_venue or ("arXiv" if arxiv_id else ""),
        "is_published_venue": is_pub_oa,
        "doi": doi,
        "arxiv_id": arxiv_id,
        "s2_id": None,
        "openalex_id": oa_id,
        "pmid": pmid,
        "pmcid": str(ids.get("pmcid") or "").strip("/").split("/")[-1] or None,
        "citation_count": int(work["cited_by_count"]) if work.get("cited_by_count") is not None else None,
        "influential_citation_count": 0,
        "is_retracted": bool(work.get("is_retracted")),
        "openalex_retraction_checked": isinstance(work.get("is_retracted"), bool),
        "tldr": None,
        "abstract": reconstruct_openalex_abstract(work.get("abstract_inverted_index")),
        "oa_pdf_url": oa_url,
        "referenced_works": [(r or "").split("/")[-1] for r in (work.get("referenced_works") or []) if r],
        "related_works": [(r or "").split("/")[-1] for r in (work.get("related_works") or []) if r],
        "url": f"https://doi.org/{doi}" if doi else (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else work.get("id")),
    }


WILEY_BACKFILE_DOI_YEAR_RE = re.compile(r"\.((?:18|19|20)\d{2})\.tb\d+", flags=re.IGNORECASE)


def is_print_shell_doi(doi: str | None) -> bool:
    """Returns True for Curran Associates print-volume shell DOIs (10.52202/*) that split citation graphs."""
    return bool(doi and doi.strip().lower().startswith("10.52202/"))


_PREPRINT_DOI_PREFIXES = (
    "10.1101/", "10.48550/", "10.21203/", "10.26434/", "10.2139/ssrn", "10.5281/zenodo", "10.6084/m9.figshare", "10.17605/osf.io"
)
_KNOWN_BACKFILE_PUBLISHER_PREFIXES = (
    "10.1159/", "10.1111/", "10.1007/", "10.1016/", "10.1080/", "10.1177/", "10.1093/", "10.1017/", "10.1037/", "10.2307/"
)


def is_preprint_doi(doi: str | None) -> bool:
    """Returns True when `doi` belongs to a preprint/repository server (bioRxiv/arXiv/Zenodo/SSRN)."""
    return bool(doi and doi.strip().lower().startswith(_PREPRINT_DOI_PREFIXES))


def detect_backfile_true_year(
    input_year: int | None, resolved_year: int | None, doi: str | None
) -> int | None:
    """Detects digitized back-catalog year inflation on archival print publisher DOIs."""
    if not doi:
        return None
    doi_low = doi.strip().lower()
    m = WILEY_BACKFILE_DOI_YEAR_RE.search(doi_low)
    if m:
        doi_yr = int(m.group(1))
        if resolved_year and resolved_year >= doi_yr + 5:
            return doi_yr
    if resolved_year and (
        f".{resolved_year}." in doi_low
        or f"/{resolved_year}." in doi_low
        or f"-{str(resolved_year)[2:]}-" in doi_low
    ):
        return None
    if (
        doi_low.startswith(_KNOWN_BACKFILE_PUBLISHER_PREFIXES)
        and input_year
        and resolved_year
        and 1900 <= input_year < 2000
        and 1997 <= resolved_year <= 2016
        and 8 <= resolved_year - input_year <= 50
    ):
        return input_year
    return None


def _strong_ids(record: Mapping[str, Any]) -> dict[str, str]:
    """Normalizes same-namespace IDs while preserving case-sensitive forum identifiers."""
    identifiers = {}
    for key in ("doi", "arxiv_id", "pmid", "pmcid", "openalex_id", "s2_id", "openreview_id"):
        value = str(record.get(key) or "").strip()
        if not value:
            continue
        if key == "arxiv_id":
            value = _base_arxiv_token(value)
        elif key == "doi":
            value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", value, flags=re.IGNORECASE)
        if value:
            identifiers[key] = value if key == "openreview_id" else value.lower()
    return identifiers


def _records_represent_same_work(base: Mapping[str, Any], extra: Mapping[str, Any]) -> bool:
    """Requires shared identifiers or positive title evidence plus compatible metadata."""
    left, right = _strong_ids(base), _strong_ids(extra)
    shared = False
    for key in left.keys() & right.keys():
        a, b = left[key], right[key]
        if a == b:
            shared = True
        elif key == "doi" and any(is_preprint_doi(d) or is_print_shell_doi(d) for d in (a, b)):
            continue
        else:
            return False
    if not shared and title_similarity(str(base.get("title") or ""), str(extra.get("title") or "")) < 0.75:
        return False
    sur_a = extract_author_surnames(list(base.get("authors") or []))
    sur_b = extract_author_surnames(list(extra.get("authors") or []))
    if sur_a and sur_b and not (sur_a & sur_b):
        return False
    yr_a, yr_b = base.get("year"), extra.get("year")
    if isinstance(yr_a, int) and isinstance(yr_b, int) and abs(yr_a - yr_b) > 3:
        eff_doi = extra.get("doi") or base.get("doi")
        if detect_backfile_true_year(min(yr_a, yr_b), max(yr_a, yr_b), eff_doi) is None:
            return False
    return True


def merge_paper_records(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Merges complementary scholarly metadata while blocking cross-paper collisions."""
    if not _records_represent_same_work(base, extra):
        return dict(base)
    merged = dict(base)
    base_cit = merged.get("citation_count")
    extra_cit = extra.get("citation_count")
    skip_shell_doi = (
        is_print_shell_doi(extra.get("doi"))
        and bool(merged.get("arxiv_id") or merged.get("url"))
        and (base_cit or 0) >= 10
        and (extra_cit or 0) < 0.4 * (base_cit or 0)
    )
    upgrading_to_pub = bool(extra.get("is_published_venue") and not merged.get("is_published_venue"))
    for k in ("s2_id", "openalex_id", "doi", "arxiv_id", "pmid", "pmcid", "openreview_id", "tldr", "abstract", "oa_pdf_url", "url"):
        if k in ("doi", "url") and skip_shell_doi:
            continue
        if not merged.get(k) and extra.get(k):
            merged[k] = extra[k]
    if skip_shell_doi:
        merged["skipped_print_shell_doi"] = extra.get("doi")
    if extra.get("authors") and (
        not merged.get("authors") or len(extra["authors"]) > len(merged["authors"])
    ):
        merged["authors"] = extra["authors"]
    if upgrading_to_pub:
        merged["venue"] = extra["venue"]
        merged["is_published_venue"] = True
        if extra.get("year"):
            merged["year"] = extra["year"]
        if not skip_shell_doi and extra.get("doi") and not is_preprint_doi(extra.get("doi")):
            if is_preprint_doi(merged.get("doi")) and merged.get("doi") != extra["doi"]:
                merged["preprint_doi"] = merged["doi"]
            merged["doi"] = extra["doi"]
            merged["url"] = extra.get("url") or f"https://doi.org/{extra['doi']}"
    elif not merged.get("venue") and extra.get("venue"):
        merged["venue"] = extra["venue"]
    if not merged.get("year") and extra.get("year"):
        merged["year"] = extra["year"]
    if base_cit is None and extra_cit is None:
        merged["citation_count"] = None
    else:
        merged["citation_count"] = max(base_cit or 0, extra_cit or 0)
    merged["influential_citation_count"] = max(
        merged.get("influential_citation_count") or 0,
        extra.get("influential_citation_count") or 0,
    )
    merged["is_retracted"] = bool(merged.get("is_retracted") or extra.get("is_retracted"))
    if extra.get("openalex_retraction_checked"):
        merged["openalex_retraction_checked"] = True
    if merged.get("is_rejected_submission") or extra.get("is_rejected_submission"):
        merged["is_rejected_submission"] = True
    for list_key in ("referenced_works", "related_works"):
        if extra.get(list_key) and not merged.get(list_key):
            merged[list_key] = extra[list_key]
    return merged


# ---------------------------------------------------------------------------
# Multi-Provider Resolution & Crossref Integrity Checks
# ---------------------------------------------------------------------------

def fetch_arxiv_metadata(http: CachedHttpClient, arxiv_id: str) -> dict[str, Any] | None:
    """Queries the official arXiv Atom API for `arxiv_id` metadata."""
    raw = http.request_bytes(f"{ARXIV_API_URL}?id_list={urllib.parse.quote(arxiv_id)}", min_interval=1.0)
    if not raw:
        return None
    try:
        root = ET.fromstring(raw)
        ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
        entry = root.find("atom:entry", ns)
        if entry is None:
            return None
        title_el = entry.find("atom:title", ns)
        title = re.sub(r"\s+", " ", (title_el.text if title_el is not None and title_el.text else "")).strip()
        if not title or title.lower() == "error":
            return None
        summary_el = entry.find("atom:summary", ns)
        published_el = entry.find("atom:published", ns)
        year = int(published_el.text[:4]) if published_el is not None and published_el.text else None
        authors = [
            (a.find("atom:name", ns).text or "").strip()
            for a in entry.findall("atom:author", ns)
            if a.find("atom:name", ns) is not None
        ]
        doi_el = entry.find("arxiv:doi", ns)
        doi = doi_el.text.strip() if doi_el is not None and doi_el.text else None
        jref_el = entry.find("arxiv:journal_ref", ns)
        jref = jref_el.text.strip() if jref_el is not None and jref_el.text else ""
        return {
            "title": title,
            "authors": authors,
            "year": year,
            "venue": jref or "arXiv",
            "is_published_venue": bool(jref and not is_preprint_venue(jref)),
            "doi": doi,
            "arxiv_id": arxiv_id,
            "s2_id": None,
            "openalex_id": None,
            "pmid": None,
            "citation_count": None,
            "influential_citation_count": 0,
            "is_retracted": False,
            "tldr": None,
            "abstract": re.sub(r"\s+", " ", summary_el.text).strip() if summary_el is not None and summary_el.text else None,
            "oa_pdf_url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        }
    except ET.ParseError:
        return None


def check_crossref_integrity(http: CachedHttpClient, doi: str) -> dict[str, Any]:
    """Queries Crossref REST API (separating `updated-by` retractions from `update-to` notices)."""
    encoded = urllib.parse.quote(doi, safe="")
    res = http.request_json("GET", f"{CROSSREF_BASE}/works/{encoded}", min_interval=0.15)
    if not res or not isinstance(res, dict) or "message" not in res:
        return {
            "found": False,
            "updates": [],
            "update_to_targets": [],
            "is_retracted": False,
            "is_retraction_notice": False,
            "has_correction": False,
        }
    msg = res["message"]
    upd_info = _classify_crossref_updates(msg, doi.strip().lower())
    titles = msg.get("title") or []
    containers = msg.get("container-title") or []
    date_obj = msg.get("published-print") or msg.get("published-online") or msg.get("issued") or {}
    dparts = date_obj.get("date-parts") or []
    pub_date = dparts[0][0] if (dparts and isinstance(dparts[0], list) and dparts[0]) else None
    authors = [
        f"{a.get('given', '')} {a.get('family', '')}".strip()
        for a in (msg.get("author") or [])
        if a.get("family") or a.get("given")
    ]
    return {
        "found": True,
        "doi": msg.get("DOI") or doi,
        "title": _clean_provider_text(titles[0] if titles else ""),
        "authors": authors,
        "venue": _clean_provider_text(containers[0] if containers else ""),
        "year": pub_date,
        "type": msg.get("type"),
        "citation_count": msg.get("is-referenced-by-count") or 0,
        **upd_info,
    }


def _classify_crossref_updates(msg: Mapping[str, Any], queried_low: str) -> dict[str, Any]:
    """Separates `updated-by` retractions/corrections from `update-to` notice pointers."""
    updates: list[dict[str, Any]] = []
    update_to_targets: list[dict[str, Any]] = []
    is_retracted = False
    is_retraction_notice = False
    has_correction = False
    for u in msg.get("updated-by") or []:
        utype = (u.get("type") or "").lower()
        rec_u = {"direction": "updated-by", "type": utype, "label": u.get("label") or utype, "source": u.get("source") or "publisher", "doi": u.get("DOI")}
        if any(k in utype for k in ("retract", "withdrawal", "removed")):
            is_retracted = True
        elif any(k in utype for k in ("concern", "correction", "erratum", "corrigendum")):
            has_correction = True
        updates.append(rec_u)
    for u in msg.get("update-to") or []:
        utype = (u.get("type") or "").lower()
        target_doi = str(u.get("DOI") or "").strip()
        rec_u = {"direction": "update-to", "type": utype, "label": u.get("label") or utype, "source": u.get("source") or "publisher", "doi": target_doi or None}
        if any(k in utype for k in ("retract", "withdrawal", "removed")):
            if not target_doi or target_doi.lower() == queried_low:
                is_retracted = True
                updates.append(rec_u)
            else:
                is_retraction_notice = True
                update_to_targets.append(rec_u)
        else:
            update_to_targets.append(rec_u)
    return {
        "is_retracted": is_retracted,
        "is_retraction_notice": is_retraction_notice,
        "has_correction": has_correction,
        "updates": updates,
        "update_to_targets": update_to_targets,
    }


def _resolve_s2_initial(
    http: CachedHttpClient, kind: str, val: str
) -> dict[str, Any] | None:
    """Attempts primary resolution via Semantic Scholar ID or strict title search."""
    id_prefixes = {
        "arxiv": f"ARXIV:{val}",
        "doi": f"DOI:{val}",
        "s2": val,
        "pmid": f"PMID:{val}",
        "pmcid": f"PMCID:{val}",
        "openreview": f"URL:https://openreview.net/forum?id={val}",
    }
    s2_lookup_id = id_prefixes.get(kind)
    if s2_lookup_id:
        s2_data = http.request_json(
            "GET",
            f"{S2_GRAPH_BASE}/paper/{urllib.parse.quote(s2_lookup_id, safe=':')}",
            params={"fields": S2_PAPER_FIELDS},
        )
        if isinstance(s2_data, dict) and s2_data.get("paperId"):
            return from_s2_paper(s2_data)
        return None
    if kind == "query":
        s2_search = http.request_json(
            "GET",
            f"{S2_GRAPH_BASE}/paper/search",
            params={"query": val, "limit": 5, "fields": S2_PAPER_FIELDS},
        )
        if isinstance(s2_search, dict) and s2_search.get("data"):
            best = max(
                s2_search["data"],
                key=lambda item: (
                    title_similarity(val, item.get("title") or ""),
                    math.log1p(item.get("citationCount") or 0) * 0.05,
                ),
            )
            if title_similarity(val, best.get("title") or "") >= 0.65:
                return from_s2_paper(best)
    return None


def _resolve_openalex_enrichment(
    http: CachedHttpClient, kind: str, val: str, record: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Resolves or enriches `record` via OpenAlex works and published-version search."""
    oa_work: dict[str, Any] | None = None
    if kind == "openalex":
        oa_work = http.request_json("GET", f"{OPENALEX_BASE}/works/{val}")  # type: ignore[assignment]
    elif (record and record.get("doi")) or kind == "doi":
        doi_q = (record.get("doi") if record else None) or val
        oa_work = http.request_json(
            "GET",
            f"{OPENALEX_BASE}/works/https://doi.org/{urllib.parse.quote(doi_q, safe='/')}",
        )  # type: ignore[assignment]
    elif kind in {"pmid", "pmcid"} and oa_work is None:
        oa_filter = f"{kind}:{val.lower() if kind == 'pmcid' else val}"
        oa_pm = http.request_json("GET", f"{OPENALEX_BASE}/works", params={"filter": oa_filter, "per-page": 1})
        if isinstance(oa_pm, dict) and oa_pm.get("results"):
            oa_work = oa_pm["results"][0]
    elif (record and record.get("arxiv_id")) or kind == "arxiv":
        ax = (record.get("arxiv_id") if record else None) or val
        oa_work = http.request_json(
            "GET",
            f"{OPENALEX_BASE}/works/https://doi.org/10.48550/arXiv.{ax}",
        )  # type: ignore[assignment]

    if not oa_work and (kind == "query" or record is not None):
        q_title = record["title"] if record and record.get("title") else val
        oa_search = http.request_json(
            "GET",
            f"{OPENALEX_BASE}/works",
            params={"search": q_title, "per-page": 5},
        )
        if isinstance(oa_search, dict) and oa_search.get("results"):
            best_oa = max(
                oa_search["results"],
                key=lambda w: (
                    title_similarity(q_title, w.get("title") or ""),
                    1 if not is_preprint_venue(((w.get("primary_location") or {}).get("source") or {}).get("display_name")) else 0,
                ),
            )
            if title_similarity(q_title, best_oa.get("title") or "") >= 0.65:
                oa_work = best_oa

    if isinstance(oa_work, dict) and oa_work.get("id"):
        oa_rec = from_openalex_work(oa_work)
        record = merge_paper_records(record, oa_rec) if record else oa_rec
        if record and not record.get("is_published_venue") and record.get("title"):
            oa_dup = http.request_json(
                "GET",
                f"{OPENALEX_BASE}/works",
                params={"search": record["title"], "per-page": 5},
            )
            if isinstance(oa_dup, dict):
                for item in oa_dup.get("results") or []:
                    cand_rec = from_openalex_work(item)
                    if (
                        cand_rec.get("is_published_venue")
                        and len(normalize_title(record["title"]).split()) >= 2
                        and title_similarity(record["title"], cand_rec["title"]) >= 0.85
                        and _records_represent_same_work(record, cand_rec)
                    ):
                        record = merge_paper_records(record, cand_rec)
                        break
    return record


def _resolve_openreview_upgrade(
    http: CachedHttpClient, kind: str, val: str, record: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Resolves OpenReview forum IDs or checks conference acceptance upgrades."""
    if not (kind == "openreview" or (record and not record.get("is_published_venue") and record.get("title"))):
        return record
    or_term = val if kind == "openreview" else (record["title"] if record else val)
    or_res = http.request_json(
        "GET",
        "https://api2.openreview.net/notes/search",
        params={"term": or_term, "limit": 5},
        min_interval=0.35,
        max_retries=1,
    )
    if not isinstance(or_res, dict) or not or_res.get("notes"):
        return record
    for note in or_res["notes"]:
        if kind == "openreview" and note.get("forum") != val and note.get("id") != val:
            continue
        cnt = note.get("content") or {}
        ntitle = ((cnt.get("title") or {}).get("value") if isinstance(cnt.get("title"), dict) else cnt.get("title")) or ""
        if kind != "openreview" and record and title_similarity(record["title"], str(ntitle)) < 0.88:
            continue
        nvenue = ((cnt.get("venue") or {}).get("value") if isinstance(cnt.get("venue"), dict) else cnt.get("venue")) or ""
        nauthors = ((cnt.get("authors") or {}).get("value") if isinstance(cnt.get("authors"), dict) else cnt.get("authors")) or []
        nbib = ((cnt.get("_bibtex") or {}).get("value") if isinstance(cnt.get("_bibtex"), dict) else "") or ""
        ym = re.search(r"(20\d{2})", f"{nvenue} {nbib}")
        fid = note.get("forum") or note.get("id")
        vlow = str(nvenue).lower()
        is_withdrawn = "withdrawn" in vlow or "retract" in vlow
        is_desk_or_rej = "desk reject" in vlow or ("reject" in vlow and not is_withdrawn)
        or_rec = {
            "title": str(ntitle).strip(),
            "openreview_id": fid,
            "authors": [str(a) for a in nauthors] if isinstance(nauthors, list) else [],
            "year": int(ym.group(1)) if ym else None,
            "venue": str(nvenue).strip(),
            "is_published_venue": bool(nvenue and not is_preprint_venue(str(nvenue))),
            "doi": None,
            "arxiv_id": None,
            "s2_id": None,
            "openalex_id": None,
            "pmid": None,
            "citation_count": None,
            "influential_citation_count": 0,
            "is_retracted": is_withdrawn,
            "is_rejected_submission": is_desk_or_rej,
            "tldr": None,
            "abstract": ((cnt.get("abstract") or {}).get("value") if isinstance(cnt.get("abstract"), dict) else None),
            "oa_pdf_url": f"https://openreview.net/pdf?id={fid}" if fid else None,
            "url": f"https://openreview.net/forum?id={fid}" if fid else None,
        }
        return merge_paper_records(record, or_rec) if record else or_rec
    return record


def resolve_paper(http: CachedHttpClient, raw_input: str) -> dict[str, Any] | None:
    """Resolves a DOI, arXiv ID, OpenAlex/S2/OpenReview ID, or verified title query."""
    kind, val = classify_identifier(raw_input)
    record = _resolve_s2_initial(http, kind, val)
    record = _resolve_openalex_enrichment(http, kind, val, record)
    if kind == "doi" and record is None:
        cr = check_crossref_integrity(http, val)
        if cr.get("found") and cr.get("title"):
            cr_type = str(cr.get("type") or "").lower()
            cr_venue = str(cr.get("venue") or "").strip()
            is_pub_cr = bool(
                cr_venue
                and cr_type not in {"posted-content", "preprint"}
                and not is_preprint_venue(cr_venue)
                and not is_preprint_doi(cr.get("doi"))
            )
            record = {
                "title": str(cr["title"]).strip(),
                "authors": list(cr.get("authors") or []),
                "year": cr.get("year"),
                "venue": cr_venue,
                "is_published_venue": is_pub_cr,
                "doi": cr.get("doi") or val,
                "arxiv_id": None,
                "s2_id": None,
                "openalex_id": None,
                "pmid": None,
                "citation_count": cr.get("citation_count"),
                "influential_citation_count": 0,
                "is_retracted": bool(cr.get("is_retracted")),
                "tldr": None,
                "abstract": None,
                "oa_pdf_url": None,
                "url": f"https://doi.org/{cr.get('doi') or val}",
            }
    if kind == "arxiv" and record is None:
        record = fetch_arxiv_metadata(http, val)
    record = _resolve_openreview_upgrade(http, kind, val, record)

    if record and not record.get("s2_id") and not http.s2_throttled:
        probe = (
            f"DOI:{record['doi']}"
            if record.get("doi")
            else (f"ARXIV:{record['arxiv_id']}" if record.get("arxiv_id") else None)
        )
        if probe:
            s2_extra = http.request_json(
                "GET",
                f"{S2_GRAPH_BASE}/paper/{urllib.parse.quote(probe, safe=':')}",
                params={"fields": S2_PAPER_FIELDS},
            )
            if isinstance(s2_extra, dict) and s2_extra.get("paperId"):
                record = merge_paper_records(record, from_s2_paper(s2_extra))

    if record:
        record["canonical_id"] = canonical_key(record)
    return record


# ---------------------------------------------------------------------------
# Subcommand 2: Seed-Based Lineage Graph (ResearchRabbit + Litmaps Engine)
# ---------------------------------------------------------------------------

def batch_fetch_openalex(http: CachedHttpClient, oa_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Fetches OpenAlex Work records in batches of up to 45 IDs."""
    out: dict[str, dict[str, Any]] = {}
    clean = [i.split("/")[-1] for i in oa_ids if i]
    for idx in range(0, len(clean), 45):
        chunk = clean[idx : idx + 45]
        res = http.request_json(
            "GET",
            f"{OPENALEX_BASE}/works",
            params={"filter": f"openalex:{'|'.join(chunk)}", "per-page": len(chunk)},
        )
        if isinstance(res, dict):
            for w in res.get("results") or []:
                rec = from_openalex_work(w)
                if rec.get("openalex_id"):
                    out[rec["openalex_id"]] = rec
    return out


def _rank_and_select_ancestors(
    anc_pool: Mapping[str, dict[str, Any]],
    ref_sources: Mapping[str, list[str]],
    ref_inf: Counter[str],
    inf_pairs: set[tuple[str, str]],
    nodes_by_key: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    max_per_group: int,
) -> list[dict[str, Any]]:
    """Scores and selects the top `max_per_group` foundational ancestor works."""
    cap = max(0, max_per_group)
    scored: list[tuple[float, str, dict[str, Any]]] = []
    for ck, rec in anc_pool.items():
        scnt = len(ref_sources[ck])
        score = (scnt ** 2.2) * (1.0 + 0.45 * ref_inf[ck]) / math.log(12.0 + (rec.get("citation_count") or 0))
        rec["seed_overlap"] = scnt
        rec["lineage_score"] = round(score, 4)
        scored.append((score, ck, rec))
    scored.sort(key=lambda x: (x[2]["seed_overlap"] >= 2, x[0]), reverse=True)
    ancestors: list[dict[str, Any]] = []
    for _, ck, rec in scored[:cap]:
        rec["canonical_id"], rec["role"] = ck, "ancestor"
        nodes_by_key[ck] = rec
        ancestors.append(rec)
        for src_sk in ref_sources[ck]:
            edges.append({"source": src_sk, "target": ck, "type": "cites", "influential": (src_sk, ck) in inf_pairs})
    return ancestors


def _collect_lineage_ancestors(
    http: CachedHttpClient,
    seeds: Sequence[dict[str, Any]],
    seen_keys: set[str],
    nodes_by_key: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    max_per_group: int,
) -> list[dict[str, Any]]:
    """Collects and ranks co-cited foundational ancestors referenced by `seeds`."""
    oa_ref_counts: Counter[str] = Counter()
    oa_ref_sources: defaultdict[str, list[str]] = defaultdict(list)
    anc_pool: dict[str, dict[str, Any]] = {}
    ref_sources: defaultdict[str, list[str]] = defaultdict(list)
    ref_inf: Counter[str] = Counter()
    inf_pairs: set[tuple[str, str]] = set()

    for seed in seeds:
        sk = seed["canonical_id"]
        for ref_oa in seed.get("referenced_works") or []:
            oa_ref_counts[ref_oa] += 1
            oa_ref_sources[ref_oa].append(sk)
        if seed.get("s2_id") and not http.s2_throttled:
            ref_resp = http.request_json(
                "GET",
                f"{S2_GRAPH_BASE}/paper/{seed['s2_id']}/references",
                params={
                    "fields": "isInfluential,intents,paperId,externalIds,title,year,venue,publicationVenue,citationCount,influentialCitationCount,authors,openAccessPdf",
                    "limit": 150,
                },
            )
            if isinstance(ref_resp, dict):
                for item in ref_resp.get("data") or []:
                    cp = item.get("citedPaper") or {}
                    if not cp.get("paperId") or not cp.get("title"):
                        continue
                    rec = from_s2_paper(cp)
                    ck = canonical_key(rec)
                    is_inf = bool(item.get("isInfluential"))
                    if ck in seen_keys:
                        edges.append({"source": sk, "target": ck, "type": "cites", "influential": is_inf})
                        continue
                    anc_pool[ck] = merge_paper_records(anc_pool[ck], rec) if ck in anc_pool else rec
                    if sk not in ref_sources[ck]:
                        ref_sources[ck].append(sk)
                    if is_inf:
                        ref_inf[ck] += 1
                        inf_pairs.add((sk, ck))

    top_oa_refs = [oa_id for oa_id, _ in oa_ref_counts.most_common(60)]
    for oa_id, rec in (batch_fetch_openalex(http, top_oa_refs) if top_oa_refs else {}).items():
        ck = canonical_key(rec)
        if ck in seen_keys:
            for src_sk in oa_ref_sources[oa_id]:
                edges.append({"source": src_sk, "target": ck, "type": "cites", "influential": False})
            continue
        anc_pool[ck] = merge_paper_records(anc_pool[ck], rec) if ck in anc_pool else rec
        for src_sk in oa_ref_sources[oa_id]:
            if src_sk not in ref_sources[ck]:
                ref_sources[ck].append(src_sk)

    return _rank_and_select_ancestors(anc_pool, ref_sources, ref_inf, inf_pairs, nodes_by_key, edges, max_per_group)


def _rank_and_select_frontier(
    frontier_pool: Mapping[str, dict[str, Any]],
    frontier_targets: Mapping[str, list[str]],
    frontier_inf: Counter[str],
    inf_pairs: set[tuple[str, str]],
    nodes_by_key: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    max_per_group: int,
) -> list[dict[str, Any]]:
    """Scores and selects the top `max_per_group` active frontier citing works."""
    cap = max(0, max_per_group)
    current_year = datetime.date.today().year
    scored: list[tuple[float, str, dict[str, Any]]] = []
    for ck, rec in frontier_pool.items():
        if ck in nodes_by_key:
            continue
        scnt = len(frontier_targets[ck])
        recency = 1.0 / (1.0 + max(0, current_year - (rec.get("year") or 2020)) * 0.25)
        cit = rec.get("citation_count") or 0
        score = (scnt ** 2.0) * (1.0 + 0.5 * frontier_inf[ck]) * (0.6 * math.log1p(cit + 1) + 1.8 * recency)
        rec["seed_overlap"], rec["lineage_score"] = scnt, round(score, 4)
        scored.append((score, ck, rec))
    scored.sort(key=lambda x: (x[2]["seed_overlap"] >= 2, x[0]), reverse=True)
    frontier: list[dict[str, Any]] = []
    for _, ck, rec in scored[:cap]:
        rec["canonical_id"], rec["role"] = ck, "frontier"
        nodes_by_key[ck] = rec
        frontier.append(rec)
        for tgt_sk in frontier_targets[ck]:
            edges.append({"source": ck, "target": tgt_sk, "type": "cites", "influential": (ck, tgt_sk) in inf_pairs})
    return frontier


def _collect_lineage_frontier(
    http: CachedHttpClient,
    seeds: Sequence[dict[str, Any]],
    seen_keys: set[str],
    nodes_by_key: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    max_per_group: int,
) -> list[dict[str, Any]]:
    """Collects and ranks active frontier works citing one or more `seeds`."""
    frontier_pool: dict[str, dict[str, Any]] = {}
    frontier_targets: defaultdict[str, list[str]] = defaultdict(list)
    frontier_inf: Counter[str] = Counter()
    inf_pairs: set[tuple[str, str]] = set()

    oa_seed_ids = [s["openalex_id"] for s in seeds if s.get("openalex_id")]
    if oa_seed_ids:
        for sort_expr in ("cited_by_count:desc", "publication_date:desc"):
            cit_res = http.request_json(
                "GET",
                f"{OPENALEX_BASE}/works",
                params={"filter": f"cites:{'|'.join(oa_seed_ids)}", "sort": sort_expr, "per-page": 60},
            )
            if isinstance(cit_res, dict):
                for w in cit_res.get("results") or []:
                    rec = from_openalex_work(w)
                    ck = canonical_key(rec)
                    if ck in nodes_by_key:
                        continue
                    refs_set = set(rec.get("referenced_works") or [])
                    matched = [s["canonical_id"] for s in seeds if s.get("openalex_id") in refs_set]
                    if not matched and len(seeds) == 1:
                        matched = [seeds[0]["canonical_id"]]
                    if matched:
                        frontier_pool[ck] = merge_paper_records(frontier_pool[ck], rec) if ck in frontier_pool else rec
                        for msk in matched:
                            if msk not in frontier_targets[ck]:
                                frontier_targets[ck].append(msk)

    for seed in seeds:
        sk = seed["canonical_id"]
        if seed.get("s2_id") and not http.s2_throttled:
            cit_resp = http.request_json(
                "GET",
                f"{S2_GRAPH_BASE}/paper/{seed['s2_id']}/citations",
                params={
                    "fields": "isInfluential,intents,paperId,externalIds,title,year,venue,publicationVenue,citationCount,influentialCitationCount,authors,openAccessPdf",
                    "limit": 80,
                },
            )
            if isinstance(cit_resp, dict):
                for item in cit_resp.get("data") or []:
                    cp = item.get("citingPaper") or {}
                    if not cp.get("paperId") or not cp.get("title"):
                        continue
                    rec = from_s2_paper(cp)
                    ck = canonical_key(rec)
                    if ck in seen_keys:
                        continue
                    frontier_pool[ck] = merge_paper_records(frontier_pool[ck], rec) if ck in frontier_pool else rec
                    if sk not in frontier_targets[ck]:
                        frontier_targets[ck].append(sk)
                    if item.get("isInfluential"):
                        frontier_inf[ck] += 1
                        inf_pairs.add((ck, sk))

    return _rank_and_select_frontier(frontier_pool, frontier_targets, frontier_inf, inf_pairs, nodes_by_key, edges, max_per_group)


def _collect_semantic_siblings(
    http: CachedHttpClient,
    seeds: Sequence[dict[str, Any]],
    negatives: Sequence[dict[str, Any]],
    nodes_by_key: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    max_per_group: int,
) -> list[dict[str, Any]]:
    """Collects SPECTER2 recommendations and OpenAlex related works with exact source attribution."""
    siblings: list[dict[str, Any]] = []
    if max_per_group <= 0:
        return siblings
    pos_s2 = [s["s2_id"] for s in seeds if s.get("s2_id")]
    neg_s2 = [n["s2_id"] for n in negatives if n.get("s2_id")]
    neg_keys = {canonical_key(n) for n in negatives}
    neg_oa_ids = {str(n["openalex_id"]).upper() for n in negatives if n.get("openalex_id")}
    if pos_s2 and not http.s2_throttled:
        rec_body: dict[str, Any] = {"positivePaperIds": pos_s2}
        if neg_s2:
            rec_body["negativePaperIds"] = neg_s2
        rec_resp = http.request_json(
            "POST",
            f"{S2_REC_BASE}/papers/",
            params={"fields": S2_PAPER_FIELDS, "limit": max_per_group * 2},
            json_body=rec_body,
        )
        if isinstance(rec_resp, dict):
            for idx, item in enumerate(rec_resp.get("recommendedPapers") or []):
                if len(siblings) >= max_per_group:
                    break
                rec = from_s2_paper(item)
                ck = canonical_key(rec)
                if ck in nodes_by_key or ck in neg_keys:
                    continue
                rec["canonical_id"] = ck
                rec["role"] = "semantic_sibling"
                rec["seed_overlap"] = 0
                rec["lineage_score"] = round(1.0 / (1.0 + idx * 0.15), 4)
                nodes_by_key[ck] = rec
                siblings.append(rec)
                for s in seeds:
                    if s.get("s2_id"):
                        edges.append({"source": s["canonical_id"], "target": ck, "type": "specter2_similar", "influential": False})

    target_min = min(max_per_group, max(4, max_per_group // 2))
    if len(siblings) < target_min:
        rel_counts: Counter[str] = Counter()
        rel_sources: defaultdict[str, list[str]] = defaultdict(list)
        for s in seeds:
            sk = s["canonical_id"]
            for rw in s.get("related_works") or []:
                if rw.upper() in neg_oa_ids:
                    continue
                rel_counts[rw] += 1
                if sk not in rel_sources[rw]:
                    rel_sources[rw].append(sk)
        rel_fetched = batch_fetch_openalex(http, [r for r, _ in rel_counts.most_common(20)])
        for oa_id, rec in rel_fetched.items():
            if len(siblings) >= max_per_group:
                break
            ck = canonical_key(rec)
            if ck in nodes_by_key or ck in neg_keys or oa_id.upper() in neg_oa_ids:
                continue
            rec["canonical_id"] = ck
            rec["role"] = "semantic_sibling"
            rec["seed_overlap"] = len(rel_sources[oa_id])
            rec["lineage_score"] = round(0.5 * len(rel_sources[oa_id]), 4)
            nodes_by_key[ck] = rec
            siblings.append(rec)
            for src_sk in rel_sources[oa_id]:
                edges.append({"source": src_sk, "target": ck, "type": "openalex_related", "influential": False})
    return siblings


def build_lineage_graph(
    http: CachedHttpClient,
    seed_inputs: list[str],
    negative_inputs: list[str],
    max_per_group: int = 15,
) -> dict[str, Any]:
    """Builds a ResearchRabbit/Litmaps-style lineage graph from positive/negative seeds."""
    seeds: list[dict[str, Any]] = []
    unresolved_seeds: list[str] = []
    unresolved_negatives: list[str] = []
    seen_keys: set[str] = set()
    for raw in seed_inputs:
        rec = resolve_paper(http, raw)
        if not rec:
            unresolved_seeds.append(raw)
        elif rec["canonical_id"] not in seen_keys:
            rec["role"] = "seed"
            seeds.append(rec)
            seen_keys.add(rec["canonical_id"])
    if not seeds:
        raise RuntimeError("Could not resolve any seed papers. Check the provided IDs or titles.")

    negatives = []
    for raw in negative_inputs:
        rec = resolve_paper(http, raw)
        if rec:
            negatives.append(rec)
        else:
            unresolved_negatives.append(raw)
    nodes_by_key: dict[str, dict[str, Any]] = {s["canonical_id"]: s for s in seeds}
    edges: list[dict[str, Any]] = []

    ancestors = _collect_lineage_ancestors(http, seeds, seen_keys, nodes_by_key, edges, max_per_group)
    frontier = _collect_lineage_frontier(http, seeds, seen_keys, nodes_by_key, edges, max_per_group)
    siblings = _collect_semantic_siblings(http, seeds, negatives, nodes_by_key, edges, max_per_group)

    author_papers: defaultdict[str, list[str]] = defaultdict(list)
    for ck, node in nodes_by_key.items():
        node.pop("referenced_works", None)
        node.pop("related_works", None)
        for a in (node.get("authors") or [])[:8]:
            author_papers[a].append(node.get("title") or ck)

    key_authors = [
        {"author": name, "paper_count_in_subgraph": len(titles), "sample_papers": titles[:4]}
        for name, titles in sorted(author_papers.items(), key=lambda kv: len(kv[1]), reverse=True)
        if len(titles) >= 2
    ][:15]
    dedup_edges = list({(e["source"], e["target"], e["type"]): e for e in edges}.values())

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": {
            "seed_count": len(seeds),
            "unresolved_seeds": unresolved_seeds,
            "unresolved_negatives": unresolved_negatives,
            "ancestor_count": len(ancestors),
            "frontier_count": len(frontier),
            "semantic_sibling_count": len(siblings),
            "total_nodes": len(nodes_by_key),
            "total_edges": len(dedup_edges),
            "s2_throttled_fallback_used": http.s2_throttled,
        },
        "seeds": seeds,
        "foundational_ancestors": ancestors,
        "active_frontier": frontier,
        "semantic_siblings": siblings,
        "key_authors": key_authors,
        "nodes": list(nodes_by_key.values()),
        "edges": dedup_edges,
    }


# ---------------------------------------------------------------------------
# Subcommand 3: Scite-Grade Smart Citation & Retraction Audit
# ---------------------------------------------------------------------------

def classify_context_cues(sentence: str) -> list[str]:
    """Classifies lexical stance cues (`contrasting`, `adoption`, `supporting`, `mentioning`)."""
    low = sentence.lower()
    cues: list[str] = []
    if any(re.search(p, low) for p in CONTRAST_PATTERNS):
        cues.append("contrasting_or_limitation_cue")
    if any(re.search(p, low) for p in ADOPTION_PATTERNS):
        cues.append("method_adoption_or_extension_cue")
    if any(re.search(p, low) for p in SUPPORT_PATTERNS):
        cues.append("supporting_or_consistent_cue")
    if not cues:
        cues.append("mentioning_cue")
    return cues


def _match_target_bib_keys(target: Mapping[str, Any], bib_map: Mapping[str, str]) -> set[str]:
    """Identifies exact BibTeX keys in `bib_map` referring to `target` (never surname-only)."""
    t_title = normalize_title(str(target.get("title") or ""))
    t_words = {w for w in t_title.split() if len(w) >= 3}
    t_surnames = extract_author_surnames(list(target.get("authors") or [])[:2])
    t_doi = str(target.get("doi") or "").strip().lower()
    t_ax = str(target.get("arxiv_id") or "").strip().lower()
    doi_pat = re.compile(rf"(?<![a-z0-9/_-]){re.escape(t_doi)}(?!(?:[a-z0-9/_-]|\.[a-z0-9]))") if t_doi else None
    ax_pat = re.compile(rf"(?<![a-z0-9/_-]){re.escape(t_ax)}(?:v\d+)?(?!(?:[a-z0-9/_-]|\.[a-z0-9]))") if t_ax else None
    matched_keys: set[str] = set()
    for bkey, summary in bib_map.items():
        s_low = summary.lower()
        if (doi_pat and doi_pat.search(s_low)) or (ax_pat and ax_pat.search(s_low)):
            matched_keys.add(bkey)
            continue
        s_words = set(normalize_title(summary).split())
        if (
            t_words
            and len(t_words & s_words) >= max(2, int(0.75 * len(t_words)))
            and (not t_surnames or any(sur in s_words for sur in t_surnames))
        ):
            matched_keys.add(bkey)
    return matched_keys


def _sample_arxiv_tex_citers_fallback(
    http: CachedHttpClient,
    target: Mapping[str, Any],
    openalex_top_citers: Sequence[dict[str, Any]],
    cue_counts: Counter[str],
) -> list[dict[str, Any]]:
    """Extracts verbatim `\\cite{}` sentences bound strictly to `target`'s exact cite keys."""
    out: list[dict[str, Any]] = []
    sampled_tex = 0
    for citer in openalex_top_citers:
        c_ax = citer.get("arxiv_id")
        if not c_ax or sampled_tex >= 4:
            continue
        sampled_tex += 1
        try:
            tex_res = extract_tex_citations(http, c_ax, None, None, target=target)
            matched_sents = tex_res["contexts"]
            if matched_sents:
                entry_cues_fb: set[str] = set()
                ann_ctx_fb = []
                for ms in matched_sents[:6]:
                    for c in ms["lexical_cues"]:
                        cue_counts[c] += 1
                        entry_cues_fb.add(c)
                    ann_ctx_fb.append({"text": f"[{ms['section']}] {ms['sentence']}", "lexical_cues": ms["lexical_cues"]})
                out.append({
                    "citing_title": citer["citing_title"],
                    "citing_authors": citer["citing_authors"],
                    "year": citer["year"],
                    "venue": citer["venue"],
                    "doi": citer["doi"],
                    "arxiv_id": c_ax,
                    "citation_count": citer["citation_count"],
                    "is_influential": False,
                    "s2_intents": [],
                    "context_source": "arxiv_tex_fallback",
                    "lexical_cues": sorted(entry_cues_fb),
                    "contexts": ann_ctx_fb,
                })
        except Exception as exc:  # noqa: BLE001
            logger.debug("LaTeX citer fallback skipped for %s: %s", c_ax, exc)
    return out


def _collect_s2_citing_contexts(
    http: CachedHttpClient,
    s2_id: str,
    max_citing: int,
    intent_counts: Counter[str],
    cue_counts: Counter[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetches verbatim citing contexts and influential citers from Semantic Scholar."""
    contextualized: list[dict[str, Any]] = []
    influential: list[dict[str, Any]] = []
    resp = http.request_json(
        "GET",
        f"{S2_GRAPH_BASE}/paper/{s2_id}/citations",
        params={
            "fields": "contexts,intents,isInfluential,paperId,externalIds,title,year,venue,publicationVenue,citationCount,authors,openAccessPdf",
            "limit": min(max_citing, 200),
        },
    )
    if not isinstance(resp, dict):
        return contextualized, influential
    for row in resp.get("data") or []:
        cp = row.get("citingPaper") or {}
        if not cp.get("title"):
            continue
        rec = from_s2_paper(cp)
        contexts = [c.strip() for c in (row.get("contexts") or []) if c and c.strip()]
        intents = [i.lower() for i in (row.get("intents") or []) if i]
        is_inf = bool(row.get("isInfluential"))
        intent_counts.update(intents)
        entry_cues: set[str] = set()
        ann = []
        for ctx in contexts:
            cues = classify_context_cues(ctx)
            cue_counts.update(cues)
            entry_cues.update(cues)
            ann.append({"text": ctx, "lexical_cues": cues})
        item_summary = {
            "citing_title": rec["title"],
            "citing_authors": rec["authors"][:5],
            "year": rec["year"],
            "venue": rec["venue"],
            "doi": rec["doi"],
            "arxiv_id": rec["arxiv_id"],
            "citation_count": rec["citation_count"],
            "is_influential": is_inf,
            "s2_intents": intents,
            "context_source": "semantic_scholar",
            "lexical_cues": sorted(entry_cues),
            "contexts": ann,
        }
        if contexts:
            contextualized.append(item_summary)
        if is_inf:
            influential.append(item_summary)
    return contextualized, influential


def _fetch_openalex_citers_fallback(
    http: CachedHttpClient,
    target: Mapping[str, Any],
    max_citing: int,
    cue_counts: Counter[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetches top OpenAlex citers and samples arXiv TeX contexts when S2 is unavailable."""
    openalex_top_citers: list[dict[str, Any]] = []
    if not target.get("openalex_id"):
        return openalex_top_citers, []
    oa_cit = http.request_json(
        "GET",
        f"{OPENALEX_BASE}/works",
        params={"filter": f"cites:{target['openalex_id']}", "sort": "cited_by_count:desc", "per-page": min(max_citing, 25)},
    )
    if isinstance(oa_cit, dict):
        for w in oa_cit.get("results") or []:
            r = from_openalex_work(w)
            openalex_top_citers.append({
                "citing_title": r["title"],
                "citing_authors": r["authors"][:5],
                "year": r["year"],
                "venue": r["venue"],
                "doi": r["doi"],
                "arxiv_id": r["arxiv_id"],
                "citation_count": r["citation_count"],
            })
    sampled = _sample_arxiv_tex_citers_fallback(http, dict(target), openalex_top_citers, cue_counts)
    return openalex_top_citers, sampled


def audit_paper_citations(http: CachedHttpClient, target_input: str, max_citing: int = 80) -> dict[str, Any]:
    """Audits in-text citing contexts, stance cues, and Crossref/OpenAlex retraction notices."""
    target = resolve_paper(http, target_input)
    if not target:
        raise RuntimeError(f"Could not resolve target paper: {target_input}")

    crossref_status = (
        check_crossref_integrity(http, target["doi"])
        if target.get("doi")
        else {"found": False, "updates": [], "is_retracted": False, "has_correction": False}
    )
    retraction_checked = bool(crossref_status.get("found") or target.get("openalex_retraction_checked"))
    is_retracted = bool(target.get("is_retracted") or crossref_status.get("is_retracted"))
    has_correction = bool(crossref_status.get("has_correction"))

    intent_counts: Counter[str] = Counter()
    cue_counts: Counter[str] = Counter()
    contextualized_citations: list[dict[str, Any]] = []
    influential_citers: list[dict[str, Any]] = []
    if target.get("s2_id") and not http.s2_throttled:
        contextualized_citations, influential_citers = _collect_s2_citing_contexts(
            http, target["s2_id"], max_citing, intent_counts, cue_counts
        )

    openalex_top_citers: list[dict[str, Any]] = []
    if not contextualized_citations and target.get("openalex_id"):
        openalex_top_citers, sampled = _fetch_openalex_citers_fallback(http, target, max_citing, cue_counts)
        contextualized_citations.extend(sampled)

    contrasting = [c for c in contextualized_citations if "contrasting_or_limitation_cue" in c["lexical_cues"]]
    adopting = [c for c in contextualized_citations if "method_adoption_or_extension_cue" in c["lexical_cues"] or "methodology" in c["s2_intents"]]
    supporting = [c for c in contextualized_citations if "supporting_or_consistent_cue" in c["lexical_cues"] or "result" in c["s2_intents"]]

    target.pop("referenced_works", None)
    target.pop("related_works", None)
    return {
        "target_paper": target,
        "integrity_status": {
            "is_retracted": is_retracted,
            "retraction_checked": retraction_checked,
            "warnings": [] if retraction_checked else ["RETRACTION_NOT_CHECKED"],
            "crossref_resolved": bool(crossref_status.get("found")),
            "openalex_retraction_checked": bool(target.get("openalex_retraction_checked")),
            "has_correction_or_concern": has_correction,
            "published_venue_found": target.get("is_published_venue"),
            "crossref_updates": crossref_status.get("updates", []),
        },
        "citation_tally": {
            "global_citations": target.get("citation_count", 0),
            "influential_citations": target.get("influential_citation_count", 0),
            "sampled_with_verbatim_contexts": len(contextualized_citations),
            "s2_intent_counts": dict(intent_counts),
            "lexical_cue_counts": dict(cue_counts),
        },
        "contrasting_or_limitation_contexts": contrasting[:20],
        "method_adoption_contexts": adopting[:20],
        "supporting_or_result_contexts": supporting[:20],
        "influential_citers": influential_citers[:20],
        "openalex_top_citers_fallback": openalex_top_citers,
    }


# ---------------------------------------------------------------------------
# Subcommand 4: Direct arXiv LaTeX `\cite{}` Context Extractor
# ---------------------------------------------------------------------------

_TEX_SOURCE_MARKER_RE = re.compile(
    r"\\(?:documentclass|documentstyle|begin\{(?:document|abstract|equation|table|figure)\}|"
    r"section\*?\{|title\{|author\{|input\{|include\{|def\\|newcommand\b)"
)


def _is_valid_tex_payload(payload: bytes) -> bool:
    """Checks that bytes represent genuine LaTeX source rather than PDF/PS/HTML/binary."""
    head = payload[:4096].lstrip()
    if not head or b"\x00" in payload[:4096]:
        return False
    if head.startswith((b"%PDF-", b"%!PS-", b"<html", b"<!DOCTYPE html", b"<!doctype html")):
        return False
    return bool(_TEX_SOURCE_MARKER_RE.search(payload[:65536].decode("utf-8", errors="ignore")))


def safe_extract_tar_bytes(raw_bytes: bytes, dest_dir: pathlib.Path) -> list[pathlib.Path]:
    """Safely extracts `.tex`/`.bib`/`.bbl` members inside `dest_dir` via streaming headers."""
    if not raw_bytes or len(raw_bytes) > MAX_TAR_TOTAL_BYTES or raw_bytes.lstrip()[:5] == b"%PDF-":
        return []
    dest_root = dest_dir.resolve()
    if dest_dir.is_symlink() or (dest_root.is_dir() and any(dest_root.iterdir())):
        raise ValueError("TeX extraction requires an empty, non-symlink directory")
    dest_root.mkdir(parents=True, exist_ok=True)
    extracted: list[pathlib.Path] = []
    total_written = 0
    seen_members = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:*") as tf:
            while (member := tf.next()) is not None:
                seen_members += 1
                if seen_members > 2048:
                    return []
                if not member.isfile() or member.size < 0 or member.size > MAX_TAR_MEMBER_BYTES:
                    continue
                rel = pathlib.Path(member.name)
                if rel.is_absolute() or ".." in rel.parts or rel.suffix.lower() not in {".tex", ".bib", ".bbl"}:
                    continue
                out_path = (dest_root / rel).resolve()
                if out_path == dest_root or not out_path.is_relative_to(dest_root):
                    continue
                fobj = tf.extractfile(member)
                if fobj is None:
                    continue
                with fobj:
                    chunk = fobj.read(MAX_TAR_MEMBER_BYTES + 1)
                if len(chunk) > MAX_TAR_MEMBER_BYTES or (total_written + len(chunk)) > MAX_TAR_TOTAL_BYTES:
                    return []
                if out_path.suffix.lower() == ".tex" and chunk.lstrip()[:5] == b"%PDF-":
                    continue
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(chunk)
                total_written += len(chunk)
                extracted.append(out_path)
    except tarfile.TarError:
        content: bytes | None = None
        if raw_bytes[:2] == b"\x1f\x8b":
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes)) as gz:
                    dec = gz.read(MAX_TAR_MEMBER_BYTES + 1)
                if len(dec) <= MAX_TAR_MEMBER_BYTES:
                    content = dec
            except OSError:
                return []
        elif len(raw_bytes) <= MAX_TAR_MEMBER_BYTES:
            content = raw_bytes
        if content is not None and _is_valid_tex_payload(content):
            single = (dest_root / "main.tex").resolve()
            if single.is_relative_to(dest_root):
                single.write_bytes(content)
                extracted.append(single)
    return extracted


def parse_bib_and_bbl(src_dir: pathlib.Path) -> dict[str, str]:
    """Builds `{cite_key: summary}` from `.bib` (via state-machine parser) and `.bbl` files."""
    bib_map: dict[str, str] = {}
    for bib_file in src_dir.rglob("*.bib"):
        txt = bib_file.read_text(encoding="utf-8", errors="ignore")
        for ent in parse_bibtex_file(txt):
            f = ent["fields"]
            auth_short = (f.get("author", "")[:60] + "...") if len(f.get("author", "")) > 60 else f.get("author", "")
            id_parts = [p for p in (f.get("doi", ""), f.get("eprint", ""), f.get("arxivid", "")) if p]
            desc_parts = [
                clean_latex_text(p)
                for p in (f.get("title", ""), auth_short, f.get("year", ""))
                if p
            ] + id_parts
            bib_map[ent["key"]] = " | ".join(desc_parts) or ent["key"]

    for bbl_file in src_dir.rglob("*.bbl"):
        txt = bbl_file.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}(.*?)(?=\\bibitem|\\end\{thebibliography\})", txt, flags=re.DOTALL):
            key = m.group(1).strip()
            if key not in bib_map:
                clean = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", m.group(2))
                bib_map[key] = re.sub(r"\s+", " ", clean).strip()[:180]
    return bib_map


def _normalize_arxiv_bundle_id(arxiv_id: str) -> str:
    """Validates and normalizes an arXiv identifier or URL for `/e-print/` source download."""
    raw_ax = arxiv_id.strip()
    if "arxiv.org/" in raw_ax.lower():
        raw_ax = re.sub(
            r"^/(?:abs|pdf|html|e-print)/",
            "",
            urllib.parse.urlparse(raw_ax).path.rstrip("/"),
        ).replace(".pdf", "")
    raw_ax = re.sub(r"^arxiv:", "", raw_ax, flags=re.IGNORECASE)
    m_ver = re.fullmatch(
        r"((?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z\-]+)?/\d{7})(?:v\d+)?)",
        raw_ax,
        flags=re.IGNORECASE,
    )
    if not m_ver:
        raise ValueError(f"Invalid arXiv identifier for tex-context: {arxiv_id!r}")
    return m_ver.group(1)


@contextlib.contextmanager
def _open_tex_source_dir(
    http: CachedHttpClient, arxiv_id: str | None, tex_dir_arg: str | None
) -> Any:
    """Opens a local `--tex-dir` or cached/ephemeral (`--no-cache`) `--arxiv` source bundle."""
    if tex_dir_arg:
        src_dir = pathlib.Path(tex_dir_arg).expanduser().resolve()
        if not src_dir.exists():
            raise FileNotFoundError(f"TeX directory not found: {src_dir}")
        yield src_dir, str(src_dir)
        return
    if not arxiv_id:
        raise ValueError("Provide either --arxiv or --tex-dir")
    clean_ax = _normalize_arxiv_bundle_id(arxiv_id)
    cached = ARXIV_SRC_CACHE / clean_ax.replace("/", "_")
    marker = cached / ".complete"
    if http.use_cache:
        if cached.is_symlink():
            raise ValueError(f"Unsafe arXiv cache path for {arxiv_id!r}")
        if marker.is_file() and any(cached.rglob("*.tex")):
            yield cached, str(cached)
            return
    raw = http.request_bytes(f"https://arxiv.org/e-print/{clean_ax}", min_interval=1.5)
    if not raw:
        raise RuntimeError(f"Failed to download arXiv source bundle for {clean_ax}")
    if http.use_cache:
        cached.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="crucis_arxiv_tex_", dir=cached.parent if http.use_cache else None
    ) as tmp_dir:
        stage = pathlib.Path(tmp_dir) / "source"
        files = safe_extract_tar_bytes(raw, stage)
        if not any(path.suffix.lower() == ".tex" for path in files):
            raise RuntimeError(f"No usable TeX bundle extracted for {clean_ax}")
        if http.use_cache and not cached.exists():
            (stage / ".complete").write_text(clean_ax, encoding="utf-8")
            stage.rename(cached)
            yield cached, str(cached)
        else:
            # Never overwrite an unmarked, partial or legacy extraction.
            yield stage, f"ephemeral://arxiv/{clean_ax}"


def extract_tex_citations(
    http: CachedHttpClient,
    arxiv_id: str | None,
    tex_dir_arg: str | None,
    filter_query: str | None = None,
    *,
    target: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Extracts verbatim `\\cite*{}` sentences and resolved keys from arXiv or local LaTeX."""
    sec_re = re.compile(r"\\(?:section|subsection|subsubsection)\*?\{([^}]+)\}")
    contexts: list[dict[str, Any]] = []
    q_low = filter_query.lower() if filter_query else None
    with _open_tex_source_dir(http, arxiv_id, tex_dir_arg) as (src_dir, source_label):
        bib_map = parse_bib_and_bbl(src_dir)
        target_keys = _match_target_bib_keys(target, bib_map) if target is not None else None
        for tex_path in sorted(src_dir.rglob("*.tex")):
            joined = _strip_tex_line_comments(tex_path.read_text(encoding="utf-8", errors="ignore"))
            curr_sec_tracker = "Introduction / Main"
            for para in re.split(r"\n\s*\n", joined):
                sm = sec_re.search(para)
                if sm:
                    curr_sec_tracker = sm.group(1).strip()
                if not CITE_HEAD_RE.search(para):
                    continue
                sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\\])", re.sub(r"\s+", " ", para).strip())
                for sent in sentences:
                    keys = _extract_cite_keys_from_tex(sent)
                    if not keys or (target_keys is not None and target_keys.isdisjoint(keys)):
                        continue
                    resolved_refs = {k: bib_map.get(k, k) for k in keys}
                    haystack = (sent + " " + " ".join(resolved_refs.values())).lower()
                    if q_low and q_low not in haystack:
                        continue
                    contexts.append({
                        "file": str(tex_path.relative_to(src_dir)),
                        "section": curr_sec_tracker,
                        "cite_keys": keys,
                        "resolved_references": resolved_refs,
                        "lexical_cues": classify_context_cues(sent),
                        "sentence": sent[:800],
                    })
        return {
            "source_dir": source_label,
            "bib_entries_parsed": len(bib_map),
            "matching_citation_sentences": len(contexts),
            "contexts": contexts[:150],
        }


# ---------------------------------------------------------------------------
# Subcommand 5: Zero-Hallucination Canonical `.bib` Verifier & Upgrader
# ---------------------------------------------------------------------------

def _parse_bibtex_fields(body: str) -> dict[str, str]:
    """Parses arbitrary-depth nested-brace, quoted, or bare BibTeX field values (skipping `%` comments)."""
    fields: dict[str, str] = {}
    i, n = 0, len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i < n and body[i] == "%":
            while i < n and body[i] != "\n":
                i += 1
            continue
        if i >= n:
            break
        m_name = re.match(r"([a-zA-Z0-9_\-]+)\s*=\s*", body[i:])
        if not m_name:
            i += 1
            continue
        fname = m_name.group(1).lower()
        i += m_name.end()
        if i >= n:
            break
        if body[i] == "{":
            depth, i, start = 1, i + 1, i + 1
            while i < n and depth > 0:
                if body[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                depth += (1 if body[i] == "{" else (-1 if body[i] == "}" else 0))
                i += 1
            raw_val = body[start : max(start, i - 1)]
        elif body[i] == '"':
            i += 1
            start = i
            q_depth = 0
            while i < n:
                if body[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if body[i] == "{":
                    q_depth += 1
                elif body[i] == "}" and q_depth > 0:
                    q_depth -= 1
                elif body[i] == '"' and q_depth == 0:
                    break
                i += 1
            raw_val = body[start:i]
            i += 1
        else:
            start = i
            while i < n and body[i] not in ",%\r\n":
                i += 1
            raw_val = body[start:i]
        fields[fname] = re.sub(r"\s+", " ", raw_val).strip()
    return fields


def _scan_bib_entry_end(clean_bib: str, pos: int, open_ch: str) -> tuple[int, bool]:
    """Scans balanced `{...}` or `(...)` delimiter closure, ignoring `%` comments outside values."""
    n = len(clean_bib)
    outer_depth = 1
    brace_inner = 0
    in_quotes = False
    quote_brace_depth = 0
    while pos < n and outer_depth > 0:
        ch = clean_bib[pos]
        if ch == "\\" and pos + 1 < n:
            pos += 2
            continue
        if in_quotes:
            if ch == "{":
                quote_brace_depth += 1
            elif ch == "}" and quote_brace_depth > 0:
                quote_brace_depth -= 1
            elif ch == '"' and quote_brace_depth == 0:
                in_quotes = False
            pos += 1
            continue
        at_entry_surface = (open_ch == "{" and outer_depth == 1) or (open_ch == "(" and brace_inner == 0)
        if ch == "%" and at_entry_surface:
            while pos < n and clean_bib[pos] != "\n":
                pos += 1
            continue
        if ch == '"' and at_entry_surface:
            in_quotes = True
            quote_brace_depth = 0
            pos += 1
            continue
        if open_ch == "{":
            outer_depth += (1 if ch == "{" else (-1 if ch == "}" else 0))
        elif ch == "{":
            brace_inner += 1
        elif ch == "}" and brace_inner > 0:
            brace_inner -= 1
        elif brace_inner == 0 and ch in "()":
            outer_depth += (1 if ch == "(" else -1)
        pos += 1
    return pos, outer_depth == 0


def _parse_bibtex_with_diagnostics(bib_text: str) -> tuple[list[dict[str, Any]], int]:
    """Parses `.bib` entries and counts unclosed/malformed top-level `@entry` declarations."""
    entries: list[dict[str, Any]] = []
    malformed_count = 0
    idx, n = 0, len(bib_text)
    while idx < n:
        if bib_text[idx] == "%":
            while idx < n and bib_text[idx] != "\n":
                idx += 1
            continue
        if bib_text[idx] != "@":
            idx += 1
            continue
        m_head = re.match(r"@(\w+)\s*([{(])\s*", bib_text[idx:])
        if not m_head:
            idx += 1
            continue
        etype = m_head.group(1).lower()
        open_ch = m_head.group(2)
        pos = idx + m_head.end()
        if etype in {"comment", "preamble", "string"}:
            end_pos, closed = _scan_bib_entry_end(bib_text, pos, open_ch)
            if not closed:
                malformed_count += 1
                break
            idx = end_pos
            continue
        m_key = re.match(r"([^,\s{}()]+)\s*,", bib_text[pos:])
        if not m_key:
            malformed_count += 1
            idx = pos + 1
            continue
        key = m_key.group(1).strip()
        body_start = pos + m_key.end()
        end_pos, closed = _scan_bib_entry_end(bib_text, body_start, open_ch)
        if not closed:
            malformed_count += 1
            break
        entries.append({
            "entry_type": etype,
            "key": key,
            "fields": _parse_bibtex_fields(bib_text[body_start : end_pos - 1]),
            "raw": bib_text[idx:end_pos],
        })
        idx = end_pos
    return entries, malformed_count


def parse_bibtex_file(bib_text: str) -> list[dict[str, Any]]:
    """Parses `.bib` entries (`@type{key, ...}` and `@type(key, ...)`), ignoring `%` comments."""
    entries, _ = _parse_bibtex_with_diagnostics(bib_text)
    return entries


_CONF_VENUE_RE = re.compile(
    r"\b(?:conference|proceedings|symposium|workshop|neurips|nips|iclr|icml|cvpr|iccv|eccv|"
    r"acl|emnlp|naacl|eacl|coling|aaai|ijcai|kdd|sigir|chi|uist|cscw|usenix|osdi|sosp|nsdi|"
    r"eurosys|sigcomm|sigmod|vldb|icde|www|recsys|aistats|uai|colt|corl|rss|icra|iros|miccai|ismb)\b|"
    r"neural information processing systems|learning representations|"
    r"empirical methods in natural language processing|"
    r"association for computational linguistics|computer vision and pattern recognition",
    flags=re.IGNORECASE,
)
_JOURNAL_GUARD_RE = re.compile(
    r"\b(?:journal|transactions|letters|annals|archives?|magazine|reviews?)\b",
    flags=re.IGNORECASE,
)
_PRESERVED_BIB_TYPES = frozenset({"book", "incollection", "phdthesis", "mastersthesis", "techreport"})
_EXPORTABLE_BIB_STATUSES = frozenset({
    "VERIFIED_PUBLISHED",
    "VERIFIED_PREPRINT",
    "UPGRADE_AVAILABLE_TO_PUBLISHED",
    "TRUNCATED_AUTHOR_LIST",
})


def _is_bib_inline_math(body: str) -> bool:
    """Checks that `$body$` is genuine inline math rather than currency (`$1,000` or `$10 & $20`)."""
    if not body or body[0].isspace() or body[-1].isspace():
        return False
    if re.search(r"(?<!\\)[&%]", body):
        return False
    return not bool(
        re.match(
            r"^\d+(?:,\d{3})*(?:\.\d+)?[kKmMbBtT]?\s*(?:[-–—)]|\b(?:to|vs|and|or|off|USD|EUR)\b|$)",
            body,
            flags=re.IGNORECASE,
        )
    )


def _escape_plain_bib_chunk(seg: str) -> str:
    """Escapes unescaped `&`, `%`, `#`, `_`, `^`, and bare currency `$` in plain BibTeX text."""
    s = re.sub(r"(?<!\\)&", r"\&", seg)
    s = re.sub(r"(?<!\\)%", r"\%", s)
    s = re.sub(r"(?<!\\)#", r"\#", s)
    s = re.sub(r"(?<!\\)_", r"\_", s)
    s = re.sub(r"(?<!\\)\^", r"\\textasciicircum{}", s)
    return re.sub(r"(?<!\\)\$", r"\$", s)


def _balance_bibtex_braces(text: str) -> str:
    """Escapes stray unmatched `{` or `}` characters while preserving balanced `{...}` groups."""
    tokens = list(text)
    open_stack: list[int] = []
    i, n = 0, len(tokens)
    while i < n:
        if tokens[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if tokens[i] == "{":
            open_stack.append(i)
        elif tokens[i] == "}":
            if open_stack:
                open_stack.pop()
            else:
                tokens[i] = r"\}"
        i += 1
    for stray_idx in open_stack:
        tokens[stray_idx] = r"\{"
    return "".join(tokens)


def _escape_bibtex_value(val: str) -> str:
    """Escapes bare `&`, `%`, `#`, `_`, `^`, and currency `$` while preserving valid `$...$` math."""
    out: list[str] = []
    plain_start = 0
    i, n = 0, len(val)
    while i < n:
        if val[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if val[i] == "$":
            j = i + 1
            close_idx = -1
            while j < n:
                if val[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if val[j] == "$":
                    close_idx = j
                    break
                j += 1
            if close_idx != -1 and _is_bib_inline_math(val[i + 1 : close_idx]):
                out.append(_escape_plain_bib_chunk(val[plain_start:i]))
                out.append(val[i : close_idx + 1])
                i = close_idx + 1
                plain_start = i
                continue
        i += 1
    out.append(_escape_plain_bib_chunk(val[plain_start:]))
    return _balance_bibtex_braces("".join(out))


_VENUE_ALIAS_EXPANSIONS: tuple[tuple[str, str], ...] = (
    (r"\b(?:neurips|nips)\b", "neural information processing systems"),
    (r"\biclr\b", "learning representations"),
    (r"\bicml\b", "machine learning"),
    (r"\bcvpr\b", "computer vision pattern recognition"),
    (r"\biccv\b", "computer vision"),
    (r"\beccv\b", "european computer vision"),
    (r"\bemnlp\b", "empirical methods natural language processing"),
    (r"\bnaacl\b", "north american computational linguistics"),
    (r"\beacl\b", "european computational linguistics"),
    (r"\bacl\b", "computational linguistics"),
    (r"\baaai\b", "artificial intelligence"),
    (r"\bijcai\b", "joint artificial intelligence"),
    (r"\bjmlr\b", "machine learning research"),
    (r"\btmlr\b", "machine learning research"),
    (r"\b(?:tpami|pami)\b", "pattern analysis machine intelligence"),
    (r"\bpnas\b", "national academy sciences"),
    (r"\bnejm\b", "new england medicine"),
    (r"\bjama\b", "american medical association"),
    (r"\bkdd\b", "knowledge discovery data mining"),
    (r"\bsigir\b", "information retrieval"),
    (r"\bnat\.?\b", "nature"),
    (r"\bsci\.?\b", "science"),
    (r"\bmed\.?\b", "medicine"),
    (r"\bcommun\.?\b", "communications"),
    (r"\bcomput\.?\b", "computer"),
    (r"\bproc\.?\b", "proceedings"),
    (r"\bconf\.?\b", "conference"),
    (r"\btrans\.?\b", "transactions"),
    (r"\bj\.?\b", "journal"),
)
_VENUE_STOPWORDS = frozenset({
    "the", "of", "on", "in", "for", "and", "to", "with", "at", "by", "an", "a",
    "proceedings", "conference", "international", "annual", "meeting", "symposium",
    "workshop", "journal", "transactions", "advances", "ieee", "acm", "volume", "vol",
})


def _venue_content_tokens(venue: str) -> set[str]:
    """Normalizes a venue string into expanded, stopword-filtered content tokens."""
    s = _fold_diacritics_to_ascii(clean_latex_text(venue)).lower()
    s = re.sub(r"\b(?:19|20)\d{2}\b|\b\d+(?:st|nd|rd|th)\b", " ", s)
    for pat, repl in _VENUE_ALIAS_EXPANSIONS:
        s = re.sub(pat, f" {repl} ", s)
    toks = [t for t in re.findall(r"[a-z0-9]{2,}", s) if t not in _VENUE_STOPWORDS and not t.isdigit()]
    return set(toks)


def _machine_learning_venue(venue: str) -> str | None:
    """Disambiguates three venues that lose their distinctions after stopword removal."""
    name = normalize_title(venue)
    for key, pattern in (
        ("icml", r"\bicml\b|\binternational conference on machine learning\b"),
        ("jmlr", r"\bjmlr\b|\b(?:journal|j) (?:of )?machine learning research\b"),
        ("tmlr", r"\btmlr\b|\b(?:transactions|trans) (?:on )?machine learning research\b"),
    ):
        if re.search(pattern, name):
            return key
    return None


def _venues_are_compatible(
    orig_venue: str,
    resolved_venue: str,
    resolved_is_published: bool,
    orig_type: str = "",
) -> bool:
    """Checks whether an input non-preprint venue is consistent with the resolved scholarly venue."""
    clean_orig = orig_venue.strip()
    if not clean_orig or is_preprint_venue(clean_orig):
        return True
    if not resolved_is_published or is_preprint_venue(resolved_venue):
        return False
    if not resolved_venue.strip():
        return orig_type in _PRESERVED_BIB_TYPES
    orig_ml = _machine_learning_venue(clean_orig)
    resolved_ml = _machine_learning_venue(resolved_venue)
    if orig_ml or resolved_ml:
        return orig_ml == resolved_ml
    orig_toks = _venue_content_tokens(clean_orig)
    res_toks = _venue_content_tokens(resolved_venue)
    if not orig_toks or not res_toks:
        return normalize_title(clean_orig) == normalize_title(resolved_venue)
    inter = len(orig_toks & res_toks)
    if inter == 0:
        return False
    union = len(orig_toks | res_toks)
    return (inter / union) >= 0.6 or (len(orig_toks) >= 2 and orig_toks <= res_toks) or (len(res_toks) >= 2 and res_toks <= orig_toks)


def _is_conference_venue(venue: str) -> bool:
    """Classifies conference proceedings vs. journals using strict word boundaries."""
    vlow = venue.lower()
    if _JOURNAL_GUARD_RE.search(vlow) and "proceedings" not in vlow and "conference" not in vlow:
        return False
    return bool(_CONF_VENUE_RE.search(vlow))


def format_canonical_bibtex(
    key: str,
    rec: dict[str, Any],
    orig_entry: Mapping[str, Any] | None = None,
) -> str:
    """Formats a canonical, LaTeX-safe BibTeX entry preserving book/thesis types and pagination."""
    orig_type = str((orig_entry or {}).get("entry_type") or "").lower()
    orig_fields: Mapping[str, str] = (orig_entry or {}).get("fields") or {}  # type: ignore[assignment]
    authors = _escape_bibtex_value(" and ".join(rec.get("authors") or ["Unknown"]))
    raw_title = rec.get("title") or "Untitled"
    orig_title = orig_fields.get("title", "")
    if orig_title and "{" in orig_title and title_similarity(orig_title, raw_title) >= 0.90:
        title = _escape_bibtex_value(orig_title)
    else:
        title = _escape_bibtex_value(raw_title)
    year = str(rec.get("year") or "")
    venue = rec.get("venue") or ""
    if venue and venue == venue.lower():
        venue = venue.title().replace(" Of ", " of ").replace(" In ", " in ").replace(" On ", " on ").replace(" And ", " and ").replace(" For ", " for ")
    venue_esc = _escape_bibtex_value(venue)
    doi = rec.get("doi")
    arxiv_id = rec.get("arxiv_id")
    is_pub = bool(rec.get("is_published_venue"))

    if orig_type in _PRESERVED_BIB_TYPES:
        etype = orig_type
        venue_field = f"  booktitle = {{{venue_esc}}}," if (etype == "incollection" and venue_esc) else ""
    elif is_pub and _is_conference_venue(venue):
        etype = "inproceedings"
        venue_field = f"  booktitle = {{{venue_esc}}},"
    elif is_pub:
        etype = "article"
        venue_field = f"  journal = {{{venue_esc}}},"
    else:
        etype = "misc"
        venue_field = f"  howpublished = {{arXiv preprint arXiv:{arxiv_id}}}," if arxiv_id else ""

    lines = [f"@{etype}{{{key},", f"  title = {{{title}}},", f"  author = {{{authors}}},"]
    if venue_field:
        lines.append(venue_field)
    orig_v_raw = orig_fields.get("journal") or orig_fields.get("booktitle") or ""
    orig_preprint = is_preprint_venue(orig_v_raw)
    same_pub_venue = is_pub and not orig_preprint and _venues_are_compatible(orig_v_raw, venue, is_pub, orig_type)
    for extra_field in ("publisher", "school", "institution", "volume", "number", "pages"):
        if orig_fields.get(extra_field) and (etype in _PRESERVED_BIB_TYPES or same_pub_venue):
            lines.append(f"  {extra_field} = {{{_escape_bibtex_value(orig_fields[extra_field])}}},")
    if year:
        lines.append(f"  year = {{{year}}},")
    if doi:
        lines.append(f"  doi = {{{doi}}},")
    if arxiv_id:
        lines.append(f"  eprint = {{{arxiv_id}}},")
        lines.append("  archivePrefix = {arXiv},")
    if rec.get("url"):
        lines.append(f"  url = {{{rec['url']}}},")
    lines.append("}")
    return "\n".join(lines)


_TEX_INPUT_CMD_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")


def _collect_included_tex_files(entry_file: pathlib.Path, root_dir: pathlib.Path) -> list[pathlib.Path]:
    """Recursively collects `entry_file` and any `\\input{}` / `\\include{}` files confined to `root_dir`."""
    ordered: list[pathlib.Path] = []
    seen: set[pathlib.Path] = set()
    queue: list[pathlib.Path] = [entry_file.resolve()]
    while queue and len(ordered) < 256:
        cur = queue.pop(0)
        if cur in seen or not cur.is_file() or not cur.is_relative_to(root_dir):
            continue
        seen.add(cur)
        ordered.append(cur)
        clean_cur = _strip_tex_line_comments(cur.read_text(encoding="utf-8", errors="ignore"))
        for m_inc in _TEX_INPUT_CMD_RE.finditer(clean_cur):
            rel = m_inc.group(1).strip()
            if not rel or pathlib.Path(rel).is_absolute():
                continue
            for cand in (cur.parent / rel, cur.parent / f"{rel}.tex", root_dir / rel, root_dir / f"{rel}.tex"):
                cand_res = cand.resolve()
                if cand_res.is_relative_to(root_dir) and cand_res.is_file() and cand_res not in seen:
                    queue.append(cand_res)
                    break
    return ordered


def scan_tex_cited_keys(tex_target: str) -> set[str]:
    """Extracts all single- and multi-brace `\\cite*` keys from a `.tex` file (following `\\input`) or directory."""
    p = pathlib.Path(tex_target).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"TeX path does not exist: {p}")
    tex_files = _collect_included_tex_files(p, p.parent.resolve()) if p.is_file() else sorted(p.rglob("*.tex"))
    cited: set[str] = set()
    for tf in tex_files:
        clean_tex = _strip_tex_line_comments(tf.read_text(encoding="utf-8", errors="ignore"))
        cited.update(_extract_cite_keys_from_tex(clean_tex))
    return cited


def _is_usable_resolved_work(rec: Mapping[str, Any] | None) -> bool:
    """Rejects empty/stub metadata records lacking a title or lacking both authors and year."""
    if not rec or not str(rec.get("title") or "").strip():
        return False
    return bool((rec.get("authors") or []) or rec.get("year"))


def _base_arxiv_token(raw_ax: str) -> str:
    """Strips `arXiv:` prefix and trailing `vN` version tag for canonical arXiv comparison."""
    s = re.sub(r"^arxiv:", "", raw_ax.strip(), flags=re.IGNORECASE)
    return re.sub(r"v\d+$", "", s, flags=re.IGNORECASE).lower()


def _verify_secondary_eprint(
    http: CachedHttpClient, explicit_eprint: str, resolved: Mapping[str, Any]
) -> str | None:
    """Verifies `explicit_eprint` when `resolved` was fetched primarily via `explicit_doi`."""
    res_ax = str(resolved.get("arxiv_id") or "")
    if res_ax:
        if _base_arxiv_token(res_ax) == _base_arxiv_token(explicit_eprint):
            return None
        return f"Conflicting arXiv ID ({res_ax})"
    ep_res = resolve_paper(http, explicit_eprint)
    if ep_res is None or not _is_usable_resolved_work(ep_res):
        return f"UNRESOLVED_OR_404_EPRINT ({explicit_eprint})"
    if _records_represent_same_work(resolved, ep_res):
        return None
    return str(ep_res.get("title") or "unrelated eprint")


def _resolve_bib_item_with_guards(
    http: CachedHttpClient, f: Mapping[str, str]
) -> tuple[dict[str, Any] | None, str, str | None, str | None]:
    """Resolves one `.bib` or `--ids` item while catching misdirected DOIs, eprints, and title drift."""
    url_field = f.get("url") or ""
    or_probe = url_field if "openreview.net" in url_field.lower() else None
    explicit_doi = (f.get("doi") or "").strip()
    explicit_eprint = (f.get("eprint") or f.get("arxivid") or "").strip()
    probe = (
        explicit_doi
        or explicit_eprint
        or or_probe
        or f.get("note_query")
        or clean_latex_text(f.get("title") or "")
        or ""
    )
    if not probe:
        return None, "", None, None
    doi_misdirected_title: str | None = None
    eprint_misdirected_title: str | None = None
    raw_res = resolve_paper(http, probe)
    resolved = raw_res if _is_usable_resolved_work(raw_res) else None
    clean_in_title = clean_latex_text(f["title"]) if f.get("title") else ""
    if resolved and clean_in_title:
        sim = title_similarity(clean_in_title, resolved.get("title") or "")
        if explicit_doi and probe == explicit_doi and sim < 0.65:
            doi_misdirected_title = str(resolved.get("title") or "unrelated work")
        elif explicit_eprint and probe == explicit_eprint and sim < 0.65:
            eprint_misdirected_title = str(resolved.get("title") or "unrelated work")
        if sim < 0.65:
            by_title = resolve_paper(http, clean_in_title)
            if _is_usable_resolved_work(by_title) and title_similarity(clean_in_title, (by_title or {}).get("title") or "") >= 0.75:
                resolved = by_title
            elif doi_misdirected_title is None and eprint_misdirected_title is None:
                resolved = None
    elif not resolved and explicit_doi and probe == explicit_doi:
        doi_misdirected_title = f"UNRESOLVED_OR_404_DOI ({explicit_doi})"
        if clean_in_title:
            by_title = resolve_paper(http, clean_in_title)
            if _is_usable_resolved_work(by_title) and title_similarity(clean_in_title, (by_title or {}).get("title") or "") >= 0.75:
                resolved = by_title
    elif not resolved and explicit_eprint and probe == explicit_eprint:
        eprint_misdirected_title = f"UNRESOLVED_OR_404_EPRINT ({explicit_eprint})"
        if clean_in_title:
            by_title = resolve_paper(http, clean_in_title)
            if _is_usable_resolved_work(by_title) and title_similarity(clean_in_title, (by_title or {}).get("title") or "") >= 0.75:
                resolved = by_title
    elif not resolved and clean_in_title:
        by_title = resolve_paper(http, clean_in_title)
        if _is_usable_resolved_work(by_title) and title_similarity(clean_in_title, (by_title or {}).get("title") or "") >= 0.75:
            resolved = by_title
    if resolved and explicit_doi and probe == explicit_doi and explicit_eprint and eprint_misdirected_title is None:
        eprint_misdirected_title = _verify_secondary_eprint(http, explicit_eprint, resolved)
    return resolved, probe, doi_misdirected_title, eprint_misdirected_title


def _classify_bib_entry_status(
    entry: Mapping[str, Any],
    resolved: dict[str, Any],
    is_ret: bool,
    misdirected_info: tuple[str | None, str | None],
    author_mismatch: bool,
    truncated_authors: dict[str, int] | None,
) -> tuple[str, dict[str, int] | None]:
    """Determines verification status and backfile year preservation for a resolved entry."""
    doi_misdirected_title, eprint_misdirected_title = misdirected_info
    f = entry["fields"]
    etype = str(entry.get("entry_type") or "misc").lower()
    orig_venue = f.get("booktitle") or f.get("journal") or ""
    res_venue = str(resolved.get("venue") or "")
    res_is_pub = bool(resolved.get("is_published_venue"))
    res_is_preprint_only = not res_is_pub and (is_preprint_venue(res_venue) or bool(resolved.get("arxiv_id") and not resolved.get("doi")))
    preserved_pub_type = etype in _PRESERVED_BIB_TYPES and not res_is_preprint_only
    orig_was_preprint = not preserved_pub_type and (
        is_preprint_venue(orig_venue) or (etype == "misc" and not orig_venue.strip())
    )
    venue_mismatch = (
        (etype in _PRESERVED_BIB_TYPES and res_is_preprint_only and bool(f.get("publisher") or orig_venue.strip()))
        or (etype not in _PRESERVED_BIB_TYPES and not _venues_are_compatible(orig_venue, res_venue, res_is_pub, etype))
    )
    raw_yr_str = (f.get("year") or "").strip()
    in_years = re.findall(r"\b((?:18|19|20)\d{2})\b", raw_yr_str)
    malformed_year = bool(raw_yr_str and not in_years)
    in_yr_int = int(in_years[0]) if in_years else None
    res_yr_int = int(resolved["year"]) if resolved.get("year") else None
    true_backfile_yr = detect_backfile_true_year(in_yr_int, res_yr_int, resolved.get("doi"))
    backfile_conflict: dict[str, int] | None = None
    if true_backfile_yr is not None and res_yr_int is not None:
        backfile_conflict = {"deposited_year": res_yr_int, "preserved_year": true_backfile_yr}
        resolved["year"] = true_backfile_yr

    eff_res_yr = int(resolved["year"]) if resolved.get("year") else None
    year_gap_ok = True
    if malformed_year or (in_yr_int is not None and in_yr_int < 1900 and (
        _machine_learning_venue(res_venue) or re.search(
            r"\b(?:neurips|nips|iclr|cvpr|iccv|eccv|acl|emnlp|aaai|ijcai|computer science|"
            r"neural information processing systems|learning representations)\b", res_venue, re.IGNORECASE
        )
    )):
        year_gap_ok = False
    elif in_yr_int is not None and eff_res_yr is not None:
        if orig_was_preprint and res_is_pub:
            year_gap_ok = -1 <= (eff_res_yr - in_yr_int) <= 3
        else:
            year_gap_ok = abs(in_yr_int - eff_res_yr) <= 1

    if is_ret:
        status = "RETRACTED_OR_WITHDRAWN"
    elif doi_misdirected_title is not None:
        status = "DOI_TARGET_MISMATCH"
    elif eprint_misdirected_title is not None:
        status = "EPRINT_TARGET_MISMATCH"
    elif author_mismatch:
        status = "METADATA_AUTHOR_MISMATCH"
    elif not year_gap_ok:
        status = "METADATA_YEAR_MISMATCH"
    elif resolved.get("is_rejected_submission") and not orig_was_preprint:
        status = "UNVERIFIED_HALLUCINATION_RISK"
    elif venue_mismatch:
        status = "METADATA_VENUE_MISMATCH"
    elif orig_was_preprint and res_is_pub and f.get("title") and "note_query" not in f:
        status = "UPGRADE_AVAILABLE_TO_PUBLISHED"
    elif truncated_authors is not None:
        status = "TRUNCATED_AUTHOR_LIST"
    elif res_is_pub or preserved_pub_type:
        status = "VERIFIED_PUBLISHED"
    else:
        status = "VERIFIED_PREPRINT"
    return status, backfile_conflict


def _check_bib_author_alignment(
    raw_author_str: str, resolved_authors: Sequence[str]
) -> tuple[bool, dict[str, int] | None]:
    """Checks full input author surname alignment and detects `and others` / truncated BibTeX lists."""
    in_surnames = extract_author_surnames(raw_author_str) if raw_author_str else set()
    res_surnames = extract_author_surnames(list(resolved_authors))
    res_name_blob = " ".join(str(a) for a in resolved_authors)
    res_all_tokens = set(normalize_title(res_name_blob).split()) | set(
        normalize_title(_fold_diacritics_to_ascii(res_name_blob)).split()
    )
    allowed_surnames = res_surnames | {t for t in res_all_tokens if not _CJK_CHAR.search(t)}
    if not in_surnames or not allowed_surnames:
        author_mismatch = False
    elif len(resolved_authors) >= 50:
        author_mismatch = not bool(in_surnames & allowed_surnames)
    else:
        author_mismatch = bool(in_surnames - allowed_surnames)
    bib_author_parts = [
        p.strip()
        for p in re.split(r"\band\b", raw_author_str, flags=re.IGNORECASE)
        if p.strip() and p.strip().lower() not in {"others", "et al", "et al."}
    ]
    has_et_al = bool(re.search(r"\band\s+others\b|\bet\s+al\.?(?:\b|$)", raw_author_str, flags=re.IGNORECASE))
    canon_n = len(resolved_authors)
    is_truncated = bool(
        raw_author_str
        and (
            (has_et_al and canon_n > len(bib_author_parts) >= 1)
            or (canon_n >= 5 and 0 < len(bib_author_parts) < canon_n)
        )
    )
    truncated = {"bib_count": len(bib_author_parts), "canonical_count": canon_n} if is_truncated else None
    return author_mismatch, truncated


def _audit_single_bib_entry(
    http: CachedHttpClient, entry: dict[str, Any]
) -> tuple[str, dict[str, Any], str | None, str | None]:
    """Resolves and audits one BibTeX entry, returning `(status, record, canonical_bib_if_exported, canonical_id)`."""
    key, f = entry["key"], entry["fields"]
    resolved, probe, doi_misdirected_title, eprint_misdirected_title = _resolve_bib_item_with_guards(http, f)
    if not probe:
        return "UNVERIFIED_HALLUCINATION_RISK", {"key": key, "status": "UNVERIFIED_HALLUCINATION_RISK", "reason": "Empty DOI/eprint/title"}, None, None
    if not resolved:
        return (
            "UNVERIFIED_HALLUCINATION_RISK",
            {
                "key": key,
                "status": "UNVERIFIED_HALLUCINATION_RISK",
                "input_title": f.get("title"),
                "input_probe": probe,
                "reason": "No matching scholarly work found across Semantic Scholar, OpenAlex, Crossref, OpenReview, or arXiv.",
            },
            None,
            None,
        )

    resolved = dict(resolved)
    author_mismatch, truncated_authors = _check_bib_author_alignment(
        f.get("author", ""), resolved.get("authors") or []
    )

    cr = check_crossref_integrity(http, resolved["doi"]) if resolved.get("doi") else {}
    is_ret = bool(resolved.get("is_retracted") or cr.get("is_retracted"))
    retraction_checked = bool(cr.get("found") or resolved.get("openalex_retraction_checked"))
    status, backfile_conflict = _classify_bib_entry_status(
        entry, resolved, is_ret, (doi_misdirected_title, eprint_misdirected_title), author_mismatch, truncated_authors
    )

    out_key = key
    if "note_query" in f and resolved.get("authors") and resolved.get("year"):
        first_toks = str(resolved["authors"][0]).split()
        raw_sur = _fold_diacritics_to_ascii(first_toks[-1]) if first_toks else "paper"
        surname = re.sub(r"[^a-zA-Z]", "", raw_sur).lower() or "paper"
        first_word = (normalize_title(resolved.get("title") or "paper").split() or ["paper"])[0]
        out_key = f"{surname}{resolved['year']}{first_word}"

    export_ok = status in _EXPORTABLE_BIB_STATUSES
    canonical_bib = format_canonical_bibtex(out_key, resolved, orig_entry=entry) if export_ok else None
    resolved_clean = {k: v for k, v in resolved.items() if k not in ("referenced_works", "related_works", "abstract")}
    rec = {
        "key": out_key,
        "input_key": key,
        "status": status,
        "exported_to_verified_bib": export_ok,
        "retraction_checked": retraction_checked,
        "warnings": [] if retraction_checked else ["RETRACTION_NOT_CHECKED"],
        "crossref_resolved": bool(cr.get("found")),
        "openalex_retraction_checked": bool(resolved.get("openalex_retraction_checked")),
        "doi_misdirected_to_title": doi_misdirected_title,
        "eprint_misdirected_to_title": eprint_misdirected_title,
        "truncated_author_list": truncated_authors,
        "has_correction": bool(cr.get("has_correction")),
        "backfile_year_conflict": backfile_conflict,
        "crossref_updates": cr.get("updates", []),
        "resolved": resolved_clean,
        "canonical_bibtex": canonical_bib,
    }
    return status, rec, canonical_bib, (resolved["canonical_id"] if export_ok else None)


def _load_bib_items_to_check(
    bib_path: str | None, raw_ids: Sequence[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Loads `.bib` entries and `--ids` queries while detecting empty or truncated `.bib` files."""
    items_to_check: list[dict[str, Any]] = []
    bib_parse_errors: list[str] = []
    if bib_path:
        bpath = pathlib.Path(bib_path).expanduser()
        if not bpath.is_file():
            raise FileNotFoundError(f"BibTeX file not found: {bpath}")
        raw_bib_txt = bpath.read_text(encoding="utf-8", errors="ignore")
        parsed_bib, malformed_count = _parse_bibtex_with_diagnostics(raw_bib_txt)
        if not parsed_bib:
            bib_parse_errors.append("EMPTY_OR_UNPARSEABLE_BIB_FILE")
        elif malformed_count > 0:
            bib_parse_errors.append(
                f"PARTIAL_BIB_PARSE: parsed {len(parsed_bib)} valid @entries; {malformed_count} unclosed or malformed @entry block(s)"
            )
        items_to_check.extend(parsed_bib)
    for rid in raw_ids:
        safe_k = re.sub(r"[^a-zA-Z0-9_]+", "_", rid).strip("_")[:32] or "ref"
        q_kind, _ = classify_identifier(rid)
        fields: dict[str, str] = {"note_query": rid}
        if q_kind == "query":
            fields["title"] = rid
        items_to_check.append({"entry_type": "misc", "key": safe_k, "fields": fields, "raw": ""})
    return items_to_check, bib_parse_errors


def _disambiguate_auto_bib_key(
    entry: Mapping[str, Any],
    rec: dict[str, Any],
    canonical_bib: str | None,
    canon_id: str | None,
    exported_keys: set[str],
    key_to_canonicals: Mapping[str, Sequence[str]],
) -> str | None:
    """Appends `_2`, `_3`, ... when distinct `--ids` queries sanitize to the same auto-key."""
    if (
        canonical_bib is None
        or canon_id is None
        or "note_query" not in entry["fields"]
        or rec["key"] not in exported_keys
        or canon_id in key_to_canonicals.get(rec["key"], ())
    ):
        return canonical_bib
    suffix_n = 2
    base_k = rec["key"]
    while f"{base_k}_{suffix_n}" in exported_keys:
        suffix_n += 1
    new_k = f"{base_k}_{suffix_n}"
    rec["key"] = new_k
    updated = format_canonical_bibtex(new_k, dict(rec["resolved"]), orig_entry=dict(entry))
    rec["canonical_bibtex"] = updated
    return updated


def _build_manuscript_cite_check(
    tex_target: str | None,
    items_to_check: Sequence[Mapping[str, Any]],
    exported_keys: set[str],
    duplicate_work_keys: Mapping[str, list[str]],
    duplicate_bib_keys: Mapping[str, list[str]],
) -> dict[str, Any] | None:
    """Cross-checks `\\cite{}` keys in `tex_target` against verified and input `.bib` keys."""
    if not tex_target:
        return None
    cited_in_tex = scan_tex_cited_keys(tex_target)
    input_keys = {e["key"] for e in items_to_check} | exported_keys
    return {
        "cited_in_tex_count": len(cited_in_tex),
        "undefined_cite_keys_in_tex": sorted(cited_in_tex - input_keys),
        "unverified_or_excluded_cite_keys_in_tex": sorted(cited_in_tex - exported_keys),
        "unused_bib_keys": sorted(exported_keys - cited_in_tex),
        "duplicate_work_keys": dict(duplicate_work_keys),
        "duplicate_bib_keys": dict(duplicate_bib_keys),
    }


def verify_bibliography(
    http: CachedHttpClient,
    bib_path: str | None,
    raw_ids: list[str],
    tex_target: str | None = None,
) -> dict[str, Any]:
    """Verifies `.bib` entries and `--ids` with strict anti-hallucination and `.bib` export gating."""
    items_to_check, bib_parse_errors = _load_bib_items_to_check(bib_path, raw_ids)
    results: list[dict[str, Any]] = []
    verified_bib_blocks: list[str] = []
    exported_keys: set[str] = set()
    counts: Counter[str] = Counter()
    canonical_to_keys: defaultdict[str, list[str]] = defaultdict(list)
    key_to_canonicals: defaultdict[str, list[str]] = defaultdict(list)
    input_bib_key_counts: Counter[str] = Counter(
        e["key"] for e in items_to_check if "note_query" not in e["fields"]
    )

    for entry in items_to_check:
        status, rec, canonical_bib, canon_id = _audit_single_bib_entry(http, entry)
        canonical_bib = _disambiguate_auto_bib_key(
            entry, rec, canonical_bib, canon_id, exported_keys, key_to_canonicals
        )
        counts[status] += 1
        results.append(rec)
        if canonical_bib is not None and canon_id is not None:
            key_to_canonicals[rec["key"]].append(canon_id)
            if rec["key"] not in exported_keys:
                verified_bib_blocks.append(canonical_bib)
                exported_keys.add(rec["key"])
            if rec["key"] not in canonical_to_keys[canon_id]:
                canonical_to_keys[canon_id].append(rec["key"])

    duplicate_work_keys = {cid: ks for cid, ks in canonical_to_keys.items() if len(ks) > 1}
    duplicate_bib_keys = {
        k: sorted(set(cids))
        for k, cids in key_to_canonicals.items()
        if len(set(cids)) > 1 or input_bib_key_counts[k] > 1
    }
    for dup_k in sorted(k for k, cnt in input_bib_key_counts.items() if cnt > 1):
        duplicate_bib_keys.setdefault(dup_k, key_to_canonicals.get(dup_k, []))
    manuscript_check = _build_manuscript_cite_check(
        tex_target, items_to_check, exported_keys, duplicate_work_keys, duplicate_bib_keys
    )
    has_blocking = (
        len(items_to_check) == 0
        or bool(bib_parse_errors)
        or bool(duplicate_bib_keys)
        or any(st not in _EXPORTABLE_BIB_STATUSES for st in counts)
        or bool(manuscript_check and manuscript_check["unverified_or_excluded_cite_keys_in_tex"])
    )
    return {
        "clean": not has_blocking,
        "retraction_unchecked_keys": [r["key"] for r in results if r.get("retraction_checked") is False],
        "bib_parse_errors": bib_parse_errors,
        "summary_counts": dict(counts),
        "total_checked": len(items_to_check),
        "exported_verified_count": len(exported_keys),
        "duplicate_work_keys": duplicate_work_keys,
        "duplicate_bib_keys": duplicate_bib_keys,
        "manuscript_cross_check": manuscript_check,
        "entries": results,
        "verified_bibtex_bundle": "\n\n".join(verified_bib_blocks) + ("\n" if verified_bib_blocks else ""),
    }


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def write_or_print(payload: dict[str, Any], output_path: str | None) -> None:
    """Writes formatted JSON to `output_path` or prints to stdout."""
    formatted = json.dumps(payload, indent=2, ensure_ascii=False)
    if output_path:
        out = pathlib.Path(output_path).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(formatted + "\n", encoding="utf-8")
        logger.info("Wrote JSON output to %s", out)
    else:
        sys.stdout.write(formatted + "\n")


def build_parser() -> argparse.ArgumentParser:
    """Builds top-level CLI parser with 5 subcommands."""
    parser = argparse.ArgumentParser(
        description="Open-stack scholarly graph, citation stance/retraction audit, and .bib verifier."
    )
    parser.add_argument("--no-cache", action="store_true", help="Bypass local SQLite HTTP cache")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("resolve", help="Resolve DOI, arXiv ID, OpenAlex ID, S2 ID, or title query")
    p_res.add_argument("queries", nargs="+", help="One or more paper identifiers or titles")
    p_res.add_argument("--output", "-o", help="Output JSON file path")

    p_lin = sub.add_parser("lineage", help="Build ResearchRabbit/Litmaps-style lineage graph")
    p_lin.add_argument("--seeds", nargs="+", required=True, help="Seed paper IDs or titles")
    p_lin.add_argument("--negatives", nargs="*", default=[], help="Optional negative seed IDs for SPECTER2 filtering")
    p_lin.add_argument("--max-per-group", type=int, default=15, help="Max nodes per group (default: 15)")
    p_lin.add_argument("--output", "-o", required=True, help="Output graph JSON path")

    p_aud = sub.add_parser("citation-audit", help="Scite-style audit of citing contexts, intents, and retractions")
    p_aud.add_argument("paper", help="Target paper DOI, arXiv ID, S2 ID, or title")
    p_aud.add_argument("--max-citing", type=int, default=80, help="Max citing works to inspect (default: 80)")
    p_aud.add_argument("--output", "-o", help="Output audit JSON path")

    p_tex = sub.add_parser("tex-context", help="Extract verbatim \\cite{} sentences from arXiv/local LaTeX")
    p_tex.add_argument("--arxiv", help="arXiv ID (downloads and caches .tar.gz source)")
    p_tex.add_argument("--tex-dir", help="Local unpacked LaTeX directory")
    p_tex.add_argument("--query", "-q", help="Optional keyword/author/citekey filter")
    p_tex.add_argument("--output", "-o", help="Output JSON path")

    p_bib = sub.add_parser("bib-verify", help="Verify .bib file or IDs and export verified canonical BibTeX")
    p_bib.add_argument("--bib", help="Path to input .bib file")
    p_bib.add_argument("--ids", nargs="*", default=[], help="Additional DOIs / arXiv IDs / OpenReview URLs / titles to verify")
    p_bib.add_argument("--tex-dir", help="Optional manuscript .tex file or directory to detect undefined or unverified citations")
    p_bib.add_argument("--output-bib", help="Write verified & upgraded canonical .bib file to this path")
    p_bib.add_argument("--report", "-o", help="Write verification JSON report to this path")
    p_bib.add_argument("--strict", action="store_true", help="Exit 1 if any unverified, mismatched, or retracted citation is found")
    return parser


def _check_bib_paths(args: argparse.Namespace) -> None:
    """Refuses direct, symlink and hard-link aliases before making any requests."""
    inputs = [pathlib.Path(p).expanduser() for p in (args.bib, args.tex_dir) if p]
    for name in (args.output_bib, args.report):
        if not name:
            continue
        output = pathlib.Path(name).expanduser()
        for src in inputs:
            if output.resolve() == src.resolve() or (src.exists() and output.exists() and src.samefile(output)):
                raise ValueError(f"BibTeX inputs and outputs must be distinct: {src} and {output}")
        inputs.append(output)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "bib-verify" and not args.bib and not args.ids:
        parser.error("Provide --bib <file.bib> and/or --ids <id1 ...>")

    try:
        if args.cmd == "bib-verify":
            _check_bib_paths(args)
        with CachedHttpClient(use_cache=not args.no_cache) as http:
            if args.cmd == "resolve":
                resolved = []
                for q in args.queries:
                    r = resolve_paper(http, q)
                    if r:
                        r.pop("referenced_works", None)
                        r.pop("related_works", None)
                    resolved.append({"input": q, "resolved": r})
                unresolved = [row["input"] for row in resolved if row["resolved"] is None]
                write_or_print({"results": resolved, "unresolved_inputs": unresolved}, args.output)
                return 0

            if args.cmd == "lineage":
                flat_seeds = [
                    s.strip()
                    for item in args.seeds
                    for s in (item.split(",") if "," in item and not item.startswith("http") and " " not in item else [item])
                    if s.strip()
                ]
                flat_negs = [
                    s.strip()
                    for item in args.negatives
                    for s in (item.split(",") if "," in item and not item.startswith("http") and " " not in item else [item])
                    if s.strip()
                ]
                graph = build_lineage_graph(http, flat_seeds, flat_negs, max_per_group=args.max_per_group)
                write_or_print(graph, args.output)
                return 0

            if args.cmd == "citation-audit":
                report = audit_paper_citations(http, args.paper, max_citing=args.max_citing)
                write_or_print(report, args.output)
                return 0

            if args.cmd == "tex-context":
                res = extract_tex_citations(http, args.arxiv, args.tex_dir, args.query)
                write_or_print(res, args.output)
                return 0

            rep = verify_bibliography(http, args.bib, args.ids, tex_target=args.tex_dir)
            strict_fail = bool(args.strict and not rep["clean"])
            if rep.get("retraction_unchecked_keys"):
                logger.warning("Retraction status not checked for %d entries", len(rep["retraction_unchecked_keys"]))
            if args.output_bib and not strict_fail:
                out_b = pathlib.Path(args.output_bib).expanduser()
                out_b.parent.mkdir(parents=True, exist_ok=True)
                out_b.write_text(rep["verified_bibtex_bundle"], encoding="utf-8")
                logger.info("Wrote verified BibTeX to %s", out_b)
            write_or_print(rep, args.report)
            return 1 if strict_fail else 0
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
