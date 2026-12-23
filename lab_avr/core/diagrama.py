"""Diagrama de blocos (estilo PSCAD/ANATEM) desenhado a partir da IR, com matplotlib.

Regras de desenho:
  * caminho principal (da 1ª entrada até a 1ª saída) em linha reta, da esquerda para a direita;
  * blocos fora do caminho principal em linhas abaixo, na coluna de seu nível;
  * sinais que não vêm do bloco imediatamente anterior entram como "rótulo de sinal" (seta curta
    com o nome), como os data labels do PSCAD;
  * limites de estado (anti-windup) desenhados como barras no canto do bloco, com o nome do limite.
"""
from __future__ import annotations
from matplotlib.patches import FancyBboxPatch, Circle, FancyArrowPatch
from .modelos import Modelo

BW, BH = 1.9, 1.05      # largura/altura do bloco
DX, DY = 3.0, 2.3       # passo de coluna e de linha
COR_BLOCO = '#eef4fb'
COR_BORDA = '#2b5c8a'


def _tex_par(M, x):
    if isinstance(x, str):
        p = next((q for q in M.params if q.nome == x), None)
        return p.tex or p.nome if p else x
    v = float(x)
    return f'{v:g}'


def _poly(c0, c1, M):
    """Monta 'c0 + c1 s' em mathtext, omitindo termos nulos e coeficientes 1."""
    t0 = None if (not isinstance(c0, str) and float(c0) == 0.0) else _tex_par(M, c0)
    t1 = None if (not isinstance(c1, str) and float(c1) == 0.0) else _tex_par(M, c1)
    if t1 is not None:
        t1 = 's' if t1 == '1' else f's{t1}'
    termos = [t for t in (t0, t1) if t is not None]
    return ' + '.join(termos) if termos else '0'


def rotulo_bloco(b, M):
    if b.tipo == 'LEDLAG':
        num, den = _poly(b.p[0], b.p[1], M), _poly(b.p[2], b.p[3], M)
        return rf'$\dfrac{{{num}}}{{{den}}}$' if den != '1' else f'${num}$'
    if b.tipo == 'GANHO':
        return f'${_tex_par(M, b.p[0])}$'
    return ''


def _nivel(M: Modelo):
    prod = {b.saida: b for b in M.blocos}
    nivel = {}

    def lv(nb):
        if nb in nivel:
            return nivel[nb]
        b = next(x for x in M.blocos if x.nb == nb)
        n = 0
        for e in b.entradas:
            src = prod.get(e.lstrip('-'))
            if src:
                n = max(n, lv(src.nb) + 1)
        nivel[nb] = n
        return n
    for b in M.blocos:
        lv(b.nb)
    return nivel


def _caminho_principal(M: Modelo):
    prod = {b.saida: b for b in M.blocos}
    cam, s = [], M.saidas[0].nome
    while s in prod:
        b = prod[s]
        cam.insert(0, b.nb)
        nxt = [e.lstrip('-') for e in b.entradas if e.lstrip('-') in prod]
        s = nxt[0] if nxt else None
        if s is None:
            break
    return cam


def _seta(ax, p0, p1, cor='#222222', lw=1.2):
    ax.add_patch(FancyArrowPatch(p0, p1, arrowstyle='-|>', mutation_scale=11, lw=lw, color=cor,
                                 shrinkA=0, shrinkB=0))


def desenhar(M: Modelo, ax):
    ax.clear()
    ax.set_axis_off()
    nivel = _nivel(M)
    cam = _caminho_principal(M)
    pos = {}
    ocup = {}
    for nb in cam:
        pos[nb] = (nivel[nb] * DX + DX, 0.0)
        ocup.setdefault(nivel[nb], 1)
    for b in M.blocos:
        if b.nb not in pos:
            c = nivel[b.nb]
            r = ocup.get(c, 0) + (1 if c in ocup and ocup[c] == 1 and False else 0)
            r = max(1, ocup.get(c, 0))
            pos[b.nb] = (c * DX + DX, -r * DY)
            ocup[c] = r + 1
    prod = {b.saida: b for b in M.blocos}
    bloco = {b.nb: b for b in M.blocos}

    def porta_saida(nb):
        x, y = pos[nb]
        b = bloco[nb]
        return (x + (0.45 if b.tipo == 'SOMA' else BW / 2), y)

    def porta_entrada(nb):
        x, y = pos[nb]
        b = bloco[nb]
        return (x - (0.45 if b.tipo == 'SOMA' else BW / 2), y)

    # blocos
    for b in M.blocos:
        x, y = pos[b.nb]
        if b.tipo == 'SOMA':
            ax.add_patch(Circle((x, y), 0.45, fc='white', ec=COR_BORDA, lw=1.5))
            ax.text(x, y, r'$\Sigma$', ha='center', va='center', fontsize=13)
        else:
            ax.add_patch(FancyBboxPatch((x - BW / 2, y - BH / 2), BW, BH, boxstyle='round,pad=0.02,rounding_size=0.08',
                                        fc=COR_BLOCO, ec=COR_BORDA, lw=1.5))
            if b.tipo == 'LIMITA':
                xs = [x - 0.6, x - 0.25, x + 0.25, x + 0.6]
                ys = [y - 0.28, y - 0.28, y + 0.28, y + 0.28]
                ax.plot(xs, ys, color='#222', lw=1.6)
                ax.plot([x - 0.65, x + 0.65], [y, y], color='#999', lw=0.6)
                ax.plot([x, x], [y - 0.42, y + 0.42], color='#999', lw=0.6)
            else:
                ax.text(x, y, rotulo_bloco(b, M), ha='center', va='center', fontsize=12)
        if b.tipo == 'SOMA':   # rótulo deslocado para não cobrir a entrada de cima
            ax.text(x + 0.30, y - 0.30, f'{b.nb} {b.tipo}', ha='left', va='top', fontsize=7.5, color='#555')
        else:
            ax.text(x, y + BH / 2 + 0.12, f'{b.nb} {b.tipo}', ha='center', va='bottom', fontsize=7.5, color='#555')
        # limites (LIMITA: na entrada; LEDLAG: no estado, barras anti-windup)
        if b.vmin or b.vmax:
            tx = lambda s: f'${_tex_par(M, s)}$' if s in M.nomes_param() else s
            xr = x + BW / 2 - 0.12
            if b.tipo == 'LEDLAG':
                ax.plot([xr - 0.25, xr + 0.25], [y + BH / 2 + 0.02, y + BH / 2 + 0.25], color='#b03030', lw=1.6)
                ax.plot([xr - 0.25, xr + 0.25], [y - BH / 2 - 0.25, y - BH / 2 - 0.02], color='#b03030', lw=1.6)
            ax.text(xr + 0.3, y + BH / 2 + 0.25, tx(b.vmax), fontsize=8.5, color='#b03030', va='bottom')
            ax.text(xr + 0.3, y - BH / 2 - 0.25, tx(b.vmin), fontsize=8.5, color='#b03030', va='top')
    # ligações
    entradas = {s.nome for s in M.entradas} | {n for n, _ in M.entrad}
    for b in M.blocos:
        xin, yin = porta_entrada(b.nb)
        dados = list(b.entradas)
        if b.tipo == 'SOMA':
            # a entrada vinda do bloco anterior na mesma linha ocupa a posição da esquerda
            def _direta(e):
                src_ = prod.get(e.lstrip('-'))
                return src_ is not None and abs(pos[src_.nb][1] - pos[b.nb][1]) < 1e-9 and nivel[b.nb] - nivel[src_.nb] == 1
            dados.sort(key=lambda e: 0 if _direta(e) else 1)
            if not any(_direta(e) for e in dados):
                dados.insert(0, None)
        for j, e in enumerate(dados):
            if e is None:
                continue
            nome = e.lstrip('-')
            neg = e.startswith('-')
            src = prod.get(nome)
            if b.tipo == 'SOMA':
                # entradas distribuídas ao redor do círculo: esquerda, cima, baixo, ...
                x, y = pos[b.nb]
                pontos = [(x - 0.45, y), (x, y + 0.45), (x, y - 0.45), (x - 0.32, y - 0.32), (x - 0.32, y + 0.32)]
                alvo = pontos[j % len(pontos)]
                vec = {0: (-1, 0), 1: (0, 1), 2: (0, -1), 3: (-0.7, -0.7), 4: (-0.7, 0.7)}[j % 5]
            else:
                alvo, vec = (xin, yin), (-1, 0)
            direto = src is not None and src.nb in pos and abs(pos[src.nb][1] - pos[b.nb][1]) < 1e-9 and \
                nivel[b.nb] - nivel[src.nb] == 1 and vec == (-1, 0)
            if direto:
                p0 = porta_saida(src.nb)
                _seta(ax, p0, alvo)
                ax.text((p0[0] + alvo[0]) / 2, p0[1] + 0.12, nome, ha='center', va='bottom', fontsize=8.5, color='#1f4e79')
            elif src is None and nome in entradas and vec == (-1, 0) and nivel[b.nb] == 0 and abs(pos[b.nb][1]) < 1e-9:
                p0 = (alvo[0] - 1.6, alvo[1])
                _seta(ax, p0, alvo)
                ax.text(p0[0] - 0.08, p0[1], nome, ha='right', va='center', fontsize=10, fontweight='bold', color='#1f4e79')
            else:
                comp = 1.0
                p0 = (alvo[0] + vec[0] * comp, alvo[1] + vec[1] * comp)
                _seta(ax, p0, alvo, cor='#1f4e79')
                ha = 'right' if vec[0] < 0 else 'center'
                va = 'bottom' if vec[1] > 0 else ('top' if vec[1] < 0 else 'center')
                dx = -0.08 if vec[0] < 0 else 0
                dy = 0.05 if vec[1] > 0 else (-0.05 if vec[1] < 0 else 0)
                cor = '#1f4e79' if nome in entradas else '#6a3d9a'
                ax.text(p0[0] + dx, p0[1] + dy, nome, ha=ha, va=va, fontsize=9, color=cor,
                        fontweight='bold' if nome in entradas else 'normal')
            if b.tipo == 'SOMA':
                ox = {0: (-0.22, 0.16), 1: (0.16, 0.2), 2: (0.16, -0.24), 3: (-0.3, -0.12), 4: (-0.3, 0.05)}[j % 5]
                ax.text(alvo[0] + ox[0], alvo[1] + ox[1], '−' if neg else '+', fontsize=10, ha='center', va='center',
                        color='#b03030' if neg else '#2a7a2a', fontweight='bold')
    # saídas dos blocos que não alimentam o bloco seguinte do caminho → rótulo de saída
    usados_diretos = set()
    for b in M.blocos:
        for e in b.entradas:
            src = prod.get(e.lstrip('-'))
            if src and abs(pos[src.nb][1] - pos[b.nb][1]) < 1e-9 and nivel[b.nb] - nivel[src.nb] == 1 and b.tipo != 'SOMA':
                usados_diretos.add(src.nb)
            if src and b.tipo == 'SOMA' and abs(pos[src.nb][1] - pos[b.nb][1]) < 1e-9 and nivel[b.nb] - nivel[src.nb] == 1:
                usados_diretos.add(src.nb)
    saidas = {s.nome for s in M.saidas}
    for b in M.blocos:
        if b.nb in usados_diretos and b.saida not in saidas:
            continue
        p0 = porta_saida(b.nb)
        p1 = (p0[0] + 1.0, p0[1])
        if b.saida in saidas and b.nb in usados_diretos:
            # saída monitorada que também segue no caminho: derivação para cima
            xm = p0[0] + 0.35
            ax.plot([xm, xm], [p0[1], p0[1] + 0.9], color='#2a7a2a', lw=1)
            ax.plot(xm, p0[1], 'o', ms=3, color='#2a7a2a')
            _seta(ax, (xm, p0[1] + 0.9), (xm + 0.6, p0[1] + 0.9), cor='#2a7a2a')
            ax.text(xm + 0.65, p0[1] + 0.9, b.saida, ha='left', va='center', fontsize=9, color='#2a7a2a', fontweight='bold')
            continue
        cor = '#2a7a2a' if b.saida in saidas else '#6a3d9a'
        _seta(ax, p0, p1, cor=cor)
        ax.text(p1[0] + 0.08, p1[1], b.saida, ha='left', va='center', fontsize=9.5 if b.saida in saidas else 9,
                color=cor, fontweight='bold' if b.saida in saidas else 'normal')
    # ENTRAD (inicialização)
    if M.entrad:
        txt = '; '.join(f'{n} = {e}' for n, e in M.entrad)
        ax.text(min(p[0] for p in pos.values()) - 3.0, min(p[1] for p in pos.values()) - 1.5, f'Inicialização em regime (ENTRAD): {txt}',
                fontsize=8.5, color='#444', ha='left', va='top')
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    ax.set_xlim(min(xs) - 3.2, max(xs) + 2.6)
    ax.set_ylim(min(ys) - 2.0, max(ys) + 2.0)
    ax.set_aspect('equal')
    ax.set_title(f'{M.titulo} ({M.nome}) — diagrama de blocos gerado da base', fontsize=10)
    # legenda de cores
    ax.text(min(xs) - 3.0, min(ys) - 1.0, 'azul: entradas   verde: saídas   roxo: sinais internos (rótulos)   '
            'vermelho: limites', fontsize=7.5, color='#555', va='top')
