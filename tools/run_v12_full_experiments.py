"""Run the complete V12 acceleration-learning task-book experiments."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_student.storage.database import TyploreStore
from ai_student.v12.full_experiments import write_full_experiment_reports


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="运行 V12 加速度完整闭环三实验")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run-id", default="v12-full")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        store = TyploreStore(Path(tmp) / "v12_full.db")
        try:
            paths = write_full_experiment_reports(
                store, args.output.resolve(), run_id=args.run_id
            )
        finally:
            store.close()
    print("V12 完整三实验完成（simulated）")
    print("JSON: " + paths["json"])
    print("报告: " + paths["markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
