"""
ocr.py - Görüntü dosyalarından metin tanıma.

Ekran yakalama ve görüntü iyileştirme Qt ile uygulamanın içinde yapılır
(ui/region_selector.py, ui/screen_capture.py). Bu modül hazır dosyaları okur.

OCR: Windows 10/11'in yerleşik Windows.Media.Ocr motoru (PowerShell
üzerinden). Motor yoksa, kuruluysa Tesseract CLI'ye düşer.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from qbtranslator.core import powershell
from qbtranslator.i18n import t

OCR_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Foundation, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}

function Get-Bitmap($path) {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
}

function Get-OcrText($ocrEngine, $bitmap) {
    $r = Await ($ocrEngine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $outLines = @()
    foreach ($line in $r.Lines) { $outLines += $line.Text }
    return ($outLines -join "`n").Trim()
}

$engine = $null
$lang = $env:QB_OCR_LANG
if ($lang -and $lang -ne 'auto') {
    $language = [Windows.Globalization.Language]::new($lang)
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
}
if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if (-not $engine) {
    $language = [Windows.Globalization.Language]::new('en-US')
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($language)
}
if (-not $engine) { throw 'Windows OCR motoru bulunamadi (dil paketi eksik olabilir)' }

# Asıl görüntü önce, büyütülmüş ve renkleri çevrilmiş sürümler sonra denenir.
$text = ''
foreach ($path in $env:QB_OCR_IMAGES.Split('|')) {
    $text = Get-OcrText $engine (Get-Bitmap $path)
    if ($text) { break }
}

# Birincil motor boş dönerse kurulu diğer OCR dillerini dene
if (-not $text) {
    $bitmap = Get-Bitmap ($env:QB_OCR_IMAGES.Split('|')[0])
    foreach ($available in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) {
        try {
            $other = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($available)
            if ($other) { $text = Get-OcrText $other $bitmap }
        } catch { }
        if ($text) { break }
    }
}

[IO.File]::WriteAllText($env:QB_OCR_OUT, $text, (New-Object System.Text.UTF8Encoding($false)))
"""


# ----------------------------------------------------------------------
# OCR
# ----------------------------------------------------------------------
def _run_powershell(script: str, variables: dict, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        powershell.command(script),
        env=powershell.environment(variables),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=powershell.CREATE_NO_WINDOW,
    )


def _error_line(result: subprocess.CompletedProcess, fallback: str) -> str:
    """PowerShell hata çıktısından yalnızca açıklama satırını alır."""
    for line in (result.stderr or result.stdout or "").splitlines():
        if line.strip():
            return line.strip()
    return fallback


def _windows_ocr(paths: list[str], language: str) -> tuple[str, str]:
    """Görüntüleri tek PowerShell sürecinde sırayla dener: (metin, hata)."""
    out_path = paths[0] + ".txt"
    env = {
        "QB_OCR_IMAGES": "|".join(paths),
        "QB_OCR_OUT": out_path,
        "QB_OCR_LANG": language or "auto",
    }
    try:
        result = _run_powershell(OCR_SCRIPT, env, timeout=60)
    except Exception as error:
        return "", str(error)
    try:
        with open(out_path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read().strip(), ""
    except FileNotFoundError:
        return "", _error_line(result, t("ocr.error.engine_missing"))
    except OSError as error:
        return "", str(error)


def _find_tesseract() -> str:
    """
    Tesseract'ı tam yoluyla bulur.

    shutil.which önce çalışma klasörüne baktığı için kullanılmaz. Windows
    kurulum paketi PATH'e eklenmediğinden standart klasörler de denenir.
    """
    folders = os.environ.get("PATH", "").split(os.pathsep)
    for variable, parts in (
        ("ProgramFiles", ("Tesseract-OCR",)),
        ("ProgramFiles(x86)", ("Tesseract-OCR",)),
        ("LOCALAPPDATA", ("Programs", "Tesseract-OCR")),
    ):
        base = os.environ.get(variable)
        if base:
            folders.append(os.path.join(base, *parts))
    for folder in folders:
        folder = folder.strip().strip('"')
        if not folder or not os.path.isabs(folder):
            continue
        candidate = os.path.join(folder, "tesseract.exe")
        if os.path.isfile(candidate):
            return candidate
    return ""


def _tesseract_fallback(path: str, language: str = "auto") -> tuple[str, str]:
    executable = _find_tesseract()
    if not executable:
        return "", t("ocr.error.tesseract_missing")

    tesseract_lang = _tesseract_language(language)

    def run(args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            creationflags=powershell.CREATE_NO_WINDOW,
        )

    attempts: list[list[str]] = []
    if tesseract_lang:
        attempts.append([executable, "-l", tesseract_lang, path, "stdout"])
    attempts.append([executable, path, "stdout"])

    last_error = ""
    for args in attempts:
        try:
            result = run(args)
        except Exception as error:
            return "", str(error)
        text = (result.stdout or "").strip()
        if text:
            return text, ""
        last_error = (result.stderr or "").strip()

    return "", (last_error or t("ocr.error.tesseract_empty"))


LAST_CAPTURE_PATH = Path(tempfile.gettempdir()) / "QBTranslator_ocr_last.png"

# Tesseract dil eşlemesi (Windows OCR kodları -> Tesseract traineddata)
_TESSERACT_LANGS = {
    "tr": "tur",
    "en": "eng",
    "de": "deu",
    "fr": "fra",
    "es": "spa",
    "it": "ita",
    "ru": "rus",
    "ar": "ara",
    "fa": "fas",
    "ur": "urd",
    "el": "ell",
    "bg": "bul",
    "ro": "ron",
    "uk": "ukr",
    "az": "aze",
    "kk": "kaz",
    "uz": "uzb",
    "hi": "hin",
    "bn": "ben",
    "zh-cn": "chi_sim",
    "zh-tw": "chi_tra",
    "ja": "jpn",
    "ko": "kor",
    "vi": "vie",
    "th": "tha",
    "id": "ind",
    "ms": "msa",
    "nl": "nld",
    "sv": "swe",
    "no": "nor",
    "da": "dan",
    "fi": "fin",
    "pl": "pol",
    "cs": "ces",
    "sk": "slk",
    "hu": "hun",
    "hr": "hrv",
    "sr": "srp",
    "sl": "slv",
    "lt": "lit",
    "lv": "lav",
    "et": "est",
    "he": "heb",
    "pt": "por",
    "pt-br": "por",
    "gl": "glg",
    "ca": "cat",
    "eu": "eus",
    "ga": "gle",
    "is": "isl",
    "sq": "sqi",
    "mk": "mkd",
    "bs": "bos",
    "ka": "kat",
    "hy": "hye",
    "sw": "swa",
    "af": "afr",
    "tl": "tgl",
    "ne": "nep",
    "si": "sin",
    "km": "khm",
    "lo": "lao",
    "my": "mya",
    "mn": "mon",
    "tg": "tgk",
    "ky": "kir",
    "be": "bel",
    "mt": "mlt",
    "lb": "ltz",
    "cy": "cym",
    "gd": "gla",
    "eo": "epo",
    "la": "lat",
    "haw": "haw",
    "mi": "mri",
    "sm": "smo",
    "yi": "yid",
}


def _tesseract_language(language: str) -> str:
    code = (language or "").strip().lower()
    if not code or code == "auto":
        return ""
    return _TESSERACT_LANGS.get(code, _TESSERACT_LANGS.get(code.split("-")[0], ""))


def last_capture_path() -> str:
    """Tanı için son başarısız OCR ekran görüntüsünün yolunu döndürür."""
    return str(LAST_CAPTURE_PATH) if LAST_CAPTURE_PATH.exists() else ""


def clear_last_capture() -> None:
    """Önceki oturumdan kalan OCR ekran görüntüsünü siler (gizlilik)."""
    try:
        LAST_CAPTURE_PATH.unlink()
    except OSError:
        pass


def cleanup_temp_captures() -> None:
    """Çökmelerden kalan geçici OCR görüntülerini temizler (gizlilik)."""
    try:
        temp_root = Path(tempfile.gettempdir())
        for path in temp_root.glob("qb_ocr_*"):
            try:
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink()
            except OSError:
                pass
    except Exception:
        pass


def recognize_files(paths: list[str], language: str = "auto") -> tuple[str, str]:
    """
    Görüntü dosyalarındaki metni tanır; metin çıkan ilk görüntüde durur.

    paths: en az bir dosya; ilki asıl görüntü, diğerleri işlenmiş sürümleri.
    Dönüş: (metin, hata_mesajı). Başarılıysa hata boştur.
    """
    text, error = _windows_ocr(paths, language)
    if text:
        return text, ""
    for path in paths:
        fallback_text, _fallback_error = _tesseract_fallback(path, language)
        if fallback_text:
            return fallback_text, ""

    # Yalnızca başarısız OCR'da teşhis görüntüsünü bırak; kapanışta silinir.
    try:
        shutil.copyfile(paths[0], LAST_CAPTURE_PATH)
    except OSError:
        pass
    return "", error or t("ocr.error.no_text")
