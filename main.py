"""
main.py
-------
Entry point for the MCQ -> Anki deck converter.

Reads `input/questions.txt`, parses it into `Question` objects, shuffles
the answer options, and writes `output/output.apkg`.

Usage:
    python main.py
"""


from __future__ import annotations

import sys
from pathlib import Path

from generator import generate_deck
from parser import parse_questions

INPUT_PATH = Path("input/questions.txt")
OUTPUT_PATH = Path("output/output.apkg")


def main() -> int:
    """Run the full pipeline. Returns a process exit code (0 = success)."""

    if not INPUT_PATH.exists():
        print(f"[ERROR] Input file not found: {INPUT_PATH.resolve()}")
        print("        Place your questions file at 'input/questions.txt' and try again.")
        return 1

    text = INPUT_PATH.read_text(encoding="utf-8")

    questions, error_count = parse_questions(text)

    if not questions:
        print("[ERROR] No valid questions were parsed. Aborting -- no deck was generated.")
        return 1

    generated_count = generate_deck(questions, output_path=str(OUTPUT_PATH))

    print()
    print(f"Questions parsed:    {len(questions)}")
    if error_count:
        print(f"Questions skipped:   {error_count} (see warnings above)")
    print(f"Questions generated: {generated_count}")
    print(f"Output file:         {OUTPUT_PATH.resolve()}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
