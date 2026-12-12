"""Aggregates per-component status into the health/offline-readiness report."""

from collections.abc import Mapping

from backend.schemas.health import ComponentState, HealthResponse

__all__ = [
    "OPTIONAL_COMPONENTS",
    "REQUIRED_COMPONENTS",
    "ComponentState",
    "build_health",
    "initial_components",
]

# P0 components: the demo is only offline-ready when all of these are loaded.
REQUIRED_COMPONENTS: frozenset[str] = frozenset(
    {"slr_model", "ds6_classifier", "rag_hybrid_reranker", "cag_cache", "sqlite"}
)
# P1/P2 components: reported, but never block offline readiness.
OPTIONAL_COMPONENTS: frozenset[str] = frozenset({"whisper", "ollama_qwen35"})


def initial_components(*, ollama_enabled: bool = False) -> dict[str, ComponentState]:
    """Component states at startup, before any model has been loaded."""
    states = {name: ComponentState.NOT_LOADED for name in REQUIRED_COMPONENTS | OPTIONAL_COMPONENTS}
    if not ollama_enabled:
        states["ollama_qwen35"] = ComponentState.DISABLED
    return states


def build_health(components: Mapping[str, ComponentState]) -> HealthResponse:
    """Build the health report. Unknown names are ignored; missing ones count as not loaded."""
    known = sorted(REQUIRED_COMPONENTS | OPTIONAL_COMPONENTS)
    merged = {name: components.get(name, ComponentState.NOT_LOADED) for name in known}
    offline_ready = all(merged[name] == ComponentState.READY for name in REQUIRED_COMPONENTS)
    return HealthResponse(status="ok", offline_ready=offline_ready, components=merged)
