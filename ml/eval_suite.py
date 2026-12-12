"""Run the evaluation suite and store snapshots for the dashboard (Roadmap Step 5.1, FR-010).

Scores sign recognition (`ml/eval_slr.py`), the text classifiers and routing
(`ml/eval_ds6.py`) and retrieval (`ml/eval_rag.py`) with the models the backend serves,
writes one row per part to `eval_snapshots`, and renders `ml/reports/eval_suite.md` from
the latest snapshot of every model.

    make eval                       # everything (a few minutes on CPU)
    make eval ARGS="--only rag"     # one or more parts
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Callable, Sequence
from pathlib import Path

from backend.config import Settings, get_settings
from backend.db.metrics_repository import insert_snapshot, latest_snapshots
from backend.db.sqlite import init_db
from backend.schemas.metrics import Snapshot
from backend.services.municipal_catalog import MunicipalCatalog, load_catalog
from ml import eval_ds6, eval_rag, eval_slr
from ml.eval_report import render_report

logger = logging.getLogger("elci.eval")
REPORT = Path("ml/reports/eval_suite.md")
Runner = Callable[[Settings, MunicipalCatalog], Snapshot]
PARTS: dict[str, tuple[str, Runner]] = {
    "slr": (eval_slr.MODEL_NAME, eval_slr.evaluate),
    "ds6": (eval_ds6.MODEL_NAME, eval_ds6.evaluate),
    "rag": (eval_rag.MODEL_NAME, eval_rag.evaluate),
}


def run(parts: Sequence[str], settings: Settings, database: Path) -> list[int]:
    catalog = load_catalog(settings.data_dir)
    init_db(database)
    stored = []
    for part in parts:
        model_name, evaluate = PARTS[part]
        logger.info("evaluating %s", part)
        stored.append(insert_snapshot(database, model_name, evaluate(settings, catalog)))
    return stored


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", choices=sorted(PARTS), default=list(PARTS))
    parser.add_argument("--database", type=Path, help="SQLite file (default: DATABASE_PATH)")
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = get_settings()
    database = args.database or settings.database_path
    run(args.only, settings, database)
    args.report.write_text(render_report(latest_snapshots(database)), encoding="utf-8")
    logger.info("stored %s in %s; wrote %s", ", ".join(args.only), database, args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
