@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import business_assistant,streamlit,langgraph,openpyxl,docx,pptx,reportlab"
if errorlevel 1 (
    echo Dependencies required. Internet access may be needed.
    choice /M "Install dependencies"
    if errorlevel 2 goto end
    ".venv\Scripts\python.exe" -m pip install ".[ui,dev]"
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1
if errorlevel 1 goto fail
goto end
:fail
echo Installation or launch failed. Check Python 3.12 and the error above.
:end
pause
