"""Projeto PSCAD do ensaio e execução no EMTDC.

Projeto gerado (canvas Main):
  ENSAIO_ENTRADAS ──VT, DVREF, VS──► <MODELO>_F   ──► EFD_F, VM_F, VERR_F
                                  └► <MODELO>_DLL ──► EFD_D, VM_D, VERR_D   (opcional)
  REGISTRO_SAIDAS grava tudo em 'ensaio_saidas.csv' (lido pelo programa)

Dois caminhos de geração:
  * gerar_com_mhi(...)  — usa a biblioteca mhi.pscad com o PSCAD aberto (recomendado);
  * gerar_pscx(...)     — escreve o .pscx diretamente em XML (sem PSCAD; experimental).
Execução:
  * rodar_via_pscad(...) — PSCAD em segundo plano (mhi.pscad), lê o CSV de saída;
  * rodar_emtdc_direto(...) — chama o executável do EMTDC já compilado, sem PSCAD.
"""
from __future__ import annotations
import csv
import glob
import os
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from .modelos import Modelo
from . import gen_fortran as GF

GRID = 18
REG_COLS = ['VT', 'DVREF', 'VS', 'EFD_F', 'VM_F', 'VERR_F', 'EFD_D', 'VM_D', 'VERR_D']


# ---------------------------------------------------------------- especificação dos componentes
def componentes(M: Modelo, com_dll: bool):
    """Lista de definições: (nome, descrição, portas, parâmetros, fortran, título).
    portas: (nome, 'in'|'out', gx, gy); parâmetros: (nome, valor, descrição)."""
    ent = [(s.nome, 'in', -4, 2 * k) for k, s in enumerate(M.entradas)]
    sai = [(s.nome, 'out', 4, 2 * k) for k, s in enumerate(M.saidas)]
    pars = [(p.nome, p.valor, f'{p.desc} [{p.unid}]') for p in M.params]
    defs = [
        ('ENSAIO_ENTRADAS', 'Le ensaio_entradas.txt (t VT DVREF VS) e gera as entradas do ensaio',
         [('VT', 'out', 4, 0), ('DVREF', 'out', 4, 2), ('VS', 'out', 4, 4)],
         [('VT0', 1.0, 'VT sem arquivo de ensaio [pu]')], GF.ENSAIO_ENTRADAS, 'ENSAIO'),
        (f'{M.nome}_F', f'{M.titulo} em Fortran (gerado da base)', ent + sai, pars,
         GF.componente_fortran(M), f'{M.nome}\nFortran'),
        ('REGISTRO_SAIDAS', 'Grava ensaio_saidas.csv', [(c, 'in', -4, 2 * k) for k, c in enumerate(REG_COLS)],
         [('NDEC', 20.0, 'Gravar a cada N passos')], GF.registro_saidas(REG_COLS), 'REGISTRO\nCSV'),
    ]
    if com_dll:
        defs.insert(2, (f'{M.nome}_DLL', f'{M.titulo} chamando {M.nome}.dll (IEEE/CIGRE)', ent + sai, pars,
                        GF.componente_dll(M), f'{M.nome}\nDLL'))
    return defs


def layout(M: Modelo, com_dll: bool):
    """Posições (grade) e ligações por rótulo: {defn: (x, y, {porta: rótulo})}."""
    lig_in = {s.nome: s.nome for s in M.entradas}
    L = {'ENSAIO_ENTRADAS': (10, 10, {'VT': 'VT', 'DVREF': 'DVREF', 'VS': 'VS'}),
         f'{M.nome}_F': (30, 10, {**lig_in, **{s.nome: s.nome + '_F' for s in M.saidas}}),
         'REGISTRO_SAIDAS': (52, 10, {c: c for c in REG_COLS})}
    if com_dll:
        L[f'{M.nome}_DLL'] = (30, 24, {**lig_in, **{s.nome: s.nome + '_D' for s in M.saidas}})
    else:
        L['REGISTRO_SAIDAS'][2].update({'EFD_D': 'EFD_F', 'VM_D': 'VM_F', 'VERR_D': 'VERR_F'})
    return L


# ---------------------------------------------------------------- caminho 1: mhi.pscad (recomendado)
def gerar_com_mhi(M: Modelo, pasta: str, nome_prj: str, par: dict, com_dll: bool, wrapper_c: str | None,
                  duracao: float, dt: float, log=print):
    import mhi.pscad
    from mhi.pscad.wizard import UserDefnWizard
    from mhi.pscad.types import Signal
    try:
        pscad = mhi.pscad.application()
    except Exception:
        pscad = mhi.pscad.launch(minimize=True, splash=False)
    prj = pscad.create_project(1, nome_prj, pasta)
    prj.parameters(time_duration=duracao, time_step=dt * 1e6, sample_step=max(dt * 1e6, 100.0))
    defs = {}
    for nome, desc, portas, pars, fortran, titulo in componentes(M, com_dll):
        w = UserDefnWizard(nome)
        w.description = desc
        for pn, d, gx, gy in portas:
            (w.port.input if d == 'in' else w.port.output)(gx, gy, pn, Signal.REAL)
        ys = [gy for _, _, _, gy in portas]
        w.graphics.rectangle(-54, (min(ys) - 1) * GRID, 54, (max(ys) + 1) * GRID)
        for k, linha in enumerate(titulo.split('\n')):
            w.graphics.text(linha, 0, (min(ys) - 1) * GRID + 14 + 14 * k)
        cat = w.category.add('Parametros')
        for pn, v, d in pars:
            cat.real(pn, description=d, value=v)
        w.script['Fortran'] = fortran
        defs[nome] = w.create_definition(prj)
        log(f'definição criada: {defs[nome].name}')
    main = prj.canvas('Main')
    for nome, (x, y, lig) in layout(M, com_dll).items():
        valores = {pn: par.get(pn, v) for pn, v, _ in next(d for d in componentes(M, com_dll) if d[0] == nome)[3]}
        c = main.create_component(defs[nome], x, y, **valores)
        for porta, rot in lig.items():
            pt = c.port(porta)
            main.create_component('master:datalabel', pt.x, pt.y, Name=rot)
    # gráficos para visualização no PSCAD gráfico
    for k, sig in enumerate(['EFD_F', 'EFD_D', 'VT'] if com_dll else ['EFD_F', 'VT']):
        x, y = 70, 10 + 4 * k
        main.create_component('master:datalabel', x, y, Name=sig)
        pgb = main.create_component('master:pgb', x, y, Name=sig)
        main.create_graph(pgb, 6 + 30 * k, 40)
    if com_dll and wrapper_c:
        destino = os.path.join(pasta, 'cigre_pscad.c')
        if os.path.abspath(wrapper_c) != os.path.abspath(destino):
            shutil.copy(wrapper_c, destino)
        prj.create_resource(destino)
        log('cigre_pscad.c adicionado como recurso do projeto')
    prj.save()
    log(f'Projeto salvo: {prj.filename}')
    return prj


# ---------------------------------------------------------------- caminho 2: XML direto (experimental)
class _Ids:
    def __init__(self):
        self.n = 300000000

    def __call__(self):
        self.n += 1
        return str(self.n)


def _definicao_xml(nome, desc, portas, pars, fortran, titulo, nid):
    d = ET.Element('Definition', classid='UserCmpDefn', name=nome, id=nid(), group='', url='', version='',
                   build='', crc='0', view='false', instances='0', date='0')
    pl = ET.SubElement(d, 'paramlist')
    ET.SubElement(pl, 'param', name='Description', value=desc)
    g = ET.SubElement(d, 'graphics')
    for pn, dirc, gx, gy in portas:
        p = ET.SubElement(g, 'Port', classid='Port', x=str(gx * GRID), y=str(gy * GRID))
        ppl = ET.SubElement(p, 'paramlist')
        for k, v in (('mode', '1' if dirc == 'in' else '2'), ('name', pn), ('datatype', '3'), ('dim', '1'), ('cond', 'true')):
            ET.SubElement(ppl, 'param', name=k, value=v)
    ys = [gy for _, _, _, gy in portas]
    y0, y1 = (min(ys) - 1) * GRID, (max(ys) + 1) * GRID
    r = ET.SubElement(g, 'Gfx', classid='Graphics.Rectangle', x='-54', y=str(y0), w='108', h=str(y1 - y0))
    rpl = ET.SubElement(r, 'paramlist')
    for k, v in (('cond', 'true'), ('color', 'black'), ('dasharray', '0'), ('thickness', '0'), ('port', ''),
                 ('fill_fg', 'Black'), ('fill_bg', 'White'), ('fill_style', '0')):
        ET.SubElement(rpl, 'param', name=k, value=v)
    for k, linha in enumerate(titulo.split('\n')):
        t = ET.SubElement(g, 'Gfx', classid='Graphics.Text', x='0', y=str(y0 + 14 + 14 * k))
        tpl = ET.SubElement(t, 'paramlist')
        for kk, v in (('text', linha), ('cond', 'true'), ('color', 'Black'), ('angle', '0'), ('anchor', '0'),
                      ('full_font', 'Tahoma, 12world')):
            ET.SubElement(tpl, 'param', name=kk, value=v)
    for pn, dirc, gx, gy in portas:     # terminais
        ln = ET.SubElement(g, 'Gfx', classid='Graphics.Line', x=str(gx * GRID), y=str(gy * GRID))
        lpl = ET.SubElement(ln, 'paramlist')
        for k, v in (('cond', 'true'), ('color', 'Black'), ('dasharray', '0'), ('thickness', '0'), ('port', pn)):
            ET.SubElement(lpl, 'param', name=k, value=v)
        ET.SubElement(ln, 'vertex', x='0', y='0')
        ET.SubElement(ln, 'vertex', x=str(18 if dirc == 'in' else -18), y='0')
    f = ET.SubElement(d, 'form', w='320', h='400', splitter='60')
    f.set('category-width', '180'); f.set('help-width', '490')
    c0 = ET.SubElement(f, 'category', name='Configuration')
    ET.SubElement(c0, 'cond').text = 'true'
    pn_ = ET.SubElement(c0, 'parameter', type='Text', name='Name', desc='Name of the component', group='', allowemptystr='true')
    ET.SubElement(pn_, 'value')
    c1 = ET.SubElement(f, 'category', name='Parametros')
    ET.SubElement(c1, 'cond').text = 'true'
    for pn, v, ds in pars:
        pp = ET.SubElement(c1, 'parameter', type='Real', name=pn, desc=ds, group='', content_type='Literal',
                           min='-1e+308', max='1e+308')
        ET.SubElement(pp, 'value').text = repr(float(v))
    sc = ET.SubElement(d, 'script')
    seg = ET.SubElement(sc, 'segment', name='Fortran', classid='CoreSegment')
    seg.text = fortran
    return d


def _user(parent, defn, x, y, params, nid):
    u = ET.SubElement(parent, 'User', classid='UserCmp', id=nid(), name=defn, x=str(x), y=str(y), w='120', h='80',
                      z='-1', orient='0', defn=defn, link='-1', q='4', disable='false')
    pl = ET.SubElement(u, 'paramlist', name='', link='-1', crc='0')
    for k, v in params.items():
        ET.SubElement(pl, 'param', name=k, value=str(v))


def gerar_pscx(M: Modelo, caminho: str, nome_prj: str, par: dict, com_dll: bool, duracao: float, dt: float):
    nid = _Ids()
    prj = ET.Element('project', name=nome_prj, version='5.0.2', schema='', Target='EMTDC')
    st = ET.SubElement(prj, 'paramlist', name='Settings')
    for k, v in {'creator': 'lab_avr', 'time_duration': repr(duracao), 'time_step': repr(dt * 1e6),
                 'sample_step': repr(max(dt * 1e6, 100.0)), 'chatter_threshold': '.001', 'branch_threshold': '.0005',
                 'StartType': '0', 'PlotType': '0', 'output_filename': '$(Namespace).out', 'SnapType': '0',
                 'MrunType': '0', 'Mruns': '1', 'description': f'Ensaio do {M.titulo}'}.items():
        ET.SubElement(st, 'param', name=k, value=v)
    ET.SubElement(prj, 'Layers'); ET.SubElement(prj, 'List', classid='Settings'); ET.SubElement(prj, 'bookmarks')
    gs = ET.SubElement(prj, 'GlobalSubstitutions', name='Default')
    ET.SubElement(gs, 'List', classid='Sub'); ET.SubElement(gs, 'List', classid='ValueSet')
    ET.SubElement(ET.SubElement(gs, 'paramlist'), 'param', name='Current', value='')
    defs = ET.SubElement(prj, 'definitions')
    ds = ET.SubElement(defs, 'Definition', classid='StationDefn', name='DS', id=nid(), group='', url='', version='',
                       build='', crc='0', view='false')
    ET.SubElement(ET.SubElement(ds, 'paramlist', name=''), 'param', name='Description', value='')
    sch = ET.SubElement(ds, 'schematic', classid='StationCanvas')
    ET.SubElement(sch, 'paramlist'); ET.SubElement(sch, 'grouping')
    w = ET.SubElement(sch, 'Wire', classid='Branch', id=nid(), name='Main', x='180', y='180', w='66', h='82',
                      orient='0', disable='false', defn='Main', recv='-1', send='-1', back='-1')
    for x, y in ((0, 0), (0, 18), (54, 54), (54, 72)):
        ET.SubElement(w, 'vertex', x=str(x), y=str(y))
    _user(w, f'{nome_prj}:Main', 0, 0, {}, nid)
    comps = componentes(M, com_dll)
    for c in comps:
        defs.append(_definicao_xml(*c, nid))
    md = ET.SubElement(defs, 'Definition', classid='UserCmpDefn', name='Main', id=nid(), group='', url='', version='',
                       build='', crc='0', key='', view='false', date='0')
    ET.SubElement(ET.SubElement(md, 'paramlist', name=''), 'param', name='Description', value='')
    ET.SubElement(md, 'form', name='', w='320', h='400', splitter='60')
    ET.SubElement(md, 'graphics', viewBox='-200 -200 200 200', size='2')
    msc = ET.SubElement(md, 'schematic', classid='UserCanvas')
    mpl = ET.SubElement(msc, 'paramlist')
    for k, v in (('show_grid', '1'), ('size', '0'), ('orient', '1'), ('show_border', '0'), ('monitor_bus_voltage', '0'),
                 ('show_signal', '0'), ('show_virtual', '0'), ('show_sequence', '0'), ('auto_sequence', '1')):
        ET.SubElement(mpl, 'param', name=k, value=v)
    ET.SubElement(msc, 'grouping')
    for nome, (x, y, lig) in layout(M, com_dll).items():
        c = next(cc for cc in comps if cc[0] == nome)
        _user(msc, f'{nome_prj}:{nome}', x * GRID, y * GRID,
              {'Name': nome, **{pn: repr(float(par.get(pn, v))) for pn, v, _ in c[3]}}, nid)
        pos = {pn: (gx, gy) for pn, _, gx, gy in c[2]}
        for porta, rot in lig.items():
            gx, gy = pos[porta]
            _user(msc, 'master:datalabel', (x + gx) * GRID, (y + gy) * GRID, {'Name': rot}, nid)
    hi = ET.SubElement(prj, 'hierarchy')
    c1 = ET.SubElement(hi, 'call', link='-1', name=f'{nome_prj}:DS', z='-1', view='false', instance='0')
    ET.SubElement(c1, 'call', link='-1', name=f'{nome_prj}:Main', z='-1', view='true', instance='0')
    ET.indent(prj, space='  ')
    with open(caminho, 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(prj, encoding='unicode'))
    return caminho


# ---------------------------------------------------------------- execução
def ler_csv(caminho):
    with open(caminho, newline='') as f:
        rd = csv.reader(f)
        cab = [c.strip() for c in next(rd)]
        dados = {c: [] for c in cab}
        for row in rd:
            if len(row) != len(cab):
                continue
            try:
                vals = [float(v) for v in row]
            except ValueError:
                continue
            for c, v in zip(cab, vals):
                dados[c].append(v)
    return dados['t'], dados


def pastas_temporarias(pasta_prj, nome_prj):
    return [p for p in glob.glob(os.path.join(pasta_prj, nome_prj + '.*')) if os.path.isdir(p)]


def rodar_via_pscad(caminho_pscx: str, lista_ensaios, log=print, timeout=600):
    """Abre o projeto no PSCAD em segundo plano (mhi.pscad), compila uma vez e roda cada ensaio,
    trocando apenas ensaio_entradas.txt. Retorna [(T, dados)] na ordem dos ensaios."""
    import mhi.pscad
    pasta, arq = os.path.split(os.path.abspath(caminho_pscx))
    nome = os.path.splitext(arq)[0]
    try:
        pscad = mhi.pscad.application()
    except Exception:
        pscad = mhi.pscad.launch(minimize=True, splash=False)
    pscad.load(caminho_pscx)
    prj = pscad.project(nome)
    dur = max(E.duracao for E in lista_ensaios)
    prj.parameters(time_duration=dur, time_step=lista_ensaios[0].dt * 1e6)
    log('compilando no PSCAD...')
    prj.build()
    tmp = prj.temp_folder
    res = []
    for E in lista_ensaios:
        prj.parameters(time_duration=E.duracao, time_step=E.dt * 1e6)
        for d in {tmp, pasta, *pastas_temporarias(pasta, nome)}:
            if d and os.path.isdir(d):
                with open(os.path.join(d, 'ensaio_entradas.txt'), 'w') as f:
                    f.write(E.texto())
        saida = os.path.join(tmp, 'ensaio_saidas.csv')
        if os.path.exists(saida):
            os.remove(saida)
        log(f'EMTDC: {E.nome}')
        prj.run()
        t0 = time.time()
        while not os.path.exists(saida) and time.time() - t0 < timeout:
            time.sleep(0.5)
        res.append(ler_csv(saida))
    log(f'executável e arquivos em: {tmp}')
    return res


def rodar_emtdc_direto(exe: str, args: str, lista_ensaios, log=print, timeout=600):
    """Chama o executável do EMTDC já compilado (sem PSCAD), uma vez por ensaio. 'args' é a linha
    de argumentos que o PSCAD usa (copiada uma vez em Project Settings → 'Start simulation manually'
    → Details). Se 'exe' for um .bat/.cmd, ele é executado como está.
    Obs.: a duração simulada é a compilada no projeto; compara-se o trecho comum."""
    if not exe or not os.path.exists(exe):
        raise RuntimeError('Informe o executável do EMTDC (pasta temporária do projeto) ou um .bat.')
    pasta = os.path.dirname(os.path.abspath(exe))
    res = []
    for E in lista_ensaios:
        with open(os.path.join(pasta, 'ensaio_entradas.txt'), 'w') as f:
            f.write(E.texto())
        saida = os.path.join(pasta, 'ensaio_saidas.csv')
        if os.path.exists(saida):
            os.remove(saida)
        cmd = f'"{exe}" {args}'.strip()
        log(f'EMTDC: {E.nome}\n  executando: {cmd}')
        p = subprocess.run(cmd, cwd=pasta, shell=True, capture_output=True, text=True, timeout=timeout)
        if p.stdout:
            log(p.stdout[-1500:])
        if p.returncode != 0:
            log(f'código de retorno {p.returncode}: {p.stderr[-1500:]}')
        if not os.path.exists(saida):
            raise RuntimeError('ensaio_saidas.csv não foi gerado. Verifique a linha de comando do EMTDC.')
        res.append(ler_csv(saida))
    return res


def descricao_projeto(M: Modelo, com_dll: bool):
    """Texto explicativo do projeto de ensaio (para a interface)."""
    L = ['Projeto de ensaio no PSCAD (canvas Main) — ligações por rótulos de sinal (data labels):', '']
    for nome, desc, portas, pars, _, _ in componentes(M, com_dll):
        ent = [p for p, d, _, _ in portas if d == 'in']
        sai = [p for p, d, _, _ in portas if d == 'out']
        L.append(f'  {nome}: {desc}')
        L.append(f'      entradas: {", ".join(ent) or "—"}   saídas: {", ".join(sai) or "—"}')
        L.append(f'      parâmetros: {", ".join(p for p, _, _ in pars)}')
    L += ['', 'Ligações:']
    for nome, (x, y, lig) in layout(M, com_dll).items():
        L.append(f'  {nome} @ ({x},{y}): ' + ', '.join(f'{p}→{r}' for p, r in lig.items()))
    L += ['', 'Arquivos trocados com o EMTDC (pasta de execução):',
          '  ensaio_entradas.txt  — tabela t VT DVREF VS (lida em t = 0 pelo ENSAIO_ENTRADAS)',
          '  ensaio_saidas.csv    — gravado pelo REGISTRO_SAIDAS (t, entradas, EFD/VM/VERR do Fortran e da DLL)']
    if com_dll:
        L += ['', 'O componente _DLL chama CIGSTP (cigre_pscad.c), que carrega a DLL IEEE/CIGRÉ em tempo de',
              'execução. Sem a opção mhi.pscad, adicione cigre_pscad.c em Project Settings → Fortran →',
              'Additional Source Files (ou em Resources) antes de compilar.']
    return '\n'.join(L)
