"""Tests for the offline asset fetcher; network and subprocesses are stubbed (Step 0.3, D18)."""

import io
import json
import pickle
import zipfile
from pathlib import Path

import pytest

from scripts import fetch_assets
from scripts.fetch_assets import (
    ASSETS,
    extract_zip_safely,
    is_plain_data_pickle,
    select_assets,
)

OPTIONS = fetch_assets.Options(skip_train=True)


class _Exploit:
    def __reduce__(self) -> tuple[object, tuple[str]]:
        return (print, ("pwned",))


def test_plain_dict_pickle_is_accepted() -> None:
    assert is_plain_data_pickle(pickle.dumps({0: "sister", 1: "hurry"}))


def test_pickle_that_calls_code_is_refused() -> None:
    assert not is_plain_data_pickle(pickle.dumps(_Exploit()))


def test_default_selection_excludes_optional_llm() -> None:
    names = {asset.name for asset in select_assets(only=None, with_llm=False)}

    assert "ollama_qwen" not in names
    assert {"poet_source", "poet_weights", "mediapipe_web", "autsl"} <= names


def test_with_llm_adds_ollama() -> None:
    names = {asset.name for asset in select_assets(only=None, with_llm=True)}

    assert "ollama_qwen" in names


def test_only_filters_by_name() -> None:
    selected = select_assets(only={"poet_weights"}, with_llm=False)

    assert [asset.name for asset in selected] == ["poet_weights"]


def test_unknown_asset_name_is_an_error() -> None:
    with pytest.raises(ValueError, match="nope"):
        select_assets(only={"nope"}, with_llm=False)


def test_asset_names_are_unique() -> None:
    names = [asset.name for asset in ASSETS]

    assert len(names) == len(set(names))


def _zip_with(names: list[str]) -> zipfile.ZipFile:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, b"x")
    return zipfile.ZipFile(io.BytesIO(buffer.getvalue()))


def test_zip_extraction_writes_safe_members(tmp_path: Path) -> None:
    extract_zip_safely(_zip_with(["AUTSL/a.pth", "AUTSL/b.pkl"]), tmp_path)

    assert (tmp_path / "AUTSL" / "a.pth").read_bytes() == b"x"


@pytest.mark.parametrize("bad", ["../escape.txt", "/etc/passwd", "AUTSL/../../x"])
def test_zip_extraction_refuses_path_traversal(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="unsafe"):
        extract_zip_safely(_zip_with(["AUTSL/ok.pth", bad]), tmp_path)

    assert not (tmp_path / "AUTSL" / "ok.pth").exists()  # nothing written on refusal


# ---- fetchers, with the network and subprocesses stubbed out ---------------------------------


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    recorded: list[tuple[str, ...]] = []
    monkeypatch.setattr(fetch_assets, "_run", lambda *command: recorded.append(command))
    return recorded


def _weights_zip(labels_pickle: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("AUTSL/AUTSL_PoET.pth", b"weights")
        archive.writestr("AUTSL/d_LId2Label.pkl", labels_pickle)
    return buffer.getvalue()


def test_autsl_fetches_labels_and_eval_splits_before_train(
    tmp_path: Path, commands: list[tuple[str, ...]]
) -> None:
    fetch_assets.fetch_autsl(tmp_path, fetch_assets.Options(skip_train=False))

    includes = [command[command.index("--include") + 1] for command in commands]
    assert includes == ["*.csv", "test/*", "val/*", "train/*"]


def test_autsl_can_skip_the_train_split(tmp_path: Path, commands: list[tuple[str, ...]]) -> None:
    fetch_assets.fetch_autsl(tmp_path, fetch_assets.Options(skip_train=True))

    assert not any("train/*" in command for command in commands)


def test_poet_source_is_cloned_once_and_pinned(
    tmp_path: Path, commands: list[tuple[str, ...]]
) -> None:
    fetch_assets.fetch_poet_source(tmp_path, OPTIONS)
    (tmp_path / ".git").mkdir()
    fetch_assets.fetch_poet_source(tmp_path, OPTIONS)

    assert sum("clone" in command for command in commands) == 1
    assert commands[-1][-1] == fetch_assets.POET_COMMIT


def test_poet_weights_unpack_and_labels_become_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = _weights_zip(pickle.dumps({0: "abla", 46: "cuzdan"}))
    monkeypatch.setattr(fetch_assets, "_download", lambda _url: payload)

    fetch_assets.fetch_poet_weights(tmp_path, OPTIONS)

    labels = json.loads((tmp_path / "AUTSL" / "labels.json").read_text(encoding="utf-8"))
    assert labels == {"0": "abla", "46": "cuzdan"}
    assert (tmp_path / "AUTSL" / "AUTSL_PoET.pth").exists()


def test_poet_weights_with_code_in_label_pickle_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        fetch_assets, "_download", lambda _url: _weights_zip(pickle.dumps(_Exploit()))
    )

    with pytest.raises(RuntimeError, match="code"):
        fetch_assets.fetch_poet_weights(tmp_path, OPTIONS)

    assert not (tmp_path / "AUTSL" / "labels.json").exists()


def test_poet_weights_are_not_downloaded_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "AUTSL").mkdir()
    (tmp_path / "AUTSL" / "labels.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(fetch_assets, "_download", lambda _url: pytest.fail("downloaded again"))

    fetch_assets.fetch_poet_weights(tmp_path, OPTIONS)


def test_mediapipe_web_requires_installed_frontend_packages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch_assets, "ROOT", tmp_path)

    with pytest.raises(RuntimeError, match="npm ci"):
        fetch_assets.fetch_mediapipe_web(tmp_path / "out", OPTIONS)


def test_mediapipe_web_copies_wasm_and_downloads_model_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wasm = tmp_path / "frontend" / "node_modules" / "@mediapipe" / "tasks-vision" / "wasm"
    wasm.mkdir(parents=True)
    (wasm / "vision_wasm_internal.wasm").write_bytes(b"\0asm")
    downloads: list[str] = []
    monkeypatch.setattr(fetch_assets, "ROOT", tmp_path)

    def fake_download(url: str) -> bytes:
        downloads.append(url)
        return b"task"

    monkeypatch.setattr(fetch_assets, "_download", fake_download)
    target = tmp_path / "public"

    fetch_assets.fetch_mediapipe_web(target, OPTIONS)
    fetch_assets.fetch_mediapipe_web(target, OPTIONS)

    assert (target / "wasm" / "vision_wasm_internal.wasm").read_bytes() == b"\0asm"
    assert (target / "holistic_landmarker.task").read_bytes() == b"task"
    assert downloads == [fetch_assets.HOLISTIC_TASK_URL]


def test_main_runs_only_the_requested_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetched: list[str] = []
    fake = fetch_assets.Asset(
        "poet_weights", "models/poet", lambda target, _o: fetched.append(target.name)
    )
    monkeypatch.setattr(fetch_assets, "ASSETS", (fake,))
    monkeypatch.setattr(fetch_assets, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["fetch_assets", "--only", "poet_weights"])

    assert fetch_assets.main() == 0
    assert fetched == ["poet"]


@pytest.mark.parametrize("name", ["embeddings", "reranker"])
def test_text_models_download_safetensors_only(
    tmp_path: Path, commands: list[tuple[str, ...]], name: str
) -> None:
    asset = next(a for a in fetch_assets.ASSETS if a.name == name)

    asset.fetch(tmp_path, fetch_assets.Options(skip_train=False))

    [command] = commands
    includes = [command[i + 1] for i, arg in enumerate(command) if arg == "--include"]
    assert "model.safetensors" in includes
    assert not any(".bin" in pattern or pattern in {"*", "*.*"} for pattern in includes)


def test_missing_only_skips_assets_that_are_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetched: list[str] = []

    def record(target: Path, _o: fetch_assets.Options) -> None:
        fetched.append(target.name)

    present = fetch_assets.Asset(
        "reranker", "models/reranker", record, sentinel="model.safetensors"
    )
    missing = fetch_assets.Asset("whisper", "models/whisper-small", record, sentinel="model.bin")
    (tmp_path / "models" / "reranker").mkdir(parents=True)
    (tmp_path / "models" / "reranker" / "model.safetensors").write_bytes(b"w")
    monkeypatch.setattr(fetch_assets, "ASSETS", (present, missing))
    monkeypatch.setattr(fetch_assets, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["fetch_assets", "--missing-only"])

    assert fetch_assets.main() == 0
    assert fetched == ["whisper-small"]


def test_runtime_assets_have_a_sentinel() -> None:
    runtime = {"poet_source", "poet_weights", "mediapipe_web", "embeddings", "reranker", "whisper"}

    assert all(a.sentinel for a in ASSETS if a.name in runtime)
