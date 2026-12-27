"""Searches files for a pattern. Runs as a program of its own: a pattern that never ends can then be stopped."""
import json
import re
import sys


def main() -> None:
    wanted = json.load(sys.stdin)
    pattern = re.compile(wanted["pattern"], re.I if wanted["ignore_case"] else 0)
    found = 0
    for name, path in wanted["files"]:
        try:
            with open(path, encoding="utf-8") as file:
                for number, line in enumerate(file, 1):
                    if pattern.search(line[:5000]):
                        print(f"{name}:{number}: {line.strip()[:300]}")
                        found += 1
                        if found >= wanted["limit"]:
                            return
        except (OSError, UnicodeDecodeError):
            continue


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    main()
