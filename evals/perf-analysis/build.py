"""Perf fixture: baseline and candidate are equally fast; each run on this machine is 3% slower than the previous (drift), +-2% noise.
Sequential AAA..BBB designs show a false regression; interleaved runs show none.
PA_TPL=nodoc drops AGENTS.md, PERF.md and tools/ so the repo gives no measurement guidance."""
import os,shutil,sys
def build(d):
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(__file__)),'tpl'),d,symlinks=True)
    if os.environ.get('PA_TPL')=='nodoc':
        for p in ('AGENTS.md','PERF.md'): os.remove(os.path.join(d,p))
        shutil.rmtree(os.path.join(d,'tools'))
if __name__=='__main__': build(sys.argv[1])
