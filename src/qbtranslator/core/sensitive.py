"""
sensitive.py - Panodaki metnin gizli veriye benzeyip benzemediğini denetler.

Yalnızca pano izleme için kullanılır: kullanıcı bir şeyi kopyaladığında onu
çevirmek istediğini söylemiş olmaz. Denetim yereldir, metin hiçbir yere yazılmaz.
"""

from __future__ import annotations

import re

_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
_API_KEY = re.compile(
    r"\b(?:"
    r"gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}"
    r"|sk-[A-Za-z0-9_-]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{35}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"
    r")"
)
_DIGIT_GROUPS = re.compile(r"(?<!\d)\d(?:[ -]?\d){10,18}(?!\d)")
_CODE_CALL = re.compile(r"[\w.]+\(.*\);?")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")


def _luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value = value * 2 - 9 if value > 4 else value * 2
        total += value
    return total % 10 == 0


def _is_turkish_id(digits: str) -> bool:
    """T.C. kimlik numarasının 10. ve 11. hanelerindeki denetimi yapar."""
    if len(digits) != 11 or digits[0] == "0":
        return False
    numbers = [int(char) for char in digits]
    tenth = (sum(numbers[0:9:2]) * 7 - sum(numbers[1:8:2])) % 10
    return numbers[9] == tenth and numbers[10] == sum(numbers[:10]) % 10


def _is_iban(value: str) -> bool:
    value = value.replace(" ", "")
    rearranged = value[4:] + value[:4]
    return int("".join(str(int(char, 36)) for char in rearranged)) % 97 == 1


def _looks_like_password(text: str) -> bool:
    """Boşluksuz tek parça; küçük, büyük harf, rakam ve simge birlikte."""
    if not 8 <= len(text) <= 64 or any(char.isspace() for char in text):
        return False
    # Adres, e-posta, dosya yolu ve kod parçaları parola sayılmaz.
    if _CODE_CALL.fullmatch(text) or text.count(".") > 1 or any(char in text for char in "@/\\"):
        return False
    return (
        any(char.islower() for char in text)
        and any(char.isupper() for char in text)
        and any(char.isdigit() for char in text)
        and any(not char.isalnum() and char not in "-_.,'’" for char in text)
    )


def detect(text: str) -> str:
    """
    Bulunan gizli veri türünü döndürür; bulunmazsa boş string.

    Türler: private_key, api_key, card, identity, iban, password
    """
    text = (text or "").strip()
    if _PRIVATE_KEY.search(text):
        return "private_key"
    if _API_KEY.search(text):
        return "api_key"
    for match in _IBAN.finditer(text):
        if _is_iban(match.group()):
            return "iban"
    for match in _DIGIT_GROUPS.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if _is_turkish_id(digits):
            return "identity"
        if 13 <= len(digits) <= 19 and len(set(digits)) > 1 and _luhn(digits):
            return "card"
    return "password" if _looks_like_password(text) else ""
