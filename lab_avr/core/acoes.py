"""Ações do programa (usadas pela interface e pelos testes), com registro das etapas geradas."""
from __future__ import annotations
import csv
import os
import sys
import time
from dataclasses import dataclass, field
from .modelos import BASE
from . import gen_fortran, gen_c, compilar, pscad_proj, referencia, cigre_host, ensaios

EXT = '.dll' if sys.platform.startswith('win') else '.so'
TOL_DLL = 1e-9       # DLL × referência (mesma aritmética em dupla precisão)
TOL_EMTDC = 1e-3     # EMTDC × referência (REAL pode ser de 4 bytes; amostragem a cada NDEC passos)

ETAPAS = [('anatem', '1. Base ANATEM (CDU) + diagrama'), ('fortran', '2. Código Fortran (componente PSCAD)'),
          ('dll', '3. DLL IEEE/CIGRÉ'), ('projeto', '4. Projeto PSCAD de ensaio'),
          ('teste_dll', '5. Testes na DLL (sem PSCAD)'), ('teste_emtdc', '6. Testes chamando o EMTDC')]


@dataclass
class Etapa:
    id: str
    titulo: str
    status: str = 'pendente'     # pendente | ok | erro
    quando: str = ''
    arquivos: list = field(default_factory=list)
    msg: str = ''


@dataclass
class Resultado:
    teste: str
    ensaio: object
    curvas: dict = field(default_factory=dict)    # fonte -> (T, {sinal: lista})
    erros: dict = field(default_factory=dict)     # fonte -> erro máximo em EFD/VM/VERR
    aprovado: dict = field(default_factory=dict)  # fonte -> bool


class Sessao:
    def __init__(self, nome_modelo='ST1A_SIMPL', pasta='saida'):
        self.M = BASE[nome_modelo]()
        self.par = {p.nome: p.valor for p in self.M.params}
        self.pasta = os.path.abspath(pasta)
        self.ts = 50e-6
        self.nome_prj = f'LAB_{self.M.nome}'
        self.etapas = {i: Etapa(i, t) for i, t in ETAPAS}
        self.testes = ensaios.conjunto_padrao()
        self.resultados = {}            # id do teste -> Resultado
        self.info_dll = None
        self.log_compilacao = ''

    # ---------------------------------------------------------------- utilidades
    def p(self, *a):
        d = os.path.join(self.pasta, *a[:-1]) if len(a) > 1 else self.pasta
        os.makedirs(d, exist_ok=True)
        return os.path.join(self.pasta, *a)

    @property
    def dll(self):
        return self.p('dll', self.M.nome + EXT)

    @property
    def pscx(self):
        return self.p('pscad', self.nome_prj + '.pscx')

    def _marca(self, eid, arquivos=(), msg='', status='ok'):
        e = self.etapas[eid]
        e.status, e.quando, e.arquivos, e.msg = status, time.strftime('%H:%M:%S'), list(arquivos), msg

    def aplicar_parametros(self, valores: dict):
        for nome, v in valores.items():
            p = self.M.param(nome)
            x = float(str(v).replace(',', '.'))
            if not (p.vmin <= x <= p.vmax):
                raise ValueError(f'{nome} = {x} fora da faixa [{p.vmin:g}, {p.vmax:g}]')
            p.valor = x
            self.par[nome] = x
        erros = self.M.validar()
        if erros:
            raise ValueError('Modelo inconsistente:\n' + '\n'.join(erros))

    def teste(self, tid):
        return next(t for t in self.testes if t.id == tid)

    # ---------------------------------------------------------------- 1. base ANATEM
    def gerar_anatem(self, log=print):
        erros = self.M.validar()
        if erros:
            self._marca('anatem', status='erro', msg='; '.join(erros))
            raise ValueError('Modelo inconsistente:\n' + '\n'.join(erros))
        txt = self.M.cdu_texto()
        cdu = self.p('anatem', self.M.nome + '.cdu')
        with open(cdu, 'w', encoding='latin-1', errors='replace') as f:
            f.write(txt)
        png = self.p('anatem', self.M.nome + '_diagrama.png')
        from matplotlib.figure import Figure
        from .diagrama import desenhar
        fig = Figure(figsize=(13, 5))
        desenhar(self.M, fig.add_subplot(111))
        fig.tight_layout()
        fig.savefig(png, dpi=110)
        self._marca('anatem', [cdu, png], f'{len(self.M.blocos)} blocos, {len(self.M.params)} parâmetros, consistência OK')
        log(f'CDU ANATEM: {cdu}\nDiagrama: {png}')
        return txt

    # ---------------------------------------------------------------- 2. Fortran
    def gerar_fortran(self, log=print):
        arqs = {f'{self.M.nome}_componente.f': gen_fortran.componente_fortran(self.M),
                f'{self.M.nome}_DLL_componente.f': gen_fortran.componente_dll(self.M),
                'ENSAIO_ENTRADAS.f': gen_fortran.ENSAIO_ENTRADAS,
                'REGISTRO_SAIDAS.f': gen_fortran.registro_saidas(pscad_proj.REG_COLS)}
        caminhos = []
        for n, t in arqs.items():
            for k, ln in enumerate(t.splitlines(), 1):
                if len(ln) > 72 or not ln.isascii():
                    raise ValueError(f'{n}, linha {k}: excede 72 colunas ou não é ASCII')
            c = self.p('fortran', n)
            with open(c, 'w') as f:
                f.write(t)
            caminhos.append(c)
        self._marca('fortran', caminhos, 'formato fixo verificado (≤ 72 colunas, ASCII)')
        log('Fortran gravado em ' + os.path.dirname(caminhos[0]))
        return arqs

    # ---------------------------------------------------------------- 3. DLL
    def gerar_dll(self, compilador=None, log=print):
        fontes = gen_c.escrever_fontes(self.M, self.p('dll', ''), self.ts, self.dll)
        buf = []

        def lg(m):
            buf.append(str(m)); log(m)
        try:
            compilar.compilar(self.p('dll', self.M.nome + '.c'), self.dll, compilador, lg)
        except Exception as e:
            self.log_compilacao = '\n'.join(buf) + f'\n{e}'
            self._marca('dll', fontes, str(e), 'erro')
            raise
        self.log_compilacao = '\n'.join(buf)
        self.info_dll = cigre_host.info(self.dll)
        i = self.info_dll
        msg = (f"interface IEEE/CIGRÉ {i['versao_interface']}, Ts = {i['ts']:g} s, {len(i['entradas'])} entradas, "
               f"{len(i['saidas'])} saídas, {len(i['parametros'])} parâmetros, estados {i['estados']}")
        self._marca('dll', [self.dll] + fontes, msg)
        log('DLL verificada: ' + msg)
        return i

    def ler_info_dll(self):
        if os.path.exists(self.dll):
            self.info_dll = cigre_host.info(self.dll)
        return self.info_dll

    # ---------------------------------------------------------------- 4. projeto PSCAD
    def gerar_projeto(self, usar_mhi=False, com_dll=True, log=print):
        E = max((t.construir(self.ts) for t in self.testes), key=lambda e: e.duracao)
        arqs = []
        wrapper = None
        if com_dll:
            gen_c.escrever_fontes(self.M, self.p('dll', ''), self.ts, self.dll)
            wrapper = self.p('pscad', 'cigre_pscad.c')
            with open(wrapper, 'w', encoding='utf-8') as f:
                f.write(gen_c.wrapper_autocontido(self.M, self.dll))
            arqs.append(wrapper)
        ent = self.p('pscad', 'ensaio_entradas.txt')
        with open(ent, 'w') as f:
            f.write(self.testes[0].construir(self.ts).texto())
        arqs.append(ent)
        if usar_mhi:
            pscad_proj.gerar_com_mhi(self.M, self.p('pscad', ''), self.nome_prj, self.par, com_dll, wrapper,
                                     E.duracao, self.ts, log)
        else:
            pscad_proj.gerar_pscx(self.M, self.pscx, self.nome_prj, self.par, com_dll, E.duracao, self.ts)
            if com_dll:
                log('ATENÇÃO: no PSCAD, adicione cigre_pscad.c em Project Settings → Fortran → '
                    'Additional Source Files (ou em Resources) antes de compilar.')
        self._marca('projeto', [self.pscx] + arqs, ('criado pelo PSCAD (mhi.pscad)' if usar_mhi else
                                                    'XML gerado sem PSCAD (experimental)') +
                    (', com componente DLL' if com_dll else ''))
        log(f'Projeto: {self.pscx}')
        return pscad_proj.descricao_projeto(self.M, com_dll)

    # ---------------------------------------------------------------- testes
    def _ref(self, E, a_cada):
        return referencia.simular(self.M, self.par, E, a_cada)

    @staticmethod
    def _erro(Tx, Rx, Tr, Rr, dt, sinais=('EFD', 'VM', 'VERR')):
        passo = Tr[1] - Tr[0] if len(Tr) > 1 else dt
        idx = [min(int(round(t / passo)), len(Tr) - 1) for t in Tx]
        return max(max(abs(Rx[s][j] - Rr[s][i]) for j, i in enumerate(idx)) for s in sinais if s in Rx)

    def _salvar_csv(self, tid, fonte, T, R):
        c = self.p('testes', f'{tid}_{fonte}.csv')
        cols = [k for k in R if R[k]]
        with open(c, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['t'] + cols)
            for k, t in enumerate(T):
                w.writerow([f'{t:.9g}'] + [f'{R[c_][k]:.10g}' for c_ in cols])
        return c

    def testar_dll(self, ids=None, log=print):
        if not os.path.exists(self.dll):
            raise RuntimeError('DLL ainda não gerada — execute a etapa 3.')
        info = self.info_dll or self.ler_info_dll()
        if info and abs(info['ts'] - self.ts) > 1e-12 * max(1.0, self.ts):
            raise RuntimeError(f"A DLL foi gerada com Ts = {info['ts']:g} s e o passo atual é {self.ts:g} s. "
                               'Gere a DLL novamente (etapa 3).')
        arqs = []
        for T_ in [t for t in self.testes if ids is None or t.id in ids]:
            E = T_.construir(self.ts)
            erros = E.validar()
            if erros:
                raise ValueError(f'{T_.titulo}: ' + '; '.join(erros))
            a_cada = max(1, int(round(0.002 / E.dt)))
            Tr, Rr = self._ref(E, a_cada)
            Td, Rd, _ = cigre_host.executar(self.dll, self.par, E, a_cada)
            r = self.resultados.setdefault(T_.id, Resultado(T_.id, E))
            r.ensaio = E
            r.curvas['Referência Python'] = (Tr, Rr)
            r.curvas['DLL (sem PSCAD)'] = (Td, Rd)
            err = self._erro(Td, Rd, Tr, Rr, E.dt)
            r.erros['DLL (sem PSCAD)'], r.aprovado['DLL (sem PSCAD)'] = err, err <= TOL_DLL
            arqs += [self._salvar_csv(T_.id, 'referencia', Tr, Rr), self._salvar_csv(T_.id, 'dll', Td, Rd)]
            log(f"{T_.titulo}: DLL × referência = {err:.2e} pu → {'APROVADO' if err <= TOL_DLL else 'REPROVADO'}")
        ok = all(r.aprovado.get('DLL (sem PSCAD)', False) for r in self.resultados.values() if 'DLL (sem PSCAD)' in r.aprovado)
        self._marca('teste_dll', arqs, 'todos aprovados' if ok else 'há reprovações', 'ok' if ok else 'erro')
        return ok

    def testar_emtdc(self, ids=None, modo='pscad', exe='', args='', log=print):
        sel = [t for t in self.testes if ids is None or t.id in ids]
        Es = [t.construir(self.ts) for t in sel]
        if modo == 'pscad':
            if not os.path.exists(self.pscx):
                raise RuntimeError('Projeto PSCAD ainda não gerado — execute a etapa 4.')
            saidas = pscad_proj.rodar_via_pscad(self.pscx, Es, log)
        else:
            saidas = pscad_proj.rodar_emtdc_direto(exe, args, Es, log)
        arqs, ok = [], True
        for T_, E, (T, D) in zip(sel, Es, saidas):
            Tr, Rr = self._ref(E, 1)
            r = self.resultados.setdefault(T_.id, Resultado(T_.id, E))
            r.ensaio = E
            a_cada = max(1, int(round(0.002 / E.dt)))
            r.curvas.setdefault('Referência Python', self._ref(E, a_cada))
            for suf, fonte in (('F', 'EMTDC – Fortran'), ('D', 'EMTDC – DLL')):
                if f'EFD_{suf}' not in D:
                    continue
                R = {'EFD': D[f'EFD_{suf}'], 'VM': D[f'VM_{suf}'], 'VERR': D[f'VERR_{suf}'],
                     'VT': D['VT'], 'DVREF': D['DVREF'], 'VS': D['VS']}
                Tc = [t for t in T if t <= E.duracao + 1e-9]
                R = {k: v[:len(Tc)] for k, v in R.items()}
                r.curvas[fonte] = (Tc, R)
                err = self._erro(Tc, R, Tr, Rr, E.dt)
                r.erros[fonte], r.aprovado[fonte] = err, err <= TOL_EMTDC
                ok &= err <= TOL_EMTDC
                arqs.append(self._salvar_csv(T_.id, 'emtdc_' + suf, Tc, R))
                log(f"{T_.titulo}: {fonte} × referência = {err:.2e} pu → {'APROVADO' if err <= TOL_EMTDC else 'REPROVADO'}")
        self._marca('teste_emtdc', arqs, 'todos aprovados' if ok else 'há reprovações', 'ok' if ok else 'erro')
        return ok
