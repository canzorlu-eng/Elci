"""Runtime settings, loaded from environment variables and `.env` (Roadmap D9)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Probability = Annotated[float, Field(ge=0.0, le=1.0)]


class Settings(BaseSettings):
    """Immutable application settings. Every tunable value lives here, not in code."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    api_prefix: str = "/api/v1"
    kiosk_point: str = "beyaz_masa_pilot_1"

    # 3-tier confidence policy (docs/API_SPEC.md §2)
    slr_confident_min: Probability = 0.75
    slr_margin_min: Probability = 0.20
    slr_reject_below: Probability = 0.25
    # Out-of-vocabulary floor (D19): reject when the unmasked probability inside the
    # vocabulary is below this, however confident the masked answer looks.
    slr_vocab_mass_min: Probability = 0.10

    # Municipal RAG (Roadmap Step 3.6)
    rag_candidates: Annotated[int, Field(ge=1, le=50)] = 10
    rag_rerank_parents: Annotated[int, Field(ge=1, le=20)] = 3
    rag_top_k: Annotated[int, Field(ge=1, le=10)] = 3
    rag_rrf_k: Annotated[int, Field(ge=1)] = 60
    rag_rerank_enabled: bool = True

    # Category classifier (Step 3.3): used only for requests no intent was found for
    ds6_min_confidence: Probability = 0.5

    # Local storage (all offline)
    data_dir: Path = Path("data")
    # SLR vocabulary in data_dir: vocab_ibb.json (49 İBB signs) or vocab_autsl226.json (all AUTSL)
    vocabulary_file: Annotated[str, Field(pattern=r"^[\w.-]+\.json$")] = "vocab_autsl226.json"
    models_dir: Path = Path("models")
    database_path: Path = Path("data/elci.db")

    # Staff replies (Phase 4, D11/D13/D21): audio caps, in-memory reply lifetime
    speech_max_bytes: Annotated[int, Field(ge=1)] = 6_000_000
    speech_max_seconds: Annotated[float, Field(gt=0, le=120)] = 30.0
    speech_reply_ttl_s: Annotated[float, Field(gt=0)] = 900.0
    speech_max_replies: Annotated[int, Field(ge=1, le=100)] = 10

    # Optional components
    whisper_enabled: bool = True
    ollama_enabled: bool = False
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_timeout_s: Annotated[float, Field(gt=0, le=30)] = 3.0  # PRD: < 4 s with the LLM on
    ollama_keep_alive: str = "30m"  # keep the model in RAM between requests

    @model_validator(mode="after")
    def _check_threshold_order(self) -> Self:
        if self.slr_reject_below >= self.slr_confident_min:
            raise ValueError("slr_reject_below must be lower than slr_confident_min")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Settings singleton for the running app; tests build `Settings` directly."""
    return Settings()
