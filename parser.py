"""
parser.py
---------
Parses a UTF-8 text file containing multiple-choice questions into a list
of `Question` objects (see models.py).

Expected input format (one block per question), blocks separated by a line
made up of many hyphens, e.g.:

    --------------------------------------------------

A single question block looks like this:

    1. Question text (may span multiple lines, and may itself contain
    blank-line-separated paragraphs, e.g. a bullet list of requirements)

    a. Option A text
    b. Option B text
    c. Option C text
    d. Option D text

    ANSWER: C is correct because ... (explanation text, which may
    continue across several blank-line-separated paragraphs) ...
    FL-1.2.3 (K2) Some syllabus reference text

Real-world exports (e.g. ISTQB-style question banks) tend to look like
this rather than the "one option per paragraph, explicit Reference:
label" layout of a hand-made demo file. This parser supports BOTH:

    * OPTIONS: matched line-by-line via a regex anchored at the start of
      each line ("a.", "b)", "A.", ...). This works whether the 4 options
      are packed into consecutive lines with no blank line between them
      (the common real-world layout) or each sit in their own
      blank-line-separated paragraph (older/demo layout). Wrapped
      (multi-line) option text is supported in both cases.

    * REFERENCE: if an explicit "Reference:" labeled paragraph exists,
      it's used (kept for backward compatibility with hand-made demo
      files). Otherwise, the parser searches the text following ANSWER
      for an inline ISTQB-style syllabus code such as
      "FL-1.1.1 (K1) Identify typical test objectives" -- wherever it
      appears, even mid-sentence -- and treats everything from that code
      onward as the Reference, with everything before it as the
      Explanation. If neither is found, it falls back to the old
      positional convention: the last paragraph is the reference.

If a block does not match the minimum expected structure (question + 4
options + answer), a `QuestionParseError` is raised for that block only.
`parse_questions()` catches this per-block, prints a warning, and keeps
processing the rest of the file.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from models import Question

# ----------------------------------------------------------------------
# Regular expressions
# ----------------------------------------------------------------------

# A line made up (almost) entirely of hyphens is treated as the separator
# between questions. At least 3 hyphens are required so that a normal
# sentence containing a dash is never mistaken for a separator.
_SEPARATOR_RE = re.compile(r"^[ \t]*-{3,}[ \t]*$", re.MULTILINE)

# Leading numbering in front of the question, e.g. "1.", "12)", "Q3:".
_NUMBERING_RE = re.compile(r"^\s*(?:[Qq]\s*)?\d+\s*[\.\):-]\s*")

# An option LINE such as "a. Option text" or "A) Option text". Matched
# per-line (not per-paragraph) so that options packed into consecutive
# lines with no blank line between them are still detected correctly.
_OPTION_LINE_RE = re.compile(r"^\s*([A-Da-d])\s*[\.\)]\s*(.*)$")

# The answer line, e.g. "ANSWER: C", "Answer - c", "answer c is correct...".
# Only the letter is captured; anything after it on the same line is kept
# separately as the start of the explanation text.
_ANSWER_RE = re.compile(r"^\s*ANSWER\s*[:\-]?\s*([A-Da-d])\b", re.IGNORECASE)

# Explicit "Explanation:" / "Reference:" labels, if present (backward
# compatibility with hand-made / demo files that use this convention).
_EXPLANATION_LABEL_RE = re.compile(r"^Explanation\s*[:\-]?\s*(.*)$", re.IGNORECASE | re.DOTALL)
_REFERENCE_LABEL_RE = re.compile(r"^Reference\s*[:\-]", re.IGNORECASE)
_REFERENCE_LABEL_RE_WITH_GROUP = re.compile(r"^Reference\s*[:\-]?\s*(.*)$", re.IGNORECASE | re.DOTALL)

# An inline ISTQB-style syllabus reference code, e.g. "FL-1.1.1 (K1)".
# Real-world exports embed this directly in the flow of the explanation
# text (often at the very end, sometimes wrapped across a line break)
# rather than as its own explicitly labeled paragraph.
_REF_CODE_RE = re.compile(r"[A-Z]{1,6}-\d+(?:\.\d+)*\s*\(K\d+\)")


class QuestionParseError(ValueError):
    """Raised when a single question block cannot be parsed."""


def _split_into_blocks(text: str) -> List[str]:
    """Split the raw file text into per-question blocks using the
    hyphen-separator lines. Empty blocks (e.g. leading/trailing whitespace
    only) are discarded."""
    raw_blocks = _SEPARATOR_RE.split(text)
    return [b.strip() for b in raw_blocks if b.strip()]


def _split_into_paragraphs(text: str) -> List[str]:
    """Split text into paragraphs, separated by one or more blank lines."""
    paragraphs = re.split(r"\n\s*\n", text.strip())
    return [p.strip() for p in paragraphs if p.strip()]


def _clean_lines(lines: List[str]) -> str:
    """Join wrapped physical lines belonging to the same logical option
    into a single, whitespace-normalized string."""
    text = " ".join(l.strip() for l in lines)
    return re.sub(r"\s+", " ", text).strip()


def _strip_label(paragraph: str, label_re: re.Pattern) -> Tuple[bool, str]:
    """If `paragraph` starts with the given label, return (True, text
    without the label). Otherwise return (False, paragraph unchanged)."""
    match = label_re.match(paragraph)
    if match:
        return True, match.group(1).strip()
    return False, paragraph


def _finalize_explanation(paragraphs: List[str]) -> str:
    """Strip an optional leading 'Explanation:' label and normalize
    whitespace, while preserving paragraph breaks for readability."""
    paragraphs = list(paragraphs)
    if paragraphs:
        matched, text = _strip_label(paragraphs[0], _EXPLANATION_LABEL_RE)
        if matched:
            paragraphs[0] = text
    cleaned = [re.sub(r"\s+", " ", p).strip() for p in paragraphs]
    return "\n\n".join(p for p in cleaned if p).strip()


def _extract_explanation_and_reference(rest_text: str) -> Tuple[str, str]:
    """Given the raw text that follows the ANSWER line (letter already
    stripped), figure out which part is the explanation and which part is
    the reference. See the module docstring for the exact rules used.
    """
    if not rest_text.strip():
        return "", ""

    paragraphs = _split_into_paragraphs(rest_text)

    # 1) An explicit "Reference:" label always takes priority (backward
    #    compatibility with hand-made / demo files).
    reference_idx = None
    for i in range(len(paragraphs) - 1, -1, -1):
        if _REFERENCE_LABEL_RE.match(paragraphs[i]):
            reference_idx = i
            break

    if reference_idx is not None:
        ref_paragraphs = paragraphs[reference_idx:]
        exp_paragraphs = paragraphs[:reference_idx]
        _, first_ref_text = _strip_label(ref_paragraphs[0], _REFERENCE_LABEL_RE_WITH_GROUP)
        reference = re.sub(
            r"\s+", " ", " ".join([first_ref_text] + ref_paragraphs[1:])
        ).strip()
        return _finalize_explanation(exp_paragraphs), reference

    # 2) No explicit label: look for an inline ISTQB-style syllabus code.
    #    Everything from the code onward is the reference; everything
    #    before it is the explanation. This is the common real-world case.
    code_match = _REF_CODE_RE.search(rest_text)
    if code_match:
        reference = re.sub(r"\s+", " ", rest_text[code_match.start():]).strip()
        exp_paragraphs = _split_into_paragraphs(rest_text[: code_match.start()])
        return _finalize_explanation(exp_paragraphs), reference

    # 3) Fall back to the old positional convention: the LAST paragraph is
    #    the reference, unless there's only one paragraph total (in which
    #    case there's no reference at all).
    if len(paragraphs) >= 2:
        exp_paragraphs = paragraphs[:-1]
        reference = re.sub(r"\s+", " ", paragraphs[-1]).strip()
    else:
        exp_paragraphs = paragraphs
        reference = ""

    return _finalize_explanation(exp_paragraphs), reference


def parse_single_question(block: str) -> Question:
    """Parse one question block into a `Question` object.

    Raises:
        QuestionParseError: if the block doesn't contain at least a
            question, 4 options, and an answer line.
    """
    lines = block.split("\n")

    # --- Locate the start of the options section ------------------------
    # Scan for the first line that looks like option "A" (not just any
    # A-D line, so a stray "a." inside the question text doesn't
    # misfire).
    option_start_idx = None
    for idx, line in enumerate(lines):
        m = _OPTION_LINE_RE.match(line)
        if m and m.group(1).upper() == "A":
            option_start_idx = idx
            break

    if option_start_idx is None:
        raise QuestionParseError(
            "Could not find the start of the answer options "
            "(expected a line beginning with 'A.' or 'A)')."
        )

    # --- Question (everything before the options) -----------------------
    question_lines = lines[:option_start_idx]
    q_paragraphs = _split_into_paragraphs("\n".join(question_lines))
    if not q_paragraphs:
        raise QuestionParseError("Question text is empty.")
    q_paragraphs[0] = _NUMBERING_RE.sub("", q_paragraphs[0], count=1)
    question_text = "\n\n".join(
        re.sub(r"\s+", " ", p).strip() for p in q_paragraphs if p.strip()
    ).strip()
    if not question_text:
        raise QuestionParseError("Question text is empty after stripping numbering.")

    # --- Options ----------------------------------------------------------
    # Options are matched line-by-line so both layouts work:
    #   * all 4 options packed into consecutive lines with no blank lines
    #     between them (the common real-world layout), and
    #   * each option as its own blank-line-separated paragraph (the
    #     older/demo layout).
    expected_letters = ["A", "B", "C", "D"]
    expected_pos = 0
    options: Dict[str, str] = {}
    current_letter = None
    current_lines: List[str] = []
    answer_start_idx = None

    idx = option_start_idx
    while idx < len(lines):
        line = lines[idx]

        answer_match = _ANSWER_RE.match(line)
        if answer_match:
            if current_letter is not None:
                options[current_letter] = _clean_lines(current_lines)
            answer_start_idx = idx
            break

        opt_match = _OPTION_LINE_RE.match(line)
        if (
            opt_match
            and expected_pos < len(expected_letters)
            and opt_match.group(1).upper() == expected_letters[expected_pos]
        ):
            if current_letter is not None:
                options[current_letter] = _clean_lines(current_lines)
            current_letter = expected_letters[expected_pos]
            current_lines = [opt_match.group(2)]
            expected_pos += 1
            idx += 1
            continue

        # Continuation line of the current option (wrapped text, or a
        # blank line separating option "paragraphs" in the older layout).
        if current_letter is not None:
            current_lines.append(line)
        idx += 1

    if current_letter is not None and current_letter not in options:
        options[current_letter] = _clean_lines(current_lines)

    for letter in ("A", "B", "C", "D"):
        if letter not in options or not options[letter]:
            raise QuestionParseError(f"Missing or empty option '{letter}'.")

    if answer_start_idx is None:
        raise QuestionParseError("No ANSWER line found after the 4 options.")

    # --- Answer -------------------------------------------------------------
    answer_match = _ANSWER_RE.match(lines[answer_start_idx])
    correct_letter = answer_match.group(1).upper()

    # --- Explanation / Reference ---------------------------------------------
    # Keep whatever text follows "ANSWER: X" on the SAME line (e.g.
    # "is correct because ...") -- the old parser discarded this.
    remainder_of_answer_line = lines[answer_start_idx][answer_match.end():].strip()
    rest_lines = [remainder_of_answer_line] + lines[answer_start_idx + 1 :]
    rest_text = "\n".join(rest_lines).strip()

    explanation, reference = _extract_explanation_and_reference(rest_text)

    return Question(
        question=question_text,
        option_a=options["A"],
        option_b=options["B"],
        option_c=options["C"],
        option_d=options["D"],
        correct=correct_letter,
        explanation=explanation,
        reference=reference,
    )


def parse_questions(text: str) -> Tuple[List[Question], int]:
    """Parse the full file content into a list of `Question` objects.

    Blocks that fail to parse are skipped (with a printed warning);
    parsing continues for the rest of the file so that a single malformed
    question never aborts the whole batch.

    Returns:
        A tuple (questions, error_count).
    """
    blocks = _split_into_blocks(text)
    questions: List[Question] = []
    error_count = 0

    for i, block in enumerate(blocks, start=1):
        try:
            questions.append(parse_single_question(block))
        except QuestionParseError as exc:
            error_count += 1
            first_line = block.splitlines()[0][:60] if block.splitlines() else ""
            print(f"[WARNING] Skipping question block #{i} ({first_line!r}...): {exc}")

    return questions, error_count