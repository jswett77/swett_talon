settings():
	user.mouse_enable_pop_click = 0
	user.mouse_enable_pop_stops_scroll = 0

# Parrot noise triggers disabled (parrot_integration.py.disabled).
# Re-enable by restoring parrot_integration.py and uncommenting below:
#
# parrot(such):
# 	mouse_click(0)
#
# parrot(hiss):
# 	core.repeat_command(1)
#
# parrot(thunk): print("unused thunk")
# parrot(shush): print("Shh detected")
# parrot(bg): print("background detected")
# parrot(speech): print("speech detected")
