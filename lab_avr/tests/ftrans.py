"""Tradutor mínimo do Fortran gerado para Python (somente para verificação sem compilador)."""
import math, re


def _e(e):
    for a, b in (('.GT.', ' > '), ('.LT.', ' < '), ('.GE.', ' >= '), ('.LE.', ' <= '), ('.EQ.', ' == '),
                 ('.NE.', ' != '), ('.AND.', ' and '), ('.OR.', ' or '), ('.NOT.', ' not ')):
        e = e.replace(a, b)
    e = re.sub(r'\$(\w+)', r"S['\1']", e)
    e = re.sub(r'STORF\(([^()]*)\)', r'STORF[int(\1)]', e)
    e = re.sub(r'\bABS\(', 'abs(', e); e = re.sub(r'\bMAX\(', 'max(', e); e = re.sub(r'\bMIN\(', 'min(', e)
    e = re.sub(r'\bNINT\(', 'round(', e); e = re.sub(r'\bREAL\(', 'float(', e)
    return e


def traduz(src):
    L = []
    for ln in src.splitlines():
        if ln.startswith('     &'):
            L[-1] += ' ' + ln[6:].strip()
        elif ln.startswith('#') or not ln.strip() or ln.strip().startswith('!'):
            continue
        else:
            L.append(ln[6:].strip())
    out, ind = [], 1
    for s in L:
        p = '    ' * ind
        m = re.match(r'IF \((.*)\) THEN$', s)
        if m:
            out.append(p + f'if {_e(m.group(1))}:'); ind += 1; continue
        m = re.match(r'ELSE IF \((.*)\) THEN$', s)
        if m:
            out.append('    ' * (ind - 1) + f'elif {_e(m.group(1))}:'); continue
        if s == 'ELSE':
            out.append('    ' * (ind - 1) + 'else:'); continue
        if s in ('ENDIF', 'ENDDO'):
            out.append(p + 'pass'); ind -= 1; continue
        m = re.match(r'DO (\w+) = (.+), (.+)$', s)
        if m:
            out.append(p + f'for {m.group(1)} in range(int({_e(m.group(2))}), int({_e(m.group(3))})+1):'); ind += 1; continue
        if s.startswith('IF ('):
            d, j = 0, 3
            for j in range(3, len(s)):
                d += s[j] == '('; d -= s[j] == ')'
                if d == 0:
                    break
            out.append(p + f'if {_e(s[4:j])}: {_a(s[j+1:].strip())}'); continue
        out.append(p + _a(s))
    return 'def _f(S, STORF, NSTORF, DELT, TIME, TIMEZERO):\n' + '\n'.join(out) + '\n    return NSTORF\n'


def _a(s):
    l, r = s.split('=', 1)
    l = l.strip()
    l = f"S['{l[1:]}']" if l.startswith('$') else (_e(l) if l.startswith('STORF') else l)
    return f'{l} = {_e(r.strip())}'


def compila(src):
    ns = {'math': math}
    exec(traduz(src), ns)
    return ns['_f']
