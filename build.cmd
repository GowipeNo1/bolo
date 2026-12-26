@echo off
rem Makes dist\Bolo-Setup.exe, which installs Bolo without Python. Only for whoever builds it.
rem It has its own environment, so that nothing else installed on this computer gets packed in.
rem The last step needs Inno Setup 6: winget install JRSoftware.InnoSetup --scope user
cd /d "%~dp0"
if not exist build\clean python -m venv build\clean || exit /b 1
build\clean\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt pyinstaller==6.21.0 || exit /b 1
build\clean\Scripts\python -m PyInstaller --noconfirm --onedir --windowed --name Bolo --icon bolo.ico --add-data "names.example.txt;." bolo.py || exit /b 1
for /f %%v in ('build\clean\Scripts\python -c "import about; print(about.VERSION)"') do set VERSION=%%v
set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
"%ISCC%" /Q /DVersion=%VERSION% setup.iss
