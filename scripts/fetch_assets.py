"""Fetch every offline asset Elçi needs (Roadmap Step 0.3, D4, D5, D18).

Idempotent: finished assets are skipped, and partial Hugging Face downloads resume.
Standard library only (shells out to `uvx hf`, `git`, `ollama`), so it runs
before any project dependency is installed.

    make fetch-models                       # everything except the optional LLM
    uv run python -m scripts.fetch_assets --only poet_weights,mediapipe_web
    uv run python -m scripts.fetch_assets --skip-train --with-llm
    python -m scripts.fetch_assets --missing-only --only reranker,whisper   # what `make up` runs
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import pickle
import pickletools
import shutil
import subprocess
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

logger = logging.getLogger("fetch_assets")

ROOT = Path(__file__).resolve().parent.parent
POET_REPO = "https://github.com/JulieLascar/PoET.git"
POET_COMMIT = "dca74c30d9d604cb3b92de8fc73ce91484644259"  # pinned (D18)
POET_WEIGHTS_URL = (
    "https://nextcloud.lisn.upsaclay.fr/public.php/dav/files/HzNb5RjLK3WcJKE?accept=zip"
)
HOLISTIC_TASK_URL = (
    "https://storage.googleapis.com/mediapipe-models/holistic_landmarker/"
    "holistic_landmarker/float16/latest/holistic_landmarker.task"
)
OLLAMA_MODEL = "qwen3.5:4b"
DOWNLOAD_TIMEOUT_S = 900
CODE_OPCODES = frozenset(
    {
        "GLOBAL",
        "STACK_GLOBAL",
        "REDUCE",
        "INST",
        "OBJ",
        "NEWOBJ",
        "NEWOBJ_EX",
        "BUILD",
        "EXT1",
        "EXT2",
        "EXT4",
    }
)


@dataclass(frozen=True)
class Options:
    skip_train: bool


@dataclass(frozen=True)
class Asset:
    name: str
    target: str
    fetch: Callable[[Path, Options], None]
    optional: bool = False
    # A file (relative to target) whose presence means the asset is complete. With
    # --missing-only such assets are skipped without touching the network, so `make up`
    # still works in Airplane Mode once everything has been fetched.
    sentinel: str | None = None

    def is_present(self, root: Path) -> bool:
        return self.sentinel is not None and (root / self.target / self.sentinel).exists()


# ---- pure helpers (unit tested) -------------------------------------------------------------


def is_plain_data_pickle(data: bytes) -> bool:
    """True if the pickle only builds plain containers/values, i.e. loading runs no code."""
    return not any(op.name in CODE_OPCODES for op, _, _ in pickletools.genops(data))


def extract_zip_safely(archive: zipfile.ZipFile, destination: Path) -> None:
    """Extract only if *every* member stays inside `destination`; otherwise write nothing."""
    for name in archive.namelist():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(f"unsafe zip member: {name!r}")
    archive.extractall(destination)


def select_assets(only: set[str] | None, with_llm: bool) -> list[Asset]:
    known = {asset.name for asset in ASSETS}
    unknown = (only or set()) - known
    if unknown:
        raise ValueError(f"unknown asset(s): {sorted(unknown)}; choose from {sorted(known)}")
    if only is not None:
        return [asset for asset in ASSETS if asset.name in only]
    return [asset for asset in ASSETS if with_llm or not asset.optional]


# ---- fetchers -------------------------------------------------------------------------------


def _run(*command: str) -> None:
    logger.info("$ %s", " ".join(command))
    subprocess.run(command, check=True)  # noqa: S603 — fixed argv, no shell


def _hf(repo: str, target: Path, *, repo_type: str, include: tuple[str, ...] = ()) -> None:
    command = [
        "uvx",
        "--from",
        "huggingface_hub",
        "hf",
        "download",
        repo,
        "--repo-type",
        repo_type,
        "--local-dir",
        str(target),
    ]
    for pattern in include:
        command += ["--include", pattern]
    _run(*command)


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT_S) as response:  # noqa: S310
        data: bytes = response.read()
    return data


def fetch_autsl(target: Path, options: Options) -> None:
    splits = ("*.csv", "test/*", "val/*") + (() if options.skip_train else ("train/*",))
    for pattern in splits:  # labels and eval splits first; the duplicate AUTSL.zip is skipped
        _hf("aipieces/AUTSL", target, repo_type="dataset", include=(pattern,))


def fetch_poet_source(target: Path, _: Options) -> None:
    if not (target / ".git").exists():
        _run("git", "clone", "--quiet", POET_REPO, str(target))
    _run("git", "-C", str(target), "checkout", "--quiet", POET_COMMIT)


def fetch_poet_weights(target: Path, _: Options) -> None:
    labels_json = target / "AUTSL" / "labels.json"
    if labels_json.exists():
        logger.info("poet_weights: present, skipping")
        return
    extract_zip_safely(zipfile.ZipFile(io.BytesIO(_download(POET_WEIGHTS_URL))), target)
    raw = (target / "AUTSL" / "d_LId2Label.pkl").read_bytes()
    if not is_plain_data_pickle(raw):
        raise RuntimeError("PoET label pickle contains code objects; refusing to load it")
    labels = pickle.loads(raw)  # noqa: S301 — verified above to contain plain data only
    labels_json.write_text(
        json.dumps({str(k): v for k, v in sorted(labels.items())}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


def fetch_mediapipe_web(target: Path, _: Options) -> None:
    wasm_source = ROOT / "frontend" / "node_modules" / "@mediapipe" / "tasks-vision" / "wasm"
    if not wasm_source.exists():
        raise RuntimeError("run `npm ci` in frontend/ first (MediaPipe WASM ships in the package)")
    shutil.copytree(wasm_source, target / "wasm", dirs_exist_ok=True)
    task = target / "holistic_landmarker.task"
    if not task.exists():
        task.write_bytes(_download(HOLISTIC_TASK_URL))


# Safetensors and tokenizer/config only: no pickled pytorch_model.bin, no TF/ONNX/OpenVINO copies.
SAFETENSORS_ONLY = ("*.json", "model.safetensors", "sentencepiece.bpe.model", "1_Pooling/*")


def _hf_model(repo: str, include: tuple[str, ...] = ()) -> Callable[[Path, Options], None]:
    return lambda target, _options: _hf(repo, target, repo_type="model", include=include)


def fetch_ds6(target: Path, _: Options) -> None:
    _hf("nanelimon/complaint-classification-dataset", target, repo_type="dataset")


def fetch_ollama(_target: Path, _: Options) -> None:
    _run("ollama", "pull", OLLAMA_MODEL)


ASSETS: tuple[Asset, ...] = (
    Asset("poet_source", "models/poet/src", fetch_poet_source, sentinel="model.py"),
    Asset("poet_weights", "models/poet", fetch_poet_weights, sentinel="AUTSL/labels.json"),
    Asset(
        "mediapipe_web",
        "frontend/public/mediapipe",
        fetch_mediapipe_web,
        sentinel="holistic_landmarker.task",
    ),
    Asset(
        "embeddings",
        "models/embeddings",
        _hf_model("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", SAFETENSORS_ONLY),
        sentinel="model.safetensors",
    ),
    Asset(
        "reranker",
        "models/reranker",
        _hf_model("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", SAFETENSORS_ONLY),
        sentinel="model.safetensors",
    ),
    Asset(
        "whisper",
        "models/whisper-small",
        _hf_model("Systran/faster-whisper-small"),
        sentinel="model.bin",
    ),
    Asset("ds6", "data/raw/ds6", fetch_ds6, sentinel="Comments.csv"),
    Asset("autsl", "data/raw/autsl", fetch_autsl),
    Asset("ollama_qwen", "-", fetch_ollama, optional=True),
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--only", help="comma-separated asset names")
    parser.add_argument(
        "--skip-train", action="store_true", help="AUTSL without the 19 GB train split"
    )
    parser.add_argument(
        "--with-llm", action="store_true", help="also pull the optional Ollama model"
    )
    parser.add_argument(
        "--missing-only",
        action="store_true",
        help="skip assets whose files are already present (no network for those)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    only = set(args.only.split(",")) if args.only else None
    options = Options(skip_train=args.skip_train)
    for asset in select_assets(only, args.with_llm):
        if args.missing_only and asset.is_present(ROOT):
            logger.info("==> %s: present, skipping", asset.name)
            continue
        target = ROOT / asset.target
        if asset.target != "-":
            target.mkdir(parents=True, exist_ok=True)
        logger.info("==> %s → %s", asset.name, asset.target)
        asset.fetch(target, options)
    logger.info("all requested assets present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
