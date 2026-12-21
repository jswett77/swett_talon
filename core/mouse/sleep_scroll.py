import math

from talon import Module, actions, cron, ctrl, settings, ui

mod = Module()

mod.setting(
    "sleep_scroll_step",
    type=float,
    default=45.0,
    desc="Scroll units per spoken step for drop/climb (45 -> 'drop 10' = 450)",
)
mod.setting(
    "sleep_scroll_page_ratio",
    type=float,
    default=0.80,
    desc="Fraction of the active window's height scrolled by 'drop page' / 'climb page'",
)
mod.setting(
    "sleep_scroll_max_chunk",
    type=float,
    default=400.0,
    desc="Maximum scroll delta per mouse_scroll event (splits larger scrolls to avoid app clamping)",
)
mod.setting(
    "sleep_scroll_restore_cursor",
    type=bool,
    default=False,
    desc="If true, restore cursor position after scrolling when it had to jump into the active window",
)
mod.setting(
    "sleep_scroll_titlebar_margin",
    type=int,
    default=36,
    desc="Top margin in pixels of the active window treated as title bar (triggers centering if cursor is above it)",
)

_restore_job = None


def _cancel_restore_job():
    global _restore_job
    if _restore_job is not None:
        cron.cancel(_restore_job)
        _restore_job = None


def _cursor_in_window_content(x: float, y: float, win: ui.Window) -> bool:
    try:
        rect = win.rect
    except Exception:
        return False
    if rect is None or rect.width <= 0 or rect.height <= 0:
        return False
    margin = max(0, int(settings.get("user.sleep_scroll_titlebar_margin")))
    top_inset = min(margin, rect.height * 0.25)
    return (
        rect.x <= x < rect.x + rect.width
        and rect.y + top_inset <= y < rect.y + rect.height
    )


def _send_scroll_chunked(delta: float):
    max_chunk = max(50.0, float(settings.get("user.sleep_scroll_max_chunk")))
    chunks = max(1, math.ceil(abs(delta) / max_chunk))
    per_chunk = delta / chunks
    for i in range(chunks):
        actions.mouse_scroll(per_chunk)
        if i + 1 < chunks:
            actions.sleep("8ms")


def _scroll_delta(direction: int, magnitude: float, center_window: bool = False):
    global _restore_job
    if magnitude <= 0:
        return

    _cancel_restore_job()

    orig_x, orig_y = ctrl.mouse_pos()
    moved = False
    win = ui.active_window()

    if win is not None:
        try:
            rect = win.rect
        except Exception:
            rect = None
        if rect is not None and rect.width > 0 and rect.height > 0:
            if center_window or not _cursor_in_window_content(orig_x, orig_y, win):
                actions.mouse_move(rect.center.x, rect.center.y)
                actions.sleep("10ms")
                moved = True

    _send_scroll_chunked(direction * magnitude)

    if moved and settings.get("user.sleep_scroll_restore_cursor"):
        def _restore():
            global _restore_job
            _restore_job = None
            actions.mouse_move(orig_x, orig_y)

        _restore_job = cron.after("30ms", _restore)


def _active_window_height() -> float:
    win = ui.active_window()
    if win is not None:
        try:
            rect = win.rect
            if rect is not None and rect.height > 0:
                return float(rect.height)
        except Exception:
            pass
    try:
        return float(ui.main_screen().rect.height)
    except Exception:
        return 1000.0


def _scroll_page(direction: int, page_fraction: float, center_window: bool = False):
    ratio = float(settings.get("user.sleep_scroll_page_ratio"))
    magnitude = _active_window_height() * ratio * page_fraction
    _scroll_delta(direction, magnitude, center_window=center_window)


@mod.action_class
class Actions:
    def sleep_scroll_down(amount: int):
        """Scroll down relatively by amount steps (works in all modes)."""
        if amount <= 0:
            return
        step = float(settings.get("user.sleep_scroll_step"))
        _scroll_delta(1, amount * step, center_window=False)

    def sleep_scroll_up(amount: int):
        """Scroll up relatively by amount steps (works in all modes)."""
        if amount <= 0:
            return
        step = float(settings.get("user.sleep_scroll_step"))
        _scroll_delta(-1, amount * step, center_window=False)

    def sleep_scroll_down_here(amount: int):
        """Center cursor in active window and scroll down relatively by amount steps."""
        if amount <= 0:
            return
        step = float(settings.get("user.sleep_scroll_step"))
        _scroll_delta(1, amount * step, center_window=True)

    def sleep_scroll_up_here(amount: int):
        """Center cursor in active window and scroll up relatively by amount steps."""
        if amount <= 0:
            return
        step = float(settings.get("user.sleep_scroll_step"))
        _scroll_delta(-1, amount * step, center_window=True)

    def sleep_scroll_page_down(fraction: float = 1.0):
        """Scroll down by a fraction of the active window's height (works in all modes)."""
        _scroll_page(1, fraction, center_window=False)

    def sleep_scroll_page_up(fraction: float = 1.0):
        """Scroll up by a fraction of the active window's height (works in all modes)."""
        _scroll_page(-1, fraction, center_window=False)

    def sleep_scroll_page_down_here(fraction: float = 1.0):
        """Center cursor in active window and scroll down by a fraction of its height."""
        _scroll_page(1, fraction, center_window=True)

    def sleep_scroll_page_up_here(fraction: float = 1.0):
        """Center cursor in active window and scroll up by a fraction of its height."""
        _scroll_page(-1, fraction, center_window=True)
