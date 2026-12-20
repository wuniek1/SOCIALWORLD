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
  echo Brakuje plikow programu. Pobierz ponownie:
  echo https://github.com/wuniek1/SOCIALWORLD/archive/refs/heads/main.zip
  goto fail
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
