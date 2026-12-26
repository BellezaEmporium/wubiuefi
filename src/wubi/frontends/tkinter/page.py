import ttkbootstrap as ttk
from ttkbootstrap.constants import *

class Page(ttk.Frame):
    page_title: str = ""
    page_subtitle: str = ""

    def __init__(self, parent, frontend) -> None:
        super().__init__(parent)
        self.frontend = frontend
        self.info = frontend.app.info
        self._build_shell()
        self.on_init()

    def _build_shell(self) -> None:
        # ── Content area ──────────────
        self.body = ttk.Frame(self, padding=(28, 16))
        self.body.pack(fill=BOTH, expand=YES)

        ttk.Separator(self).pack(fill=X, side=BOTTOM)

        # ── Nav bar ───────────────────────────────────────────────
        self.nav = ttk.Frame(self, padding=(12, 8))
        self.nav.pack(side=BOTTOM, fill=X)

    def on_init(self) -> None:
        pass

    def show(self) -> None:
        self.pack(fill=BOTH, expand=YES)

    def hide(self) -> None:
        self.pack_forget()