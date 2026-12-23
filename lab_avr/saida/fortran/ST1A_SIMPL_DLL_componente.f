#STORAGE REAL:16 INTEGER:1
#LOCAL INTEGER ZH, ZKR, ZF
      ! IEEE ST1A simplificado - chamada da DLL IEEE/CIGRE (ST1A_SIMPL.d
      ! buffers em STORF: entradas, saidas e parametros
      ZKR = KIND(STORF(NSTORF))
      ZH = STORI(NSTORI)
      ZF = 0
      IF (TIMEZERO) ZF = 1
      STORF(NSTORF+0) = $VT
      STORF(NSTORF+1) = $DVREF
      STORF(NSTORF+2) = $VS
      STORF(NSTORF+6) = ($TR)
      STORF(NSTORF+7) = ($VIMAX)
      STORF(NSTORF+8) = ($VIMIN)
      STORF(NSTORF+9) = ($TC)
      STORF(NSTORF+10) = ($TB)
      STORF(NSTORF+11) = ($KA)
      STORF(NSTORF+12) = ($TA)
      STORF(NSTORF+13) = ($VRMAX)
      STORF(NSTORF+14) = ($VRMIN)
      STORF(NSTORF+15) = ($EFD0)
      CALL CIGSTP(ZH, ZF, ZKR, TIME, DELT, STORF(NSTORF+0),
     &    STORF(NSTORF+3), STORF(NSTORF+6), 3, 3, 10)
      $EFD = STORF(NSTORF+3)
      $VM = STORF(NSTORF+4)
      $VERR = STORF(NSTORF+5)
      STORI(NSTORI) = ZH
      NSTORF = NSTORF + 16
      NSTORI = NSTORI + 1
