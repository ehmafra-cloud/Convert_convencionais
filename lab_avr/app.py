"""Laboratório de reguladores ANATEM → PSCAD (protótipo).

Fluxo (cada etapa fica registrada e visível na interface):
  1. Base ANATEM (CDU) + diagrama de blocos
  2. Código Fortran do componente PSCAD
  3. DLL no padrão IEEE/CIGRÉ (TB 958)
  4. Projeto PSCAD de ensaio
  5. Testes na DLL, sem PSCAD
  6. Testes chamando o EMTDC (PSCAD em segundo plano ou executável direto)

Execute:  python app.py     (Python 3.10+ 64 bits, numpy, matplotlib; mhi-pscad para o PSCAD)
"""
from __future__ import annotations
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import matplotlib
matplotlib.use('TkAgg')
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from core.modelos import BASE
from core.acoes import Sessao, ETAPAS, TOL_DLL, TOL_EMTDC
from core import diagrama, gen_c

CORES = {'Referência Python': '#222222', 'DLL (sem PSCAD)': '#1f77b4', 'EMTDC – Fortran': '#d62728',
         'EMTDC – DLL': '#2ca02c'}
ESTILOS = {'Referência Python': '-', 'DLL (sem PSCAD)': '--', 'EMTDC – Fortran': '-.', 'EMTDC – DLL': ':'}
ICONE = {'pendente': '○', 'ok': '✔', 'erro': '✖'}

AJUDA = """COMO USAR

O controlador selecionado na base de dados passa pelas etapas abaixo. Cada uma grava arquivos
na pasta de saída e tem uma aba própria para conferência:

  1. Base ANATEM      → aba "1. ANATEM (CDU)" e aba "Diagrama de blocos"
                        arquivo .cdu no formato de colunas do ANATEM + figura do diagrama
  2. Fortran          → aba "2. Fortran (PSCAD)"
                        componente do controlador, componente que chama a DLL, componentes de ensaio
  3. DLL IEEE/CIGRÉ   → aba "3. DLL IEEE/CIGRÉ"
                        código C, cabeçalhos, log de compilação e dados lidos da própria DLL (Model_GetInfo)
  4. Projeto PSCAD    → aba "4. Projeto PSCAD"
                        .pscx de ensaio: ENSAIO_ENTRADAS → controlador (Fortran e DLL) → REGISTRO_SAIDAS
  5/6. Testes         → aba "5. Testes"
                        conjunto padrão parametrizável: degrau, rampa e afundamento de tensão.
                        Selecione um teste na tabela para ver os gráficos; edite os parâmetros e clique em
                        "Aplicar". Os resultados ficam em saida/testes/*.csv.

Critérios de aprovação (erro máximo em EFD, VM e VERR em relação à referência Python):
  DLL × referência ≤ {TOL_DLL:g} pu   |   EMTDC × referência ≤ {TOL_EMTDC:g} pu

Botão "Executar etapas 1→5" faz toda a cadeia sem PSCAD e termina com os testes na DLL.

EMTDC SEM ABRIR O PSCAD
  Compile o projeto uma vez no PSCAD. Em Project Settings ative "Start simulation manually", rode e copie a
  linha de comando mostrada em Details. Informe aqui o executável (pasta temporária do projeto: *.gf81, *.if18…)
  e os argumentos. A partir daí os ensaios trocam apenas o arquivo ensaio_entradas.txt.
""".format(TOL_DLL=TOL_DLL, TOL_EMTDC=TOL_EMTDC)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Laboratório de reguladores — ANATEM → PSCAD (Fortran | DLL IEEE/CIGRÉ | EMTDC)')
        self.geometry('1460x900')
        self.fila = queue.Queue()
        self.ocupado = False
        self.S = Sessao(pasta=os.path.join(AQUI, 'saida'))
        self._monta()
        self._carrega_modelo()
        self.after(100, self._bombeia)

    # ================================================================ montagem
    def _monta(self):
        barra = ttk.Frame(self, padding=4)
        barra.pack(fill='x')
        for txt, cmd in (('1 ANATEM', self.on_anatem), ('2 Fortran', self.on_fortran), ('3 DLL', self.on_dll),
                         ('4 Projeto PSCAD', self.on_projeto), ('5 Testes na DLL', self.on_teste_dll),
                         ('6 Testes no EMTDC', self.on_teste_emtdc)):
            ttk.Button(barra, text=txt, command=cmd).pack(side='left', padx=2)
        ttk.Separator(barra, orient='vertical').pack(side='left', fill='y', padx=6)
        ttk.Button(barra, text='Executar etapas 1→5', command=self.on_tudo).pack(side='left', padx=2)
        ttk.Button(barra, text='Abrir projeto no PSCAD', command=self.on_abrir).pack(side='left', padx=2)
        ttk.Button(barra, text='Abrir pasta de saída', command=self.on_pasta).pack(side='left', padx=2)
        self.l_estado = ttk.Label(barra, text='pronto', foreground='#2a7a2a')
        self.l_estado.pack(side='right', padx=8)

        corpo = ttk.Panedwindow(self, orient='horizontal')
        corpo.pack(fill='both', expand=True)
        esq = ttk.Frame(corpo, padding=6)
        dir_ = ttk.Frame(corpo)
        corpo.add(esq, weight=0)
        corpo.add(dir_, weight=1)
        self._monta_esquerda(esq)
        self._monta_abas(dir_)

    def _monta_esquerda(self, esq):
        ttk.Label(esq, text='Controlador (base de dados)', font=('', 10, 'bold')).pack(anchor='w')
        self.v_modelo = tk.StringVar(value='ST1A_SIMPL')
        cb = ttk.Combobox(esq, textvariable=self.v_modelo, values=list(BASE), state='readonly', width=30)
        cb.pack(anchor='w', pady=2)
        cb.bind('<<ComboboxSelected>>', lambda e: self._carrega_modelo())
        self.l_desc = ttk.Label(esq, text='', wraplength=340, foreground='#444')
        self.l_desc.pack(anchor='w', pady=(0, 4))
        self.f_par = ttk.LabelFrame(esq, text='Parâmetros (DEFPAR)', padding=4)
        self.f_par.pack(fill='x')

        fe = ttk.LabelFrame(esq, text='Etapas geradas', padding=4)
        fe.pack(fill='x', pady=6)
        self.l_etapa = {}
        for i, (eid, tit) in enumerate(ETAPAS):
            lb = ttk.Label(fe, text=f'{ICONE["pendente"]} {tit}', cursor='hand2')
            lb.grid(row=i, column=0, sticky='w')
            lb.bind('<Button-1>', lambda e, k=i: self._vai_etapa(k))
            self.l_etapa[eid] = lb

        fo = ttk.LabelFrame(esq, text='Opções', padding=4)
        fo.pack(fill='x')
        self.v_pasta = tk.StringVar(value=self.S.pasta)
        ttk.Label(fo, text='Pasta de saída').grid(row=0, column=0, sticky='w')
        ttk.Entry(fo, textvariable=self.v_pasta, width=32).grid(row=1, column=0, sticky='we')
        ttk.Button(fo, text='...', width=3, command=self._esc_pasta).grid(row=1, column=1)
        self.v_dt = tk.StringVar(value='50e-6')
        ttk.Label(fo, text='Passo de cálculo / amostragem da DLL [s]').grid(row=2, column=0, sticky='w')
        ttk.Entry(fo, textvariable=self.v_dt, width=12).grid(row=3, column=0, sticky='w')
        self.v_mhi = tk.BooleanVar(value=False)
        self.v_comdll = tk.BooleanVar(value=True)
        ttk.Checkbutton(fo, text='Gerar o projeto pelo PSCAD (mhi.pscad)', variable=self.v_mhi).grid(row=4, column=0, columnspan=2, sticky='w')
        ttk.Checkbutton(fo, text='Incluir no projeto o componente que chama a DLL', variable=self.v_comdll).grid(row=5, column=0, columnspan=2, sticky='w')
        ttk.Label(fo, text='Compilador C (vazio = automático)').grid(row=6, column=0, sticky='w')
        self.v_cc = tk.StringVar(value='')
        ttk.Entry(fo, textvariable=self.v_cc, width=32).grid(row=7, column=0, sticky='we')
        ttk.Button(fo, text='...', width=3, command=lambda: self._esc_arq(self.v_cc)).grid(row=7, column=1)

        fx = ttk.LabelFrame(esq, text='Execução do EMTDC (etapa 6)', padding=4)
        fx.pack(fill='x', pady=6)
        self.v_modo = tk.StringVar(value='pscad')
        ttk.Radiobutton(fx, text='Via PSCAD em segundo plano (mhi.pscad)', value='pscad', variable=self.v_modo).grid(row=0, column=0, columnspan=2, sticky='w')
        ttk.Radiobutton(fx, text='Executável do EMTDC direto (sem PSCAD)', value='exe', variable=self.v_modo).grid(row=1, column=0, columnspan=2, sticky='w')
        self.v_exe, self.v_args = tk.StringVar(value=''), tk.StringVar(value='')
        ttk.Label(fx, text='Executável (.exe ou .bat)').grid(row=2, column=0, sticky='w')
        ttk.Entry(fx, textvariable=self.v_exe, width=32).grid(row=3, column=0, sticky='we')
        ttk.Button(fx, text='...', width=3, command=lambda: self._esc_arq(self.v_exe)).grid(row=3, column=1)
        ttk.Label(fx, text='Argumentos (copiados do PSCAD)').grid(row=4, column=0, sticky='w')
        ttk.Entry(fx, textvariable=self.v_args, width=32).grid(row=5, column=0, sticky='we')

    def _texto(self, pai):
        f = ttk.Frame(pai)
        t = tk.Text(f, font=('Consolas', 9), wrap='none', undo=False)
        sy, sx = ttk.Scrollbar(f, command=t.yview), ttk.Scrollbar(f, orient='horizontal', command=t.xview)
        t.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side='right', fill='y'); sx.pack(side='bottom', fill='x'); t.pack(fill='both', expand=True)
        return f, t

    def _monta_abas(self, pai):
        nb = ttk.Notebook(pai)
        nb.pack(fill='both', expand=True)
        self.nb = nb
        self.abas = {}

        # 0 visão geral
        f, self.t_ajuda = self._texto(nb)
        nb.add(f, text='Visão geral')
        self.abas['geral'] = f
        # 1 diagrama
        f = ttk.Frame(nb)
        nb.add(f, text='Diagrama de blocos')
        self.fig_d = Figure(figsize=(11, 4.6), dpi=100)
        self.ax_d = self.fig_d.add_subplot(111)
        self.cv_d = FigureCanvasTkAgg(self.fig_d, master=f)
        NavigationToolbar2Tk(self.cv_d, f).update()
        self.cv_d.get_tk_widget().pack(fill='both', expand=True)
        self.abas['diagrama'] = f
        # 2 ANATEM
        f = ttk.Frame(nb)
        nb.add(f, text='1. ANATEM (CDU)')
        self.l_anatem = ttk.Label(f, text='Etapa 1 ainda não executada (prévia do CDU abaixo).', foreground='#555')
        self.l_anatem.pack(anchor='w', padx=4, pady=2)
        ft, self.t_anatem = self._texto(f)
        ft.pack(fill='both', expand=True)
        self.abas['anatem'] = f
        # 3 Fortran
        f = ttk.Frame(nb)
        nb.add(f, text='2. Fortran (PSCAD)')
        lin = ttk.Frame(f); lin.pack(fill='x', padx=4, pady=2)
        ttk.Label(lin, text='Arquivo:').pack(side='left')
        self.v_farq = tk.StringVar(value='')
        self.cb_farq = ttk.Combobox(lin, textvariable=self.v_farq, state='readonly', width=40)
        self.cb_farq.pack(side='left', padx=4)
        self.cb_farq.bind('<<ComboboxSelected>>', lambda e: self._mostra_fortran())
        self.l_fortran = ttk.Label(lin, text='', foreground='#555')
        self.l_fortran.pack(side='left', padx=8)
        ft, self.t_fortran = self._texto(f)
        ft.pack(fill='both', expand=True)
        self.fortran = {}
        self.abas['fortran'] = f
        # 4 DLL
        f = ttk.Frame(nb)
        nb.add(f, text='3. DLL IEEE/CIGRÉ')
        self.l_dll = ttk.Label(f, text='Etapa 3 ainda não executada.', foreground='#555')
        self.l_dll.pack(anchor='w', padx=4, pady=2)
        self.tv_dll = ttk.Treeview(f, columns=('a', 'b', 'c', 'd'), show='headings', height=9)
        for c, h, w in (('a', 'Item', 160), ('b', 'Nome', 130), ('c', 'Valor / unidade', 220), ('d', 'Faixa / tipo', 260)):
            self.tv_dll.heading(c, text=h); self.tv_dll.column(c, width=w, anchor='w')
        self.tv_dll.pack(fill='x', padx=4)
        lin = ttk.Frame(f); lin.pack(fill='x', padx=4, pady=2)
        ttk.Label(lin, text='Arquivo:').pack(side='left')
        self.v_carq = tk.StringVar(value='')
        self.cb_carq = ttk.Combobox(lin, textvariable=self.v_carq, state='readonly', width=40)
        self.cb_carq.pack(side='left', padx=4)
        self.cb_carq.bind('<<ComboboxSelected>>', lambda e: self._mostra_c())
        ft, self.t_c = self._texto(f)
        ft.pack(fill='both', expand=True)
        self.c_arqs = {}
        self.abas['dll'] = f
        # 5 Projeto
        f = ttk.Frame(nb)
        nb.add(f, text='4. Projeto PSCAD')
        self.l_prj = ttk.Label(f, text='Etapa 4 ainda não executada.', foreground='#555')
        self.l_prj.pack(anchor='w', padx=4, pady=2)
        ft, self.t_prj = self._texto(f)
        ft.pack(fill='both', expand=True)
        self.abas['projeto'] = f
        # 6 Testes
        f = ttk.Frame(nb)
        nb.add(f, text='5. Testes')
        self._monta_testes(f)
        self.abas['testes'] = f
        # 7 Log
        f, self.t_log = self._texto(nb)
        nb.add(f, text='Log')
        self.abas['log'] = f

    def _monta_testes(self, f):
        topo = ttk.Frame(f); topo.pack(fill='x', padx=4, pady=2)
        self.tv_t = ttk.Treeview(topo, columns=('t', 'p', 'r', 'd', 'ef', 'ed'), show='headings', height=4,
                                 selectmode='browse')
        for c, h, w in (('t', 'Teste', 150), ('p', 'Parâmetros', 330), ('r', 'Resultado', 90),
                        ('d', 'DLL × ref.', 100), ('ef', 'EMTDC Fortran × ref.', 140), ('ed', 'EMTDC DLL × ref.', 130)):
            self.tv_t.heading(c, text=h); self.tv_t.column(c, width=w, anchor='w')
        self.tv_t.pack(side='left', fill='x', expand=True)
        self.tv_t.bind('<<TreeviewSelect>>', lambda e: self._sel_teste())
        bt = ttk.Frame(topo); bt.pack(side='left', padx=6)
        ttk.Button(bt, text='Rodar teste selecionado na DLL', command=lambda: self.on_teste_dll(True)).pack(fill='x', pady=1)
        ttk.Button(bt, text='Rodar teste selecionado no EMTDC', command=lambda: self.on_teste_emtdc(True)).pack(fill='x', pady=1)
        ttk.Button(bt, text='Rodar todos na DLL', command=self.on_teste_dll).pack(fill='x', pady=1)
        ttk.Button(bt, text='Rodar todos no EMTDC', command=self.on_teste_emtdc).pack(fill='x', pady=1)
        self.f_tpar = ttk.LabelFrame(f, text='Parâmetros do teste selecionado', padding=4)
        self.f_tpar.pack(fill='x', padx=4)
        self.l_tdesc = ttk.Label(f, text='', foreground='#444')
        self.l_tdesc.pack(anchor='w', padx=6)
        self.fig_t = Figure(figsize=(10, 5.6), dpi=100)
        self.ax_t = [self.fig_t.add_subplot(3, 1, k) for k in (1, 2, 3)]
        for a in self.ax_t[1:]:
            a.sharex(self.ax_t[0])
        self.cv_t = FigureCanvasTkAgg(self.fig_t, master=f)
        NavigationToolbar2Tk(self.cv_t, f).update()
        self.cv_t.get_tk_widget().pack(fill='both', expand=True)
        self.v_tpar = {}
        self.teste_sel = None

    # ================================================================ estado / utilidades
    def _carrega_modelo(self):
        self.S = Sessao(self.v_modelo.get(), self.v_pasta.get())
        M = self.S.M
        self.l_desc.config(text=f'{M.titulo}: {M.descricao}\n{M.nota}')
        for w in self.f_par.winfo_children():
            w.destroy()
        self.v_par = {}
        for r, p in enumerate(M.params):
            ttk.Label(self.f_par, text=p.nome, width=7).grid(row=r, column=0, sticky='w')
            v = tk.StringVar(value=repr(p.valor))
            ttk.Entry(self.f_par, textvariable=v, width=10).grid(row=r, column=1)
            ttk.Label(self.f_par, text=f'{p.unid}  {p.desc}', foreground='#555').grid(row=r, column=2, sticky='w')
            self.v_par[p.nome] = v
        self._set_text(self.t_ajuda, AJUDA)
        self._set_text(self.t_anatem, M.cdu_texto())
        self._desenha_diagrama()
        self._atualiza_testes()
        self._atualiza_etapas()
        self._plot_teste()

    def _set_text(self, t, texto):
        t.delete('1.0', 'end')
        t.insert('1.0', texto)

    def _desenha_diagrama(self):
        diagrama.desenhar(self.S.M, self.ax_d)
        self.fig_d.tight_layout()
        self.cv_d.draw_idle()

    def _vai_etapa(self, k):
        alvo = ['anatem', 'fortran', 'dll', 'projeto', 'testes', 'testes'][k]
        self.nb.select(self.abas[alvo])

    def _atualiza_etapas(self):
        for eid, e in self.S.etapas.items():
            cor = {'ok': '#2a7a2a', 'erro': '#b03030'}.get(e.status, '#666')
            extra = f'  [{e.quando}]' if e.quando else ''
            self.l_etapa[eid].config(text=f'{ICONE[e.status]} {e.titulo}{extra}', foreground=cor)

    def _esc_pasta(self):
        d = filedialog.askdirectory(initialdir=self.v_pasta.get())
        if d:
            self.v_pasta.set(d)

    def _esc_arq(self, var):
        f = filedialog.askopenfilename()
        if f:
            var.set(f)

    def log(self, msg):
        self.fila.put(('log', str(msg)))

    def _na_tela(self, f):
        self.fila.put(('call', f))

    def _bombeia(self):
        try:
            while True:
                tipo, dado = self.fila.get_nowait()
                if tipo == 'log':
                    self.t_log.insert('end', dado.rstrip() + '\n')
                    self.t_log.see('end')
                else:
                    dado()
        except queue.Empty:
            pass
        self.after(100, self._bombeia)

    def _sincroniza(self):
        self.S.aplicar_parametros({n: v.get() for n, v in self.v_par.items()})
        self.S.pasta = os.path.abspath(self.v_pasta.get())
        dt = float(self.v_dt.get().replace(',', '.'))
        if not (1e-7 <= dt <= 1e-2):
            raise ValueError('passo fora da faixa [1e-7, 1e-2] s')
        self.S.ts = dt

    def _rodar(self, titulo, func):
        if self.ocupado:
            messagebox.showinfo(titulo, 'Aguarde a etapa em andamento terminar.')
            return
        try:
            self._sincroniza()
        except Exception as e:
            messagebox.showerror('Dados de entrada', str(e))
            return
        self.ocupado = True
        self.l_estado.config(text=f'executando: {titulo}...', foreground='#b06000')
        self.log(f'==== {titulo}')

        def alvo():
            try:
                func()
                self.log(f'---- {titulo}: concluído')
            except Exception as e:
                self.log(traceback.format_exc())
                msg = str(e)
                self._na_tela(lambda: messagebox.showerror(titulo, msg))
            finally:
                def fim():
                    self.ocupado = False
                    self.l_estado.config(text='pronto', foreground='#2a7a2a')
                    self._atualiza_etapas()
                    self._atualiza_testes()
                    self._plot_teste()
                self._na_tela(fim)
        threading.Thread(target=alvo, daemon=True).start()

    # ================================================================ etapas
    def on_anatem(self):
        def f():
            txt = self.S.gerar_anatem(self.log)
            arq = self.S.etapas['anatem'].arquivos[0]
            self._na_tela(lambda: (self._set_text(self.t_anatem, txt), self._desenha_diagrama(),
                                   self.l_anatem.config(text=f'Gerado: {arq}   (formato de colunas do DCDU)'),
                                   self.nb.select(self.abas['anatem'])))
        self._rodar('Etapa 1 — Base ANATEM', f)

    def on_fortran(self):
        def f():
            arqs = self.S.gerar_fortran(self.log)
            self.fortran = arqs
            pasta = os.path.dirname(self.S.etapas['fortran'].arquivos[0])

            def tela():
                self.cb_farq.config(values=list(arqs))
                self.v_farq.set(list(arqs)[0])
                self._mostra_fortran()
                self.l_fortran.config(text=f'Pasta: {pasta}')
                self.nb.select(self.abas['fortran'])
            self._na_tela(tela)
        self._rodar('Etapa 2 — Código Fortran', f)

    def _mostra_fortran(self):
        n = self.v_farq.get()
        self._set_text(self.t_fortran, self.fortran.get(n, ''))

    def on_dll(self):
        def f():
            cc = self.v_cc.get().strip()
            comp = ('msvc' if cc.lower().endswith('.bat') else 'gcc', cc) if cc else None
            try:
                self.S.gerar_dll(comp, self.log)
            finally:
                self._na_tela(self._mostra_dll)
            self._na_tela(lambda: self.nb.select(self.abas['dll']))
        self._rodar('Etapa 3 — DLL IEEE/CIGRÉ', f)

    def _mostra_dll(self):
        pasta = os.path.dirname(self.S.dll)
        self.c_arqs = {'Log de compilação': self.S.log_compilacao}
        for n in (f'{self.S.M.nome}.c', 'IEEE_Cigre_DLLInterface.h', 'IEEE_Cigre_DLLInterface_types.h', 'cigre_pscad.c'):
            c = os.path.join(pasta, n)
            if os.path.exists(c):
                with open(c, encoding='utf-8') as fh:
                    self.c_arqs[n] = fh.read()
        self.cb_carq.config(values=list(self.c_arqs))
        self.v_carq.set(f'{self.S.M.nome}.c' if f'{self.S.M.nome}.c' in self.c_arqs else 'Log de compilação')
        self._mostra_c()
        for i in self.tv_dll.get_children():
            self.tv_dll.delete(i)
        info = self.S.info_dll
        e = self.S.etapas['dll']
        if not info:
            self.l_dll.config(text=f'DLL não gerada. {e.msg}')
            return
        self.l_dll.config(text=f'DLL: {self.S.dll}   —   dados lidos da própria DLL (Model_GetInfo)')
        tv = self.tv_dll
        tv.insert('', 'end', values=('Modelo', info['modelo'], f"versão {info['versao']}", f"interface IEEE/CIGRÉ {info['versao_interface']}"))
        tv.insert('', 'end', values=('Amostragem', 'FixedStepBaseSampleTime', f"{info['ts']:g} s", f"modo EMT/RMS = {info['modo']}"))
        tv.insert('', 'end', values=('Estados', 'int / float / double', '{} / {} / {}'.format(*info['estados']), ''))
        for n, u, t in info['entradas']:
            tv.insert('', 'end', values=('Entrada', n, u, f'tipo {t} (real64 = 9)'))
        for n, u, t in info['saidas']:
            tv.insert('', 'end', values=('Saída', n, u, f'tipo {t}'))
        for n, d, lo, hi, u, t in info['parametros']:
            tv.insert('', 'end', values=('Parâmetro', n, f'{d:g} {u}', f'[{lo:g}, {hi:g}]'))

    def _mostra_c(self):
        self._set_text(self.t_c, self.c_arqs.get(self.v_carq.get(), ''))

    def on_projeto(self):
        def f():
            txt = self.S.gerar_projeto(self.v_mhi.get(), self.v_comdll.get(), self.log)
            e = self.S.etapas['projeto']
            cab = f'Projeto: {self.S.pscx}\n{e.msg}\n\nArquivos:\n' + '\n'.join('  ' + a for a in e.arquivos) + '\n\n'
            self._na_tela(lambda: (self._set_text(self.t_prj, cab + txt),
                                   self.l_prj.config(text=f'Gerado: {self.S.pscx}'), self.nb.select(self.abas['projeto'])))
        self._rodar('Etapa 4 — Projeto PSCAD', f)

    def _ids(self, so_sel):
        if so_sel:
            if not self.teste_sel:
                raise RuntimeError('Selecione um teste na tabela.')
            return [self.teste_sel]
        return None

    def on_teste_dll(self, so_sel=False):
        def f():
            i = self.S.info_dll
            if not os.path.exists(self.S.dll) or (i and abs(i['ts'] - self.S.ts) > 1e-12):
                self.log('DLL inexistente ou com passo diferente: gerando a etapa 3 antes dos testes.')
                cc = self.v_cc.get().strip()
                self.S.gerar_dll(('msvc' if cc.lower().endswith('.bat') else 'gcc', cc) if cc else None, self.log)
                self._na_tela(self._mostra_dll)
            self.S.testar_dll(self._ids(so_sel), self.log)
            self._na_tela(lambda: self.nb.select(self.abas['testes']))
        self._rodar('Etapa 5 — Testes na DLL', f)

    def on_teste_emtdc(self, so_sel=False):
        def f():
            self.S.testar_emtdc(self._ids(so_sel), self.v_modo.get(), self.v_exe.get().strip(), self.v_args.get(), self.log)
            self._na_tela(lambda: self.nb.select(self.abas['testes']))
        self._rodar('Etapa 6 — Testes no EMTDC', f)

    def on_tudo(self):
        def f():
            txt = self.S.gerar_anatem(self.log)
            self._na_tela(lambda: (self._set_text(self.t_anatem, txt), self._desenha_diagrama(),
                                   self.l_anatem.config(text=f"Gerado: {self.S.etapas['anatem'].arquivos[0]}")))
            arqs = self.S.gerar_fortran(self.log)
            self.fortran = arqs
            self._na_tela(lambda: (self.cb_farq.config(values=list(arqs)), self.v_farq.set(list(arqs)[0]), self._mostra_fortran()))
            cc = self.v_cc.get().strip()
            self.S.gerar_dll(('msvc' if cc.lower().endswith('.bat') else 'gcc', cc) if cc else None, self.log)
            self._na_tela(self._mostra_dll)
            txt = self.S.gerar_projeto(self.v_mhi.get(), self.v_comdll.get(), self.log)
            self._na_tela(lambda: self._set_text(self.t_prj, f'Projeto: {self.S.pscx}\n\n' + txt))
            self.S.testar_dll(None, self.log)
            self._na_tela(lambda: self.nb.select(self.abas['testes']))
        self._rodar('Etapas 1→5', f)

    def on_abrir(self):
        if not os.path.exists(self.S.pscx):
            messagebox.showinfo('PSCAD', 'Gere o projeto primeiro (etapa 4).')
        elif hasattr(os, 'startfile'):
            os.startfile(self.S.pscx)
        else:
            messagebox.showinfo('PSCAD', self.S.pscx)

    def on_pasta(self):
        d = os.path.abspath(self.v_pasta.get())
        os.makedirs(d, exist_ok=True)
        if hasattr(os, 'startfile'):
            os.startfile(d)
        else:
            messagebox.showinfo('Pasta de saída', d)

    # ================================================================ testes: tabela, parâmetros e gráficos
    def _atualiza_testes(self):
        sel = self.teste_sel
        for i in self.tv_t.get_children():
            self.tv_t.delete(i)
        fmt = lambda r, k: (f"{r.erros[k]:.1e} {'✔' if r.aprovado[k] else '✖'}" if r and k in r.erros else '—')
        for T in self.S.testes:
            r = self.S.resultados.get(T.id)
            res = '—'
            if r and r.aprovado:
                res = 'APROVADO' if all(r.aprovado.values()) else 'REPROVADO'
            self.tv_t.insert('', 'end', iid=T.id, values=(T.titulo, T.resumo(), res, fmt(r, 'DLL (sem PSCAD)'),
                                                         fmt(r, 'EMTDC – Fortran'), fmt(r, 'EMTDC – DLL')))
        if sel is None and self.S.testes:
            sel = self.S.testes[0].id
        if sel:
            self.tv_t.selection_set(sel)
            self._sel_teste(sel)

    def _sel_teste(self, tid=None):
        if tid is None:
            s = self.tv_t.selection()
            if not s:
                return
            tid = s[0]
        if tid == self.teste_sel and self.v_tpar:
            self._plot_teste()
            return
        self.teste_sel = tid
        T = self.S.teste(tid)
        for w in self.f_tpar.winfo_children():
            w.destroy()
        self.v_tpar = {}
        for k, p in enumerate(T.params):
            ttk.Label(self.f_tpar, text=p.desc).grid(row=0, column=2 * k, sticky='e', padx=(8, 2))
            v = tk.StringVar(value=f'{p.valor:g}')
            ttk.Entry(self.f_tpar, textvariable=v, width=8).grid(row=0, column=2 * k + 1, sticky='w')
            self.v_tpar[p.nome] = v
        ttk.Button(self.f_tpar, text='Aplicar', command=self._aplica_tpar).grid(row=0, column=2 * len(T.params), padx=8)
        self.l_tdesc.config(text=T.descricao + '   (controlador isolado, em malha aberta: VT é imposto pelo ensaio)')
        self._plot_teste()

    def _aplica_tpar(self):
        T = self.S.teste(self.teste_sel)
        try:
            novos = {n: float(v.get().replace(',', '.')) for n, v in self.v_tpar.items()}
            antigo = {p.nome: p.valor for p in T.params}
            for p in T.params:
                p.valor = novos[p.nome]
            erros = T.construir(self.S.ts).validar()
            if novos['duracao'] <= 0 or erros:
                for p in T.params:
                    p.valor = antigo[p.nome]
                raise ValueError('; '.join(erros) or 'duração deve ser positiva')
        except Exception as e:
            messagebox.showerror('Parâmetros do teste', str(e))
            return
        self.S.resultados.pop(T.id, None)
        self.log(f'Parâmetros do teste "{T.titulo}" alterados: {T.resumo()} (resultados anteriores descartados)')
        self._atualiza_testes()

    def _plot_teste(self):
        for a in self.ax_t:
            a.clear()
        tid = self.teste_sel
        if not tid:
            self.cv_t.draw_idle()
            return
        T = self.S.teste(tid)
        E = T.construir(self.S.ts)
        r = self.S.resultados.get(tid)
        a0, a1, a2 = self.ax_t
        ts = [p[0] for p in E.pontos]
        a0.plot(ts, [p[1] for p in E.pontos], color='#555', lw=1.4, label='VT (entrada)')
        a0.plot(ts, [1.0 + p[2] for p in E.pontos], color='#b06000', lw=1.2, ls='--', label='1 + DVREF (entrada)')
        if r:
            for nome, (Tx, R) in r.curvas.items():
                kw = dict(color=CORES.get(nome), ls=ESTILOS.get(nome, '-'), lw=1.7 if 'Refer' in nome else 1.3)
                err = r.erros.get(nome)
                rot = nome + (f'  (erro {err:.1e})' if err is not None else '')
                a1.plot(Tx, R['EFD'], label=rot, **kw)
                a2.plot(Tx, R['VM'], label=nome, **kw)
            Tr, Rr = r.curvas.get('Referência Python', (None, None))
            if Tr:   # tetos só aparecem se a resposta chega perto deles (para não achatar a escala)
                p = self.S.par
                lo, hi = min(Rr['EFD']), max(Rr['EFD'])
                folga = 0.15 * max(hi - lo, 0.1)
                for nomep, rot in (('VRMAX', 'teto VT·VRMAX'), ('VRMIN', 'piso VT·VRMIN')):
                    lim = [p[nomep] * v for v in Rr['VT']]
                    if lo - folga <= max(lim) and min(lim) <= hi + folga:
                        a1.plot(Tr, lim, color='#b03030', lw=0.9, ls=':', label=rot)
        else:
            a1.text(0.5, 0.5, 'Sem resultados — rode o teste na DLL ou no EMTDC', transform=a1.transAxes,
                    ha='center', va='center', color='#777')
        a0.set_xlim(0.0, E.duracao)
        a0.set_ylabel('entradas [pu]'); a1.set_ylabel('EFD [pu]'); a2.set_ylabel('VM [pu]'); a2.set_xlabel('tempo [s]')
        a0.set_title(f'{T.titulo} — {T.resumo()}', fontsize=10)
        for a in self.ax_t:
            a.grid(alpha=0.3)
            if a.lines:
                a.legend(fontsize=7, loc='best', framealpha=0.85)
        self.fig_t.tight_layout()
        self.cv_t.draw_idle()


if __name__ == '__main__':
    App().mainloop()
