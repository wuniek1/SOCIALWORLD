@echo off
setlocal
cd /d "%~dp0"
title DENEGA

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

if not exist ".venv\Scripts\python.exe" call :prepare || goto fail

rem Biblioteki instalujemy tylko wtedy, gdy zmieni sie ich lista. Bez tego kazdy start czeka na pip.
fc "backend\pyproject.toml" ".venv\biblioteki.toml" >nul 2>nul || call :libraries || goto fail

cd backend
chcp 65001 >nul
"..\.venv\Scripts\python.exe" -X utf8 -m studio && exit /b
echo.
echo Studio sie zatrzymalo. Powod jest w tekscie powyzej: zrob zrzut tego okna, zanim je zamkniesz.

:fail
pause
exit /b 1

:prepare
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || (
  echo Potrzebny jest Python 3.11 lub nowszy: https://www.python.org/downloads/
  exit /b 1
)
echo Pierwsze uruchomienie: przygotowuje srodowisko. To potrwa minute.
%PY% -m venv .venv
exit /b

:libraries
echo Instaluje biblioteki. Kolejne uruchomienia beda szybsze.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -e backend || (
  echo Nie udalo sie zainstalowac bibliotek. Sprawdz internet i uruchom ponownie.
  exit /b 1
)
copy /y "backend\pyproject.toml" ".venv\biblioteki.toml" >nul
exit /b
