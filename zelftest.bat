@echo off
setlocal
REM ==========================================================================
REM  FollowMe Lens Study - zelftest
REM  Draait de gebouwde exe (dist\) op elk project in testcases\ en zet de
REM  rapporten in testresultaten\. Claude leest die map zelf uit.
REM ==========================================================================
cd /d "%~dp0"
set "EXE=dist\FollowMe-Lens-Study.exe"
if not exist "%EXE%" (
    echo   FOUT: %EXE% niet gevonden. Draai eerst build.bat.
    pause
    exit /b 1
)
if not exist "testcases\*.fmls" (
    echo   FOUT: geen projecten ^(.fmls^) in de map testcases.
    pause
    exit /b 1
)
if not exist testresultaten mkdir testresultaten
echo ============================================
echo   FollowMe Lens Study - zelftest
echo   Het programma opent vanzelf, test en sluit weer.
echo   Niet aan muis of toetsenbord komen tijdens de test.
echo   Duur: ongeveer 4 tot 6 minuten per project. De voortgang staat
echo   onderin het programma (statusbalk).
echo ============================================
echo.
set FAIL=0
for %%f in (testcases\*.fmls) do (
    echo   %%~nf ...  ^(%time:~0,5%^)
    start "" /wait "%EXE%" --zelftest "%%~ff" --uit "%~dp0testresultaten"
    if errorlevel 1 (
        echo      FOUT - zie testresultaten
        set FAIL=1
    ) else (
        echo      OK
    )
)
echo.
if "%FAIL%"=="0" (echo   Alles OK.) else (echo   Er zijn fouten. Zie testresultaten.)
echo   Typ in de chat: "zelftest klaar".
echo.
pause
