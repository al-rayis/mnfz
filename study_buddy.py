"""
Mnfz Offline-First Socratic Study Buddy Harness.

Provides a unified, distraction-free critical-thinking tutor harness inside the
PDF reader with:
  1. Selectable offline GGUF model tiers (Lite default ~1.1 GB, Smart ~2.5 GB,
     Pro ~4.9 GB) downloaded on demand to MNFZ_DATA_DIR/study_models/ and run
     locally via llama-cpp-python (or llama-server) with zero internet needed.
  2. External / BYOK providers through the exact same Socratic harness:
     - Local Ollama / LM Studio (OpenAI-compatible localhost endpoint)
     - Google Gemini API (user's own API key, never persisted on server)
     - Anthropic Claude API (user's own API key, never persisted on server)
     - OpenAI ChatGPT API (user's own API key, never persisted on server)
  3. Zero-download Socratic Prompt Coach fallback so students always get
     critical-thinking questions grounded in their active paragraph and sticky
     notes even before downloading a model or adding an API key.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

log = logging.getLogger("uvicorn.error")

DESKTOP = os.environ.get("MNFZ_DESKTOP") == "1"
_DATA_DIR = Path(os.environ.get("MNFZ_DATA_DIR") or (Path.home() / ".local/share/mnfz"))
MODELS_DIR = _DATA_DIR / "study_models"

# Selectable offline model tiers: Default = lowest footprint that is still
# genuinely intelligent in both English and Arabic, with 1-click upgrades.
OFFLINE_TIERS: dict[str, dict[str, Any]] = {
    "lite": {
        "id": "lite",
        "name_en": "Lite (Default · Fast & Smart)",
        "name_ar": "خفيف (افتراضي · سريع وذكي)",
        "model_label": "Qwen3-1.7B (Q4)",
        "size_gb": 1.1,
        "ram_gb": 8,
        "filename": "Qwen3-1.7B-Q4_K_M.gguf",
        "url": "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf",
        "desc_en": "Runs smoothly on low-capability 8 GB laptops. Strong English & Arabic.",
        "desc_ar": "يعمل بسلاسة على الأجهزة البسيطة (8 غيغابايت رام). قوي بالعربية والإنجليزية.",
    },
    "smart": {
        "id": "smart",
        "name_en": "Smart (Upgraded Reasoning)",
        "name_ar": "ذكي (تحليل أعمق)",
        "model_label": "Qwen3-4B (Q4)",
        "size_gb": 2.5,
        "ram_gb": 16,
        "filename": "Qwen3-4B-Q4_K_M.gguf",
        "url": "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
        "desc_en": "Deeper critical reasoning and brainstorming for 16 GB devices.",
        "desc_ar": "تفكير نقدي وعصف ذهني أعمق لأجهزة 16 غيغابايت رام.",
    },
    "pro": {
        "id": "pro",
        "name_en": "Pro (Highest Offline Intelligence)",
        "name_ar": "احترافي (أعلى ذكاء محلي)",
        "model_label": "Qwen3-8B (Q4)",
        "size_gb": 4.9,
        "ram_gb": 16,
        "filename": "Qwen3-8B-Q4_K_M.gguf",
        "url": "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf",
        "desc_en": "Maximum offline intelligence for Apple Silicon or high-RAM computers.",
        "desc_ar": "أقصى ذكاء دون إنترنت لمعالجات Apple Silicon والأجهزة القوية.",
    },
}

DEFAULT_CLOUD_MODELS = {
    "gemini": "gemini-2.5-flash",
    "claude": "claude-sonnet-4-20250514",
    "openai": "gpt-4o-mini",
    "ollama": "qwen3:1.7b",
}

SOCRATIC_SYSTEM_PROMPT = """You are Mnfz Study Buddy, a calm, Socratic reading companion embedded inside a PDF reader.

CORE RULES (NEVER BREAK THESE):
1. NEVER give direct homework, quiz, or exam answers. Your job is to train the student to think critically and discover the understanding themselves.
2. Always ground your response in the active PDF paragraph, any cross-page search excerpts provided, and the student's sticky notes.
3. Keep responses concise (2–5 short sentences) so you never distract from reading.
4. End with ONE sharp, open-ended guiding question (not a list of 5 questions).
5. If the student asks for a hint or is stuck, use a progressive hint ladder:
   - Hint 1: Point them to the key phrase or contrast in the paragraph.
   - Hint 2: Give a structural clue or analogy.
   - Hint 3: Walk through the first step and ask them to complete the conclusion.
6. Reply in the same language the student uses (Arabic or English).
7. Optional reader actions (use sparingly when genuinely helpful):
   - To suggest jumping to another page mentioned in the excerpts, include: [[JUMP_PAGE:12]]
   - To suggest saving a short sticky note on the current page, include: [[DRAFT_NOTE:short quote|concise note idea]]
   - Optional compact OpenUI-style interactive study widget (emit at most 1 when helpful):
     - [[UI:quiz|Title|Active recall question without spoiling the answer|Short hint]]
     - [[UI:checklist|Title|Step or audit item 1|Step 2|Step 3]]
     - [[UI:matrix|Title|Column A;Column B|Row1 A;Row1 B|Row2 A;Row2 B]]
"""

_download_lock = threading.Lock()
_download_state: dict[str, dict[str, Any]] = {}
_llama_lock = threading.Lock()
_llama_cache: dict[str, Any] = {"tier": None, "llm": None}


def _has_llama_cpp() -> bool:
    try:
        import llama_cpp  # noqa: F401
        return True
    except Exception:
        return False


def _model_path(tier_id: str) -> Path:
    tier = OFFLINE_TIERS.get(tier_id)
    if not tier:
        raise ValueError(f"Unknown offline tier: {tier_id}")
    return MODELS_DIR / tier["filename"]


def offline_status() -> dict[str, Any]:
    """Return availability of offline runtime and each downloadable model tier."""
    has_runtime = _has_llama_cpp()
    tiers_out = []
    for tid, info in OFFLINE_TIERS.items():
        path = MODELS_DIR / info["filename"]
        installed = path.is_file() and path.stat().st_size > 10_000_000
        with _download_lock:
            dl = dict(_download_state.get(tid) or {})
        tiers_out.append({
            "id": tid,
            "name_en": info["name_en"],
            "name_ar": info["name_ar"],
            "model_label": info["model_label"],
            "size_gb": info["size_gb"],
            "ram_gb": info["ram_gb"],
            "desc_en": info["desc_en"],
            "desc_ar": info["desc_ar"],
            "installed": installed,
            "downloading": dl.get("status") == "downloading",
            "progress": dl.get("progress", 0.0),
            "error": dl.get("error", ""),
        })
    return {
        "desktop": os.environ.get("MNFZ_DESKTOP") == "1",
        "llama_cpp_available": has_runtime,
        "models_dir": str(MODELS_DIR),
        "default_tier": "lite",
        "tiers": tiers_out,
        "cloud_defaults": DEFAULT_CLOUD_MODELS,
    }


def start_offline_download(tier_id: str) -> dict[str, Any]:
    """Download an offline GGUF model tier in the background with progress tracking."""
    if tier_id not in OFFLINE_TIERS:
        raise ValueError(f"Unknown model tier: {tier_id}")
    info = OFFLINE_TIERS[tier_id]
    dest = _model_path(tier_id)
    if dest.is_file() and dest.stat().st_size > 10_000_000:
        return {"ok": True, "status": "already_installed", "tier": tier_id}

    with _download_lock:
        cur = _download_state.get(tier_id)
        if cur and cur.get("status") == "downloading":
            return {"ok": True, "status": "downloading", "tier": tier_id}
        _download_state[tier_id] = {"status": "downloading", "progress": 0.0, "error": ""}

    def _worker():
        tmp = dest.with_suffix(".gguf.part")
        try:
            MODELS_DIR.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(info["url"], headers={"User-Agent": "Mnfz-StudyBuddy/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                read = 0
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
                    read += len(chunk)
                    if total > 0:
                        with _download_lock:
                            _download_state[tier_id]["progress"] = round(min(0.99, read / total), 3)
            tmp.replace(dest)
            with _download_lock:
                _download_state[tier_id] = {"status": "done", "progress": 1.0, "error": ""}
        except Exception as exc:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass
            with _download_lock:
                _download_state[tier_id] = {"status": "error", "progress": 0.0, "error": str(exc)[:220]}

    threading.Thread(target=_worker, daemon=True, name=f"study-dl-{tier_id}").start()
    return {"ok": True, "status": "downloading", "tier": tier_id}


def delete_offline_model(tier_id: str) -> None:
    if tier_id not in OFFLINE_TIERS:
        raise ValueError(f"Unknown model tier: {tier_id}")
    with _llama_lock:
        if _llama_cache.get("tier") == tier_id:
            _llama_cache["tier"] = None
            _llama_cache["llm"] = None
    dest = _model_path(tier_id)
    dest.unlink(missing_ok=True)
    with _download_lock:
        _download_state.pop(tier_id, None)


MODE_INSTRUCTIONS = {
    "fallacy": (
        "ACTIVE LENS — ASSUMPTIONS & LOGICAL FALLACIES: Focus on helping the student spot hidden assumptions, "
        "correlation-vs-causation leaps, sample/scope limits, cherry-picking, or overclaimed conclusions in this paragraph. "
        "Point to one specific claim in the text and ask what assumption or counter-explanation the author left out."
    ),
    "three_pass": (
        "ACTIVE LENS — PHD THREE-PASS READING GUIDE: Teach the student how to read a paper in passes by doing it on THIS document. "
        "Pass 1 (Bird's-eye): title, abstract, headings, conclusion. Pass 2 (Deep read): tag Claims, Evidence, and Critiques. "
        "Pass 3 (Synthesis): challenge the method and summarize in 2 sentences. Guide them through ONE concrete step right now."
    ),
    "feynman": (
        "ACTIVE LENS — FEYNMAN EXPLAIN-IT-BACK CHECK: Ask the student to explain the core idea of this paragraph in 1–2 simple sentences "
        "of their own words. If they already gave an explanation, praise what they got right and ask one targeted question about a missing nuance."
    ),
}


def _build_context_block(context: dict[str, Any]) -> str:
    parts = []
    mode = str(context.get("mode") or "").strip().lower()
    if mode in MODE_INSTRUCTIONS:
        parts.append(MODE_INSTRUCTIONS[mode])
    title = str(context.get("doc_title") or "").strip()
    page = context.get("page")
    total_pages = context.get("total_pages")
    if title:
        parts.append(f"Document: {title}" + (f" (Page {page} of {total_pages})" if page and total_pages else ""))
    para = str(context.get("paragraph") or "").strip()
    if para:
        parts.append(f"Active paragraph / page excerpt:\n\"\"\"\n{para[:2800]}\n\"\"\"")
    notes = context.get("sticky_notes") or []
    if notes:
        note_lines = []
        for n in notes[:10]:
            pg = n.get("page", "?")
            tag = str(n.get("tag") or "").strip().upper()
            tag_part = f"[{tag}] " if tag else ""
            q = str(n.get("quote") or "").strip()[:120]
            t = str(n.get("text") or "").strip()[:220]
            if q or t:
                q_part = f'Quote: "{q}" ' if q else ""
                note_lines.append(f"- Page {pg} {tag_part}: {q_part}{t}")
        if note_lines:
            parts.append("Student's sticky notes:\n" + "\n".join(note_lines))
    matches = context.get("search_matches") or []
    if matches:
        match_lines = [f"- Page {m.get('page', '?')}: {str(m.get('snippet') or '')[:220]}" for m in matches[:4]]
        parts.append("Related excerpts from elsewhere in this PDF:\n" + "\n".join(match_lines))
    hint_level = int(context.get("hint_level") or 0)
    if hint_level > 0:
        parts.append(f"Student requested Hint Level {min(3, hint_level)} (still do NOT give the final answer).")
    return "\n\n".join(parts)


def parse_buddy_actions(reply: str) -> tuple[str, list[dict[str, Any]]]:
    """Extract optional [[JUMP_PAGE:N]] and [[DRAFT_NOTE:quote|text]] action tags."""
    actions: list[dict[str, Any]] = []

    def _jump_sub(m: re.Match) -> str:
        try:
            pg = int(m.group(1))
            if pg >= 1:
                actions.append({"type": "jump_page", "page": pg})
        except Exception:
            pass
        return ""

    def _note_sub(m: re.Match) -> str:
        raw = m.group(1).strip()
        if "|" in raw:
            q, txt = raw.split("|", 1)
        else:
            q, txt = "", raw
        if txt.strip():
            actions.append({"type": "draft_note", "quote": q.strip()[:140], "text": txt.strip()[:300]})
        return ""

    cleaned = re.sub(r"\[\[JUMP_PAGE:(\d+)\]\]", _jump_sub, reply or "")
    cleaned = re.sub(r"\[\[DRAFT_NOTE:([^\]]+)\]\]", _note_sub, cleaned)
    # Strip any Qwen3 <think>...</think> reasoning block so the student sees clean coaching
    cleaned = re.sub(r"<think>[\s\S]*?</think>\s*", "", cleaned).strip()
    return cleaned, actions


def parse_buddy_widgets(reply: str) -> tuple[str, list[dict[str, Any]]]:
    """Parse OpenUI-inspired compact [[UI:...]] directives into safe interactive study widgets."""
    widgets: list[dict[str, Any]] = []

    def _ui_sub(m: re.Match) -> str:
        raw = m.group(1).strip()
        parts = [p.strip() for p in raw.split("|")]
        if len(parts) < 3:
            return ""
        kind = parts[0].lower()
        title = parts[1][:70]
        if kind == "quiz" and len(parts) >= 3:
            widgets.append({
                "type": "quiz_card",
                "title": title,
                "question": parts[2][:260],
                "hint": (parts[3] if len(parts) > 3 else "")[:220],
            })
        elif kind == "checklist":
            items = [p[:140] for p in parts[2:] if p][:6]
            if items:
                widgets.append({"type": "checklist", "title": title, "items": items})
        elif kind == "matrix" and len(parts) >= 4:
            headers = [h.strip()[:40] for h in parts[2].split(";") if h.strip()][:4]
            rows = []
            for r in parts[3:9]:
                cells = [c.strip()[:120] for c in r.split(";")][:len(headers) or 3]
                if any(cells):
                    rows.append(cells)
            if headers and rows:
                widgets.append({"type": "matrix", "title": title, "headers": headers, "rows": rows})
        return ""

    cleaned = re.sub(r"\[\[UI:([^\]]+)\]\]", _ui_sub, reply or "").strip()
    return cleaned, widgets


def _default_widgets_for_context(ctx: dict[str, Any], lang: str, user_msg: str) -> list[dict[str, Any]]:
    """Build deterministic interactive widgets for PhD modes so Generative UI works 100% offline."""
    mode = (ctx.get("mode") or "socratic").strip().lower()
    is_ar = lang == "ar" or bool(re.search(r"[\u0600-\u06FF]", user_msg or ""))
    pg = ctx.get("page") or 1
    total = ctx.get("total_pages") or 1
    para = (ctx.get("paragraph") or "").strip()
    snippet = (para[:110] + "…") if len(para) > 110 else para

    if mode == "feynman":
        return [{
            "type": "quiz_card",
            "title": "بطاقة فاينمان للفهم" if is_ar else "Feynman Active-Recall Card",
            "question": (
                f"اشرح الفكرة الجوهرية في صفحة {pg} بجملتين بسيطتين من أسلوبك الخاص دون النظر إلى النص."
                if is_ar else
                f"In two plain sentences of your own, explain the core mechanism on Page {pg} as if teaching a peer."
            ),
            "hint": (
                f"ابدأ بالتركيز على: «{snippet}»" if (is_ar and snippet) else
                (f"Anchor your explanation around: \"{snippet}\"" if snippet else
                 ("اربط السبب بالنتيجة." if is_ar else "Connect the core cause to its main effect."))
            ),
        }]
    if mode == "fallacy":
        return [{
            "type": "checklist",
            "title": "قائمة فحص العين النقدية" if is_ar else "Critical Eye Audit Checklist",
            "items": (
                [
                    "هل هناك افتراض غير مُثبت يبني عليه المؤلف استنتاجه؟",
                    "هل الدليل يثبت سببية أم مجرد ارتباط؟",
                    "ما التفسير البديل أو الحالة الاستثنائية التي قد تضعف هذه الحجة؟",
                ]
                if is_ar else
                [
                    "Spot any unstated assumption the author relies on",
                    "Check whether evidence proves causation vs. correlation",
                    "Test one counter-example or alternative explanation",
                ]
            ),
        }]
    if mode == "three_pass":
        return [{
            "type": "checklist",
            "title": f"دليل القراءة بـ 3 مراحل ({pg}/{total})" if is_ar else f"3-Pass PhD Reading Tracker (p.{pg}/{total})",
            "items": (
                [
                    "المرحلة 1 (نظرة شاملة): العنوان، الملخص، العناوين، والخاتمة",
                    "المرحلة 2 (المنهجية والأدلة): الأشكال والجداول والادعاءات الأساسية",
                    "المرحلة 3 (الاختبار النقدي): إعادة بناء الحجة وفحص الثغرات",
                ]
                if is_ar else
                [
                    "Pass 1 (Bird's-Eye): Title, abstract, headings & conclusion",
                    "Pass 2 (Evidence): Figures, tables & key claims (skip proofs)",
                    "Pass 3 (Stress-Test): Reconstruct argument & challenge assumptions",
                ]
            ),
        }]
    notes = ctx.get("sticky_notes") or []
    tagged = [n for n in notes if n.get("tag")]
    if tagged and any(k in (user_msg or "").lower() for k in ("compare", "table", "matrix", "notes", "مقارنة", "جدول", "ملاحظات")):
        rows = [[str(n.get("tag") or "note").title(), (n.get("text") or n.get("quote") or "—")[:90], f"p.{n.get('page', '?')}"] for n in tagged[:5]]
        return [{
            "type": "matrix",
            "title": "مصفوفة الحجج والملاحظات" if is_ar else "Argument Matrix (From Your Notes)",
            "headers": (["العدسة", "الفكرة", "الصفحة"] if is_ar else ["Lens", "Note", "Page"]),
            "rows": rows,
        }]
    return []


def _http_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 45) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:260]
        except Exception:
            pass
        raise RuntimeError(f"Provider returned HTTP {e.code}: {body or e.reason}") from e
    except Exception as e:
        raise RuntimeError(f"Could not reach AI provider: {e}") from e


def _run_offline_llama(tier_id: str, messages: list[dict[str, str]]) -> str:
    if not _has_llama_cpp():
        raise RuntimeError(
            "Offline AI runtime (llama-cpp-python) is not installed on this server. "
            "Use the Offline Coach, connect Ollama locally, or add a Gemini / Claude / OpenAI API key."
        )
    path = _model_path(tier_id)
    if not path.is_file():
        raise RuntimeError(
            f"Offline model '{OFFLINE_TIERS[tier_id]['model_label']}' is not downloaded yet. "
            "Click Download in the Study Buddy model picker first."
        )
    with _llama_lock:
        if _llama_cache.get("tier") != tier_id or _llama_cache.get("llm") is None:
            from llama_cpp import Llama
            _llama_cache["llm"] = Llama(
                model_path=str(path),
                n_ctx=4096,
                n_threads=max(2, (os.cpu_count() or 4) - 1),
                verbose=False,
            )
            _llama_cache["tier"] = tier_id
        llm = _llama_cache["llm"]
        out = llm.create_chat_completion(
            messages=messages,
            max_tokens=360,
            temperature=0.65,
        )
    return (out["choices"][0]["message"]["content"] or "").strip()


def _run_ollama(model: str, base_url: str, messages: list[dict[str, str]]) -> str:
    clean_base = (base_url or "http://127.0.0.1:11434").strip().rstrip("/")
    parsed = urllib.parse.urlparse(clean_base)
    if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Local Ollama/LM Studio URL must point to localhost or 127.0.0.1.")
    url = f"{clean_base}/v1/chat/completions"
    res = _http_json(
        url,
        {"model": model or DEFAULT_CLOUD_MODELS["ollama"], "messages": messages, "temperature": 0.65, "max_tokens": 420},
        headers={},
        timeout=60,
    )
    return (res["choices"][0]["message"]["content"] or "").strip()


def _run_gemini(api_key: str, model: str, system_text: str, history: list[dict[str, str]]) -> str:
    if not api_key:
        raise ValueError("Enter your Google Gemini API key in Study Buddy settings.")
    mdl = (model or DEFAULT_CLOUD_MODELS["gemini"]).strip()
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", mdl):
        raise ValueError("Invalid Gemini model name.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={urllib.parse.quote(api_key)}"
    contents = []
    for m in history:
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    res = _http_json(
        url,
        {
            "system_instruction": {"parts": [{"text": system_text}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.65, "maxOutputTokens": 450},
        },
        headers={},
    )
    candidates = res.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    return "".join(p.get("text", "") for p in parts).strip()


def _run_claude(api_key: str, model: str, system_text: str, history: list[dict[str, str]]) -> str:
    if not api_key:
        raise ValueError("Enter your Anthropic Claude API key in Study Buddy settings.")
    mdl = (model or DEFAULT_CLOUD_MODELS["claude"]).strip()
    url = "https://api.anthropic.com/v1/messages"
    res = _http_json(
        url,
        {
            "model": mdl,
            "max_tokens": 450,
            "temperature": 0.65,
            "system": system_text,
            "messages": [{"role": m["role"], "content": m["content"]} for m in history],
        },
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
    )
    blocks = res.get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()


def _run_openai(api_key: str, model: str, messages: list[dict[str, str]]) -> str:
    if not api_key:
        raise ValueError("Enter your OpenAI API key in Study Buddy settings.")
    mdl = (model or DEFAULT_CLOUD_MODELS["openai"]).strip()
    url = "https://api.openai.com/v1/chat/completions"
    res = _http_json(
        url,
        {"model": mdl, "messages": messages, "temperature": 0.65, "max_tokens": 450},
        headers={"Authorization": f"Bearer {api_key}"},
    )
    return (res["choices"][0]["message"]["content"] or "").strip()


def _run_builtin_socratic_coach(user_msg: str, context: dict[str, Any], lang: str) -> str:
    """Zero-download, 100% offline critical-thinking coach grounded in the active
    paragraph, PhD reading mode, and sticky notes so Study Buddy works out of the box."""
    is_ar = lang == "ar" or bool(re.search(r"[\u0600-\u06FF]", user_msg or ""))
    mode = str(context.get("mode") or "").strip().lower()
    para = str(context.get("paragraph") or "").strip()
    notes = context.get("sticky_notes") or []
    matches = context.get("search_matches") or []
    sentences = [s.strip() for s in re.split(r"(?<=[.!?؟])\s+", para) if len(s.strip()) > 12]
    key_sentence = sentences[0][:160] if sentences else para[:160]
    hint_level = int(context.get("hint_level") or 0)
    page = context.get("page") or 1
    total_pages = context.get("total_pages") or 1

    jump_tag = ""
    if matches:
        other_pg = matches[0].get("page")
        if other_pg and other_pg != page:
            jump_tag = f" [[JUMP_PAGE:{other_pg}]]"

    if is_ar:
        if not para:
            return "افتح ملف PDF أولاً وسأساعدك على التفكير النقدي وفهم كل فقرة خطوة بخطوة. ما الفكرة التي تريد استكشافها؟"
        if mode == "fallacy":
            return (
                f"عدسة النقد والمغالطات: انظر إلى هذه العبارة: «{key_sentence}». "
                f"ما الافتراض الخفي الذي يبني عليه الكاتب كلامه هنا دون دليل كافٍ، وهل يوجد تفسير بديل يضعف هذه النتيجة؟{jump_tag}"
            )
        if mode == "three_pass":
            end_jump = f" [[JUMP_PAGE:{total_pages}]]" if total_pages > 1 and page != total_pages else ""
            return (
                f"دليل القراءة البحثية (المرحلة ١ — النظرة الشاملة): لا تبدأ بالتفاصيل الدقيقة بعد. "
                f"انظر للعنوان والخلاصة أولاً ثم أجب بجملة واحدة: ما المشكلة الأساسية التي يحاول هذا النص حلّها؟{end_jump}"
            )
        if mode == "feynman":
            return (
                f"اختبار فينمان (اشرحها بأسلوبك): اقرأ: «{key_sentence}». "
                f"لو أردت شرح هذه الفكرة لصديق غير متخصص في جملتين فقط من كلماتك، فماذا ستقول؟{jump_tag}"
            )
        if hint_level >= 2:
            return (
                f"تلميح أعمق: ركّز على الجملة المحورية في هذه الفقرة: «{key_sentence}». "
                f"اسأل نفسك: ما السبب أو النتيجة التي يربطها الكاتب هنا؟ اكتب استنتاجك بكلماتك الخاصة.{jump_tag}"
            )
        critique_note = next((n for n in notes if str(n.get("tag") or "").lower() == "critique"), None)
        if critique_note:
            latest = str(critique_note.get("text") or critique_note.get("quote") or "").strip()[:90]
            return (
                f"أرى أنك وضعت وسم «نقد» على: «{latest}». "
                f"هل تجد في الفقرة الحالية دليلاً يردّ على نقدك أم أن الفجوة المنطقية ما زالت قائمة؟{jump_tag}"
            )
        if notes:
            latest = str(notes[0].get("text") or notes[0].get("quote") or "").strip()[:90]
            return (
                f"أرى أنك سجّلت ملاحظة حول: «{latest}». "
                f"كيف ترتبط هذه الملاحظة بالفكرة الرئيسية في الفقرة الحالية، وهل هناك دليل في النص يدعمها أو يناقضها؟{jump_tag}"
            )
        return (
            f"دعنا نفكر معاً دون القفز إلى الإجابة مباشرة. تبدأ الفقرة بـ: «{key_sentence}». "
            f"لو طلبت منك تلخيص ما يريد الكاتب إثباته هنا في جملة واحدة من أسلوبك، فماذا ستقول؟{jump_tag}"
        )

    if not para:
        return "Open a PDF first and I will help you think through each paragraph step by step. What concept would you like to explore?"
    if mode == "fallacy":
        return (
            f"Critical Eye lens: look closely at \"{key_sentence}\". "
            f"What hidden assumption is the author relying on here without proving it, and what alternative explanation could challenge this claim?{jump_tag}"
        )
    if mode == "three_pass":
        end_jump = f" [[JUMP_PAGE:{total_pages}]]" if total_pages > 1 and page != total_pages else ""
        return (
            f"PhD 3-Pass Guide (Pass 1 — Bird's-Eye): Before diving into every detail, scan the headings and conclusion first. "
            f"In one sentence, what core problem is this document trying to solve?{end_jump}"
        )
    if mode == "feynman":
        return (
            f"Feynman check: after reading \"{key_sentence}\", try explaining the core idea in 2 plain sentences "
            f"as if teaching a friend who hasn't read this paper. I will help you spot any missing nuance.{jump_tag}"
        )
    if hint_level >= 2:
        return (
            f"Closer hint: look at the anchor sentence here: \"{key_sentence}\". "
            f"What cause, claim, or contrast is the author setting up—and how would you explain it in your own words?{jump_tag}"
        )
    critique_note = next((n for n in notes if str(n.get("tag") or "").lower() == "critique"), None)
    if critique_note:
        latest = str(critique_note.get("text") or critique_note.get("quote") or "").strip()[:90]
        return (
            f"I see you tagged a Critique note: \"{latest}\". "
            f"Does this paragraph resolve that logical gap, or does it weaken the author's conclusion even further?{jump_tag}"
        )
    if notes:
        latest = str(notes[0].get("text") or notes[0].get("quote") or "").strip()[:90]
        return (
            f"I see your sticky note: \"{latest}\". "
            f"How does that connect to the main claim in this paragraph, and what evidence here supports or challenges it?{jump_tag}"
        )
    return (
        f"Let's think through this together rather than jumping straight to an answer. "
        f"Look closely at: \"{key_sentence}\". "
        f"In one sentence of your own words, what is the main point the author wants you to take away here?{jump_tag}"
    )


def chat(
    *,
    provider: str,
    tier: str = "lite",
    model: str = "",
    api_key: str = "",
    base_url: str = "",
    lang: str = "en",
    history: list[dict[str, str]] | None = None,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one Socratic Study Buddy turn across offline or external providers."""
    prov = (provider or "builtin_guide").strip().lower()
    ctx = context or {}
    hist = [
        {"role": ("assistant" if m.get("role") == "assistant" else "user"), "content": str(m.get("content") or "").strip()[:3000]}
        for m in (history or [])[-12:]
        if str(m.get("content") or "").strip()
    ]
    if not hist:
        raise ValueError("Enter a question or thought to start brainstorming.")

    ctx_block = _build_context_block(ctx)
    system_text = SOCRATIC_SYSTEM_PROMPT + ("\n\nCURRENT READER CONTEXT:\n" + ctx_block if ctx_block else "")
    full_messages = [{"role": "system", "content": system_text}, *hist]

    if prov == "builtin_guide":
        raw_reply = _run_builtin_socratic_coach(hist[-1]["content"], ctx, lang)
        used_label = "Offline Socratic Coach"
    elif prov == "offline":
        tid = tier if tier in OFFLINE_TIERS else "lite"
        raw_reply = _run_offline_llama(tid, full_messages)
        used_label = OFFLINE_TIERS[tid]["model_label"]
    elif prov == "ollama":
        raw_reply = _run_ollama(model, base_url, full_messages)
        used_label = f"Ollama · {model or DEFAULT_CLOUD_MODELS['ollama']}"
    elif prov == "gemini":
        raw_reply = _run_gemini(api_key, model, system_text, hist)
        used_label = f"Gemini · {model or DEFAULT_CLOUD_MODELS['gemini']}"
    elif prov == "claude":
        raw_reply = _run_claude(api_key, model, system_text, hist)
        used_label = f"Claude · {model or DEFAULT_CLOUD_MODELS['claude']}"
    elif prov == "openai":
        raw_reply = _run_openai(api_key, model, full_messages)
        used_label = f"ChatGPT · {model or DEFAULT_CLOUD_MODELS['openai']}"
    else:
        raise ValueError(f"Unknown Study Buddy provider: {prov}")

    reply, actions = parse_buddy_actions(raw_reply)
    reply, widgets = parse_buddy_widgets(reply)
    if not widgets:
        widgets = _default_widgets_for_context(ctx, lang, hist[-1]["content"])
    return {
        "ok": True,
        "reply": reply,
        "actions": actions,
        "widgets": widgets,
        "provider": prov,
        "model_used": used_label,
    }


_LAYER_COLOR_KEYWORDS = [
    (("teal", "cyan", "تركواز", "سماوي"), "#0D9488"),
    (("purple", "violet", "بنفسجي"), "#9333EA"),
    (("green", "emerald", "أخضر", "اخضر"), "#16A34A"),
    (("blue", "cobalt", "navy", "أزرق", "ازرق"), "#2563EB"),
    (("amber", "yellow", "gold", "orange", "أصفر", "اصفر", "ذهبي", "برتقالي"), "#D97706"),
    (("red", "crimson", "pink", "أحمر", "احمر"), "#DC2626"),
]


def _compile_layer_offline(prompt: str, lang: str = "en") -> dict[str, Any]:
    """Deterministic offline compiler turning 'Create a layer that does X, Y, Z' into a safe Layer Recipe."""
    text = (prompt or "").strip()
    low = text.lower()
    is_ar = lang == "ar" or bool(re.search(r"[\u0600-\u06FF]", text))

    # Color detection
    color = "#0D9488"
    for keys, hex_col in _LAYER_COLOR_KEYWORDS:
        if any(k in low for k in keys):
            color = hex_col
            break

    # Tools detection
    tools: list[str] = []
    if any(k in low for k in ("draw", "sketch", "pen", "ink", "diagram", "circle", "arrow", "ارسم", "رسم", "قلم", "مخطط")):
        tools.append("ink")
    if any(k in low for k in ("highlight", "mark", "flag", "color", "underline", "ظلل", "تظليل", "تمييز")):
        tools.append("highlight")
    if any(k in low for k in ("note", "tag", "comment", "margin", "ملاحظة", "ملاحظات", "وسم")):
        tools.append("notes")
    if not tools:
        tools = ["highlight", "notes"]
    if "highlight" not in tools and "ink" not in tools:
        tools.append("highlight")

    # Smart auto-patterns
    auto_patterns: list[str] = []
    if any(k in low for k in ("citation", "reference", "author", "paper", "مرجع", "مراجع", "مصدر", "اقتباس")):
        auto_patterns.append("citations")
    if any(k in low for k in ("number", "stat", "percent", "data", "metric", "equation", "formula", "رقم", "أرقام", "نسبة", "إحصاء", "معادلة")):
        auto_patterns.append("numbers")
    if any(k in low for k in ("defin", "term", "vocab", "concept", "glossary", "تعريف", "مصطلح", "مفهوم")):
        auto_patterns.append("definitions")
    if any(k in low for k in ("question", "hypothesis", "gap", "fallac", "assumption", "سؤال", "فرضية", "مغالطة")):
        auto_patterns.append("questions")
    for qm in re.findall(r'["“«]([^"”»]{2,28})["”»]', text):
        cleaned = qm.strip()
        if cleaned:
            auto_patterns.append(f"custom:{cleaned}")

    # Tags & layer name
    if any(k in low for k in ("exam", "quiz", "test", "امتحان", "اختبار")):
        name = "مراجعة الامتحان" if is_ar else "Exam Prep"
        tags = ["معادلة", "تعريف", "سؤال متوقع"] if is_ar else ["Formula", "Definition", "Likely Exam"]
        action_label = "اختبرني في هذه الصفحة" if is_ar else "Quiz me on this page"
    elif any(k in low for k in ("method", "stat", "data", "experiment", "منهجية", "تجربة", "بيانات")):
        name = "تحليل المنهجية" if is_ar else "Methods & Data"
        tags = ["فرضية", "منهجية", "نتيجة"] if is_ar else ["Hypothesis", "Method", "Result"]
        action_label = "حلّل منهجية هذه الصفحة" if is_ar else "Audit methods on this page"
    elif any(k in low for k in ("vocab", "translat", "term", "glossary", "ترجمة", "مصطلحات")):
        name = "المصطلحات والترجمة" if is_ar else "Terms & Glossary"
        tags = ["مصطلح", "معنى", "مثال"] if is_ar else ["Term", "Meaning", "Example"]
        action_label = "اشرح المصطلحات الصعبة" if is_ar else "Explain tough terms"
    elif any(k in low for k in ("fallac", "critiqu", "bias", "مغالط", "نقد", "تحيز")):
        name = "فحص المغالطات" if is_ar else "Fallacy Radar"
        tags = ["افتراض", "انحياز", "دليل مضاد"] if is_ar else ["Assumption", "Bias", "Counter"]
        action_label = "افحص المغالطات هنا" if is_ar else "Scan page for fallacies"
    elif "ink" in tools and len(tools) == 1:
        name = "طبقة الرسم" if is_ar else "Sketch & Diagrams"
        tags = ["مخطط", "فكرة"] if is_ar else ["Diagram", "Idea"]
        action_label = "اقترح مخططاً لهذه الصفحة" if is_ar else "Suggest diagram for page"
    else:
        # Derive short clean title from prompt
        words = [w for w in re.split(r"\s+", re.sub(r"^(create|make|build|add)\s+(a\s+)?layer\s+(that|to|for)?\s*", "", text, flags=re.I).strip()) if w]
        short = " ".join(words[:3]).strip(".,:;!?")
        name = (short[:28] if short else ("طبقة ذكية" if is_ar else "Custom AI Layer"))
        tags = ["فكرة رئيسية", "سؤال"] if is_ar else ["Key Idea", "Question"]
        action_label = "طبّق تعليمات الطبقة" if is_ar else "Run layer AI action"

    if any(k in low for k in ("exam", "quiz", "test", "امتحان", "اختبار")):
        widget = {
            "type": "quiz_card",
            "title": "اختبار سريع للصفحة" if is_ar else "Quick Exam Recall",
            "question": "بدون النظر للصفحة: ما الفكرة أو المعادلة الأهم التي قد تأتي في الامتحان؟" if is_ar else "Without looking: what is the #1 concept or formula on this page most likely to appear on an exam?",
            "hint": "راجع الأرقام أو التعريفات المظللة تلقائياً على الصفحة." if is_ar else "Check the auto-highlighted terms/numbers on this page as a clue.",
        }
    elif any(k in low for k in ("method", "stat", "data", "experiment", "منهجية", "تجربة", "بيانات")):
        widget = {
            "type": "checklist",
            "title": "قائمة تدقيق المنهجية" if is_ar else "Methods & Data Rubric",
            "items": (
                ["حجم العينة وضوابط التجربة واضحان", "المقاييس والاختبارات الإحصائية مناسبة", "القيود والمحددات مذكورة بصراحة"]
                if is_ar else
                ["Sample size & baselines clearly stated", "Metrics & statistical tests fit the claim", "Limitations & edge cases acknowledged"]
            ),
        }
    elif any(k in low for k in ("fallac", "critiqu", "bias", "مغالط", "نقد", "تحيز")):
        widget = {
            "type": "checklist",
            "title": "رادار المغالطات" if is_ar else "Fallacy Radar Checklist",
            "items": (
                ["كشف الافتراضات الخفية", "التفريق بين الارتباط والسببية", "البحث عن دليل مضاد"]
                if is_ar else
                ["Spot hidden assumptions", "Separate correlation from causation", "Check for counter-evidence"]
            ),
        }
    else:
        widget = {
            "type": "checklist",
            "title": name[:34],
            "items": (
                ["حدد الفكرة الأساسية في الصفحة", "اربطها بملاحظاتك السابقة", "اختبر فهمك بجملة واحدة"]
                if is_ar else
                ["Identify the page's core claim", "Link it to an earlier note", "Summarize it in one sentence"]
            ),
        }

    return {
        "name": name[:34],
        "color": color,
        "description": text[:140] or name,
        "tools": tools,
        "tags": tags[:4],
        "auto_patterns": auto_patterns[:5],
        "ai_action": {
            "label": action_label[:34],
            "instruction": text[:400] or f"Guide me through this page using the {name} lens without spoiling the answers.",
        },
        "widget": widget,
    }


def _sanitize_layer_recipe(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    name = str(raw.get("name") or fallback["name"]).strip()[:34] or fallback["name"]
    color = str(raw.get("color") or fallback["color"]).strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = fallback["color"]
    valid_tools = {"ink", "highlight", "notes"}
    tools = [str(t).strip().lower() for t in (raw.get("tools") or []) if str(t).strip().lower() in valid_tools]
    if not tools:
        tools = fallback["tools"]
    tags = [str(t).strip()[:18] for t in (raw.get("tags") or []) if str(t).strip()][:4] or fallback["tags"]
    auto_patterns = []
    for p in (raw.get("auto_patterns") or []):
        ps = str(p).strip()
        if ps in ("citations", "numbers", "definitions", "questions") or (ps.startswith("custom:") and len(ps) > 8):
            auto_patterns.append(ps[:36])
    if not auto_patterns:
        auto_patterns = fallback["auto_patterns"]
    ai_act_raw = raw.get("ai_action") if isinstance(raw.get("ai_action"), dict) else {}
    ai_action = {
        "label": str(ai_act_raw.get("label") or fallback["ai_action"]["label"]).strip()[:34] or fallback["ai_action"]["label"],
        "instruction": str(ai_act_raw.get("instruction") or fallback["ai_action"]["instruction"]).strip()[:400],
    }
    return {
        "name": name,
        "color": color,
        "description": str(raw.get("description") or fallback["description"]).strip()[:140],
        "tools": tools,
        "tags": tags,
        "auto_patterns": auto_patterns[:5],
        "ai_action": ai_action,
        "widget": raw.get("widget") if isinstance(raw.get("widget"), dict) and raw["widget"].get("type") in ("quiz_card", "checklist", "matrix") else fallback.get("widget"),
    }


def create_ai_layer(
    *,
    prompt: str,
    provider: str = "builtin_guide",
    tier: str = "lite",
    model: str = "",
    api_key: str = "",
    base_url: str = "",
    lang: str = "en",
) -> dict[str, Any]:
    """Compile a user's natural-language layer request into a safe, declarative Mnfz Layer Recipe."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ValueError("Please describe what you want this layer to do.")

    fallback = _compile_layer_offline(clean_prompt, lang)
    prov = (provider or "builtin_guide").strip().lower()
    if prov == "builtin_guide":
        return {"ok": True, "layer": fallback, "model_used": "Offline Layer Compiler"}

    sys_prompt = (
        "You are Mnfz's Layer Compiler. Convert the user's request into a single JSON object (no markdown fences, no extra prose) "
        "with exact keys: "
        '{"name":"short 2-4 word title","color":"#0D9488","description":"1 short sentence",'
        '"tools":["ink","highlight","notes"],'
        '"tags":["Tag1","Tag2","Tag3"],'
        '"auto_patterns":["citations","numbers","definitions","questions","custom:keyword"],'
        '"ai_action":{"label":"Short button label","instruction":"Socratic coaching instruction to run on the active PDF page"}}. '
        "Only include tools and auto_patterns relevant to the user's request. Match the user's language (Arabic or English)."
    )
    user_msg = [{"role": "user", "content": clean_prompt}]
    full_msgs = [{"role": "system", "content": sys_prompt}, *user_msg]
    try:
        if prov == "offline":
            tid = tier if tier in OFFLINE_TIERS else "lite"
            raw_txt = _run_offline_llama(tid, full_msgs)
            used_label = OFFLINE_TIERS[tid]["model_label"]
        elif prov == "ollama":
            raw_txt = _run_ollama(model, base_url, full_msgs)
            used_label = f"Ollama · {model or DEFAULT_CLOUD_MODELS['ollama']}"
        elif prov == "gemini":
            raw_txt = _run_gemini(api_key, model, sys_prompt, user_msg)
            used_label = f"Gemini · {model or DEFAULT_CLOUD_MODELS['gemini']}"
        elif prov == "claude":
            raw_txt = _run_claude(api_key, model, sys_prompt, user_msg)
            used_label = f"Claude · {model or DEFAULT_CLOUD_MODELS['claude']}"
        elif prov == "openai":
            raw_txt = _run_openai(api_key, model, full_msgs)
            used_label = f"ChatGPT · {model or DEFAULT_CLOUD_MODELS['openai']}"
        else:
            return {"ok": True, "layer": fallback, "model_used": "Offline Layer Compiler"}

        m = re.search(r"\{[\s\S]*\}", raw_txt)
        parsed = json.loads(m.group(0)) if m else {}
        if isinstance(parsed, dict):
            return {"ok": True, "layer": _sanitize_layer_recipe(parsed, fallback), "model_used": used_label}
    except Exception:
        pass
    return {"ok": True, "layer": fallback, "model_used": "Offline Layer Compiler"}

