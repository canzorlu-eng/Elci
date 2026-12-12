"""Step 5.4 latency check: the timing loop and the report, against a fake API."""

import json

import httpx
import pytest

from ml.latency_check import BUDGET_MS, DRAFT_GLOSSES, Run, measure, render_report

FRAMES: dict[str, list[dict[str, object]]] = {"cuzdan": [{"pose": []}], "kimlik": [{"pose": []}]}


def _fake_api(seen: list[tuple[str, dict[str, object]]]) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((request.url.path, body))
        if request.url.path.endswith("/sign/recognize"):
            return httpx.Response(200, json={"latency_ms": {"slr_ms": 4.0}})
        return httpx.Response(200, json={"latency_ms": {"orchestrator_ms": 80.0, "rag_ms": 60.0}})

    return httpx.Client(base_url="http://api.test/api/v1", transport=httpx.MockTransport(handle))


def test_each_run_recognizes_one_sign_then_drafts_the_request_without_the_llm() -> None:
    seen: list[tuple[str, dict[str, object]]] = []

    warmup, timed = measure(_fake_api(seen), FRAMES, runs=3, warmup=1)

    assert (len(warmup), len(timed)) == (1, 3)
    paths = [path for path, _ in seen]
    assert paths == ["/api/v1/sign/recognize", "/api/v1/requests/draft"] * 4
    recognize, draft = seen[0][1], seen[1][1]
    assert recognize["frames"] == FRAMES["cuzdan"]
    assert draft == {
        "session_id": recognize["session_id"],
        "glosses": list(DRAFT_GLOSSES),
        "use_llm": False,
    }
    assert seen[2][1]["frames"] == FRAMES["kimlik"]  # fixtures take turns
    assert {run.slr_ms for run in timed} == {4.0}
    assert all(run.total_ms == run.recognize_ms + run.draft_ms for run in timed)


def test_an_api_error_stops_the_check() -> None:
    client = httpx.Client(
        base_url="http://api.test",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(503, json={"error_code": "SLR_NOT_READY"})
        ),
    )

    with pytest.raises(httpx.HTTPStatusError):
        measure(client, FRAMES, runs=1, warmup=0)


def _run(total: float) -> Run:
    return Run(
        recognize_ms=total * 0.2,
        draft_ms=total * 0.8,
        slr_ms=3.0,
        orchestrator_ms=70.0,
        rag_ms=60.0,
    )


def test_report_gives_the_chain_percentiles_and_the_verdict() -> None:
    cold = [_run(900.0)]
    warm = [_run(100.0 + i) for i in range(20)]

    report = render_report(cold, warm, machine="test CPU")

    assert "test CPU" in report
    assert "| Sign + draft (client) | 110 ms | 118 ms | 119 ms |" in report
    assert f"within the {BUDGET_MS:.0f} ms budget" in report
    assert "First call after start-up: 900 ms" in report


def test_report_says_when_the_budget_is_missed() -> None:
    report = render_report([_run(2000.0)], [_run(1600.0)] * 5, machine="slow CPU")

    assert f"over the {BUDGET_MS:.0f} ms budget" in report
