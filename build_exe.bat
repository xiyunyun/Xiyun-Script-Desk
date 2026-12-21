@echo off
setlocal
cd /d "%~dp0"

echo [XiyunScriptDesk] Building portable EXE with PyInstaller (--onedir --windowed)...
python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onedir ^
  --windowed ^
  --name XiyunScriptDesk ^
  --icon assets\app_icon.ico ^
  --add-data "assets\app_icon.ico;assets" ^
  --add-data "assets\app_icon.png;assets" ^
  --add-data "assets\author_avatar.png;assets" ^
  --hidden-import PySide6.QtSvg ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtPdfWidgets ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQuickWidgets ^
  --exclude-module PySide6.QtQuickControls2 ^
  --exclude-module PySide6.QtQuick3D ^
  --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtMultimediaWidgets ^
  --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.Qt3DRender ^
  --exclude-module PySide6.Qt3DInput ^
  --exclude-module PySide6.Qt3DLogic ^
  --exclude-module PySide6.Qt3DExtras ^
  --exclude-module PySide6.Qt3DAnimation ^
  --exclude-module PySide6.QtCharts ^
  --exclude-module PySide6.QtDataVisualization ^
  --exclude-module PySide6.QtGraphs ^
  --exclude-module PySide6.QtGraphsWidgets ^
  --exclude-module PySide6.QtBluetooth ^
  --exclude-module PySide6.QtNfc ^
  --exclude-module PySide6.QtPositioning ^
  --exclude-module PySide6.QtLocation ^
  --exclude-module PySide6.QtSensors ^
  --exclude-module PySide6.QtSerialPort ^
  --exclude-module PySide6.QtSerialBus ^
  --exclude-module PySide6.QtSql ^
  --exclude-module PySide6.QtTest ^
  --exclude-module PySide6.QtWebSockets ^
  --exclude-module PySide6.QtWebChannel ^
  --exclude-module PySide6.QtNetworkAuth ^
  --exclude-module PySide6.QtDesigner ^
  --exclude-module PySide6.QtHelp ^
  --exclude-module PySide6.QtRemoteObjects ^
  --exclude-module PySide6.QtScxml ^
  --exclude-module PySide6.QtStateMachine ^
  --exclude-module PySide6.QtTextToSpeech ^
  --exclude-module PySide6.QtVirtualKeyboard ^
  --exclude-module PySide6.QtHttpServer ^
  --exclude-module PySide6.QtSpatialAudio ^
  --exclude-module PySide6.QtAxContainer ^
  --exclude-module PySide6.QtConcurrent ^
  --exclude-module PySide6.QtDBus ^
  main.py

set BUILD_EXIT=%ERRORLEVEL%
if %BUILD_EXIT% neq 0 (
  echo [XiyunScriptDesk] Build FAILED with exit code %BUILD_EXIT%.
  exit /b %BUILD_EXIT%
)

echo [XiyunScriptDesk] Build succeeded: dist\XiyunScriptDesk\XiyunScriptDesk.exe
python -c "import ctypes; ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)" 2>nul
exit /b 0
