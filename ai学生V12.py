"""Typlore AI学生 V12 entry point."""

from __future__ import annotations

import sys
import tkinter as tk

from ai_student.v12_selftest import run_v12_selftest


APP_VERSION = "12.0.0"


def main(argv=None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if "--version" in arguments:
        print("AI学生 V" + APP_VERSION)
        return 0
    if "--selftest-v12" in arguments:
        ok, lines = run_v12_selftest()
        print("\n".join(lines))
        return 0 if ok else 1
    if arguments[:1] == ["--data"]:
        from ai_student.cli import main as data_main
        return data_main(arguments[1:])
    smoke = "--smoke" in arguments
    from ai_student.ui.v12_app import V12App

    root = tk.Tk()
    app = V12App(root)
    if smoke:
        root.withdraw()
        root.after(1800, app.close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
