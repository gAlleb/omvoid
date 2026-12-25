"""Read-only answers to a small set of local system questions."""

from datetime import datetime
from decimal import Decimal
import operator
import os
from pathlib import Path
import re
import shutil
import time

import actions
from settings import LANGUAGES


_MEMINFO = Path("/proc/meminfo")
_PROC = Path("/proc")
_SERVICES = Path("/var/service")
_POWER = Path("/sys/class/power_supply")
_QUESTIONS = {
    "en": {
        "time": ("time", "whats the time", "what time is it", "what's the time", "what is the current time", "tell me the time"),
        "date": ("whats the date", "what's the date", "what is the date", "what's today's date", "what is today's date",
                 "what's the date today", "what is the date today", "what day is it", "what day is it today"),
        "battery": ("what's my battery level", "how much battery is left", "battery level", "what is the battery level"),
        "rss": ("which process is using the most memory", "what process uses the most ram", "what's using the most memory"),
        "cpu": ("why is my cpu usage so high", "why is my cpu usage so high right now", "what's using the most cpu",
                "which process is using the most cpu"),
        "runit": ("which runit services are down", "what runit services are down", "which runit services have failed"),
    },
    "ru": {
        "time": ("который час", "сколько времени", "сколько сейчас времени", "какое сейчас время"),
        "date": ("какое сегодня число", "какая сегодня дата", "какой сегодня день", "какой сегодня день недели",
                 "какое число сегодня", "какая дата сегодня", "скажи сегодняшнюю дату"),
        "battery": ("какой заряд батареи", "сколько осталось заряда", "сколько заряда осталось", "заряд батареи"),
        "rss": ("какой процесс занял больше всего памяти", "какой процесс занимает больше всего памяти",
                "какой процесс потребляет больше всего памяти", "что занимает больше всего оперативной памяти"),
        "cpu": ("почему у меня сейчас так сильно загружен процессор", "почему так сильно загружен процессор",
                "почему загружен процессор", "что грузит процессор", "какой процесс больше всего грузит процессор"),
        "runit": ("какие службы runit упали", "какие сервисы runit упали", "какие службы runit не работают"),
    },
    "de": {
        "time": ("wie spät ist es", "wie viel uhr ist es", "wieviel uhr ist es"),
        "date": ("welches datum ist heute", "welches datum haben wir heute", "welcher tag ist heute",
                 "was ist das heutige datum"),
        "battery": ("wie voll ist der akku", "wie ist der akkustand", "wie viel akku habe ich noch", "akkustand"),
        "rss": ("welcher prozess belegt am meisten arbeitsspeicher", "welcher prozess verbraucht am meisten ram"),
        "cpu": ("warum ist meine cpu so stark ausgelastet", "welcher prozess belastet die cpu am meisten"),
        "runit": ("welche runit dienste sind ausgefallen", "welche runit-dienste sind ausgefallen"),
    },
    "es": {
        "time": ("qué hora es", "qué hora es ahora", "dime la hora"),
        "date": ("qué fecha es hoy", "cuál es la fecha de hoy", "qué día es hoy", "dime la fecha"),
        "battery": ("cuánta batería queda", "cuánta batería tengo", "cuál es el nivel de batería", "nivel de batería"),
        "rss": ("qué proceso consume más memoria", "qué proceso usa más ram"),
        "cpu": ("por qué está tan alto el uso de la cpu", "qué proceso usa más cpu"),
        "runit": ("qué servicios de runit están caídos", "qué servicios de runit han fallado"),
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
    "rss": ("Highest resident memory use was {} at {} MiB.", "Больше всего оперативной памяти занимает {} — {} МиБ.",
            "Am meisten Arbeitsspeicher belegt {} mit {} MiB.", "El proceso que más memoria ocupa es {} con {} MiB."),
    "cpu": ("CPU usage was {}%.", "Загрузка процессора за время замера — {}%.",
            "Die CPU-Auslastung lag bei {} %.", "El uso de la CPU fue del {} %."),
    "busy": ("The busiest process was {}.", "Больше всего процессор нагружал {}.",
             "Die meiste CPU-Zeit beanspruchte {}.", "El proceso que más CPU usó fue {}."),
    "down": ("Stopped runit services include {}.", "Остановлены службы runit — {}.",
             "Gestoppte runit-Dienste sind {}.", "Servicios de runit detenidos — {}."),
    "running": ("No unexpected stops in runit.", "Внеплановых остановок служб runit не видно.",
                "Keine unerwarteten Stopps bei runit.", "No se detectaron paradas imprevistas en runit."),
    "unchecked": ("No status available for {} runit services. Check permissions.",
                  "Не удалось проверить службы runit ({}). Проверь права доступа.",
                  "Status von {} runit-Diensten nicht verfügbar. Prüfe die Zugriffsrechte.",
                  "Falta el estado de {} servicios de runit. Comprueba los permisos."),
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

_IMPERATIVE = {
    "en": (("add", "and|to"), ("subtract", "from"), ("multiply", "by"), ("divide", "by")),
    "ru": (("сложи|прибавь|добавь", "и|к"), ("вычти|отними", "из|от"), ("умножь", "на"), ("раздели|подели", "на")),
    "de": (("addiere", "und|zu"), ("subtrahiere", "von"), ("multipliziere", "mit"), ("dividiere", "durch")),
    "es": (("suma", "y|a"), ("resta", "de"), ("multiplica", "por"), ("divide", "entre|por")),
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


def arithmetic(query, language, previous=""):
    """Return a numeric expression and its independent answer, never executable input."""
    if len(query) > 100 or "#" in query:
        return None
    prefix, *words = _MATH[language]
    query = re.sub(rf"^(?:{prefix}) ", "", query)
    if previous:
        ref = ("(?:to |from )?(?:the )?(?:result|it|that)", "(?:к |из |от )?(?:результат[ау]?|нему|него|его|это)",
               "(?:zum |vom )?(?:das )?ergebnis", "(?:al |del |el )?resultado")[LANGUAGES.index(language)]
        query = re.sub(rf"\b(?:{ref})\b", "#", query)
        if re.match(rf"(?:{'|'.join(words)}) ", query):
            query = "# " + query
    for symbol, (verb, sep) in zip("+-*/", _IMPERATIVE[language]):
        if not (match := re.fullmatch(rf"(?:{verb}) (.+)", query)):
            continue
        parts = re.split(rf" (?:{sep}) ", match[1], maxsplit=1)
        if len(parts) == 2:
            if symbol == "-":
                parts.reverse()
            query = symbol.join(parts)
        elif previous:
            query = "#" + symbol + re.sub(rf"^(?:(?:{sep}) |# )| #$", "", match[1])
        break
    # Match exactly two operands. A hyphen inside a number is not subtraction.
    match = re.fullmatch(rf"(.+?)(?: ({'|'.join(words)}|x|х) |\s*([+*/×÷−]|(?<![a-z])-(?![a-z])|(?<=\d)[xх](?=\d))\s*)(.+)", query)
    if not match:
        return None
    operands = []
    for text in (match[1], match[4]):
        if text == "#" and previous:
            value = previous.replace(",", ".")
        else:
            value = text if re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,6})?", text) else actions.number(text, language)
        if value is None or text in ("a", "an"):
            return None
        operands.append(Decimal(value))
    op = match[2] or match[3]
    for symbols, names, fn in zip(("+", "-−", "*×xх", "/÷"), words,
                                  (operator.add, operator.sub, operator.mul, operator.truediv)):
        if op in symbols or op in names.split("|"):
            expression = f"{operands[0]:f}{symbols[0]}{operands[1]:f}"
            return expression, None if fn == operator.truediv and not operands[1] else fn(*operands)


def number_reply(value, lang, precision=8):
    if value is None:
        return _ANSWERS["zero"][LANGUAGES.index(lang)]
    result = f"{value:.{precision}f}".rstrip("0").rstrip(".")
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


def _processes():
    # /proc/PID/stat fields 14+15, 22 and 24. The name can contain spaces and parentheses.
    for path in _PROC.iterdir():
        if not path.name.isdigit():
            continue
        try:
            name, _, rest = (path / "stat").read_text(errors="replace").partition("(")[2].rpartition(")")
            fields = rest.split()
            if name and name.isprintable():
                yield (path.name, fields[19]), name, int(fields[11]) + int(fields[12]), int(fields[21])
        except (OSError, IndexError, ValueError):
            continue  # Processes can exit between listing and reading.


def _cpu_sample():
    # Guest time is already included in user and nice. Idle includes I/O wait.
    counters = list(map(int, (_PROC / "stat").read_text().splitlines()[0].split()[1:9]))
    return sum(counters), counters[3] + counters[4], {pid: (ticks, name) for pid, name, ticks, _ in _processes()}


def _cpu(index):
    total, idle, start = _cpu_sample()
    time.sleep(.3)
    end, waiting, now = _cpu_sample()
    if end <= total or not 0 <= waiting - idle <= end - total:
        return _ANSWERS["unavailable"][index]
    percent = round(100 * (1 - (waiting - idle) / (end - total)))
    result = _ANSWERS["cpu"][index].format(percent)
    ticks, name = max(((now[k][0] - start[k][0], now[k][1]) for k in now.keys() & start.keys()), default=(0, ""))
    return result + (" " + _ANSWERS["busy"][index].format(name) if ticks > 0 else "")


def _services(index):
    down, missing = [], 0
    services = sorted(path for path in _SERVICES.iterdir() if not path.name.startswith("."))
    if not services:
        return _ANSWERS["unavailable"][index]
    for service in services:
        try:
            state = (service / "supervise/stat").read_text().strip().partition(",")[0]
            if state == "down" and not (service / "down").exists():
                down.append(service.name)
            elif state not in ("run", "down", "finish"):
                missing += 1
        except OSError:
            missing += 1
    result = _ANSWERS["down"][index].format(", ".join(down)) if down else ""
    if missing:
        return (result + " " + _ANSWERS["unchecked"][index].format(missing)).strip()
    return result or _ANSWERS["running"][index]


def reply(text: str, language: str, reply_language: str) -> str | None:
    """Match a whole question before reading data. No commands or network access."""
    query = actions.request(re.sub(r"(?<=\d),(?=\d)", ".", text), language)
    topic = next((k for k, phrases in _QUESTIONS.get(language, {}).items() if query in phrases), None)
    topic = topic or _free_space(query, language)
    lang = language if reply_language == "auto" else reply_language
    if not topic:
        if calculation := arithmetic(query, language):
            return number_reply(calculation[1], lang)
        return None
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
        elif topic == "rss":
            pages, name = max((rss, name) for _, name, _, rss in _processes() if rss > 0)
            return _ANSWERS["rss"][index].format(name, round(pages * os.sysconf("SC_PAGE_SIZE") / 2**20))
        elif topic == "cpu":
            return _cpu(index)
        elif topic == "runit":
            return _services(index)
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
