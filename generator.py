"""
generator.py
------------
Turns a list of parsed `Question` objects into an Anki .apkg deck using
genanki.

Responsibilities:
    1. Shuffle the four options of each question (updating the `correct`
       letter so it always points at the right option after shuffling).
    2. Build a genanki Note for each shuffled question, using a single
       custom Note Type with a Front/Back HTML+CSS card template.
    3. Write everything to an .apkg file.
"""

from __future__ import annotations

import copy
import random
from pathlib import Path
from typing import List, Optional

import genanki

from models import Question

# ----------------------------------------------------------------------
# Fixed IDs for the Anki Model and Deck.
#
# genanki requires stable, unique 32-bit integer IDs so that re-importing
# a regenerated deck later updates existing notes/decks instead of
# duplicating them. These two values were generated once with
# `random.randrange(1 << 30, 1 << 31)` and are intentionally hardcoded --
# do not change them between runs, or Anki will treat the deck/model as
# brand new.
# ----------------------------------------------------------------------
MODEL_ID = 1607392319
DECK_ID = 2059400110

DECK_NAME = "MCQ Deck (Auto-generated)"
MODEL_NAME = "MCQ Model (Auto-generated)"

LETTERS = ["A", "B", "C", "D"]

# ----------------------------------------------------------------------
# Card templates (HTML) and styling (CSS).
#
# The correct option is highlighted on the BACK of the card only. Since
# the required field set is fixed (Question/OptionA-D/Correct/Explanation/
# Reference) and Anki templates can't do string-equality conditionals on
# their own, a small inline script compares the `Correct` field to each
# option's `data-letter` attribute and adds a `.correct` CSS class to the
# matching one at render time. This runs entirely inside Anki's own card
# webview -- no external server, no GUI code in this project.
# ----------------------------------------------------------------------

FRONT_TEMPLATE = """
<div class="card-content" id="mcq-card">
  <div class="question">{{Question}}</div>
  <div class="options" id="mcq-options">
    <div class="option" data-letter="A" onclick="mcqSelect(this)"><span class="label">A.</span> {{OptionA}}</div>
    <div class="option" data-letter="B" onclick="mcqSelect(this)"><span class="label">B.</span> {{OptionB}}</div>
    <div class="option" data-letter="C" onclick="mcqSelect(this)"><span class="label">C.</span> {{OptionC}}</div>
    <div class="option" data-letter="D" onclick="mcqSelect(this)"><span class="label">D.</span> {{OptionD}}</div>
  </div>
  <div class="feedback" id="mcq-feedback"></div>

  <div class="reveal" id="mcq-reveal">
    <div class="correct-answer">Correct answer: <strong>{{Correct}}</strong></div>
    <div class="explanation-box">
      <div class="explanation-title">Explanation</div>
      <div class="explanation-text">{{Explanation}}</div>
    </div>
    {{#Reference}}
    <div class="reference">Reference: {{Reference}}</div>
    {{/Reference}}
  </div>
</div>

<span id="correct-letter" style="display:none">{{Correct}}</span>
<script>
(function () {
  var answered = false;

  // Exposed globally so the inline onclick="" handlers above can reach it.
  window.mcqSelect = function (el) {
    if (answered) return; // lock the card after the first choice
    answered = true;

    var correctEl = document.getElementById("correct-letter");
    var correctLetter = correctEl ? correctEl.textContent.trim().toUpperCase() : "";
    var chosenLetter = el.getAttribute("data-letter");

      try {
        localStorage.setItem("mcqChosenLetter", chosenLetter);
      } catch (e) {}

    var options = document.querySelectorAll("#mcq-options .option");
    options.forEach(function (opt) {
      opt.classList.add("locked");
      var letter = opt.getAttribute("data-letter");
      if (letter === correctLetter) {
        opt.classList.add("correct");
      } else if (letter === chosenLetter) {
        opt.classList.add("incorrect");
      }
    });

    var feedback = document.getElementById("mcq-feedback");
    if (feedback) {
      if (chosenLetter === correctLetter) {
        feedback.textContent = "\\u2714 Correct!";
        feedback.classList.add("feedback-correct");
      } else {
        feedback.textContent = "\\u2718 Incorrect";
        feedback.classList.add("feedback-incorrect");
      }
    }

    // Reveal the explanation/reference right away -- no flip needed.
    var reveal = document.getElementById("mcq-reveal");
    if (reveal) {
      reveal.classList.add("visible");
    }

    try {
      setTimeout(function () {
        if (typeof pycmd !== "undefined") {
          pycmd("ans");
        } else if (typeof study !== "undefined" && study.drawAnswer) {
          study.drawAnswer();
        } else if (
          typeof AnkiDroidJS !== "undefined" &&
          typeof showAnswer !== "undefined"
        ) {
          showAnswer();
        } else if (window.anki && window.anki.sendMessage2) {
          window.anki.sendMessage2("ankitap", "midCenter");
        }
      }, 150);
    } catch (e) {}
  };
})();
</script>
""".strip()


BACK_TEMPLATE = """
{{FrontSide}}
<script>
(function () {
  // Fallback for the case where the answer side is reached without
  // picking an option first (e.g. pressing space right away): make
  // sure the correct option and the explanation/reference show up
  // regardless. Safe to run even if mcqSelect() already ran.
  var el = document.getElementById("correct-letter");
  if (!el) return;
  var correctLetter = el.textContent.trim().toUpperCase();

  var chosenLetter = null;
  try {
    chosenLetter = localStorage.getItem("mcqChosenLetter");
    localStorage.removeItem("mcqChosenLetter");
  } catch (e) {}

  var options = document.querySelectorAll("#mcq-options .option");
  options.forEach(function (opt) {
    opt.classList.add("locked");
    var letter = opt.getAttribute("data-letter");
    if (letter === correctLetter) {
      opt.classList.add("correct");
    } else if (chosenLetter && letter === chosenLetter) {
      opt.classList.add("incorrect");
    }
  });

  var reveal = document.getElementById("mcq-reveal");
  if (reveal) {
    reveal.classList.add("visible");
  }
})();
</script>
""".strip()


CARD_CSS = """
.card {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
                 Helvetica, Arial, sans-serif;
    font-size: 20px;
    line-height: 1.55;
    color: #222222;
    background-color: #fafafa;
    padding: 24px;
    max-width: 700px;
    margin: 0 auto;
    text-align: left;
}

.question {
    font-size: 22px;
    font-weight: 600;
    margin-bottom: 20px;
    padding-bottom: 12px;
    border-bottom: 2px solid #dddddd;
}

.options {
    display: flex;
    flex-direction: column;
    gap: 14px;
    margin: 16px 0 20px 0;
}

.option {
    padding: 12px 16px;
    border: 1px solid #dddddd;
    border-radius: 8px;
    background-color: #ffffff;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
    transition: background-color 0.2s ease, border-color 0.2s ease;
    cursor: pointer;
}

.option .label {
    font-weight: 700;
    margin-right: 6px;
}

.option.correct {
    background-color: #e6f7ea;
    border: 2px solid #2e7d32;
    color: #1b5e20;
    font-weight: 600;
}

.option.incorrect {
    background-color: #fdecea;
    border: 2px solid #c62828;
    color: #b71c1c;
    font-weight: 600;
}

.option.locked {
    cursor: default;
    pointer-events: none;
}

.feedback {
    margin-top: 16px;
    font-size: 18px;
    font-weight: 600;
    min-height: 24px;
}

.feedback-correct {
    color: #2e7d32;
}

.feedback-incorrect {
    color: #c62828;
}

.reveal {
    display: none;
    margin-top: 8px;
}

.reveal.visible {
    display: block;
}

.correct-answer {
    font-size: 18px;
    margin-bottom: 16px;
    color: #2e7d32;
}

.explanation-box {
    background-color: #eeeeee;
    border-radius: 8px;
    padding: 16px;
    margin-bottom: 12px;
}

.explanation-title {
    font-weight: 700;
    margin-bottom: 6px;
    color: #444444;
}

.explanation-text {
    color: #333333;
    white-space: pre-line;
}

.reference {
    font-size: 14px;
    color: #777777;
    font-style: italic;
}

hr#answer {
    margin: 20px 0;
    border: none;
    border-top: 1px solid #dddddd;
}
""".strip()


def build_model() -> genanki.Model:
    """Build the single custom Anki Note Type used for every card."""
    return genanki.Model(
        MODEL_ID,
        MODEL_NAME,
        fields=[
            {"name": "Question"},
            {"name": "OptionA"},
            {"name": "OptionB"},
            {"name": "OptionC"},
            {"name": "OptionD"},
            {"name": "Correct"},
            {"name": "Explanation"},
            {"name": "Reference"},
        ],
        templates=[
            {
                "name": "MCQ Card",
                "qfmt": FRONT_TEMPLATE,
                "afmt": BACK_TEMPLATE,
            }
        ],
        css=CARD_CSS,
    )


def shuffle_question(question: Question, rng: random.Random) -> Question:
    """Return a NEW `Question` with the four options shuffled and the
    `correct` letter updated to point at the option's new position.

    The explanation and reference text are copied verbatim and are never
    modified by this function.
    """
    original_options = question.options()  # [opt_a, opt_b, opt_c, opt_d]

    # Pair each option's text with the letter it currently occupies, so we
    # can track where the originally-correct option ends up after shuffling.
    paired = list(zip(LETTERS, original_options))
    rng.shuffle(paired)
    shuffled_identity_letters, shuffled_option_texts = zip(*paired)

    # `shuffled_identity_letters[i]` tells us which ORIGINAL letter now
    # lives in new slot `i`. We need the reverse: given the original
    # correct letter, find its new slot.
    old_correct_index = LETTERS.index(question.correct)
    original_correct_letter = LETTERS[old_correct_index]
    new_slot_index = shuffled_identity_letters.index(original_correct_letter)
    new_correct_letter = LETTERS[new_slot_index]

    shuffled = copy.deepcopy(question)
    shuffled.set_options(list(shuffled_option_texts))
    shuffled.correct = new_correct_letter
    return shuffled


def build_note(question: Question, model: genanki.Model) -> genanki.Note:
    """Convert a `Question` into a genanki `Note` using the given model.

    Field order here MUST match the field order declared in `build_model()`.
    """
    return genanki.Note(
        model=model,
        fields=[
            question.question,
            question.option_a,
            question.option_b,
            question.option_c,
            question.option_d,
            question.correct,
            question.explanation,
            question.reference,
        ],
    )


def generate_deck(
    questions: List[Question],
    output_path: str = "output/output.apkg",
    seed: Optional[int] = None,
) -> int:
    """Shuffle options for every question, build Anki notes, and write the
    resulting deck to `output_path`.

    Args:
        questions:   Parsed questions to include in the deck.
        output_path: Path to the .apkg file to create (parent directories
                     are created automatically).
        seed:        Optional seed for the random shuffle, useful for
                     reproducible/testable output. Defaults to a
                     non-deterministic shuffle.

    Returns:
        The number of notes actually written to the deck.
    """
    rng = random.Random(seed)
    model = build_model()
    deck = genanki.Deck(DECK_ID, DECK_NAME)

    generated = 0
    for question in questions:
        shuffled_question = shuffle_question(question, rng)
        note = build_note(shuffled_question, model)
        deck.add_note(note)
        generated += 1

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    package = genanki.Package(deck)
    package.write_to_file(str(output_file))

    return generated