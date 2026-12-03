# PyInstaller spec for the RuleGate GR desktop app (one-folder build).
#   poetry run pyinstaller --noconfirm --clean installer/RuleGateGR.spec
# Output: dist/RuleGateGR/RuleGateGR.exe (+ RuleGateGR-cli.exe for the terminal)
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

block_cipher = None
REPO = str(Path(SPECPATH).resolve().parent)  # the package is installed editable; put the repo root on the path
VERSION_FILE = str(Path(SPECPATH) / "version_info.txt")  # company / copyright in the exe properties

pw_datas, pw_binaries, pw_hidden = collect_all("playwright")      # includes the Node driver
rg_datas, rg_binaries, rg_hidden = collect_all("rulegate_gr")     # rules.yaml, axe, lists

common = dict(
    pathex=[REPO],
    binaries=pw_binaries + rg_binaries,
    datas=pw_datas + rg_datas,
    hiddenimports=pw_hidden + rg_hidden + ["yaml", "tkinter", "tkinter.ttk", "tkinter.filedialog",
                                           "tkinter.messagebox", "tkinter.scrolledtext"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["pytest", "PyInstaller"],
    cipher=block_cipher,
    noarchive=False,
)

gui_a = Analysis(["gui_entry.py"], **common)
cli_a = Analysis(["cli_entry.py"], **common)
MERGE((gui_a, "RuleGateGR", "RuleGateGR"), (cli_a, "RuleGateGR-cli", "RuleGateGR-cli"))

gui_pyz = PYZ(gui_a.pure, gui_a.zipped_data, cipher=block_cipher)
gui_exe = EXE(gui_pyz, gui_a.scripts, [], exclude_binaries=True, name="RuleGateGR", debug=False,
              bootloader_ignore_signals=False, strip=False, upx=False, console=False, version=VERSION_FILE)

cli_pyz = PYZ(cli_a.pure, cli_a.zipped_data, cipher=block_cipher)
cli_exe = EXE(cli_pyz, cli_a.scripts, [], exclude_binaries=True, name="RuleGateGR-cli", debug=False,
              bootloader_ignore_signals=False, strip=False, upx=False, console=True, version=VERSION_FILE)

coll = COLLECT(gui_exe, gui_a.binaries, gui_a.zipfiles, gui_a.datas,
               cli_exe, cli_a.binaries, cli_a.zipfiles, cli_a.datas,
               strip=False, upx=False, name="RuleGateGR")
