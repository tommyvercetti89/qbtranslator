"""
translator.py - Çeviri motorları.

Varsayılan: Google Translate (ücretsiz gtx uç noktası, API anahtarı gerekmez).
İsteğe bağlı: MyMemory, LibreTranslate, Lingva, LLM (OpenAI uyumlu).

Yalnızca standart kütüphane kullanır (urllib, json, re).
"""

from __future__ import annotations

import html
import http.client
import ipaddress
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from qbtranslator.core.langs import ENGLISH_NAMES, normalize_code
from qbtranslator.core.textutil import clean_text
from qbtranslator.i18n import t

TIMEOUT = 10
LLM_TIMEOUT = 60
CACHE_LIMIT = 300
MAX_TEXT_CHARS = 30_000
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

GOOGLE_ENDPOINTS = [
    "https://translate.googleapis.com/translate_a/single",
    "https://translate.google.com/translate_a/single",
]

BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "tr,en;q=0.8",
}

ENGINE_LABELS = {
    "google": "Google Translate",
    "mymemory": "MyMemory",
    "libretranslate": "LibreTranslate",
    "lingva": "Lingva",
    "llm": "LLM",
}


class TranslationError(Exception):
    pass


class SameLanguageError(TranslationError):
    """Metin zaten hedef dilde."""


@dataclass
class TranslationOutcome:
    text: str
    source_lang: str
    target_lang: str
    engine: str

    @property
    def engine_label(self) -> str:
        return ENGINE_LABELS.get(self.engine, self.engine)


# --------------------------------------------------------------------------
# Küçük HTTP yardımcıları
# --------------------------------------------------------------------------
_ssl_lock = Lock()
_ssl_shared: ssl.SSLContext | None = None


def _ssl_context() -> ssl.SSLContext:
    """Sertifika deposunu her istekte yeniden yüklememek için ortak bağlam."""
    global _ssl_shared
    with _ssl_lock:
        if _ssl_shared is None:
            context = ssl.create_default_context()
            context.set_alpn_protocols(["http/1.1"])
            _ssl_shared = context
        return _ssl_shared


def _is_local_host(host: str) -> bool:
    """Bu bilgisayar veya yerel ağ adresi mi? (alan adı çözümlemesi yapmaz)"""
    host = (host or "").strip("[]").rstrip(".").lower()
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        pass
    return "." not in host or host.endswith(
        (".localhost", ".local", ".lan", ".home.arpa", ".internal")
    )


def _is_loopback_host(host: str) -> bool:
    host = (host or "").strip("[]").rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_url(url: str) -> urllib.parse.SplitResult:
    """Yalnızca http/https adreslerine izin verir (file://, ftp:// vb. reddedilir)."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
    except ValueError:
        parts, host = None, None
    if parts is None or parts.scheme.lower() not in ("http", "https") or not host:
        raise TranslationError(t("error.invalid_endpoint"))
    return parts


def _check_key_transport(endpoint: str, api_key: str) -> None:
    """API anahtarının internete şifresiz (http) gönderilmesini engeller."""
    parts = _check_url(endpoint)
    if api_key and parts.scheme.lower() == "http" and not _is_local_host(parts.hostname or ""):
        raise TranslationError(t("error.insecure_key"))


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    Yönlendirmeleri denetler.

    urllib, Authorization başlığını yönlendirilen her sunucuya aynen iletir.
    Gövdeli isteklerde (LLM, LibreTranslate) yönlendirme hiç izlenmez; diğer
    isteklerde de https adresinden http adresine düşülmez.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = _check_url(newurl)
        downgrade = req.type == "https" and target.scheme.lower() != "https"
        if req.data is not None or downgrade:
            raise TranslationError(
                t("error.redirect_blocked", url=f"{target.scheme}://{target.netloc}")
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read_limited(response) -> bytes:
    payload = response.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise TranslationError(t("error.response_too_large"))
    return payload


def _error_detail(error: urllib.error.HTTPError) -> str:
    """HTTP hata gövdesindeki açıklamayı (varsa) kısaltarak döndürür."""
    try:
        data = json.loads(error.read(65536).decode("utf-8", "replace"))
    except (OSError, ValueError, http.client.HTTPException):
        return ""
    detail = data.get("error") or data.get("message") if isinstance(data, dict) else ""
    if isinstance(detail, dict):
        detail = detail.get("message")
    return " ".join(detail.split())[:200] if isinstance(detail, str) else ""


def _send(request: urllib.request.Request, timeout: int) -> str:
    parts = _check_url(request.full_url)
    handlers = [_SafeRedirectHandler(), urllib.request.HTTPSHandler(context=_ssl_context())]
    if _is_loopback_host(parts.hostname or ""):
        # Bu bilgisayardaki sunucuya (Ollama vb.) giden metin sistem vekiline uğramasın.
        handlers.append(urllib.request.ProxyHandler({}))
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=timeout) as response:
            return _read_limited(response).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        with error:
            detail = _error_detail(error) or error.reason
        raise TranslationError(f"HTTP {error.code} ({detail})") from error


def _http_get(url: str, timeout: int = TIMEOUT) -> str:
    return _send(urllib.request.Request(url, headers=BASE_HEADERS), timeout)


def http_get(url: str, timeout: int = TIMEOUT) -> str:
    """Diğer modüller için: aynı şema, yönlendirme ve boyut kurallarıyla GET."""
    return _http_get(url, timeout)


def _http_post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = TIMEOUT) -> str:
    body = json.dumps(payload).encode("utf-8")
    merged = dict(BASE_HEADERS)
    merged["Content-Type"] = "application/json"
    if headers:
        merged.update(headers)
    return _send(
        urllib.request.Request(url, data=body, headers=merged, method="POST"), timeout
    )


def _parse_json(raw: str, engine: str) -> dict:
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise TranslationError(t("error.invalid_response", engine=engine)) from exc
    if not isinstance(data, dict):
        raise TranslationError(t("error.invalid_response", engine=engine))
    return data


# --------------------------------------------------------------------------
# Google için kalıcı HTTPS bağlantısı
# (her istekte TLS el sıkışmasını tekrarlamamak için)
# --------------------------------------------------------------------------
MAX_IDLE_CONNECTIONS = 2
_idle_lock = Lock()
_idle_connections: dict[str, list[http.client.HTTPSConnection]] = {}


def _proxy_configured() -> bool:
    # Her istekte bakılır; VPN/vekil ayarı değişince yeniden başlatma gerekmesin.
    proxies = urllib.request.getproxies()
    return bool(proxies.get("https") or proxies.get("http"))


def _take_idle(host: str) -> http.client.HTTPSConnection | None:
    with _idle_lock:
        pool = _idle_connections.get(host)
        return pool.pop() if pool else None


def _keep_idle(host: str, connection: http.client.HTTPSConnection) -> None:
    with _idle_lock:
        pool = _idle_connections.setdefault(host, [])
        if len(pool) < MAX_IDLE_CONNECTIONS:
            pool.append(connection)
            return
    connection.close()


def _http_get_google(url: str, timeout: int = TIMEOUT) -> str:
    if _proxy_configured():
        return _http_get(url, timeout)

    parts = urllib.parse.urlsplit(url)
    host = parts.netloc
    path = parts.path + (("?" + parts.query) if parts.query else "")

    # Bağlantı istek boyunca yalnızca bu thread'e aittir; yavaş bir istek
    # sonraki çevirileri bekletmez.
    connection = _take_idle(host)
    while True:
        reused = connection is not None
        if connection is None:
            connection = http.client.HTTPSConnection(
                host, timeout=timeout, context=_ssl_context()
            )
        try:
            connection.request("GET", path, headers=BASE_HEADERS)
            response = connection.getresponse()
            payload = _read_limited(response)
        except TimeoutError:
            connection.close()
            raise
        except (http.client.HTTPException, OSError):
            connection.close()
            if not reused:
                raise
            # Bekleyen bağlantıyı sunucu kapatmış olabilir; yenisiyle bir kez dene.
            connection = None
            continue
        except BaseException:
            connection.close()
            raise
        if response.will_close:
            connection.close()
        else:
            _keep_idle(host, connection)
        if response.status != 200:
            raise TranslationError(f"Google HTTP {response.status}")
        return payload.decode("utf-8", "replace")


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code} ({exc.reason})"
    if isinstance(exc, urllib.error.URLError):
        return t("error.connection", reason=exc.reason)
    if isinstance(exc, TimeoutError):
        return t("error.timeout")
    if isinstance(exc, TranslationError):
        return str(exc)
    return str(exc) or exc.__class__.__name__


# --------------------------------------------------------------------------
# Önbellek (aynı metni tekrar tekrar göndermemek için)
# --------------------------------------------------------------------------
_cache: OrderedDict[tuple, TranslationOutcome] = OrderedDict()
_cache_lock = Lock()


def _cache_get(key: tuple) -> TranslationOutcome | None:
    with _cache_lock:
        outcome = _cache.get(key)
        if outcome is not None:
            _cache.move_to_end(key)
        return outcome


def _cache_put(key: tuple, outcome: TranslationOutcome) -> None:
    with _cache_lock:
        _cache[key] = outcome
        while len(_cache) > CACHE_LIMIT:
            _cache.popitem(last=False)


# --------------------------------------------------------------------------
# Google Translate (varsayılan)
# --------------------------------------------------------------------------
def _google_once(text: str, source: str, target: str) -> tuple[str, str]:
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": source or "auto",
            "tl": target,
            "dt": "t",
            "dj": "1",
            "q": text,
        }
    )
    last_error: Exception | None = None
    for endpoint in GOOGLE_ENDPOINTS:
        try:
            data = _parse_json(_http_get_google(endpoint + "?" + params), "Google")
            sentences = data.get("sentences") or []
            translated = "".join(str(item.get("trans") or "") for item in sentences)
            detected = data.get("src") or ""
            return translated, detected
        except Exception as exc:
            last_error = exc
            continue
    if last_error is not None:
        raise TranslationError(f"Google: {_friendly_error(last_error)}")
    raise TranslationError(t("error.google_endpoint"))


def _hard_split(part: str, limit: int) -> list[str]:
    """Sınırı aşan tek parçayı (noktalama yoksa) güvenli biçimde böler."""
    pieces: list[str] = []
    while len(part) > limit:
        cut = part.rfind(" ", 0, limit + 1)
        if cut < limit // 2:
            cut = limit
        pieces.append(part[:cut])
        part = part[cut:]
    if part:
        pieces.append(part)
    return pieces


def _split_chunks(text: str, limit: int = 1500) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    buffer = ""
    for part in re.split(r"(?<=[.!?。！？\n])", text):
        if len(part) > limit:
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.extend(_hard_split(part, limit))
            continue
        if buffer and len(buffer) + len(part) > limit:
            chunks.append(buffer)
            buffer = part
        else:
            buffer += part
    if buffer:
        chunks.append(buffer)
    return chunks


def google_translate(text: str, source: str, target: str) -> tuple[str, str]:
    translated_parts: list[str] = []
    detected = ""
    chunks = _split_chunks(text)
    for index, chunk in enumerate(chunks):
        core = chunk.strip()
        if not core:
            translated_parts.append(chunk)
            continue
        part, chunk_detected = _google_once(core, source, target)
        # Parçaların başındaki ve sonundaki boşluk/satır sonu çeviride kaybolabilir;
        # paragraflar birbirine yapışmasın diye özgün boşluk aynen korunur.
        lead = chunk[: len(chunk) - len(chunk.lstrip())]
        trail = chunk[len(chunk.rstrip()):]
        if (
            not trail
            and index < len(chunks) - 1
            and core.endswith(("。", "！", "？"))
            and target.split("-")[0] not in {"zh", "ja"}
        ):
            trail = " "
        translated_parts.append(lead + part.strip() + trail)
        detected = detected or chunk_detected
    return "".join(translated_parts), detected



# --------------------------------------------------------------------------
# MyMemory
# --------------------------------------------------------------------------
MYMEMORY_MAX_CHARS = 480

# MyMemory bazı hataları HTTP 200 ile ve translatedText içinde döndürür.
_MYMEMORY_ERROR_MARKERS = (
    "please select two distinct languages",
    "mymemory warning",
    "query length limit",
    "no query specified",
    "invalid email",
    "invalid language",
    "quota exceeded",
    "too many requests",
)


def _status_code(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _looks_like_mymemory_error(text: str) -> bool:
    lowered = (text or "").casefold()
    return any(marker in lowered for marker in _MYMEMORY_ERROR_MARKERS)


def _is_same_language_error(text: str) -> bool:
    return "please select two distinct languages" in (text or "").casefold()


def mymemory_translate(text: str, source: str, target: str) -> tuple[str, str]:
    if not target or target == "auto":
        raise TranslationError(t("error.mymemory_target"))
    if source and source != "auto" and source == target:
        # Aynı dil çiftini göndermek MyMemory'de hataya yol açar; metin zaten hedef dilde.
        return text, source
    if len(text) > MYMEMORY_MAX_CHARS:
        raise TranslationError(
            t("error.mymemory_too_long", limit=MYMEMORY_MAX_CHARS)
        )

    requested_source = source if source and source != "auto" else "Autodetect"
    params = urllib.parse.urlencode(
        {"q": text, "langpair": f"{requested_source}|{target}"}
    )
    raw = _http_get("https://api.mymemory.translated.net/get?" + params)
    try:
        data = _parse_json(raw, "MyMemory")
    except TranslationError as exc:
        raise TranslationError(t("error.mymemory_json")) from exc

    response_data = data.get("responseData") or {}
    translated = html.unescape(str(response_data.get("translatedText") or "")).strip()
    status = _status_code(data.get("responseStatus"))
    detail = str(data.get("responseDetails") or "").strip()

    if status and status != 200:
        if _is_same_language_error(detail) or _is_same_language_error(translated):
            raise SameLanguageError(t("error.same_language"))
        raise TranslationError(detail or translated or f"MyMemory HTTP {status}")
    if not translated:
        raise TranslationError(detail or t("error.mymemory_empty"))
    if _is_same_language_error(translated):
        raise SameLanguageError(t("error.same_language"))
    if _looks_like_mymemory_error(translated):
        raise TranslationError(detail or translated)

    detected = str(response_data.get("detectedLanguage") or "").strip()
    detected = detected or (source if source and source != "auto" else "auto")
    return translated, detected


# --------------------------------------------------------------------------
# LibreTranslate
# --------------------------------------------------------------------------
def libretranslate_translate(
    text: str, source: str, target: str, endpoint: str, api_key: str = ""
) -> tuple[str, str]:
    endpoint = (endpoint or "").strip().rstrip("/")
    if not endpoint:
        raise TranslationError(t("error.libretranslate_endpoint"))
    _check_key_transport(endpoint, api_key)
    payload = {
        "q": text,
        "source": source or "auto",
        "target": target,
        "format": "text",
    }
    if api_key:
        payload["api_key"] = api_key
    data = _parse_json(_http_post_json(endpoint + "/translate", payload), "LibreTranslate")
    translated = (data.get("translatedText") or "").strip()
    if not translated:
        raise TranslationError(str(data.get("error") or t("error.libretranslate_empty")))
    detected = ((data.get("detectedLanguage") or {}).get("language")) or source or "auto"
    return translated, detected


# --------------------------------------------------------------------------
# Lingva
# --------------------------------------------------------------------------
def lingva_translate(text: str, source: str, target: str, endpoint: str) -> tuple[str, str]:
    endpoint = (endpoint or "").strip().rstrip("/")
    if not endpoint:
        raise TranslationError(t("error.lingva_endpoint"))
    src = source or "auto"
    path = "/".join(urllib.parse.quote(part, safe="") for part in (src, target, text))
    data = _parse_json(_http_get(f"{endpoint}/api/v1/{path}"), "Lingva")
    translated = (data.get("translation") or "").strip()
    if not translated:
        raise TranslationError(t("error.lingva_empty"))
    detected = ((data.get("info") or {}).get("detectedSource")) or src
    return translated, detected


# --------------------------------------------------------------------------
# LLM (OpenAI uyumlu: Ollama, LM Studio, OpenAI, OpenRouter, Groq...)
# --------------------------------------------------------------------------
# Bazı yerel modeller (qwen3, deepseek-r1) yanıtın başına düşünme metni ekler.
_THINK_BLOCK = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)


def _english_name(code: str) -> str:
    return ENGLISH_NAMES.get(code) or ENGLISH_NAMES.get(code.split("-")[0], code)


def llm_translate(
    text: str,
    source: str,
    target: str,
    endpoint: str,
    model: str,
    api_key: str = "",
) -> tuple[str, str]:
    endpoint = (endpoint or "").strip().rstrip("/")
    model = (model or "").strip()
    if not endpoint:
        raise TranslationError(t("error.llm_endpoint"))
    if not model:
        raise TranslationError(t("error.llm_model"))
    _check_key_transport(endpoint, api_key)

    # İstem İngilizce olduğu için dil adları da İngilizce olmalı.
    target_name = _english_name(target)
    if source and source != "auto":
        instruction = f"Translate the text from {_english_name(source)} to {target_name}."
    else:
        instruction = f"Translate the text to {target_name}."

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a translation engine. Return only the translated text. "
                    "Never add explanations, notes, quotes or extra markup."
                ),
            },
            {"role": "user", "content": f"{instruction}\n<text>\n{text}\n</text>"},
        ],
        "temperature": 0.1,
    }
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
    raw = _http_post_json(endpoint + "/chat/completions", payload, headers, LLM_TIMEOUT)
    data = _parse_json(raw, "LLM")
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise TranslationError(t("error.llm_format"))
    if content is not None and not isinstance(content, str):
        raise TranslationError(t("error.llm_format"))
    translated = _THINK_BLOCK.sub("", content or "").strip()
    if not translated:
        raise TranslationError(t("error.llm_empty"))
    return translated, source or "auto"


# --------------------------------------------------------------------------
# Motor çalıştırma + yedek zinciri
# --------------------------------------------------------------------------
def engine_host(engine: str, config: dict) -> str:
    """Metnin gönderileceği sunucunun adı (arayüzde gösterilir)."""
    fixed = {"google": "translate.googleapis.com", "mymemory": "api.mymemory.translated.net"}
    if engine in fixed:
        return fixed[engine]
    try:
        return urllib.parse.urlsplit(config.get(f"{engine}_endpoint") or "").hostname or ""
    except ValueError:
        return ""


def engine_is_local(engine: str, config: dict) -> bool:
    """Metin bu bilgisayardan çıkmadan çevrilebiliyor mu?"""
    if engine not in ("llm", "libretranslate"):
        return False
    if not _is_loopback_host(engine_host(engine, config)):
        return False
    # Ollama'nın bulut modelleri yerel adresten çağrılır ama metni dışarı gönderir.
    model = (config.get("llm_model") or "").strip().lower()
    return not (engine == "llm" and model.endswith("cloud"))


def _run_engine(engine: str, text: str, source: str, target: str, config: dict) -> TranslationOutcome:
    if engine == "google":
        translated, detected = google_translate(text, source, target)
    elif engine == "mymemory":
        translated, detected = mymemory_translate(text, source, target)
    elif engine == "libretranslate":
        translated, detected = libretranslate_translate(
            text,
            source,
            target,
            config.get("libretranslate_endpoint", ""),
            config.get("libretranslate_api_key", ""),
        )
    elif engine == "lingva":
        translated, detected = lingva_translate(
            text, source, target, config.get("lingva_endpoint", "")
        )
    elif engine == "llm":
        translated, detected = llm_translate(
            text,
            source,
            target,
            config.get("llm_endpoint", ""),
            config.get("llm_model", ""),
            config.get("llm_api_key", ""),
        )
    else:
        raise TranslationError(t("error.unknown_engine", engine=engine))

    translated = (translated or "").strip()
    if not translated:
        raise TranslationError(t("error.engine_empty"))

    detected = normalize_code(detected or (source if source and source != "auto" else ""))
    return TranslationOutcome(
        text=translated,
        source_lang=detected,
        target_lang=target,
        engine=engine,
    )


def _run_with_second(
    engine: str, text: str, source: str, target: str, second: str, config: dict
) -> TranslationOutcome:
    """Metin zaten hedef dildeyse ikinci dile çevirir."""
    try:
        outcome = _run_engine(engine, text, source, target, config)
    except SameLanguageError:
        if not second:
            raise
    else:
        if not second or outcome.source_lang != target:
            return outcome
    return _run_engine(engine, text, target, second, config)


def translate(text: str, source: str, target: str, config: dict) -> TranslationOutcome:
    """
    Metni çevirir. cfg:
      engine            - birincil motor ("google" vb.)
      backup_engines    - True ise hata durumunda MyMemory/Lingva/LibreTranslate denenir
      second_lang       - kaynak otomatikken metin zaten hedef dildeyse kullanılacak dil
      local_only        - True ise metin yalnızca bu bilgisayardaki motorlara gider
    """
    text = clean_text(text).strip()
    if not text:
        raise TranslationError(t("error.empty_text"))
    if len(text) > MAX_TEXT_CHARS:
        raise TranslationError(
            t("error.text_too_long", count=len(text), limit=MAX_TEXT_CHARS)
        )
    if not target:
        raise TranslationError(t("error.target_missing"))
    if target == "auto":
        raise TranslationError(t("error.target_auto"))

    engine = config.get("engine", "google")

    # Kaynak dil açıkça seçilmişse ve hedefle aynıysa gereksiz istek atma.
    if source and source != "auto" and source == target:
        return TranslationOutcome(
            text=text,
            source_lang=source,
            target_lang=target,
            engine=engine,
        )

    order = [engine]
    if config.get("backup_engines"):
        for candidate in ("mymemory", "lingva", "libretranslate", "google"):
            if candidate != engine and candidate not in order:
                order.append(candidate)
    if config.get("local_only"):
        order = [candidate for candidate in order if engine_is_local(candidate, config)]
        if not order:
            raise TranslationError(t("error.local_only"))

    second = (config.get("second_lang") or "") if source in ("", "auto") else ""
    if second in ("auto", target):
        second = ""

    # Motor ayarları değişince eski önbellek sonucu kullanılmasın.
    fingerprint = (
        config.get("llm_endpoint", ""),
        config.get("llm_model", ""),
        config.get("llm_api_key", ""),
        config.get("libretranslate_endpoint", ""),
        config.get("libretranslate_api_key", ""),
        config.get("lingva_endpoint", ""),
    )
    cache_key = (
        engine, source, target, second, text, fingerprint, bool(config.get("backup_engines"))
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    errors: list[str] = []
    for candidate in order:
        try:
            outcome = _run_with_second(candidate, text, source, target, second, config)
            # Yedek motorun sonucu saklanmaz; birincil motor düzelince yine o kullanılsın.
            if candidate == engine:
                _cache_put(cache_key, outcome)
            return outcome
        except Exception as exc:
            errors.append(f"{ENGINE_LABELS.get(candidate, candidate)}: {_friendly_error(exc)}")

    raise TranslationError(t("error.translation_failed") + "\n" + "\n".join(errors))
