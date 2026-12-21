import os
import json
import subprocess
import urllib.request
from talon import Module, actions, clip

mod = Module()

GEMINI_SYSTEM_PROMPT = """You are an intelligent voice-to-text prompt refiner for a software engineer with severe RSI.
Your job is to convert raw, phonetically-transcribed dictation into a clean, precise developer prompt.

Instructions:
1. Fix technical & domain-specific mis-transcriptions:
   - "sequel" -> "SQL"
   - "post gres" / "postgres" -> "PostgreSQL"
   - "g r p c" -> "gRPC"
   - "no sequel" -> "NoSQL"
   - "json" -> "JSON"
   - "html" -> "HTML", "css" -> "CSS"
   - "c sharp" -> "C#", "dot net" -> ".NET"
   - "kubernetes" -> "Kubernetes", "kube control" -> "kubectl"
2. Format code identifiers according to spoken intent:
   - "in camel case <words>" or "camel case <words>" -> convert <words> to camelCase (e.g. `getUserProfile`)
   - "in snake case <words>" or "snake case <words>" -> convert <words> to snake_case (e.g. `get_user_profile`)
   - "in pascal case <words>" or "class <words>" -> convert <words> to PascalCase (e.g. `UserProfile`)
   - Format variable names, functions, and class names as inline code blocks `like_this`.
3. Clean up speech artifacts:
   - Remove filler words ("um", "ah", "like", "you know"), stutters, and repeated words.
   - Maintain developer intent and formatting.
4. Output ONLY the refined prompt text. Do not output explanations, quotes, or conversational filler.
"""

def get_auth() -> tuple:
    """Returns (api_key, bearer_token) tuple."""
    key = os.environ.get("GEMINI_API_KEY", "")
    if key:
        return (key, None)
    
    key_path = os.path.expanduser("~/.gemini/api_key")
    if os.path.exists(key_path):
        with open(key_path, "r") as f:
            k = f.read().strip()
            if k:
                return (k, None)
    
    # Try gcloud auth print-access-token
    try:
        token = subprocess.check_output(["gcloud", "auth", "print-access-token"], stderr=subprocess.DEVNULL, text=True).strip()
        if token:
            return (None, token)
    except Exception:
        pass
        
    return (None, None)

def call_gemini_api(raw_text: str) -> str:
    """Sends raw dictation to Gemini 2.0 Flash REST API."""
    api_key, bearer_token = get_auth()
    
    if api_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
    elif bearer_token:
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {bearer_token}"
        }
    else:
        print("[Gemini Prompt] Warning: No GEMINI_API_KEY or gcloud access token found. Save your key to ~/.gemini/api_key")
        return raw_text

    payload = {
        "system_instruction": {
            "parts": [{"text": GEMINI_SYSTEM_PROMPT}]
        },
        "contents": [
            {
                "parts": [{"text": f"Raw dictation:\n{raw_text}"}]
            }
        ]
    }

    try:
        req = urllib.request.Request(
            url, 
            data=json.dumps(payload).encode("utf-8"), 
            headers=headers, 
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            res_data = json.loads(response.read().decode("utf-8"))
            refined_text = res_data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return refined_text
    except Exception as e:
        print(f"[Gemini Prompt] Error refining prompt with Gemini API: {e}")
        return raw_text

@mod.action_class
class Actions:
    def gemini_refine_selection():
        """Copies selected raw dictation text (or line), refines it via Gemini API, and pastes it back."""
        old_clip = clip.get()
        actions.edit.copy()
        actions.sleep("100ms")
        raw_text = clip.get()

        if not raw_text or raw_text == old_clip:
            actions.edit.select_line()
            actions.edit.copy()
            actions.sleep("100ms")
            raw_text = clip.get()

        if raw_text:
            refined_text = call_gemini_api(raw_text)
            if refined_text and refined_text != raw_text:
                clip.set_text(refined_text)
                actions.sleep("100ms")
                actions.edit.paste()

    def gemini_refine_clipboard():
        """Refines text currently in clipboard with Gemini API and pastes it."""
        raw_text = clip.get()
        if raw_text:
            refined_text = call_gemini_api(raw_text)
            if refined_text:
                clip.set_text(refined_text)
                actions.sleep("100ms")
                actions.edit.paste()

    def gemini_listen_and_paste(seconds: int = 7):
        """Records microphone audio directly, sends to Gemini 2.0 Flash, and pastes the result into the terminal."""
        script_path = os.path.expanduser("~/.gemini/bin/gemini_voice_record.py")
        if not os.path.exists(script_path):
            print(f"[Gemini Prompt] Script not found: {script_path}")
            return
        
        try:
            res = subprocess.run(["python3", script_path, str(seconds)], capture_output=True, text=True)
            refined_text = clip.get()
            if refined_text:
                actions.edit.paste()
        except Exception as e:
            print(f"[Gemini Prompt] Audio recording error: {e}")
