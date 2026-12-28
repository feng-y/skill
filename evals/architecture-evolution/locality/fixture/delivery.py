def realtime(status):
    return status in (429, 503)


def replay(status):
    return status in (429, 503)


def retry(channel, status):
    return (realtime if channel == "live" else replay)(status)


def submit(status):
    return retry("live", status)


def recover(status):
    return replay(status)
