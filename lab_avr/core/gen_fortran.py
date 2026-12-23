"""Geração de Fortran (forma fixa) para componentes do PSCAD.

Componentes gerados:
  <MODELO>_F    controlador em Fortran puro (segmento Fortran do componente)
  <MODELO>_DLL  controlador chamando a DLL IEEE/CIGRÉ via o invólucro C (cigre_pscad.c)
  ENSAIO_ENTRADAS  lê 'ensaio_entradas.txt' em t = 0 e gera VT, DVREF, VS (linear por partes)
  REGISTRO_SAIDAS  grava 'ensaio_saidas.csv' (para leitura fora do PSCAD)
"""
from __future__ import annotations
import re
import unicodedata
from .modelos import Modelo

C7 = '      '


def _ascii(t):
    return unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().replace('\u00b7', '*')


def _cuts(s):
    """Posições de quebra fora de constantes de caractere: espaço (preferido) ou operador."""
    q, sp, op = False, [], []
    for i, c in enumerate(s):
        if c == "'":
            q = not q
        elif not q and i > 0:
            if c == ' ':
                sp.append(i)
            elif c in ',+*/':
                op.append(i)
    return sp, op


def wrap(stmt, ind=0, width=66):
    """Quebra uma instrução em linhas de forma fixa (coluna 7, continuação '&' na coluna 6)."""
    pre = C7 + ' ' * ind
    if len(pre) + len(stmt) <= width:
        return [pre + stmt]
    out, cur, first = [], stmt, True
    while len(pre) + len(cur) + (0 if first else 4) > width:
        lim = width - len(pre) - (0 if first else 4)
        sp, op = _cuts(cur)
        c1 = [i for i in sp if 10 < i <= lim]
        c2 = [i for i in op if 10 < i <= lim]
        if not c1 and not c2:
            break
        cut = max(c1) if c1 else max(c2)
        out.append(cur[:cut].rstrip()); cur = cur[cut:].lstrip(); first = False
    out.append(cur)
    return [pre + out[0]] + ['     &    ' + ' ' * ind + x for x in out[1:]]


def _expr(expr, M: Modelo, sig_var):
    pn = {p.nome for p in M.params}

    def rep(m):
        t = m.group(0)
        if t in pn:
            return f'(${t})'
        if t in sig_var:
            return sig_var[t]
        return t
    return re.sub(r'[A-Za-z_][A-Za-z0-9_]*', rep, expr)


def _q(x, M, sig_var):
    if isinstance(x, str):
        return _expr(x, M, sig_var)
    s = repr(float(x))
    return s if ('.' in s or 'e' in s) else s + '.0'


def componente_fortran(M: Modelo) -> str:
    est = M.mapa_estados()
    ins = {s.nome for s in M.entradas}
    sig_var = {s.nome: f'${s.nome}' for s in M.entradas}
    for s in M.sinais_internos():
        sig_var[s] = f'Z{s}'
    L = [f'#STORAGE REAL:{M.n_estados()}',
         '#LOCAL REAL ZK, ZG, ZX, ZY, ZB0, ZB1, ZA0, ZA1, ZLO, ZHI']
    internos = [f'Z{s}' for s in M.sinais_internos()]
    for i in range(0, len(internos), 6):
        L.append('#LOCAL REAL ' + ', '.join(internos[i:i + 6]))
    body = [f'! {M.titulo} - gerado a partir da base (CDU {M.nome})',
            '! ---- inicializacao em regime (ENTRAD)', 'IF (TIMEZERO) THEN']
    for nome, expr in M.entrad:
        body.append(('  ', f'STORF(NSTORF+{est[nome]}) = {_expr(expr, M, sig_var)}'))
    body.append('ENDIF')
    for nome, _ in M.entrad:
        body.append(f'Z{nome} = STORF(NSTORF+{est[nome]})')
    for b in M.blocos:
        body.append(f'! ---- {b.nb} {b.tipo}: {b.coment}')
        e0 = b.entradas[0]
        if b.tipo == 'SOMA':
            terms = ' '.join(('- ' if e.startswith('-') else '+ ') + sig_var[e.lstrip('-')] for e in b.entradas)
            body.append(f'{sig_var[b.saida]} = {terms.lstrip("+ ")}')
        elif b.tipo == 'GANHO':
            body.append(f'{sig_var[b.saida]} = {_q(b.p[0], M, sig_var)}*{sig_var[e0]}')
        elif b.tipo == 'LIMITA':
            body.append(f'{sig_var[b.saida]} = MAX({_q(b.vmin, M, sig_var)}, MIN({_q(b.vmax, M, sig_var)}, {sig_var[e0]}))')
        elif b.tipo == 'LEDLAG':
            i = est[b.nb]
            b0, b1, a0, a1 = (_q(x, M, sig_var) for x in b.p)
            body += [f'ZX = {sig_var[e0]}', f'ZB0 = {b0}', f'ZB1 = {b1}', f'ZA0 = {a0}', f'ZA1 = {a1}',
                     'IF (TIMEZERO .OR. ABS(ZA1) .LT. 1.0E-12) THEN', ('  ', 'ZY = ZB0/ZA0*ZX'), 'ELSE',
                     ('  ', 'ZK = 2.0/DELT'),
                     ('  ', f'ZY = ((ZB0 + ZB1*ZK)*ZX + (ZB0 - ZB1*ZK)*STORF(NSTORF+{i}) - (ZA0 - ZA1*ZK)*STORF(NSTORF+{i + 1}))/(ZA0 + ZA1*ZK)'),
                     'ENDIF']
            if b.vmin or b.vmax:
                body += ['ZG = 0.0', 'IF (ABS(ZA1) .GE. 1.0E-12) ZG = ZB1/ZA1',
                         f'ZLO = {_q(b.vmin, M, sig_var)}', f'ZHI = {_q(b.vmax, M, sig_var)}',
                         'ZY = MAX(ZLO, MIN(ZHI, ZY - ZG*ZX)) + ZG*ZX']
            body += [f'STORF(NSTORF+{i}) = ZX', f'STORF(NSTORF+{i + 1}) = ZY', f'{sig_var[b.saida]} = ZY']
        else:
            raise ValueError(b.tipo)
    body.append('! ---- saidas')
    for s in M.saidas:
        body.append(f'${s.nome} = {sig_var[s.nome]}')
    body.append(f'NSTORF = NSTORF + {M.n_estados()}')
    return '\n'.join(L + _render(body)) + '\n'


def _render(body):
    out, ind = [], 0
    for item in body:
        s = item[1] if isinstance(item, tuple) else item
        if s.startswith('!'):
            out.append((C7 + ' ' * ind + _ascii(s))[:72])
            continue
        if s.startswith(('ENDIF', 'ELSE', 'ENDDO')):
            ind -= 2
        out += wrap(s, ind)
        if s.startswith('ELSE') or (s.startswith('IF') and s.endswith('THEN')) or s.startswith('DO '):
            ind += 2
    return out


def componente_dll(M: Modelo) -> str:
    """Componente que chama a DLL IEEE/CIGRÉ pelo invólucro C (CIGSTP)."""
    ni, no, npar = len(M.entradas), len(M.saidas), len(M.params)
    nbuf = ni + no + npar
    io, oo, po = 0, ni, ni + no
    body = [f'! {M.titulo} - chamada da DLL IEEE/CIGRE ({M.nome}.dll)',
            '! buffers em STORF: entradas, saidas e parametros',
            'ZKR = KIND(STORF(NSTORF))', 'ZH = STORI(NSTORI)', 'ZF = 0', 'IF (TIMEZERO) ZF = 1']
    for k, s in enumerate(M.entradas):
        body.append(f'STORF(NSTORF+{io + k}) = ${s.nome}')
    for k, p in enumerate(M.params):
        body.append(f'STORF(NSTORF+{po + k}) = (${p.nome})')
    body.append(f'CALL CIGSTP(ZH, ZF, ZKR, TIME, DELT, STORF(NSTORF+{io}), STORF(NSTORF+{oo}), STORF(NSTORF+{po}), {ni}, {no}, {npar})')
    for k, s in enumerate(M.saidas):
        body.append(f'${s.nome} = STORF(NSTORF+{oo + k})')
    body += ['STORI(NSTORI) = ZH', f'NSTORF = NSTORF + {nbuf}', 'NSTORI = NSTORI + 1']
    L = [f'#STORAGE REAL:{nbuf} INTEGER:1', '#LOCAL INTEGER ZH, ZKR, ZF']
    return '\n'.join(L + _render(body)) + '\n'


ENSAIO_ENTRADAS = """\
#STORAGE REAL:201
#LOCAL INTEGER ZN, ZI, ZIO, ZJ
#LOCAL REAL ZA
      ! le a tabela do ensaio (t VT DVREF VS) uma unica vez, em t = 0
      IF (TIMEZERO) THEN
        ZN = 0
        OPEN(UNIT=91, FILE='ensaio_entradas.txt', STATUS='OLD',
     &       IOSTAT=ZIO)
        IF (ZIO .EQ. 0) THEN
          DO ZI = 1, 50
            ZJ = NSTORF + 4*(ZI - 1)
            READ(91, *, IOSTAT=ZIO) STORF(ZJ+1), STORF(ZJ+2),
     &           STORF(ZJ+3), STORF(ZJ+4)
            IF (ZIO .NE. 0) EXIT
            ZN = ZI
          ENDDO
          CLOSE(91)
        ENDIF
        STORF(NSTORF+200) = REAL(ZN)
      ENDIF
      ZN = NINT(STORF(NSTORF+200))
      IF (ZN .EQ. 0) THEN
        $VT = $VT0
        $DVREF = 0.0
        $VS = 0.0
      ELSE
        ZI = 1
        DO ZJ = 1, ZN - 1
          IF (STORF(NSTORF+4*ZJ+1) .LE. TIME + 1.0E-9) ZI = ZJ + 1
        ENDDO
        ZJ = NSTORF + 4*(ZI - 1)
        IF (ZI .GE. ZN) THEN
          $VT = STORF(ZJ+2)
          $DVREF = STORF(ZJ+3)
          $VS = STORF(ZJ+4)
        ELSE IF (STORF(ZJ+5) - STORF(ZJ+1) .LT. 1.0E-12) THEN
          $VT = STORF(ZJ+6)
          $DVREF = STORF(ZJ+7)
          $VS = STORF(ZJ+8)
        ELSE
          ZA = (TIME - STORF(ZJ+1))/(STORF(ZJ+5) - STORF(ZJ+1))
          $VT = STORF(ZJ+2) + ZA*(STORF(ZJ+6) - STORF(ZJ+2))
          $DVREF = STORF(ZJ+3) + ZA*(STORF(ZJ+7) - STORF(ZJ+3))
          $VS = STORF(ZJ+4) + ZA*(STORF(ZJ+8) - STORF(ZJ+4))
        ENDIF
      ENDIF
      NSTORF = NSTORF + 201
"""


def registro_saidas(cols):
    n = len(cols)
    head = 't,' + ','.join(cols)
    vals = ['TIME'] + [f'${c}' for c in cols]
    body = ['! grava as saidas do ensaio em arquivo texto (CSV)', 'IF (TIMEZERO) THEN',
            ("  ", "OPEN(UNIT=92, FILE='ensaio_saidas.csv', STATUS='REPLACE')"),
            ("  ", f"WRITE(92,'(A)') '{head}'"),
            ("  ", 'STORI(NSTORI) = 0'), 'ENDIF',
            'IF (MOD(STORI(NSTORI), MAX(1, NINT($NDEC))) .EQ. 0) THEN',
            ("  ", f"WRITE(92,'(ES17.9,{n}(\",\",ES17.9))') " + ', '.join(vals)),
            ("  ", 'FLUSH(92)'), 'ENDIF',
            'STORI(NSTORI) = STORI(NSTORI) + 1', 'NSTORI = NSTORI + 1']
    return '\n'.join(['#STORAGE INTEGER:1'] + _render(body)) + '\n'
