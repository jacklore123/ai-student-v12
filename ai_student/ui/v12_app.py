"""V12 keeps the V9/V11 interface and adds no structural UI changes."""

from __future__ import annotations

import tkinter as tk

from ai_student.ui.v11_app import V11App


class V12App(V11App):
    def __init__(self, root: tk.Tk) -> None:
        super().__init__(root)
        self.root.title("AI学生 V12 · Typlore 探普龙")
