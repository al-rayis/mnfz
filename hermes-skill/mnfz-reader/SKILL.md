---
name: mnfz-reader
description: Connect Hermes Agent (WhatsApp, Telegram, CLI) to Mnfz (https://mnfz.tech) — search your Mnfz Agent Workspaces, read PDF pages, resolve chapters (EN & AR), pin sticky notes directly onto PDF margins, and reply with clickable Mnfz page deep links.
---

# Mnfz Agent Reader Skill (`mnfz-reader`)

Use this skill whenever the user asks about their books, papers, thesis, study notes, or Mnfz Agent Workspaces — including via **WhatsApp text or voice notes**.

## Prerequisites
Set these environment variables (get your token from **Mnfz → Mnfz Agent → Connect WhatsApp**):
```bash
export MNFZ_BASE_URL="https://mnfz.tech"
export MNFZ_API_TOKEN="mnfz_pat_..."
```

## Available Commands (`mnfz_tool.py`)

Run `python3 ~/.hermes/skills/mnfz-reader/mnfz_tool.py <command>`:

1. **List workspaces (`Spaces`):**
   ```bash
   python3 mnfz_tool.py list-spaces
   ```
2. **Inspect a workspace (attached PDFs + all notes):**
   ```bash
   python3 mnfz_tool.py get-space <space_id>
   ```
3. **Search across all PDFs & notes in a workspace:**
   ```bash
   python3 mnfz_tool.py search <space_id> "ORAFT governance"
   ```
4. **Read specific PDF pages (1–15 pages at a time):**
   ```bash
   python3 mnfz_tool.py read-pages <doc_id> --start 200 --end 205
   ```
5. **Get a PDF's chapters / table of contents:**
   ```bash
   python3 mnfz_tool.py chapters <doc_id>
   ```
6. **Pin a sticky note directly onto a PDF page or chapter (auto-resolves EN & AR chapter names!):**
   ```bash
   python3 mnfz_tool.py add-note \
     --doc <doc_id> \
     --space <space_id> \
     --chapter "Chapter 6" \
     --text "Compare ORAFT governance with baseline." \
     --tag critique \
     --source hermes
   ```
   *(Pass `--source voice_note` when the user sent a WhatsApp voice note!)*
7. **List notes for a document or workspace:**
   ```bash
   python3 mnfz_tool.py list-notes --space <space_id>
   ```

## Active-Reading Behavior Rules
- **Always include the clickable Mnfz deep link** returned by `add-note` or `search` (e.g. `https://mnfz.tech/?doc=...&page=204&note=...`) so the user can tap once in WhatsApp and land straight on that PDF page and highlighted sticky note.
- **Pin first, summarize second:** When the user says *"add a note for Chapter 6 about ..."*, immediately resolve the chapter and call `add-note`, then confirm the exact page number + deep link.
- **Socratic self-improvement:** When discussing a concept from a PDF, challenge assumptions, connect ideas across multiple documents in the same workspace, and offer to pin key breakthroughs to the margin.
- **Bilingual (Arabic & English):** Match the user's language naturally (including Arabic chapter hints like `"الفصل السادس"`).
