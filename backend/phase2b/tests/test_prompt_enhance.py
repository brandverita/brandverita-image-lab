"""Prompt enhancer tests — offline, no provider calls.
Run: python backend/phase2b/tests/test_prompt_enhance.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import prompt_enhance as pe  # noqa: E402

failures = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: failures.append(name)

def raises(fn, code):
    try: fn()
    except pe.EnhanceError as e: return code in e.code
    return False

check("empty prompt rejected", raises(lambda: pe.validate_input("   "), "prompt is required"))
check("over 2000 chars rejected", raises(lambda: pe.validate_input("a" * 2001), "exceeds"))
check("2000 chars accepted", pe.validate_input("a" * 2000) == "a" * 2000)
p = pe.build_payload(pe.PRIMARY_MODEL, "snowman")
check("max_tokens 200", p["max_tokens"] == 200)
check("primary model gemini flash lite", p["model"] == "google/gemini-2.5-flash-lite")
check("system prompt server-owned", p["messages"][0]["content"] == pe.SYSTEM_PROMPT and "50–90 words" in pe.SYSTEM_PROMPT)
check("strips quotes", pe.clean_output('"A snowy field."') == "A snowy field.")
check("strips label", pe.clean_output("Enhanced prompt: A field") == "A field")
check("output capped", len(pe.clean_output("b" * 3000)) == 2000)
check("empty output rejected", raises(lambda: pe.clean_output("  "), "enhance_empty"))
pe._calls.clear()
for i in range(pe.RATE_LIMIT): pe.check_rate("u", now=100.0 + i * 0.01)
check("rate limit hits 429", raises(lambda: pe.check_rate("u", now=101.0), "rate_limited"))
check("rate window resets", pe.check_rate("u", now=200.0) is None)
print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)
