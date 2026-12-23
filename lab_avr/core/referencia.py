"""Simulação de referência em Python, interpretando diretamente a IR (independente do código gerado).
Mesma discretização (trapezoidal) e mesma sequência de cálculo dos códigos Fortran e C."""
from __future__ import annotations
import math
from .modelos import Modelo


def _val(x, par, sig):
    if isinstance(x, str):
        return par[x] if x in par else sig[x]
    return float(x)


def _eval(expr, env):
    return eval(expr, {'__builtins__': {}, 'math': math}, dict(env))


def simular(M: Modelo, par: dict, ensaio, registrar_a_cada=1):
    dt = ensaio.dt
    n = int(round(ensaio.duracao / dt))
    st = {}
    T, R = [], {s.nome: [] for s in M.entradas + M.saidas}
    for k in range(n + 1):
        t = k * dt
        t0 = k == 0
        vt, dvref, vs = ensaio.valor(t)
        sig = {'VT': vt, 'DVREF': dvref, 'VS': vs}
        if t0:
            for nome, expr in M.entrad:
                st[nome] = _eval(expr, {**par, **sig})
        for nome, _ in M.entrad:
            sig[nome] = st[nome]
        for b in M.blocos:
            if b.tipo == 'SOMA':
                y = sum((-sig[e[1:]] if e.startswith('-') else sig[e]) for e in b.entradas)
            elif b.tipo == 'GANHO':
                y = _val(b.p[0], par, sig) * sig[b.entradas[0]]
            elif b.tipo == 'LIMITA':
                y = min(_val(b.vmax, par, sig), max(_val(b.vmin, par, sig), sig[b.entradas[0]]))
            elif b.tipo == 'LEDLAG':
                x = sig[b.entradas[0]]
                b0, b1, a0, a1 = (_val(q, par, sig) for q in b.p)
                if t0 or abs(a1) < 1e-12:
                    y = b0 / a0 * x
                else:
                    kk = 2.0 / dt
                    x1, y1 = st[b.nb]
                    y = ((b0 + b1 * kk) * x + (b0 - b1 * kk) * x1 - (a0 - a1 * kk) * y1) / (a0 + a1 * kk)
                if b.vmin or b.vmax:
                    g = b1 / a1 if abs(a1) > 1e-12 else 0.0
                    lo, hi = _val(b.vmin, par, sig), _val(b.vmax, par, sig)
                    y = min(hi, max(lo, y - g * x)) + g * x
                st[b.nb] = (x, y)
            else:
                raise ValueError(b.tipo)
            sig[b.saida] = y
        if k % registrar_a_cada == 0:
            T.append(t)
            for s in M.entradas + M.saidas:
                R[s.nome].append(sig[s.nome])
    return T, R
