# QBTranslator

**Version 2.2.0. A fast, local-first Windows desktop translator built with PySide6.**

QBTranslator translates text selected in any application with a global shortcut and
shows the result beside the cursor. It can also read a screen region with OCR and
translate the recognized text. History and saved words stay on the local computer.

[Features](#features) | [Installation](#installation) | [Source setup](#running-from-source) | [Building](#building) | [Privacy](#privacy-and-security) | [License](#license)

![QBTranslator main window](docs/images/main-window.png)

| Popup next to the cursor | Dark theme |
|---|---|
| ![Translation popup](docs/images/popup.png) | ![Main window in the dark theme](docs/images/main-window-dark.png) |

## Features

### Translation

- Select text in any application and press `Ctrl+Alt+T`. The translation opens in a
  small popup next to the cursor.
- Copy, listen to or save the translation from the popup, change its language, or
  translate it back.
- Text that is already in your target language is translated into your second language.
- The main window translates typed or pasted text with `Ctrl+Enter`.
- Google Translate is the default engine. MyMemory, LibreTranslate, Lingva and
  OpenAI-compatible LLMs such as Ollama or LM Studio can be selected in Settings.
- Backup engines can be tried when the selected engine fails. This is off by default.

### Screen translation

- Press `Ctrl+Alt+O`, select an area of the screen and read the translation in the popup.
  Turn the feature on in Settings first.
- Windows OCR reads the text on your computer. Tesseract is used as a backup if it is
  installed.
- Small and dark text is enlarged and inverted before recognition.

### History and words

- Searchable history and word list. Search ignores accents and letter case.
- Export words as CSV or study them with cards.
- The number of history records is limited, and history can be deleted in one step.

### Privacy controls

- Settings show which server each engine sends your text to.
- **Local only** blocks every engine that does not run on your computer.
- Clipboard monitoring is off by default. When it is on, copied text that looks like a
  password, card number, IBAN, ID number or key is not sent until you confirm.

### Windows integration

- Light and dark theme, following Windows by default.
- Turkish and English interface.
- System tray icon, optional start with Windows and a single running instance.
- Shortcuts can be changed. A shortcut used by another application is refused and the old
  one stays active.
- Settings are saved as soon as you change them, and the last change can be undone.

## Requirements

- Windows 10 or Windows 11, 64-bit
- Python 3.11 or newer when running from source
- PySide6 6.10 or newer
- Internet access for online translation engines
- A Windows OCR language pack for OCR. Tesseract is an optional fallback.

The release builds do not require Python or PySide6 to be installed.

## Installation

Download the latest release from the
[Releases](../../releases) page.

| Package | Recommended use |
|---|---|
| `QBTranslator-Setup-<version>.exe` | Per-user installer, no administrator rights required |
| `QBTranslator-<version>-windows-x64.zip` | Onedir package, fastest startup and lowest runtime memory |
| `QBTranslator-Portable-<version>.exe` | Single-file portable build, slightly slower first start |

The installer places the application under `%LOCALAPPDATA%\Programs\QBTranslator`.
The onedir package can be extracted anywhere. The portable executable runs directly.

On the first start, QBTranslator asks for your languages and engine. It does not start
with Windows or check for updates unless you turn these on.

OCR needs the relevant Windows OCR language pack. Install Tesseract separately only if
the Windows OCR engine is unavailable.

## Running from source

```powershell
cd C:\path\to\QBTranslator
python -m pip install -e ".[dev]"
python -m qbtranslator
```

From a source checkout without installing the package:

```powershell
python run.py
```

For a temporary data directory during development:

```powershell
$env:QB_DATA_DIR = "$env:TEMP\qbtranslator-dev"
python run.py
```

## Command line

```text
--background, --minimized   Start hidden in the system tray
--quit                      Quit a running background instance
--selftest                  Run Qt, asset, import and mocked translation checks
```

## Building

The packaging configuration is intentionally minimal. Only QtCore, QtGui, QtWidgets
and the required platform and image plugins are included. QML, Quick, WebEngine,
Multimedia, Network, SQL, PrintSupport, OpenGL helpers and development tooling are
excluded. UPX is disabled to preserve startup speed and avoid antivirus false positives.

```powershell
python -m pip install pyinstaller==6.20.0
powershell -ExecutionPolicy Bypass -File build_tools\build.ps1
```

Artifacts are written to `release/`:

- `QBTranslator-<version>-windows-x64.zip` (onedir, recommended)
- `QBTranslator-Portable-<version>.exe` (single file)
- `QBTranslator-Setup-<version>.exe` when Inno Setup 6 is installed
- `SHA256SUMS.txt`

The build script runs `--selftest` against both packaged variants.

## Development

```powershell
python -m pytest
python -m ruff check src tests
python -m compileall -q src tests
```

The tests run without internet access. OCR and hotkey integration tests need a real
Windows system and are skipped under Wine.

## Project structure

```text
src/qbtranslator/
  application.py       Application lifecycle, CLI and single instance
  i18n.py              Locale catalog loader
  core/                Translation, storage, OCR, Windows APIs and tray
  ui/                  Main window, pages, popup, dialogs and theme
  locales/             Turkish and English catalogs
  assets/              Application icon and checkbox asset

build_tools/           PyInstaller specs, version metadata and build script
docs/                  Architecture, feature parity and roadmap
tests/                 Automated tests
```

## Performance and footprint

The release build is deliberately restricted to the Qt modules used by the
application. Typical measurements for version 2.2.0:

| Artifact | Size |
|---|---:|
| Onedir directory | about 60.7 MB |
| Onedir ZIP | about 24.6 MB |
| Portable single file | about 24.5 MB |

The onedir package is recommended: it starts faster and uses less temporary disk
I/O than the single-file build. The single-file build extracts its runtime to a
temporary directory on launch, so its first start is slightly slower.

## Privacy and security

- No telemetry, analytics or background uploads are included.
- Translated text is sent only to the engine selected in Settings. If backup
  engines are enabled, it is also sent to MyMemory, Lingva, LibreTranslate and
  Google in turn after an error. Turn on Local only to rule this out.
- Clipboard monitoring skips content that password managers mark as private and asks
  before sending text that looks like private data. The check runs on your computer.
  It recognizes common formats and can miss some.
- The update check is optional. It reads the latest version number from the GitHub API
  once a day. GitHub sees your IP address, as with any web request. Nothing is
  downloaded or installed automatically.
- History, saved words, window state and settings remain under
  `%LOCALAPPDATA%\QBTranslator\data`, unless `QB_DATA_DIR` overrides the location.
- API keys are encrypted with Windows DPAPI in the local `config.json`. They can
  only be read by the same Windows account on the same computer.
- API keys are never sent over plain HTTP to internet hosts and are never forwarded
  to another server through a redirect.
- The application does not bundle Google, MyMemory, LibreTranslate, Lingva or LLM
  services. Their terms and privacy policies apply when you use them.
- Release binaries are unsigned. Verify the SHA-256 hashes published with each
  release if you need integrity confirmation.

Please report security issues privately as described in [SECURITY.md](SECURITY.md).

## Documentation

- [Architecture](docs/architecture.md)
- [Feature parity](docs/feature-parity.md)
- [Roadmap](docs/roadmap.md)
- [Release guide](RELEASING.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## License

MIT. See [LICENSE](LICENSE).

PySide6 and Qt are distributed under their respective licenses. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the files under `LICENSES/`.
