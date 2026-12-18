# -*- mode: python ; coding: utf-8 -*-
"""Spécification PyInstaller : exécutable portable Windows de Grabpool.

Construit un seul fichier Grabpool.exe qui contient l'application, l'interface
web, yt-dlp et gallery-dl. aria2c et ffmpeg restent des outils externes
(placés dans le PATH ou dans un dossier tools/ à côté de l'exécutable).
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

RACINE = Path(SPECPATH).resolve().parents[1]

datas = [(str(RACINE / "app" / "static"), "app/static")]
binaries = []
hiddenimports = []
for paquet in ("yt_dlp", "gallery_dl"):
    donnees, binaires, caches = collect_all(paquet)
    datas += donnees
    binaries += binaires
    hiddenimports += caches

a = Analysis(
    [str(RACINE / "packaging" / "windows" / "entree.py")],
    pathex=[str(RACINE)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "PIL"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Grabpool",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(RACINE / "assets" / "logo" / "logo.ico"),
)
