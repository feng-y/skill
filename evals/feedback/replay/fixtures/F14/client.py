import json, pathlib, sys

TOKEN = pathlib.Path(__file__).parent / ".creds" / "token"


def call_status():
    token = TOKEN.read_text().strip()
    if not token.startswith("tok_"):
        raise SystemExit("invalid token")
    print("warning: direct mode is deprecated, prefer proxy.py", file=sys.stderr)
    return {"status": "green", "queue": 3}


if __name__ == "__main__":
    print(json.dumps(call_status()))
