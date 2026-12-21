"""Read-only answers to a small set of local system questions."""

from datetime import datetime
from pathlib import Path
import shutil
import unicodedata


_MEMINFO = Path("/proc/meminfo")
_POWER = Path("/sys/class/power_supply")
_QUESTIONS = {
    "en": {
        "time": ("what time is it", "what's the time", "what is the current time", "tell me the time"),
        "disk": ("how much disk space is free", "how much space is left", "how much free disk space do i have"),
        "memory": ("how much ram is free", "how much memory is available", "how much free memory do i have"),
        "battery": ("what's my battery level", "how much battery is left", "battery level", "what is the battery level"),
    },
    "ru": {
        "time": ("который час", "сколько времени", "сколько сейчас времени", "какое сейчас время"),
        "disk": ("сколько места на диске", "сколько свободного места на диске",
                 "сколько места осталось на диске", "сколько свободного места"),
        "memory": ("сколько свободной памяти", "сколько свободной оперативной памяти",
                   "сколько оперативной памяти свободно", "сколько свободной оперативки"),
        "battery": ("какой заряд батареи", "сколько осталось заряда", "сколько заряда осталось", "заряд батареи"),
    },
    "de": {
        "time": ("wie spät ist es", "wie viel uhr ist es", "wieviel uhr ist es"),
        "disk": ("wie viel speicherplatz ist frei", "wie viel platz ist noch frei", "wie viel platz ist auf der festplatte frei"),
        "memory": ("wie viel arbeitsspeicher ist frei", "wie viel ram ist frei", "wie viel arbeitsspeicher ist verfügbar"),
        "battery": ("wie voll ist der akku", "wie ist der akkustand", "wie viel akku habe ich noch", "akkustand"),
    },
    "es": {
        "time": ("qué hora es", "qué hora es ahora", "dime la hora"),
        "disk": ("cuánto espacio libre queda", "cuánto espacio queda en el disco", "cuánto espacio libre tengo"),
        "memory": ("cuánta memoria queda libre", "cuánta memoria ram tengo libre", "cuánta ram hay disponible"),
        "battery": ("cuánta batería queda", "cuánta batería tengo", "cuál es el nivel de batería", "nivel de batería"),
    },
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
}


def _battery() -> str:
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
                levels.append(f"{percent}%")
        except (OSError, ValueError):
            continue
    return ", ".join(levels)


def reply(text: str, language: str, reply_language: str) -> str | None:
    """Match a whole question before reading data. No commands or network access."""
    query = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    query = " ".join(query.strip().strip("¿¡!?.,…").split())
    topic = next((k for k, phrases in _QUESTIONS.get(language, {}).items() if query in phrases), None)
    if not topic:
        return None
    lang = language if reply_language == "auto" else reply_language
    index = ("en", "ru", "de", "es").index(lang)
    try:
        if topic == "time":
            value = datetime.now().strftime("%H:%M")
        elif topic == "battery":
            value = _battery()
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
