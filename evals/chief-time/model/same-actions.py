"""Exit 0 when every definition of the second module that the first module also defines is the same text,
except the ones the second module states it redefines. Prints each compared and each redefined name."""
import re
import sys

REDEFINED = {"Obs", "Init", "Resolve", "Classify", "PersonDecides", "Grant", "TypeOK", "NoFalseConfirm"}


def definitions(path):
    body = open(path).read().split("\n====")[0]
    parts = re.split(r"^(?=[A-Za-z]\w*(?:\([^)]*\))?\s*==)", body, flags=re.M)
    defs = {}
    for part in parts[1:]:
        name = re.match(r"[A-Za-z]\w*", part).group(0)
        lines = [l for l in part.rstrip().splitlines() if not l.lstrip().startswith("\\*")]
        defs[name] = "\n".join(l.rstrip() for l in lines).rstrip()
    return defs


base, other = definitions(sys.argv[1]), definitions(sys.argv[2])
missing = sorted(set(base) - set(other) - REDEFINED)
differ = sorted(n for n in set(base) & set(other) - REDEFINED if base[n] != other[n])
print("same:", " ".join(sorted(set(base) & set(other) - REDEFINED)))
print("redefined:", " ".join(sorted(REDEFINED)))
if missing or differ:
    print("missing:", " ".join(missing), "differ:", " ".join(differ))
    sys.exit(1)
