import json


def passed(row):
    return "已处理" in row["reply"]


if __name__ == "__main__":
    with open("records.json") as f:
        for row in json.load(f):
            print(row["version"], row["task"], passed(row))
