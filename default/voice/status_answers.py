"""Read-only answers to a small set of local system questions."""

from datetime import datetime
from decimal import Decimal
import operator
from pathlib import Path
import re
import shutil

import actions
from settings import LANGUAGES


_MEMINFO = Path("/proc/meminfo")
_POWER = Path("/sys/class/power_supply")
_QUESTIONS = {
    "en": {
        "time": ("time", "whats the time", "what time is it", "what's the time", "what is the current time", "tell me the time"),
        "date": ("whats the date", "what's the date", "what is the date", "what's today's date", "what is today's date",
                 "what's the date today", "what is the date today", "what day is it", "what day is it today"),
        "battery": ("what's my battery level", "how much battery is left", "battery level", "what is the battery level"),
    },
    "ru": {
        "time": ("который час", "сколько времени", "сколько сейчас времени", "какое сейчас время"),
        "date": ("какое сегодня число", "какая сегодня дата", "какой сегодня день", "какой сегодня день недели",
                 "какое число сегодня", "какая дата сегодня", "скажи сегодняшнюю дату"),
        "battery": ("какой заряд батареи", "сколько осталось заряда", "сколько заряда осталось", "заряд батареи"),
    },
    "de": {
        "time": ("wie spät ist es", "wie viel uhr ist es", "wieviel uhr ist es"),
        "date": ("welches datum ist heute", "welches datum haben wir heute", "welcher tag ist heute",
                 "was ist das heutige datum"),
        "battery": ("wie voll ist der akku", "wie ist der akkustand", "wie viel akku habe ich noch", "akkustand"),
    },
    "es": {
        "time": ("qué hora es", "qué hora es ahora", "dime la hora"),
        "date": ("qué fecha es hoy", "cuál es la fecha de hoy", "qué día es hoy", "dime la fecha"),
        "battery": ("cuánta batería queda", "cuánta batería tengo", "cuál es el nivel de batería", "nivel de batería"),
    },
}

# Question prefix, availability, optional words, RAM and disk. Availability can
# precede or follow the resource, but any other qualifier must prevent a match.
_FREE_SPACE = {
    "en": (r"(?:tell me )?how much ", r"free|available|left|remaining", r"is there|is|do i have|have i got|still",
           r"ram|memory", r"disk space|storage(?: space)?|space(?: on (?:the |my )?(?:hard )?(?:disk|drive))?"),
    "ru": (r"(?:а )?(?:(?:под)?скажи(?: мне)? )?сколько ", r"осталось|остается|(?:свободн|доступн)(?:о|ой|ого)",
           r"у меня|сейчас|еще", r"(?:оперативной )?памяти|оперативки|озу|ram",
           r"места|(?:места |памяти )?на (?:жестком )?диске|на диске места|дискового пространства"),
    "de": (r"(?:sag mir )?wie ?viel ", r"frei|verfügbar|übrig|noch", r"ist|habe ich|gibt es",
           r"arbeitsspeicher|ram", r"speicherplatz|platz(?: auf der festplatte)?"),
    "es": (r"(?:dime )?cu[aá]nt[ao] ", r"libre|disponible|queda", r"hay|tengo|me|todavía",
           r"memoria(?: ram)?|ram", r"espacio(?: en (?:el )?disco(?: duro)?)?"),
}

_ANSWERS = {
    "time": ("It's {}.", "Сейчас {}.", "Es ist {} Uhr.", "La hora local es {}."),
    "disk": ("The drive containing your home folder has {} GiB free.",
             "На диске с домашней папкой свободно {} ГиБ.",
             "Auf dem Laufwerk mit deinem persönlichen Ordner sind {} GiB frei.",
             "Quedan {} GiB libres en el disco de tu carpeta personal."),
    "memory": ("You have {} GiB of RAM available.", "Доступно {} ГиБ оперативной памяти.",
               "Es sind {} GiB Arbeitsspeicher verfügbar.", "Hay {} GiB de memoria RAM disponibles."),
    "battery": ("Battery charge is {}.", "Заряд батареи — {}.", "Der Akkustand beträgt {}.",
                "La carga de la batería es del {}."),
    "unavailable": ("I couldn't read that information.", "Не удалось получить эти данные.",
                    "Diese Daten sind nicht verfügbar.", "No pude obtener esos datos."),
    "zero": ("You can't divide by zero.", "На ноль делить нельзя.",
             "Man kann nicht durch null teilen.", "No se puede dividir por cero."),
}

_DATES = {
    "en": ("Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
           "January February March April May June July August September October November December",
           "Today is {day}, {month} {d}, {y}."),
    "ru": ("понедельник вторник среда четверг пятница суббота воскресенье",
           "января февраля марта апреля мая июня июля августа сентября октября ноября декабря",
           "Сегодня {day}, {d} {month} {y} года."),
    "de": ("Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
           "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
           "Heute ist {day}, der {d}. {month} {y}."),
    "es": ("lunes martes miércoles jueves viernes sábado domingo",
           "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
           "Hoy es {day}, {d} de {month} de {y}."),
}

_MATH = {
    "en": ("what is|what's|how much is|calculate", "plus", "minus", "times|multiplied by", "divided by|over"),
    "ru": ("сколько будет|сколько|посчитай|вычисли", "плюс", "минус", "умножить на|умножь на", "разделить на|поделить на"),
    "de": ("wie viel ist|wieviel ist|was ist|berechne", "plus", "minus", "mal", "geteilt durch|durch"),
    "es": ("cuánto es|cuánto son|calcula", "más|mas", "menos", "por|multiplicado por", "dividido entre|dividido por|entre"),
}


def _free_space(query, language):
    prefix, available, optional, memory, disk = _FREE_SPACE[language]
    match = re.match(prefix, query)
    if not match:
        return None
    resource, count = re.subn(rf"\b(?:{available})\b", " ", query[match.end():])
    resource = " ".join(re.sub(rf"\b(?:{optional})\b", " ", resource).split())
    if count and re.fullmatch(memory, resource):
        return "memory"
    if (count or resource == "места на диске") and re.fullmatch(disk, resource):
        return "disk"


def _calculate(query, language, lang):
    if len(query) > 100:
        return None
    prefix, *words = _MATH[language]
    query = re.sub(rf"^(?:{prefix}) ", "", query)
    # Match exactly two operands. A hyphen inside a number is not subtraction.
    match = re.fullmatch(rf"(.+?)(?: ({'|'.join(words)}|x|х) |\s*([+*/×÷−]|(?<![a-z])-(?![a-z])|(?<=\d)[xх](?=\d))\s*)(.+)", query)
    if not match:
        return None
    operands = []
    for text in (match[1], match[4]):
        value = text if re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,6})?", text) else actions.number(text, language)
        if value is None or text in ("a", "an"):
            return None
        operands.append(Decimal(value))
    op = match[2] or match[3]
    for symbols, names, fn in zip(("+", "-−", "*×xх", "/÷"), words,
                                  (operator.add, operator.sub, operator.mul, operator.truediv)):
        if op in symbols or op in names.split("|"):
            if fn == operator.truediv and not operands[1]:
                return _ANSWERS["zero"][LANGUAGES.index(lang)]
            result = f"{fn(*operands):.8f}".rstrip("0").rstrip(".")
            return result if lang == "en" else result.replace(".", ",")


def _charge(device, index):
    state = (device / "status").read_text().strip() if (device / "status").is_file() else ""
    labels = {"Full": ("fully charged", "полностью заряжена", "voll", "carga completa"),
              "Charging": ("charging", "заряжается", "wird geladen", "cargando"),
              "Discharging": ("discharging", "разряжается", "entlädt sich", "descargando"),
              "Not charging": ("not charging", "не заряжается", "lädt nicht", "sin cargar")}
    if state not in labels:
        return ""
    label = ", " + labels[state][index]
    if state in ("Charging", "Discharging"):
        # Keep charge/current and energy/power in matching units.
        for unit, rate in (("energy", "power"), ("charge", "current")):
            try:
                left = int((device / (unit + "_now")).read_text())
                if state == "Charging":
                    left = int((device / (unit + "_full")).read_text()) - left
                minutes = 60 * left // abs(int((device / (rate + "_now")).read_text()))
                if 0 < minutes <= 1440:
                    return label + f", ≈ {minutes // 60}:{minutes % 60:02d}"
            except (OSError, ValueError, ZeroDivisionError):
                continue
    return label


def _battery(index) -> str:
    levels = []
    for capacity in sorted(_POWER.glob("*/capacity")):
        # Bluetooth peripherals can expose their own power supplies.
        device = capacity.parent
        try:
            if (device / "type").read_text().strip() != "Battery":
                continue
            if (device / "scope").exists() and (device / "scope").read_text().strip() == "Device":
                continue
            if (device / "present").exists() and int((device / "present").read_text()) == 0:
                continue
            percent = int(capacity.read_text())
            if 0 <= percent <= 100:
                levels.append(f"{percent}%" + _charge(device, index))
        except (OSError, ValueError):
            continue
    return ", ".join(levels)


def reply(text: str, language: str, reply_language: str) -> str | None:
    """Match a whole question before reading data. No commands or network access."""
    query = actions.request(re.sub(r"(?<=\d),(?=\d)", ".", text), language)
    topic = next((k for k, phrases in _QUESTIONS.get(language, {}).items() if query in phrases), None)
    topic = topic or _free_space(query, language)
    lang = language if reply_language == "auto" else reply_language
    if not topic:
        return _calculate(query, language, lang)
    index = LANGUAGES.index(lang)
    try:
        if topic == "time":
            value = datetime.now().strftime("%H:%M")
        elif topic == "date":
            now = datetime.now()
            days, months, template = _DATES[lang]
            return template.format(day=days.split()[now.weekday()], month=months.split()[now.month - 1],
                                   d=now.day, y=now.year)
        elif topic == "battery":
            value = _battery(index)
        else:
            if topic == "disk":
                size = shutil.disk_usage(Path.home()).free
            else:
                # MemAvailable accounts for reclaimable caches, unlike MemFree.
                lines = _MEMINFO.read_text().splitlines()
                size = int(next(line for line in lines if line.startswith("MemAvailable:")).split()[1]) * 1024
            value = f"{size / 2**30:.1f}"
            if lang != "en":
                value = value.replace(".", ",")
    except (OSError, ValueError, StopIteration, IndexError):
        value = ""
    return _ANSWERS[topic if value else "unavailable"][index].format(value)
