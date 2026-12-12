"""Unit tests for health aggregation logic (Roadmap Step 0.7)."""

import pytest

from backend.services.health import (
    OPTIONAL_COMPONENTS,
    REQUIRED_COMPONENTS,
    ComponentState,
    build_health,
    initial_components,
)


def _all_required_ready() -> dict[str, ComponentState]:
    return {name: ComponentState.READY for name in REQUIRED_COMPONENTS}


def test_offline_ready_when_all_required_components_ready() -> None:
    components = {**initial_components(), **_all_required_ready()}

    health = build_health(components)

    assert health.offline_ready is True


def test_optional_components_do_not_block_offline_ready() -> None:
    components = {
        **_all_required_ready(),
        **{name: ComponentState.DISABLED for name in OPTIONAL_COMPONENTS},
    }

    health = build_health(components)

    assert health.offline_ready is True


@pytest.mark.parametrize("state", [ComponentState.NOT_LOADED, ComponentState.ERROR])
def test_not_offline_ready_when_any_required_component_unavailable(
    state: ComponentState,
) -> None:
    components = {**initial_components(), **_all_required_ready(), "sqlite": state}

    health = build_health(components)

    assert health.offline_ready is False


def test_missing_required_component_counts_as_not_ready() -> None:
    components = _all_required_ready()
    del components["slr_model"]

    health = build_health(components)

    assert health.offline_ready is False
    assert health.components["slr_model"] == ComponentState.NOT_LOADED


def test_build_health_does_not_mutate_input() -> None:
    components = _all_required_ready()
    snapshot = dict(components)

    build_health(components)

    assert components == snapshot
