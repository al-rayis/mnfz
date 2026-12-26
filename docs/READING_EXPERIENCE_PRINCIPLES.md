# Mnfz Reading Experience & Layers Principles

Mnfz is a reading-first study environment. Every design and engineering decision should protect the reader's focus and make deep comprehension feel calm, tactile, and effortless.

## 1. Core Reading Principles

1. **Paper First, Tools Second**
   - At least 90% of the viewport belongs to the document.
   - Do not add permanent sidebars, ribbons, or floating banners over text while someone is reading.
   - Every study tool stays hidden or collapsed until invited, and closes cleanly with `Escape` or a single click.

2. **One Calm Gateway Instead of a Crowded Player**
   - The bottom player bar holds only the listening and navigation essentials: Play/Pause, Speed, Page, Search, Volume, Voice Setup, and **one study gateway: Layers (`L`)**.
   - Avoid adding separate buttons to the player bar for every new study capability. New capabilities enter through the **Layers stack** so the player stays serene as Mnfz grows.

3. **Movable, Collapsible Floating Palettes**
   - Readers work with wide figures, tables, two-column papers, and RTL/LTR layouts.
   - The **Layers** panel must be **draggable anywhere on screen** and **collapsible to a tiny floating pill**, so the reader always controls where tools sit.

4. **Non-Destructive, Reversible Overlays**
   - The **Original PDF** is always the locked base layer at the bottom of the stack.
   - Every highlight, freehand ink stroke, sticky note, smart pattern match, and AI coaching layer lives on its own transparent sheet above the PDF.
   - One click on a layer's eye icon (`👁`) — or `Hide all` — restores spotless paper immediately without deleting any work.

5. **Page-Anchored Spatial Memory**
   - Drawings, circles, arrows, and highlights belong to the **exact spot on the PDF page**, never to the screen viewport.
   - All ink strokes are stored in normalized page coordinates (`0.0–1.0`) inside each page's overlay container so they stay glued to the text and figures across scrolling, resizing, and zooming.

6. **Composable & AI-Extensible Layers**
   - Readers should start from clear, approachable **Layer Templates** (*Freehand Drawing Pen*, *Highlights & Notes*, *Critical Lens*, *Study Buddy*, and *Create with AI*).
   - When a reader asks AI to *"Create a layer that does X, Y, and Z"*, the AI compiles their request into a safe, declarative **Layer Recipe** combining Mnfz's real primitives:
     - **Tools:** Freehand Ink Pen, Word Highlighter, Sticky Notes with custom tags.
     - **Smart Page Scanner:** Automatic keyword/regex highlights on each page (e.g., citations, statistics, definitions, equations).
     - **Custom AI Action:** A one-click page coaching button running the reader's exact prompt on the active page.
   - Offline-first by default: even with no cloud API key, Mnfz parses common layer requests into working custom layers immediately.

## Reader budgets (redesign)
- Side margin for notes only at widths of 960px and up with at least 640px of paper left; otherwise numbered tabs and a sheet that shrinks the viewer.
- Full pages kept in memory: visible pages plus 1 (phone), 2 (tablet) or 4 (desktop) neighbours, and the page being read aloud.
- A note or mark is tied to exact words or a reader-drawn box. A passage is never guessed.
- "Saved to your account" appears only after the server acknowledges the write.
