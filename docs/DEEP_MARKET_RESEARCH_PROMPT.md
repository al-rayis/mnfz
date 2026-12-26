# Deep Market Research Prompt — Mnfz (`mnfz.tech`) Proactive Reading Strategy

Copy and paste the prompt below into a Deep Research agent (Gemini Deep Research, ChatGPT Deep Research, Perplexity, or an autonomous research agent):

---

```markdown
# Deep Market & Product Strategy Research: Finding Mnfz's Unfair Competitive Advantage in "Proactive Reading"

## 1. Context & Product Snapshot
You are a senior product strategist, edtech market researcher, and AI systems architect. Conduct deep, evidence-backed market and competitive research for **Mnfz** (`https://mnfz.tech`, open-source repo `github.com/al-rayis/mnfz`).

**What Mnfz is today:**
- A **free, open-source, solo-built** PDF-to-audio read-along and active study workspace with native **English and Arabic (RTL)** support.
- Core deterministic features already built: PDF rendering, synchronized word-by-word TTS highlighting (cloud + offline desktop previews for Mac & Windows), voice cloning, Photoshop-style toggleable layers on top of the PDF (page-anchored freehand ink pen, highlights, sticky notes, Critical Lens tags: Claim/Evidence/Critique/Link), Notes Mind Map, Reading Statistics & Skills/Fields Histograms, and an offline-first Socratic Study Buddy with lightweight Generative UI widgets (quiz cards, checklists, comparison matrices).
- **Founder's core concern:** After comparing Mnfz against incumbents like **Adobe Acrobat (AI Assistant)**, **Speechify**, **NotebookLM**, **Readwise Reader**, **Zotero**, **LiquidText**, **MarginNote**, **SciSpace**, and **NaturalReader**, the founder is worried people will dismiss Mnfz as "just another PDF/TTS/AI wrapper."
- **Core hypothesis to investigate:** Most existing tools optimize for **passive reading** (skimming, listening passively, or dumping an entire PDF into an AI summarizer that bypasses real learning). Mnfz's potential unfair advantage is **proactive, comprehension-first reading**—helping students and researchers *actively understand, question, retain, and build expertise* inside the document without clutter.
- **Additional video context to inspect/incorporate if accessible:** `https://youtube.com/shorts/7FywJ4adLnI?si=noxpvQAS5bbjRisT`

**Constraints that MUST govern every recommendation:**
- Free / open-source project run by **one solo developer** (minimal or $0 recurring cloud/API cost per user; BYOK or cheap/local inference strongly preferred).
- Target users include **non-technical students, PhD researchers, and general readers** in **English, Arabic, and bilingual (EN/AR) environments**.
- **Strict UX rule:** The reading experience must stay calm and uncluttered (paper first, tools second). Avoid "Clippy-like" interruptions or crowded toolbars.

---

## 2. Candidate Vision & Architecture Hypotheses to Stress-Test (Do NOT Blindly Validate)
The founder is considering building a next-generation proactive tool layer on top of Mnfz's deterministic reader. **Evaluate each component critically**—tell us which parts create a genuine moat and daily usefulness for students, which parts are over-engineered or premature for a solo project, and how each should be adapted or cut:

1. **Reusable LLM-Generated Reading Tools (Tool Registry):**
   - An LLM generates a reusable reading tool *once* from a user's natural-language request (English or Arabic), validates it against strict safety rules (allowlisted OpenUI components only, no arbitrary HTML/JS/external URLs, explicit minimal `input_scope` enforced server-side), versions it, and saves it so future runs execute fast without regenerating.
   - Categories: `summarise`, `quiz`, `flashcards`, `vocabulary`, `explain`, `translate`, `argument-map`, `revision`, `accessibility`.
2. **Proactive Decision Routing with a "System One" Decision Model (Jev by TypeSafe AI, or a Swappable Local Classifier):**
   - Use **Jev** (TypeSafe AI's fast, non-generative "System One" decision model that returns typed choices + calibrated confidence in ~70–500ms) behind an abstract `DecisionProvider` interface—not for text generation, only for context decisions at 4 moments:
     1. *Document opened:* classify document type and load a reading strategy.
     2. *Study Buddy opened:* rank the top 3 most helpful tools for the current page/goal/history.
     3. *Natural-language user request:* route to an existing saved tool vs. trigger new tool creation.
     4. *Paragraph pipeline:* classify paragraph type (`heading`, `main_text`, `table`, `footnote`, `reference`, `caption`) to decide read / skip / summarise automatically during audio playback.
   - Low-confidence fallback: never silently execute on sensitive documents; prompt the user or fall back cleanly.
3. **Automatic Document Categorisation & Tailored Reading Strategies:**
   - Classify documents into 10 genres (`academic_paper`, `thesis`, `textbook`, `novel`, `legal`, `medical`, `religious`, `report`, `slides`, `other`) using metadata, first pages, headings, abstract, ToC, references, language, and page count, with user-override persistence.
   - Load genre-specific proactive strategies (e.g., `academic_paper`: abstract first, claims/methods/results/limitations, skip references by default, argument map & critique tools; `textbook`: definitions, examples, exercises, flashcards, chapter quiz; `novel`: dialogue, character tracker, no-spoiler summaries; `legal`: clauses, obligations, dates, parties, risk flags; `medical`: glossary, dosage/date caution, no advice beyond document; `religious`: respectful reading, verse/section nav, translation comparison; `slides`: speaker-note flow, expand abbreviations).
4. **Guided User Tool Creation Flow + Shareable Tool Marketplace:**
   - Plain-language EN/AR tool creation with live preview on the current page, saved privately by default.
   - Public Marketplace with search/filter (category, document type, language), safety review (schema validation, prompt-injection check, permission check, test run), ratings, reports, version updates that cannot silently widen `input_scope`/permissions, and consent-gated installs.
5. **Generative UI (OpenUI) Scoped Strictly to Study Output:**
   - Core reader (PDF rendering, audio playback, word highlighting, transcript, accessibility, privacy/account/consent screens) stays 100% deterministic.
   - OpenUI allowlisted components (`flashcard`, `quiz`, `summary card`, `comparison table`, `timeline`, `vocabulary list`, `argument map`) render Study Buddy / tool output with full Arabic RTL, large text, dyslexia font, and keyboard support.

---

## 3. Research Questions to Answer (With Real Sources & Evidence)

### A. Deep Competitive Landscape & White-Space Analysis
1. Map the current competitive landscape across 4 adjacent categories:
   - **PDF + AI incumbents:** Adobe Acrobat AI Assistant, Foxit, PDFgear, Kami
   - **Audio / Read-Along readers:** Speechify, NaturalReader, Voice Dream Reader, ElevenReader
   - **Active Study / Research Readers:** LiquidText, MarginNote, Readwise Reader, Zotero + plugins, NotebookLM, SciSpace, Elicit, Anara/Unriddle
   - **Arabic / Bilingual Study Tools:** What actually exists today for Arabic RTL PDF-to-audio and active academic reading? Where do global tools systematically fail Arabic and bilingual (EN/AR) students?
2. Identify the exact **unmet gaps**:
   - Where do users complain most (Reddit, App Store/Chrome Web Store reviews, academic forums, TikTok/YouTube comments) about Adobe Acrobat, Speechify, NotebookLM, Readwise, and Zotero?
   - What is the proven failure mode of "passive AI summarization" in student learning (cognitive science / active recall / illusion of competence), and how do students actually want help *during* reading?

### B. Proactive Reading as a Competitive Moat
1. What does **"Proactive Reading"** look like when it is genuinely useful vs. intrusive/annoying (the "Clippy trap")? Cite concrete UX patterns from successful learning/productivity tools.
2. Evaluate the **System One (Jev / fast classifier) + System Two (LLM / Study Buddy)** split specifically for a reading app:
   - Compare Jev (TypeSafe AI) vs. lightweight local/open models (e.g., DeBERTa/ModernBERT/FastText/ONNX small classifiers or heuristics) on latency, cost for a free app, privacy (cloud vs. offline), and Arabic/English accuracy.
   - Which of the 4 routing moments (document classification, top-3 tool ranking, NL routing, paragraph read/skip/summarise) delivers the **highest immediate user delight**?

### C. Brutally Honest Feature Evaluation (Keep / Adapt / Defer / Cut)
Evaluate every single candidate feature from Section 2 (plus Mnfz's existing Photoshop-style layers, page-anchored drawing, voice cloning, and Skills Histograms) in a structured decision matrix scoring:
- **Student Usefulness (1–5)**
- **Uniqueness / Competitive Moat (1–5)**
- **Adoption Friction for Non-Technical Users (Low/Med/High)**
- **Solo-Developer Maintenance & Cost Burden (Low/Med/High)**
- **Verdict:** *Build Now (Core Wedge)* | *Build Next* | *Defer* | *Cut*

Specifically challenge:
- **Tool Marketplace cold-start problem:** Do non-technical students actually want to *build and publish tools* in a marketplace, or do they want 8–12 brilliantly crafted built-in genre strategies/tools first (like Obsidian/Notion templates vs. full plugin stores)?
- **10 Document Categories:** Which 2–3 categories represent the strongest beachhead wedge where Mnfz can be 10× better than Adobe Acrobat & Speechify?
- **Proactive Paragraph Skipping (read/skip/summarise tables, footnotes, citations, headers):** Could clean, smart audio-reading of academic/Arabic PDFs (skipping citation noise & headers automatically while summarizing tables aloud) be a killer feature on its own?

### D. Positioning, Differentiation & Beachhead Strategy
1. Define Mnfz's sharpest **1-sentence positioning statement** that immediately separates it from Adobe Acrobat, Speechify, and NotebookLM.
2. Recommend the **#1 beachhead user segment** (e.g., bilingual EN/AR university & PhD students, medical/engineering students, Arabic/Islamic texts readers, ADHD/dyslexic students) and explain why they will adopt Mnfz organically and share it.
3. Recommend **3–5 concrete, high-leverage "Proactive Reading" features** (either refined from the candidate list or newly discovered from research) that make a user say *"I can't go back to Adobe or Speechify after using this."*

### E. Practical 3-Phase Roadmap for a Solo Founder
Provide a realistic roadmap (**Phase 1: Core Proactive Wedge**, **Phase 2: Reusable Tools & Strategies**, **Phase 3: Ecosystem/Marketplace if validated**), explicitly including:
- Build order & validation metrics (how to test if students actually use a feature before building the next layer).
- Cost & privacy architecture (keeping it free/low-cost with strong pre-upload privacy trust).
- Biggest strategic risks and how to avoid building a bloated product.

---

## 4. Output Format Requirements
- Ground every competitive claim in real product capabilities, pricing, and documented user pain points (cite sources; do not invent statistics or user quotes).
- Be direct and skeptical: disagree with the founder's ideas whenever the market evidence points to a better or simpler path.
- Deliver:
  1. **Executive Verdict** (Where Mnfz's true unfair advantage actually lives).
  2. **Competitive Matrix** (Mnfz vs. Adobe Acrobat, Speechify, NotebookLM, Readwise Reader, Zotero, LiquidText, SciSpace — including Arabic/RTL & Proactive Reading columns).
  3. **Feature Stress-Test Matrix** (scoring every candidate feature from Section 2 with Keep/Adapt/Defer/Cut verdicts).
  4. **Deep Dive on Jev / System One vs. Local ML** for proactive reading & paragraph-pipeline audio filtering.
  5. **Recommended Positioning, Beachhead Persona & Top 5 Differentiating Features**.
  6. **Phased Solo-Founder Roadmap & Anti-Bloat Guardrails**.
```
