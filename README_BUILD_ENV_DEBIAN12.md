# FreeCAD Build Environment (Debian 12)

This guide is written for a first-time FreeCAD source developer.

## 1) Install Build Dependencies

From the FreeCAD repo root:

```bash
cd /path/to/FreeCAD
sudo bash tools/dev/setup-debian12-build-env.sh
```

If `sudo` prompts for a password, use your Linux account password.

## 2) Pull Submodules

```bash
git submodule update --init --recursive
```

Run this once after clone, and again after upstream updates if requested.

## 3) Configure Build Directory

FreeCAD already ships CMake presets. Use the release preset first:

```bash
mkdir -p "${HOME}/tmp/freecad-cmake"
export TMPDIR="${HOME}/tmp/freecad-cmake"
cmake --preset release
```

This creates:

- `build/release/`

## 4) Build

```bash
cmake --build build/release -j$(nproc)
```

If you want lower CPU usage, replace `$(nproc)` with a smaller number (example: `-j6`).

## 5) Run Built FreeCAD

```bash
./build/release/bin/FreeCAD
```

CLI only:

```bash
./build/release/bin/FreeCADCmd
```

## 6) Daily Edit/Build Loop

After editing C++:

```bash
export TMPDIR="${HOME}/tmp/freecad-cmake"
cmake --build build/release -j$(nproc)
./build/release/bin/FreeCAD
```

## 7) Update Source Later

```bash
git pull --rebase
git submodule update --init --recursive
cmake --build build/release -j$(nproc)
```

If CMake files changed significantly:

```bash
cmake --preset release
cmake --build build/release -j$(nproc)
```

## 8) VS Code Workflow (Recommended)

Install VS Code extensions:

- `C/C++` (Microsoft)
- `CMake Tools` (Microsoft)

Then:

1. Open folder `FreeCAD`.
2. `Ctrl+Shift+P` -> `CMake: Select Configure Preset` -> `release`.
3. `Ctrl+Shift+P` -> `CMake: Configure`.
4. `Ctrl+Shift+P` -> `CMake: Build`.
5. Run `build/release/bin/FreeCAD` from terminal.

## 9) Common First-Time Errors

- `ninja: command not found`
  - install deps script again
- missing Qt/PySide/OCCT headers
  - install deps script again and re-run configure
- `Could not find ... pybind11Config.cmake`
  - `sudo apt-get install -y pybind11-dev python3-pybind11`
- configure stalls at `Checking for connection to GitHub...`
  - ensure `libfmt-dev` is installed, then re-run configure
- `No space left on device` while compiling CMake checks
  - set `TMPDIR` to a directory under `/home` as shown above
- permission denied while installing packages
  - use `sudo`

## 10) Files You Should Know

- Environment setup script:
  - `tools/dev/setup-debian12-build-env.sh`
- Ordinate-dimension implementation notes:
  - `README_TECHDRAW_ORDINATE.md`
