#STORAGE REAL:7
#LOCAL REAL ZK, ZG, ZX, ZY, ZB0, ZB1, ZA0, ZA1, ZLO, ZHI
#LOCAL REAL ZVREF0, ZVM, ZVERR, ZVI, ZVLL, ZVRMX
#LOCAL REAL ZVRMN, ZEFD
      ! IEEE ST1A simplificado - gerado a partir da base (CDU ST1A_SIMPL
      ! ---- inicializacao em regime (ENTRAD)
      IF (TIMEZERO) THEN
        STORF(NSTORF+0) = ($EFD0)/($KA) + $VT - $VS
      ENDIF
      ZVREF0 = STORF(NSTORF+0)
      ! ---- 0010 LEDLAG: transdutor 1/(1+sTR)
      ZX = $VT
      ZB0 = 1.0
      ZB1 = 0.0
      ZA0 = 1.0
      ZA1 = ($TR)
      IF (TIMEZERO .OR. ABS(ZA1) .LT. 1.0E-12) THEN
        ZY = ZB0/ZA0*ZX
      ELSE
        ZK = 2.0/DELT
        ZY = ((ZB0 + ZB1*ZK)*ZX + (ZB0 - ZB1*ZK)*STORF(NSTORF+1) -
     &      (ZA0 - ZA1*ZK)*STORF(NSTORF+2))/(ZA0 + ZA1*ZK)
      ENDIF
      STORF(NSTORF+1) = ZX
      STORF(NSTORF+2) = ZY
      ZVM = ZY
      ! ---- 0020 SOMA: erro de tensao
      ZVERR = ZVREF0 + $DVREF - ZVM + $VS
      ! ---- 0030 LIMITA: limite do erro
      ZVI = MAX(($VIMIN), MIN(($VIMAX), ZVERR))
      ! ---- 0040 LEDLAG: avanco-atraso (1+sTC)/(1+sTB)
      ZX = ZVI
      ZB0 = 1.0
      ZB1 = ($TC)
      ZA0 = 1.0
      ZA1 = ($TB)
      IF (TIMEZERO .OR. ABS(ZA1) .LT. 1.0E-12) THEN
        ZY = ZB0/ZA0*ZX
      ELSE
        ZK = 2.0/DELT
        ZY = ((ZB0 + ZB1*ZK)*ZX + (ZB0 - ZB1*ZK)*STORF(NSTORF+3) -
     &      (ZA0 - ZA1*ZK)*STORF(NSTORF+4))/(ZA0 + ZA1*ZK)
      ENDIF
      STORF(NSTORF+3) = ZX
      STORF(NSTORF+4) = ZY
      ZVLL = ZY
      ! ---- 0050 GANHO: teto positivo VT*VRMAX
      ZVRMX = ($VRMAX)*$VT
      ! ---- 0060 GANHO: teto negativo VT*VRMIN
      ZVRMN = ($VRMIN)*$VT
      ! ---- 0070 LEDLAG: amplificador KA/(1+sTA), limite no estado
      ZX = ZVLL
      ZB0 = ($KA)
      ZB1 = 0.0
      ZA0 = 1.0
      ZA1 = ($TA)
      IF (TIMEZERO .OR. ABS(ZA1) .LT. 1.0E-12) THEN
        ZY = ZB0/ZA0*ZX
      ELSE
        ZK = 2.0/DELT
        ZY = ((ZB0 + ZB1*ZK)*ZX + (ZB0 - ZB1*ZK)*STORF(NSTORF+5) -
     &      (ZA0 - ZA1*ZK)*STORF(NSTORF+6))/(ZA0 + ZA1*ZK)
      ENDIF
      ZG = 0.0
      IF (ABS(ZA1) .GE. 1.0E-12) ZG = ZB1/ZA1
      ZLO = ZVRMN
      ZHI = ZVRMX
      ZY = MAX(ZLO, MIN(ZHI, ZY - ZG*ZX)) + ZG*ZX
      STORF(NSTORF+5) = ZX
      STORF(NSTORF+6) = ZY
      ZEFD = ZY
      ! ---- saidas
      $EFD = ZEFD
      $VM = ZVM
      $VERR = ZVERR
      NSTORF = NSTORF + 7
