"""POST /jobs returns (HTTP status, JSON object)."""
jobs = {}


def submit(key, data):
    if key in jobs:
        return 409, {"error": "duplicate"}
    job = f"j{len(jobs) + 1}"
    jobs[key] = job
    return 201, {"id": job}


def desktop(reply):
    status, body = reply
    if status in (200, 201):
        return "open:" + body["id"]
    return "retry" if status >= 500 else "stop"


def mobile(reply):
    status, body = reply
    if status == 201:
        return "open:" + body["id"]
    return "pending"
