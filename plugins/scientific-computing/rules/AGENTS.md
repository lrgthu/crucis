# Global Scientific Computing & Python Engineering Rules (Wilson et al. 2014, 2017 · Google Python Style)

## 1. Scope Gate (Research Code, Pipelines, & Data Only; Pure Prose & Ops Exempt)

- **GATE C — Scientific Software, Research Pipelines, ML/Simulation Code, & Data Analysis (`scientific-computing`)**:
  Whenever **any** research task involves **scaffolding a research codebase, writing/refactoring/reviewing Python numerical, statistical, simulation, data-processing, or ML/AI experiment code, designing scientific tests, or organizing research datasets and provenance pipelines**:
  - You **MUST** read `scientific-computing` (`skills/scientific-computing/SKILL.md` + task-relevant `references/*.md`) and propagate these standards to subagents/workflows. On neuroscience/NeuroAI/BCI datasets, query `neuroscience-datasets` (`query_kb.py`) first for canonical splits and noise-ceiling formulas.
- **EXPLICIT EXEMPTION**: Pure manuscript prose editing (`scientific-writing`), bibliography lookups (`research-literature`), and non-research ops/infra tweaks are **exempt**.

---

## 2. Core Non-Negotiable Scientific Computing Guardrails

1. **Immutable Raw Data, Tidy Structure, & Provenance (Wilson et al. 2014, 2017)**:
   - Keep `data/raw/` strictly **immutable** (`0444` raw files, zero in-place overwrites); script transformations into `data/processed/` or `results/` using open Tidy Data formats (`CSV`/`Parquet`/`JSON`/`HDF5`, explicit `NA`/`NaN`, `1 col = 1 var`, `1 row = 1 obs`).
   - Use **semantic, config-disambiguated filenames** (`spectral_loss_sweep.csv`, never `result1.csv`), write `*_provenance.json` sidecars (git commit/dirty, CLI args, seed, versions, input hashes), and never commit secrets, PII, or `>100 MB` binaries.
2. **Modularity & DRY (Wilson 2017 · Google §3.17–3.18)**:
   - Keep functions single-purpose ($\le 65$ executable lines, $\le 7$ args or `@dataclass(frozen=True)` config), separate library logic (`src/<pkg>/`) from CLI drivers (`scripts/` with `def main() -> int:` under `if __name__ == "__main__":`), and toggle runs via CLI flags/configs.
3. **Google Python Style for Scientific Computing (`pyguide`)**:
   - **Imports & State**: Module-only absolute imports for OS, data, and scientific libraries (`import numpy as np`; symbol imports allowed for `typing`, `typing_extensions`, `collections.abc`, `pathlib`, and `dataclasses`); ban mutable globals and mutable defaults (`items=None`).
   - **`NaN`-Safe Preconditions, Truthiness, & Resources**: Validate public inputs via negated bounds `if not lo <= p <= hi: raise ValueError(...)` (never `assert` or bare `except:`); check `x is None` and `arr.size == 0` / `tensor.numel() == 0`; close files/`h5py.File`/figures (`with` / `plt.close`); write Google docstrings with **shapes, dtypes, and units**.
4. **Calibration, Analytical Floors, Scale Symmetry, & Isolated RNGs (Wilson 2014)**:
   - Thread explicit `np.random.default_rng(seed)`, assert floats via `allclose(..., rtol, atol)`, check stratum non-degeneracy (`n_unique > 1` and `IQR`) + **Exact Uniform Random & 0-Param Prior floors**, equalize `t=0` cross-objective dispersion/temperature scales, name JSON keys after exact math operators, and verify via `pytest` + `audit_scientific_python.py`.
