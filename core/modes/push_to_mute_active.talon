mode: all
os: mac
tag: user.push_to_mute_active
-
# Handle releasing Option before Space so the mic never gets stuck on "None",
# and swallow stray Space repeats until Space is released.
key(space:up): user.push_to_mute_release()
key(space:down): skip()
