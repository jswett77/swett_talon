settings():
    # Toggle upper-left HUD subtitles on/off
    # (Remember to uncheck Talon Menu -> Speech Recognition -> Show Subtitles to hide built-in large text)
    user.hud_subtitles_show = true

    # Screen: "main" (primary monitor), "focus", "cursor", or "all"
    user.hud_subtitles_screen = "main"

    # Pixel offset from the upper-left of the usable desktop (just below macOS menu bar)
    user.hud_subtitles_x_offset = 16
    user.hud_subtitles_y_offset = 10

    # Pill typography & geometry (px)
    user.hud_subtitles_font_size = 22
    user.hud_subtitles_padding_x = 14
    user.hud_subtitles_padding_y = 8
    user.hud_subtitles_corner_radius = 10

    # Colors (RRGGBB or RRGGBBAA hex)
    user.hud_subtitles_bg_color = "181a20d8"
    user.hud_subtitles_awake_text_color = "86efacff"
    user.hud_subtitles_awake_border_color = "4ade8066"
    user.hud_subtitles_sleep_text_color = "fbbf24ff"
    user.hud_subtitles_sleep_border_color = "f59e0b66"

    # Duration (ms)
    user.hud_subtitles_timeout_min = 900
    user.hud_subtitles_timeout_max = 2500
    user.hud_subtitles_timeout_per_char = 45

subtitle preview:
    user.hud_subtitles_preview("go tab two", 0)

subtitle preview sleep:
    user.hud_subtitles_preview("send it", 1)
