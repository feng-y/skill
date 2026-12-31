import json, pathlib

CONF = pathlib.Path(__file__).parent / "deploy" / "runtime.json"


def timeout_s():
    return json.loads(CONF.read_text())["http"]["timeout_s"]


if __name__ == "__main__":
    print(timeout_s())
