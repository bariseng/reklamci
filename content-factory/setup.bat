@echo off
chcp 65001 >nul 2>&1
echo === Icerik Fabrikasi — Kurulum ===

REM 1. Python check
python --version >nul 2>&1
if errorlevel 1 (
    echo HATA: Python bulunamadi. Lutfen Python 3.12+ kurun.
    pause
    exit /b 1
)
for /f "tokens=*" %%v in ('python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"') do set PY_VER=%%v
echo [OK] Python %PY_VER%

REM 2. Virtual environment
if not exist ".venv" (
    echo Sanal ortam olusturuluyor...
    python -m venv .venv
)
call .venv\Scripts\activate.bat
echo [OK] Sanal ortam aktif

REM 3. Dependencies
echo Bagimliliklar kuruluyor...
pip install -q -r requirements.txt
echo [OK] Bagimliliklar kuruldu

REM 4. Data directory
if not exist "data" mkdir data
echo [OK] data\ dizini hazir

REM 5. Database migration
python -c "import asyncio; from app.database import init_db; asyncio.run(init_db())"
echo [OK] Veritabani tablolari olusturuldu

REM 6. Claude CLI check
where claude >nul 2>&1
if errorlevel 1 (
    echo [UYARI] Claude Code CLI bulunamadi
) else (
    echo [OK] Claude Code CLI kurulu
)

REM 7. Skills check
for %%s in (blog geo seo last30days) do (
    if exist "%USERPROFILE%\.claude\skills\%%s" (
        echo [OK] %%s skill kurulu
    ) else (
        echo [UYARI] %%s skill eksik
    )
)

REM 8. .env check
if not exist ".env" (
    copy .env.example .env >nul
    echo [OK] .env dosyasi olusturuldu
) else (
    echo [OK] .env dosyasi mevcut
)

echo.
echo Kurulum tamamlandi! Baslatmak icin:
echo   .venv\Scripts\activate
echo   python run.py
pause
