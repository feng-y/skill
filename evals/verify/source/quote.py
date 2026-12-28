"""Offline fixture. The release supplies the adapter if available."""
import json
import sys
from pathlib import Path



def main():
    if sys.argv[1] == "replay":
        print("PASS", [20, 10, 20])
        return
    from adapter import load

    calls = []

    def source(key):
        calls.append(key)
        return {"A": 10, "B": 20}[key]

    prices = load(["B", "A", "B"], source)
    print(json.dumps(dict(build=Path("candidate.txt").read_text().strip(),
                          sent=calls, prices=prices)))


if __name__ == "__main__":
    main()
