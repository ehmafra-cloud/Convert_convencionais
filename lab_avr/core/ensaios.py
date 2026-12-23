"""Ensaios do controlador isolado.

Um ensaio é uma série linear por partes (t, VT, DVREF, VS). Pontos com o mesmo t representam
degraus (vale o último). O mesmo arquivo de ensaio é usado pela referência Python, pelo teste
da DLL e pelo componente ENSAIO_ENTRADAS dentro do EMTDC (lido em t = 0).

Conjunto padrão (parametrizável): degrau de referência, rampa de tensão e afundamento de tensão.
"""
from __future__ import annotations
import copy
from dataclasses import dataclass, field

NMAX = 50        # pontos máximos (limite do componente Fortran de ensaio)
TOL_T = 1e-9     # tolerância de tempo (igual à do Fortran)


@dataclass
class Ensaio:
    nome: str
    duracao: float
    dt: float
    pontos: list = field(default_factory=list)   # [(t, VT, DVREF, VS)]

    def valor(self, t):
        P = self.pontos
        i = 0
        while i + 1 < len(P) and P[i + 1][0] <= t + TOL_T:
            i += 1
        if i + 1 >= len(P):
            return P[-1][1:]
        t0, t1 = P[i][0], P[i + 1][0]
        if t1 - t0 < 1e-12:
            return P[i + 1][1:]
        a = (t - t0) / (t1 - t0)
        return tuple(P[i][k] + a * (P[i + 1][k] - P[i][k]) for k in (1, 2, 3))

    def texto(self):
        return '\n'.join(f'{t:.9g} {a:.9g} {b:.9g} {c:.9g}' for t, a, b, c in self.pontos) + '\n'

    def validar(self):
        erros = []
        if not self.pontos:
            erros.append('ensaio sem pontos')
        if len(self.pontos) > NMAX:
            erros.append(f'ensaio com mais de {NMAX} pontos')
        ts = [p[0] for p in self.pontos]
        if any(b < a for a, b in zip(ts, ts[1:])):
            erros.append('tempos do ensaio fora de ordem')
        if self.dt <= 0 or self.duracao <= 0:
            erros.append('passo e duração devem ser positivos')
        if self.duracao / self.dt > 5e6:
            erros.append('ensaio longo demais (passos > 5 milhões)')
        return erros


@dataclass
class TesteParam:
    nome: str
    valor: float
    unid: str
    desc: str


@dataclass
class Teste:
    id: str
    titulo: str
    descricao: str
    params: list            # [TesteParam]

    def p(self, nome):
        return next(x.valor for x in self.params if x.nome == nome)

    def resumo(self):
        return ', '.join(f'{x.nome}={x.valor:g}{x.unid}' for x in self.params)

    def construir(self, dt: float, vt0: float = 1.0) -> Ensaio:
        dur, t1 = self.p('duracao'), self.p('t_ini')
        if self.id == 'degrau':
            a = self.p('amplitude')
            pts = [(0.0, vt0, 0.0, 0.0), (t1, vt0, 0.0, 0.0), (t1, vt0, a, 0.0), (dur, vt0, a, 0.0)]
        elif self.id == 'rampa':
            a, tr = self.p('amplitude'), self.p('t_rampa')
            pts = [(0.0, vt0, 0.0, 0.0), (t1, vt0, 0.0, 0.0), (t1 + tr, vt0 + a, 0.0, 0.0), (dur, vt0 + a, 0.0, 0.0)]
        elif self.id == 'afundamento':
            vr, tf = self.p('v_residual'), self.p('t_falta')
            pts = [(0.0, vt0, 0.0, 0.0), (t1, vt0, 0.0, 0.0), (t1, vr, 0.0, 0.0), (t1 + tf, vr, 0.0, 0.0),
                   (t1 + tf, vt0, 0.0, 0.0), (dur, vt0, 0.0, 0.0)]
        else:
            raise ValueError(self.id)
        pts = [p for p in pts if p[0] <= dur + 1e-12]
        if pts[-1][0] < dur:
            pts.append((dur,) + tuple(pts[-1][1:]))
        return Ensaio(f'{self.titulo} ({self.resumo()})', dur, dt, pts)


TESTES_PADRAO = [
    Teste('degrau', 'Degrau de referência', 'Degrau em VREF (via DVREF) com VT constante: resposta em malha aberta.',
          [TesteParam('amplitude', 0.01, ' pu', 'amplitude do degrau em VREF'),
           TesteParam('t_ini', 1.0, ' s', 'instante do degrau'),
           TesteParam('duracao', 10.0, ' s', 'duração do ensaio')]),
    Teste('rampa', 'Rampa de tensão', 'Rampa em VT (sobretensão lenta): verifica o sinal da resposta e o teto negativo.',
          [TesteParam('amplitude', 0.02, ' pu', 'variação total de VT'),
           TesteParam('t_ini', 1.0, ' s', 'início da rampa'),
           TesteParam('t_rampa', 2.0, ' s', 'duração da rampa'),
           TesteParam('duracao', 10.0, ' s', 'duração do ensaio')]),
    Teste('afundamento', 'Afundamento de tensão', 'VT cai para a tensão residual durante a falta e volta: '
          'verifica o teto VT·VRMAX e a recuperação.',
          [TesteParam('v_residual', 0.7, ' pu', 'tensão residual durante o afundamento'),
           TesteParam('t_ini', 1.0, ' s', 'início do afundamento'),
           TesteParam('t_falta', 0.15, ' s', 'duração do afundamento'),
           TesteParam('duracao', 5.0, ' s', 'duração do ensaio')]),
]


def conjunto_padrao():
    return copy.deepcopy(TESTES_PADRAO)
