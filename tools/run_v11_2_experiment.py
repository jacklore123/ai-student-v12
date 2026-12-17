"""Run the V11.2 single-chapter autonomous-loop experiment in a temp DB."""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from ai_student.experiments.single_chapter_autonomous import (
    write_experiment_reports,
)
from ai_student.storage.database import TyploreStore


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="运行 Typlore V11.2 单章节实验")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path.cwd() / "v11_2_experiment_output",
        help="报告输出目录",
    )
    parser.add_argument("--run-id", default="v112")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        store = TyploreStore(Path(tmp) / "experiment.db")
        try:
            paths = write_experiment_reports(
                store,
                args.output.resolve(),
                run_id=args.run_id,
            )
        finally:
            store.close()
    print("V11.2 实验完成（全部为 simulated 数据）")
    print("JSON: " + paths["json"])
    print("报告: " + paths["markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
