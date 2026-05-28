@echo off
setlocal enabledelayedexpansion

echo ============================================================
echo   AI Test Agent — Windows EXE Builder
echo ============================================================
echo.

echo [1/4] Installing Python dependencies...
pip install -r requirements.txt
if errorlevel 1 ( echo ERROR: pip install failed. & pause & exit /b 1 )

echo.
echo [2/4] Installing Playwright Chromium browser...
python -m playwright install chromium
if errorlevel 1 ( echo ERROR: playwright install failed. & pause & exit /b 1 )

echo.
echo [3/4] Collecting paths...
for /f "tokens=*" %%i in ('python -c "import playwright, os; print(os.path.dirname(playwright.__file__))"') do set PW_PKG=%%i
set BROWSERS_SRC=%LOCALAPPDATA%\ms-playwright

echo   Playwright package : %PW_PKG%
echo   Browsers source    : %BROWSERS_SRC%

echo.
echo [4/4] Running PyInstaller...

pyinstaller --clean --noconfirm ^
    --onedir ^
    --windowed ^
    --name "AI-Test-Agent" ^
    --add-data "%PW_PKG%;playwright" ^
    --hidden-import=langchain_google_genai ^
    --hidden-import=langchain_core.messages ^
    --hidden-import=langchain_core.prompts ^
    --hidden-import=langchain_core.output_parsers ^
    --hidden-import=langgraph.graph ^
    --hidden-import=langgraph.checkpoint.memory ^
    --hidden-import=customtkinter ^
    --collect-all customtkinter ^
    --collect-all langchain_core ^
    --collect-all langgraph ^
    --collect-all langchain_google_genai ^
    main.py

if errorlevel 1 ( echo ERROR: PyInstaller build failed. & pause & exit /b 1 )

echo.
echo Copying Chromium into dist folder...

set BROWSERS_DST=dist\AI-Test-Agent\pw-browsers

if exist "%BROWSERS_SRC%" (
    for /d %%d in ("%BROWSERS_SRC%\chromium-*") do (
        echo   Copying %%~nxd ...
        xcopy /E /I /Y /Q "%%d" "%BROWSERS_DST%\%%~nxd\" > nul
    )
    if not exist "%BROWSERS_DST%" mkdir "%BROWSERS_DST%"
    echo. > "%BROWSERS_DST%\.installed_by_ai_agent"
    echo   Chromium copied successfully.
) else (
    echo   WARNING: Browsers not found at %BROWSERS_SRC%
    echo   App will download Chromium automatically on first run.
)

echo.
echo ============================================================
echo   BUILD COMPLETE
echo ============================================================
echo.
echo   EXE location : dist\AI-Test-Agent\AI-Test-Agent.exe
echo.
echo   To share: zip the dist\AI-Test-Agent\ folder.
echo   Recipient just unzips and double-clicks. No setup needed.
echo.
pause
