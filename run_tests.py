import sys, types, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import pytest
except ImportError:
    class _R:
        def __init__(s, e, m=None): s.e, s.m = e, m
        def __enter__(s): return s
        def __exit__(s, t, v, tb):
            assert t and issubclass(t, s.e), "expected an error but none came"
            if s.m: assert re.search(s.m, str(v)), str(v)
            return True
    sys.modules['pytest'] = types.SimpleNamespace(raises=lambda e, match=None: _R(e, match))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
import test_erp, test_phase2, test_phase3, test_phase4, test_industry
n, bad = 0, 0
for T in (test_erp, test_phase2, test_phase3, test_phase4, test_industry):
    for k, f in list(vars(T).items()):
        if k.startswith("test_"):
            try: f(); n += 1; print("ok", k)
            except Exception as e:
                bad += 1; import traceback; print("FAIL", k); traceback.print_exc()
if bad: print(bad, "FAILED"); sys.exit(1)
print(n, "tests passed")
