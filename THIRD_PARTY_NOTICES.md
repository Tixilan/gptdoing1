# Third-party software

Desktop Clock uses Python, PySide6 Essentials, Shiboken6 and the Qt libraries, and tzdata. PyInstaller builds the distribution; Pillow processes the bundled artwork at build time only. The application itself has no open-source license grant; existing project rights are retained.

Qt for Python / PySide6 and Shiboken6 are distributed under their applicable LGPL-3.0/GPL license terms and exceptions. The ZIP contains dynamically loaded Qt libraries and accompanying license texts in `third-party-licenses`. Recipients may replace the bundled LGPL libraries with compatible modified versions, and may reverse engineer for debugging those modifications as permitted by their licenses. No application restriction overrides those rights.

Qt source and corresponding release sources: https://download.qt.io/official_releases/QtForPython/ and https://download.qt.io/official_releases/qt/ . Qt licensing information: https://www.qt.io/licensing/ . The precise installed distribution versions are recorded in `DEPENDENCIES.txt`.

Python license: https://docs.python.org/3/license.html . tzdata uses IANA time zone data, predominantly public domain; its package license text is included. PyInstaller's bootloader exception permits distribution of built applications: https://pyinstaller.org/en/stable/license.html . Pillow license: https://pillow.readthedocs.io/en/stable/about.html#license .

The reminder WAV is synthesized by this project. The mascot illustration is the supplied project artwork; only a locally re-encoded metadata-free derivative is distributed. The original local file is excluded from the source publishing allowlist.
