#STORAGE INTEGER:1
      ! grava as saidas do ensaio em arquivo texto (CSV)
      IF (TIMEZERO) THEN
        OPEN(UNIT=92, FILE='ensaio_saidas.csv', STATUS='REPLACE')
        WRITE(92,'(A)')
     &      't,VT,DVREF,VS,EFD_F,VM_F,VERR_F,EFD_D,VM_D,VERR_D'
        STORI(NSTORI) = 0
      ENDIF
      IF (MOD(STORI(NSTORI), MAX(1, NINT($NDEC))) .EQ. 0) THEN
        WRITE(92,'(ES17.9,9(",",ES17.9))') TIME, $VT, $DVREF, $VS,
     &      $EFD_F, $VM_F, $VERR_F, $EFD_D, $VM_D, $VERR_D
        FLUSH(92)
      ENDIF
      STORI(NSTORI) = STORI(NSTORI) + 1
      NSTORI = NSTORI + 1
