# PyInstaller spec: two executables sharing one folder (build/dist/BTCPuzzle/).
#   BTCPuzzle.exe      desktop app (windowed, PySide6)
#   btcpuzzle-cli.exe  the command-line tool; the app runs every search through it
# Build with packaging/build.ps1 rather than calling PyInstaller directly.
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

HERE = Path(SPECPATH)
ROOT = HERE.parent
ICON = str(ROOT / "build" / "btcpuzzle.ico")
# Address of the feedback relay (git-ignored, see "Feedback form" in README.md). Optional:
# without it the app's message form says that it is not configured.
FEEDBACK = ROOT / "btcpuzzle" / "feedback.json"
# Simplified -> Traditional Chinese dictionaries, used by both programs (see btcpuzzle/i18n.py).
OPENCC = collect_data_files("opencc")

cli = Analysis(
    [str(HERE / "cli_entry.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "btcpuzzle" / "kernels"), "btcpuzzle/kernels"), *OPENCC],
    hiddenimports=["btcpuzzle.brute_cpu", "btcpuzzle.brute_gpu", "btcpuzzle.kangaroo", "btcpuzzle.chain", "opencc"],  # imported lazily
    excludes=["PySide6", "shiboken6", "tkinter"],
)
gui = Analysis(
    [str(HERE / "gui_entry.py")],
    pathex=[str(ROOT)],
    datas=[*OPENCC, (str(ROOT / "btcpuzzle" / "gui" / "assets"), "btcpuzzle/gui/assets"),
           *([(str(FEEDBACK), "btcpuzzle")] if FEEDBACK.exists() else [])],
    hiddenimports=["opencc"],
    excludes=["numpy", "pyopencl", "tkinter"],
)


# Parts of Qt that PySide6's hooks pull in but this widgets-only app never uses (~45 MB):
# software OpenGL, QML/Quick (+ virtual keyboard), PDF, networking, and the translations
# other than the app's languages (Qt's own dialog buttons: Yes / No ...).
UNUSED_QT = ("opengl32sw.dll", "qt6pdf", "qpdf.dll", "qt6qml", "qt6quick", "qt6virtualkeyboard",
             "qtvirtualkeyboardplugin", "qt6network", "qtnetwork.pyd", "plugins\\tls\\",
             "plugins\\networkinformation\\")


def keep(entry):
    dest = entry[0].replace("/", "\\").lower()
    if "pyside6\\translations\\" in dest:
        return dest.endswith(tuple(f"{name}_{lang}.qm" for name in ("qtbase", "qt")
                                   for lang in ("zh_cn", "zh_tw", "fr")))
    return not any(part in dest for part in UNUSED_QT)


gui.binaries = [b for b in gui.binaries if keep(b)]
gui.datas = [d for d in gui.datas if keep(d)]

cli_exe = EXE(PYZ(cli.pure), cli.scripts, [], exclude_binaries=True, name="btcpuzzle-cli",
              console=True, icon=ICON)
gui_exe = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="BTCPuzzle",
              console=False, icon=ICON)

coll = COLLECT(gui_exe, gui.binaries, gui.datas,
               cli_exe, cli.binaries, cli.datas,
               name="BTCPuzzle")
