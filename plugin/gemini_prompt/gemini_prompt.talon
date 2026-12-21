# Workflow 1: Post-process raw dictated text in terminal
gemini fix: user.gemini_refine_selection()
fix prompt: user.gemini_refine_selection()
gemini clip: user.gemini_refine_clipboard()

# Workflow 2: Direct 1-Step Voice Input (Records audio -> Gemini -> Pastes into terminal)
gemini listen: user.gemini_listen_and_paste(7)
prompt listen: user.gemini_listen_and_paste(7)
