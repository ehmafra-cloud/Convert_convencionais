"""Localiza um compilador C de 64 bits e gera a DLL (Windows) ou .so (Linux).

compilar(src, saida, compilador=None, log=print) -> caminho da DLL
  compilador: None (busca automática) | ('gcc', caminho_gcc) | ('msvc', caminho_vcvars64.bat)
Em caso de falha, a mensagem de erro traz a saída completa do compilador.
"""
from __future__ import annotations
import glob
import os
import shutil
import subprocess
import sys

WIN = sys.platform.startswith('win')


def _env_gcc(gcc):
    """Coloca a pasta do gcc no início do PATH: cc1.exe precisa de libgmp-10.dll, libmpfr, libmpc etc."""
    env = os.environ.copy()
    env['PATH'] = os.path.dirname(os.path.abspath(gcc)) + os.pathsep + env.get('PATH', '')
    return env


def _rodar(cmd, env=None, cwd=None, shell=False):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd, shell=shell,
                       encoding='utf-8', errors='replace', timeout=300)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def alvo_gcc(gcc):
    """Retorna o 'target' do gcc (ex.: x86_64-w64-mingw32) ou '' se ele não roda."""
    try:
        rc, out = _rodar([gcc, '-dumpmachine'], env=_env_gcc(gcc))
        return out.strip().splitlines()[0] if rc == 0 and out.strip() else ''
    except Exception:
        return ''


def _gcc_64(gcc):
    return alvo_gcc(gcc).startswith(('x86_64', 'amd64', 'aarch64'))


def _vcvars():
    vswhere = os.path.expandvars(r'%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe')
    if os.path.exists(vswhere):
        try:
            rc, out = _rodar([vswhere, '-latest', '-products', '*', '-requires',
                              'Microsoft.VisualStudio.Component.VC.Tools.x86.x64', '-property', 'installationPath'])
            for linha in out.splitlines():
                bat = os.path.join(linha.strip(), r'VC\Auxiliary\Build\vcvars64.bat')
                if os.path.exists(bat):
                    return bat
        except Exception:
            pass
    return None


def candidatos(aceitar_32=False):
    """Lista de ('gcc'|'msvc', caminho) que efetivamente executam; 64 bits primeiro.
    Inclui os compiladores instalados pelo PSCAD (pasta GFortran)."""
    achados, de32, vistos = [], [], set()

    def add_gcc(c):
        if c and os.path.exists(c):
            k = os.path.normcase(os.path.abspath(c))
            if k not in vistos:
                vistos.add(k)
                alvo = alvo_gcc(c)
                if alvo.startswith(('x86_64', 'amd64', 'aarch64')):
                    achados.append(('gcc', c))
                elif alvo:
                    de32.append(('gcc', c))

    add_gcc(shutil.which('gcc'))
    if WIN:
        padroes = [r'C:\Program Files (x86)\GFortran\*\bin\gcc.exe', r'C:\Program Files (x86)\GFortran\*\*\bin\gcc.exe',
                   r'C:\Program Files\GFortran\*\bin\gcc.exe', r'C:\Program Files\GFortran\*\*\bin\gcc.exe',
                   r'C:\Program Files*\PSCAD*\*\bin\gcc.exe', r'C:\Program Files*\MinGW*\bin\gcc.exe',
                   r'C:\mingw64\bin\gcc.exe', r'C:\msys64\ucrt64\bin\gcc.exe', r'C:\msys64\mingw64\bin\gcc.exe',
                   r'C:\winlibs*\mingw64\bin\gcc.exe', r'C:\TDM-GCC-64\bin\gcc.exe',
                   r'C:\ProgramData\mingw64\mingw64\bin\gcc.exe', r'C:\Program Files\mingw-w64\*\mingw64\bin\gcc.exe',
                   os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\WinGet\Packages\*\mingw64\bin\gcc.exe')]
        for pd in padroes:
            for c in glob.glob(pd):
                add_gcc(c)
        bat = _vcvars()
        if bat:
            achados.append(('msvc', bat))
    return achados + (de32 if aceitar_32 else [])


def compilar(src, saida, compilador=None, log=print):
    src, saida = os.path.abspath(src), os.path.abspath(saida)
    pasta = os.path.dirname(src)
    if compilador is None:
        lista = candidatos(aceitar_32=True)
        if not lista:
            raise RuntimeError('Nenhum compilador C encontrado (nem o do PSCAD). Informe em Opções o gcc.exe da pasta '
                               'GFortran do PSCAD (ex.: C:\\Program Files (x86)\\GFortran\\...\\bin\\gcc.exe) '
                               'ou o vcvars64.bat do Visual Studio.')
        compilador = lista[0]
    tipo, cam = compilador
    if os.path.exists(saida):
        try:
            os.remove(saida)
        except OSError as e:
            raise RuntimeError(f'Não foi possível sobrescrever {saida} (DLL em uso por outro programa?): {e}')

    if tipo == 'gcc':
        alvo = alvo_gcc(cam)
        if not alvo:
            raise RuntimeError(f'O gcc "{cam}" não executa (verifique se a instalação está completa).')
        bits = 64 if alvo.startswith(('x86_64', 'amd64', 'aarch64')) else 32
        log(f'compilador: gcc — {cam} ({alvo}, {bits} bits)')
        py = 64 if sys.maxsize > 2 ** 32 else 32
        if bits != py:
            log(f'ATENÇÃO: DLL de {bits} bits. Serve para o EMTDC de {bits} bits, mas não pode ser carregada por este '
                f'Python de {py} bits: os "Testes na DLL" exigem um Python de {bits} bits.')
        cmd = [cam, '-O2', '-std=gnu99', '-shared', '-I', pasta, '-o', saida, src]
        if WIN:
            cmd += ['-static-libgcc', '-Wl,--enable-stdcall-fixup']
        else:
            cmd[1:1] = ['-fPIC']
            cmd += ['-ldl']
        rc, out = _rodar(cmd, env=_env_gcc(cam), cwd=pasta)
        texto = ' '.join(f'"{c}"' if ' ' in c else c for c in cmd)
    elif tipo == 'msvc':
        log(f'compilador: MSVC — {cam}')
        texto = f'call "{cam}" >nul && cl /nologo /O2 /LD /I "{pasta}" "{src}" /Fe:"{saida}" /Fo:"{pasta}\\\\"'
        rc, out = _rodar(texto, cwd=pasta, shell=True)
    else:
        raise ValueError(f'compilador desconhecido: {tipo}')

    log('comando: ' + texto)
    if out.strip():
        log(out.rstrip())
    if rc != 0 or not os.path.exists(saida):
        raise RuntimeError(f'falha na compilação (código {rc}).\n\nComando:\n{texto}\n\nSaída do compilador:\n'
                           + (out.strip() or '(vazia)'))
    log(f'DLL gerada: {saida}')
    return saida
