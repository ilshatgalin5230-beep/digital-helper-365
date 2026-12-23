@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Цифровой помощник 365 ===
where py >nul 2>nul
if errorlevel 1 (
  echo Не найден Python. Установите Python 3.11+ с https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Создаю виртуальное окружение...
  py -m venv .venv
)
call ".venv\Scripts\activate.bat"
echo Устанавливаю необходимые библиотеки...
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo Не удалось установить библиотеки. Проверьте подключение к интернету.
  pause
  exit /b 1
)
echo.
echo Сервер запущен. Откройте http://127.0.0.1:8000
echo Чтобы остановить сервер, нажмите Ctrl+C.
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
