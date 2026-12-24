"""Explicit, reviewed searches. Read only extracts and headlines, never links."""

import http.client
import json
import re
import time
from urllib.parse import urlencode
from xml.etree import ElementTree

import review


_WORDS = {
    "en": (("search wikipedia for", "search on wikipedia for", "look up on wikipedia"),
           ("read the news about", "read me the news about", "read news about"),
           "US", "Send this query?", "Search", "No results found."),
    "ru": (("найди в википедии", "поищи в википедии", "найди в википедии про"),
           ("прочитай новости про", "прочитай новости о", "прочитай новости об"),
           "RU", "Отправить этот запрос?", "Найти", "Ничего не найдено."),
    "de": (("suche auf wikipedia nach", "suche in wikipedia nach"),
           ("lies die nachrichten über", "lies nachrichten über", "lies mir die nachrichten über"),
           "DE", "Diese Anfrage senden?", "Suchen", "Keine Ergebnisse gefunden."),
    "es": (("busca en wikipedia", "busca en wikipedia sobre"),
           ("lee las noticias sobre", "lee noticias sobre", "léeme las noticias sobre"),
           "ES", "¿Enviar esta consulta?", "Buscar", "No se encontraron resultados."),
}
_LIMIT = 512 * 1024


def research(key, language):
    """Only an explicit lookup plus a request for an explanation can enable web research."""
    pattern = {
        "en": r"(?:find|look up|search for|search the web for) .+ (?:and|then) (?:tell me|explain|summarize|summarise)",
        "ru": r"(?:найди|поищи|проверь в интернете) .+ (?:и|затем) (?:расскажи|объясни|перескажи|скажи|подытожь)",
        "de": r"(?:suche|finde) .+ (?:und|dann) (?:erkläre|erzähl|erzähle|fasse)",
        "es": r"(?:busca|encuentra) .+ (?:y|luego) (?:explica|explícame|dime|resume|cuéntame)",
    }[language]
    return bool(re.match(pattern + r"\b", key))


def parse(text, language):
    text = text.strip(" .!?¡¿…")
    for source, variants in zip(("wikipedia", "news"), _WORDS[language]):
        for prefix in sorted(variants, key=len, reverse=True):
            if text.casefold().startswith(prefix + " "):
                query = text[len(prefix):].strip()
                if 0 < len(query) <= 200 and query.isprintable() and any(c.isalnum() for c in query):
                    return dict(action="lookup", value=source, query=query)


def _fetch(host, path):
    # HTTPSConnection neither reads proxy settings nor follows redirects.
    conn = http.client.HTTPSConnection(host, timeout=6)
    deadline = time.monotonic() + 8
    try:
        conn.request("GET", path, headers={"User-Agent": "OMVOID-Voice/1.0 (https://github.com/gAlleb/omvoid)"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{host}: HTTP {response.status}")
        data = bytearray()
        while block := response.read1(65536):
            data.extend(block)
            if len(data) > _LIMIT or time.monotonic() > deadline:
                raise RuntimeError(f"{host}: response limit exceeded")
        return data.decode("utf-8")
    finally:
        conn.close()


def run(cfg, decision):
    import session
    lang, source, query = cfg["language"], decision.get("value"), decision.get("query")
    if (cfg.get("mode") != "hybrid" or lang not in _WORDS or decision.get("action") != "lookup"
            or source not in ("wikipedia", "news") or not isinstance(query, str)
            or not 0 < len(query) <= 200 or not query.isprintable()):
        return None
    _, _, country, message, accept, empty = _WORDS[lang]
    if source == "wikipedia":
        host = f"{lang}.wikipedia.org"
        path = "/w/api.php?" + urlencode(dict(action="query", format="json", formatversion=2, generator="search",
                                               gsrsearch=query, gsrlimit=1, prop="extracts", exintro=1,
                                               explaintext=1, exchars=600))
    else:
        host = "news.google.com"
        locale = "en-US" if lang == "en" else lang
        path = "/rss/search?" + urlencode(dict(q=query, hl=locale, gl=country, ceid=f"{country}:{lang}"))
    if not review.review(cfg, f"https://{host}", message, query, accept, kind="search") or session.locked():
        return None
    try:
        data = _fetch(host, path)
        if source == "wikipedia":
            pages = json.loads(data).get("query", {}).get("pages", [])
            answer = pages[0].get("extract", "") if pages else ""
        else:
            if "<!DOCTYPE" in data or "<!ENTITY" in data:
                raise ValueError("Unexpected XML declaration")
            titles = ElementTree.fromstring(data).findall("./channel/item/title")
            answer = ". ".join(t.text for t in titles[:3] if t.text)
        return " ".join(answer.split())[:650] or empty
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError, ElementTree.ParseError,
            OSError, http.client.HTTPException) as error:
        raise RuntimeError(f"{host}: invalid or unavailable response") from error
