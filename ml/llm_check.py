"""Measure the optional local LLM on the real model (Roadmap Step 4.5).

For a set of gloss requests and staff replies, runs the same guarded paths the API uses
(`intent_slot.polish`, `simplify.rewrite_reply`) against Ollama and reports latency, how
often the guardrails accepted the model's text, and every output, so the decision to turn
the LLM on for the demo rests on numbers. Writes `ml/reports/llm_check.md`.

    uv run python -m ml.llm_check            # needs `ollama serve` and `ollama pull qwen3.5:4b`
"""

from __future__ import annotations

import argparse
import logging
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from backend.config import Settings
from backend.services.intent_slot import extract, polish
from backend.services.llm_ollama import OllamaClient
from backend.services.municipal_catalog import load_catalog
from backend.services.simplify import load_pictogram_rules, rewrite_reply

REPORT = Path("ml/reports/llm_check.md")
REQUESTS: tuple[tuple[str, ...], ...] = (
    ("CUZDAN", "KIMLIK", "YOK", "DUN"),
    ("ANAHTAR", "YOK", "DUN"),
    ("TELEFON", "YOK", "SAAT"),
    ("MUSLUK", "KOTU", "DUN"),
    ("KALORIFER", "YOK", "GECMIS"),
    ("ISIK", "YOK", "EV"),
    ("YOL", "KOTU", "OKUL"),
    ("KAZA", "TEHLIKE", "KAVSAK"),
    ("KOPEK", "TEHLIKE", "OKUL"),
    ("HASTA", "ACELE", "DOKTOR"),
    ("EV", "YARDIM"),
    ("KOPRU", "PARA"),
    ("KOPRU",),
)
REPLIES: tuple[str, ...] = (
    "Bölgenizde arıza var, akşam 6'ya kadar düzelecek.",
    "Kayıp eşya kaydınızı açtık, kimliğiniz için yarın nüfus müdürlüğüne gitmeniz gerekiyor.",
    "İSKİ ekipleri mahallenize yönlendirildi ama trafik nedeniyle biraz gecikebilirler.",
    "Otobüs durağındaki lamba için bakım ekibi yarın sabah 9'da gelecek.",
    "Talebiniz kaydedildi, sonucu size telefonla bildireceğiz, lütfen bekleyin.",
    "Su faturanızdaki hata için 3 iş günü içinde düzeltme yapılacak.",
)


class _Ping(BaseModel):  # tiny schema for the warm-up call
    ok: bool | None = None


@dataclass(frozen=True)
class Row:
    source: str
    output: str
    used: bool
    error: str | None
    llm_ms: float


def _percentile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def _summary(rows: Sequence[Row], budget_ms: float) -> str:
    times = [row.llm_ms for row in rows]
    used = sum(row.used for row in rows)
    errors = sorted({row.error for row in rows if row.error})
    slow = sum(t > budget_ms for t in times)
    return (
        f"{used}/{len(rows)} accepted · llm_ms p50 {statistics.median(times):.0f}, "
        f"p95 {_percentile(times, 0.95):.0f}, max {max(times):.0f} · "
        f"{slow} over the {budget_ms / 1000:.0f} s API timeout"
        + (f" · fallbacks: {', '.join(errors)}" if errors else "")
    )


def _table(rows: Sequence[Row]) -> list[str]:
    lines = ["| Input | Output shown | LLM used | Fallback | llm_ms |", "|---|---|---|---|---:|"]
    for row in rows:
        output = row.output.replace("|", "/")
        lines.append(
            f"| {row.source} | {output} | {'yes' if row.used else 'no'} | "
            f"{row.error or ''} | {row.llm_ms:.0f} |"
        )
    return lines


def run(settings: Settings, timeout_s: float) -> tuple[list[Row], list[Row], float]:
    catalog = load_catalog(settings.data_dir)
    rules = load_pictogram_rules(settings.data_dir)
    llm = OllamaClient(
        settings.ollama_url, settings.ollama_model, timeout_s=timeout_s, keep_alive="30m"
    )
    try:
        warm = llm.generate("Yalnızca JSON ver.", "Merhaba", _Ping)  # load the weights
        drafts = []
        for glosses in REQUESTS:
            common = extract(glosses, catalog)
            polished, outcome = polish(common, catalog, llm)
            if outcome is None:  # an unclear request never reaches the LLM
                raise ValueError(f"no intent found for {glosses}")
            drafts.append(
                Row(
                    " ".join(glosses),
                    polished.description,
                    outcome.error is None,
                    outcome.error,
                    outcome.llm_ms,
                )
            )
        replies = []
        for text in REPLIES:
            rewrite = rewrite_reply(text, rules, llm)
            replies.append(
                Row(
                    text,
                    " / ".join(rewrite.simplified.sentences),
                    rewrite.used_llm,
                    rewrite.error,
                    rewrite.llm_ms or 0.0,
                )
            )
    finally:
        llm.close()
    return drafts, replies, warm.llm_ms


def render(
    drafts: list[Row], replies: list[Row], warm_ms: float, settings: Settings, timeout_s: float
) -> str:
    budget = settings.ollama_timeout_s * 1000
    return "\n".join(
        [
            "# Local LLM check (Step 4.5)",
            "",
            f"Model `{settings.ollama_model}` via Ollama, CPU, `temperature 0`, thinking off, "
            f"measured with a {timeout_s:.0f} s timeout (the API uses `OLLAMA_TIMEOUT_S` = "
            f"{settings.ollama_timeout_s:.0f} s). First call (loads the weights): "
            f"{warm_ms:.0f} ms. Inputs are hand-written; outputs are the model's, after the "
            "guardrails in `intent_slot.polish` and `simplify.rewrite_reply`. When a guardrail "
            "rejects the text or the call fails, the rule-based text is what is shown.",
            "",
            f"## Draft sentence polishing — {_summary(drafts, budget)}",
            "",
            *_table(drafts),
            "",
            f"## Staff reply rewriting — {_summary(replies, budget)}",
            "",
            *_table(replies),
            "",
        ]
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds per call")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = Settings()
    drafts, replies, warm_ms = run(settings, args.timeout)
    REPORT.write_text(render(drafts, replies, warm_ms, settings, args.timeout), encoding="utf-8")
    logging.getLogger("elci.llm_check").info(
        "drafts: %s\nreplies: %s\nwrote %s",
        _summary(drafts, settings.ollama_timeout_s * 1000),
        _summary(replies, settings.ollama_timeout_s * 1000),
        REPORT,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
