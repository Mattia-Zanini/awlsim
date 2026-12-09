# Awlsim - S7 compatible Programmable Logic Controller (PLC/SPS)

Awlsim is a free Step 7 compatible soft-PLC written in Python. It runs AWL/STL
programs and supports the FUP/FBD language, emulating S7-3xx (two accumulators)
and S7-4xx (four accumulators) CPUs. AWLSIM executes between a few ten thousand
and a few million instructions per second, depending on the machine.

It runs as a pure software simulator on any desktop, or it can control real I/O
through hardware modules (LinuxCNC, PiXtend, Raspberry Pi GPIO, PROFIBUS-DP).

* [Official Awlsim site](https://bues.ch/a/awlsim)
* [Main git repository](https://bues.ch/cgit/awlsim.git/)
* [Github / issue tracking / pull requests](https://github.com/mbuesch/awlsim)

The complete original README - directory layout, executables, hardware
modules, all environment variables and detailed build notes - is kept in
[README-old.md](README-old.md).

## What the software does

* Executes automation programs written in AWL/STL, with high compatibility to
  the S7 instruction set. Differences are documented in
  [COMPATIBILITY.md](COMPATIBILITY.md).
* Provides a graphical editor and runtime frontend, `awlsim-gui`, including a
  FUP/FBD editor.
* Ships a core server/client pair (`awlsim-server`, `awlsim-client`) so the PLC
  core can run on a different machine than the GUI.
* Provides the `awlsim-linuxcnc-hal` module to run the PLC inside LinuxCNC.
* Ships an extensive self-test suite (`awlsim-test`, see `tests/run.sh`).

## Documentation

* [Quick start tutorial](QUICK-START.md) - a small example in simulator mode.
* [FUP documentation](doc/fup/FUP.md) - the FUP language and editor.
* [Compatibility](COMPATIBILITY.md) - differences to real Step 7 hardware.
* [Development](DEVELOPMENT.md) - how to enhance and develop Awlsim.
* Example project: `examples/EXAMPLE.awlpro`.

## Dependencies

* [Python](https://python.org) 3.4 or later
* [PySide 6](https://wiki.qt.io/Qt_for_Python) or
  [PyQt 6](https://www.riverbankcomputing.com/software/pyqt/)
* [CFFI](http://cffi.readthedocs.org/)
* [Cython](https://cython.org/) - optional, only for the accelerated build

## Install

The commands below install Awlsim into the active Python environment. Clone the
repository and fetch the submodules first:

<pre>
git clone https://github.com/Mattia-Zanini/awlsim.git
cd awlsim
./maintenance/update-submodules
</pre>

Awlsim can also be run directly from the source directory without installing
anything: `./awlsim-gui`, `./awlsim-server`, `./awlsim-client` and so on.

### macOS

PySide6 is recommended here: it is the official Qt for Python binding and is
licensed under the LGPL, while PyQt6 is GPL-or-commercial only. Awlsim supports
both; if both are installed, select PySide6 with `AWLSIM_GUI=pyside`.

<pre>
pip install --upgrade PySide6 cffi Cython setuptools wheel

# Accelerated build (Cython modules)
AWLSIM_CYTHON_BUILD=1 pip install -e ~/Documents/GitHub/awlsim

# Pure Python build (no Cython modules)
AWLSIM_CYTHON_BUILD=0 pip install -e ~/Documents/GitHub/awlsim
</pre>

Then start the GUI with `awlsim-gui`.

### Linux (Debian, Ubuntu, Raspbian, PiLC)

The simplest way is the package build:

<pre>
sudo ./maintenance/deb-dependencies-install.sh   # install all dependencies
debuild -uc -us                                  # build the .deb packages
sudo ./maintenance/deb-install.sh ..             # install or upgrade them
</pre>

Alternatively, install into a virtual environment:

<pre>
pip install --upgrade PyQt6 cffi Cython setuptools wheel
AWLSIM_CYTHON_BUILD=1 pip install .
</pre>

For PiLC (the Raspberry Pi PLC) see the
[PiLC documentation](https://bues.ch/a/pilc).

### Windows

Install the dependencies by running `maintenance\win-install-dependencies.cmd`
(double click). Then install Awlsim with:

<pre>
pip install .
</pre>

The Cython build is disabled by default on Windows, so no compiler is needed;
set `AWLSIM_CYTHON_BUILD=1` to enable it. Prebuilt standalone packages are
available on the [official Awlsim site](https://bues.ch/a/awlsim); they are
started with `awlsim.cmd`, or with `awlsim-win.cmd` in a source checkout.

## Building a wheel

<pre>
AWLSIM_CYTHON_BUILD=1 python3 -m pip wheel --no-deps --wheel-dir dist .
</pre>

The wheel is written to `dist/`. The helper scripts `./maintenance/build.sh`
and `./maintenance/build-noopt.sh` (fast, unoptimized development build) are
also available. See [README-old.md](README-old.md) for all build environment
variables and build details.

## License

Copyright (C) Michael Büsch / et al.

Awlsim is Open Source Free Software licensed under the GNU General Public
License v2+. It is free of charge; you are encouraged to improve it and
contribute your changes back to the community. See [COPYING.txt](COPYING.txt).
