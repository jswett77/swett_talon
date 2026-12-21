import json
import math
import statistics
import time
from pathlib import Path
from typing import Optional

import numpy as np
from skia import Canvas as SkiaCanvas
from skia import RoundRect
from talon import Context, Module, actions, app, cron, ctrl, settings, ui
from talon.canvas import Canvas
from talon.types import Rect

mod = Module()
ctx = Context()

mod.tag(
    "gaze_calibrating",
    desc="Active while the 9-point software gaze calibration overlay is running",
)

mod.setting(
    "gaze_hover_flash",
    type=bool,
    default=True,
    desc="Briefly flash a cyan ring where 'hover here' places the cursor",
)

CALIB_PATH = Path.home() / ".talon" / "gaze_calibration.json"

# 9 well-spaced calibration points (inset 10% from edges to avoid border clipping)
CALIB_TARGETS: list[tuple[float, float]] = [
    (0.50, 0.50),  # center
    (0.10, 0.10),  # top-left
    (0.50, 0.10),  # top-center
    (0.90, 0.10),  # top-right
    (0.90, 0.50),  # mid-right
    (0.90, 0.90),  # bottom-right
    (0.50, 0.90),  # bottom-center
    (0.10, 0.90),  # bottom-left
    (0.10, 0.50),  # mid-left
]

# Learned 2D quadratic weights mapping Talon raw normalized (x, y) -> calibrated normalized (cx, cy)
# Basis: [1, x, y, x*y, x^2, y^2]
_calib_wx: Optional[list[float]] = None
_calib_wy: Optional[list[float]] = None
_calib_screen_size: Optional[tuple[float, float]] = None

_flash_canvas: Optional[Canvas] = None
_flash_job = None

_calib_canvas: Optional[Canvas] = None
_calib_job = None
_calib_state: dict = {}


def _basis(x: float, y: float) -> list[float]:
    return [1.0, x, y, x * y, x * x, y * y]


def _apply_calibration(nx: float, ny: float) -> tuple[float, float]:
    if _calib_wx is None or _calib_wy is None:
        return nx, ny
    b = _basis(nx, ny)
    cx = sum(w * v for w, v in zip(_calib_wx, b))
    cy = sum(w * v for w, v in zip(_calib_wy, b))
    return cx, cy


def _norm_to_screen_px(nx: float, ny: float, rect: Rect) -> tuple[float, float]:
    px = rect.x + nx * rect.width
    py = rect.y + ny * rect.height
    px = min(max(px, rect.x + 1.0), rect.x + rect.width - 2.0)
    py = min(max(py, rect.y + 1.0), rect.y + rect.height - 2.0)
    return px, py


def _screen_px_to_norm(px: float, py: float, rect: Rect) -> tuple[float, float]:
    return (px - rect.x) / rect.width, (py - rect.y) / rect.height


def _load_calibration():
    global _calib_wx, _calib_wy, _calib_screen_size
    if not CALIB_PATH.is_file():
        return
    try:
        data = json.loads(CALIB_PATH.read_text(encoding="utf-8"))
        wx = [float(v) for v in data["wx"]]
        wy = [float(v) for v in data["wy"]]
        if len(wx) == 6 and len(wy) == 6 and all(math.isfinite(v) for v in wx + wy):
            _calib_wx = wx
            _calib_wy = wy
            sz = data.get("screen_size")
            if isinstance(sz, list) and len(sz) == 2:
                _calib_screen_size = (float(sz[0]), float(sz[1]))
            print(
                f"[gaze_hover] Loaded software gaze calibration from {CALIB_PATH} "
                f"(mean err {data.get('mean_err_before_px', '?')}px -> {data.get('mean_err_after_px', '?')}px)"
            )
    except Exception as e:
        print(f"[gaze_hover] Failed to load {CALIB_PATH}: {e}")


def _save_calibration(
    wx: list[float],
    wy: list[float],
    screen: ui.Screen,
    points_report: list[dict],
    mean_before_px: float,
    mean_after_px: float,
):
    payload = {
        "screen_name": screen.name,
        "screen_size": [float(screen.rect.width), float(screen.rect.height)],
        "wx": wx,
        "wy": wy,
        "mean_err_before_px": round(mean_before_px, 1),
        "mean_err_after_px": round(mean_after_px, 1),
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "points": points_report,
    }
    CALIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    CALIB_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Brief cursor-landing ring flash for "hover here"
# ---------------------------------------------------------------------------

def _close_flash():
    global _flash_canvas, _flash_job
    if _flash_job is not None:
        cron.cancel(_flash_job)
        _flash_job = None
    if _flash_canvas is not None:
        _flash_canvas.close()
        _flash_canvas = None


def _show_hover_flash(px: float, py: float, screen: ui.Screen):
    global _flash_canvas, _flash_job
    _close_flash()

    def _draw_flash(c: SkiaCanvas):
        c.paint.antialias = True
        c.paint.style = c.paint.Style.STROKE
        c.paint.stroke_width = 3.0
        c.paint.color = "38bdf8ee"
        c.draw_circle(px, py, 20)
        c.paint.stroke_width = 1.5
        c.paint.color = "ffffffcc"
        c.draw_circle(px, py, 10)

    canvas = Canvas.from_screen(screen)
    canvas.blocks_mouse = False
    canvas.register("draw", _draw_flash)
    canvas.freeze()
    _flash_canvas = canvas
    _flash_job = cron.after("320ms", _close_flash)


# ---------------------------------------------------------------------------
# 9-point non-coercive software calibration ("gaze calibrate")
# ---------------------------------------------------------------------------

def _draw_pill_label(c: SkiaCanvas, cx: float, top_y: float, text: str, text_color: str = "f8fafcff"):
    c.paint.antialias = True
    c.paint.textsize = 18
    bounds = c.paint.measure_text(text)[1]
    pad_x, pad_y = 14, 8
    w = bounds.width + 2 * pad_x
    h = c.paint.textsize + 2 * pad_y
    pill = Rect(cx - w / 2.0, top_y, w, h)
    c.paint.style = c.paint.Style.FILL
    c.paint.color = "111827dd"
    c.draw_rrect(RoundRect.from_rect(pill, x=8, y=8))
    c.paint.style = c.paint.Style.STROKE
    c.paint.stroke_width = 1.25
    c.paint.color = "38bdf866"
    c.draw_rrect(RoundRect.from_rect(pill, x=8, y=8))
    c.paint.style = c.paint.Style.FILL
    c.paint.color = text_color
    c.draw_text(
        text,
        pill.x + pad_x - bounds.x,
        pill.y + (h / 2.0) - bounds.center.y,
    )


def _stop_calibration(cancelled: bool = False):
    global _calib_canvas, _calib_job, _calib_state
    orig_pos = _calib_state.get("orig_pos")
    if _calib_job is not None:
        cron.cancel(_calib_job)
        _calib_job = None
    if _calib_canvas is not None:
        _calib_canvas.close()
        _calib_canvas = None
    _calib_state = {}
    ctx.tags = []
    try:
        ctrl.cursor_visible(True)
    except Exception:
        pass
    if orig_pos is not None:
        try:
            actions.mouse_move(orig_pos[0], orig_pos[1])
        except Exception:
            pass
    if cancelled:
        app.notify("Gaze calibration cancelled")


def _fit_calibration(
    pairs: list[tuple[float, float, float, float]], screen: ui.Screen
) -> tuple[list[float], list[float], float, float, list[dict]]:
    A = np.array([_basis(rx, ry) for rx, ry, _, _ in pairs], dtype=np.float64)
    bx = np.array([tx for _, _, tx, _ in pairs], dtype=np.float64)
    by = np.array([ty for _, _, _, ty in pairs], dtype=np.float64)

    # Small ridge penalty only on nonlinear terms (xy, x^2, y^2) to keep edge fits smooth
    reg = np.diag([0.0, 0.0, 0.0, 1e-4, 1e-4, 1e-4])
    ata = A.T @ A + reg
    try:
        wx = np.linalg.solve(ata, A.T @ bx)
        wy = np.linalg.solve(ata, A.T @ by)
    except np.linalg.LinAlgError:
        wx, _, _, _ = np.linalg.lstsq(A, bx, rcond=None)
        wy, _, _, _ = np.linalg.lstsq(A, by, rcond=None)

    wx_list = [float(v) for v in wx]
    wy_list = [float(v) for v in wy]

    w = float(screen.rect.width)
    h = float(screen.rect.height)
    before_errs = []
    after_errs = []
    report = []
    for rx, ry, tx, ty in pairs:
        b = _basis(rx, ry)
        cx = sum(c * v for c, v in zip(wx_list, b))
        cy = sum(c * v for c, v in zip(wy_list, b))
        err_before = math.hypot((rx - tx) * w, (ry - ty) * h)
        err_after = math.hypot((cx - tx) * w, (cy - ty) * h)
        before_errs.append(err_before)
        after_errs.append(err_after)
        report.append(
            {
                "target": [round(tx, 3), round(ty, 3)],
                "raw": [round(rx, 4), round(ry, 4)],
                "calibrated": [round(cx, 4), round(cy, 4)],
                "err_before_px": round(err_before, 1),
                "err_after_px": round(err_after, 1),
            }
        )

    return (
        wx_list,
        wy_list,
        sum(before_errs) / len(before_errs),
        sum(after_errs) / len(after_errs),
        report,
    )


def _draw_calibration(c: SkiaCanvas):
    st = _calib_state
    if not st:
        return
    screen: ui.Screen = st["screen"]
    rect = screen.rect
    idx: int = st["idx"]
    phase: str = st["phase"]
    elapsed: float = time.monotonic() - st["phase_start"]
    tx, ty = CALIB_TARGETS[idx]
    px = rect.x + tx * rect.width
    py = rect.y + ty * rect.height

    c.paint.antialias = True

    # Translucent dark backdrop so the target dot is easy to fixate on
    c.paint.style = c.paint.Style.FILL
    c.paint.color = "0b1020cc"
    c.draw_rect(rect)

    phase_msg = {
        "settle": "Look naturally at the dot",
        "collect": "Hold steady on the dot...",
        "flash": "Captured!",
    }.get(phase, "")
    _draw_pill_label(
        c,
        rect.center.x,
        rect.y + 48,
        f"Gaze Calibration ({idx + 1}/{len(CALIB_TARGETS)}) — {phase_msg}   [Esc or 'gaze cancel' to abort]",
    )

    if phase == "settle":
        frac = min(1.0, elapsed / st["settle_s"])
        outer_r = 46.0 - 26.0 * frac
        c.paint.style = c.paint.Style.STROKE
        c.paint.stroke_width = 3.0
        c.paint.color = "94a3b8cc"
        c.draw_circle(px, py, outer_r)
        c.paint.style = c.paint.Style.FILL
        c.paint.color = "ffffffff"
        c.draw_circle(px, py, 7)
    elif phase == "collect":
        frac = min(1.0, elapsed / st["collect_s"])
        c.paint.style = c.paint.Style.STROKE
        c.paint.stroke_width = 4.0
        c.paint.color = "38bdf8ff"
        c.draw_circle(px, py, 20.0 - 4.0 * frac)
        c.paint.style = c.paint.Style.FILL
        c.paint.color = "38bdf8ff"
        c.draw_circle(px, py, 8)
        c.paint.color = "0b1020ff"
        c.draw_circle(px, py, 3)
    else:  # flash
        c.paint.style = c.paint.Style.STROKE
        c.paint.stroke_width = 4.0
        c.paint.color = "4ade80ff"
        c.draw_circle(px, py, 24)
        c.paint.style = c.paint.Style.FILL
        c.paint.color = "4ade80ff"
        c.draw_circle(px, py, 9)


def _safe_sentinel(tx: float, ty: float, rect: Rect) -> tuple[float, float]:
    # Non-corner parking point away from the current target so we can verify tracking.jump() moved
    sx = 0.73 if tx < 0.5 else 0.27
    sy = 0.73 if ty < 0.5 else 0.27
    return rect.x + sx * rect.width, rect.y + sy * rect.height


def _calib_tick():
    global _calib_wx, _calib_wy, _calib_screen_size
    st = _calib_state
    if not st or _calib_canvas is None:
        return

    now = time.monotonic()
    phase = st["phase"]
    elapsed = now - st["phase_start"]
    screen: ui.Screen = st["screen"]
    rect = screen.rect

    if phase == "settle":
        if elapsed >= st["settle_s"]:
            tx, ty = CALIB_TARGETS[st["idx"]]
            sentinel = _safe_sentinel(tx, ty, rect)
            actions.mouse_move(sentinel[0], sentinel[1])
            st["phase"] = "collect"
            st["phase_start"] = now
            st["last_sample_ts"] = now - 0.05
            st["awaiting_read"] = False
            st["sentinel"] = sentinel
            st["point_samples"] = []
    elif phase == "collect":
        if st.get("awaiting_read"):
            st["awaiting_read"] = False
            mx, my = ctrl.mouse_pos()
            sx, sy = st["sentinel"]
            # Accept once tracking.jump() moves cursor away from the initial sentinel
            if st["point_samples"] or math.hypot(mx - sx, my - sy) > 2.0:
                nx, ny = _screen_px_to_norm(mx, my, rect)
                st["point_samples"].append((nx, ny))
        elif now - st["last_sample_ts"] >= 0.09:
            st["last_sample_ts"] = now
            actions.tracking.jump()
            st["awaiting_read"] = True

        samples = st["point_samples"]
        if elapsed >= st["collect_s"] and len(samples) >= 6:
            med_x = statistics.median(p[0] for p in samples)
            med_y = statistics.median(p[1] for p in samples)
            inliers = [
                p for p in samples
                if abs(p[0] - med_x) <= 0.10 and abs(p[1] - med_y) <= 0.10
            ]
            if len(inliers) >= 4:
                final_x = statistics.median(p[0] for p in inliers)
                final_y = statistics.median(p[1] for p in inliers)
                tx, ty = CALIB_TARGETS[st["idx"]]
                st["pairs"].append((final_x, final_y, tx, ty))
                st["phase"] = "flash"
                st["phase_start"] = now
        elif elapsed >= 4.5:
            _stop_calibration(cancelled=False)
            app.notify("Gaze calibration timed out: no steady eye tracking signal")
            return
    elif phase == "flash":
        if elapsed >= 0.25:
            next_idx = st["idx"] + 1
            if next_idx >= len(CALIB_TARGETS):
                pairs = st["pairs"]
                _stop_calibration(cancelled=False)
                wx, wy, mean_before, mean_after, report = _fit_calibration(pairs, screen)
                if not all(math.isfinite(v) for v in wx + wy):
                    app.notify("Gaze calibration fit failed (non-finite weights)")
                    return
                _calib_wx = wx
                _calib_wy = wy
                _calib_screen_size = (float(screen.rect.width), float(screen.rect.height))
                _save_calibration(wx, wy, screen, report, mean_before, mean_after)
                print(
                    f"[gaze_hover] Calibration complete on {screen.name} "
                    f"({screen.rect.width:.0f}x{screen.rect.height:.0f}): "
                    f"mean error {mean_before:.1f}px -> {mean_after:.1f}px"
                )
                for pt in report:
                    print(
                        f"  target={pt['target']} raw={pt['raw']} "
                        f"err={pt['err_before_px']}px -> {pt['err_after_px']}px"
                    )
                app.notify(
                    f"Gaze calibrated! Mean error: {mean_before:.0f}px -> {mean_after:.0f}px"
                )
                return
            st["idx"] = next_idx
            st["phase"] = "settle"
            st["phase_start"] = now

    if _calib_canvas is not None:
        _calib_canvas.freeze()


def _start_calibration():
    global _calib_canvas, _calib_job, _calib_state
    _stop_calibration(cancelled=False)
    _close_flash()

    screen = ui.main_screen()
    orig_pos = ctrl.mouse_pos()
    _calib_state = {
        "screen": screen,
        "orig_pos": orig_pos,
        "idx": 0,
        "phase": "settle",
        "phase_start": time.monotonic(),
        "last_sample_ts": 0.0,
        "settle_s": 0.95,
        "collect_s": 0.85,
        "sentinel": orig_pos,
        "point_samples": [],
        "pairs": [],
    }
    ctx.tags = ["user.gaze_calibrating"]
    try:
        ctrl.cursor_visible(False)
    except Exception:
        pass
    canvas = Canvas.from_screen(screen)
    canvas.blocks_mouse = False
    canvas.register("draw", _draw_calibration)
    canvas.freeze()
    _calib_canvas = canvas
    _calib_job = cron.interval("33ms", _calib_tick)


_load_calibration()


@mod.action_class
class Actions:
    def gaze_hover_here():
        """Move the mouse cursor to your current Tobii gaze position (with optional software calibration)."""
        before_x, before_y = ctrl.mouse_pos()
        actions.tracking.jump()

        # Wait briefly for macOS to commit tracking.jump()'s new cursor position
        raw_x, raw_y = ctrl.mouse_pos()
        moved = False
        for _ in range(8):
            if abs(raw_x - before_x) > 1.0 or abs(raw_y - before_y) > 1.0:
                moved = True
                break
            actions.sleep("5ms")
            raw_x, raw_y = ctrl.mouse_pos()

        screen = ui.main_screen()
        rect = screen.rect

        size_matches = _calib_screen_size is None or (
            abs(rect.width - _calib_screen_size[0]) < 2.0
            and abs(rect.height - _calib_screen_size[1]) < 2.0
        )
        if (
            moved
            and _calib_wx is not None
            and _calib_wy is not None
            and size_matches
            and rect.contains(raw_x, raw_y)
        ):
            nx, ny = _screen_px_to_norm(raw_x, raw_y, rect)
            cx, cy = _apply_calibration(nx, ny)
            px, py = _norm_to_screen_px(cx, cy, rect)
            actions.mouse_move(px, py)
        else:
            px, py = raw_x, raw_y

        if settings.get("user.gaze_hover_flash"):
            target_screen = ui.screen_containing(px, py) or screen
            _show_hover_flash(px, py, target_screen)

    def gaze_calibrate_start():
        """Run the 9-point non-coercive software gaze calibration overlay."""
        _start_calibration()

    def gaze_calibrate_cancel():
        """Cancel an in-progress software gaze calibration."""
        if _calib_canvas is not None:
            _stop_calibration(cancelled=True)

    def gaze_calibrate_clear():
        """Clear saved software gaze calibration and revert to raw Talon gaze."""
        global _calib_wx, _calib_wy, _calib_screen_size
        _calib_wx = None
        _calib_wy = None
        _calib_screen_size = None
        try:
            if CALIB_PATH.is_file():
                CALIB_PATH.unlink()
        except OSError as e:
            print(f"[gaze_hover] Failed to delete {CALIB_PATH}: {e}")
        app.notify("Software gaze calibration cleared")
