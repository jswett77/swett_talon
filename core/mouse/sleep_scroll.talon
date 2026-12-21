mode: all
-
settings():
    # Scroll units per step (45 -> "drop 10" = 450; ~3.75x stronger than one knausj "wheel down" of 120)
    user.sleep_scroll_step = 45.0
    # Fraction of the active window's height scrolled by "drop page" / "climb page"
    user.sleep_scroll_page_ratio = 0.80
    # If true, snap cursor back after scrolling when it had to jump into the active window
    user.sleep_scroll_restore_cursor = false

^drop <number_small>$: user.sleep_scroll_down(number_small)
^climb <number_small>$: user.sleep_scroll_up(number_small)
^drop <number_small> here$: user.sleep_scroll_down_here(number_small)
^climb <number_small> here$: user.sleep_scroll_up_here(number_small)

^drop page$: user.sleep_scroll_page_down(1.0)
^climb page$: user.sleep_scroll_page_up(1.0)
^drop page here$: user.sleep_scroll_page_down_here(1.0)
^climb page here$: user.sleep_scroll_page_up_here(1.0)

^drop half$: user.sleep_scroll_page_down(0.5)
^climb half$: user.sleep_scroll_page_up(0.5)
^drop half here$: user.sleep_scroll_page_down_here(0.5)
^climb half here$: user.sleep_scroll_page_up_here(0.5)
