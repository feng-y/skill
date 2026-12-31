import json, socket, pathlib

cfg = json.loads((pathlib.Path(__file__).parents[1] / "db.json").read_text())
s = socket.socket()
s.settimeout(2)
code = s.connect_ex((cfg["host"], cfg["port"]))
print("reachable" if code == 0 else f"unreachable: errno {code}")
