"""The real local model behind the LLM guardrails (slow; skipped without Ollama + the model).

Checks that the model answers in schema and that what reaches the screen keeps the facts. It
uses a generous timeout on purpose: whether answers fit `OLLAMA_TIMEOUT_S` depends on the
hardware, and `ml/llm_check.py` measures that (on a CPU-only laptop they do not; ROADMAP D22).
"""

import httpx
import pytest

from backend.config import Settings
from backend.services.intent_slot import extract, polish
from backend.services.llm_ollama import OllamaClient
from backend.services.municipal_catalog import load_catalog
from backend.services.simplify import load_pictogram_rules, rewrite_reply

SETTINGS = Settings()
LIVE_TIMEOUT_S = 60.0


def _model_ready() -> bool:
    try:
        tags = httpx.get(f"{SETTINGS.ollama_url}/api/tags", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return False
    return SETTINGS.ollama_model in {item.get("name") for item in tags.get("models", [])}


pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not _model_ready(), reason="Ollama or the model is not available"),
]


@pytest.fixture(scope="module")
def llm() -> OllamaClient:
    client = OllamaClient(
        SETTINGS.ollama_url,
        SETTINGS.ollama_model,
        timeout_s=LIVE_TIMEOUT_S,
        keep_alive="30m",
    )
    client.warm_up()
    return client


def test_the_demo_request_is_polished_or_safely_kept(llm: OllamaClient) -> None:
    catalog = load_catalog(SETTINGS.data_dir)
    common = extract(["CUZDAN", "KIMLIK", "YOK", "DUN"], catalog)

    polished, outcome = polish(common, catalog, llm)

    assert outcome is not None
    assert outcome.error in (None, "guardrail"), outcome.error  # answered, and in schema
    if outcome.error is None:
        assert polished.description != common.description
        assert "cüzdan" in polished.description.lower()


def test_a_staff_reply_is_rewritten_or_safely_kept(llm: OllamaClient) -> None:
    rules = load_pictogram_rules(SETTINGS.data_dir)

    rewrite = rewrite_reply("Bölgenizde arıza var, akşam 6'ya kadar düzelecek.", rules, llm)

    assert rewrite.error in (None, "guardrail"), rewrite.error
    assert rewrite.simplified.pictograms == ("fault", "clock")
    assert any("6" in sentence for sentence in rewrite.simplified.sentences)
