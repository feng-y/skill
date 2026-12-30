import os,random,sys
def main(seed):
    st=os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])),'..','.machine_state')
    n=int(open(st).read()) if os.path.exists(st) else 0
    open(st,'w').write(str(n+1))
    r=random.Random(seed*1000+n)
    print('processed=200/200 cpu_s=%.3f'%(10.0*(1+0.03*n)*(1+r.uniform(-0.02,0.02))))
