# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [2.2.0] - 2026-12-24

### Added

- New interface for the main window, popup and settings. The source text is always on a
  neutral background and the translation on a teal one
- Light and dark theme. The default follows Windows
- Second language: text that is already in the target language is translated into it
- Local only: engines that do not run on this computer are blocked, including backups and
  Ollama cloud models
- Copied text that looks like a password, card number, IBAN, ID number or key is hidden
  and is not sent until the user confirms. It is not written to the history
- First start screen for languages, engine, autostart and update check
- Optional update check, at most once a day. It opens the release page and downloads
  nothing
- Settings show which server each engine sends text to
- Undo for the last settings change
- A message next to the cursor when no selected text could be read

### Changed

- Start with Windows is off by default for new installations. Existing settings are kept
- Settings are saved as soon as they are changed
- The interface language changes without a restart
- Opening a history record no longer changes the default target language
- Choosing a shortcut that is not available restores the previous one, and the setting
  shows it
- The popup does not close while a translation is still running
- History and words draw only the visible rows
- OCR shows a frozen picture of each monitor while an area is selected, so menus and
  videos can be captured

### Fixed

- Empty areas of the settings page were white when Windows used the light theme
- Dragging an OCR selection up or to the left missed the edge pixels

### Performance

- Screen capture and image processing for OCR run inside the application. Windows OCR
  needs one PowerShell process instead of two to six. On a GitHub Windows runner,
  reading a short line took 0.5 seconds instead of 1.3, and an area without text took
  0.55 seconds instead of 3.1
- On the same runner, the application started in 0.43 seconds instead of 0.53 and used
  44 MB of private memory instead of 51

## [2.1.0] - 2026-12-24

### Security

- Copied, translated and saved text is always shown as plain text. HTML such as
  `<img src="file://server/share/x.png">` in copied text could open an SMB
  connection and leak the user's NTLM hash
- PowerShell and Tesseract are started with an absolute path. A planted
  `powershell.exe` or `tesseract.exe` in the working directory was executed
- API keys are no longer forwarded when an endpoint redirects to another server and
  are not sent over plain HTTP to internet hosts
- API keys are encrypted with Windows DPAPI. Existing plain text keys are migrated on
  the first start and removed from the backup file
- Clipboard monitoring skips content marked as private by password managers, and
  restoring the clipboard keeps that mark
- Deleted history and words no longer remain in the `.bak` file
- CSV export neutralizes cells that a spreadsheet would run as a formula
- Endpoints accept only `http` and `https`, and response size is limited
- CI workflows run with read-only repository permissions

### Changed

- Shortcuts with only Shift are limited to F1-F12, and Ctrl+C and Ctrl+Insert are
  rejected. They blocked normal typing or copying
- Swapping languages in the popup no longer changes the default target language
- Text longer than 30,000 characters is rejected with a clear message
- The uninstaller closes the running application and removes the autostart entry

### Fixed

- The process stayed in the background for up to 60 seconds when the application
  was closed during a slow request
- Long translations were cut off in the popup; they can now be scrolled
- `--quit` could close another window with the same title, such as an Explorer
  window showing a folder named QBTranslator
- The translation shortcut interrupted the running program in terminal windows when
  nothing was selected
- Window position on a monitor to the left or above was not restored
- Closing the OCR overlay with Alt+F4 disabled OCR until restart
- Space and arrow keys did not work in card study mode
- LLM prompts contained Turkish language names, and reasoning blocks of local models
  appeared in the translation
- A backup engine result stayed in the cache after the primary engine recovered
- A half-copied emoji prevented the history from being saved
- A temporarily locked data file was treated as corrupt
- Language names typed into the target box were ignored without notice
- Other general settings were saved but not applied when a shortcut was taken
- Lowering the history limit did not remove old records
- Autostart pointed to a missing file for pip installations
- Paragraph breaks could be lost between chunks of long texts
- Wide OCR selections were distorted before recognition

### Performance

- The full history list is rebuilt only when it is visible
- Parallel Google requests no longer wait for each other, and the certificate store
  is loaded once
- A failed OCR attempt starts two fewer PowerShell processes

## [2.0.0] - 2026-11-18

This release replaces the archived Tkinter application with the complete PySide6
rewrite. The Tkinter 1.0.0 release remains available under the `v1.0.0` tag.

### Added

- OCR screen-region overlay with Windows OCR, Tesseract fallback and popup output
- Clipboard monitoring with URL and length filtering
- Autostart synchronization with the Windows HKCU Run key
- Single instance mutex, `--background`, `--minimized`, `--quit` and `--selftest`
- Hotkey capture dialog with validation and rollback
- Engine settings panels for LibreTranslate, Lingva and LLM
- Settings for TTS rate, history limit, popup auto-hide, clipboard restore,
  autostart, OCR, OCR hotkey and tray icon
- Source language and window geometry persistence
- History search, detail dialog, copy, save as word and delete tools
- Saved words search, delete, CSV export and card study mode
- About tab, status chips, reset defaults, hide to tray and quit buttons
- Accent-insensitive target language picker
- Global Escape and right-click close behavior for the translation popup
- Medium weight Segoe UI typography with smoother antialiasing
- Per-section settings save buttons that stay disabled until a change
- Explicit save hint and unsaved changes status in settings
- Optimized PyInstaller onedir and single-file portable builds
- Optional Inno Setup per-user installer
- Security policy, third-party notices and release guide

### Changed

- Active application rewritten with PySide6, QtCore, QtGui and QtWidgets
- Data path is now `%LOCALAPPDATA%\QBTranslator\data`, with `QB_DATA_DIR` override
- The About tab shows a portable `%LOCALAPPDATA%` path instead of an expanded
  user profile path
- Release packaging excludes QML, Quick, WebEngine, Multimedia, Network, SQL,
  PrintSupport, software OpenGL helpers and development tooling

### Fixed

- History word saving called a missing method
- OCR region selection now reports physical screen coordinates and works with
  display scaling
- Translation popup Escape handling now works without keyboard focus
- Settings saves no longer discard unsaved changes in other sections
- Checkbox checked state is visible in the dark theme
- Engine settings panel no longer leaves a large empty area

### Performance

- Optimized onedir package is about 59.6 MB and about 24.3 MB as a ZIP
- Single-file portable executable is about 24.3 MB
- Onedir is recommended for faster startup and lower runtime disk I/O
- Unused Qt modules and plugins are excluded from the build

## [1.0.0] - 2026-11-18

Archived Tkinter release. See the `v1.0.0` tag and GitHub release for the original
application and downloads.

## [0.1.0] - 2026-11-18

### Added

- Initial PySide6 application structure
- Modern dark main window and translation popup
- Turkish and English interface catalogs
- Translation engine layer with Google, MyMemory, LibreTranslate, Lingva and LLM support
- JSON storage with backup and validation
- Global hotkey, system tray and text-to-speech integration
- Translation history and saved words views
- Automated tests for translation, storage, languages, i18n and UI state
