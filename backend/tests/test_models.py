"""
Model isolation test — tests each Groq model independently.
Does NOT load Django or the embedding model (only needs GROQ_API_KEY).

Run:
    cd backend
    python tests/test_models.py
"""
import os
import sys
import time
from pathlib import Path

# Fix Windows cp1252 console encoding so Unicode in LLM responses doesn't crash print().
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Load .env directly — no Django needed for this script
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
if not GROQ_API_KEY:
    print("ERROR: GROQ_API_KEY not set in .env or environment")
    sys.exit(1)

try:
    from groq import Groq
except ImportError:
    print("ERROR: groq package not installed — run: pip install groq")
    sys.exit(1)

client = Groq(api_key=GROQ_API_KEY, timeout=15)

MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
]

RAG_CONTEXT = (
    "Employee Leave Policy: Employees are entitled to 20 days of annual leave per year. "
    "Leave must be approved by the manager at least 3 days in advance. "
    "Unused leave can be carried forward up to 10 days to the next year."
)

PROMPT_NO_RAG = "What is 2 + 2? Answer in one sentence."
PROMPT_WITH_RAG = (
    f"Context:\n{RAG_CONTEXT}\n\n"
    "Question: How many days of annual leave are employees entitled to? Answer in one sentence."
)
PROMPT_SUGGEST = (
    "You are an IT support agent. Generate a short reply (2-3 sentences) "
    "to this ticket: 'My laptop is overheating and shutting down.'"
)

results = {}

print("\n" + "=" * 60)
print("MODEL ISOLATION TEST")
print("=" * 60)

for model in MODELS:
    print(f"\n--- Testing: {model} ---")
    model_results = {"no_rag": None, "with_rag": None, "suggest": None, "errors": []}

    # TEST 1: Without RAG
    try:
        t0 = time.monotonic()
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": PROMPT_NO_RAG}],
            temperature=0,
            max_tokens=50,
        )
        elapsed = time.monotonic() - t0
        content = resp.choices[0].message.content.strip()
        model_results["no_rag"] = {"ok": True, "time": elapsed, "preview": content[:80]}
        print(f"  [PASS] No-RAG  : {elapsed:.2f}s → {content[:70]}")
    except Exception as e:
        model_results["no_rag"] = {"ok": False, "error": str(e)}
        model_results["errors"].append(f"no_rag: {e}")
        print(f"  [FAIL] No-RAG  : {e}")

    # TEST 2: With RAG context
    try:
        t0 = time.monotonic()
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": PROMPT_WITH_RAG}],
            temperature=0.1,
            max_tokens=100,
        )
        elapsed = time.monotonic() - t0
        content = resp.choices[0].message.content.strip()
        has_answer = "20" in content or "twenty" in content.lower()
        model_results["with_rag"] = {"ok": True, "time": elapsed, "preview": content[:80], "relevant": has_answer}
        relevance = "(uses context)" if has_answer else "(may not use context)"
        print(f"  [PASS] With-RAG: {elapsed:.2f}s → {content[:60]} {relevance}")
    except Exception as e:
        model_results["with_rag"] = {"ok": False, "error": str(e)}
        model_results["errors"].append(f"with_rag: {e}")
        print(f"  [FAIL] With-RAG: {e}")

    # TEST 3: AI Suggestion task
    try:
        t0 = time.monotonic()
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": PROMPT_SUGGEST}],
            temperature=0.3,
            max_tokens=200,
        )
        elapsed = time.monotonic() - t0
        content = resp.choices[0].message.content.strip()
        model_results["suggest"] = {"ok": True, "time": elapsed, "preview": content[:80]}
        print(f"  [PASS] Suggest : {elapsed:.2f}s → {content[:70]}")
    except Exception as e:
        model_results["suggest"] = {"ok": False, "error": str(e)}
        model_results["errors"].append(f"suggest: {e}")
        print(f"  [FAIL] Suggest : {e}")

    results[model] = model_results

# ── Summary ────────────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
print("SUMMARY")
print("=" * 60)
print(f"{'Model':<35} {'No-RAG':>8} {'With-RAG':>9} {'Suggest':>9} {'Errors':>6}")
print("-" * 60)

best_model = None
best_time = float("inf")

for model, r in results.items():
    def _s(t):
        if t is None:
            return "N/A"
        if not t.get("ok"):
            return "FAIL"
        return f"{t['time']:.2f}s"

    no_rag_ok = r["no_rag"] and r["no_rag"].get("ok")
    rag_ok = r["with_rag"] and r["with_rag"].get("ok")
    sug_ok = r["suggest"] and r["suggest"].get("ok")
    err_count = len(r["errors"])

    print(f"{model:<35} {_s(r['no_rag']):>8} {_s(r['with_rag']):>9} {_s(r['suggest']):>9} {err_count:>6}")

    if no_rag_ok and rag_ok and sug_ok:
        suggest_time = r["suggest"]["time"]
        if suggest_time < best_time:
            best_time = suggest_time
            best_model = model

print("-" * 60)
if best_model:
    print(f"\nRECOMMENDED MODEL: {best_model}  (suggest: {best_time:.2f}s)")
    print(f"\nUpdate groq_client.py to use: model=\"{best_model}\"")
else:
    print("\nNO FULLY WORKING MODEL FOUND — check errors above")

print()
