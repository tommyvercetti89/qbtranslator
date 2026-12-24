# Roadmap

The detailed comparison with the archived Tkinter version is in
[feature-parity.md](feature-parity.md).

## 2.0.0 - PySide6 release

- [x] Complete PySide6 rewrite with QtCore, QtGui and QtWidgets
- [x] Main window, translation popup, OCR overlay and dialogs
- [x] Turkish and English interface
- [x] Translation engines, endpoint settings and fallback chain
- [x] History, saved words, search, CSV export and study mode
- [x] Global hotkeys, hotkey capture, tray, autostart and single instance
- [x] Clipboard monitoring, OCR and text-to-speech
- [x] Per-section settings save buttons and persistent window state
- [x] Optimized PyInstaller onedir and single-file portable builds
- [x] Optional Inno Setup installer
- [x] Automated tests, Ruff, CI and packaged selftest
- [x] Security policy, third-party notices and release guide

## 2.1.0 - Security and reliability release

- [x] Plain text display for all external content
- [x] Absolute paths for external programs and safe HTTP redirects
- [x] API key encryption with Windows DPAPI
- [x] Private clipboard content support
- [x] Regression tests, Windows integration tests and installer verification

## 2.2.0 - New interface

- [x] New main window, popup and settings, light and dark theme
- [x] Second language, local-only mode and a warning before private data is sent
- [x] Optional update check with explicit user consent
- [x] First start screen; autostart is off until the user turns it on
- [x] OCR capture and image processing without extra PowerShell processes
- [x] main_window.py split into pages and controllers

## Next

- [ ] Code signing for Windows SmartScreen reputation
- [ ] Test pass on real multi-monitor and mixed-DPI setups
- [ ] Screen reader test pass
- [ ] More engine integrations, considered case by case

## Quality backlog

- [ ] UI screenshot comparison tests
- [ ] Network integration tests behind an opt-in flag
- [ ] Crash reporting and log viewer
- [ ] Migration helper for archived Tkinter data
