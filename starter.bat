@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo Running clean_Recordings.py...
python Scripts\clean_Recordings.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo Running main.py...
python main.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo Running rename_sources.py...
python Scripts\rename_sources.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo.
echo Running delete_sources.py...
python Scripts\delete_sources.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo.
echo Running upload_sources.py...
python Scripts\upload_sources.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo.
echo Running analyze.py...
python Scripts\analyze.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo.
echo Running clean_Reports.py...
python Scripts\clean_Reports.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo Running send_reports.py...
python Scripts\send_report.py
IF %errorlevel% NEQ 0 (
    python Scripts\notify.py error "Перевірте підключення до Kyivstar FMC або авторизацію."
    goto :fail
)

echo.
echo All done.
pause
exit /b 0

:fail
echo.
echo СЛІДУЙТЕ ЗА ІНСТРУКЦІЯМИ НА ПОШТІ ТА ПЕРЕЗАПУСТІТЬ starter.bat
pause
exit /b 1