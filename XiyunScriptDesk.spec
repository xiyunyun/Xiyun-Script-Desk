# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/app_icon.ico', 'assets'), ('assets/app_icon.png', 'assets'), ('assets/author_avatar.png', 'assets')],
    hiddenimports=['PySide6.QtSvg'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick',
        'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuickControls2', 'PySide6.QtQuick3D',
        'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
        'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DExtras', 'PySide6.Qt3DAnimation',
        'PySide6.QtCharts', 'PySide6.QtDataVisualization', 'PySide6.QtGraphs', 'PySide6.QtGraphsWidgets',
        'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtPositioning', 'PySide6.QtLocation',
        'PySide6.QtSensors', 'PySide6.QtSerialPort', 'PySide6.QtSerialBus',
        'PySide6.QtSql', 'PySide6.QtTest',
        'PySide6.QtWebSockets', 'PySide6.QtWebChannel', 'PySide6.QtNetworkAuth',
        'PySide6.QtNetwork', 'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets',
        'PySide6.QtDesigner', 'PySide6.QtHelp', 'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtStateMachine',
        'PySide6.QtTextToSpeech', 'PySide6.QtVirtualKeyboard', 'PySide6.QtHttpServer', 'PySide6.QtSpatialAudio',
        'PySide6.QtAxContainer', 'PySide6.QtConcurrent', 'PySide6.QtDBus',
        'PIL.AvifImagePlugin', 'PIL.ImageCms', 'PIL.ImageMath', 'PIL.ImageTk',
        'tkinter',
    ],
    noarchive=False,
    optimize=0,
)

# Tier 1 + Tier 2 build slimming: prune unused Qt/Pillow binaries, plugins, and translations.
_KEEP_PLATFORMS = {'qwindows.dll'}
_KEEP_IMAGEFORMATS = {'qjpeg.dll', 'qwebp.dll', 'qgif.dll', 'qico.dll', 'qsvg.dll'}
_KEEP_TRANSLATIONS = {'qtbase_zh_cn.qm', 'qtbase_ja.qm'}

_PRUNE_EXACT_BINARIES = {
    'pyside6/opengl32sw.dll',
    'pyside6/qt6quick.dll',
    'pyside6/qt6qml.dll',
    'pyside6/qt6qmlmodels.dll',
    'pyside6/qt6qmlmeta.dll',
    'pyside6/qt6qmlworkerscript.dll',
    'pyside6/qt6virtualkeyboard.dll',
    'pyside6/qt6opengl.dll',
    'pyside6/qt6pdf.dll',
    'pyside6/qt6network.dll',
    'pyside6/qtnetwork.pyd',
}

_PRUNE_DIR_PREFIXES = (
    'pyside6/plugins/platforminputcontexts/',
    'pyside6/plugins/generic/',
    'pyside6/plugins/tls/',
    'pyside6/plugins/networkinformation/',
)

_PRUNE_PIL_STEMS = ('_avif', '_imagingcms', '_imagingmath', '_imagingtk')


def _norm_dest(dest):
    norm = dest.replace('\\', '/').lower()
    if norm.startswith('./'):
        norm = norm[2:]
    return norm


def _should_prune_binary(dest):
    norm = _norm_dest(dest)
    if norm in _PRUNE_EXACT_BINARIES:
        return True
    if norm.startswith(_PRUNE_DIR_PREFIXES):
        return True
    if norm.startswith('pyside6/plugins/platforms/'):
        return norm.rsplit('/', 1)[-1] not in _KEEP_PLATFORMS
    if norm.startswith('pyside6/plugins/imageformats/'):
        return norm.rsplit('/', 1)[-1] not in _KEEP_IMAGEFORMATS
    if norm.startswith('pil/'):
        base = norm.rsplit('/', 1)[-1]
        for stem in _PRUNE_PIL_STEMS:
            if base == stem or base.startswith(stem + '.'):
                return True
    return False


def _should_prune_entry(dest):
    norm = _norm_dest(dest)
    if norm.startswith('pyside6/translations/'):
        return norm.rsplit('/', 1)[-1] not in _KEEP_TRANSLATIONS
    return _should_prune_binary(dest)


_orig_bin_len = len(a.binaries)
_orig_data_len = len(a.datas)
a.binaries = [entry for entry in a.binaries if not _should_prune_entry(entry[0])]
a.datas = [entry for entry in a.datas if not _should_prune_entry(entry[0])]
print(
    f'[XiyunScriptDesk] Pruned {_orig_bin_len - len(a.binaries)} unused binaries '
    f'and {_orig_data_len - len(a.datas)} unused data files.'
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='XiyunScriptDesk',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app_icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='XiyunScriptDesk',
)
