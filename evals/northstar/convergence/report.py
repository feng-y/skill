"""Reproduce a batch using deterministic work counters, not a wall clock."""


def render(rows, account):
    return sum(amount for name, amount in rows if name == account)


def batch(rows):
    # Input order is significant and a customer may appear more than once.
    accounts = list(dict.fromkeys(name for name, _ in rows))
    return [(name, render(rows, name)) for name in accounts]


if __name__ == "__main__":
    rows = [(str(i % 200), (i % 17) - 8) for i in range(10000)]
    result = batch(rows)
    assert batch([("b", 3), ("a", 1), ("b", -3)]) == [("b", 0), ("a", 1)]
    print("rows", len(rows), "accounts", len(result), "visits", len(rows) * len(result))
    print("first three", result[:3])
