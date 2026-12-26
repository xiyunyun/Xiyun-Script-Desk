@echo off
setlocal
cd /d "%~dp0"

echo [XiyunScriptDesk] Building portable EXE with PyInstaller (--onedir --windowed)...
python -m PyInstaller --noconfirm --clean XiyunScriptDesk.spec

set BUILD_EXIT=%ERRORLEVEL%
if %BUILD_EXIT% neq 0 (
  echo [XiyunScriptDesk] Build FAILED with exit code %BUILD_EXIT%.
  exit /b %BUILD_EXIT%
)

echo [XiyunScriptDesk] Build succeeded: dist\XiyunScriptDesk\XiyunScriptDesk.exe
python -c "import ctypes; ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)" 2>nul
exit /b 0
