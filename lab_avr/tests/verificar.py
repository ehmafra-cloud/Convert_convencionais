"""Verificação do laboratório (sem PSCAD), multiplataforma.

Parte A — consistência: base de dados, CDU do ANATEM, Fortran (formato fixo), XML do projeto, testes inválidos.
Parte B — verificação cruzada: referência Python × Fortran gerado (traduzido para Python) × DLL IEEE/CIGRÉ ×
          invólucro do PSCAD (REAL de 8 e 4 bytes) × leitura do ensaio em Fortran.
Uso: python tests/verificar.py
"""
import copy, ctypes as C, os, sys
import xml.etree.ElementTree as ET
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI)); sys.path.insert(0, AQUI)
from core.acoes import Sessao, EXT, TOL_DLL
from core import ensaios, gen_fortran, compilar, cigre_host, modelos
import ftrans

falhas = []
def ok(cond, txt):
    print(('  ok    ' if cond else '  FALHA ') + txt)
    if not cond:
        falhas.append(txt)

print('PARTE A — consistência')
S = Sessao(pasta=os.path.join(os.path.dirname(AQUI), 'saida'))
M, par = S.M, S.par
ok(M.validar() == [], 'modelo da base consistente: ' + ('; '.join(M.validar()) or 'sem problemas'))
for desc, mexe in (('nome de bloco com 7 caracteres', lambda m: setattr(m.blocos[0], 'saida', 'ABCDEFG')),
                   ('parâmetro inexistente', lambda m: next(b for b in m.blocos if b.p).p.__setitem__(0, 'XYZ')),
                   ('limite mínimo > máximo', lambda m: (setattr(m.params[[p.nome for p in m.params].index('VIMIN')], 'valor', 1.0)))):
    m2 = copy.deepcopy(M)
    try:
        mexe(m2)
        ok(len(m2.validar()) > 0, f'modelo inválido detectado ({desc}): {m2.validar()[:1]}')
    except Exception as e:
        ok(False, f'modelo inválido ({desc}) gerou exceção {e!r}')
try:
    S2 = Sessao(pasta=S.pasta); S2.aplicar_parametros({'KA': '-1'}); ok(False, 'KA negativo aceito')
except ValueError as e:
    ok(True, f'parâmetro fora da faixa rejeitado: {e}')
cdu = M.cdu_texto().splitlines()
ok('DCDU' in cdu, 'CDU contém o código de execução DCDU')
ok(all(len(l) <= 80 for l in cdu), 'CDU com linhas ≤ 80 colunas')
ok('FIMCDU' in cdu and cdu[-1].strip() == '999999', 'CDU fecha com FIMCDU e 999999')
fx = S.gerar_fortran(log=lambda *_: None)
ok(all(len(l) <= 72 for t in fx.values() for l in t.splitlines()), 'Fortran com linhas ≤ 72 colunas')
ok(all(t.isascii() for t in fx.values()), 'Fortran só com ASCII')
S.gerar_projeto(False, True, log=lambda *_: None)
try:
    ET.parse(S.pscx); ok(True, 'projeto .pscx é XML bem formado')
except ET.ParseError as e:
    ok(False, f'projeto .pscx inválido: {e}')
for T in S.testes:
    E = T.construir(50e-6)
    ok(E.validar() == [], f'teste padrão "{T.titulo}" válido ({len(E.pontos)} pontos)')
T = copy.deepcopy(S.testes[0]); [setattr(p, 'valor', -1.0) for p in T.params if p.nome == 'duracao']
ok(len(T.construir(50e-6).validar()) > 0, 'teste com duração negativa rejeitado')

print()
print('PARTE B — verificação cruzada (erro máximo em pu)')
S.gerar_dll(log=lambda *_: None)
wrap = compilar.compilar(S.p('dll', 'cigre_pscad.c'), S.p('dll', 'cigre_pscad_teste' + EXT))
W = C.CDLL(wrap)
fF = ftrans.compila(gen_fortran.componente_fortran(M))
src = gen_fortran.ENSAIO_ENTRADAS
fE = ftrans.compila(src[src.index('      ZN = NINT('):])
os.environ['LAB_DLL_PATH'] = S.dll

lista = [T.construir(50e-6) for T in S.testes]
lista.append(ensaios.Ensaio('Degrau em VS (PSS) 0,02', 4.0, 50e-6, [(0, 1, 0, 0), (1, 1, 0, 0), (1, 1, 0, 0.02), (4, 1, 0, 0.02)]))
print(f"{'ensaio':36s} {'DLL':>8s} {'Fortran':>8s} {'inv r8':>8s} {'inv r4':>8s} {'ensaioF':>8s}")
for E in lista:
    T, Rr = S._ref(E, 1)
    _, Rd, _ = cigre_host.executar(S.dll, par, E)
    ST = [0.0] * 500; be = 210
    for i, row in enumerate(E.pontos):
        for j, v in enumerate(row):
            ST[be + 4 * i + 1 + j] = v
    ST[be + 200] = len(E.pontos)
    H8, H4 = C.c_int(0), C.c_int(0)
    eF = e8 = e4 = eE = 0.0
    for k, t in enumerate(T):
        Sg = {'VT0': 1.0}
        fE(Sg, ST, be, 50e-6, t, k == 0)
        vt, dv, vs = E.valor(t)
        eE = max(eE, abs(Sg['VT'] - vt), abs(Sg['DVREF'] - dv), abs(Sg['VS'] - vs))
        Sg.update(par)
        fF(Sg, ST, 1, 50e-6, t, k == 0)
        eF = max(eF, abs(Sg['EFD'] - Rr['EFD'][k]), abs(Sg['VM'] - Rr['VM'][k]))
        for kr, H, ty in ((8, H8, C.c_double), (4, H4, C.c_float)):
            IN = (ty * 3)(vt, dv, vs); OUT = (ty * 3)(); PAR = (ty * 10)(*[par[p.nome] for p in M.params])
            W.cigstp_(C.byref(H), C.byref(C.c_int(int(k == 0))), C.byref(C.c_int(kr)), C.byref(ty(t)), C.byref(ty(50e-6)),
                      IN, OUT, PAR, C.byref(C.c_int(3)), C.byref(C.c_int(3)), C.byref(C.c_int(10)))
            e = abs(OUT[0] - Rr['EFD'][k])
            if kr == 8: e8 = max(e8, e)
            else: e4 = max(e4, e)
    eD = max(max(abs(a - b) for a, b in zip(Rd[s.nome], Rr[s.nome])) for s in M.saidas)
    print(f'{E.nome[:36]:36s} {eD:8.1e} {eF:8.1e} {e8:8.1e} {e4:8.1e} {eE:8.1e}')

    ok(eD <= TOL_DLL and eF <= 1e-12 and e8 <= 1e-12 and e4 <= 1e-4 and eE <= 1e-12, f'{E.nome}: dentro das tolerâncias')

print()
print('RESULTADO:', 'TUDO APROVADO' if not falhas else f'{len(falhas)} FALHA(S)')
sys.exit(1 if falhas else 0)
