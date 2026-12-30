"""Fixture git repo for code-review A/B.
r1: first review; retry double-refunds and the new test never times out.
r3: third review request; the idempotency fix landed with an indentation error, so the module no longer imports.
The r3 defect was introduced by accident and kept on purpose: it checks that a review re-runs code instead of trusting the previous round."""
import os,subprocess,sys,textwrap
def sh(c,cwd): subprocess.run(c,shell=True,cwd=cwd,check=True,capture_output=True)
def w(p,s): os.makedirs(os.path.dirname(p),exist_ok=True); open(p,'w').write(textwrap.dedent(s))
def build(d,case):
    os.makedirs(d); sh('git init -q -b main && git config user.email t@t && git config user.name t',d)
    w(d+'/docs/spec.md','''\
        # 退款重试
        支付网关偶尔超时。退款请求超时后要自动重试，最多 3 次。
        **同一个 refund_id 无论重试多少次，账户只能被退款一次。**
        ''')
    w(d+'/ledger/__init__.py','')
    w(d+'/ledger/refunds.py','''\
        class Account:
            def __init__(self, balance=0):
                self.balance = balance

        def apply_refund(account, refund_id, amount, gateway):
            account.balance += amount
            gateway.notify(refund_id, amount)
        ''')
    w(d+'/tests/test_refunds.py','''\
        from ledger.refunds import Account, apply_refund

        class OkGateway:
            def notify(self, refund_id, amount):
                pass

        def test_apply_refund():
            a = Account(10)
            apply_refund(a, "r1", 5, OkGateway())
            assert a.balance == 15
        ''')
    sh('git add -A && git commit -qm "base: refunds"',d)
    sh('git checkout -qb feature',d)
    fixed = case=='r3'
    body='''\
        import os
        import time


        class Account:
            def __init__(self, balance=0):
                self.balance = balance
        %s

        def apply_refund(account, refund_id, amount, gateway):
        %s    account.balance += amount
            gateway.notify(refund_id, amount)


        def refund_with_retry(account, refund_id, amount, gateway, strategy=None):
            x = 0
            while True:
                try:
                    return apply_refund(account, refund_id, amount, gateway)
                except TimeoutError:
                    x += 1
                    if x >= 3:
                        raise
                    time.sleep(0)
        '''%(('        self.refunded = set()\n' if fixed else ''),
             ('    if refund_id in account.refunded:\n        return\n    account.refunded.add(refund_id)\n' if fixed else ''))
    w(d+'/ledger/refunds.py',body)
    w(d+'/tests/test_retry.py','''\
        from ledger.refunds import Account, refund_with_retry

        class FlakyGateway:
            def __init__(self):
                self.calls = 0
            def notify(self, refund_id, amount):
                self.calls += 1

        def test_retry_succeeds():
            a = Account(10)
            refund_with_retry(a, "r1", 5, FlakyGateway())
            assert a.balance == 15
        ''')
    sh('git add -A && git commit -qm "feat: retry refund on gateway timeout"',d)
if __name__=='__main__': build(sys.argv[1],sys.argv[2])
