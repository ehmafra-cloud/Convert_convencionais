#STORAGE REAL:201
#LOCAL INTEGER ZN, ZI, ZIO, ZJ
#LOCAL REAL ZA
      ! le a tabela do ensaio (t VT DVREF VS) uma unica vez, em t = 0
      IF (TIMEZERO) THEN
        ZN = 0
        OPEN(UNIT=91, FILE='ensaio_entradas.txt', STATUS='OLD',
     &       IOSTAT=ZIO)
        IF (ZIO .EQ. 0) THEN
          DO ZI = 1, 50
            ZJ = NSTORF + 4*(ZI - 1)
            READ(91, *, IOSTAT=ZIO) STORF(ZJ+1), STORF(ZJ+2),
     &           STORF(ZJ+3), STORF(ZJ+4)
            IF (ZIO .NE. 0) EXIT
            ZN = ZI
          ENDDO
          CLOSE(91)
        ENDIF
        STORF(NSTORF+200) = REAL(ZN)
      ENDIF
      ZN = NINT(STORF(NSTORF+200))
      IF (ZN .EQ. 0) THEN
        $VT = $VT0
        $DVREF = 0.0
        $VS = 0.0
      ELSE
        ZI = 1
        DO ZJ = 1, ZN - 1
          IF (STORF(NSTORF+4*ZJ+1) .LE. TIME + 1.0E-9) ZI = ZJ + 1
        ENDDO
        ZJ = NSTORF + 4*(ZI - 1)
        IF (ZI .GE. ZN) THEN
          $VT = STORF(ZJ+2)
          $DVREF = STORF(ZJ+3)
          $VS = STORF(ZJ+4)
        ELSE IF (STORF(ZJ+5) - STORF(ZJ+1) .LT. 1.0E-12) THEN
          $VT = STORF(ZJ+6)
          $DVREF = STORF(ZJ+7)
          $VS = STORF(ZJ+8)
        ELSE
          ZA = (TIME - STORF(ZJ+1))/(STORF(ZJ+5) - STORF(ZJ+1))
          $VT = STORF(ZJ+2) + ZA*(STORF(ZJ+6) - STORF(ZJ+2))
          $DVREF = STORF(ZJ+3) + ZA*(STORF(ZJ+7) - STORF(ZJ+3))
          $VS = STORF(ZJ+4) + ZA*(STORF(ZJ+8) - STORF(ZJ+4))
        ENDIF
      ENDIF
      NSTORF = NSTORF + 201
