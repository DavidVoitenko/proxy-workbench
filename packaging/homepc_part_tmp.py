"""Modules of a list in one process, each with its name, so that one slow or broken module does not hide the others."""
import faulthandler, io, sys, time, unittest
sys.path.insert(0, '.')
for name in open(sys.argv[1]).read().split():
    began, out = time.monotonic(), io.StringIO()
    faulthandler.dump_traceback_later(240, exit=True)
    try:
        r = unittest.TextTestRunner(stream=out, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName(name))
        bad = [str(t).split(' ')[0] + ': ' + e.strip().splitlines()[-1][:160] for t, e in r.failures + r.errors]
    except BaseException as exc:
        bad = [repr(exc)[:200]]
    print(('BAD ' if bad else 'ok  ') + name, round(time.monotonic() - began, 1), *bad, sep='\n     ' if bad else ' ', flush=True)
print('END', flush=True)
