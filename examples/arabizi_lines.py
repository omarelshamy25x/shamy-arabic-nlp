"""Convert a text file of Arabizi lines, one per line. Run: python examples/arabizi_lines.py [FILE]

With no FILE argument, lines are read from stdin.
"""
import os
import sys

# Let the example run straight from a clone, without installing the package first.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from shamy_arabic import arabizi_to_arabic  # noqa: E402

if len(sys.argv) > 2:
    print("usage: python examples/arabizi_lines.py [FILE]", file=sys.stderr)
    sys.exit(2)

if len(sys.argv) == 2:
    with open(sys.argv[1], encoding="utf-8") as handle:
        lines = handle.read().splitlines()
else:
    lines = sys.stdin.read().splitlines()

for line in lines:
    if not line.strip():
        continue
    print(f"{line} -> {arabizi_to_arabic(line)}")
