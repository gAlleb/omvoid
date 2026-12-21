"""Rofi controls for OMVOID Voice. Persist a provider only after all prompts."""

from html import escape
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

import actions
import brains
import models
import session
from settings import EXTERNAL, provider, tr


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
    "setup": ("Download models…", "Скачать модели…", "Modelle herunterladen…", "Descargar modelos…"),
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
    patch = dict(brain=brain, mode="local", model="", endpoint="", key_env=brains.KEYS.get(brain, ""))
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


def profile_names(cfg):
    lang = cfg["language"]
    default = models.RECOGNIZERS[models.BY_LANGUAGE[lang]]
    i = list(LANGUAGES).index(lang)
    return {"auto": f"{LABELS['by_language'][i]} · {default}",
            "parakeet": f"Parakeet v3 · {LABELS['detect'][i]}", "tiny": f"Whisper Tiny · {lang.upper()}"}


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
        index = list(LANGUAGES).index(language)
        t = {key: row[index] for key, row in LABELS.items()}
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
                        "setup": t["setup"], "doctor": t["doctor"]}
                hint = t[cfg["mode"] + "_info"]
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
            page, selected = ("settings", "speech") if page == "speech" else ("home", None)
            continue
        if key in ("tasks", "settings", "speech"):
            page, selected = key, None
            continue
        selected = key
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
            profile = "tiny" if cfg["profile"] == "tiny" else "auto"
            inputs = {code: name + " · " + models.RECOGNIZERS[models.profile(dict(language=code, profile=profile))]
                      for code, name in LANGUAGES.items()}
            choices = {"language": inputs, "reply_language": {"auto": t["auto"], **LANGUAGES},
                       "profile": profiles, "voice": voices,
                       "mode": {mode: t[mode] + " · " + t[mode + "_info"]
                                for mode in ("local", "hybrid", "cloud")}}
            value = dialog(t, t[key], choices[key])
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
