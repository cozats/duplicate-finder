from pathlib import Path
import os

root = Path(SPECPATH).parent
stage = Path(os.environ["DF_STAGE"])
name = "Duplicate Finder"

analysis = Analysis(
    [str(root / "backend/desktop.py")],
    pathex=[str(root / "backend")],
    binaries=[(str(stage / "FinderKit.dylib"), ".")],
    datas=[
        (str(root / "frontend/dist"), "web"),
        (str(stage / "Third-Party Notices.txt"), "."),
    ],
    hiddenimports=[
        "uvicorn.loops.asyncio", "uvicorn.protocols.http.h11_impl",
        "uvicorn.lifespan.off", "uvicorn.logging",
    ],
    excludes=["tkinter", "unittest", "pytest", "numpy", "setuptools", "pip"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [], exclude_binaries=True, name=name,
    debug=False, strip=False, upx=False, console=False, target_arch="arm64",
    argv_emulation=False, codesign_identity=None,
)
bundle = COLLECT(exe, analysis.binaries, analysis.datas, name=name, strip=False, upx=False)
app = BUNDLE(
    bundle, name=name + ".app", icon=str(stage / "DuplicateFinder.icns"),
    bundle_identifier="io.haveablast.DuplicateFinder", version="2.0.0",
    info_plist={
        "CFBundleVersion": "200",
        "NSPrincipalClass": "NSApplication",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.photography",
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSDesktopFolderUsageDescription": "Scan selected Desktop folders and move only the copies you confirm.",
        "NSDocumentsFolderUsageDescription": "Scan selected Documents folders and move only the copies you confirm.",
        "NSDownloadsFolderUsageDescription": "Scan selected Downloads folders and move only the copies you confirm.",
        "NSRemovableVolumesUsageDescription": "Scan selected external folders and move only the copies you confirm.",
        "NSNetworkVolumesUsageDescription": "Read the folders you select and move only confirmed copies.",
    },
)
