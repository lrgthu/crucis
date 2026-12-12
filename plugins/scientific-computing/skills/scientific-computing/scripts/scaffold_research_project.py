#!/usr/bin/env python3
r"""Scaffolds a reproducible scientific Python project layout.

Implements the directory structure, read-only raw-data separation, provenance
recording, citation metadata, Google-style Ruff linting, and analytical smoke
testing recommended by:
- Wilson et al. (2017), "Good Enough Practices in Scientific Computing"
  (PLOS Comp Biol, 10.1371/journal.pcbi.1005510)
- Wilson et al. (2014), "Best Practices for Scientific Computing"
  (PLOS Biology, 10.1371/journal.pbio.1001745)
- Google Python Style Guide (https://google.github.io/styleguide/pyguide.html)
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import keyword
import os
import pathlib
import re
import sys
import tempfile
from collections.abc import Sequence

_PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_RESERVED_SCI_PACKAGES = frozenset({
    "numpy",
    "scipy",
    "pytest",
    "ruff",
    "matplotlib",
    "torch",
    "jax",
    "pandas",
    "polars",
    "sklearn",
    "scikit_learn",
    "xgboost",
    "lightgbm",
    "h5py",
    "src",
    "scripts",
    "tests",
    "test",
})

_PROVENANCE_TEMPLATE = '''r"""Machine-readable provenance capture for reproducible computational runs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import datetime
import hashlib
import importlib.metadata
import json
import pathlib
import platform
import re
import subprocess
from typing import Any

_NON_SEMANTIC_NAME_RE = re.compile(
    r"^(?:fig(?:ure)?[_-]?\\d+[a-z]?|tab(?:le)?[_-]?\\d+[a-z]?|"
    r"result[_-]?\\d+|output[_-]?\\d+|temp[_-]?\\d+|test_out[_-]?\\d+)"
    r"(?:[_-](?:provenance|trajectory|metrics|summary))?\\.",
    re.IGNORECASE,
)


def sha256_file(path: pathlib.Path) -> str:
    """Computes the hexadecimal SHA-256 digest of a file on disk.

    Args:
        path: Path to an existing input or artifact file.

    Returns:
        64-character lowercase hexadecimal SHA-256 digest.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_state(repo_dir: pathlib.Path | None = None) -> dict[str, Any]:
    """Queries current Git commit SHA and working-tree cleanliness."""
    cwd = repo_dir or pathlib.Path.cwd()
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return {"commit": commit, "dirty": bool(status)}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}


def build_provenance_record(
    *,
    config: Mapping[str, Any],
    seed: int,
    run_name: str = "default_run",
    repo_dir: pathlib.Path | None = None,
    inputs: Sequence[pathlib.Path] = (),
    packages: Sequence[str] = ("numpy",),
    cli_args: Sequence[str] = (),
) -> dict[str, Any]:
    """Builds a provenance dictionary capturing code, environment, seed, and inputs.

    Args:
        config: Serializable parameter dictionary governing the experiment run.
        seed: Explicit integer random seed passed to the local RNG generator.
        run_name: Semantic identifier for this experimental run.
        repo_dir: Repository root directory for querying Git commit/dirty state.
        inputs: Input file paths to hash via SHA-256 (every declared path must exist).
        packages: Installed distribution names whose versions should be recorded.
        cli_args: Command-line argument tokens passed to the driver entrypoint.

    Returns:
        JSON-serializable provenance dictionary.

    Raises:
        FileNotFoundError: If any declared path in `inputs` does not exist.
    """
    pkg_versions: dict[str, str | None] = {}
    for pkg in packages:
        try:
            pkg_versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            pkg_versions[pkg] = None

    input_hashes: dict[str, str] = {}
    for p in inputs:
        if not p.is_file():
            msg = f"Declared provenance input file does not exist: {p}"
            raise FileNotFoundError(msg)
        input_hashes[str(p)] = sha256_file(p)

    return {
        "run_name": run_name,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "git": git_state(repo_dir),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "library_versions": pkg_versions,
        "cli_args": list(cli_args),
        "seed": seed,
        "config": dict(config),
        "input_sha256": input_hashes,
    }


def write_provenance_json(
    output_path: pathlib.Path, record: Mapping[str, Any]
) -> pathlib.Path:
    """Writes a provenance sidecar JSON after verifying semantic naming.

    Args:
        output_path: Target path for the JSON provenance sidecar.
        record: Provenance dictionary produced by build_provenance_record.

    Returns:
        The written output_path.

    Raises:
        ValueError: If output_path uses a numbered placeholder filename.
    """
    probe_name = output_path.name.lstrip(".")
    if _NON_SEMANTIC_NAME_RE.match(probe_name):
        raise ValueError(
            f"Refusing non-semantic filename {output_path.name!r}; name artifacts "
            "by scientific content rather than manuscript order."
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(dict(record), handle, indent=2, sort_keys=True)
        handle.write("\\n")
    return output_path
'''

_CORE_TEMPLATE = '''r"""Core numerical routines with NaN-safe validation and isolated RNG streams."""

from __future__ import annotations

import dataclasses
import math

import numpy as np


@dataclasses.dataclass(frozen=True)
class SimulationConfig:
    """Parameters governing a 1D Ornstein-Uhlenbeck relaxation process.

    Attributes:
        num_steps: Number of discrete integration steps (>= 1).
        dt_seconds: Integration time step in seconds (0 < dt_seconds <= 10.0).
        damping_rate: Relaxation rate lambda in s^-1 (0 <= damping_rate <= 1e3).
        noise_scale: Diffusion amplitude sigma in m * s^-0.5 (>= 0).
    """

    num_steps: int = 100
    dt_seconds: float = 0.01
    damping_rate: float = 0.5
    noise_scale: float = 0.0


def validate_config(config: SimulationConfig) -> None:
    """Validates SimulationConfig preconditions with NaN-safe range checks.

    Args:
        config: Immutable simulation configuration.

    Raises:
        ValueError: If any parameter is negative, out of bounds, or NaN.
    """
    if (isinstance(config.num_steps, bool) or not isinstance(config.num_steps, int)
            or config.num_steps < 1):
        raise ValueError(f"num_steps must be a positive int, got {config.num_steps!r}.")
    if not 0.0 < config.dt_seconds <= 10.0:
        raise ValueError(
            f"dt_seconds must lie in (0.0, 10.0], got {config.dt_seconds!r}."
        )
    if not 0.0 <= config.damping_rate <= 1000.0:
        raise ValueError(
            f"damping_rate must lie in [0.0, 1000.0], got {config.damping_rate!r}."
        )
    if not 0.0 <= config.noise_scale <= 1000.0:
        raise ValueError(
            f"noise_scale must lie in [0.0, 1000.0], got {config.noise_scale!r}."
        )


def simulate_ornstein_uhlenbeck(
    initial_positions_m: np.ndarray,
    config: SimulationConfig,
    *,
    rng: np.random.Generator,
) -> np.ndarray:
    """Integrates exact-step Ornstein-Uhlenbeck paths dx = -lambda x dt + sigma dW.

    Uses the exact Ornstein-Uhlenbeck transition kernel so the deterministic limit
    (sigma = 0) matches x(t) = x(0) * exp(-lambda * t) to machine precision.

    Args:
        initial_positions_m: 1D float array of shape (num_particles,) giving initial
            particle displacements in meters.
        config: Validated time-stepping and physical rate configuration.
        rng: Isolated NumPy Generator instance (e.g., np.random.default_rng(seed)).

    Returns:
        Float64 array of shape (num_steps + 1, num_particles) containing particle
        positions in meters at times t_k = k * dt_seconds.

    Raises:
        ValueError: If initial_positions_m is empty, non-1D, contains non-finite
            values, or if config fails validation.
    """
    validate_config(config)
    state0 = np.asarray(initial_positions_m, dtype=np.float64)
    if state0.ndim != 1 or state0.size == 0:
        raise ValueError(
            f"initial_positions_m must be a non-empty 1D array; got {state0.shape}."
        )
    if not np.all(np.isfinite(state0)):
        raise ValueError("initial_positions_m contains NaN or infinite values.")

    num_particles = state0.shape[0]
    trajectory = np.empty((config.num_steps + 1, num_particles), dtype=np.float64)
    trajectory[0] = state0

    decay = math.exp(-config.damping_rate * config.dt_seconds)
    if config.noise_scale == 0.0:
        std_step = 0.0
    elif config.damping_rate == 0.0:
        std_step = config.noise_scale * math.sqrt(config.dt_seconds)
    else:
        stationary_var = -math.expm1(-2.0 * config.damping_rate * config.dt_seconds)
        std_step = config.noise_scale * math.sqrt(
            stationary_var / (2.0 * config.damping_rate)
        )

    for step in range(config.num_steps):
        if std_step > 0.0:
            noise = rng.normal(loc=0.0, scale=std_step, size=num_particles)
        else:
            noise = 0.0
        trajectory[step + 1] = decay * trajectory[step] + noise

    return trajectory
'''

_DRIVER_TEMPLATE = '''#!/usr/bin/env python3
r"""End-to-end driver script producing tidy CSV results and a provenance sidecar."""

# __PEP723_OPEN__
# requires-python = __PYTHON_REQ__
# dependencies = [
#   "numpy>=1.26",
# ]
# __PEP723_CLOSE__

from __future__ import annotations

import argparse
from collections.abc import Sequence
import csv
import dataclasses
import hashlib
import json
import os
import pathlib
import sys
import time

import numpy as np

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from __PKG_NAME__ import core  # noqa: E402
from __PKG_NAME__ import provenance  # noqa: E402


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parses CLI options so experiments never require commenting out code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="Explicit RNG seed.")
    parser.add_argument("--num-steps", type=int, default=100, help="Time steps.")
    parser.add_argument("--dt-seconds", type=float, default=0.02, help="Step size (s).")
    parser.add_argument(
        "--damping-rate", type=float, default=0.5, help="Relaxation rate (s^-1)."
    )
    parser.add_argument(
        "--noise-scale", type=float, default=0.05, help="Noise amplitude (m*s^-0.5)."
    )
    parser.add_argument(
        "--output-dir",
        type=pathlib.Path,
        default=_REPO_ROOT / "results" / "intermediate",
        help="Destination directory for tidy outputs and provenance JSON.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Executes simulation and writes tidy CSV + provenance JSON sidecar."""
    args = parse_args(argv)
    out_dir = args.output_dir.expanduser().resolve()
    raw_dir = (_REPO_ROOT / "data" / "raw").resolve()
    if out_dir == raw_dir or out_dir.is_relative_to(raw_dir):
        msg = f"Refusing output inside immutable data/raw: {out_dir}\\n"
        sys.stderr.write(msg)
        return 2
    cfg = core.SimulationConfig(
        num_steps=args.num_steps,
        dt_seconds=args.dt_seconds,
        damping_rate=args.damping_rate,
        noise_scale=args.noise_scale,
    )
    rng = np.random.default_rng(args.seed)
    init_pos = np.array([-1.0, 0.0, 1.5], dtype=np.float64)
    traj = core.simulate_ornstein_uhlenbeck(init_pos, cfg, rng=rng)

    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_dict = dataclasses.asdict(cfg)
    cfg_digest = hashlib.sha256(
        json.dumps(cfg_dict, sort_keys=True).encode("utf-8")
    ).hexdigest()[:8]
    stem = f"ornstein_uhlenbeck_seed{args.seed}_{cfg_digest}"
    csv_path = out_dir / f"{stem}_trajectory.csv"
    prov_path = out_dir / f"{stem}_provenance.json"
    unique_tag = f"{os.getpid()}_{time.time_ns()}"
    tmp_csv = out_dir / f".{stem}_trajectory.csv.{unique_tag}.tmp"
    tmp_prov = out_dir / f".{stem}_provenance.json.{unique_tag}.tmp"
    try:
        with tmp_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["step", "time_s", "particle_id", "position_m"])
            for step_idx in range(traj.shape[0]):
                time_s = step_idx * cfg.dt_seconds
                for pid in range(traj.shape[1]):
                    writer.writerow(
                        [step_idx, f"{time_s:.12g}", pid, f"{traj[step_idx, pid]:.12g}"]
                    )
        raw_cli = list(sys.argv[1:]) if argv is None else list(argv)
        prov_record = provenance.build_provenance_record(
            config=cfg_dict,
            seed=args.seed,
            run_name=stem,
            repo_dir=_REPO_ROOT,
            cli_args=raw_cli,
        )
        provenance.write_provenance_json(tmp_prov, prov_record)
        tmp_csv.replace(csv_path)
        tmp_prov.replace(prov_path)
    finally:
        for leftover in (tmp_csv, tmp_prov):
            if leftover.exists():
                leftover.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

_SMOKE_TESTS_TEMPLATE = '''r"""Analytical, invariance, precondition, and smoke tests.

Target package: __PKG_NAME__.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import numpy as np
import pytest

from __PKG_NAME__ import core

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("steps", [True, 1.5])
def test_step_count_requires_an_integer(steps) -> None:
    with pytest.raises(ValueError):
        core.validate_config(core.SimulationConfig(num_steps=steps))


def test_deterministic_limit_matches_closed_form_exponential() -> None:
    cfg = core.SimulationConfig(
        num_steps=50, dt_seconds=0.05, damping_rate=0.8, noise_scale=0.0
    )
    x0 = np.array([-2.0, 0.5, 3.0])
    traj = core.simulate_ornstein_uhlenbeck(x0, cfg, rng=np.random.default_rng(0))
    times = np.arange(cfg.num_steps + 1)[:, None] * cfg.dt_seconds
    expected = x0[None, :] * np.exp(-cfg.damping_rate * times)
    np.testing.assert_allclose(traj, expected, rtol=1e-12, atol=1e-12)


def test_zero_damping_zero_noise_conserves_initial_position() -> None:
    cfg = core.SimulationConfig(
        num_steps=25, dt_seconds=0.1, damping_rate=0.0, noise_scale=0.0
    )
    x0 = np.array([1.25, -4.5])
    traj = core.simulate_ornstein_uhlenbeck(x0, cfg, rng=np.random.default_rng(7))
    np.testing.assert_allclose(traj[-1], x0, rtol=0.0, atol=1e-15)


@pytest.mark.parametrize(
    "bad_dt",
    [0.0, -0.01, 25.0, float("nan"), float("inf")],
)
def test_nan_and_out_of_range_parameters_raise_value_error(bad_dt: float) -> None:
    cfg = core.SimulationConfig(dt_seconds=bad_dt)
    with pytest.raises(ValueError, match="dt_seconds"):
        core.simulate_ornstein_uhlenbeck(
            np.array([1.0]), cfg, rng=np.random.default_rng(0)
        )


def test_isolated_rng_reproducibility_and_seed_sensitivity() -> None:
    cfg = core.SimulationConfig(num_steps=30, noise_scale=0.4)
    x0 = np.array([0.0, 1.0])
    run_a = core.simulate_ornstein_uhlenbeck(x0, cfg, rng=np.random.default_rng(123))
    run_b = core.simulate_ornstein_uhlenbeck(x0, cfg, rng=np.random.default_rng(123))
    run_c = core.simulate_ornstein_uhlenbeck(x0, cfg, rng=np.random.default_rng(124))
    np.testing.assert_allclose(run_a, run_b, rtol=0.0, atol=0.0)
    assert not np.allclose(run_a, run_c)


def test_pipeline_cli_smoke_writes_tidy_csv_and_provenance(
    tmp_path: pathlib.Path,
) -> None:
    script = _REPO_ROOT / "scripts" / "run_pipeline.py"
    subprocess.run(
        [
            sys.executable,
            str(script),
            "--num-steps",
            "10",
            "--seed",
            "99",
            "--output-dir",
            str(tmp_path),
        ],
        check=True,
    )
    csv_files = sorted(tmp_path.glob("ornstein_uhlenbeck_seed99_*_trajectory.csv"))
    prov_files = sorted(tmp_path.glob("ornstein_uhlenbeck_seed99_*_provenance.json"))
    assert len(csv_files) == 1
    assert len(prov_files) == 1
    meta = json.loads(prov_files[0].read_text(encoding="utf-8"))
    assert meta["seed"] == 99
    assert meta["config"]["num_steps"] == 10
    assert "--seed" in meta["cli_args"]

    # Distinct damping_rate with same seed writes a distinct artifact pair
    subprocess.run(
        [
            sys.executable,
            str(script),
            "--num-steps",
            "10",
            "--damping-rate",
            "1.25",
            "--seed",
            "99",
            "--output-dir",
            str(tmp_path),
        ],
        check=True,
    )
    assert len(list(tmp_path.glob("*_trajectory.csv"))) == 2
'''


@dataclasses.dataclass(frozen=True)
class ScaffoldSpec:
    """Configuration for a scaffolded scientific Python repository.

    Attributes:
        project_dir: Root directory to create or populate.
        dist_name: Distribution name in kebab-case for pyproject.toml.
        pkg_name: Importable Python package name in snake_case under src/.
        author: Primary author or research group name.
        license_id: SPDX license identifier ('MIT', 'BSD-3-Clause', 'Apache-2.0').
        python_req: Minimum Python version specifier (e.g., '>=3.11').
    """

    project_dir: pathlib.Path
    dist_name: str
    pkg_name: str
    author: str
    license_id: str
    python_req: str


def derive_package_name(raw_name: str) -> str:
    """Normalizes a directory or project label into a valid Python snake_case identifier.

    Args:
        raw_name: Raw user-supplied package or directory name.

    Returns:
        Normalized snake_case Python package name.

    Raises:
        ValueError: If raw_name cannot be normalized into a valid identifier.
    """
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", raw_name.strip().lower()).strip("_")
    if cleaned and cleaned[0].isdigit():
        cleaned = f"proj_{cleaned}"
    stdlib_mods = getattr(sys, "stdlib_module_names", frozenset())
    if (
        not _PACKAGE_RE.match(cleaned)
        or keyword.iskeyword(cleaned)
        or cleaned in stdlib_mods
        or cleaned in _RESERVED_SCI_PACKAGES
    ):
        raise ValueError(
            f"Cannot derive a valid non-reserved snake_case Python package name from {raw_name!r}."
        )
    return cleaned


def render_license(license_id: str, author: str, year: int) -> str:
    """Renders standard open-source license text for the scaffolded repository."""
    if license_id == "MIT":
        return (
            f"MIT License\n\nCopyright (c) {year} {author}\n\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
            'of this software and associated documentation files (the "Software"), to deal\n'
            "in the Software without restriction, including without limitation the rights\n"
            "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
            "copies of the Software, and to permit persons to whom the Software is\n"
            "furnished to do so, subject to the following conditions:\n\n"
            "The above copyright notice and this permission notice shall be included in all\n"
            "copies or substantial portions of the Software.\n\n"
            'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n'
            "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
            "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
            "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
            "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
            "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
            "SOFTWARE.\n"
        )
    if license_id == "BSD-3-Clause":
        return (
            f"BSD 3-Clause License\n\nCopyright (c) {year}, {author}\n\n"
            "Redistribution and use in source and binary forms, with or without\n"
            "modification, are permitted provided that the following conditions are met:\n\n"
            "1. Redistributions of source code must retain the above copyright notice, this\n"
            "   list of conditions and the following disclaimer.\n\n"
            "2. Redistributions in binary form must reproduce the above copyright notice,\n"
            "   this list of conditions and the following disclaimer in the documentation\n"
            "   and/or other materials provided with the distribution.\n\n"
            "3. Neither the name of the copyright holder nor the names of its\n"
            "   contributors may be used to endorse or promote products derived from\n"
            "   this software without specific prior written permission.\n\n"
            'THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"\n'
            "AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE\n"
            "IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE\n"
            "DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE\n"
            "FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL\n"
            "DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR\n"
            "SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER\n"
            "CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,\n"
            "OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE\n"
            "OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.\n"
        )
    return (
        "                                 Apache License\n"
        "                           Version 2.0, January 2004\n"
        "                        http://www.apache.org/licenses/LICENSE-2.0\n\n"
        f"Copyright {year} {author}\n\n"
        'Licensed under the Apache License, Version 2.0 (the "License");\n'
        "you may not use this file except in compliance with the License.\n"
        "You may obtain a copy of the License at\n\n"
        "    http://www.apache.org/licenses/LICENSE-2.0\n\n"
        "Unless required by applicable law or agreed to in writing, software\n"
        'distributed under the License is distributed on an "AS IS" BASIS,\n'
        "WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.\n"
        "See the License for the specific language governing permissions and\n"
        "limitations under the License.\n"
    )


def _toml_basic_string(val: str) -> str:
    """Serializes `val` as a TOML v1.0 basic string (never emitting UTF-16 surrogates)."""
    esc_map = {
        "\\": "\\\\",
        '"': '\\"',
        "\b": "\\b",
        "\t": "\\t",
        "\n": "\\n",
        "\f": "\\f",
        "\r": "\\r",
    }
    out = ['"']
    for ch in val:
        if ch in esc_map:
            out.append(esc_map[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def render_pyproject(spec: ScaffoldSpec) -> str:
    """Renders pyproject.toml with src-layout, pytest, and Google-docstring Ruff rules."""
    author_toml = _toml_basic_string(spec.author)
    return f"""[build-system]
requires = ["hatchling>=1.24"]
build-backend = "hatchling.build"

[project]
name = {_toml_basic_string(spec.dist_name)}
version = "0.1.0"
description = "Reproducible scientific computing pipeline and core library."
readme = "README.md"
requires-python = {_toml_basic_string(spec.python_req)}
license = {{text = {_toml_basic_string(spec.license_id)}}}
authors = [{{name = {author_toml}}}]
dependencies = [
  "numpy>=1.26",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.0",
  "ruff>=0.6",
]

[tool.hatch.build.targets.wheel]
packages = ["src/{spec.pkg_name}"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
addopts = "-ra -q"

[tool.ruff]
line-length = 88
src = ["src", "scripts", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "N", "D", "NPY", "RUF"]
ignore = ["UP017"]

[tool.ruff.lint.isort]
force-single-line = true
force-sort-within-sections = true
single-line-exclusions = ["typing", "collections.abc", "pathlib"]

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.ruff.lint.per-file-ignores]
"tests/*" = ["D"]
"""


def _render_docs_map(spec: ScaffoldSpec, today: datetime.date) -> dict[str, str]:
    """Builds root documentation, metadata, and directory placeholder files."""
    return {
        "pyproject.toml": render_pyproject(spec),
        "LICENSE": render_license(spec.license_id, spec.author, today.year),
        "CITATION.cff": (
            "cff-version: 1.2.0\n"
            'message: "If you use this software, please cite it using this metadata."\n'
            f"title: {json.dumps(spec.dist_name, ensure_ascii=False)}\nversion: 0.1.0\n"
            f"date-released: {today.isoformat()}\nlicense: {spec.license_id}\n"
            f"authors:\n  - name: {json.dumps(spec.author, ensure_ascii=False)}\n"
        ),
        ".gitignore": (
            "__pycache__/\n*.py[cod]\n.venv/\ndist/\nbuild/\n*.egg-info/\n"
            ".pytest_cache/\n.ruff_cache/\n.env\n.env.*\n*.pem\n*.key\n"
            "*.h5\n*.hdf5\n*.parquet\n*.npz\n*.pt\n*.safetensors\n"
            "results/intermediate/*\n!results/intermediate/.gitkeep\n"
        ),
        "README.md": (
            f"# {spec.dist_name}\n\n"
            "Reproducible scientific Python project structured following Wilson et al. "
            "(2014, 2017) and the Google Python Style Guide.\n\n"
            "## Quickstart\n\n```bash\n"
            "uv run --with pytest --with numpy pytest\n"
            "uv run scripts/run_pipeline.py --seed 42\n```\n"
        ),
        "CONTRIBUTING.md": (
            "# Contributing\n\n"
            "1. Keep `data/raw/` strictly read-only (`chmod a-w`).\n"
            "2. Place reusable scientific code in `src/`, not inside notebooks.\n"
            "3. Follow Google Python Style (`uv run --with ruff ruff check`).\n"
            "4. Add a `pytest` regression or invariant test for every bug or feature.\n"
        ),
        "data/raw/README.md": (
            "# Raw Data Directory (Read-Only)\n\n"
            "Store immutable original datasets here (`chmod a-w data/raw/*`).\n"
            "Record download URLs, access dates, licenses, and SHA-256 checksums.\n"
        ),
        "data/processed/.gitkeep": "",
        "results/intermediate/.gitkeep": "",
        "results/figures/.gitkeep": "",
        "results/tables/.gitkeep": "",
        "doc/manuscript/.gitkeep": "",
        "tests/fixtures/.gitkeep": "",
        "doc/notebook.md": (
            f"# Computational Research & Decision Log — {spec.dist_name}\n\n"
            "Record hypothesis-changing observations here (`Prior H1/H2` | `Run Provenance` | `Verdict: Confirmed / Refuted / Exploratory Post-Hoc` | `Next Decision`).\n\n"
            f"## {today.isoformat()}\n- Initialized reproducible project scaffold.\n"
        ),
        "doc/CHANGELOG.md": "# Changelog\n\n## [0.1.0] - Initial Scaffold\n",
    }


def build_file_map(spec: ScaffoldSpec) -> dict[str, str]:
    """Assembles relative file paths and text contents for the new repository."""
    files = _render_docs_map(spec, datetime.date.today())
    files.update({
        f"src/{spec.pkg_name}/__init__.py": (
            f'r"""Core scientific library for {spec.dist_name}."""\n\n'
            '__version__ = "0.1.0"\n'
        ),
        f"src/{spec.pkg_name}/provenance.py": _PROVENANCE_TEMPLATE,
        f"src/{spec.pkg_name}/core.py": _CORE_TEMPLATE,
        "scripts/run_pipeline.py": (
            _DRIVER_TEMPLATE.replace("__PKG_NAME__", spec.pkg_name)
            .replace("__PYTHON_REQ__", _toml_basic_string(spec.python_req))
            .replace("__PEP723_OPEN__", "/// script")
            .replace("__PEP723_CLOSE__", "///")
        ),
        "tests/test_smoke.py": _SMOKE_TESTS_TEMPLATE.replace(
            "__PKG_NAME__", spec.pkg_name
        ),
    })
    return files


def _resolve_confined_dest(project_root: pathlib.Path, rel_path: str) -> pathlib.Path:
    """Ensures every scaffold destination resolves strictly inside `project_root` (no symlink escape)."""
    rel = pathlib.Path(rel_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Unsafe scaffold relative path: {rel_path!r}")
    cur = project_root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"Refusing to traverse symlink inside scaffold target: {cur}")
    resolved = (project_root / rel).resolve()
    if resolved == project_root or not resolved.is_relative_to(project_root):
        raise ValueError(f"Blocked scaffold write outside {project_root}: {rel_path!r}")
    return project_root / rel


def scaffold_project(spec: ScaffoldSpec, *, force: bool = False) -> list[pathlib.Path]:
    """Writes all scaffold files to disk safely.

    Args:
        spec: Validated ScaffoldSpec describing target directory and naming.
        force: Whether to overwrite existing files in spec.project_dir.

    Returns:
        Sorted list of created file paths.

    Raises:
        FileExistsError: If a target file already exists and force is False.
        ValueError: If any intermediate path traverses a symlink outside `project_dir`.
    """
    root = spec.project_dir.expanduser()
    if root.is_symlink():
        raise ValueError(f"Refusing to scaffold a symlinked project: {root}")
    project_root = root.resolve()
    files = build_file_map(spec)
    targets = {rel: _resolve_confined_dest(project_root, rel) for rel in sorted(files)}
    if not force:
        collisions = [dest for dest in targets.values() if dest.exists()]
        if collisions:
            joined = ", ".join(str(p) for p in collisions[:3])
            raise FileExistsError(
                f"Refusing to overwrite existing files ({joined}); pass --force to overwrite."
            )

    written: list[pathlib.Path] = []
    for rel_path, dest in targets.items():
        if dest.exists() and dest.is_dir():
            raise IsADirectoryError(f"Refusing to overwrite directory with file: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        mode = 0o644
        if rel_path.startswith("scripts/") and rel_path.endswith(".py"):
            mode = 0o755
        elif rel_path.startswith("data/raw/"):
            mode = 0o444
        with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
            temp_file = pathlib.Path(stage) / dest.name
            temp_file.write_text(files[rel_path], encoding="utf-8")
            temp_file.chmod(mode)
            if force:
                os.replace(temp_file, dest)
            else:
                os.link(temp_file, dest)
        written.append(dest)
    return written


def build_parser() -> argparse.ArgumentParser:
    """Parses command-line arguments for scaffold_research_project."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project_dir",
        type=pathlib.Path,
        help="Target directory for the new scientific Python project.",
    )
    parser.add_argument(
        "--name",
        default=None,
        help="Importable snake_case package name (defaults to normalized project_dir name).",
    )
    parser.add_argument(
        "--author",
        default="Research Team",
        help="Author or lab name for LICENSE, pyproject.toml, and CITATION.cff.",
    )
    parser.add_argument(
        "--license",
        dest="license_id",
        choices=("MIT", "BSD-3-Clause", "Apache-2.0"),
        default="MIT",
        help="Open-source license to generate (default: MIT).",
    )
    parser.add_argument(
        "--python",
        dest="python_req",
        default=">=3.10",
        help="Python version constraint for pyproject.toml (default: '>=3.10').",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing scaffold files if present.",
    )
    return parser


def parse_cli(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command line arguments."""
    return build_parser().parse_args(argv)


_PY_SPEC_CLAUSE_RE = re.compile(
    r"^(>=|<=|==|!=|~=|>|<)\s*(\d+)(?:\.(\d+))?(?:\.(\d+|\*))?$"
)


def _sanitize_author_name(raw_author: str) -> str:
    """Strips control/newline characters from `--author` and enforces non-empty value."""
    cleaned = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", raw_author).strip()
    if not cleaned:
        raise ValueError("author must be a non-empty single-line string.")
    return cleaned


def _validate_python_req(python_req: str) -> str:
    """Validates PEP 440 `requires-python` clauses and enforces Python >= 3.10 compatibility."""
    clean = python_req.strip()
    if not clean:
        raise ValueError("python_req must be non-empty (e.g. '>=3.10').")
    clauses = [c.strip() for c in clean.split(",")]
    if any(not c for c in clauses):
        raise ValueError(f"Malformed requires-python specifier: {python_req!r}.")
    # Intersect stable Python releases as half-open (major, minor, patch)
    # intervals. Ordered exclusions can advance the first possible release.
    lower = (0, 0, 0)
    upper = None
    excluded = []
    for clause in clauses:
        match = _PY_SPEC_CLAUSE_RE.fullmatch(clause)
        if not match:
            raise ValueError(f"Invalid PEP 440 requires-python clause: {clause!r}")
        op, major, minor, patch = match.groups()
        wildcard = patch == "*"
        if (wildcard and op not in {"==", "!="}) or (op == "~=" and minor is None):
            raise ValueError(f"Invalid PEP 440 requires-python clause: {clause!r}")
        a, b, c = int(major), int(minor or 0), int(patch or 0) if not wildcard else 0
        start = (a, b, c)
        end = (a, b + 1, 0) if wildcard else (a, b, c + 1)
        if op == "!=":
            excluded.append((start, end))
            continue
        if op in {">", ">=", "==", "~="}:
            lower = max(lower, end if op == ">" else start)
        if op in {"<", "<=", "==", "~="}:
            limit = start if op == "<" else end
            if op == "~=":
                limit = (a + 1, 0, 0) if patch is None else (a, b + 1, 0)
            upper = limit if upper is None else min(limit, upper)
    for start, end in sorted(excluded):
        if start <= lower < end:
            lower = end
    if lower < (3, 10, 0) or (upper is not None and lower >= upper):
        raise ValueError(f"Expected a nonempty Python >= 3.10 release range: {python_req!r}")
    return ", ".join(clauses)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_cli(argv)
    try:
        python_req = _validate_python_req(args.python_req)
        author = _sanitize_author_name(args.author)
        project_dir = args.project_dir.expanduser().absolute()
        pkg_name = derive_package_name(args.name or project_dir.name)
        dist_name = pkg_name.replace("_", "-")
        spec = ScaffoldSpec(
            project_dir=project_dir,
            dist_name=dist_name,
            pkg_name=pkg_name,
            author=author,
            license_id=args.license_id,
            python_req=python_req,
        )
        written = scaffold_project(spec, force=args.force)
    except (ValueError, FileExistsError, IsADirectoryError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    summary = {
        "project_dir": str(project_dir),
        "dist_name": dist_name,
        "package_name": pkg_name,
        "files_created": len(written),
    }
    sys.stdout.write(json.dumps(summary, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
