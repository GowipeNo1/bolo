@echo off
rem Double-click to start Bolo. The first time, this installs the two packages it needs.
cd /d "%~dp0"
python -c "import sarvamai, comtypes" 2>nul || python -m pip install -r requirements.txt || (pause & exit /b 1)
start "" pythonw bolo.py
