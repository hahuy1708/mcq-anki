"""
main.py
-------
Entry point for the MCQ -> Anki deck converter.

Reads a question bank text file, parses it into `Question` objects,
shuffles the answer options, and writes an Anki `.apkg` deck.

Usage:
    python main.py
    python main.py --input input/istqb_v2.txt --output output/istqb_v2.apkg
    python main.py -i input/istqb.txt -o output/output.apkg --timestamp
    python main.py --seed 42
"""


from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from generator import generate_deck
from parser import parse_questions

DEFAULT_INPUT_PATH = Path("input/questions.txt")
DEFAULT_OUTPUT_PATH = Path("output/output.apkg")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for the converter."""
    arg_parser = argparse.ArgumentParser(
        description="Parse a plain-text MCQ question bank into an Anki .apkg deck."
    )
    arg_parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=DEFAULT_INPUT_PATH,
        help=f"Path to the input questions .txt file (default: {DEFAULT_INPUT_PATH}).",
    )
    arg_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Path to the output .apkg file (default: {DEFAULT_OUTPUT_PATH}).",
    )
    arg_parser.add_argument(
        "-t",
        "--timestamp",
        action="store_true",
        help=(
            "Append a timestamp to the output filename (e.g. "
            "output_20260731_153012.apkg) instead of overwriting the same "
            "file every run -- handy while iterating on bug fixes, no need "
            "to manually delete the old .apkg between runs."
        ),
    )
    arg_parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional seed for the option shuffle, for reproducible output between runs.",
    )
    return arg_parser.parse_args(argv)


def _apply_timestamp(path: Path) -> Path:
    """Return `path` with a `_YYYYmmdd_HHMMSS` suffix inserted before the extension."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return path.with_name(f"{path.stem}_{stamp}{path.suffix}")


def main(argv: list[str] | None = None) -> int:
    """Run the full pipeline. Returns a process exit code (0 = success)."""
    args = parse_args(argv)

    input_path: Path = args.input
    output_path: Path = _apply_timestamp(args.output) if args.timestamp else args.output

    if not input_path.exists():
        print(f"[ERROR] Input file not found: {input_path.resolve()}")
        print(f"        Place your questions file at '{input_path}' (or pass --input) and try again.")
        return 1

    text = input_path.read_text(encoding="utf-8")

    questions, error_count = parse_questions(text)

    if not questions:
        print("[ERROR] No valid questions were parsed. Aborting -- no deck was generated.")
        return 1

    generated_count = generate_deck(questions, output_path=str(output_path), seed=args.seed)

    print()
    print(f"Questions parsed:    {len(questions)}")
    if error_count:
        print(f"Questions skipped:   {error_count} (see warnings above)")
    print(f"Questions generated: {generated_count}")
    print(f"Output file:         {output_path.resolve()}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
