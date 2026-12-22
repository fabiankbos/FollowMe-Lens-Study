@echo off
setlocal
REM ==========================================================================
REM  FollowMe Lens Study - zelftest GERICHT
REM  De basis + wat er in deze versie gewijzigd is, op alle shows.
REM  Draait de gebouwde exe (dist\) op elke testcase en zet de rapporten in
REM  testresultaten\. Claude leest die map zelf uit.
REM  Opzet: testcases\<naam>\<naam>.fmls  (+ verwacht.json, + bron\)
REM ==========================================================================
cd /d "%~dp0"
set "EXE=dist\FollowMe-Lens-Study.exe"
if not exist "%EXE%" (
    echo   FOUT: %EXE% niet gevonden. Draai eerst build.bat.
    pause
    exit /b 1
)
if exist "testcases\*.fmls" (
    echo   LET OP: losse projecten direct in testcases\ worden overgeslagen.
    echo   Elke testcase staat nu in een eigen map: testcases\^<naam^>\^<naam^>.fmls
    echo.
)
if not exist testresultaten mkdir testresultaten
echo ============================================
echo   FollowMe Lens Study - zelftest GERICHT
echo   Het programma opent vanzelf, test en sluit weer.
echo   Niet aan muis of toetsenbord komen tijdens de test.
echo   De basis + wat er in deze versie gewijzigd is, op alle shows.
echo   Duur: ongeveer 2 tot 3 minuten. De voortgang staat
echo   onderin het programma (statusbalk).
echo ============================================
echo.
set FAIL=0
set COUNT=0
for /d %%d in ("testcases\*") do for %%f in ("%%~fd\*.fmls") do call :run "%%~ff" "%%~nf"
echo.
if "%COUNT%"=="0" (
    echo   FOUT: geen testcases gevonden ^(testcases\^<naam^>\^<naam^>.fmls^).
    pause
    exit /b 1
)
if "%FAIL%"=="0" (echo   Alles OK.) else (echo   Er zijn fouten. Zie testresultaten.)
echo   Overzicht: testresultaten\zelftest overzicht ^<versie^>.txt
echo   Typ in de chat: "zelftest klaar".
echo.
pause
exit /b 0

:run
set /a COUNT+=1
echo   %~2 ...  (%time:~0,5%)
start "" /wait "%EXE%" --zelftest "%~1" --uit "%~dp0testresultaten" --soort gericht
if errorlevel 1 (
    echo      FOUT - zie testresultaten
    set FAIL=1
) else (
    echo      OK
)
exit /b 0
