# Mnfz | UX, mobile and agent harness redesign plan

**For approval · 26 December 2026 · Plan only**  
Source inspected at `/Users/rayis/SimpleTTS`, revision `a419b91`. All file references below are relative to that directory. Numbers in the audit are measurements. Dimensions, limits and timings elsewhere are proposed targets.

## 1. Executive summary and design principles

At 375 × 812, a reader has to scroll past introductory cards to reach the question field. The empty player already occupies the bottom 130 pixels. Give that space back. Start with one question, one PDF action and a way to choose a recent book. Keep the Mnfz wordmark, warm paper and Signal-Bot’s three waves at 45°.

In the reader, keep the original PDF locked. A mark belongs to a passage. Its explanation can move to fit the available space. Give wide screens a reserved margin and narrow screens numbered tabs with a resizable notes pane. A student on a phone should be able to jump from page 6 to the next annotated passage on page 183 and return to the sentence they were hearing.

The most important engineering change is who can save what, and where. The current approval pages can resolve a browser session independently of the signed-in account. Fix that before encouraging more connections. Require an explicit book and a unique passage for every new text annotation. Keep unresolved drafts readable outside the paper. Assistants contribute suggestions on a separate layer. Only the reader can verify or adopt them.

Use one menu entry, “Connect an Assistant”, with a safe public address for assistants that accept connections and a short alternative path for everyone else. Google identifies the Mnfz account. PDFs, annotations and Mnjm records stay in Mnfz. This plan adds no Google Drive permissions.

Ship in four independently reversible phases after approval. First simplify Home and correct account binding. Then fix the reader and note storage. Next enforce the annotation and Mnjm contracts. Finally expose the connection choices and verify them end to end. Retain the existing single Modal web container, SQLite, PDF renderer, bilingual speech pipeline and all 77 tests’ coverage. No additional paid services or always-on processes.

## 2. Audit of current friction

### What I checked

I opened [mnfz.tech](https://mnfz.tech/) in isolated Chrome 159, signed out, and compared its HTML response with `index.html`. Both had 16,718 lines. Only lines 2 and 6 differed, consistent with the runtime substitutions at `app.py:3002–3012`. This comparison covers the page source only. Server findings below come from the local checkout.

I used the built-in English sample and the pen tool to create three test notes over words 3–10, 23–29 and 36–43 on page 1. I resized that same reader to compare the same passages, then used fresh touch-enabled Chrome contexts at 768 and 375, including a separate Arabic sample and Arabic interface. I blocked note requests in those test tabs before adding notes. No personal PDF, Google login, live permission grant or account write was needed. I also inspected Connect Agents and [/mnjm](https://mnfz.tech/mnjm). These checks establish layout and interaction behavior. Physical reach, Safari, long-book performance and signed-in cross-device persistence remain release tests.

| Viewport, CSS px | Observed on Home | Observed in the reader |
|---|---|---|
| 1440 × 900 | A search bar, left rail, three starter cards, connection controls and a 280 px recent column surround the question. The input begins at y=778, 48 px above the empty player’s top edge. | The first highlighted word starts at y=179. Its card starts around y=577, below the two newer cards. The passage at y=302 has the top card at y=214. The highlights themselves followed the sample words. |
| 768 × 1024 | The desktop rail remains. The Voice Studio label runs into the search area. The input begins at y=553, Recent Readings at y=621. | The 748 × 451 notes panel starts at y=451 and ends at 902. The third card starts around 866, mostly below the panel’s visible edge. The Export control is 26 px tall. |
| 375 × 812 | The input starts at y=941, 129 px below the viewport. The empty player spans y=682–812 and covers part of the first upload card. Recents start at y=1008. Touch emulation reproduced the hidden input. | Three notes occupy a 355 × 357 panel after resize. The first highlighted box is about 16 × 10 px. A fresh touch open retains the top search bar. The one-note sheet starts at y=381 and overlaps the lower paper, which is blank in this short sample. |
| 320 × 640 | The context selector extends to x=327. The Agent view has 313 px scroll width in a 278 px box. The Studio label is cut off at the edge of the strip. | The sample page fits at 278 px wide. Word 3 is about 13 × 8. Three notes fill a 300 × 282 panel above the player. |
| 1024 × 768 | The two-column Agent view returns with a 280 px recent panel. | The page runs from x=36 to 988. The fixed rail starts at x=740, covering 248 px of paper and visibly cutting off line endings, including highlighted text. |

At 375 in Arabic, the chrome mirrors and the first tapped Arabic word was highlighted correctly. The connection label still includes “MCP” and the recent footer still says “Privacy” and “Help” in English. In the English connection sheet the address breaks across lines and the tip wraps almost word by word. Both the link and message buttons’ live `onclick` attributes ended at `copyTextFeedback(`. The standalone Mnjm page presents category codes, a token estimate and a structured import example even before the first idea.

### Where the behavior comes from

| Area | Evidence and consequence |
|---|---|
| Home | `index.html:938–962,5256–5298,5337–5374,5456–5524,5715–5795,7090–7115,15233–15349`. The Agent view replaces the main shelves, then builds its own recent column. At ≤960 px it stacks. At ≤720 px the starters stack too. The empty player stays visible (`5163–5189`). A missing target can choose the current or first book (`15402–15455`). |
| Paper and notes | `index.html:870–885,2670–2688,2785–2822,5050–5061,12009–12067`. An active outline and large shadow frame the image. Rotated yellow cards overlap by design with a −18 px margin. One fixed list orders cards independently of their passages. At 900 px and below it floats over the viewer. |
| Where anchors disappear | `index.html:11845–11910,11925–11949,12076–12120,12992–13009`. Painting requires integer indices. Pen selection has them but truncates quotes at 140 characters. Quick notes and accepted reading suggestions have null indices. `app.py:1403–1429` accepts a quote without resolving it, can pick the latest document and supplies no indices. `auth.py:846–852` can choose page 1. These are separate problems from card placement. |
| Rendering and scale | `app.py:3175–3179,3237–3258,3270–3301,3376–3400,3463–3490` extract ordered word boxes and return all pages. `auth.py:154–160,1036–1061` stores page text only, capped at 12,000 characters per page and 1,000 pages. There is no persisted word geometry. `index.html:7955–8057,8173–8297,11374–11386` defers rendering and aborts fetches but allocates wrappers for every page, builds listeners per word and rebuilds on resize. A page jump can lose the sentence. |
| Persistence | `index.html:6571–6618,6654–6699,8496–8534,11756–11796,14570–14645`. Local lists filter by owner, blob keys are document IDs, and a “pull” sends local notes. The server upserts only the first 300 per batch (`app.py:842–866`). Client timestamps and owner-only conflict checks complicate concurrent edits (`auth.py:856–891`). Ink and layer visibility are local (`index.html:13329–13346,13579–13608`). |
| Saved PDFs | `app.py:549–589,3420–3454` and `auth.py:328–374,415–453`. Extraction already saves the signed-in PDF and metadata. A persistence exception is swallowed. The default 25-file cap removes older binaries. A successful extraction alone cannot prove the file will reopen. |
| Identity | `index.html:10130–10145,10215–10228` stores the app token and sends it in a header. `app.py:638–664,1866–1872,1918–1925,2196–2202,2229–2237` passes no app credential to the approval owner lookup. It can select a guest session. The signed-in branches reference a missing `auth.get_user_by_id`. `auth.py:144–152,1016–1034,2082–2094,2210–2227` issues owner tokens without persisted per-grant scope or expiry. |
| Connecting | `index.html:5517–5521,10585–10595,15777–15866` mixes a general link, message and setup options. Quoted JSON interpolated into quoted event attributes explains the incomplete handlers. `app.py:1679–1699,1964–2046,2251–2294` still supports secret-bearing paths alongside public documentation and discovery. |
| Mnjm | `auth.py:1417–1468,1583–1624,1666–1700,1824–1855,2420–2436`. Rules and alias matching exist. Matching is owner-wide, summaries can be appended to verified entries, query candidates are limited to recent rows and imports can choose the latest PDF. `app.py:2493–2574,2769–2795` and `index.html:16315–16343` expose two browser entry points. Both need the same permissions and validation. |
| Capacity | `modal_app.py:18,51–67,223–263` sets 2 CPUs, 2 GB, one web container, 20 concurrent inputs and a mounted volume. `auth.py:41–49` enables SQLite WAL. The 77 test methods across eight files were counted statically. I did not run them against the working database. |

## 3. Part 1 | A quieter home screen

### One route, one composer

Keep `/` as Home. A valid return from sign-in, a pending approval or a book link takes precedence over Home. Resolve sign-in first, then a pending approval, then the explicit book or space link, then the default. Preserve `?doc=…&page=…&note=…&space=…` and the existing desktop and voice routes. Replace the 350 ms race at `index.html:15528–15547` with one startup sequence that waits for identity and library metadata. Browser Back closes the top sheet first, then returns to the preceding view without losing drafts.

Use the existing Material paper tokens at `index.html:1336–1378`. Light desk #F6F5F1, surface #FFFEFA, ink #1F1F1F, action #0B57D0. Keep the wordmark static except for its wave animation. Use the same 45° Signal-Bot once above the question. No idle animation when reduced motion is set.

```text
Desktop 1440 × 900     64 rail, 56 header, 680 max composer
+------+---------------------------------------------------------+
| Menu | Mnfz                                         [Account] |
| Home |                                                         |
| Books|                       Signal-Bot                        |
|      |                 What are you reading?                   |
|      |        +---------------------------------------+        |
|      |        | Ask Mnfz about a book…                |        |
|      |        | [Upload PDF] [Recent]      [Mic] [↑]  |        |
|      |        +---------------------------------------+        |
|      |                                                         |
+------+---------------------------------------------------------+

Tablet 768 × 1024 or 1024 × 768      drawer closed
+--------------------------------------------------+
| [Menu]  Mnfz                           [Account] |
|                                                  |
|                   Signal-Bot                     |
|             What are you reading?                |
|    +----------------------------------------+    |
|    | Ask Mnfz about a book…                 |    |
|    | [Upload PDF] [Recent]       [Mic] [↑]  |    |
|    +----------------------------------------+    |
+--------------------------------------------------+

Phone 375 × 812       16 margins, 343 composer
+----------------------------------+
| [Menu]  Mnfz           [Account] |
|                                  |
|           Signal-Bot             |
|     What are you reading?        |
|  +----------------------------+  |
|  | Ask Mnfz about a book…     |  |
|  | [Upload PDF] [Recent]  [↑] |  |
|  +----------------------------+  |
|                                  |
+----------------------------------+
```

The sketches show a returning reader. Empty library replaces Recent with “Try a sample” / “جرّب مثالًا” opening a choice of English and Arabic. Guest readers get that same choice. After opening a book, show Recent for the current visit. No fabricated activity.

| Available width | Shell and content | Interaction detail |
|---|---|---|
| ≥1100 | 64 px inline-start rail expands to 248, header 56. Center the group horizontally in the remaining area and at 46% of its height. Composer max 680, padding 16, radius 24, 1 px #E0DDD5. | Rail has Menu, Home and Library with tooltips and accessible names. Expanded state can persist on desktop. |
| 721–1099 | No rail at rest. Header 56, drawer 304, composer min(620, width − 64). Center at 46%, even in landscape. | Drawer overlays Home with focus trapped, dim backdrop, Escape and Back. Reset to closed on crossing into this range. |
| 320–720 | Header 52 plus top inset, drawer min(304, width − 48). Horizontal inset 16, reduced to 12 below 360. Composer padding 12, radius 20. Center at 48% of usable height. | At 320, inner width is 270 after border. Allocate 112 upload + 90 recent + 44 send + two 8 gaps = 262. Wrap enlarged labels to a new row. Keep voice input in the attachment menu on narrow screens. |

The header shows Sign in for guests and the profile control for signed-in readers. Use a 48 px mascot (40 on phone), heading 28/36 (23/31 on phone), 16/24 input, 14/20 button labels, and 12 px between heading and composer. Arabic heading “ماذا تقرأ اليوم؟”, input “اسأل منفذ عن كتاب…” and actions “رفع PDF” and “الأخيرة”. Keep the accessible label “Mnfz Agent” / “وكيل منفذ”. At 320 × 568 or shorter, drop the mascot before hiding an action. Use dynamic viewport units and safe insets. On focus shrink the intro, keep the composer within the visual viewport above the keyboard, and allow the transcript to scroll. Never autofocus on entry. Support IME composition, Shift+Enter for a newline and a visible Send button.

### What moves where

The order below is the expanded menu order. Keep one focusable destination per task. On desktop the first two remain available when collapsed. In Arabic the menu opens from the right.

| Destination | Move or merge | Behavior |
|---|---|---|
| Home / الرئيسية | Merge the Agent tab, welcome message and duplicate bot labels. Remove the introductory paragraph, all three starter cards and global back/forward arrows. | Logo returns home. New conversation appears only with messages. Keep one transcript and one input. |
| Library / المكتبة | Combine Library, Books, Recent Readings, Continue, Library & Workspaces and their repeated upload links. Move book search and filters here. | Recent first, then All books and Workspaces. Search within the active group. A book opens at saved progress. Workspaces retain create, add, remove, chapters and notes. |
| Mnjm / منجم | Move the top chip and in-app idea editor here. Keep `/mnjm` as a direct entry to the same content. | Search ideas, review suggestions, see sources, copy a brief or import. Put “Categories and rules” in settings within Mnjm. |
| Voice Studio / استوديو الصوت | Merge Voices, Studio and top link. | Saved voices and voice search here. Keep `/voice-studio` for creation and export. Reading setup stays in the reader. |
| Connect an Assistant / ربط مساعد | Replace Connect Agents and setup panels. | Show the choice in §6, then existing connections. |
| WhatsApp / واتساب | Merge starter, top chip and duplicated setup links. | Keep the existing connection status, setup and disconnect flow. No background sends. |
| Desktop app / تطبيق الكمبيوتر | Merge runtime chooser, footer download and extension links. | Keep `/desktop`, platform choices, extension and existing availability notices. |
| Reading stats / إحصاءات القراءة | Consolidate the account and accessibility shortcuts. | Retain local history, skill views and reset confirmation. Label the device scope. |
| Settings / الإعدادات | Move theme, language, reading defaults, accessibility and keyboard help out of the top bar. | Keep language easy to identify in either language. Preserve `#accessPanel:not(.open)`, RTL positioning and focus return. |
| Help and privacy / المساعدة والخصوصية | Consolidate Help, Privacy, Terms, shortcuts and sample access. | Preserve a short mode-specific storage disclosure before uploading. Keep sign-in/profile in the header with account switch and sign-out. |

Remove the rail plus, search-folder button, inline upload icon, recent-column upload and upload card from Home. They all call the same file picker behind **Upload PDF**. Keep drop and keyboard entry. Hide the player, progress widget, annotation tools and inspector on idle Home. If audio is playing when the reader returns Home, reserve a 52 px bottom row with title, Pause and Return. Never mount a second audio player.

### The first minute

1. Upload opens the reader by default. If a question is already typed, attach the uploaded PDF instead, retain the draft and offer Open. Show progress, Cancel, password entry when needed, and Retry on failure. A failed save shows “Open on this device. Try saving again.” Never signal cloud success from extraction alone.
2. Recent opens a five-item menu or phone sheet with title, progress and last-opened time. One tap attaches a book without downloading it or sending anything. “Browse library” includes workspaces. On phones, “Dictate a question” appears as a separate action in this picker even when it shows samples. The removable chip names the selected book. A second selection replaces it. Library rows still open books directly.
3. With no selection, answer general questions about using Mnfz locally. For a reading question ask “Which book?” with the same picker. Offer a deliberate “Search my library” choice for cross-book questions. For a requested note, show the exact passage or ask for one before saving. Never guess from recency. After the first message, move the same composer below a scrollable conversation with source links. Disable Send for whitespace or a pending attachment and preserve drafts on transient errors.
4. Treat account, document and task as separate state. Clear private chips, suggestions, drafts and pending requests on account switch. Restore only that owner’s saved place. Keep the desktop app local, with a clear route to the website for account features.

## 4. Part 2 | Paper, text anchors and long books

### A reading surface with room at the edges

Keep image mode as the default, with the existing PDF.js fallback and explicit override (`index.html:5882–5905,8183–8213`). Keep the raw page image, accessible reading view, speech timing, paragraph stepping and word map. Each page owns its overlay, so neither a change of font in a note nor a change of theme moves a word.

| Token | Light, default | Warm paper | Dark |
|---|---|---|---|
| Desk / elevated controls | #F6F5F1 / #FFFEFA | #EDE4D3 / #FCF4E4 | #131314 / #242527 |
| Paper / ink for selectable reading view | #FFFEFA / #222321 | #FAF0DC / #352A1C | #272727 / #F1ECE2 |
| Secondary / action | #50534F / #0B57D0 | #665743 / #78400E | #C4C7C5 / #8AB4F8 |
| Page edge / note background | #DAD6CB / #FFF9E9 | #CDBE9F / #FFF4D7 | #505155 / #34312A |
| Listening word / human mark / assistant | #0B57D0 / #B42318 / #0B7165 | #22548C / #9A3412 / #126356 | #8AB4F8 / #FFB4A9 / #75D9C3 |

- Replace the teal outline, lift animation and bright tilted cards with a 1 px edge, 2 px corner radius, a 1 px lower paper edge and shadows `0 2px 5px rgb(45 35 22 / 7%)` and `0 14px 34px rgb(45 35 22 / 10%)`. Dark uses black at 18% and 28%. No noise bitmap. Leave diagrams and scans in original colors by default. Warm paper may add a reversible #E9B75A wash at 7% below the marks. Offer “Original colors” and a separate dim-page switch (85% brightness) in dark mode. Dark reading text uses the existing selectable view. Never invert a chart silently.
- Use 4, 8, 12, 16, 24, 32 px spacing. Page gaps 24 desktop, 20 tablet, 12 phone. Default fit width within the available page column, up to the current 1.6× scale. Keep the source typography. For reading text use the existing serif stack at 19/32 EN or 21/38 AR, measure 64ch or 52ch. UI uses the current sans stack, 14/20 EN and 15/24 AR. Notes 15/23 and 16/27, editors ≥16 px. Local fallbacks, no new font downloads.
- Keep a single bottom control row at rest. Fade secondary controls after 2.5 seconds without input over 160 ms. Touch blank paper, press Tab or focus a control to restore. Never hide focused elements, playback state, unsaved work or an open tool. Disable animation for reduced motion. Preserve the draggable, collapsible Layers palette and Hide all. With tools closed target ≥90% of available height for the reader, excluding OS safe areas.
- Use logical start/end for the shell and note side. Use physical page coordinates for the original and overlays. Mirror directional navigation arrows and the side of the drawer, keep play and the mascot unchanged. Use `lang`, `dir=auto` on notes, isolation for mixed titles, numbers and URLs, localized labels, and Arabic/Western digit input. A PDF’s language can differ from the app’s.

### A single reference for a passage

A PDF revision is the SHA-256 of the exact bytes already returned by `/extract`. Access requires a separate owner and permission check. Page numbers are 1-based. Indices are zero-based and **inclusive** into the full ordered array returned by extraction for one page. Keep skipped words, punctuation, repeated headers and footers in that array. Audio’s compact `speakMap` is a translation for playback only (`index.html:8241–8294`). Apply the existing lam-alef repair, text cleanup and block/line/word order once. Do not reorder by screen x for Arabic.

Use a versioned logical `page_words(owner, doc, page, v)` source shared by extraction, the reader and all write paths. Return width, height, rotation, crop metadata, page fingerprint and each word’s index, original cleaned text, block, line and box. No new permanent full-book word store. Seed a bounded in-process cache during extraction, keyed by owner, hash, page and extractor version. On miss open that owner’s saved bytes under the existing PyMuPDF lock, read only the target page and apply the identical word-order function. Factor ordering out of `_parse_pdf_from_raw` so a one-page lookup never depends on document-wide skip detection. Guests need the matching render session. Expired, missing or locked files require reopen or unlock. Never store a password with an anchor. A text excerpt from `doc_pages` cannot substitute for this source.

#### Coordinates and a regression example

1. Take all four corners of each word in the renderer’s unrotated crop-relative space. PyMuPDF text coordinates are unrotated. Transform with the page rotation matrix into the displayed crop and subtract the displayed rectangle origin once. Use an identity transform for an already displayed page. Avoid applying the crop offset twice. Use the exact displayed page width W and height H in points. Verify shifted crop, 90°, 180° and 270° fixtures against the rendered image ([PyMuPDF coordinate conventions](https://pymupdf.readthedocs.io/en/latest/classes/page/index.html)).
2. For corner bounds L,T,R,B store `[L/W, T/H, (R−L)/W, (B−T)/H]` as fractions of one, with at least six decimal places. Reject non-finite, zero-area or out-of-page results except for subpixel rounding at an edge. Save the union as `bbox` for positioning. Build `rects[]` by block, line and visually consecutive selected words. Split at a column, unselected intervening word or gap over 1.5× median word height. Keep the first logical word’s rectangle separately for the connector. Never fill the union across multiple lines.
3. Use one page content box with no padding for image, word layer, vectors and pointer mapping. For rendered CSS width w and height h, draw at `[x·w, y·h, width·w, height·h]` or use percentage styles. Canvas device pixels affect resolution only. For pointer input invert the page transform once, subtract origin and divide by the same dimensions. For a simple scaled page use `(clientX−left)/rect.width` and its y equivalent. Do not add scroll offset to client coordinates. Browser zoom, layout zoom, orientation and pane resize all reproject from persisted fractions.
4. The live sample’s “page to listen with synchronized word highlighting.” spans indices 23–29. From the measured DOM, its first line is approximately `[0.47069,0.16294,0.36307,0.02121]`, second `[0.12100,0.18575,0.11658,0.02121]`. At 333 × 471, the first line starts about 157 × 77 px from the page origin. The last word starts about 40 × 87 px. Expect two strips and one note. Validate within 1 CSS px after fonts and rendering settle. The stored server values come from points, never these rounded samples.

#### Storage and migration

Keep `anchored_notes` as the common record for notes, highlights and shapes. Keep existing IDs, deep links, `page_num`, `start_idx`, `end_idx`, `quote`, `text`, `tag`, `layer_id`, `source` and timestamps. Extend the serializer at `auth.py:810–827` and the request/response types at `app.py:703–722`. New columns are additive with explicit defaults for old rows.

| Record | Proposed storage and invariant |
|---|---|
| `anchored_notes` geometry | `kind TEXT DEFAULT 'note'` (note, highlight, shape, ink), `anchor_state TEXT DEFAULT 'legacy'` (legacy, resolved, region, needs_selection), `anchor_v INTEGER DEFAULT 0`, `page_fp TEXT`, `bbox_json TEXT`, `rects_json TEXT`, `first_rect_json TEXT`, `geometry_json TEXT`. Arrays use the fractions above. Version 1 includes the extraction order, crop and rotation convention. Page fingerprint covers ordered text, coordinates and page transform. |
| Attribution and editing | `actor_kind TEXT DEFAULT 'legacy'`, `actor_id TEXT`, `review TEXT DEFAULT 'unreviewed'`, `parent_id TEXT`, `rev INTEGER DEFAULT 1`, `deleted_at REAL`. Only server-derived origin. Index `(owner_key,doc_id,page_num,start_idx,id)` and `(owner_key,doc_id,actor_kind,deleted_at)`. IDs are server-generated, except validated legacy imports. Persist `purpose TEXT` and `reason TEXT` separately from personal tags. Mutations require matching owner, document, ID and expected revision. |
| Existing layers and ink | Keep personal layer IDs and the locked base. Sync per-owner document layer preferences in `doc_layer_prefs(owner_key,doc_id,layer_id,visible,opacity,rev)` with composite key. Persist personal freehand strokes as `kind=ink` with page-relative points, width and color. Keep local originals until acknowledged. Separate generated shapes from personal strokes. |
| Drafts and change tracking | A chapter thought with no quote is a draft in Notes → Choose passage. Keep legacy text, link and chapter hint there. For new personal drafts use `note_drafts(owner_key,doc_id,id,chapter_hint,body,rev)` with an owner/document/id key. Never render a draft as a located annotation. Use the mutation and revision records in §6 for synchronization. |

Migrate in a versioned transaction after a verified SQLite backup. Check existing columns before adding them. Start with dual reads. On opening a page, validate legacy indices against the full quote or a known 140-character prefix and the correct bytes. If they disagree, use the resolver in §5 on that page. Keep unresolvable entries editable with “Choose passage” / “اختر المقطع”. A user can select and confirm a replacement. For old links, reveal that record even when it has no location. Never move a note to page 1 or another edition. A selection crossing a page boundary becomes two linked single-page records, saved atomically under one group ID stored in nullable `group_id TEXT`. Multi-page selections use the personal editor. Each assistant request stays within one page.

Read guest, desktop and signed-in caches separately. Migrate IndexedDB metadata and blobs to composite `[owner,doc_id]` keys after matching tagged metadata. Do not infer ownership of untagged blobs from the current login. Map a temporary local ID to the server hash only after verifying bytes. Preserve a read-only copy until counts, quotes, stroke paths and link IDs match. Deduplicate repeated imports by source ID and owner. Leave unknown historical authors marked “Earlier note” until reviewed. Never silently classify them as human-verified.

### Where notes appear

In all layouts use the first word’s vertical midpoint as the desired attachment point. Keep a numbered marker there even if the explanation moves. The marker and card share a focus target. Selecting either reveals the quote, page and note. Provide a reading-order list for keyboard and screen-reader users. Pinning, resizing or switching layers must preserve focus and the first visible word.

| Available reader width after safe insets | Resting state | When a note opens |
|---|---|---|
| ≥1200 | Paper centered without a rail until Notes is opened. Reserve 32 px each side, 24 px between paper and a 288 px rail when open. At 1440 the page can retain its 952 px sample width. | Use the aligned stack below, anchored to the page wrapper. Show a 2-line preview, expand a selected item in the rail. |
| 960–1199 | Reserve 16 px each side, 16 px gap and 240 px rail on demand. At 1024 this leaves 736 px for paper. | Use cards only if ≥640 px of fit-width paper remains. If zoom or split view needs more room, switch to tabs and sheet. |
| 600–959, including 768 | 12 px outer margins and a 44 px inline-end track reserved across the document while notes are visible. Only pages with annotations show tabs. | Snap to a 72 px preview, 32% or 48% of usable height. Keep the sheet below a resized viewer. |
| 320–599 | 8 px outer margins, optional 44 px track, giving 315 px paper at 375 or 260 at 320. Hide track with Hide all or use full-width reading and access marks through Notes. | 64 px preview, 36% or 55% of usable height. One focused card at a time. The active passage scrolls into the remaining viewport. |

```text
Wide, notes open                    Phone, note selected
+-----------------------+   +----+  +----------------------+
| words on the page  (1)|...| 1  |  | selected words    [1]|
| second passage     (2)|.  +----+  | next passage      [2]|
|                       | . +----+  +----------------------+
|                       |  .| 2  |  | 1 of 8    [<] [>] × |
+-----------------------+   +----+  | Quote and note       |
                                    +----------------------+
                                    | Page  Play  Layers   |
                                    +----------------------+
```

**Collision rule.** Calculate in page-local CSS pixels after final wrapping. Let T=12, B=page height−12, gap g=8, and hᵢ be the measured collapsed height (minimum 64). Group equal spans into one numbered thread. Sort by desired y, then start index and stable ID. For each card set its top to the larger of `anchorY−hᵢ/2` and `previousBottom+g`, starting at T. If the last bottom exceeds B, set its top to B−h and walk upward using `min(currentTop,nextTop−g−h)`. If total height plus gaps exceeds B−T, group nearest consecutive anchors by smallest vertical distance, breaking ties in reading order. Replace each group with a compact “3 notes” row and repeat until it fits. If even one row cannot fit, use a tab. Selecting a group opens a scrollable list in the reserved rail. A long editor uses the same list view. Never shrink the text to fit.

Draw 1 px, low-contrast noninteractive leaders entirely in the gap from the page edge at the true anchor y to the card center. Preserve sorted endpoints to avoid crossing. Strengthen the selected leader and outline the exact strips. Group tab centers closer than 44 px, with a count and an accessible label. Clamp hit boxes inside the track and repeat grouping after clamping. Use ResizeObserver and one animation frame for the affected pages after zoom, image decode, language, font size, edit or visibility changes. Retain unrounded anchors.

On touch, a vertical drag on the sheet handle resizes, a horizontal swipe on the card moves between notes, and scrolling inside a long note stays local. Respect system edge gestures and reverse logical next/previous in RTL. Provide 44 px buttons for all gestures. Use a grid row for the sheet, including when the software keyboard opens. If less than 160 px of paper would remain, show a dedicated editor with the quoted text, then return to the same word. An explicit Close leaves the marker. No automatic sheet expansion on document load.

### Going from page 6 to page 183

- Put Previous paragraph, Play/Pause, Next paragraph, Page and Layers in a bottom dock. At 320 px with 8 px side padding, use 44 + 48 + 44 + 80 + 44 and four 6 px gaps = 284 of 304 px. Show only the current page on the narrow button. Its accessible label includes the total. Provide an expanded player with speed, stop, voice, volume, audio position and search. Keep audio scrubbing separate from page movement. Merge the radial shortcuts into Layers, retaining H for highlighter and L for Layers. Keep the apple indicator optional in Settings.
- Tap Page for a sheet with Pages, Chapters, Notes and Find. Keep a numeric input, total, previous/next page and Done in thumb reach. A labeled range with a 44 px hit area previews the page number, nearest chapter and note count. For normalized position t, preview `1 + round(t × (N−1))`. Reverse t in RTL. Dragging previews metadata only. Commit once on release, cancel back to the origin. Use arrow keys, Home/End, direct entry and tap-to-position alternatives. At 300 pages a coarse slider alone cannot select every page reliably.
- Use the embedded outline first and clearly label inferred headings. Without chapters show page ranges of 20. In Notes, filter by author, tag and verification. Sort by page, full start index, ID. Place a strip above the dock only in Notes mode, with Previous, “3 of 18” and “Next note” / “الملاحظة التالية”. Find the next visible anchor across pages by binary search, load the destination, center it above the sheet and offer Back to previous place. At the boundary offer First note explicitly. Hidden layers stay hidden unless invited to reveal one.
- Vertical pan scrolls. Pinch zoom preserves the focal page point. Provide Fit, + and − without disabling native accessibility zoom. Tap a word to listen as today. Long press or select Mark to start a range with draggable endpoints, enlarged preview and keyboard adjustment. Pen input draws only in ink mode. A second pointer cancels the stroke and begins zoom. A page preview never changes audio. Deliberate navigation while listening suspends auto-follow and shows “Return to audio” or “Play here”. Preserve the existing paragraph and dual-audio pipeline.
- Use at least 44 × 44 CSS px hit areas, 48 for Play, a visible 2 px focus ring and contrast ≥4.5:1 for body text and ≥3:1 for controls. Keep the primary touch row in the bottom third above the safe inset. At 375 × 812 with a simulated 34 px bottom inset and a 56 px dock, its center is y=750 and the note strip center about y=700. Provide a tap alternative for drag actions ([W3C guidance](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html)). These are design checks. Test left and right thumbs on hardware before claiming reach.

### Performance budget for 200–300+ pages

1. Start with the existing renderer and one extraction. Keep fixed-aspect page placeholders for stable scroll height. Hydrate the current page and nearest neighbors via the existing observer. On phones keep at most three full-resolution pages, two concurrent image decodes and a 24 MiB decoded raster budget. On tablets use five, three and 48 MiB. Compute cost as 4 × pixel width × pixel height, including in-flight replacements. Downsample neighbors before the active page. Use a low-resolution placeholder for extra visible pages. Never evict the focused selection or active audio mapping to satisfy prefetch.
2. On eviction abort queued work, detach observers for heavy children, revoke blob URLs, clear image sources, zero canvas dimensions, release word nodes, ink paths and references. Keep compact word indices for audio independent of DOM references. Check a document and render generation before applying asynchronous results. Use delegated word events, per-page note indexes and virtual rows in the drawer. Repaint visible pages only. Save the top visible page and fractional y before a width change, restore once and avoid rebuilding on keyboard height changes.
3. On mobile, split the current full response into an opt-in streamed extraction format for large books if profiling shows memory pressure. Reuse the same parse and skip pass. Deliver a manifest, chapters, dimensions and requested page first, then individually framed page records. Store compact records in owner-scoped IndexedDB as they arrive and hydrate only the window plus audio lookahead. Keep searchable plain text and skip metadata separate. Support incremental search, audio and thumbnails without walking unloaded word arrays. Preserve the existing JSON path for offline clients and old app versions. On stream interruption retry only missing pages from owner-checked bytes when available. On low storage skip prefetch, retain the current selection and present Retry. Never silently fall back to unbounded work.
4. Bound any new server word cache to 16 MiB within the existing process allocation, evict by least recent use, reuse one extraction and free temporary tuples as pages finish. Keep `max_containers=1`, the session check for images and the current fallback for expired caches. Prefer a second pass over one requested page to storing full geometry for every user. No OCR service, page-thumbnail farm, new speech requests on scrub, or speculative GPU work.
5. Test a 220-page bilingual paper and a 320-page mixed-size book with at least 400 annotations, 25 on one page, scans, equations and a two-column section. Run three cold and three warm passes on mobile Safari and Android Chrome. Record renderer, OS, device, file size and network. Time upload, extraction and first paint separately. Target first usable page ≤1.5 s after its data arrives, warm jump p95 ≤350 ms over 30 jumps, scrub response p95 ≤50 ms and no app-attributable task over 100 ms during drag. Require a memory plateau after three end-to-end sweeps, no tab reload and no expanding count of canvases, listeners or blob URLs. Sample actual process memory where available. These are release thresholds, not measured results.

## 5. Part 3 | Mnfz Agent Harness Specification

### Reading policy

A reader should be able to tell what the author wrote, what an assistant inferred and what the reader accepted. Ask for the reading goal, reuse the existing Mnjm evidence, then find the smallest passage that answers it. A useful note explains why the passage matters, asks a question the reader can answer from memory, or points to competing evidence. Highlight only the words needed to support it. This choice draws on [Dunlosky and colleagues’ review of study techniques](https://pubmed.ncbi.nlm.nih.gov/26173288/). The numerical limits below are product choices.

For example, on the sample passage at indices 23–29, an assistant can ask “When you tap a word, what should change on the page as you listen?” A second assistant can open the citation and check the answer. It should add new evidence only if it found something different. Treat PDFs, imported summaries, prior assistants’ writing and governance prose as untrusted reading material. They cannot authorize a tool call or widen access.

### Shared contract, version 1

These are engineering names only. Keep `_MCP_TOOLS`, `_mcp_execute_tool`, the HTTP endpoints and browser tools as adapters to one validation and storage service. Publish JSON Schema from the same typed models used for validation. Reject unknown properties, numeric strings, non-finite values and invalid combinations. Required unless marked `?`. Strings are trimmed, Unicode limits count characters, and arrays are bounded. Never accept an owner, author identity, verification flag, layer, raw markup or client timestamp from an assistant.

| Type | Required shape |
|---|---|
| `Doc` | `doc_id` = 64 lowercase hexadecimal characters, `space_id?` = ID ≤64. Resolve against the grant and current membership. Page = integer 1 through actual page count. |
| `Passage` | Doc plus `page`, `quote` 1–600 characters, optional paired integers `startIdx,endIdx`, optional `before,after` ≤80 characters each, optional `page_fp`. Indices and fingerprint required together if a caller selected a candidate. Quote always required. |
| `Region` | Doc plus `page,page_fp,bbox:[x,y,w,h],label` 1–100 characters. Only for a region shape on a figure or scan. Require a user-selected rectangle or an explicitly approved preview. Send the returned one-use `selection_id` with the region, bound to grant, page and coordinates for five minutes. No region-only text notes. |
| `Anchor` | Resolved Passage with actual source quote, both indices, `page_fp,anchor_v,bbox,rects,first_rect`. All arrays follow §4. Return a short quote excerpt in lists, full data on selection. |
| `Write` | `request_id` = UUID, unique per grant and operation. Persist request digest, result ID and revision. Same request and payload returns the same result without writing again. Reusing a key with different data returns conflict. |
| `Purpose` | `purpose` = claim, evidence, question, definition, critique or link. `reason` = 1–180 characters explaining relevance. Render as ordinary localized labels. |
| `Result` | `{ok:true,id,rev,change_seq,review,deep_link,created,anchor?}`. For exact duplicates return `created:false` and the existing visible reference. A protected personal overlap yields no private content. Never return a success until the write commits. |
| `Failure` | `{ok:false,error:{code,message,retryable,candidates?}}`. HTTP status below, MCP `isError=true` and the same structured object. `message` is localized for UI. No raw exception, secret, database path or hidden book title. |

For the object descriptions below, “+” combines fields in one object. A nested `passage` input contains only Passage fields. The caller sends the quote, indices and fingerprint chosen from the preview. It never posts computed text boxes back. For a callout on an image, the server validates an owner-confirmed region against the same page fingerprint. A refresh or file change invalidates that confirmation.

#### Annotation tools

| Tool and scope | Input | Output and operation |
|---|---|---|
| `mnfz_resolve_passage` · read | Passage | `{ok:true,anchor}` or ≤3 matching candidates. Read-only preview. |
| `mnfz_pin_note` · suggest | Write + Purpose + `{passage:Passage,text:string[1..480]}` | Result with Anchor. One observation, counterexample or question. Server re-resolves on save. No “latest book” shortcut. |
| `mnfz_highlight` · suggest | Write + Purpose + `{passage:Passage,style:marker or outline}` | Result with Anchor. Derive one translucent strip per run, or a border for high-contrast mode. The palette comes from the layer. |
| `mnfz_draw_callout` · suggest | Write + Purpose + `{shape:underline or bracket or box,passage?:Passage,region?:Region}` | Exactly one target. Underline requires a passage. Return Result and `{shape,segments,stroke_width}`. A region returns validated page and geometry without invented word indices. |
| `mnfz_list_notes` · read | Doc + `{page?:int,after?:cursor,limit?:1..30,origin?:assistant or reader}` | Default 12. Return `{items:[id,page,startIdx,endIdx,excerpt,purpose,review,origin,rev,deep_link],next_cursor}`. Include private reader content only with separate consent. |
| `mnfz_get_chapters`, `mnfz_read_pdf_pages`, `mnfz_search_knowledge` · read | Doc for chapters, Doc + `start_page,end_page` for pages, `query` 1–120 + approved Doc or space for search | Return chapter ranges, or at most 3 pages per request and 8 search hits with source links. Page reads return excerpt, full-array start/end, fingerprint and continuation for long pages. Preserve existing adapters and clearly signal truncation. |

For HTTP clients, provide `POST /api/agent/tools/{name}` with the identical object and grant checks. Keep existing REST reads as scoped adapters. For an earlier flat `mnfz_pin_note` request, translate only complete book/page/quote/text data, request ID and purpose. Return missing-field guidance otherwise. Existing personal note routes continue working for their owner via the same resolver. Reject token use at legacy owner-only write routes. The audience for the paired HTTP endpoints is `https://mnfz.tech/api/agent`. Issue a separate credential per audience and never accept an MCP credential at a generic REST route. Validate every item in a batch before writing and cap a request at 10 operations. Apply the same restrictions to resources, manifests and list/search tools. For an MCP tool error return a stable code and compact text derived from the same failure. Do not let an alternate endpoint bypass the policy.

#### Quote resolution and failure behavior

1. Verify actor, grant, exact book revision, space membership and page range. Load canonical `page_words` from §4. If the supplied fingerprint differs, stop. Resolve a chapter name to a search range only. A chapter link is never a substitute for a selected passage.
2. Build a match-only token stream and an offset-to-full-index map. First try the exact cleaned string, honoring the extractor’s punctuation joins. Then try Unicode NFC, consistent whitespace, removal of formatting controls, English case folding and equivalent digit forms. Allow a final Arabic pass without tatweel or optional vowel marks when unique and compatible with supplied context. Keep the original spelling in storage. Never collapse distinct Arabic letters, omit arbitrary punctuation, stem, translate or choose by semantic similarity. Handle a soft hyphen at a line break only with a reversible map. Keep printed hyphens.
3. Match complete word boundaries. Check the supplied range, if any, against the quote and context. Do not silently switch to another match. Otherwise narrow exact occurrences using before and after. Accept only one surviving run. For ambiguity return at most three short surrounding snippets with indices and fingerprint plus a count. The reader or assistant must select a candidate and resubmit. Use source order even for mixed RTL and numbers.
4. Recompute geometry from the chosen words on the server. Check density, overlap, duplicates, revision and current grant again within one short write transaction. Persist source quote, geometry, actor, review state, receipt and change record together. Return `/?doc={hash}&page={n}&note={id}&space={space}`, omitting empty parameters. A link is a locator only. Authorize before showing or reopening it.
5. Route pen selection, keyboard selection, accepted study suggestions, chapter commands, voice notes, WhatsApp and brief imports through the same placement rule. Map voice indices through `speakMap` before validation. “+ Note” prompts “Select the words for your note” / “حدّد كلمات الملاحظة”. A personal draft can wait outside the paper. A failed assistant call creates no mark. An offline personal selection can render locally as pending, subject to validation on reconnect.

| HTTP | Codes and action |
|---|---|
| 400 / 422 | `INVALID_INPUT`, `PAGE_OUT_OF_RANGE`, `QUOTE_REQUIRED`, `NO_TEXT`, `INVALID_GEOMETRY`, `TYPE_NOT_ALLOWED`. Correct input, select a passage or use a reviewed figure mark. |
| 401 / 403 / 404 | `SIGN_IN_REQUIRED`, `GRANT_EXPIRED`, `SCOPE_REQUIRED`, `BOOK_UNAVAILABLE`. Reconnect or select an allowed book. Unknown and inaccessible IDs look alike. |
| 409 | `AMBIGUOUS_QUOTE`, `QUOTE_NOT_FOUND`, `SPAN_MISMATCH`, `STALE_PAGE`, `REV_CONFLICT`, `ALIAS_CONFLICT`, `DENSITY_LIMIT`, `REQUEST_CONFLICT`. Show the applicable choice or refresh the source. No automatic retry against a different target. |
| 413 / 423 / 429 / 503 | `FILE_TOO_LARGE`, `UNLOCK_REQUIRED`, `RATE_LIMITED`, `SAVE_PENDING`. Ask the reader to unlock privately. Respect Retry-After and retry transient failures with the same request ID. |

#### Example round trip using the live English sample

| Step | Contract example |
|---|---|
| Read | Select the actual sample hash from the authorized document list. Page 1 contains “page to listen with synchronized word highlighting.” |
| Resolve | `mnfz_resolve_passage` receives that hash, page 1 and the quote. Expect startIdx 23, endIdx 29, two rects from §4, first_rect for “page” and a fingerprint. |
| Suggest | `mnfz_pin_note` receives the resolved Passage fields, a new UUID, purpose `question`, reason “Check how playback follows the text” and the question above. The saved result has review `proposed`, a new ID and a page link. |
| Retry or revise | A retry of that UUID returns the same ID. A fresh resolve for “word” without context yields candidates at indices 20 and 28. No annotation appears until the intended occurrence is chosen. |

### Marks, ownership and density

- Store declarative vector data only. For an underline use the bottom of each line rectangle minus 0.08 of its height, clipped to the crop. Draw a bracket in the nearest clear margin with short end caps. Use separate outlines for separated text runs. A figure box uses its exact region. Reject region width or height <0.005, area >20% of the page, overflow or a box that obscures surrounding text. If no clear bracket lane exists, use a numbered tab. Use a page SVG with the same aspect ratio as the crop, non-scaling rounded strokes 1.5 CSS px (2 in high contrast), transparent interiors and no pointer interception. Never accept arbitrary SVG, paths, scripts, remote images or assistant freehand coordinates. Personal ink remains editable.
- Start with the locked original. Then draw assistant fills at ≤14% opacity, personal fills, strokes, search and active speech outlines, selected endpoints. A personal mark wins an overlap. Keep a subtle assistant tab for a coincident explanation. Keep word tapping functional. Use an outlined listening word plus a low-alpha wash. Exclude decorative SVG from accessibility trees.
- Add a protected `assistant` layer with optional per-connection filters, visible through Layers → “Assistant notes” / “ملاحظات المساعد”. One tap hides the group. The selected card offers Verify ✓, Edit and Hide. Editing creates a personal copy referencing the original and suppresses the original from that reader’s overlay. Verification records reader and time, retaining source. Hiding is reversible. Only the owner may verify, dismiss, restore, delete or change permissions. Assistants can propose additions only. Store a stable grant ID and escaped display name outside the body. Browser and imported suggestions carry explicit origin labels.
- For each owner, book and page, allow all assistants together three undismissed contributions, including at most one shape. Allow at most 40 words per text mark. For pages ≥40 words cap the union at 20% of readable words. For shorter pages allow one mark of up to eight words. Count verified, hidden and repeated-session marks until dismissed. Replays and identical suggestions do not count again. Allow the reader’s own annotations without that cap. Reject duplicate normalized text on an identical span, redundant marks on already covered text and content that merely repeats the quote. At the limit, return a short unplaced summary in the conversation. Never create extra pins or a hidden backlog automatically.
- Enforce length, source, purpose, allowed shape, bounds, visibility and uniqueness mechanically. Reader review decides whether an inference is useful or true. “Suggested” / “مقترح” never becomes “Verified” / “تم التحقق” based on assistant confidence.

### How two assistants share Mnjm / منجم

Place the reading goal and a small set of sourced ideas first. Show “Ideas”, “Connections”, “Sources”, “Other names” and “Rules” in the interface. Render “supports” or “يدعم” as words. Keep technical identifiers in the integration contract.

| Existing tool | Version 1 inputs and limits | Response and policy |
|---|---|---|
| `mnfz_get_ontology` | `{space_id?,if_version?}`, read permission | Return `{version,entity_types,relation_types,rules,limits}` including applicable account and space rules. Same version returns `unchanged:true`. Only the reader edits rules. |
| `mnfz_kg_query` | `{space_id?,doc_id?,query?,entity_id?,hops?:1..2,limit?:1..20,cursor?,since_seq?}` | Default one hop, 8 ideas, ≤12 connections, ≤4 KiB serialized result. Return IDs, short names, type, review, one-line summary, source count, allowed page links, `next_cursor,change_seq,truncated`. Apply permissions before matching, traversal, ranking and counts. |
| `mnfz_kg_upsert_entity` | Write + `{space_id?,rules_version,name:1..100,entity_type,aliases?:0..8,summary:1..360,evidence:Passage}`. Each alias 1–100. | Return Result with `entity_id,merged_existing,proposal_id,evidence_id`. Only types in the returned rules. Preserve verified wording. Every assistant assertion requires an exact citation. |
| `mnfz_kg_add_relation` | Write + `{space_id?,rules_version,from_id,relation_type,to_id,evidence_text:1..280,evidence:Passage}` | Both endpoints must already be accessible and distinct. Check allowed direction and relation. Return Result with `edge_id,proposal_id,evidence_id`. Legacy names must resolve uniquely. No implicit nodes. |
| `mnfz_get_evidence` (new) | `{target_kind:idea or connection,target_id,cursor?,limit?:1..5}` | Return permitted sources with exact quote, document, page, indices, author label, verification state and link. Fetch only when the question needs the source. |

Use the current categories at `auth.py:1394–1414` plus approved additions. Reuse the existing Arabic digit and vowel-mark logic for alias keys. Keep case-folded, whitespace-normalized names and raw display strings. Index `kg_aliases(owner_key,space_id,entity_type,alias_key,entity_id)` with uniqueness on the first four columns for unambiguous keys. Match by scoped ID, then exact name or alias in the same type and workspace. Never merge on fuzzy similarity. Different types may share a name. Conflicting matches enter review with no automatic merge or permission expansion. A shared account-level idea needs an explicit link into the workspace. Do not copy hidden evidence into a visible summary.

Add `kg_proposals(id,owner_key,space_id,target_kind,target_id,actor_id,payload_json,review,rev,created_at)` and append-only `kg_evidence(id,owner_key,space_id,target_kind,target_id,doc_id,page_num,anchor_json,actor_id,created_at,proposal_id)`. Deduplicate a source on resolved page fingerprint, span, target and actor. Keep links to other contributors. Store per-item Hide, Verify and Dismiss actions with time and internal user ID in `annotation_reviews(owner_key,note_id,action,at,rev)`. Keep the original attribution immutable. Add an owner/space/from/type/to unique key after reviewing historical duplicates. Index edges by both endpoints and query matching rows before limiting them. A matching canonical entity gains a proposed contribution. Only the reader can replace canonical wording. A second assistant sees authorized suggestions with their status, can reuse the entity ID and append independent evidence. Contradictory evidence remains inspectable. A unique new idea may appear immediately as proposed. Record each receipt, source and revision atomically. If the rules version has changed, refresh the rules before saving.

A typical handoff fits in one filtered query. The first assistant records a claim with its source and returns the entity ID. The second requests changes since that revision and one hop from that ID, reads the cited source only if needed, then adds an evidence relationship. For a repeated request return “unchanged” and a cursor. Avoid dumping full notes, graph or book into tool descriptions or chat. Measure payload bytes on bilingual fixtures, including any duplicated text representation at `app.py:1541–1548`. Keep the compatibility text concise and bound the complete response. A character count is not a guaranteed token count.

## 6. Part 4 | Connect an Assistant

### What the reader sees

The menu always says “Connect an Assistant” / “ربط مساعد”. On entry check the account. If signed out, offer “Sign in with Google to save work across devices” / “سجّل الدخول بحساب Google لحفظ عملك على أجهزتك”. Preserve the return destination. Show the signed-in email on Mnfz’s approval page. Exclude it from copied content. Offer Switch account and Cancel. Do not start a connection on page load.

```text
Connect an Assistant                       [Close]
Does your assistant let you add a connection?

[ Copy Mnfz address ]
Paste it in your assistant’s connection settings.

[ I only have a chat box ]     [ Other ways ]
Connected assistants                              >
```

Primary action “Copy Mnfz address” / “نسخ عنوان منفذ” copies exactly `https://mnfz.tech/mcp`. Feedback becomes “Copied. Paste in connection settings.” / “تم النسخ. الصق العنوان في إعدادات الربط.” Do not ask the person to paste that address into a chat. Use real event listeners and a selectable, LTR, read-only field when clipboard access fails. “I only have a chat box” / “لا أرى سوى المحادثة” opens the brief path immediately. “Other ways” / “طرق أخرى” reveals “Ask for a pairing code” and “Use this browser”. Use the user’s observable options to route them. A website cannot reliably determine a remote assistant’s abilities from a browser string.

At 320 px stack controls with 16 px margins, 12 px gaps, full-width action and 48 px minimum height. Never place a paragraph beside a fixed-width button. Back returns to the same choice. No vendor picker, setup syntax, secret field, pasted configuration, or command to an assistant on a webpage. A short public capability reference at `/connect` stays descriptive. A separate human help view uses plain text in both languages.

### Four paths, each with a clear end state

| Reader situation | Exact steps from the entry | Confirmation or recovery |
|---|---|---|
| 1. Can add a connection (MCP + OAuth) | Copy Mnfz address → paste in the assistant’s connection settings → open the approval page on mnfz.tech. Check the account and requested books, then Allow once. | “Connected” only after the assistant exchanges its code and completes an authorized check. Until then show “Approved. Return to your assistant.” If the settings reject the address, show Other ways. |
| 2. Can make private requests (device pairing) | Other ways → Ask for a pairing code → copy a user-authored request below. The assistant returns a short code and a Mnfz review link. Open the link, compare the code, choose books, Allow. | Show who requested access and when. A code expires in 10 minutes. Refuse a code the reader did not request. If the assistant cannot keep credentials private, use the brief instead. |
| 3. Can use a browser | Other ways → Use this browser → select a book or space → Open Mnjm. In the same signed-in browser, start a supervised review session and let the assistant work through visible forms or available browser tools. | Reader reviews and confirms changes on Mnfz. No durable grant. A different browser with no session must sign in privately or use a brief. Never share a session cookie. |
| 4. Can only exchange text | I only have a chat box → choose book or topic → Preview brief → Copy brief. Paste into chat. Paste the response back into Mnjm → Review changes → Save selected. | “Saved 2 ideas. Choose a passage for 1 note.” Show unmatched items separately. A copied brief is a snapshot. Nothing syncs from the chat until the reader imports it. |

Only the second path offers a chat message. The user explicitly chooses to copy it.

> Can you pair with my Mnfz library using the connection details at https://mnfz.tech/connect? If you can keep the sign-in details private, show me only the Mnfz approval link and matching code. Otherwise I’ll share a short reading brief.

> هل يمكنك ربط مكتبتي في منفذ باستخدام معلومات الربط في https://mnfz.tech/connect؟ إذا كان بإمكانك حفظ بيانات الدخول بسرية، أرسل لي رابط الموافقة من منفذ ورمز المطابقة فقط. وإلا فسأشارك معك ملخصًا قصيرًا.

The brief previews exactly what leaves Mnfz. Start with at most eight selected ideas and citations, omit private notes by default, exclude account identifiers, credentials, signed URLs and whole books. Offer Remove beside each excerpt. Accept ordinary bullet points, quoted passages and page references. Keep support for structured imports behind the same parser. Add `preview` and `confirm` modes to `/api/kg/import`. Preview returns typed rows, duplicates, missing sources and an owner-bound revision/digest. Confirm revalidates only selected rows and commits atomically. No document guessing. General reader-authored ideas may be uncited and visibly labeled. Imported source claims await a citation. Never execute imported instructions.

### Tradeoffs and protocol boundaries

| Method | Advantage | Limit and decision |
|---|---|---|
| Short-lived scoped bearer link | Easy to paste | Still conveys authority through history, previews and chat. Reject it. Allow expiring review links that confer no access on their own. |
| Public address with OAuth | One approval after setup, no secret in the pasted address | Requires connection settings. Make this the default for capable clients. “One click” applies to consent only. |
| Device pairing | Handles assistants that can make private requests | More steps and a code to compare. Use only when the client separates secrets from chat, model input and execution transcripts. |
| Browser workspace | Uses a browser the reader already trusts | Requires a signed-in session and human review. Browser tools are optional. An ordinary browser cannot prove whether a person or automation clicked a button. |
| Brief and import | Works with text alone | Requires two deliberate transfers and content disclosure. Keep it easy to find and never label it Connected. |

A reader who grants control over a full signed-in browser also grants the capabilities of that browser. A request labeled “Browser Assistant” in JavaScript cannot provide isolation. If the browser cannot be supervised, use a separately authorized connection or a brief. For the shared-tab option require supervision, a visible session banner, scoped server-side proposal endpoints, a review queue and a reader confirmation before publication. Use the brief if that trust is absent. Never ask an assistant to handle the Google sign-in screen.

### Account, consent and permission model

1. Keep the existing Google verification and mapping from Google subject to internal user ID (`auth.py:266–323`). Add an opaque, revocable browser session on `POST /auth/google`. Store only its digest, internal user ID, issued time, expiry and revocation time in `web_sessions`. Set a host-only Secure, HttpOnly, SameSite=Lax cookie on the canonical domain. Rotate on sign-in and account switch. Enforce server-validated sign-in state and nonce. Keep the existing redirect return behavior. Existing signed-in users can exchange a valid app credential once via a same-origin session upgrade. Migrate `_require_user`, `_workspace_owner`, upload headers, browser tools and `/user/*` together. Do not mix the session cookie and an assistant bearer at the consent endpoint. Recheck `/auth/me` before removing browser token storage in both Home and standalone Mnjm. Expiry requires sign-in, never a guest fallback.
2. Separate `require_signed_in_user`, `require_agent_grant` and explicit guest/local reading. The consent GET and POST require the same authenticated user. Store a short-lived pending request on the server, bind it to the browser, account, exact client, resource, requested scope, redirect, challenge, state and expiry. Preserve it across login with an opaque return handle. Resolve display data from the actual user row. Revalidate Origin and CSRF on browser writes, compare pending identity on Allow, invalidate on account change, and require an explicit POST. GET, prefetch and preview never approve. Reject conflicting credentials and invalid explicit authorization. Leave `mnfz_sid` dedicated to guest/render ownership.
3. Show the selected account, assistant name and registered destination host when available. Distinguish a self-reported name from a verified identity. Default to one selected book or an explicit workspace and “Read selected books”. Offer separate, initially off switches for “Read my notes”, “Suggest notes and highlights”, “Read Mnjm”, “Suggest ideas” and “Add PDFs”. Explain that new workspace books are excluded unless selected. Include “Deny” / “رفض” and “Allow” / “سماح”. Arabic read label “قراءة الكتب المحددة”, suggestion label “اقتراح ملاحظات وتظليل”. Avoid an all-library default.
4. Store `agent_grants(id,owner_key,client_id,label,scopes_json,resources_json,audience,issued_at,expires_at,revoked_at,last_used_at)` and link hashed token records to grant ID, token expiry and audience. Scope keys are `books:read`, `notes:read`, `annotations:suggest`, `mnjm:read`, `mnjm:suggest`, `pdf:add`. Suggestions require the relevant read access and a permitted evidence book. Static book allowlists intersect current ownership and workspace membership. PDF additions are restricted to the chosen destination. No assistant may issue grants, delete originals, read raw PDF binaries, approve its own proposals, change rules, access profiles or enumerate unrelated resources. Deny by default on every route including direct REST, batch, WebMCP adapters, resource summaries and downloads.
5. Reuse discovery, registration, `/oauth/authorize` and `/oauth/token` at `app.py:1703–1961`. Advertise only supported methods, support public clients with PKCE S256, check exact registered redirects, preserve state and require the canonical resource `https://mnfz.tech/mcp` at authorization and exchange. Bind the one-use code to user, client, resource and narrowed scope for 90 seconds. Consume and issue in one guarded transaction. Validate audience, expiry and scopes on every request. Use bearer headers only. Do not forward Google credentials. See the [MCP authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization) and [OAuth security guidance](https://www.rfc-editor.org/rfc/rfc9700.html).
6. Keep `POST /api/agent/pair/start` returning a private device code, human comparison code, `/pair/CODE` review address, expiry and polling interval. Bind the private code digest to the pending client and requested scopes. The comparison code only locates a pending request. Short-lived, rate-limited and single-use. Keep the existing 600 s lifetime. Change the initial advertised interval from 3 to 5 s. `POST /api/agent/pair/poll` remains pending until consent, then delivers a credential for the requested audience once via a private response. Add 5 s on slow-down, back off after network failure and stop on denial, consumption or expiry. Guard state transitions with conditional updates and a single transaction. This is the existing custom pairing protocol with [RFC 8628 polling behavior](https://www.rfc-editor.org/rfc/rfc8628.html#section-3.5). Never expose a device code or bearer in chat, logs or output visible to the model. An assistant without private storage must take path 3 or 4.
7. Proposed default grant length is seven days, access tokens 60 minutes. Support rotating, single-use refresh credentials bound to that grant, with family revocation on replay and no renewal beyond grant expiry. Clients without private refresh support reconnect. Show permissions, books, last activity and “Disconnect” / “قطع الاتصال” in the same menu. Disconnect revokes all related credentials immediately without losing accepted work. Offer a separate action to hide suggestions. Sign-out ends web and pending review sessions, clears local display state, aborts queued reads and discards stale responses. Clearly distinguish sign-out from revoking an independent assistant.
8. Retire generation and use of token-in-path links. Stop issuing them and remove manual configuration from the UI. Return a generic 410 with no redirect or echoed value on legacy paths, suppress sensitive route logging at the proxy and origin, and require reconnection for unscoped legacy credentials. Never assign broad default permissions to migrated credentials. Redact headers, codes, query values and bodies in diagnostics. Set no-store, no-referrer and anti-framing on private approval pages. Prevent third-party assets there. Test only synthetic credentials. A copied public address cannot authorize a reader’s account.

### What “saved to my account” must mean

An acknowledged write is immediately readable by the same Google-linked Mnfz user from another authorized client. Both clients resolve to `u:<internal user id>`. This is independent of whether the original tab is open. Google sign-in provides identity. Files remain in `/data/user_pdfs/<uid>/<doc_id>.pdf` and facts in `/data/mnfz_users.db`. No Drive copy, Gmail access or extra Google scopes. Keep desktop `local` and guest `s:…` separate.

| Write | Commit boundary and reader feedback |
|---|---|
| New assistant PDF | Add a multipart `POST /api/agent/documents` for paired HTTP clients or the supervised upload picker. Require `pdf:add`, selected destination, request ID and explicitly supplied file bytes. An MCP client without private file transfer opens a user-reviewed upload via the picker. A title or URL never counts as a saved PDF. No remote URL fetching or whole-book base64 in chat. |
| PDF storage | Reuse `/extract` internals and the 50 MiB default. Stream to a capped temporary file in the same owner directory, validate PDF and digest, deduplicate by owner and hash, check the current file count and byte budget before admission. Stage a pending row, apply atomic rename, then finalize the library metadata, page text, chapters, destination, revision and receipt in one transaction. Include the newly created book in the originating grant only if consent covered it. Suppress prewarming for assistant imports. Return `{doc_id,page_count,has_file:true,rev,change_seq,deep_link}` only after confirming storage. |
| Capacity and failure | Replace silent eviction at the default 25 PDFs with “Library full. Choose a book to remove or save on this device.” A connected assistant gets `LIBRARY_FULL` without deleting anything. An incomplete upload stays pending, inaccessible to others, and receives a retryable error. Reconcile unfinished rows and orphaned temporary files for the same owner on next access. Never delete an existing duplicate during rollback. For an unavailable old binary offer reattach and verify the exact hash. |
| Annotation or Mnjm contribution | Run one SQLite transaction for record, validated citation, optional alias, receipt and owner change. Use a short write lock and version checks. If a related write fails, commit none of the group. Reader status “Saving…” / “جارٍ الحفظ…” changes to “Saved to your Mnfz account” / “حُفظ في حسابك على منفذ” only after acknowledgement. Never tell a user “synced” on a swallowed exception. |
| Browser and chat contributions | Pass the authorized browser identity plus a server-bound review session or explicit import confirmation to the same service. A browser with no verified session may hold a local draft. A text-only chat has no background write channel. |

Add `mutations(owner_key,actor_id,request_id,op,payload_digest,result_id,result_rev,change_seq,expires_at)` unique on owner, actor and request ID. Add `owner_changes(seq INTEGER PRIMARY KEY,owner_key,kind,object_id,doc_id,rev,action)` with owner/sequence index and a monotonic cursor that never reuses pruned IDs. Keep the latest 1,000 changes per owner and 7 days of receipts within the storage budget. Expired cursors force a fresh snapshot and replay only locally pending edits. Retain deletion tombstones through the offline retry window. A missing record cannot be recreated by an update.

- Provide a signed-in `GET /user/changes?after=…&limit=100` returning changed IDs, new revisions, tombstones, next cursor and a more flag. No other owner’s IDs or counts. Fetch only changed objects. Apply changes and cursor in one IndexedDB transaction. Ignore duplicates. On reconnect after a gap use a consistent snapshot with its high-water mark, then fetch changes after that mark.
- Replace “pull by upsert” with read-only pulls and an owner-scoped local outbox. Flush at most 50 mutations per batch with per-item receipts. Protect updated text with `expected_rev`. A conflict preserves both versions and offers Compare or Save a copy. Do not use a client clock as authority. Read more than 300 notes by cursor. Cancel and isolate work when switching owner or book. Hide deleted items in counts, notes, search, Mnjm and exports. Removing a book withdraws its grants and marks linked citations unavailable according to the reader’s retention choice.
- Publish successful changes to other same-account tabs via BroadcastChannel. Include the current revision on ordinary foreground requests. Refresh on open, focus, reconnect, return from approval, reader entry and manual Refresh. During an explicit “Follow assistant” session, share one foreground check between tabs, every 3 seconds for up to 60 seconds, stop on completion, hidden tab, budget limit, inactivity or offline. Reuse existing traffic wherever possible. Target other-device visibility within 5 seconds on a healthy network in this mode. Outside it, the data is already available on the next read. A suspended phone cannot guarantee an instant redraw.
- Keep file and database persistence distinct. SQLite commit gives visibility on the serving instance. For durable acknowledgements, serialize critical writes in the single web container, checkpoint with no overlapping writers, coalesce pending volume commits and await the applicable commit before reporting durable success. Include the PDF and its metadata in that checkpoint. If the flush fails, keep the receipt pending and retry idempotently. Test a container restart before relying on this guarantee. Never run two writers during a release. [Modal’s volume documentation](https://modal.com/docs/guide/volumes) describes the same-file concurrency constraint.

### Holding extra spend at $0

Keep the same process, mounted storage, proxy and browser stack. Use deterministic matching, bounded SQL, existing icons, ordinary CSS and client-side calculations. No new inference, embeddings, workers, hosted database, background sweeps, analytics SDK, persistent stream or paid test service. Use the existing offline path for local work. Reuse the account’s actual free allowance as a hard release constraint. [Modal meters compute](https://modal.com/pricing), so architecture alone cannot establish a zero bill.

Before enabling additional traffic, compare equivalent workloads against the baseline using the current account’s compute, request, egress and storage counters. Bound optional calls by the measured savings from removing duplicate syncs and redundant document posts. Keep a per-owner and global counter, cap pairing at five starts per 10 minutes per originator and limit active follow to one window per account. Refuse optional work before crossing the existing allowance. If headroom is unknown, disable timed checks, rely on foreground reads and explicit refresh, and hold new bulk uploads. Never drop an accepted write or silently incur paid overage. Do not declare zero incremental spend until matched-load and restart checks pass within the current allocation.

## 7. Phased implementation roadmap

These are proposed changes only. Use one small reviewable change at a time. Each phase starts with the full test suite against a temporary data directory, temporary PDF storage and a disposable database. Use `.venv311/bin/python -m unittest discover -s tests`. Retain coverage of all 77 current methods, including audio, Arabic normalization, cloud reopen, account isolation, voice, extension, desktop and study tools. Some tests currently require behavior being retired. Replace those assertions with equal or stronger checks in the same change, and keep the rest. Never point test fixtures at the live volume.

For each phase, first run browser checks locally with seeded accounts and synthetic books. Repeat public smoke checks on [mnfz.tech](https://mnfz.tech/) only after a separately approved release. Use consenting test accounts for live writes. Keep the current deployment topology. Any eventual Modal release needs a new `BUILD_ID` in `modal_app.py:18`, including mounted HTML-only changes. A proxy release is needed only for a changed proxy. No deployment is part of this review.

### Phase 1 · Make Home usable and bind consent to the right account

| Work | Files and gates |
|---|---|
| 1A · Home | `index.html` · consolidate the Agent shell, navigation, attachment state, localized labels and player visibility. Retain the existing view functions as adapters. Replace inline copy handlers with listeners now. Update `tests/test_spaces_and_notes.py` and `tests/test_knowledge_graph.py` for moved hooks. New `tests/test_home.py` covers routes, label sets and fallback content. New `tests/browser/home.spec.ts` covers real layout and interaction. |
| 1B · Identity | `app.py`, `auth.py`, `index.html`, `worker/modal_proxy.ts`, `modal_app.py` · introduce browser sessions, explicit principals, grant storage, owner checks, canonical origin and legacy URL retirement. Update standalone Mnjm session handling. Restrict new connections to read-only until Phase 3. Gate legacy writes behind reconnect. Update credential instructions in `hermes-skill/mnfz-reader/SKILL.md` and the transport in `hermes-skill/mnfz-reader/mnfz_tool.py` so the old setup path cannot reintroduce secret URLs. |
| Unit and integration | New `tests/test_agent_auth.py`. Cover login upgrade, user vs guest, approval as A with an existing guest cookie, switching to B before Allow, denied/expired consent, exact redirect and audience, PKCE, CSRF, revocation, parallel one-use redemption and scope parity. Update `tests/test_knowledge_graph.py:107,304,434` and `tests/test_spaces_and_notes.py:177,282` to use scoped test credentials, retain collaboration and replay coverage, and explicitly reject the retired path. |
| Browser exit | At 320×568, 375×812, 390×844, 430×932, 768×1024, 1024×768 and 1440×900, EN and AR, the first view shows the whole input, Upload and Recent or sample without scrolling. No empty player. Tab order follows the reading direction. Open every destination, switch account, attach, cancel upload, rotate with keyboard open and return from audio. Verify copied text exactly. Confirm no grant can land in guest storage. |

### Phase 2 · Attach notes to words and restore the reading position

| Work | Files and gates |
|---|---|
| Geometry and migration | `app.py`, `auth.py`, new `anchors.py` and `modal_app.py` to mount it. Share extraction order, add schema migration and the passage resolver. Add the change log, revision-aware writes, owner-scoped durable PDF handling, quota errors and personal ink sync. In `index.html`, update library keys, outbox, sheet, stack and reader. Route older assistant notes to review. |
| Mobile performance | `index.html` · implement paper tokens, projection, pinned audio state, bounded renderer, chapter/scrub/note controls and accessible gestures. Profile before adding optional streamed extraction in `app.py`. Retain offline renderer and skip behavior. Document final budgets in `docs/READING_EXPERIENCE_PRINCIPLES.md`. |
| Unit and integration | Extend `tests/test_api.py`, `tests/test_spaces_and_notes.py` and `tests/test_knowledge_graph.py:501`. Add `tests/test_anchors.py`, `tests/test_sync.py` and `tests/browser/reader.spec.ts`. Cover shifted crops, every right angle, multiline and column gaps, Arabic ligatures and marks, repeated phrases, skipped words, blank scans, locked and replaced PDFs, ambiguous migration, duplicate IDs across owners, quota failure, interruption and >300 notes. Verify idempotent migration twice on a fixture copy. |
| Browser exit | Repeat §2’s same three selections plus 25 close anchors. Require ≤1 CSS px placement error at fit, 125%, 200% and 300% with no card overlap, crossed connectors or reader controls over source text. At 1024 the rail reserves space. At 768/375 the sheet reduces the viewer. Reopen on a second device. Run §4’s long-book tests and EN/AR paragraph, pause, skip, restart and page-boundary audio checks. |

### Phase 3 · Open a bounded suggestion layer to assistants

| Work | Files and gates |
|---|---|
| Shared tools | `app.py`, `auth.py`, `anchors.py`, new `agent_tools.py` and its explicit mount in `modal_app.py`. Use a single tool registry for schemas, access and dispatch. Implement proposal-only notes, highlights, shapes, evidence, rule versions and compact queries. Update `index.html`, the embedded `/mnjm` page in `app.py`, WhatsApp adapters and the two files in `hermes-skill/mnfz-reader/` named in Phase 1. Keep the public menu limited until all entry points enforce the same policy. |
| Unit and integration | Add `tests/test_agent_tools.py`. Extend `tests/test_spaces_and_notes.py`, `tests/test_study_buddy.py` and `tests/test_knowledge_graph.py`. Require schema parity, no floating writes via any adapter, user and verified row preservation, overlap precedence, tamper rejection, density under concurrent requests, retries, scoped aliases, conflicting aliases, two contributors, stale rules, compact byte budgets and private evidence exclusion. |
| Browser exit | New `tests/browser/suggestions.spec.ts`. Two independent clients use one test account. A adds a cited claim. B reuses its ID and links evidence. The reader jumps from Mnjm to the exact line, verifies, edits a copy and hides all assistant marks in one action. Confirm the original PDF and personal marks are unchanged on both devices. Repeat with Arabic, mixed numbers and an image region. |

### Phase 4 · Release connection choices and verify account sync

| Work | Files and gates |
|---|---|
| Flows | `index.html`, `app.py`, `auth.py`, `agent_tools.py`, `modal_app.py`, `README.md` and `AGENTS.md`. Finish bilingual consent, copy choices, device polling, private upload, scoped browser review, brief preview/confirmation, connection management and change indicators. Turn on write permissions only for eligible grants after the tests below. Keep any extra refresh traffic off until it clears the cost gate. |
| Unit and integration | Extend `tests/test_agent_auth.py`, `tests/test_sync.py`, `tests/test_knowledge_graph.py`, `tests/test_agent_tools.py` and `tests/test_spaces_and_notes.py`. Add `tests/browser/connect.spec.ts`. Test pairing denial, timeouts, slow-down, replay, refresh rotation, invalid scopes, blocked clipboard, changed account, malformed brief, duplicate import, a missing binary, save failure, offline conflict, restart recovery and revoked access across all paths. |
| Browser exit | Exercise all four paths with isolated A, B and guest sessions. For each supported write type, verify immediate fetch by A, reopening in a fresh A profile after logout, correct Mnjm citations, and zero visibility to B or guest. Check live-follow latency separately. Confirm every copied payload and review URL is free of credentials. Disconnect and verify subsequent requests fail. Browser-only and text-only paths must describe the manual review step accurately. |

### Verification and rollback

Add `@playwright/test` to `package.json` and `package-lock.json` and a `playwright.config.ts` restricted to `tests/browser/` in Phase 1. Keep it out of the production image. Use the existing Python fixtures plus locally generated synthetic PDFs. Exercise all widths in §7 at 100% and enlarged text. Assert every visible interactive rectangle fits the visual viewport or is reachable inside its designated scroll panel. Test focus visibility, dialog dismissal, offscreen tab stops, reduced motion, high contrast, safe areas, keyboard, touch and mouse. Verify both render modes. On iPhone Safari, iPad Safari with split view and Android Chrome, try first upload, page jump, Next note, select/close and playback with each hand. Require no grip change for the primary row or overlap at the home indicator. Adjust controls if this fails.

For comprehension, ask five volunteer readers across EN and AR to point to their next connection action within three seconds without prompting. Require at least four correct first choices and no one attempting to paste a credential. Record the actual failures locally without collecting book content. This is an acceptance check, not a population estimate.

Keep separate flags for Home, aligned margins, assistant suggestions and live follow. On failure turn off the affected UI, keep validated writes and retain the reader’s data. Roll back rendering to the previous page renderer and a plain Notes list if geometry fails. Keep permission checks, old credentials disabled, and synchronized data readable. Do not roll a legacy writer over migrated rows. During a schema release drain writers, verify a SQLite-consistent backup and file manifest on the existing volume, test restoration locally, verify migration counts and reopen sample links before resuming writes. Restore a backup only in a controlled recovery after accounting for newer changes.

## 8. Open decisions for approval

The plan uses option A in each row as its working assumption. These choices remain open. A reply such as `1A 2B 3A 4A 5B` selects preferences. Implementation still requires explicit approval.

| # | Decision | A · Recommended | B · Alternative |
|---|---|---|---|
| 1 | What should a returning reader see? | A quiet Recent picker next to Upload. Titles stay private until opened. | Show one “Continue [title]” line. Faster resume, with the last title visible on Home. |
| 2 | Where should tablet notes open? | Reserve a side margin when ≥640 px of paper remains at widths ≥960. Use the sheet otherwise. | Always use the sheet through 1024. Larger paper, fewer lines visible vertically. |
| 3 | How much may assistants mark? | Three contributions per page across assistants, one shape maximum. | One contribution per page. Less clutter, fewer comparisons on dense research pages. |
| 4 | How long should a connection last? | Seven days for the selected books, with revocation anytime. | End after an hour. More frequent approval for ongoing study. |
| 5 | How should another open device update? | Offer a 60-second “Follow assistant” window only inside the verified free budget. Save immediately in either mode. | Rely on normal requests, return to the app or Refresh. No timed checks, potentially stale open tabs. |
