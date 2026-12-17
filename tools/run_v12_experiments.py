"""Run V12 feedback, correction and transfer experiments in a temp DB."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_student.storage.database import TyploreStore
from ai_student.v12.experiments import write_v12_experiment_reports


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="运行 Typlore V12 第一阶段实验")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path.cwd() / "v12_experiment_output",
        help="JSON 与 Markdown 报告输出目录",
    )
    parser.add_argument("--run-id", default="v12")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261217)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        store = TyploreStore(Path(tmp) / "experiments.db")
        try:
            paths = write_v12_experiment_reports(
                store,
                args.output.resolve(),
                run_id=args.run_id,
                repeats=args.repeats,
                seed=args.seed,
            )
        finally:
            store.close()
    print("V12 三项实验完成；所有学生与答案均标记为 simulated。")
    print("JSON: " + paths["json"])
    print("报告: " + paths["markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
