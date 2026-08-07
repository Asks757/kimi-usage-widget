# -*- mode: python ; coding: utf-8 -*-

# 注意：ssl / email / urllib 相关模块不能排除（HTTPS 与响应头解析依赖它们）
EXCLUDES = [
    'unittest', 'doctest', 'pdb', 'pydoc',
    'multiprocessing', 'concurrent', 'asyncio',
    'xml', 'html', 'http.server', 'ftplib', 'smtplib',
    'imaplib', 'poplib', 'telnetlib', 'socketserver',
    'sqlite3', 'distutils', 'lib2to3',
    'turtle', 'turtledemo', 'tkinter.test',
    'pip', 'pkg_resources', 'setuptools', 'wheel',
    'PyInstaller', 'altgraph', 'pefile',
]

a = Analysis(
    ['kimi_usage_widget.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='KimiUsageWidget',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # onedir 下关闭 UPX：让 DLL 走内存映射而非解压进私有内存，常驻 RAM 更低
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='KimiUsageWidget',
)
