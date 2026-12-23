"""Base de dados de controladores e representação intermediária (IR).

Cada controlador é descrito como um CDU do ANATEM: blocos numerados, sinais nomeados,
parâmetros (DEFPAR) e inicialização (ENTRAD calculada em regime). Os geradores de
Fortran, C (DLL IEEE/CIGRÉ), a referência Python, o arquivo ANATEM e o diagrama de
blocos partem desta mesma descrição.

Tipos de bloco suportados (semântica do Manual ANATEM 13.0):
  LEDLAG  (P1 + s·P2)/(P3 + s·P4); limites opcionais na variável de estado
  SOMA    soma com sinais (+/−)
  GANHO   P1 · x
  LIMITA  limita a entrada entre VMIN e VMAX
"""
from __future__ import annotations
import re
import textwrap
from dataclasses import dataclass, field

TIPOS = ('LEDLAG', 'SOMA', 'GANHO', 'LIMITA')


@dataclass
class Param:
    nome: str
    valor: float
    unid: str
    desc: str
    vmin: float = -1e30
    vmax: float = 1e30
    tex: str = ''           # símbolo para o diagrama (mathtext)


@dataclass
class Sinal:
    nome: str
    unid: str
    desc: str
    origem: str = 'IMPORT'  # entradas: IMPORT <var> | ENTRAD | INPUT ; saídas: EXPORT | SAIDA
    var_anatem: str = ''    # variável ANATEM associada (ex.: VTR, EFD)


@dataclass
class Bloco:
    nb: str
    tipo: str
    entradas: list          # nomes de sinais (prefixo '-' = sinal negativo na SOMA)
    saida: str
    p: list = field(default_factory=list)   # números ou nomes de parâmetros
    vmin: str = ''          # sinal ou parâmetro
    vmax: str = ''
    coment: str = ''


@dataclass
class Modelo:
    nome: str
    titulo: str
    descricao: str
    entradas: list          # [Sinal]
    saidas: list            # [Sinal]
    params: list            # [Param]
    entrad: list            # [(nome, expressão de inicialização em regime)]
    blocos: list            # [Bloco], em ordem de execução
    nota: str = ''

    # ---------------------------------------------------------------- consultas
    def param(self, nome):
        return next(p for p in self.params if p.nome == nome)

    def nomes_param(self):
        return [p.nome for p in self.params]

    def sinais_internos(self):
        ext = {s.nome for s in self.entradas}
        vistos = [nome for nome, _ in self.entrad]
        for b in self.blocos:
            if b.saida not in ext and b.saida not in vistos:
                vistos.append(b.saida)
        return vistos

    def n_estados(self):
        return len(self.entrad) + 2 * sum(1 for b in self.blocos if b.tipo == 'LEDLAG')

    def mapa_estados(self):
        """Índices (base 0) dos estados: ENTRAD e (x anterior, y anterior) de cada LEDLAG."""
        m, k = {}, 0
        for nome, _ in self.entrad:
            m[nome] = k; k += 1
        for b in self.blocos:
            if b.tipo == 'LEDLAG':
                m[b.nb] = k; k += 2
        return m

    # ---------------------------------------------------------------- consistência
    def validar(self):
        """Retorna a lista de problemas encontrados (vazia = modelo consistente)."""
        erros = []
        pn = set(self.nomes_param())
        definidos = {s.nome for s in self.entradas} | {n for n, _ in self.entrad}
        nomes = [s.nome for s in self.entradas + self.saidas] + list(pn) + [n for n, _ in self.entrad]
        nomes += [b.saida for b in self.blocos]
        for n in nomes:
            if len(n) > 6:
                erros.append(f'nome "{n}" com mais de 6 caracteres (limite do formato ANATEM)')
            if not re.fullmatch(r'[A-Z][A-Z0-9_]*', n):
                erros.append(f'nome "{n}" inválido (use A-Z, 0-9, _ e comece com letra)')
        if len(set(nomes)) != len(nomes):
            dup = sorted({n for n in nomes if nomes.count(n) > 1 and n not in {b.saida for b in self.blocos}})
            if dup:
                erros.append(f'nomes repetidos: {dup}')
        for nome, expr in self.entrad:
            for t in re.findall(r'[A-Za-z_]\w*', expr):
                if t not in pn and t not in {s.nome for s in self.entradas}:
                    erros.append(f'ENTRAD {nome}: "{t}" não é parâmetro nem entrada')
        nbs = [b.nb for b in self.blocos]
        if len(set(nbs)) != len(nbs):
            erros.append('números de bloco repetidos')
        for b in self.blocos:
            if b.tipo not in TIPOS:
                erros.append(f'{b.nb}: tipo {b.tipo} não suportado')
                continue
            for e in b.entradas:
                if e.lstrip('-') not in definidos:
                    erros.append(f'{b.nb} {b.tipo}: entrada {e.lstrip("-")} usada antes de ser calculada')
            for lim in (b.vmin, b.vmax):
                if lim and lim not in pn and lim not in definidos:
                    erros.append(f'{b.nb}: limite {lim} indefinido')
            for x in b.p:
                if isinstance(x, str) and x not in pn:
                    erros.append(f'{b.nb}: parâmetro #{x} não definido')
            n_esp = {'LEDLAG': 4, 'GANHO': 1, 'SOMA': 0, 'LIMITA': 0}[b.tipo]
            if len(b.p) != n_esp:
                erros.append(f'{b.nb} {b.tipo}: esperava {n_esp} parâmetros')
            if b.tipo == 'LIMITA' and not (b.vmin and b.vmax):
                erros.append(f'{b.nb} LIMITA: VMIN e VMAX são obrigatórios')
            if b.tipo != 'SOMA' and len(b.entradas) != 1:
                erros.append(f'{b.nb} {b.tipo}: deve ter 1 entrada')
            if b.tipo == 'LEDLAG':
                a0 = b.p[2]
                if not isinstance(a0, str) and abs(a0) < 1e-12:
                    erros.append(f'{b.nb} LEDLAG: P3 não pode ser nulo')
            definidos.add(b.saida)
        for s in self.saidas:
            if s.nome not in definidos:
                erros.append(f'saída {s.nome} não é calculada por nenhum bloco')
        for p in self.params:
            if not (p.vmin <= p.valor <= p.vmax):
                erros.append(f'parâmetro {p.nome} = {p.valor} fora da faixa [{p.vmin:g}, {p.vmax:g}]')
        return erros

    # ---------------------------------------------------------------- formato ANATEM
    def cdu_texto(self):
        """CDU no formato de colunas do ANATEM (DCDU): (nb)i(tipo)o(stip)s(vent) (vsai) ( p1 )( p2 )( p3 )( p4 ) (vmin) (vmax)."""
        pn = set(self.nomes_param())

        def campo(x):
            if x == '' or x is None:
                return ''
            if isinstance(x, str):
                return ('#' + x) if x in pn else x
            s = f'{x:.6g}'
            if '.' not in s and 'e' not in s:
                s += '.'
            return s[:6]

        def linha(nb='', tipo='', stip='', s=' ', vent='', vsai='', p=('', '', '', ''), vmin='', vmax=''):
            r = f'{nb:>4} {tipo:<6} {stip:<6}{s}{vent:<6} {vsai:<6} ' + ''.join(f'{campo(x):<6}' for x in p)
            r = r.ljust(57) + f' {campo(vmin):<6} {campo(vmax):<6}'
            return r.rstrip()

        L = ['(', f'( {self.titulo} - gerado pelo laboratório a partir da base de controladores', f'( {self.descricao}',
             '(', 'DCDU', '(ncdu) ( nome cdu )', f' 9001 {self.nome}',
             '(EFPAR (npar) (       valpar       )']
        for p in self.params:
            L.append(f'DEFPAR {("#" + p.nome):<6}  {p.valor:<20.10g}   ( {p.desc} [{p.unid}]')
        L.append('(nb)i(tipo)o(stip)s(vent) (vsai) ( p1 )( p2 )( p3 )( p4 ) (vmin) (vmax)')
        k = 1
        for s in self.entradas:
            if s.origem == 'IMPORT':
                L.append(linha(f'{k:04d}', 'IMPORT', s.var_anatem or s.nome, ' ', '', s.nome))
            elif s.origem == 'INPUT':
                L.append(linha(f'{k:04d}', 'INPUT', '', ' ', '', s.nome))
            else:
                L.append(linha(f'{k:04d}', 'ENTRAD', '', ' ', '', s.nome))
            k += 1
        for nome, _ in self.entrad:
            L.append(linha(f'{k:04d}', 'ENTRAD', '', ' ', '', nome)); k += 1
        for b in self.blocos:
            L.append(f'( {b.nb}: {b.coment}')
            for j, e in enumerate(b.entradas):
                sg = '-' if e.startswith('-') else ' '
                if j == 0:
                    L.append(linha(b.nb, b.tipo, '', sg, e.lstrip('-'), b.saida, (list(b.p) + ['', '', '', ''])[:4],
                                   b.vmin, b.vmax))
                else:
                    L.append(linha('', '', '', sg, e.lstrip('-'), b.saida))
        for s in self.saidas:
            L.append(linha(f'{k:04d}', 'EXPORT' if s.origem == 'EXPORT' else 'SAIDA', s.var_anatem if s.origem == 'EXPORT' else '',
                           ' ', s.nome, '')); k += 1
        L.append('(EFVAL (stip) (vdef) ( d1 )')
        for s in self.entradas:
            if s.origem != 'IMPORT':
                L.append(f'DEFVAL        {s.nome:<6} 0.')
        L += ['(  ENTRAD sem DEFVAL: calculada na inicialização em regime ('
              + '; '.join(f'{n} = {e}' for n, e in self.entrad) + ')', 'FIMCDU', '(', '999999']
        # comentários longos são quebrados em várias linhas '(' (registros do ANATEM com até 80 colunas)
        saida = []
        for l in L:
            if l.startswith('(') and len(l) > 80:
                pref = l[:l.index('(') + 1] + (' ' if l[1:2] == ' ' else '')
                ind = pref + ' ' * (len(l) - len(l.lstrip('( ')) - len(pref) if l.startswith('(  ') else 0)
                saida += textwrap.wrap(l[len(pref):].strip(), 80, initial_indent=ind, subsequent_indent=ind + '  ')
            else:
                saida.append(l)
        return '\n'.join(saida) + '\n'


# ---------------------------------------------------------------- base de dados
def st1a_simplificado() -> Modelo:
    """IEEE 421.5 ST1A simplificado (sistema de excitação estático, fonte de potencial).
    Simplificações: KC = 0, KF = 0, TB1 = TC1 = 0, sem UEL/OEL/porta HV;
    VAMAX/VAMIN coincidentes com os limites do retificador VT·VRMAX / VT·VRMIN (no estado)."""
    P = [
        Param('TR', 0.02, 's', 'Constante de tempo do transdutor', 0.0, 10.0, 'T_R'),
        Param('VIMAX', 0.2, 'pu', 'Limite máximo do erro de tensão', 0.0, 10.0, 'V_{IMAX}'),
        Param('VIMIN', -0.2, 'pu', 'Limite mínimo do erro de tensão', -10.0, 0.0, 'V_{IMIN}'),
        Param('TC', 1.0, 's', 'Constante de avanço', 0.0, 100.0, 'T_C'),
        Param('TB', 10.0, 's', 'Constante de atraso', 1e-6, 100.0, 'T_B'),
        Param('KA', 200.0, 'pu/pu', 'Ganho do regulador', 1e-6, 10000.0, 'K_A'),
        Param('TA', 0.02, 's', 'Constante de tempo do regulador', 0.0, 10.0, 'T_A'),
        Param('VRMAX', 5.0, 'pu', 'Teto positivo (multiplica VT)', 0.0, 100.0, 'V_{RMAX}'),
        Param('VRMIN', -4.0, 'pu', 'Teto negativo (multiplica VT)', -100.0, 0.0, 'V_{RMIN}'),
        Param('EFD0', 1.6, 'pu', 'EFD no regime inicial', -100.0, 100.0, 'E_{FD0}'),
    ]
    return Modelo(
        nome='ST1A_SIMPL', titulo='IEEE ST1A simplificado',
        descricao='Excitatriz estática IEEE 421.5 tipo ST1A, forma mínima: transdutor, '
                  'avanço-atraso e amplificador com teto proporcional a VT.',
        entradas=[Sinal('VT', 'pu', 'Tensão terminal', 'IMPORT', 'VTR'),
                  Sinal('DVREF', 'pu', 'Variação da referência (ensaios)', 'ENTRAD'),
                  Sinal('VS', 'pu', 'Sinal estabilizador (PSS)', 'INPUT')],
        saidas=[Sinal('EFD', 'pu', 'Tensão de campo', 'EXPORT', 'EFD'),
                Sinal('VM', 'pu', 'Tensão medida', 'SAIDA'),
                Sinal('VERR', 'pu', 'Erro de tensão', 'SAIDA')],
        params=P,
        entrad=[('VREF0', 'EFD0/KA + VT - VS')],
        blocos=[
            Bloco('0010', 'LEDLAG', ['VT'], 'VM', [1.0, 0.0, 1.0, 'TR'], coment='transdutor 1/(1+sTR)'),
            Bloco('0020', 'SOMA', ['VREF0', 'DVREF', '-VM', 'VS'], 'VERR', coment='erro de tensao'),
            Bloco('0030', 'LIMITA', ['VERR'], 'VI', vmin='VIMIN', vmax='VIMAX', coment='limite do erro'),
            Bloco('0040', 'LEDLAG', ['VI'], 'VLL', [1.0, 'TC', 1.0, 'TB'], coment='avanco-atraso (1+sTC)/(1+sTB)'),
            Bloco('0050', 'GANHO', ['VT'], 'VRMX', ['VRMAX'], coment='teto positivo VT*VRMAX'),
            Bloco('0060', 'GANHO', ['VT'], 'VRMN', ['VRMIN'], coment='teto negativo VT*VRMIN'),
            Bloco('0070', 'LEDLAG', ['VLL'], 'EFD', ['KA', 0.0, 1.0, 'TA'], vmin='VRMN', vmax='VRMX',
                  coment='amplificador KA/(1+sTA), limite no estado'),
        ],
        nota='Valores de parâmetros ilustrativos (típicos), não de uma usina específica.')


BASE = {'ST1A_SIMPL': st1a_simplificado}
