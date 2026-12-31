# Napoleonic & Warband - Decompiler

Edit the scripts and data of Mount & Blade: Warband modules, including **Napoleonic Wars**, **NW-based mods** and **Native**. The decompiler converts compiled TXT tables to editable Python data. It then rebuilds each table in memory and checks it against the original before you start editing. You can also open a single file such as a server patch’s `scripts.txt`.

**[Download for Windows x64](https://github.com/AnokiMudWizard/Napoleonic-Warband-Decompiler/releases/latest/download/Napoleonic-Warband-Decompiler-win-x64.exe)** · [Release notes and SHA-256](https://github.com/AnokiMudWizard/Napoleonic-Warband-Decompiler/releases/latest) · [Run from source](#run-from-source)

The portable Windows launcher in version 1.1.0 opens in English and includes a French interface option. It requires no separate Python installation.

Prefer to run the Python files directly? [Download the source edition for Windows](https://github.com/AnokiMudWizard/Napoleonic-Warband-Decompiler/releases/latest/download/Napoleonic-Warband-Decompiler-source.zip), extract the whole folder and double-click **Launch.bat**. This option requires [Python, Tk and Pillow](#run-from-source).

![Napoleonic & Warband - Decompiler launcher with input, Python project and TXT output folders](docs/launcher.png)

## First run

1. Open `Napoleonic-Warband-Decompiler-win-x64.exe` from the release. A local build is named `Napoleonic & Warband - Decompiler.exe`. The launcher looks for Napoleonic Wars in your Steam libraries.
2. Under **Module or patch**, choose the module folder containing `scripts.txt`, or select a single TXT file with its original Warband filename. A complete module provides more names for resolving references.
3. Choose a new **Python project** folder outside the input folder. Click **Decompile and verify**. The app reads back the generated Python data, rebuilds each table in memory and compares SHA-256 hashes against the input.
4. Click **Open result**. Keep the whole project together and make a backup before editing.
5. After editing, click **Verify** to see which tables differ. To reopen a project later, choose **Existing…**.
6. Choose a new **TXT output** folder and click **Rebuild**. Review the changed files before testing them in a separate copy of the complete module.

The app never installs the rebuilt files. A folder of reconstructed TXT files alone cannot run as a game module.

## What makes NW different?

Napoleonic Wars can store a script call as a plain number, including zero for the first script. Native typically tags the number with its type. The decompiler reads both forms and uses the operation and argument position to resolve references. An ambiguous reference keeps its numeric value.

| Profile | Script targets found in the selected files |
| --- | --- |
| NW | Direct indices |
| Native | Indices with type tag 13 |
| Mixed | Both encodings |
| Unknown | No conclusive calls |

The profile describes the observed encoding. It cannot identify a mod by name.

## Make a small edit

To try an edit on a copy, append this tuple to the `scripts` list in `module_scripts.py`, just before the closing `]`.

```python
('test_counter', [
    (assign, ':local_0', 2),
    (val_add, ':local_0', 1),
    (assign, reg1, ':local_0'),
]),
```

Calling `(call_script, 'script_test_counter'),` in an operation block writes 3 to register 1. Choose a test location where changing that register is safe.

For a text edit, keep the first field of a tuple in `module_strings.py` and edit the second field. Project files use UTF-8. Rebuilt TXT files retain their original encoding, so new characters must be representable in that encoding.

**Keep existing records in order.** Add new entries at the end. Moving or renaming an entry cannot automatically fix numeric references that are indistinguishable from constants.

## Project files

| Path | Purpose |
| --- | --- |
| `module_*.py` | Editable lists and tuples. The header describes each field. Numbered comments show entry positions. |
| `wb_symbols.py` | Operation, register and event names for your editor. The compiler uses its built-in dictionary. Numeric opcodes are also accepted. |
| `warband.json` | Original encodings, hashes, table counts, profile and formatting information. |
| `layout/` | Compressed separators for byte-for-byte reconstruction of unchanged tables. |

The reader parses a restricted Python syntax without executing project code. Each file contains one list assignment. Supported values include tuples, lists, literals, known symbols and bitwise OR expressions. Python function calls, loops, generators and extra imports are unsupported.

Global variables use `$name`, local variables use `:local_N` and quick strings use `@text`. Use existing names or add corresponding entries to the relevant tables. The `raw:` and `tag:` prefixes preserve exceptions to the detected profile.

## Supported tables

The app recognizes 30 tables. The names below omit the `.txt` extension.

| Group | Tables |
| --- | --- |
| Scripts and events | scripts, mission_templates, triggers, simple_triggers, presentations, menus, conversation, tableau_materials |
| World and objects | item_kinds1, scene_props, scenes, map_icons, parties, party_templates, factions, quests |
| Characters | troops, skills, skins, actions |
| Resource references | meshes, particle_systems, music, sounds, postfx |
| Text and identifiers | strings, quick_strings, info_pages, variables, dialog_states |

## Limits

- Use the included compiler to rebuild projects. Some structures retain extra compiled fields and may differ from the original TaleWorlds Module System.
- Compilation discards information such as local variable names, comments, macros and the author’s original expressions. Those details cannot be recovered reliably.
- The app verifies unchanged tables by SHA-256. It writes edited tables in standard formatting and reads them back. A successful check alone cannot establish gameplay correctness.
- Compiler tracking files, configuration, binary scenes, shaders, game assets and additional mod-specific formats fall outside these 30 tables. Use only material you have permission to work with and share.

## Run from source

Use Python 3.10 or later. The command-line tools use only the Python standard library.

The graphical launcher uses Tk and Pillow 11.3.0 to render its artwork. Install Python with Tcl/Tk support and run the following commands from the repository root. Keep the `assets/` directory and `opcodes.json` alongside `warband.py`.

```powershell
python -m pip install "Pillow==11.3.0"
python -B warband.py
```

On Windows, **Launch.bat** checks these prerequisites and opens the same interface using your local `python` command on PATH. It does not install packages or download files. Leave the console open while the launcher is running.

For command-line use, replace the sample paths with your own. Choose new directories for the Python project and rebuilt files.

```powershell
python -B warband.py decompile "D:\Modules\My Mod" "D:\Work\Project"
python -B warband.py verify "D:\Work\Project"
python -B warband.py rebuild "D:\Work\Project" "D:\Work\Rebuilt"
python -B -m unittest -v
```

The Windows executable accepts the same commands. Use `--report new-file.json` to capture a result when running without a console. Exit code 0 means success, 1 means `verify` detected changes, and 2 means a processing error.

## Verification and builds

The bundled `opcodes.json` contains numeric API mappings derived from the [official NW 1.210 Module System](https://download.taleworlds.com/mb_warband_napoleonic_wars_source_1210.zip). To reproduce the dictionary, use `python -B make_catalog.py archive.zip`. The generator checks the archive hash and reads the headers without executing code from the archive.

Use `python -B check_nw.py archive.zip NW-project` to compare script names, operation codes, argument counts and call targets against the official sources. The Windows test harness runs the trusted executable on isolated copies of your own input files.

```powershell
python -B validate_release.py "D:\Tools\Napoleonic & Warband - Decompiler.exe" "D:\Work\NewTest" archive.zip "NW=D:\Modules\Napoleonic Wars" "NWE=D:\Modules\Napoleonic Wars Extended" "Native=D:\Modules\Native" "Patch=D:\Patch\scripts.txt"
```

### Build the Windows executable

Use 64-bit Python 3.12.10 with Tcl/Tk, Pillow 11.3.0 and PyInstaller 6.22.2. Run the commands in PowerShell from the repository root. PyInstaller writes its spec file there so the relative asset paths resolve correctly.

```powershell
python -m pip install "Pillow==11.3.0" "PyInstaller==6.22.2"
$tempBuild = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
python -B -m PyInstaller --name "Napoleonic & Warband - Decompiler" --onefile --windowed --noupx --clean --icon "assets/launcher.ico" --version-file version_info.py --add-data "opcodes.json:." --add-data "assets:assets" --exclude-module numpy --distpath "$tempBuild\dist" --workpath "$tempBuild\temp" warband.py
Get-FileHash -Algorithm SHA256 -LiteralPath "$tempBuild\dist\Napoleonic & Warband - Decompiler.exe"
```

The executable includes the launcher artwork, the icon from `assets/launcher.ico` and the opcode dictionary. PyInstaller reads the Windows version metadata from `version_info.py`.

Napoleonic & Warband - Decompiler is an independent tool. This repository includes no game modules, third-party decompiler source code or game assets.
