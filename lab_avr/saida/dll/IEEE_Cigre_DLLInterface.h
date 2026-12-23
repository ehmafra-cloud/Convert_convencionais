/* IEEE_Cigre_DLLInterface.h — interface IEEE/CIGRE DLL (CIGRE TB 958, método v1.1) */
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
