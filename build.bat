@echo off
setlocal
REM ==========================================================================
REM  FollowMe Lens Study - build script
REM  Het versienummer staat alleen in FollowMe_Lens_Study.py (VERSION = "...").
REM  Uitvoer: <versie>\ in de map waar build.bat staat.
REM ==========================================================================

rem Altijd naar de map waar dit script zelf staat.
cd /d "%~dp0"

set APPNAME=FollowMe-Lens-Study
set SCRIPT=FollowMe_Lens_Study.py
set "LOG=%~dp0build_log.txt"
if exist "%LOG%" del /q "%LOG%"

echo ============================================
echo   FollowMe Lens Study - build script
echo ============================================
echo.
echo   Werkmap: %CD%
echo   Logboek: %LOG%
echo.

rem ---------------------------------------------------------------------
echo [0/8] Controleren of alles aanwezig is ...
if not exist "%SCRIPT%"      ( echo   FOUT: %SCRIPT% niet gevonden.     & goto :fail )
if not exist "icon.ico"      ( echo   FOUT: icon.ico niet gevonden.     & goto :fail )
if not exist "handleiding.dat" ( echo   FOUT: handleiding.dat niet gevonden. & goto :fail )
if not exist "installer.nsi" ( echo   FOUT: installer.nsi niet gevonden. & goto :fail )
if exist "FollowMe_Lens_Study (*.py" (
    echo.
    echo   LET OP: er staan bestanden zoals "FollowMe_Lens_Study ^(1^).py" in deze map.
    echo   Waarschijnlijk is een nieuwere versie gedownload maar NIET over
    echo   %SCRIPT% heen gezet. Er wordt gebouwd met %SCRIPT%.
    echo.
)

rem ---------------------------------------------------------------------
echo [1/8] Versienummer uitlezen uit %SCRIPT% ...
set "RAWVER="
for /f "usebackq tokens=2 delims==" %%v in (`findstr /b /c:"VERSION = " "%SCRIPT%"`) do set "RAWVER=%%v"
if not defined RAWVER ( echo   FOUT: geen regel VERSION = "..." gevonden. & goto :fail )
set "RAWVER=%RAWVER: =%"
set "VERSION=%RAWVER:"=%"
if "%VERSION%"=="" ( echo   FOUT: geen regel VERSION = "..." gevonden. & goto :fail )
for %%f in ("%SCRIPT%") do echo   Versie: %VERSION%   (bestand gewijzigd: %%~tf)

set "OUTDIR=%~dp0%VERSION%"
set "SETUP_VER=%OUTDIR%\%APPNAME%-Setup-%VERSION%.exe"
set "SETUP_FIX=%OUTDIR%\%APPNAME%-Setup.exe"

rem ---------------------------------------------------------------------
echo [2/8] Oude build-bestanden opruimen ...
rem Staat de vorige build nog open? Netjes laten sluiten: het programma vraagt dan zelf of je wilt opslaan. Nooit hard.
set "RUN_EXE=%~dp0dist\%APPNAME%.exe"
if not exist "%RUN_EXE%" goto :closed
powershell -NoProfile -ExecutionPolicy Bypass -Command "$f={@(Get-Process -Name $env:APPNAME -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $env:RUN_EXE})}; if((& $f).Count -eq 0){exit 0}; Write-Output '  Het programma staat nog open en wordt gesloten. Vraagt het of je wilt opslaan? Geef daar antwoord.'; & $f | ForEach-Object {[void]$_.CloseMainWindow()}; $t=(Get-Date).AddSeconds(120); while((Get-Date) -lt $t){if((& $f).Count -eq 0){Start-Sleep 1; exit 0}; Start-Sleep -Milliseconds 300}; exit 1"
if errorlevel 1 (
    echo.
    echo   FOUT: het programma staat nog open. Er is niets veranderd aan de vorige build.
    echo   Sluit FollowMe Lens Study zelf en start build.bat opnieuw.
    goto :fail
)
:closed
if exist dist rmdir /s /q dist
if exist dist (
    echo.
    echo   FOUT: dist\%APPNAME%.exe is in gebruik en kan niet worden verwijderd.
    echo   Sluit FollowMe Lens Study ^(ook in Taakbeheer^) en start build.bat opnieuw.
    echo   Lukt het dan nog niet: wacht 30 seconden ^(virusscanner^) en probeer opnieuw.
    goto :fail
)
if exist build rmdir /s /q build
if exist "%APPNAME%.spec" del /q "%APPNAME%.spec"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if not exist "%OUTDIR%" ( echo   FOUT: kon map %OUTDIR% niet maken. & goto :fail )
rem oude setups van deze versie weg, anders lijkt een mislukte build geslaagd
if exist "%SETUP_VER%" del /q "%SETUP_VER%"
if exist "%SETUP_FIX%" del /q "%SETUP_FIX%"

rem ---------------------------------------------------------------------
echo [3/8] Python zoeken ...
where py >nul 2>nul
if errorlevel 1 (set PY=python) else (set PY=py)
%PY% --version >>"%LOG%" 2>&1
if errorlevel 1 ( echo   FOUT: Python niet gevonden. & goto :fail )

rem ---------------------------------------------------------------------
echo [4/8] PyInstaller draaien (kan even duren) ...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --icon=icon.ico ^
  --add-data "icon.ico;." --add-data "handleiding.dat;." --name "%APPNAME%" "%SCRIPT%" >>"%LOG%" 2>&1
if errorlevel 1 ( echo   FOUT: PyInstaller is mislukt. & goto :fail )
if not exist "dist\%APPNAME%.exe" ( echo   FOUT: dist\%APPNAME%.exe niet gebouwd. & goto :fail )

rem ---------------------------------------------------------------------
echo [5/8] Installer bouwen met NSIS ...
set MAKENSIS=makensis
where makensis >nul 2>nul
if errorlevel 1 set MAKENSIS="%ProgramFiles(x86)%\NSIS\makensis.exe"
%MAKENSIS% "/DAPPVERSION=%VERSION%" "/DOUTDIR=%OUTDIR%" installer.nsi >>"%LOG%" 2>&1
if errorlevel 1 ( echo   FOUT: NSIS is mislukt. Staat makensis in je PATH? & goto :fail )
if not exist "%SETUP_VER%" ( echo   FOUT: installer niet gebouwd. & goto :fail )

rem ---------------------------------------------------------------------
echo [6/8] Vaste-naam kopie voor auto-update ...
copy /y "%SETUP_VER%" "%SETUP_FIX%" >nul
if errorlevel 1 ( echo   FOUT: kopie maken mislukt. & goto :fail )

rem ---------------------------------------------------------------------
echo [7/8] Broncode van deze versie bewaren ...
if not exist "%OUTDIR%\bron" mkdir "%OUTDIR%\bron"
copy /y "%SCRIPT%" "%OUTDIR%\bron\" >nul
copy /y installer.nsi "%OUTDIR%\bron\" >nul
copy /y build.bat "%OUTDIR%\bron\" >nul
copy /y icon.ico "%OUTDIR%\bron\" >nul
copy /y handleiding.dat "%OUTDIR%\bron\" >nul
if exist version.json copy /y version.json "%OUTDIR%\bron\" >nul
for %%z in ("zelftest snel.bat" "zelftest gericht.bat" "zelftest volledig.bat") do if exist %%z copy /y %%z "%OUTDIR%\bron\" >nul

rem ---------------------------------------------------------------------
echo [8/8] Snelkoppeling op het bureaublad bijwerken ...
rem Wijst altijd naar dist\ : daar staat na elke build de nieuwste versie. Een eigen naam, zodat de snelkoppeling van de
rem installer blijft bestaan. Paden gaan via variabelen (spaties en leestekens). Mislukt dit, dan is de build gewoon goed.
set "LNK_EXE=%~dp0dist\%APPNAME%.exe"
set "LNK_DIR=%~dp0dist"
set "LNK_ICO=%~dp0icon.ico"
set "LNK_NAME=FollowMe Lens Study (nieuwste build).lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d $env:LNK_NAME)); $s.TargetPath=$env:LNK_EXE; $s.WorkingDirectory=$env:LNK_DIR; $s.IconLocation=$env:LNK_ICO+',0'; $s.Description='FollowMe Lens Study '+$env:VERSION; $s.Save(); Write-Output ('  Gemaakt: '+$s.FullName)" 2>>"%LOG%"
if errorlevel 1 echo   LET OP: snelkoppeling niet gemaakt, zie %LOG%. De build zelf is gelukt.

rem waarschuwing als version.json nog niet op deze versie staat
if exist version.json (
    findstr /c:"\"%VERSION%\"" version.json >nul
    if errorlevel 1 (
        echo.
        echo   LET OP: version.json staat nog niet op %VERSION%.
        echo   Pas die pas aan NA het publiceren van de GitHub Release.
    )
)

echo.
echo ============================================
echo   Klaar: %VERSION%
echo.
echo   Map: %OUTDIR%
echo.
echo   Upload naar een nieuwe GitHub Release (tag %VERSION%):
echo     1. %APPNAME%-Setup-%VERSION%.exe
echo        -^> nieuw per release, herkenbaar aan het versienummer
echo     2. %APPNAME%-Setup.exe
echo        -^> vaste naam, hier zoekt de auto-update naar
echo           (releases/latest/download/...)
echo.
echo   Daarna version.json op main aanpassen naar "%VERSION%".
echo.
echo   Starten: snelkoppeling "FollowMe Lens Study (nieuwste build)" op je bureaublad
echo.
echo   Testen: dubbelklik zelftest snel, gericht of volledig
echo   ^(resultaat in testresultaten\^).
echo ============================================
echo.
start "" explorer "%OUTDIR%"
pause
exit /b 0

:fail
echo.
echo ============================================
echo   BUILD MISLUKT
echo   Laatste regels uit %LOG%:
echo ============================================
if exist "%LOG%" powershell -NoProfile -Command "Get-Content -LiteralPath '%LOG%' -Tail 25"
echo.
pause
exit /b 1
