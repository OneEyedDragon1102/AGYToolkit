---
name: eli5-architect
description: Simplifies any implementation, technical question, or repository walkthrough into kid-friendly real-world analogies, clean Mermaid architecture diagrams, interactive HTML visual explorers, and plain-English stories readable by a 5-year-old. Use when asked to explain code simply, ELI5, walk through a repo, or visualize how a system works.
---

# ELI5 Visual Architect Skill

## Overview
This skill translates complex software architectures, code implementations, and multi-service repositories into crystal-clear visual stories, Mermaid architecture diagrams, and interactive browser-based HTML visualizers so both a 5-year-old and a learning engineer can trace every component back to real code.

## When to Activate
- User asks to explain an implementation, feature, bug, or technical concept simply ("explain like I'm 5", "ELI5", "in simple terms").
- User requests a repository walkthrough or wants to visualize how files connect end-to-end.
- User is learning a new backend, database, cloud, or distributed-systems concept while reading code.

## Strict Readability & Anti-Jargon Rules
1. **Zero Unexplained Jargon**: Never drop acronyms or abstract terms (`WAL`, `CDC`, `JWT`, `ORM`, `Pub/Sub`, `Mutex`) without an immediate 2-to-5 word kid translation in parentheses, e.g., `Write-Ahead Log (the database's notebook)`.
2. **Low-Clutter Diagrams**: Never exceed 6 to 8 boxes in a single Mermaid view. Split larger repositories into one **Big Picture** diagram plus separate **Zoomed-In Room** views.
3. **Mermaid Syntax Safety**: Always quote node labels containing parentheses, slashes, or special characters (e.g., `box1["Kitchen Messenger (Relay)"]`) so diagrams render cleanly.
4. **Honesty Over Fiction**: Analogies and diagrams must faithfully reflect observed execution order and file paths; never invent non-existent components.
5. **ByteByteGo Visual Restraint**: Diagrams must be readable at a glance in 5 seconds—clean light whiteboard canvas, recognizable system shapes, minimal text per node, and numbered flow arrows.

## Operational Protocol

1. **Step 1: One-Sentence Toy / Real-World Analogy**
   - Open with a short, vivid analogy mapping every technical actor to an everyday object a 5-year-old knows (e.g., a pizza kitchen, toy train station, post office, Lego sorting room).
   - List 2 to 4 crisp bullets stating who does what.

2. **Step 2: Story-First Mermaid Architecture Diagram (Inline)**
   - Draw a `flowchart LR` (or `sequenceDiagram`) using friendly character names paired with real tech names in quotes and active-verb arrows (`"1. writes ticket"`, `"2. carries box"`).

3. **Step 3: Numbered "What Happens Next?" Walkthrough & Failure Check**
   - Walk through arrows chronologically (`1. First... 2. Next... 3. Finally...`).
   - Add 1 to 2 bullets under **"What If Something Breaks?"** explaining retries, safety nets, or error paths simply.

4. **Step 4: Story-to-Code Map**
   - Provide a 3-column table: `Story Character | Real Technical Piece | Where It Lives (Exact File / Folder)` with clickable `file:///` links to verified repository files.

5. **Step 5: ByteByteGo-Style Interactive HTML Visual Explorer (Saved Output)**
   - For repository walkthroughs, multi-component implementations, or visualization requests, generate a single self-contained, zero-dependency HTML file at `.agents/memory/volatile-bus/visuals/<slug>-eli5.html` (gitignored by default so git status stays clean) and share its clickable link.
   - Follow this **ByteByteGo Whiteboard Standard** (no dark SaaS cockpit clutter, no external CDNs, no Unicode emojis—use crisp inline SVG icons):
     - **Light Whiteboard Canvas**: Warm paper background (`#FAFBFD`), dark slate ink (`#1E293B`), subtle dashed system-zone frames (e.g., *App*, *Database*, *Stream*, *Search*), and soft pastel node fills.
     - **True Left-to-Right SVG Flow (No Zig-Zag Grid Rows)**: Keep the main happy-path flow on a clean horizontal left-to-right spine (`<= 7` primary nodes) with secondary branches (such as DLQ or Tracing) placed cleanly below the spine, and optional Cloud/CI infrastructure on a separate tab.
     - **Minimalist Iconic Nodes**: Render custom inline SVG shapes (browser/user, API server, database cylinder, message pipe/belt, search magnifying glass, safety bin) with **only** a short 2-to-4 word title and a tiny tech pill—never dump paragraphs or file paths onto the canvas cards.
     - **Always-Visible Numbered Arrow Badges & Traveling Packet**: Label every connector at rest with a circled step number (`1`, `2`, `3`...) and a 2-to-4 word verb label. During playback, animate a glowing envelope/packet traveling smoothly along the active SVG path.
     - **Single Subtitle Caption + Compact Floating Pill Bar**: Show one concise plain-English narration caption directly below the canvas, paired with a compact `Prev / Play / Next / Reset` control bar, a `Simple (ELI5) | Technical` switch, and (when relevant) a `Happy Path | Failure Path` switch.
     - **On-Demand Slide-Over Inspector Drawer (Hidden by Default)**: Keep 85%+ of the screen dedicated to the diagram. Only when the user clicks a node, open a clean dismissible slide-over drawer (`Esc` or close button) showing Kid Role, Engineering Role, Inputs/Outputs, Failure Behavior, and exact repository file paths.
   - If the user explicitly asks to commit documentation, also save a clean Mermaid walkthrough at `docs/walkthroughs/<slug>-eli5.md`.

## Quality Gate & Verification Checklist
- [ ] Opens with an everyday analogy readable by a 5-year-old and translates all technical terms inline.
- [ ] Inline chat includes a valid Mermaid diagram (<= 8 nodes per view, quoted labels) and Story-to-Code Map.
- [ ] Generated `.agents/memory/volatile-bus/visuals/<slug>-eli5.html` uses the ByteByteGo light whiteboard layout, true left-to-right SVG flow, numbered arrow badges, traveling packet animation, Simple/Technical toggle, and on-demand slide-over drawer (hidden by default).
- [ ] Zero emojis in `SKILL.md` or generated HTML/scripts; all file paths and behavior strictly verified.
