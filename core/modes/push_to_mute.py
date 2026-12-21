from pathlib import Path
from typing import Optional

from talon import Context, Module, actions, app

mod = Module()
ctx = Context()

mod.tag(
    "push_to_mute_active",
    desc="Active while the Option+Space push-to-mute key is held down",
)

STATE_FILE = Path.home() / ".talon" / "push_to_mute_mic.txt"

EXCLUDED_FALLBACK_MICS = {
    "None",
    "System Default",
    "Microsoft Teams Audio Device",
    "WebexMediaAudioDevice",
    "ZoomAudioDevice",
}

_is_muted: bool = False
_saved_microphone: Optional[str] = None


def _persist_microphone(name: str) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(name.strip(), encoding="utf-8")
    except OSError as e:
        print(f"[push_to_mute] Failed to persist mic {name!r}: {e}")


def _load_persisted_microphone() -> Optional[str]:
    try:
        if STATE_FILE.is_file():
            val = STATE_FILE.read_text(encoding="utf-8").strip()
            if val and val != "None":
                return val
    except OSError as e:
        print(f"[push_to_mute] Failed to read persisted mic: {e}")
    return None


def _record_current_microphone() -> None:
    global _saved_microphone
    try:
        current = actions.sound.active_microphone()
    except Exception:
        return
    if current and current != "None":
        _saved_microphone = current
        _persist_microphone(current)


def _resolve_restore_microphone() -> str:
    try:
        available = list(actions.sound.microphones() or [])
    except Exception:
        available = []
    available_set = set(available)

    for candidate in (_saved_microphone, _load_persisted_microphone()):
        if not candidate or candidate == "None":
            continue
        if candidate == "System Default" or not available_set or candidate in available_set:
            return candidate

    if not available_set or "System Default" in available_set:
        return "System Default"

    for device in available:
        if device not in EXCLUDED_FALLBACK_MICS:
            return device

    return "System Default"


@mod.action_class
class Actions:
    def push_to_mute_press():
        """Set Talon microphone to None while push-to-mute key is held."""
        global _is_muted, _saved_microphone
        if _is_muted:
            return

        try:
            current = actions.sound.active_microphone()
        except Exception:
            current = None

        if current and current != "None":
            _saved_microphone = current
            _persist_microphone(current)

        _is_muted = True
        ctx.tags = ["user.push_to_mute_active"]

        if current != "None":
            actions.sound.set_microphone("None")
            print(f"[push_to_mute] Muted (saved mic: {_saved_microphone!r})")
        else:
            fallback = _saved_microphone or _load_persisted_microphone() or "System Default"
            print(f"[push_to_mute] Mic already None (will restore: {fallback!r})")

    def push_to_mute_release():
        """Restore Talon microphone when push-to-mute key is released."""
        global _is_muted
        was_muted = _is_muted
        _is_muted = False
        ctx.tags = []

        try:
            current = actions.sound.active_microphone()
        except Exception:
            current = None

        if not was_muted and current != "None":
            return

        target = _resolve_restore_microphone()
        actions.sound.set_microphone(target)
        print(f"[push_to_mute] Restored mic: {target!r}")


app.register("ready", _record_current_microphone)
