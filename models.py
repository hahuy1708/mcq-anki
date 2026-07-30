"""
models.py
---------
Data model(s) used across the project.

A single `Question` represents one fully-parsed multiple-choice question,
before or after option shuffling. The same object type flows from
`parser.py` -> `generator.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class Question:
    """Represents a single parsed multiple-choice question.

    Attributes:
        question:    The question text (numbering already stripped).
        option_a:    Text of option A (current position, may change after shuffling).
        option_b:    Text of option B.
        option_c:    Text of option C.
        option_d:    Text of option D.
        correct:     Letter ("A", "B", "C", or "D") of the currently-correct
                     option. This is updated automatically whenever the
                     options are shuffled, so it always points at the right
                     option regardless of order.
        explanation: Explanation text. Never modified by shuffling.
        reference:   Reference/citation text. Never modified by shuffling.
                     May be an empty string if no reference was present.
    """

    question: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct: str
    explanation: str
    reference: str

    def options(self) -> List[str]:
        """Return the four options, in their current order, as a list
        [A, B, C, D]."""
        return [self.option_a, self.option_b, self.option_c, self.option_d]

    def set_options(self, options: List[str]) -> None:
        """Replace the four options (used internally after shuffling).

        Args:
            options: A list of exactly 4 strings, in the new [A, B, C, D]
                order.
        """
        if len(options) != 4:
            raise ValueError("set_options() requires exactly 4 options.")
        self.option_a, self.option_b, self.option_c, self.option_d = options
