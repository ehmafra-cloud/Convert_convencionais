/* ST1A_SIMPL.c — IEEE ST1A simplificado
 * DLL no formato IEEE/CIGRE (TB 958 v1.1), gerada a partir da base de controladores.
 * Passo de amostragem fixo: 5e-05 s. Integração trapezoidal (Tustin). */
#include <math.h>
#include <stdio.h>
#include "IEEE_Cigre_DLLInterface.h"

#ifndef MAX
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
#endif

typedef struct {
    real64_T VT;   /* Tensão terminal [pu] */
    real64_T DVREF;   /* Variação da referência (ensaios) [pu] */
    real64_T VS;   /* Sinal estabilizador (PSS) [pu] */
} MyModelInputs;

typedef struct {
    real64_T EFD;   /* Tensão de campo [pu] */
    real64_T VM;   /* Tensão medida [pu] */
    real64_T VERR;   /* Erro de tensão [pu] */
} MyModelOutputs;

typedef struct {
    real64_T TR;   /* Constante de tempo do transdutor [s] */
    real64_T VIMAX;   /* Limite máximo do erro de tensão [pu] */
    real64_T VIMIN;   /* Limite mínimo do erro de tensão [pu] */
    real64_T TC;   /* Constante de avanço [s] */
    real64_T TB;   /* Constante de atraso [s] */
    real64_T KA;   /* Ganho do regulador [pu/pu] */
    real64_T TA;   /* Constante de tempo do regulador [s] */
    real64_T VRMAX;   /* Teto positivo (multiplica VT) [pu] */
    real64_T VRMIN;   /* Teto negativo (multiplica VT) [pu] */
    real64_T EFD0;   /* EFD no regime inicial [pu] */
} MyModelParameters;

static const IEEE_Cigre_DLLInterface_Signal InputSignals[] = {
    { "VT", "Tensão terminal", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 },
    { "DVREF", "Variação da referência (ensaios)", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 },
    { "VS", "Sinal estabilizador (PSS)", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 }
};

static const IEEE_Cigre_DLLInterface_Signal OutputSignals[] = {
    { "EFD", "Tensão de campo", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 },
    { "VM", "Tensão medida", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 },
    { "VERR", "Erro de tensão", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 1 }
};

static const IEEE_Cigre_DLLInterface_Parameter Parameters[] = {
    { "TR", "ST1A_SIMPL", "Constante de tempo do transdutor", "s", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 0.02 }, { .Real64_Val = 0.0 }, { .Real64_Val = 10.0 } },
    { "VIMAX", "ST1A_SIMPL", "Limite máximo do erro de tensão", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 0.2 }, { .Real64_Val = 0.0 }, { .Real64_Val = 10.0 } },
    { "VIMIN", "ST1A_SIMPL", "Limite mínimo do erro de tensão", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = -0.2 }, { .Real64_Val = -10.0 }, { .Real64_Val = 0.0 } },
    { "TC", "ST1A_SIMPL", "Constante de avanço", "s", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 1.0 }, { .Real64_Val = 0.0 }, { .Real64_Val = 100.0 } },
    { "TB", "ST1A_SIMPL", "Constante de atraso", "s", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 10.0 }, { .Real64_Val = 1e-06 }, { .Real64_Val = 100.0 } },
    { "KA", "ST1A_SIMPL", "Ganho do regulador", "pu/pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 200.0 }, { .Real64_Val = 1e-06 }, { .Real64_Val = 10000.0 } },
    { "TA", "ST1A_SIMPL", "Constante de tempo do regulador", "s", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 0.02 }, { .Real64_Val = 0.0 }, { .Real64_Val = 10.0 } },
    { "VRMAX", "ST1A_SIMPL", "Teto positivo (multiplica VT)", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 5.0 }, { .Real64_Val = 0.0 }, { .Real64_Val = 100.0 } },
    { "VRMIN", "ST1A_SIMPL", "Teto negativo (multiplica VT)", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = -4.0 }, { .Real64_Val = -100.0 }, { .Real64_Val = 0.0 } },
    { "EFD0", "ST1A_SIMPL", "EFD no regime inicial", "pu", IEEE_Cigre_DLLInterface_DataType_real64_T, 0,
      { .Real64_Val = 1.6 }, { .Real64_Val = -100.0 }, { .Real64_Val = 100.0 } }
};

static const IEEE_Cigre_DLLInterface_Model_Info ModelInfo = {
    { 1, 1, 0, 0 },
    "ST1A_SIMPL", "1.0", "IEEE ST1A simplificado",
    "Excitatriz estática IEEE 421.5 tipo ST1A, forma mínima: transdutor, avanço-atraso e amplificador com teto proporcional a VT.",
    "2026-12-23", "lab_avr", "2026-12-23", "lab_avr", "gerado automaticamente", "",
    5e-05, 1,
    3, InputSignals,
    3, OutputSignals,
    10, Parameters,
    0, 0, 7
};

MODEL_API const IEEE_Cigre_DLLInterface_Model_Info* MODEL_CALL Model_GetInfo(void) { return &ModelInfo; }

MODEL_API int32_T MODEL_CALL Model_PrintInfo(void) {
    printf("ST1A_SIMPL: IEEE ST1A simplificado (DLL IEEE/CIGRE v1.1, Ts = 5e-05 s)\n");
    return IEEE_Cigre_DLLInterface_Return_OK;
}

MODEL_API int32_T MODEL_CALL Model_FirstCall(IEEE_Cigre_DLLInterface_Instance* instance) {
    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;
}

MODEL_API int32_T MODEL_CALL Model_CheckParameters(IEEE_Cigre_DLLInterface_Instance* instance) {
    const MyModelParameters* p = (const MyModelParameters*)instance->Parameters;
    static char msg[256];
    if (p->TR < 0.0 || p->TR > 10.0) { snprintf(msg, sizeof msg, "Parametro TR fora da faixa [0, 10]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->VIMAX < 0.0 || p->VIMAX > 10.0) { snprintf(msg, sizeof msg, "Parametro VIMAX fora da faixa [0, 10]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->VIMIN < -10.0 || p->VIMIN > 0.0) { snprintf(msg, sizeof msg, "Parametro VIMIN fora da faixa [-10, 0]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->TC < 0.0 || p->TC > 100.0) { snprintf(msg, sizeof msg, "Parametro TC fora da faixa [0, 100]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->TB < 1e-06 || p->TB > 100.0) { snprintf(msg, sizeof msg, "Parametro TB fora da faixa [1e-06, 100]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->KA < 1e-06 || p->KA > 10000.0) { snprintf(msg, sizeof msg, "Parametro KA fora da faixa [1e-06, 10000]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->TA < 0.0 || p->TA > 10.0) { snprintf(msg, sizeof msg, "Parametro TA fora da faixa [0, 10]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->VRMAX < 0.0 || p->VRMAX > 100.0) { snprintf(msg, sizeof msg, "Parametro VRMAX fora da faixa [0, 100]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->VRMIN < -100.0 || p->VRMIN > 0.0) { snprintf(msg, sizeof msg, "Parametro VRMIN fora da faixa [-100, 0]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    if (p->EFD0 < -100.0 || p->EFD0 > 100.0) { snprintf(msg, sizeof msg, "Parametro EFD0 fora da faixa [-100, 100]"); instance->LastErrorMessage = msg; return IEEE_Cigre_DLLInterface_Return_Error; }
    return IEEE_Cigre_DLLInterface_Return_OK;
}

/* Cálculo de um passo. inicio = 1: regime permanente (inicialização). */
static void calcula(IEEE_Cigre_DLLInterface_Instance* instance, int inicio) {
    const MyModelInputs* in = (const MyModelInputs*)instance->ExternalInputs;
    MyModelOutputs* out = (MyModelOutputs*)instance->ExternalOutputs;
    const MyModelParameters* p = (const MyModelParameters*)instance->Parameters;
    real64_T* S = instance->DoubleStates;
    const real64_T DT = 5e-05;
    real64_T x, y, b0, b1, a0, a1, k, g, lo, hi;
    real64_T VREF0, VM, VERR, VI, VLL, VRMX, VRMN, EFD;
    (void)k; (void)g; (void)lo; (void)hi;
    if (inicio) S[0] = p->EFD0/p->KA + in->VT - in->VS;   /* ENTRAD VREF0: regime */
    VREF0 = S[0];
    /* 0010 LEDLAG: transdutor 1/(1+sTR) */
    x = in->VT; b0 = 1.0; b1 = 0.0; a0 = 1.0; a1 = p->TR;
    if (inicio || fabs(a1) < 1e-12) y = b0 / a0 * x;
    else { k = 2.0 / DT; y = ((b0 + b1*k)*x + (b0 - b1*k)*S[1] - (a0 - a1*k)*S[2]) / (a0 + a1*k); }
    S[1] = x; S[2] = y;
    VM = y;
    /* 0020 SOMA: erro de tensao */
    VERR = VREF0 + in->DVREF - VM + in->VS;
    /* 0030 LIMITA: limite do erro */
    VI = MAX(p->VIMIN, MIN(p->VIMAX, VERR));
    /* 0040 LEDLAG: avanco-atraso (1+sTC)/(1+sTB) */
    x = VI; b0 = 1.0; b1 = p->TC; a0 = 1.0; a1 = p->TB;
    if (inicio || fabs(a1) < 1e-12) y = b0 / a0 * x;
    else { k = 2.0 / DT; y = ((b0 + b1*k)*x + (b0 - b1*k)*S[3] - (a0 - a1*k)*S[4]) / (a0 + a1*k); }
    S[3] = x; S[4] = y;
    VLL = y;
    /* 0050 GANHO: teto positivo VT*VRMAX */
    VRMX = p->VRMAX * in->VT;
    /* 0060 GANHO: teto negativo VT*VRMIN */
    VRMN = p->VRMIN * in->VT;
    /* 0070 LEDLAG: amplificador KA/(1+sTA), limite no estado */
    x = VLL; b0 = p->KA; b1 = 0.0; a0 = 1.0; a1 = p->TA;
    if (inicio || fabs(a1) < 1e-12) y = b0 / a0 * x;
    else { k = 2.0 / DT; y = ((b0 + b1*k)*x + (b0 - b1*k)*S[5] - (a0 - a1*k)*S[6]) / (a0 + a1*k); }
    g = (fabs(a1) >= 1e-12) ? b1 / a1 : 0.0;
    lo = VRMN; hi = VRMX;
    y = MAX(lo, MIN(hi, y - g*x)) + g*x;
    S[5] = x; S[6] = y;
    EFD = y;
    out->EFD = EFD;
    out->VM = VM;
    out->VERR = VERR;
}

MODEL_API int32_T MODEL_CALL Model_Initialize(IEEE_Cigre_DLLInterface_Instance* instance) {
    calcula(instance, 1);
    return IEEE_Cigre_DLLInterface_Return_OK;
}

MODEL_API int32_T MODEL_CALL Model_Outputs(IEEE_Cigre_DLLInterface_Instance* instance) {
    calcula(instance, 0);
    return IEEE_Cigre_DLLInterface_Return_OK;
}

MODEL_API int32_T MODEL_CALL Model_Iterate(IEEE_Cigre_DLLInterface_Instance* instance) {
    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;
}

MODEL_API int32_T MODEL_CALL Model_Terminate(IEEE_Cigre_DLLInterface_Instance* instance) {
    (void)instance; return IEEE_Cigre_DLLInterface_Return_OK;
}
