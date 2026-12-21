mode: all
-
settings():
    # Show a brief cyan ring where "hover here" lands
    user.gaze_hover_flash = true

^hover here$: user.gaze_hover_here()
^gaze debug$: tracking.control_debug_toggle()
^gaze calibrate$: user.gaze_calibrate_start()
^gaze calibrate clear$: user.gaze_calibrate_clear()
