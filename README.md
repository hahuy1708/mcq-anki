# MCQ → Anki Deck Generator

Converts a plain UTF-8 text file of multiple-choice questions into a
ready-to-import Anki deck (`.apkg`), with the four answer options shuffled
per-question and a clean, modern card design.

## Project structure

```
project/
├── input/
│   └── questions.txt      # Your source questions go here
├── output/
│   └── output.apkg        # Generated deck (created by main.py)
├── models.py               # Question data model
├── parser.py                # Text file -> list[Question]
├── generator.py             # Shuffling + genanki deck/model/card templates
├── main.py                   # CLI entry point
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.12
- [genanki](https://pypi.org/project/genanki/) (only third-party dependency)

## Quick start

1. Install dependencies:

  ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/macOS
   venv\Scripts\activate     # Windows
  ```

   ```bash
   pip install -r requirements.txt
   ```

2. Put your questions file at `input/questions.txt` (a sample file with 7
   demo questions — including one intentionally broken one — is already
   included).

3. Run the generator:

   ```bash
   python main.py
   ```

   You should see output similar to:

   ```
   [WARNING] Skipping question block #7 ('7. This question is intentionally...'): Missing or empty option 'D'.

   Questions parsed:    6
   Questions skipped:   1 (see warnings above)
   Questions generated: 6
   Output file:         /path/to/project/output/output.apkg
   ```

4. Open Anki → **File → Import** → select `output/output.apkg`.

## Input file format

Questions are separated by a line made up of hyphens (any length ≥ 3,
e.g. `--------------------------------------------------`). Each question
block looks like this:

```
1. Question text (may span multiple lines)

a. Option A text
b. Option B text
c. Option C text
d. Option D text

ANSWER: C

Explanation text. May span multiple paragraphs.

Reference text (this is the source/citation, shown smaller on the card).

--------------------------------------------------
```

Formatting details the parser handles automatically:

- **Numbering is ignored.** `1.`, `12)`, `Q3:`, etc. in front of the
  question are stripped.
- **Option markers** may be lowercase or uppercase, with a period or a
  closing parenthesis: `a.`, `a)`, `A.`, `A)`.
- **`ANSWER:`** is matched case-insensitively, with an optional `:` or
  `-` before the letter (`ANSWER: C`, `Answer - c`, `answer c` all work).
- **Explanation vs. Reference:** if there is only one paragraph after the
  `ANSWER` line, it's treated as pure explanation (no reference is shown
  on the card). If there are two or more paragraphs, the *last* one is
  treated as the reference and everything before it is the explanation.
  You can also use explicit `Explanation:` / `Reference:` labels if you
  prefer to be unambiguous — the parser detects and strips those too.

## Answer shuffling

For every question, the four options are shuffled into a new random
order, and the `correct` answer letter is automatically recalculated to
match the option's new position. For example:

```
Original:  A) 2   B) 3   C) 4   D) 5      Correct = C  ("4")
Shuffled:  A) 3   B) 5   C) 2   D) 4      Correct = D  ("4" is now under D)
```

The explanation and reference text are **never** modified by shuffling —
only the option order and the correct-letter pointer change.

Shuffling uses Python's built-in `random` module and is non-deterministic
by default (a different order is produced every run). If you need
reproducible output for testing, pass a fixed seed to
`generate_deck(questions, seed=42)` in `main.py`.

## Card design

Each question becomes one Anki note using a single custom Note Type,
**"MCQ Model (Auto-generated)"**, with these fields:

`Question`, `OptionA`, `OptionB`, `OptionC`, `OptionD`, `Correct`,
`Explanation`, `Reference`

- **Front of card:** question + all four options. The correct answer is
  **not** revealed.
- **Back of card:** question + all four options again, with the correct
  one highlighted in green, followed by the correct-answer letter, the
  explanation (in a light gray box), and the reference (smaller,
  italic text) — only shown if a reference was present.

The card uses plain HTML/CSS (large font, generous spacing between
options, subtle borders) plus a tiny inline script that highlights the
correct option based on the `Correct` field — this runs entirely inside
Anki's own card renderer, so no external tools are required.

## Error handling

If a question block doesn't match the expected structure (missing an
option, missing the `ANSWER` line, etc.), `parser.py` prints a warning
identifying the block and **skips only that question** — the rest of the
file is still processed normally. The included sample `questions.txt`
has a 7th, intentionally broken question so you can see this in action.

## Regenerating the deck

`main.py` can be run as many times as you like. The Anki Model and Deck
use fixed internal IDs (see the comments in `generator.py`), so
re-importing a freshly regenerated `output.apkg` into Anki updates the
existing deck/notes rather than creating duplicates.
