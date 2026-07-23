---
name: lt-daily
description: Generate today's Russian→Lithuanian practice session from the user's own course book and grammar-tables cheatsheet, as a self-contained HTML artifact, and keep a lightweight progress/review log. Use when the user runs /lt-daily or otherwise asks for today's Lithuanian practice.
---

# LT Daily Practice

Primary direction: **RU → LT** (prompts in Russian, answers in Lithuanian). The user already
owns and has read the source material — this skill's job is to turn it into fresh daily drills,
not to re-teach the book from scratch.

## Source material (read these, don't skip)

- `Ne_dienos_be_lietuviu_kalbos_2024_leidimas.pdf` — the course book. Page 7 has the full
  12-pamoka table of contents (skyrius / communicative goals / grammar / vocabulary per lesson).
  Read the current pamoka's ToC row, and its actual lesson pages if you need vocabulary detail.
- `Gramatinės lentelės_ru.pdf` — a 6-page RU-annotated grammar reference covering noun
  declension (5 classes, singular+plural, all 6 cases), adjective declension + comparison,
  personal/demonstrative pronouns, numerals, and verb conjugation (būti, regular types,
  reflexive verbs, participle-forming suffixes). **Always check exact endings here before
  writing an exercise answer key** — Lithuanian case endings are the single biggest failure
  mode for AI-generated content (LLM benchmarks put case-marking accuracy at only 66–85% even
  on dedicated tests), so don't trust recall alone for anything past the simplest forms.
- `progress.md` — the running state file this skill reads and updates (create it from the
  template below if it doesn't exist yet).

**Copyright note:** the book is licensed to the user for personal use only. Use its topics,
grammar points, and vocabulary lists as scaffolding to write *original* practice sentences —
never copy its dialogues, readings, or exercise text verbatim into a generated artifact.

## What to do each run

1. **Read `progress.md`.** Note the current pamoka, its grammar/vocab focus, and anything in
   the "Review queue" (weak spots the user flagged last time).
2. **Pick today's mix.** Roughly 60% new material from the current pamoka, 40% review items
   pulled from the queue. If a pamoka has been drilled 3+ times with nothing left flagged,
   say so and propose advancing to the next one — don't advance automatically.
3. **Verify every case/verb form** you're about to use against `Gramatinės lentelės_ru.pdf`
   before putting it in an answer key. If a form isn't covered by the tables and you're not
   certain, flag it inline in the artifact (e.g. a small "double-check this" note) rather than
   presenting it as settled.
4. **Generate a self-contained HTML artifact** (see `artifact-design` skill for craft standards
   — this is a utilitarian daily tool, not a landing page, so keep it clean and functional):
   - A short "today's grammar focus" recap block (just enough reference to do the exercises).
   - 2–3 exercise blocks mixing translation (RU prompt → LT answer), fill-in-the-case-ending,
     and any pattern that fits the day's grammar point.
   - Answers behind a `<details><summary>` reveal, not auto-graded — the user self-checks.
   - Both light and dark theme support, per the artifact-design skill.
5. **Save the session** to `sessions/YYYY-MM-DD.html` in the repo, then publish it with the
   Artifact tool (new file path each day — this builds a dated practice archive, not one
   overwritten page).
6. **Update `progress.md`**: append a session-log line, and ask the user (briefly, at the end
   of your reply, not as a blocking question) what they got wrong — fold their answer into the
   review queue next time they tell you, don't try to auto-grade.

## `progress.md` template (seed this if the file is missing)

```markdown
# LT Progress (RU → LT)

Course: Nė dienos be lietuvių kalbos (pradedantiesiems), target level A2 ("Pusiaukelė")

## Current
Pamoka: 1 — Susipažinkime!
Sessions on this pamoka: 0

## Review queue
(empty — nothing flagged yet)

## Session log
```
