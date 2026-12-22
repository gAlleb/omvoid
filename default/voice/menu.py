"""Rofi controls for OMVOID Voice. Persist a provider only after all prompts."""

from html import escape
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import actions
import brains
import local_ai
import models
import session
from settings import EXTERNAL, language_profile, provider, tr


ROOT = Path(__file__).resolve().parents[2]
THEME = Path(__file__).with_name("menu.rasi")
LANGUAGES = {"en": "English", "ru": "Русский", "de": "Deutsch", "es": "Español"}
PROVIDERS = {"off": "", "builtin": "Qwen3 0.6B · offline",
             "ollama": "Ollama", "local": "OpenAI API · localhost:1234",
             "codex": "Codex CLI", "claude": "Claude CLI", "gemini": "Gemini CLI",
             "openai": "OpenAI", "openrouter": "OpenRouter", "custom": ""}

# Each row follows the order of LANGUAGES.
LABELS = {
    "search": ("Search…", "Поиск…", "Suchen…", "Buscar…"),
    "back": ("Esc to go back", "Esc — назад", "Esc zum Zurückgehen", "Esc para volver"),
    "previous": ("Back", "Назад", "Zurück", "Volver"),
    "toggle": ("Start a conversation", "Начать разговор", "Gespräch starten", "Iniciar conversación"),
    "stop": ("Stop listening", "Завершить разговор", "Zuhören beenden", "Dejar de escuchar"),
    "once": ("One command or question", "Одна команда или вопрос",
             "Ein Befehl oder eine Frage", "Una orden o pregunta"),
    "dictate": ("Dictate to clipboard", "Диктовать в буфер обмена",
                "In die Zwischenablage diktieren", "Dictar al portapapeles"),
    "settings": ("Settings", "Настройки", "Einstellungen", "Ajustes"),
    "speech": ("Speech and voice", "Речь и голос", "Sprache und Stimme", "Habla y voz"),
    "welcome": ("Set up voice control", "Настроить голосовое управление",
                "Sprachsteuerung einrichten", "Configurar el control por voz"),
    "intro": ("Choose your language and download offline speech. No account needed.",
              "Выбери язык и скачай модели речи. Можно без аккаунта и без облака.",
              "Sprache wählen und lokale Sprachmodelle laden. Kein Konto nötig.",
              "Elige tu idioma y descarga los modelos de voz locales. No necesitas cuenta."),
    "hybrid_status": ("Local commands  ·  Questions → {}", "Команды локально  ·  Вопросы → {}",
                      "Lokale Befehle  ·  Fragen → {}", "Órdenes locales  ·  Preguntas → {}"),
    "cloud_status": ("All speech → {}", "Все фразы → {}", "Alle Sätze → {}", "Todas las frases → {}"),
    "speech_hint": ("To interrupt a reply, use headphones or a headset.",
                    "Чтобы перебить ответ голосом, подключи наушники или гарнитуру.",
                    "Zum Unterbrechen Kopfhörer oder ein Headset verwenden.",
                    "Para interrumpir una respuesta, usa auriculares."),
    "smart_turn": ("Smart pauses", "Умные паузы", "Intelligente Pausen", "Pausas inteligentes"),
    "interrupt": ("Interrupt replies by voice", "Перебивать ответы голосом",
                  "Antworten unterbrechen", "Interrumpir con la voz"),
    "screen": ("Ask about the screen…", "Задать вопрос об экране…",
               "Frage zum Bildschirm…", "Preguntar sobre la pantalla…"),
    "freefall": ("Control the screen with Freefall", "Управление экраном через Freefall",
                 "Bildschirm mit Freefall steuern", "Controlar la pantalla con Freefall"),
    "install_freefall": ("Install Freefall…", "Установить Freefall…",
                         "Freefall installieren…", "Instalar Freefall…"),
    "examples": ("What can I say?", "Что можно сказать?", "Was kann ich sagen?", "¿Qué puedo decir?"),
    "examples_hint": ("Say a phrase while listening. Selecting an example does nothing.",
                      "Произнеси пример во время разговора. Выбор строки команду не запускает.",
                      "Im Gespräch laut sagen. Eine Auswahl führt nichts aus.",
                      "Di un ejemplo durante la conversación. Elegirlo no lo ejecuta."),
    "models": ("Local models", "Локальные модели", "Lokale Modelle", "Modelos locales"),
    "setup": ("Download for current settings", "Скачать для текущих настроек",
              "Für aktuelle Einstellungen laden", "Descargar para la configuración actual"),
    "installed": ("Downloaded", "Скачано", "Installiert", "Descargado"),
    "selected": ("Selected", "Выбрано", "Ausgewählt", "Seleccionado"),
    "all_ready": ("All required files are downloaded.", "Всё нужное скачано.",
                  "Alle nötigen Dateien sind da.", "Ya tienes los archivos necesarios."),
    "details": ("Enter for details and options", "Enter — описание и выбор",
                "Enter für Details und Auswahl", "Intro para ver detalles y elegir"),
    "use": ("Use this model", "Выбрать эту модель", "Dieses Modell verwenden", "Usar este modelo"),
    "mb": ("MB", "МБ", "MB", "MB"),
    "recognition": ("Speech", "Речь", "Sprache", "Voz"),
    "compact": ("Compact", "Компактная", "Kompakt", "Compacto"),
    "read_aloud": ("Read aloud", "Озвучка", "Vorlesen", "Lectura"),
    "silero": ("Speech detection", "Начало и конец речи", "Spracherkennung im Ton", "Detección de voz"),
    "answers": ("Offline answers", "Ответы без сети", "Offline-Antworten", "Respuestas sin conexión"),
    "gigaam_help": ("Recommended for Russian. Recognizes Russian speech and punctuation.",
                    "Основная модель для русского. Распознаёт речь и расставляет знаки препинания.",
                    "Empfohlen für Russisch. Erkennt russische Sprache und Satzzeichen.",
                    "Recomendado para ruso. Transcribe el habla rusa con puntuación."),
    "canary_help": ("Recommended for English, German and Spanish. One download for all three languages.",
                    "Основная модель для английского, немецкого и испанского. Одна загрузка на три языка.",
                    "Empfohlen für Englisch, Deutsch und Spanisch. Ein Download für alle drei Sprachen.",
                    "Recomendado para inglés, alemán y español. Una descarga sirve para los tres."),
    "tiny_help": ("Smallest recognizer. Uses the chosen language. Short commands may be less accurate.",
                  "Самая компактная модель. Работает на выбранном языке. Может хуже понимать короткие команды.",
                  "Kleinstes Modell. Nutzt die gewählte Sprache. Kurze Befehle können ungenauer sein.",
                  "El más pequeño. Usa el idioma elegido. Puede fallar más con órdenes cortas."),
    "parakeet_help": ("Detects the language of each phrase. Short commands can confuse it. Choosing a language exits detection.",
                      "Определяет язык каждой фразы. На коротких командах может ошибаться. Выбор языка отключит автоопределение.",
                      "Erkennt die Sprache pro Satz. Kurze Befehle sind schwierig. Eine Sprachwahl beendet die Erkennung.",
                      "Detecta el idioma por frase. Puede fallar con órdenes cortas. Elegir un idioma desactiva la detección."),
    "silero_help": ("Required. Finds speech in microphone audio so the recognizer can transcribe it.",
                    "Обязательная модель. Находит речь в звуке с микрофона и передаёт фразу на распознавание.",
                    "Erforderlich. Erkennt, wann du sprichst, und gibt die Aufnahme zur Transkription weiter.",
                    "Es necesario. Detecta cuándo hablas y envía la frase al reconocimiento local."),
    "smart_turn_help": ("Waits a little longer if a phrase sounds unfinished. Can add a short delay.",
                        "Даёт договорить, если фраза кажется незаконченной. Иногда добавляет небольшую задержку.",
                        "Wartet bei unvollständigen Sätzen länger. Kann die Antwort etwas verzögern.",
                        "Espera si la frase parece incompleta. Puede añadir una pequeña demora."),
    "builtin_help": ("Answers simple text questions offline. Selecting it switches to private mode.",
                     "Отвечает на простые вопросы без сети. При выборе заменит текущего провайдера и включит локальный режим.",
                     "Beantwortet einfache Textfragen offline. Die Auswahl aktiviert den privaten Modus.",
                     "Responde a preguntas sencillas sin conexión. Al elegirlo se activa el modo privado."),
    "piper_help": ("Reads answers aloud. Choosing another language also changes the reply language.",
                   "Читает ответы вслух. Если выбрать голос на другом языке, изменится и язык ответов.",
                   "Liest Antworten vor. Eine andere Sprache ändert auch die Antwortsprache.",
                   "Lee las respuestas en voz alta. Elegir otro idioma cambia también el de las respuestas."),
    "doctor": ("Diagnostics", "Диагностика", "Diagnose", "Diagnóstico"),
    "language": ("Input language", "Язык ввода", "Eingabesprache", "Idioma de entrada"),
    "reply_language": ("Reply language", "Язык ответов", "Antwortsprache", "Idioma de respuesta"),
    "voice": ("Voice", "Голос", "Stimme", "Voz"),
    "speak": ("Read replies aloud", "Озвучивать ответы", "Antworten vorlesen", "Leer respuestas"),
    "profile": ("Speech recognition", "Распознавание речи", "Spracherkennung", "Reconocimiento de voz"),
    "by_language": ("By language", "По языку", "Nach Sprache", "Por idioma"),
    "detect": ("Detect language", "Автоопределение языка", "Sprache erkennen", "Detectar idioma"),
    "auto": ("Automatic", "Автоматически", "Automatisch", "Automático"),
    "on": ("On", "Вкл.", "Ein", "Sí"),
    "off": ("Off", "Выкл.", "Aus", "No"),
    "mode": ("Mode", "Режим", "Modus", "Modo"),
    "local": ("Private", "Локальный", "Lokal", "Local"),
    "hybrid": ("Hybrid", "Гибридный", "Hybrid", "Híbrido"),
    "cloud": ("Chat only", "Только разговор", "Nur Chat", "Solo conversación"),
    "local_info": ("On this device", "Всё на этом устройстве", "Nur auf diesem Gerät", "En este dispositivo"),
    "hybrid_info": ("Local commands, AI for questions", "Команды локально, вопросы ИИ",
                    "Lokale Befehle, Fragen an KI", "Comandos locales, preguntas a la IA"),
    "cloud_info": ("No desktop commands", "Без команд рабочего стола",
                   "Keine Desktop-Befehle", "Sin comandos de escritorio"),
    "brain": ("AI for questions", "Кто отвечает на вопросы", "KI für Fragen", "IA para preguntas"),
    "custom": ("Custom HTTPS API", "Свой API по HTTPS", "Eigene HTTPS-API", "API HTTPS propia"),
    "missing": ("CLI not found", "CLI не найден", "CLI fehlt", "No se encontró la CLI"),
    "model": ("Model name", "Название модели", "Modellname", "Nombre del modelo"),
    "url": ("HTTPS endpoint", "Адрес API по HTTPS", "HTTPS-Endpunkt", "URL de la API HTTPS"),
    "invalid": ("Check the HTTPS URL. Leave out keys and query parameters.",
                "Проверь адрес HTTPS. Ключи и параметры запроса указывать нельзя.",
                "HTTPS-Adresse ohne Schlüssel und Abfrageparameter eingeben.",
                "Usa una URL HTTPS sin claves ni parámetros de consulta."),
    "key": ("Set the key in", "Переменная для ключа", "Schlüssel in", "Variable de la clave"),
    "first": ("Choose an AI provider first.", "Сначала выбери провайдера ИИ.",
              "Zuerst einen KI-Anbieter auswählen.", "Elige primero un proveedor de IA."),
    "external": ("Chat mode requires an external provider.", "Для разговора выбери внешнего провайдера.",
                 "Der Chat benötigt einen externen Anbieter.", "El chat necesita un proveedor externo."),
    "cancel": ("Cancel", "Отмена", "Abbrechen", "Cancelar"),
    "allow": ("Allow", "Разрешить", "Zulassen", "Permitir"),
    "ask_hybrid": ("Send recognized questions and AI requests as text to {}? Unclear commands stay local.",
                   "Отправлять в {} распознанные вопросы и задачи для ИИ? Неясные команды остаются на устройстве.",
                   "Erkannte Fragen und KI-Aufgaben als Text an {} senden? Unklare Befehle bleiben lokal.",
                   "¿Enviar las preguntas y tareas reconocidas como texto a {}? Los comandos dudosos quedan en el equipo."),
    "ask_cloud": ("Send every phrase as text to {}? Desktop commands will be disabled.",
                  "Отправлять текст всех фраз в {}? Команды рабочего стола отключатся.",
                  "Jeden Satz als Text an {} senden? Desktop-Befehle werden deaktiviert.",
                  "¿Enviar cada frase como texto a {}? Se desactivarán los comandos de escritorio."),
}


ICONS = {"toggle": "󰍬", "stop": "󰍭", "once": "󰭻", "dictate": "󰅌", "freefall": "󰍹",
         "examples": "󰋖", "settings": "󰒓", "tasks": "󰷐", "back": "󰁍", "setup": "󰇚"}


def labels(cfg):
    i = list(LANGUAGES).index(cfg["language"])
    return {key: row[i] for key, row in LABELS.items()}


def rofi():
    args = ["rofi", "-theme", str(THEME)]
    if (Path.home() / ".cache/wal/colors-rofi.rasi").is_file():
        args += ["-theme-str", '@import "~/.cache/wal/colors-rofi.rasi"']
    return args


def dialog(t, title, options=None, message="", *, selected=None):
    args = rofi() + ["-dmenu", "-i", "-no-auto-select", "-p", title, "-mesg", message or t["back"]]
    if options is None:
        args += ["-format", "f", "-theme-str", 'entry { placeholder: ""; } listview { enabled: false; }']
        rows = []
    else:
        style = 'entry { placeholder: "' + t["search"] + '"; }'
        args += ["-no-custom", "-format", "i", "-markup-rows", "-theme-str", style]
        if selected is not None and selected in options:
            args += ["-selected-row", str(list(options).index(selected))]
        rows = []
        for key, label in options.items():
            icon = ICONS.get(key) if title == "OMVOID Voice" or key == "back" else None
            prefix = f'<span font_family="CaskaydiaMono Nerd Font">{icon}</span>    ' if icon else ""
            label, separator, detail = label.partition("\t")
            suffix = f'    <span size="small" alpha="85%">{escape(detail)}</span>' if separator else ""
            rows.append(prefix + escape(label) + suffix)
    result = subprocess.run(args, input="\n".join(rows),
                            stdout=subprocess.PIPE, text=True)
    if result.returncode:
        return None
    value = result.stdout.strip()
    if options is None:
        return value or None
    if value.isdecimal() and int(value) < len(options):
        return list(options)[int(value)]


def consent(t, mode, names, settings):
    provider = names[settings["brain"]]
    if settings["brain"] == "custom":
        provider = urlsplit(settings["endpoint"]).netloc
    message = t["ask_" + mode].format(escape(provider))
    return dialog(t, t[mode], {False: t["cancel"], True: t["allow"]}, message)


def provider_settings(t, names):
    found = brains.available()
    choices = names.copy()
    for key in ("ollama", "codex", "claude", "gemini"):
        choices[key] += "   ✓" if key in found else "   · " + t["missing"]
    choices["gemini"] += "   · " + brains.KEYS["gemini"]
    brain = dialog(t, t["brain"], choices)
    if not brain:
        return
    # Never carry a previous provider's endpoint or key variable into a new one.
    patch = provider_defaults(brain)
    if brain in ("ollama", "local", "openai", "openrouter", "custom"):
        hint = t["key"] + " · " + brains.KEYS[brain] if brain in brains.KEYS else names[brain]
        model = dialog(t, t["model"], message=hint)
        if not model:
            return
        patch["model"] = model
    if brain == "custom":
        endpoint = dialog(t, t["url"], message="https://example.org/v1")
        if not endpoint:
            return
        try:
            url, _ = brains.endpoint(brain, {"endpoint": endpoint})
            if url.scheme != "https":
                raise ValueError
        except (RuntimeError, ValueError):
            subprocess.run(rofi() + ["-e", t["invalid"]])
            return
        patch["endpoint"] = endpoint
    if brain in EXTERNAL:
        if not consent(t, "hybrid", names, patch):
            return
        patch["mode"] = "hybrid"
    return patch


def provider_defaults(brain):
    return dict(brain=brain, mode="local", model="", endpoint="", key_env=brains.KEYS.get(brain, ""))


def profile_names(cfg):
    lang = cfg["language"]
    default = models.RECOGNIZERS[models.BY_LANGUAGE[lang]]
    i = list(LANGUAGES).index(lang)
    return {"auto": f"{LABELS['by_language'][i]} · {default}",
            "parakeet": f"Parakeet v3 · {LABELS['detect'][i]}", "tiny": f"Whisper Tiny · {lang.upper()}"}


def model_status(cfg, t, key):
    if key == "builtin":
        amount = local_ai.download_mb()
        selected = provider(cfg) == key
    else:
        keys = models.TURN_ASSETS if key == "smart-turn" else (key,)
        amount = models.megabytes(k for k in keys if not models.installed(k))
        selected = key in models.assets(cfg)
    if amount:
        return f"{tr(cfg, 'download')} {amount:.1f} {t['mb']}"
    return "✓ " + t["selected"] if selected else t["installed"]


def model_rows(cfg, t):
    pending = models.megabytes(models.missing(cfg))
    if provider(cfg) == "builtin":
        pending += local_ai.download_mb()
    rows = {}
    if pending:
        action = t["setup"] if models.installed("silero") else t["welcome"]
        rows["setup"] = f"{action}\t{pending:.1f} {t['mb']}"
    for key, name in models.RECOGNIZERS.items():
        langs = " / ".join(lang.upper() for lang, model in models.BY_LANGUAGE.items() if model == key)
        detail = langs or t["detect" if key == "parakeet" else "compact"]
        rows[key] = f"{name}\t{t['recognition']} · {detail}  ·  {model_status(cfg, t, key)}"
    rows["silero"] = f"Silero VAD\t{t['silero']}  ·  {model_status(cfg, t, 'silero')}"
    rows["smart_turn"] = f"Smart Turn 3.2\t{t['smart_turn']}  ·  {model_status(cfg, t, 'smart-turn')}"
    voices = [v for pack in models.VOICES.values() for v in pack]
    count = sum(map(models.installed, voices))
    voice = models.voice(cfg).split("-", 1)[1].capitalize() if cfg["speak"] else t["off"]
    rows["piper"] = f"Piper\t{t['read_aloud']} · {voice}  ·  {t['installed']} {count}/{len(voices)}"
    rows["builtin"] = f"Qwen3 0.6B\t{t['answers']}  ·  {model_status(cfg, t, 'builtin')}"
    return rows


def choose_model(cfg, t, key, title):
    language = cfg["language"]
    choices = {}
    if key in models.RECOGNIZERS:
        languages = [code for code, model in models.BY_LANGUAGE.items() if model == key] or [language]
        for code in languages:
            if code == language:
                choices[code] = t["selected"] if key == models.profile(cfg) else t["use"]
            else:
                choices[code] = t["language"] + " → " + LANGUAGES[code]
    elif key == "piper":
        for code, pack in models.VOICES.items():
            for voice in pack:
                name = voice.split("-", 1)[1].capitalize()
                choices[voice] = f"{name} · {LANGUAGES[code]}\t{model_status(cfg, t, voice)}"
    elif key == "smart_turn":
        choices[key] = t[key] + " · " + t["off" if cfg[key] else "on"]
    elif key == "builtin":
        choices[key] = t["selected"] if provider(cfg) == key else t["use"]
    choices["back"] = t["previous"]
    pick = dialog(t, title, choices, t[key + "_help"], selected=models.voice(cfg) if key == "piper" else language)
    if not pick or pick == "back":
        return
    if key == "piper":
        code = pick.split("-", 1)[0]
        patch = dict(voice=pick, speak=True)
        if code != cfg["reply_language"]:
            patch["reply_language"] = code
        return patch
    if key == "smart_turn":
        return {key: not cfg[key]}
    if key == "builtin":
        return provider_defaults(key) if provider(cfg) != key else None
    profile = "auto" if key == models.BY_LANGUAGE[pick] else key
    return dict(profile=profile) if pick == language else dict(language=pick, profile=profile)


def freefall_command():
    # Older OMVOID installs have the tray helper but no symlink on PATH.
    folder = Path.home() / ".local/share/freefall-skydive"
    if all(shutil.which(str(folder / name)) for name in ("mango-tray", "freefall")):
        return [folder / "mango-tray"]
    binary = shutil.which("freefall")
    return [binary, "--mode", "linux", "--bar"] if binary else None


def home(cfg, t, names, freefall):
    lang, mode = cfg["language"], cfg["mode"]
    ff = t["freefall" if freefall else "install_freefall"]
    if not models.installed("silero"):
        hint = t["intro"]
        rows = {"setup": t["welcome"], "examples": t["examples"],
                "settings": t["settings"] + "…", "freefall": ff}
    else:
        hint = t["local_info"] if mode == "local" else t[mode + "_status"].format(names[provider(cfg)])
        hint = LANGUAGES[lang] + "  ·  " + hint
        if session.active():
            rows = {"stop": t["stop"]}
        else:
            rows = {"toggle": t["toggle"], "once": t["once"], "dictate": t["dictate"],
                    "freefall": ff, "tasks": tr(cfg, "tasks")}
        rows.update(examples=t["examples"], settings=t["settings"] + "…")
    return dialog(t, "OMVOID Voice", rows, hint)


def menu(cfg, save, run):
    page, selected = "home", None
    while True:
        language = cfg["language"]
        t = labels(cfg)
        names = dict(PROVIDERS, off=t["off"], custom=t["custom"])
        profiles = profile_names(cfg)
        voices = {"auto": t["auto"]}
        voices.update({v: v.split("-", 1)[1].capitalize() for v in models.VOICES[cfg["reply_language"]]})
        freefall = freefall_command()
        if page == "home":
            key = home(cfg, t, names, freefall)
            if not key:
                return
        elif page == "tasks":
            rows = {"screen": t["screen"], "project": tr(cfg, "project"), "code": tr(cfg, "code")}
            if cfg["mode"] != "cloud":
                rows["plan"] = tr(cfg, "plan")
            rows["back"] = t["previous"]
            key = dialog(t, tr(cfg, "tasks").rstrip("…"), rows)
        else:
            if page == "settings":
                rows = {"language": t["language"] + "\t" + LANGUAGES[language],
                        "speech": t["speech"] + "…",
                        "mode": t["mode"] + "\t" + t[cfg["mode"]],
                        "brain": t["brain"] + "\t" + names[cfg["brain"]],
                        "models": t["models"] + "…", "doctor": t["doctor"]}
                hint = t[cfg["mode"] + "_info"]
            elif page == "models":
                rows = model_rows(cfg, t)
                if selected is None and "setup" not in rows:
                    selected = models.profile(cfg)
                summary = "" if "setup" in rows else t["all_ready"] + "  "
                hint = f"{LANGUAGES[language]}  ·  {summary}{t['details']}"
            else:
                rows = {"reply_language": t["reply_language"] + "\t" + LANGUAGES[cfg["reply_language"]],
                        "voice": t["voice"] + "\t" + voices[cfg["voice"]],
                        "profile": t["profile"] + "\t" + profiles[cfg["profile"]]}
                for option in ("speak", "interrupt", "smart_turn"):
                    rows[option] = t[option] + "\t" + t["on" if cfg[option] else "off"]
                hint = t["speech_hint"]
            rows["back"] = t["previous"]
            key = dialog(t, t[page], rows, hint, selected=selected)
        if not key or key == "back":
            page, selected = ("settings", page) if page in ("speech", "models") else ("home", None)
            continue
        if key in ("tasks", "settings", "speech", "models"):
            page, selected = key, None
            continue
        selected = key
        if page == "models":
            if key == "setup":
                cfg = run(key) or cfg
            else:
                patch = choose_model(cfg, t, key, rows[key].split("\t")[0])
                if patch and any(cfg[k] != v for k, v in patch.items()):
                    cfg = save(patch)
            continue
        if key in ("toggle", "stop", "once", "dictate", "screen", "setup", "project", "code", "plan"):
            # A completed first download returns to the menu with the mic still off.
            configured = run(key)
            if not configured:
                return
            cfg = configured
            page = "home"
            continue
        if key == "freefall" and freefall:
            subprocess.Popen(freefall, stdin=subprocess.DEVNULL, start_new_session=True)
            return
        if key in ("doctor", "freefall"):
            command = ([ROOT / "bin/omvoid-voice", "doctor"] if key == "doctor"
                       else [ROOT / "bin/omvoid-install-freefall"])
            subprocess.run([ROOT / "bin/omvoid-launch-tui", ROOT / "bin/omvoid-menu", "--run", *command],
                           env=dict(os.environ, TERMINAL="alacritty"), check=True)
            return
        if key == "examples":
            dialog(t, t[key], dict(enumerate(actions.examples(language))), t["examples_hint"])
            continue
        if key == "brain":
            patch = provider_settings(t, names)
        elif key in ("speak", "interrupt", "smart_turn"):
            patch = {key: not cfg[key]}
        else:
            inputs = {}
            for code, name in LANGUAGES.items():
                model = models.profile(dict(language=code, profile=language_profile(cfg, code)))
                inputs[code] = name + " · " + models.RECOGNIZERS[model]
            choices = {"language": inputs, "reply_language": {"auto": t["auto"], **LANGUAGES},
                       "profile": profiles, "voice": voices,
                       "mode": {mode: t[mode] + " · " + t[mode + "_info"]
                                for mode in ("local", "hybrid", "cloud")}}
            if key == "profile":
                for profile in profiles:
                    model = models.profile({**cfg, "profile": profile})
                    profiles[profile] += "\t" + model_status(cfg, t, model)
            if key == "voice":
                for voice in models.VOICES[cfg["reply_language"]]:
                    voices[voice] += "\t" + model_status(cfg, t, voice)
            value = dialog(t, t[key], choices[key], selected=cfg[key])
            if not value:
                continue
            patch = {key: value}
            if key == "mode" and value != "local":
                if cfg["brain"] == "off" or (value == "cloud" and cfg["brain"] not in EXTERNAL):
                    hint = t["external" if value == "cloud" else "first"]
                    subprocess.run(rofi() + ["-e", hint])
                    continue
                if cfg["brain"] in EXTERNAL and not consent(t, value, names, cfg):
                    continue
        if patch:
            cfg = save(patch)
