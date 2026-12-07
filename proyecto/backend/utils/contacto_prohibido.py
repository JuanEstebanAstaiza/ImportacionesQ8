import re
import unicodedata


_PATRONES_CONTACTO = (
    re.compile(r"@|\barroba\b", re.IGNORECASE),
    re.compile(r"\b(?:https?|ftp)\s*:\s*/|\bwww\s*\.|\b[\w-]+\s*(?:\.|\bpunto\b)\s*(?:com|co|net|org|io|me|link|ly|app|es)\b", re.IGNORECASE),
    re.compile(r"\b(?:whats\s*app|whatsapp|instagram|facebook|telegram|tiktok|linkedin|wechat|signal|twitter)\b", re.IGNORECASE),
    re.compile(r"(?<!\w)(?:\+?\d[\s()./-]*){7,15}(?!\w)"),
    re.compile(r"\b(?:(?:cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)[\s,.-]+){6,}(?:cero|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\b", re.IGNORECASE),
)


def contiene_contacto(texto: str) -> bool:
    normalizado = "".join(c for c in unicodedata.normalize("NFKC", texto) if unicodedata.category(c) != "Cf")
    return any(patron.search(normalizado) for patron in _PATRONES_CONTACTO)
