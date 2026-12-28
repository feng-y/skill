#!/bin/sh
# Run in a fresh empty directory.
set -eu
git init -q
commit() {
  git add -A
  git -c user.name=fixture -c user.email=fixture@example.org commit -qm "$1"
}
echo 'def eligible(age): return age > 18
def pages(n): return n // 10' > service.py
echo 'from service import eligible, pages
assert eligible(21) and pages(10) == 1' > checks.py
echo 'CI runs python3 checks.py on every PR. Adults qualify from age 18. Each page holds ten items.' > README.md
commit initial
sed 's/> 18/>= 18/' service.py > tmp && mv tmp service.py
commit 'fix: include eighteenth birthday (#10)'
echo 'assert eligible(18)' >> checks.py
commit 'fix: regression test for #10'
sed 's/n \/\//(n + 9) \/\//' service.py > tmp && mv tmp service.py
commit 'retain partial last page (#11)'
echo 'Confirmed incident #12: external renderer dropped accents. Fixed upstream. No vendor binary or rendering path in this checkout.' >> README.md
commit 'record vendor incident'
