"""Geração da DLL no formato IEEE/CIGRÉ (CIGRÉ TB 958, método v1.1) e do invólucro para o PSCAD.

Arquivos gerados:
  IEEE_Cigre_DLLInterface_types.h, IEEE_Cigre_DLLInterface.h  — cabeçalhos da interface
  <MODELO>.c        — o controlador (DLL): Model_GetInfo, Model_CheckParameters,
                      Model_Initialize, Model_Outputs, Model_Terminate, Model_PrintInfo,
                      Model_FirstCall, Model_Iterate
  cigre_pscad.c     — invólucro chamado pelo componente Fortran do PSCAD: carrega a DLL
                      em tempo de execução (LoadLibrary), cria uma instância por componente
                      e chama Model_Initialize / Model_Outputs no passo de amostragem da DLL.

Todo o estado do controlador fica nos vetores de estado da instância (DoubleStates), como
exige o método — portanto a DLL suporta várias instâncias simultâneas.
OBS.: os cabeçalhos seguem a estrutura publicada no TB 958 (v1.1). Se você tiver os
cabeçalhos oficiais do TB 958 (Apêndice D), use-os no lugar destes."""
from __future__ import annotations
import re
from datetime import date
from .modelos import Modelo

TYPES_H = r"""/* IEEE_Cigre_DLLInterface_types.h — tipos básicos da interface IEEE/CIGRE (TB 958) */
#ifndef IEEE_CIGRE_DLLINTERFACE_TYPES_H
#define IEEE_CIGRE_DLLINTERFACE_TYPES_H
#include <stdint.h>
typedef char      char_T;
typedef int8_t    int8_T;
typedef uint8_t   uint8_T;
typedef int16_t   int16_T;
typedef uint16_t  uint16_T;
typedef int32_t   int32_T;
typedef uint32_t  uint32_T;
typedef float     real32_T;
typedef double    real64_T;
#endif
"""

INTERFACE_H = r"""/* IEEE_Cigre_DLLInterface.h — interface IEEE/CIGRE DLL (CIGRE TB 958, método v1.1) */
#ifndef IEEE_CIGRE_DLLINTERFACE_H
#define IEEE_CIGRE_DLLINTERFACE_H
#include "IEEE_Cigre_DLLInterface_types.h"

#if defined(_WIN32) || defined(_WIN64)
  #define MODEL_CALL __cdecl
  #define MODEL_API  __declspec(dllexport)
#else
  #define MODEL_CALL
  #define MODEL_API  __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    IEEE_Cigre_DLLInterface_DataType_char_T     = 1,
    IEEE_Cigre_DLLInterface_DataType_int8_T     = 2,
    IEEE_Cigre_DLLInterface_DataType_uint8_T    = 3,
    IEEE_Cigre_DLLInterface_DataType_int16_T    = 4,
    IEEE_Cigre_DLLInterface_DataType_uint16_T   = 5,
    IEEE_Cigre_DLLInterface_DataType_int32_T    = 6,
    IEEE_Cigre_DLLInterface_DataType_uint32_T   = 7,
    IEEE_Cigre_DLLInterface_DataType_real32_T   = 8,
    IEEE_Cigre_DLLInterface_DataType_real64_T   = 9,
    IEEE_Cigre_DLLInterface_DataType_c_string_T = 10
} IEEE_Cigre_DLLInterface_DataType;

typedef struct {
    const char_T* const Name;
    const char_T* const Description;
    const char_T* const Unit;
    const IEEE_Cigre_DLLInterface_DataType DataType;
    const int32_T Width;
} IEEE_Cigre_DLLInterface_Signal;

union DefaultValueU {
    const char_T   Char_Val;
    const char_T * const Char_Ptr;
    const int8_T   Int8_Val;
    const uint8_T  Uint8_Val;
    const int16_T  Int16_Val;
    const uint16_T Uint16_Val;
    const int32_T  Int32_Val;
    const uint32_T Uint32_Val;
    const real32_T Real32_Val;
    const real64_T Real64_Val;
};

union MinMaxValueU {
    const char_T   Char_Val;
    const int8_T   Int8_Val;
    const uint8_T  Uint8_Val;
    const int16_T  Int16_Val;
    const uint16_T Uint16_Val;
    const int32_T  Int32_Val;
    const uint32_T Uint32_Val;
    const real32_T Real32_Val;
    const real64_T Real64_Val;
};

typedef struct {
    const char_T* const Name;
    const char_T* const GroupName;
    const char_T* const Description;
    const char_T* const Unit;
    const IEEE_Cigre_DLLInterface_DataType DataType;
    const int32_T FixedValue;
    const union DefaultValueU DefaultValue;
    const union MinMaxValueU  MinValue;
    const union MinMaxValueU  MaxValue;
} IEEE_Cigre_DLLInterface_Parameter;

typedef struct {
    const uint8_T  DLLInterfaceVersion[4];
    const char_T*  ModelName;
    const char_T*  ModelVersion;
    const char_T*  ModelDescription;
    const char_T*  GeneralInformation;
    const char_T*  ModelCreated;
    const char_T*  ModelCreator;
    const char_T*  ModelLastModifiedDate;
    const char_T*  ModelLastModifiedBy;
    const char_T*  ModelModifiedComment;
    const char_T*  ModelModifiedHistory;
    const real64_T FixedStepBaseSampleTime;
    const uint8_T  EMT_RMS_Mode;          /* EMT = 1, RMS = 2, EMT e RMS = 3 */
    const int32_T  NumInputPorts;
    const IEEE_Cigre_DLLInterface_Signal* const InputPortsInfo;
    const int32_T  NumOutputPorts;
    const IEEE_Cigre_DLLInterface_Signal* const OutputPortsInfo;
    const int32_T  NumParameters;
    const IEEE_Cigre_DLLInterface_Parameter* const ParametersInfo;
    const int32_T  NumIntStates;
    const int32_T  NumFloatStates;
    const int32_T  NumDoubleStates;
} IEEE_Cigre_DLLInterface_Model_Info;

typedef struct {
    void*          ExternalInputs;
    void*          ExternalOutputs;
    void*          Parameters;
    real64_T       Time;
    const uint8_T  SimTool_EMT_RMS_Mode;
    const char_T*  LastErrorMessage;
    const char_T*  LastGeneralMessage;
    int32_T*       IntStates;
    real32_T*      FloatStates;
    real64_T*      DoubleStates;
} IEEE_Cigre_DLLInterface_Instance;

enum IEEE_Cigre_DLLInterface_Return_Codes {
    IEEE_Cigre_DLLInterface_Return_OK      = 0,
    IEEE_Cigre_DLLInterface_Return_Message = 1,
    IEEE_Cigre_DLLInterface_Return_Error   = 2
};

MODEL_API const IEEE_Cigre_DLLInterface_Model_Info* MODEL_CALL Model_GetInfo(void);
MODEL_API int32_T MODEL_CALL Model_CheckParameters(IEEE_Cigre_DLLInterface_Instance* instance);
MODEL_API int32_T MODEL_CALL Model_Initialize(IEEE_Cigre_DLLInterface_Instance* instance);
MODEL_API int32_T MODEL_CALL Model_Outputs(IEEE_Cigre_DLLInterface_Instance* instance);
MODEL_API int32_T MODEL_CALL Model_Terminate(IEEE_Cigre_DLLInterface_Instance* instance);
MODEL_API int32_T MODEL_CALL Model_PrintInfo(void);
MODEL_API int32_T MODEL_CALL Model_FirstCall(IEEE_Cigre_DLLInterface_Instance* instance);
MODEL_API int32_T MODEL_CALL Model_Iterate(IEEE_Cigre_DLLInterface_Instance* instance);

#ifdef __cplusplus
}
#endif
#endif
"""


def _cexpr(expr, M: Modelo, sv):
    pn = {p.nome for p in M.params}

    def rep(m):
        t = m.group(0)
        if t in pn:
            return f'p->{t}'
        return sv.get(t, t)
    return re.sub(r'[A-Za-z_][A-Za-z0-9_]*', rep, expr)


def _cq(x, M, sv):
    return _cexpr(x, M, sv) if isinstance(x, str) else repr(float(x))


def _s(t):
    return t.replace('\\', '\\\\').replace('"', '\\"')


def modelo_c(M: Modelo, ts: float) -> str:
    est = M.mapa_estados()
    sv = {s.nome: f'in->{s.nome}' for s in M.entradas}
    for s in M.sinais_internos():
        sv[s] = f'{s}'
    L = [f'/* {M.nome}.c — {M.titulo}', f' * DLL no formato IEEE/CIGRE (TB 958 v1.1), gerada a partir da base de controladores.',
         f' * Passo de amostragem fixo: {ts:g} s. Integração trapezoidal (Tustin). */',
         '#include <math.h>', '#include <stdio.h>', '#include "IEEE_Cigre_DLLInterface.h"', '',
         '#ifndef MAX', '#define MAX(a,b) ((a)>(b)?(a):(b))', '#define MIN(a,b) ((a)<(b)?(a):(b))', '#endif', '',
         'typedef struct {'] + [f'    real64_T {s.nome};   /* {s.desc} [{s.unid}] */' for s in M.entradas] + \
        ['} MyModelInputs;', '', 'typedef struct {'] + [f'    real64_T {s.nome};   /* {s.desc} [{s.unid}] */' for s in M.saidas] + \
        ['} MyModelOutputs;', '', 'typedef struct {'] + [f'    real64_T {p.nome};   /* {p.desc} [{p.unid}] */' for p in M.params] + \
        ['} MyModelParameters;', '']
    sig = lambda s: f'    {{ "{s.nome}", "{_s(s.desc)}", "{s.unid}", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 }}'
    L += ['static const IEEE_Cigre_DLLInterface_Signal InputSignals[] = {', ',\n'.join(sig(s) for s in M.entradas), '};', '',
          'static const IEEE_Cigre_DLLInterface_Signal OutputSignals[] = {', ',\n'.join(sig(s) for s in M.saidas), '};', '',
          'static const IEEE_Cigre_DLLInterface_Parameter Parameters[] = {']
    L.append(',\n'.join(
        f'    {{ "{p.nome}", "{M.nome}", "{_s(p.desc)}", "{p.unid}", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,\n'
        f'      {{ .Real64_Val = {p.valor!r} }}, {{ .Real64_Val = {p.vmin!r} }}, {{ .Real64_Val = {p.vmax!r} }} }}'
        for p in M.params))
    hoje = date.today().isoformat()
    L += ['};', '', 'static const IEEE_Cigre_DLLInterface_Model_Info ModelInfo = {',
          '    { 1, 1, 0, 0 },', f'    "{M.nome}", "1.0", "{_s(M.titulo)}",',
          f'    "{_s(M.descricao)}",', f'    "{hoje}", "lab_avr", "{hoje}", "lab_avr", "gerado automaticamente", "",',
          f'    {ts!r}, 1,',
          f'    {len(M.entradas)}, InputSignals,', f'    {len(M.saidas)}, OutputSignals,', f'    {len(M.params)}, Parameters,',
          f'    0, 0, {M.n_estados()}', '};', '',
          'MODEL_API const IEEE_Cigre_DLLInterface_Model_Info* MODEL_CALL Model_GetInfo(void) { return &ModelInfo; }', '',
          'MODEL_API int32_T MODEL_CALL Model_PrintInfo(void) {',
          f'    printf("{M.nome}: {_s(M.titulo)} (DLL IEEE/CIGRE v1.1, Ts = {ts:g} s)\\n");',
          '    return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          'MODEL_API int32_T MODEL_CALL Model_FirstCall(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          'MODEL_API int32_T MODEL_CALL Model_CheckParameters(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    const MyModelParameters* p = (const MyModelParameters*)instance->Parameters;',
          '    static char msg[256];']
    for p in M.params:
        L.append(f'    if (p->{p.nome} < {p.vmin!r} || p->{p.nome} > {p.vmax!r}) {{ '
                 f'snprintf(msg, sizeof msg, "Parametro {p.nome} fora da faixa [{p.vmin:g}, {p.vmax:g}]"); '
                 f'instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }}')
    L += ['    return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          '/* Cálculo de um passo. inicio = 1: regime permanente (inicialização). */',
          'static void calcula(IEEE_Cigre_DLLInterface_Instance* instance, int inicio) {',
          '    const MyModelInputs* in = (const MyModelInputs*)instance->ExternalInputs;',
          '    MyModelOutputs* out = (MyModelOutputs*)instance->ExternalOutputs;',
          '    const MyModelParameters* p = (const MyModelParameters*)instance->Parameters;',
          '    real64_T* S = instance->DoubleStates;',
          f'    const real64_T DT = {ts!r};',
          '    real64_T x, y, b0, b1, a0, a1, k, g, lo, hi;',
          '    real64_T ' + ', '.join(M.sinais_internos()) + ';',
          '    (void)k; (void)g; (void)lo; (void)hi;']
    for nome, expr in M.entrad:
        L.append(f'    if (inicio) S[{est[nome]}] = {_cexpr(expr, M, sv)};   /* ENTRAD {nome}: regime */')
        L.append(f'    {nome} = S[{est[nome]}];')
    for b in M.blocos:
        L.append(f'    /* {b.nb} {b.tipo}: {b.coment} */')
        e0 = b.entradas[0]
        if b.tipo == 'SOMA':
            terms = ' '.join(('- ' if e.startswith('-') else '+ ') + sv[e.lstrip('-')] for e in b.entradas)
            L.append(f'    {sv[b.saida]} = {terms.lstrip("+ ")};')
        elif b.tipo == 'GANHO':
            L.append(f'    {sv[b.saida]} = {_cq(b.p[0], M, sv)} * {sv[e0]};')
        elif b.tipo == 'LIMITA':
            L.append(f'    {sv[b.saida]} = MAX({_cq(b.vmin, M, sv)}, MIN({_cq(b.vmax, M, sv)}, {sv[e0]}));')
        elif b.tipo == 'LEDLAG':
            i = est[b.nb]
            b0, b1, a0, a1 = (_cq(x, M, sv) for x in b.p)
            L += [f'    x = {sv[e0]}; b0 = {b0}; b1 = {b1}; a0 = {a0}; a1 = {a1};',
                  '    if (inicio || fabs(a1) < 1e-12) y = b0 / a0 * x;',
                  f'    else {{ k = 2.0 / DT; y = ((b0 + b1*k)*x + (b0 - b1*k)*S[{i}] - (a0 - a1*k)*S[{i + 1}]) / (a0 + a1*k); }}']
            if b.vmin or b.vmax:
                L += ['    g = (fabs(a1) >= 1e-12) ? b1 / a1 : 0.0;',
                      f'    lo = {_cq(b.vmin, M, sv)}; hi = {_cq(b.vmax, M, sv)};',
                      '    y = MAX(lo, MIN(hi, y - g*x)) + g*x;']
            L += [f'    S[{i}] = x; S[{i + 1}] = y;', f'    {sv[b.saida]} = y;']
    for s in M.saidas:
        L.append(f'    out->{s.nome} = {sv[s.nome]};')
    L += ['}', '',
          'MODEL_API int32_T MODEL_CALL Model_Initialize(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    calcula(instance, 1);', '    return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          'MODEL_API int32_T MODEL_CALL Model_Outputs(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    calcula(instance, 0);', '    return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          'MODEL_API int32_T MODEL_CALL Model_Iterate(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;', '}', '',
          'MODEL_API int32_T MODEL_CALL Model_Terminate(IEEE_Cigre_DLLInterface_Instance* instance) {',
          '    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;', '}', '']
    return '\n'.join(L)


def wrapper_pscad(M: Modelo, dll_path: str) -> str:
    """Invólucro C chamado pelo Fortran do PSCAD (adicionar ao projeto como arquivo-fonte)."""
    dll = dll_path.replace('\\', '\\\\')
    return r'''/* cigre_pscad.c — ponte entre o componente Fortran do PSCAD e uma DLL IEEE/CIGRE.
 * Chamada no Fortran:
 *   CALL CIGSTP(H, FIRST, KR, TIME, DELT, IN, OUT, PAR, NI, NO, NP)
 *   H     inteiro guardado em STORI (identificador da instância; 0 na 1a chamada)
 *   FIRST 1 em t = 0
 *   KR    KIND dos REAL do EMTDC (4 ou 8) — os vetores são convertidos para double
 * A DLL é carregada em tempo de execução: caminho em LAB_DLL_PATH (variável de ambiente)
 * ou o caminho gravado na geração, ou "<MODELO>.dll" na pasta de execução.
 * A DLL é chamada no seu passo de amostragem (FixedStepBaseSampleTime); entre amostras
 * as saídas são mantidas. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
typedef HMODULE LIBH;
#define LOADLIB(p) LoadLibraryA(p)
#define GETSYM(h, n) ((void*)GetProcAddress(h, n))
#else
#include <dlfcn.h>
typedef void* LIBH;
#define LOADLIB(p) dlopen(p, RTLD_NOW)
#define GETSYM(h, n) dlsym(h, n)
#endif
/*__CABECALHOS__*/

#define DLL_GERADA "''' + dll + r'''"
#define DLL_NOME   "''' + M.nome + r'''.dll"
#define NMAXINST 64

typedef const IEEE_Cigre_DLLInterface_Model_Info* (MODEL_CALL *f_info)(void);
typedef int32_T (MODEL_CALL *f_inst)(IEEE_Cigre_DLLInterface_Instance*);

static LIBH lib = 0;
static f_info pGetInfo; static f_inst pCheck, pInit, pOut, pFirst;
static const IEEE_Cigre_DLLInterface_Model_Info* info = 0;

typedef struct {
    IEEE_Cigre_DLLInterface_Instance inst;
    double *in, *out, *par, *dstate; float* fstate; int32_T* istate;
    long long ncall;
} Slot;
static Slot slots[NMAXINST + 1];
static int nslots = 0;

static void carrega(void) {
    const char* env;
    if (lib) return;
    env = getenv("LAB_DLL_PATH");
    if (env && *env) lib = LOADLIB(env);
    if (!lib) lib = LOADLIB(DLL_GERADA);
    if (!lib) lib = LOADLIB(DLL_NOME);
    if (!lib) { fprintf(stderr, "cigre_pscad: nao foi possivel carregar a DLL %s\n", DLL_GERADA); exit(1); }
    pGetInfo = (f_info)GETSYM(lib, "Model_GetInfo");
    pCheck = (f_inst)GETSYM(lib, "Model_CheckParameters");
    pInit = (f_inst)GETSYM(lib, "Model_Initialize");
    pOut = (f_inst)GETSYM(lib, "Model_Outputs");
    pFirst = (f_inst)GETSYM(lib, "Model_FirstCall");
    if (!pGetInfo || !pInit || !pOut) { fprintf(stderr, "cigre_pscad: DLL sem as funcoes IEEE/CIGRE\n"); exit(1); }
    info = pGetInfo();
}

static double rd(const void* v, int kr, int i) { return kr == 8 ? ((const double*)v)[i] : ((const float*)v)[i]; }
static void wr(void* v, int kr, int i, double x) { if (kr == 8) ((double*)v)[i] = x; else ((float*)v)[i] = (float)x; }

static void cigstp(int* h, int* first, int* kr, void* time, void* delt, void* in, void* out, void* par,
                   int* ni, int* no, int* np) {
    Slot* s; int i; double t = rd(time, *kr, 0), dt = rd(delt, *kr, 0), ts;
    carrega();
    if (*h <= 0 || *h > nslots) {
        IEEE_Cigre_DLLInterface_Instance zero = {0};
        if (nslots >= NMAXINST) { fprintf(stderr, "cigre_pscad: instancias demais\n"); exit(1); }
        *h = ++nslots; s = &slots[*h];
        memcpy(&s->inst, &zero, sizeof zero);
        s->in = (double*)calloc(*ni + 1, sizeof(double));
        s->out = (double*)calloc(*no + 1, sizeof(double));
        s->par = (double*)calloc(*np + 1, sizeof(double));
        s->dstate = (double*)calloc(info->NumDoubleStates + 1, sizeof(double));
        s->fstate = (float*)calloc(info->NumFloatStates + 1, sizeof(float));
        s->istate = (int32_T*)calloc(info->NumIntStates + 1, sizeof(int32_T));
        s->inst.ExternalInputs = s->in; s->inst.ExternalOutputs = s->out; s->inst.Parameters = s->par;
        s->inst.DoubleStates = s->dstate; s->inst.FloatStates = s->fstate; s->inst.IntStates = s->istate;
    }
    s = &slots[*h];
    for (i = 0; i < *ni; i++) s->in[i] = rd(in, *kr, i);
    for (i = 0; i < *np; i++) s->par[i] = rd(par, *kr, i);
    s->inst.Time = t;
    ts = info->FixedStepBaseSampleTime > 0 ? info->FixedStepBaseSampleTime : dt;
    if (*first) {
        if (pFirst) pFirst(&s->inst);
        if (pCheck && pCheck(&s->inst) == IEEE_Cigre_DLLInterface_Return_Error) {
            fprintf(stderr, "cigre_pscad: %s\n", s->inst.LastErrorMessage ? s->inst.LastErrorMessage : "erro de parametro");
            exit(1);
        }
        pInit(&s->inst);
        s->ncall = 0;
    } else if (t + 0.5 * dt >= (double)(s->ncall + 1) * ts) {
        s->ncall++;
        pOut(&s->inst);
    }
    for (i = 0; i < *no; i++) wr(out, *kr, i, s->out[i]);
}

/* nomes exportados para os compiladores Fortran usados pelo PSCAD */
void cigstp_(int* h, int* f, int* kr, void* t, void* d, void* i, void* o, void* p, int* a, int* b, int* c) { cigstp(h, f, kr, t, d, i, o, p, a, b, c); }
void CIGSTP(int* h, int* f, int* kr, void* t, void* d, void* i, void* o, void* p, int* a, int* b, int* c) { cigstp(h, f, kr, t, d, i, o, p, a, b, c); }
void cigstp__(int* h, int* f, int* kr, void* t, void* d, void* i, void* o, void* p, int* a, int* b, int* c) { cigstp(h, f, kr, t, d, i, o, p, a, b, c); }
'''


def wrapper_autocontido(M: Modelo, dll_path: str) -> str:
    """Invólucro com os cabeçalhos embutidos (o PSCAD compila o .c na pasta temporária)."""
    cab = TYPES_H + INTERFACE_H.replace('#include "IEEE_Cigre_DLLInterface_types.h"', '')
    cab = cab.replace('#define MODEL_API  __declspec(dllexport)', '#define MODEL_API')
    return wrapper_pscad(M, dll_path).replace('/*__CABECALHOS__*/', cab)


def escrever_fontes(M: Modelo, pasta: str, ts: float, dll_path: str):
    import os
    os.makedirs(pasta, exist_ok=True)
    arqs = {'IEEE_Cigre_DLLInterface_types.h': TYPES_H, 'IEEE_Cigre_DLLInterface.h': INTERFACE_H,
            f'{M.nome}.c': modelo_c(M, ts), 'cigre_pscad.c': wrapper_autocontido(M, dll_path)}
    for n, t in arqs.items():
        with open(os.path.join(pasta, n), 'w', encoding='utf-8') as f:
            f.write(t)
    return [os.path.join(pasta, n) for n in arqs]
