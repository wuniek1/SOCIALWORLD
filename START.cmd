@echo off
setlocal
cd /d "%~dp0"
title AI Brand Studio

echo "%~dp0" | find /i "\Temp\" >nul && (
  echo Program jest uruchomiony z wnetrza archiwum ZIP.
  echo Kliknij ZIP prawym przyciskiem, wybierz "Wyodrebnij wszystkie", a potem uruchom START.cmd z rozpakowanego folderu.
  goto fail
)

if not exist "frontend\dist\index.html" (
  where npm >nul 2>nul || (
    echo Brakuje gotowego interfejsu. Pobierz paczke AI-Brand-Studio-*.zip z zakladki Releases:
    echo https://github.com/wuniek1/SOCIALWORLD/releases
    echo Nie uzywaj przycisku "Code - Download ZIP", bo nie zawiera zbudowanego interfejsu.
    goto fail
  )
  echo Buduje interfejs. To potrwa minute.
  pushd frontend
  call npm ci --no-audit --no-fund || (popd & goto fail)
  call npm run build || (popd & goto fail)
  popd
)

set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || (
  echo Potrzebny jest Python 3.11 lub nowszy: https://www.python.org/downloads/
  goto fail
)

if not exist ".venv\Scripts\python.exe" (
  echo Pierwsze uruchomienie: przygotowuje srodowisko. To potrwa minute.
  %PY% -m venv .venv || goto fail
)

".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -e backend || (
  echo Nie udalo sie zainstalowac bibliotek. Sprawdz internet i uruchom ponownie.
  goto fail
)

echo AI Brand Studio dziala pod adresem http://127.0.0.1:8765
echo Zamknij to okno, aby wylaczyc Studio.
start "" http://127.0.0.1:8765
".venv\Scripts\python.exe" -m uvicorn studio.main:create_app --factory --host 127.0.0.1 --port 8765
exit /b

:fail
pause
exit /b 1
