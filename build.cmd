@echo off
rem Makes dist\Bolo.exe, which needs no Python. Only for whoever builds it.
rem It has its own environment, so that nothing else installed on this computer gets packed in.
cd /d "%~dp0"
if not exist build\clean python -m venv build\clean || exit /b 1
build\clean\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller==6.21.0 || exit /b 1
build\clean\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --name Bolo --icon bolo.ico --add-data "names.example.txt;." bolo.py
