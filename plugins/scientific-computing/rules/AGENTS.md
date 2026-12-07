# Global Scientific Computing & Python Engineering Rules (Wilson et al. 2014, 2017 · Google Python Style)

## 1. Scope Gate (Research Code, Pipelines, & Data Only; Pure Prose & Ops Exempt)

- **GATE C — Scientific Software, Research Pipelines, ML/Simulation Code, & Data Analysis (`scientific-computing`)**:
  Whenever **any** research task involves **scaffolding a research codebase, writing/refactoring/reviewing Python numerical, statistical, simulation, data-processing, or ML/AI experiment code, designing scientific tests, or organizing research datasets and provenance pipelines**:
  - You **MUST** read `scientific-computing` (`skills/scientific-computing/SKILL.md` + relevant `references/*.md`) and propagate these standards to delegated subagents/workflows. If the dataset is in neuroscience/NeuroAI/BCI, also query `neuroscience-datasets` (`query_kb.py`) first for canonical splits and noise-ceiling formulas.
- **EXPLICIT EXEMPTION**: Pure manuscript prose editing (`scientific-writing`), bibliography lookups (`research-literature`), and non-research ops/infra tweaks are **exempt**.

---

## 2. Core Non-Negotiable Scientific Computing & Python Guardrails

1. **Immutable Raw Data, Tidy Structure, & Provenance (Wilson et al. 2014, 2017)**:
   - Keep `data/raw/` strictly **read-only**; script transformations into `data/processed/` or `results/` using open formats (`CSV`/`Parquet`/`JSON`/`HDF5`), explicit `NA`/`NaN` (ban `-99`/`999`), and **Tidy Data** (`1 col = 1 var`, `1 row = 1 obs`, units separated).
   - Use **semantic filenames** (`spectral_loss_sweep.csv`, **never** `result1.csv` or `fig_3a.png`), record `*_provenance.json` sidecars (git SHA, CLI args/config, RNG seed, versions, input hashes), and never commit secrets, PII, or `>100 MB` binaries.
2. **Modularity, Cognitive Chunking, & DRY (Wilson 2017 · Google §3.17–3.18)**:
   - Decompose into single-purpose functions ($\le 40\text{–}60$ lines, $\le 6$ args or frozen `@dataclass` config), separate reusable library guts (`src/<pkg>/`) from CLI drivers (`scripts/` with `def main() -> None:` under `if __name__ == "__main__":`), toggle experiments via CLI flags/configs (never comment/uncomment blocks), and reuse vetted numerical libraries.
3. **Google Python Style for Scientific Computing (`pyguide`)**:
   - **Imports & State**: Module-only absolute imports (`import numpy as np`; ban symbol/relative/wildcard imports except `typing` & `collections.abc`); ban mutable globals and mutable defaults (`items=None`, never `items=[]`).
   - **`NaN`-Safe Preconditions, Truthiness, & Resources**: Validate public inputs via negated bounds `if not 0.0 <= p <= 1.0: raise ValueError(...)` (catches `NaN`s and survives `python -O`; never use `assert` for input validation or bare `except:`). Check `x is None` and `arr.size == 0` / `tensor.numel() == 0` (never `if not arr:`). Close files/`h5py.File`/figures (`with ...` / `plt.close(fig)`), use `%`-pattern `logger.info`, and write Google `Args:/Returns:/Raises:` docstrings with **shapes, dtypes, and units** (§3.16.5 math symbols require citing the paper equation).
4. **Calibration, Analytical Floors, Scale Symmetry, & Isolated RNGs (Wilson 2014)**:
   - Pass explicit seeded RNGs (`np.random.default_rng(seed)`), assert floats via `allclose(..., rtol, atol)` (never `==`), verify `IQR > 0` per stratum + **Exact Uniform Random & 0-Param Prior floors**, standardize cross-objective temperatures/thresholds (`t=0` scale symmetry), name JSON keys after exact math operators, and profile before vectorizing/JIT-compiling (`pytest` + `audit_scientific_python.py`).
