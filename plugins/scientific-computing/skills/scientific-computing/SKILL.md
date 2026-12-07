---
name: scientific-computing
description: >-
  Reproducible scientific computing, research data/repo engineering, numerical
  verification, and Google-style Python skill (Wilson et al. 2014, 2017; Google
  Python Style Guide). Use when scaffolding research repos, organizing datasets,
  writing/reviewing Python simulation, statistical, or ML research code, or
  designing analytical/invariant tests.
---

# Scientific Computing & Google-Style Python Engineering Skill (Stage 2)

> **Core Premise**: Scientific software is **experimental apparatus**—built for human working memory, calibrated against analytical invariants and exact random/prior floors, automated with provenance sidecars, and styled consistently so bugs cannot hide *(Wilson et al., 2014, `10.1371/journal.pbio.1001745`; Wilson et al., 2017, `10.1371/journal.pcbi.1005510`; Google Python Style Guide)*.

## Task Routing & Bundled CLIs

| Task | Reference to Read | CLI Command (`<SKILL_DIR>/scripts/`) |
| :--- | :--- | :--- |
| **Repo layout, Tidy Data & provenance** | [project-data-and-reproducibility.md](./references/project-data-and-reproducibility.md) | `uv run "<SKILL_DIR>/scripts/scaffold_research_project.py" <dir> --name <pkg>` |
| **Google Python Style & `NaN`-safe APIs** | [google-python-scientific-style.md](./references/google-python-scientific-style.md) | `uv run "<SKILL_DIR>/scripts/audit_scientific_python.py" <py_or_dir> --strict` |
| **Oracles, conditioning, floors & profiling** | [testing-profiling-and-numerical-rigor.md](./references/testing-profiling-and-numerical-rigor.md) | `uv run pytest -v` |

---

## Mandatory 5-Phase Workflow

### Phase 1: Data Immutability, Layout & Domain Preflight (`Wilson 2017 §1–4`)
1. **Separate `data/raw/`, `src/<pkg>/`, `scripts/`, & `results/`**:
   - Keep `data/raw/` strictly **read-only**; script transformations into `data/processed/` or `results/` using open **Tidy Data** (`CSV`/`Parquet`/`JSON`/`HDF5`, explicit `NaN`/`NA` instead of `-99`, units separated from numbers).
   - Keep reusable algorithms in `src/<pkg>/` and CLI entrypoints in `scripts/` (`def main() -> int:` under `if __name__ == "__main__":`). Toggle experiments via typed CLI flags or `@dataclass(frozen=True)` configs—never by commenting/uncommenting code.
2. **Domain & Memory Preflight**:
   - **Neuroscience / Brain / NeuroAI / BCI**: Query `neuroscience-datasets` (`query_kb.py --pitfalls --show-cards`, when installed) before writing splitters or evaluators to lock canonical holdout splits, stimulus alignment, and noise-ceiling formulas.
   - **Streaming Over Eager Materialization**: Prefer lazy operators, chunked reductions, or `mmap_mode="r"` / HDF5 / Zarr readers over loading multi-split `float64` cohorts into workstation RAM.

### Phase 2: Cognitive Chunking & Google-Style Scientific Python (`Google §2–3`)
1. **Working-Memory Bounds**: Keep functions single-purpose (`<= 65` executable lines, `<= 7` parameters; group solver/experiment settings into `@dataclass(frozen=True)` objects). Reuse vetted libraries (`numpy`, `scipy`, `torch`, `jax`, `scikit-learn`).
2. **Google Style Rules Enforced by `audit_scientific_python.py`**:
   - **Imports & State**: Module-only absolute imports (`import numpy as np`; symbol imports permitted only from `typing`, `collections.abc`, and `pathlib`). Zero mutable module globals or mutable defaults (`items=None`, never `items=[]`).
   - **`NaN`-Safe Preconditions**: Validate public boundaries with negated comparisons `if not lo <= x <= hi: raise ValueError(f"... {x=!r}")` (catches `NaN`s and survives `python -O`; never use `assert` for input validation or bare `except:`).
   - **Array Truthiness & Resources**: Test `x is None` and `arr.size == 0` / `tensor.numel() == 0` (never `if not arr:`); close files, `h5py.File`, and Matplotlib figures (`with ...` / `plt.close(fig)`).
   - **Docstrings**: Include Google `Args: / Returns: / Raises:` specifying **shapes, dtypes, and units** on array-accepting functions; cite the paper equation when using single-letter math symbols (§3.16.5).

### Phase 3: Numerical Conditioning, Isolated RNGs & Provenance (`Wilson 2014 §2, §5`)
1. **Isolated Seeded RNGs**: Thread explicit `np.random.default_rng(seed)` (`.spawn()` for workers) or `torch.Generator` / `jax.random.key(seed)`—never global `random.seed` / `np.random.seed`.
2. **Conditioning**: Use `linalg.solve` / `cho_solve` (never `inv(A) @ b`), `logsumexp` / `log1p` / `expm1`, and `float64` accumulators for large reductions.
3. **Provenance Sidecars**: Write a `*_provenance.json` sidecar (git commit + dirty flag, CLI args, seed, versions, input SHA-256) alongside semantic output filenames (`spectral_loss_sweep.json`, never `result1.json`).

### Phase 4: Analytical Oracles, Random/0-Param Floors & Scale Symmetry
1. **3-Layer `pytest` Suite**: Test *(a) closed-form analytical limits*, *(b) conservation/equivariance/finiteness invariants* (`assert_allclose(..., rtol, atol)`, never float `==`), and *(c) a `<5s` synthetic end-to-end smoke test* (plus single-batch overfit for ML models). Turn every bug into a regression test first.
2. **Benchmark Validity Gates**:
   - Emit **Exact Uniform Random expectation** (tie-averaged analytical formula) and **0-parameter priors** in evaluation JSONs; check feature `n_unique > 1` and `IQR` per stratum so clamped features (`n_unique == 1`) cannot masquerade as learned signal.
   - Equalize `t=0` dispersion/entropy before sharing temperatures or thresholds across objectives with distinct ranges (`[0, 1]` vs. `[0, \infty)`), and name JSON keys after exact math operators (`mean_clipped_ratio`, never overclaimed construct labels).
3. **Static Audit Gate**: Run `audit_scientific_python.py <target> --strict` and resolve all findings.

### Phase 5: Profile Before Optimizing & Downstream Handoff
1. Profile bottlenecks first (`cProfile` / `pyinstrument` / `torch.profiler`), retain the readable implementation in `tests/` as a **reference oracle**, and verify vectorized/JIT kernels via `assert_allclose`.
2. Feed provenance-stamped `results/` outputs directly into `scientific-figures` and `scientific-writing` (`compile_manuscript_metrics.py`).
