from collections.abc import Sequence
from typing import Optional

from skia import Canvas as SkiaCanvas
from skia import ImageFilter, RoundRect
from talon import Module, actions, app, cron, ctrl, settings, speech_system, ui
from talon.canvas import Canvas
from talon.grammar import Phrase
from talon.types import Rect

mod = Module()

mod.setting(
    "hud_subtitles_show",
    type=bool,
    default=True,
    desc="Show compact custom command subtitles in the upper-left corner",
)
mod.setting(
    "hud_subtitles_screen",
    type=str,
    default="main",
    desc="Which screen(s) to draw subtitles on: 'main', 'focus', 'cursor', or 'all'",
)
mod.setting(
    "hud_subtitles_x_offset",
    type=int,
    default=16,
    desc="Horizontal pixel offset from the left edge of the screen's visible area",
)
mod.setting(
    "hud_subtitles_y_offset",
    type=int,
    default=10,
    desc="Vertical pixel offset from the top of the screen's visible area (below menu bar)",
)
mod.setting(
    "hud_subtitles_font_size",
    type=int,
    default=22,
    desc="Font size in pixels for HUD subtitles",
)
mod.setting(
    "hud_subtitles_padding_x",
    type=int,
    default=14,
    desc="Horizontal padding inside the subtitle pill in pixels",
)
mod.setting(
    "hud_subtitles_padding_y",
    type=int,
    default=8,
    desc="Vertical padding inside the subtitle pill in pixels",
)
mod.setting(
    "hud_subtitles_corner_radius",
    type=int,
    default=10,
    desc="Corner radius of the subtitle pill in pixels",
)
mod.setting(
    "hud_subtitles_bg_color",
    type=str,
    default="181a20d8",
    desc="Pill background color (RRGGBB or RRGGBBAA hex)",
)
mod.setting(
    "hud_subtitles_awake_text_color",
    type=str,
    default="86efacff",
    desc="Text color when Talon is awake (RRGGBB or RRGGBBAA hex)",
)
mod.setting(
    "hud_subtitles_awake_border_color",
    type=str,
    default="4ade8066",
    desc="Pill border color when Talon is awake (RRGGBB or RRGGBBAA hex)",
)
mod.setting(
    "hud_subtitles_sleep_text_color",
    type=str,
    default="fbbf24ff",
    desc="Text color when a mode:all command fires while Talon is asleep",
)
mod.setting(
    "hud_subtitles_sleep_border_color",
    type=str,
    default="f59e0b66",
    desc="Pill border color when a mode:all command fires while Talon is asleep",
)
mod.setting(
    "hud_subtitles_timeout_min",
    type=int,
    default=900,
    desc="Minimum subtitle display duration in ms",
)
mod.setting(
    "hud_subtitles_timeout_max",
    type=int,
    default=2500,
    desc="Maximum subtitle display duration in ms",
)
mod.setting(
    "hud_subtitles_timeout_per_char",
    type=int,
    default=45,
    desc="Additional display time per character in ms",
)

_canvases: list[Canvas] = []
_hide_job = None


def _clear_canvases():
    global _hide_job
    if _hide_job is not None:
        cron.cancel(_hide_job)
        _hide_job = None
    for canvas in _canvases:
        canvas.close()
    _canvases.clear()


def _get_screens() -> Sequence[ui.Screen]:
    mode = settings.get("user.hud_subtitles_screen")
    match mode:
        case "all":
            return ui.screens()
        case "cursor":
            x, y = ctrl.mouse_pos()
            return [ui.screen_containing(x, y)]
        case "focus":
            win = ui.active_window()
            return [win.screen if win else ui.main_screen()]
        case _:
            return [ui.main_screen()]


def _calculate_timeout(text: str) -> int:
    ms_per_char = settings.get("user.hud_subtitles_timeout_per_char")
    ms_min = settings.get("user.hud_subtitles_timeout_min")
    ms_max = settings.get("user.hud_subtitles_timeout_max")
    return min(ms_max, max(ms_min, len(text) * ms_per_char))


def _fit_text(c: SkiaCanvas, base_size: float, max_width: float, text: str) -> Rect:
    size = base_size
    while size > 10:
        c.paint.textsize = size
        rect = c.paint.measure_text(text)[1]
        if rect.width <= max_width:
            return rect
        size *= 0.9
    c.paint.textsize = size
    return c.paint.measure_text(text)[1]


def _draw_pill(c: SkiaCanvas, rect: Rect, radius: float):
    if radius > 0:
        try:
            c.draw_rrect(RoundRect.from_rect(rect, x=radius, y=radius))
            return
        except Exception:
            pass
    c.draw_rect(rect)


def _on_draw(c: SkiaCanvas, screen: ui.Screen, text: str, is_sleep_cmd: bool):
    visible = getattr(screen, "visible_rect", None) or screen.rect
    scale = screen.scale if app.platform != "mac" else 1

    font_size = settings.get("user.hud_subtitles_font_size") * scale
    pad_x = settings.get("user.hud_subtitles_padding_x") * scale
    pad_y = settings.get("user.hud_subtitles_padding_y") * scale
    radius = settings.get("user.hud_subtitles_corner_radius") * scale
    x_offset = settings.get("user.hud_subtitles_x_offset") * scale
    y_offset = settings.get("user.hud_subtitles_y_offset") * scale

    c.paint.antialias = True
    max_text_width = max(120.0, visible.width * 0.75 - 2 * pad_x)
    text_bounds = _fit_text(c, font_size, max_text_width, text)

    pill_x = visible.x + x_offset
    pill_y = visible.y + y_offset
    pill_w = text_bounds.width + 2 * pad_x
    pill_h = c.paint.textsize + 2 * pad_y
    pill_rect = Rect(pill_x, pill_y, pill_w, pill_h)

    bg_color = settings.get("user.hud_subtitles_bg_color")
    if is_sleep_cmd:
        text_color = settings.get("user.hud_subtitles_sleep_text_color")
        border_color = settings.get("user.hud_subtitles_sleep_border_color")
    else:
        text_color = settings.get("user.hud_subtitles_awake_text_color")
        border_color = settings.get("user.hud_subtitles_awake_border_color")

    # Background pill with subtle drop shadow
    c.paint.imagefilter = ImageFilter.drop_shadow(0, 2, 4, 4, "00000066")
    c.paint.style = c.paint.Style.FILL
    c.paint.color = bg_color
    _draw_pill(c, pill_rect, radius)
    c.paint.imagefilter = None

    # Subtle border
    if border_color:
        c.paint.style = c.paint.Style.STROKE
        c.paint.stroke_width = 1.25 * scale
        c.paint.color = border_color
        _draw_pill(c, pill_rect, radius)

    # Crisp centered text
    c.paint.style = c.paint.Style.FILL
    c.paint.color = text_color
    text_x = pill_x + pad_x - text_bounds.x
    text_y = pill_y + (pill_h / 2.0) - text_bounds.center.y
    c.draw_text(text, text_x, text_y)


def show_hud_subtitle(text: str, is_sleep_cmd: bool = False):
    global _hide_job
    if not settings.get("user.hud_subtitles_show") or not text.strip():
        return

    _clear_canvases()
    timeout_ms = _calculate_timeout(text)
    for screen in _get_screens():
        canvas = Canvas.from_screen(screen)
        canvas.blocks_mouse = False
        canvas.register(
            "draw", lambda c, s=screen: _on_draw(c, s, text, is_sleep_cmd)
        )
        canvas.freeze()
        _canvases.append(canvas)

    _hide_job = cron.after(f"{timeout_ms}ms", _clear_canvases)


def _should_skip_phrase(phrase: Phrase, speech_was_enabled: bool) -> bool:
    words = phrase.get("phrase")
    parsed = phrase.get("parsed")
    seq = getattr(parsed, "_sequence", parsed)
    if not words or not seq:
        return True
    # Ignore catch-all <phrase> sinks while sleeping (e.g. Dragon/sleep noise sinks)
    if (
        not speech_was_enabled
        and len(seq) == 1
        and getattr(seq[0], "_name", "") == "___ltphrase_gt__"
    ):
        return True
    return False


def _on_phrase(phrase: Phrase):
    speech_was_enabled = actions.speech.enabled()
    if _should_skip_phrase(phrase, speech_was_enabled):
        return
    text = " ".join(phrase["phrase"]).strip()
    if text:
        show_hud_subtitle(text, is_sleep_cmd=not speech_was_enabled)


speech_system.register("phrase", _on_phrase)


@mod.action_class
class Actions:
    def hud_subtitles_preview(
        text: Optional[str] = None, sleep_style: int = 0
    ):
        """Preview the upper-left HUD subtitle pill."""
        sample = text or ("send it" if sleep_style else "go tab two")
        show_hud_subtitle(sample, is_sleep_cmd=bool(sleep_style))
