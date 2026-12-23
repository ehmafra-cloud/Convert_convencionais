"""Hospedeiro IEEE/CIGRÉ em Python (ctypes): carrega a DLL e a executa SEM PSCAD.

Segue a mesma sequência que um simulador (PSCAD/EMTP) usa: Model_GetInfo → leitura das
portas e parâmetros → alocação dos vetores de estado → Model_FirstCall →
Model_CheckParameters → Model_Initialize (t = 0) → Model_Outputs a cada passo de amostragem."""
from __future__ import annotations
import ctypes as C
import os
import sys

DT_REAL64 = 9


class Signal(C.Structure):
    _fields_ = [('Name', C.c_char_p), ('Description', C.c_char_p), ('Unit', C.c_char_p),
                ('DataType', C.c_int), ('Width', C.c_int32)]


class DefaultValueU(C.Union):
    _fields_ = [('Char_Val', C.c_char), ('Char_Ptr', C.c_char_p), ('Int8_Val', C.c_int8), ('Uint8_Val', C.c_uint8),
                ('Int16_Val', C.c_int16), ('Uint16_Val', C.c_uint16), ('Int32_Val', C.c_int32),
                ('Uint32_Val', C.c_uint32), ('Real32_Val', C.c_float), ('Real64_Val', C.c_double)]


class MinMaxValueU(C.Union):
    _fields_ = [('Char_Val', C.c_char), ('Int8_Val', C.c_int8), ('Uint8_Val', C.c_uint8),
                ('Int16_Val', C.c_int16), ('Uint16_Val', C.c_uint16), ('Int32_Val', C.c_int32),
                ('Uint32_Val', C.c_uint32), ('Real32_Val', C.c_float), ('Real64_Val', C.c_double)]


class Parameter(C.Structure):
    _fields_ = [('Name', C.c_char_p), ('GroupName', C.c_char_p), ('Description', C.c_char_p), ('Unit', C.c_char_p),
                ('DataType', C.c_int), ('FixedValue', C.c_int32), ('DefaultValue', DefaultValueU),
                ('MinValue', MinMaxValueU), ('MaxValue', MinMaxValueU)]


class ModelInfo(C.Structure):
    _fields_ = [('DLLInterfaceVersion', C.c_uint8 * 4), ('ModelName', C.c_char_p), ('ModelVersion', C.c_char_p),
                ('ModelDescription', C.c_char_p), ('GeneralInformation', C.c_char_p), ('ModelCreated', C.c_char_p),
                ('ModelCreator', C.c_char_p), ('ModelLastModifiedDate', C.c_char_p),
                ('ModelLastModifiedBy', C.c_char_p), ('ModelModifiedComment', C.c_char_p),
                ('ModelModifiedHistory', C.c_char_p), ('FixedStepBaseSampleTime', C.c_double),
                ('EMT_RMS_Mode', C.c_uint8), ('NumInputPorts', C.c_int32), ('InputPortsInfo', C.POINTER(Signal)),
                ('NumOutputPorts', C.c_int32), ('OutputPortsInfo', C.POINTER(Signal)),
                ('NumParameters', C.c_int32), ('ParametersInfo', C.POINTER(Parameter)),
                ('NumIntStates', C.c_int32), ('NumFloatStates', C.c_int32), ('NumDoubleStates', C.c_int32)]


class Instance(C.Structure):
    _fields_ = [('ExternalInputs', C.c_void_p), ('ExternalOutputs', C.c_void_p), ('Parameters', C.c_void_p),
                ('Time', C.c_double), ('SimTool_EMT_RMS_Mode', C.c_uint8), ('LastErrorMessage', C.c_char_p),
                ('LastGeneralMessage', C.c_char_p), ('IntStates', C.POINTER(C.c_int32)),
                ('FloatStates', C.POINTER(C.c_float)), ('DoubleStates', C.POINTER(C.c_double))]


def _load(path):
    lib = C.CDLL(os.path.abspath(path))       # __cdecl (padrão IEEE/CIGRÉ)
    lib.Model_GetInfo.restype = C.POINTER(ModelInfo)
    for f in ('Model_CheckParameters', 'Model_Initialize', 'Model_Outputs', 'Model_Terminate',
              'Model_FirstCall', 'Model_Iterate'):
        if hasattr(lib, f):
            getattr(lib, f).restype = C.c_int32
            getattr(lib, f).argtypes = [C.POINTER(Instance)]
    return lib


def liberar(lib):
    """Descarrega a DLL: no Windows, uma DLL carregada fica bloqueada e impede recompilar a etapa 3."""
    try:
        h = lib._handle
        if sys.platform.startswith('win'):
            C.windll.kernel32.FreeLibrary.argtypes = [C.c_void_p]
            C.windll.kernel32.FreeLibrary(C.c_void_p(h))
        else:
            dl = C.CDLL(None)
            dl.dlclose.argtypes = [C.c_void_p]
            dl.dlclose(C.c_void_p(h))
    except Exception:
        pass


def info(path):
    """Lê Model_GetInfo e descarrega a DLL."""
    lib, i = descrever(path)
    liberar(lib)
    return i


def descrever(path):
    lib = _load(path)
    mi = lib.Model_GetInfo().contents
    d = lambda b: b.decode('utf-8', 'replace') if b else ''
    info = dict(versao_interface='.'.join(str(x) for x in mi.DLLInterfaceVersion), modelo=d(mi.ModelName),
                versao=d(mi.ModelVersion), descricao=d(mi.ModelDescription), ts=mi.FixedStepBaseSampleTime,
                modo=mi.EMT_RMS_Mode,
                entradas=[(d(mi.InputPortsInfo[i].Name), d(mi.InputPortsInfo[i].Unit), mi.InputPortsInfo[i].DataType)
                          for i in range(mi.NumInputPorts)],
                saidas=[(d(mi.OutputPortsInfo[i].Name), d(mi.OutputPortsInfo[i].Unit), mi.OutputPortsInfo[i].DataType)
                        for i in range(mi.NumOutputPorts)],
                parametros=[(d(mi.ParametersInfo[i].Name), mi.ParametersInfo[i].DefaultValue.Real64_Val,
                             mi.ParametersInfo[i].MinValue.Real64_Val, mi.ParametersInfo[i].MaxValue.Real64_Val,
                             d(mi.ParametersInfo[i].Unit), mi.ParametersInfo[i].DataType)
                            for i in range(mi.NumParameters)],
                estados=(mi.NumIntStates, mi.NumFloatStates, mi.NumDoubleStates))
    return lib, info


def executar(path, par: dict, ensaio, registrar_a_cada=1):
    """Executa a DLL no ensaio. Retorna (T, {sinal: lista}) e as informações da DLL."""
    lib, info = descrever(path)
    try:
        return _executar(lib, info, par, ensaio, registrar_a_cada)
    finally:
        liberar(lib)


def _executar(lib, info, par, ensaio, registrar_a_cada):
    for _, _, dt_ in info['entradas'] + info['saidas']:
        if dt_ != DT_REAL64:
            raise ValueError('Este hospedeiro de teste suporta apenas portas real64.')
    ni, no, npar = len(info['entradas']), len(info['saidas']), len(info['parametros'])
    IN, OUT, PAR = (C.c_double * max(ni, 1))(), (C.c_double * max(no, 1))(), (C.c_double * max(npar, 1))()
    for k, (nome, dflt, *_r) in enumerate(info['parametros']):
        PAR[k] = float(par.get(nome, dflt))
    nI, nF, nD = info['estados']
    IS, FS, DS = (C.c_int32 * max(nI, 1))(), (C.c_float * max(nF, 1))(), (C.c_double * max(nD, 1))()
    inst = Instance(C.cast(IN, C.c_void_p), C.cast(OUT, C.c_void_p), C.cast(PAR, C.c_void_p), 0.0, 1, None, None,
                    C.cast(IS, C.POINTER(C.c_int32)), C.cast(FS, C.POINTER(C.c_float)),
                    C.cast(DS, C.POINTER(C.c_double)))
    pi = C.byref(inst)
    if hasattr(lib, 'Model_FirstCall'):
        lib.Model_FirstCall(pi)
    if lib.Model_CheckParameters(pi) == 2:
        raise RuntimeError('Model_CheckParameters: ' + (inst.LastErrorMessage or b'').decode())
    ts = info['ts'] if info['ts'] > 0 else ensaio.dt
    dt = ensaio.dt
    n = int(round(ensaio.duracao / dt))
    nomes_in = [e[0] for e in info['entradas']]
    T, R = [], {nm: [] for nm in nomes_in + [s[0] for s in info['saidas']]}
    ncall = 0
    for k in range(n + 1):
        t = k * dt
        v = dict(zip(('VT', 'DVREF', 'VS'), ensaio.valor(t)))
        for j, nm in enumerate(nomes_in):
            IN[j] = v.get(nm, 0.0)
        inst.Time = t
        if k == 0:
            lib.Model_Initialize(pi)
        elif t + 0.5 * dt >= (ncall + 1) * ts:
            ncall += 1
            lib.Model_Outputs(pi)
        if k % registrar_a_cada == 0:
            T.append(t)
            for j, nm in enumerate(nomes_in):
                R[nm].append(IN[j])
            for j, (nm, *_r) in enumerate(info['saidas']):
                R[nm].append(OUT[j])
    lib.Model_Terminate(pi)
    return T, R, info
