# Architecture

## Layers

```text
application.py
    Creates QApplication, single instance guard, CLI flags and the main window.

ui/
    main_window.py          Window, navigation, records, tray and shutdown.
    popup_controller.py     Selection, clipboard and OCR flows that end in the popup.
    settings_controller.py  Validates, saves and applies settings; hotkeys, undo, reset.
    popup.py                Frameless translation popup near the cursor.
    pages/translate_page.py Source and translation panes, recent translations.
    pages/records_page.py   History and words.
    pages/settings_page.py  Settings sections; every change is emitted immediately.
    record_list.py          Virtualized two-column list used by history and words.
    first_run.py            First start screen.
    language_picker.py      Searchable language list and the button that opens it.
    region_selector.py      Per-monitor OCR selection overlay.
    screen_capture.py       Scaling and inversion of the selected image for OCR.
    hotkey_dialog.py        Shortcut capture dialog.
    study_dialog.py         Saved word card mode.
    tasks.py                Background tasks and the signals they return through.
    widgets.py              Shared small widgets and line icons.
    theme.py                Light and dark palettes and the Qt stylesheet.

core/
    translator.py    Translation engines, fallback chain and response validation.
    storage.py       Validated JSON persistence with backups.
    langs.py         Language catalog, labels and search normalization.
    paths.py         Application data and asset paths.
    win32util.py     Global hotkeys, clipboard, monitor and window APIs.
    single_instance.py Named mutex based single instance guard.
    autostart.py     HKCU Run entry synchronization.
    tray.py          Native Win32 tray icon.
    tts.py           Windows SAPI speech through PowerShell.
    ocr.py           Windows OCR and Tesseract fallback for image files.
    sensitive.py     Detects passwords, cards, IDs and keys in copied text.
    updates.py       Reads the latest version number from GitHub.
    appinfo.py       Name, version and project addresses.
    powershell.py    Windows PowerShell launch with an absolute system path.
    secretbox.py     API key encryption with Windows DPAPI.
    textutil.py      Safe handling of external text for Qt, JSON and CSV.

i18n.py
    Small dependency-free catalog loader and translation helper.
```

## Threading

- Qt runs the UI on the main thread.
- Translation work runs in `QThreadPool` through `TranslateTask`.
- Selection capture runs in `QThreadPool` through `CaptureTask`.
- OCR image processing and recognition run in `QThreadPool` through `OCRTask`.
- The update check runs in `QThreadPool` through `UpdateTask`.
- Clipboard monitoring runs in a daemon thread and emits a Qt signal.
- TTS runs in a daemon thread and uses a Windows Job Object to clean up child
  processes when the application exits.
- Worker code never touches Qt widgets directly. Results return through Qt signals.

## Translation flow

1. The global hotkey listener runs in its own Win32 message thread.
2. The listener emits a Qt signal to the main thread.
3. A capture task sends Ctrl+C to the foreground window and reads the clipboard.
   Terminal windows receive Ctrl+Insert, because Ctrl+C would interrupt the
   running program when nothing is selected.
4. A translation task calls `core.translator.translate()` with a snapshot of the
   current settings.
5. The result returns to the main thread, is added to history and is rendered in
   the popup.

Text entered in the main window follows the same translation task path but writes
to the translation pane instead of the popup.

When the source language is detected automatically and the text is already in the
target language, `translate()` sends it to the second language instead. A target
chosen by hand for the current text is always used as chosen.

## OCR flow

1. The OCR hotkey closes the popup and takes a picture of every monitor.
2. Each monitor shows its own picture in its own overlay window. The selection is cut
   from that picture in physical pixels, so mixed scaling needs no conversion.
3. `screen_capture.py` writes the selection, an enlarged version and an inverted
   version to a temporary folder. Dark pictures try the inverted version first.
4. One PowerShell process passes the files to Windows OCR in order and stops at the
   first one that contains text. Tesseract is tried only if that fails.
5. The recognized text is translated in the popup that showed the progress.

## Clipboard flow

1. `ClipboardWatcher` polls the Windows clipboard sequence number.
2. Short text, URLs, the application's own writes and content marked as private by
   password managers are filtered.
3. Accepted text is passed to the Qt main thread through a signal.
4. If the text looks like a password, card number, IBAN, ID number or key and could
   leave the computer, the popup asks first and hides the text. Such a translation is
   not written to the history.
5. Other text is translated in the popup.

## Settings flow

`SettingsPage` has no save button. It emits each change to `SettingsController`, which
validates it, writes `config.json`, registers hotkeys and the autostart entry, and
restores the old value if any step fails. The page then reads all controls from the
stored settings again. The last change is kept in memory for undo.

## Update check

`updates.py` requests the latest release of this repository from the GitHub API at most
once a day, and only after the user agreed or pressed "Check now". It reads the version
number and ignores every address in the response. The application opens the release page
in the browser and never downloads a package itself.

## Data

Settings, history and saved words are stored as JSON under
`%LOCALAPPDATA%\QBTranslator\data`. Writes use a temporary file and atomic replace.
The previous file is kept as a `.bak` file. When records are deleted, the backup is
rewritten too, so deleted text does not stay on disk. Invalid settings fall back to defaults
instead of breaking startup.

## i18n

`core.langs` provides language names and labels for both Turkish and English.
UI strings live in `locales/tr.json` and `locales/en.json`. The interface language
is resolved from the `ui_language` setting or the Windows UI language. A language
change rebuilds the interface without a restart.

## Packaging

`build_tools/` contains the PyInstaller onedir and onefile specs, version metadata
and the PowerShell build script. The package is restricted to QtCore, QtGui and
QtWidgets. Unused Qt modules, QML, Quick, WebEngine, Multimedia, Network, SQL,
PrintSupport, software OpenGL helpers and development tooling are excluded.

The onedir package is the recommended distribution because it starts faster and
does not extract a runtime archive on every launch. The single-file portable build
is provided for convenience. Both packages run `--selftest` after building. An
Inno Setup installer is produced when Inno Setup 6 is available.

Release builds should be produced from a path without a personal username, ideally
by GitHub Actions. The build script copies documentation, security notes and
license files into the onedir package and writes SHA-256 checksums.
