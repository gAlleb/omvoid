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
from settings import tr


ROOT = Path(__file__).resolve().parents[2]
THEME = ROOT / "default/rofi/omvoid-menu.rasi"
LANGUAGES = {"en": "English", "ru": "Русский", "de": "Deutsch", "es": "Español"}
PROVIDERS = {"off": "", "builtin": "Qwen3 0.6B · offline",
             "ollama": "Ollama", "local": "OpenAI API · localhost:1234",
             "codex": "Codex CLI", "claude": "Claude CLI", "gemini": "Gemini CLI",
             "openai": "OpenAI", "openrouter": "OpenRouter", "custom": ""}
KEYS = {"openai": "OPENAI_API_KEY", "openrouter": "OPENROUTER_API_KEY",
        "custom": "VOICE_API_KEY", "gemini": "GEMINI_API_KEY"}
PRIVATE = {"off", "builtin", "ollama", "local"}

# Each row follows the order of LANGUAGES.
LABELS = {
    "search": ("Search…", "Поиск…", "Suchen…", "Buscar…"),
    "back": ("Esc to go back", "Esc — назад", "Esc zum Zurückgehen", "Esc para volver"),
    "keys": ("Enter to select · Esc to close", "Enter — выбрать · Esc — закрыть",
             "Enter zum Auswählen · Esc zum Schließen", "Enter para elegir · Esc para cerrar"),
    "toggle": ("Start / stop listening", "Начать / остановить прослушивание",
               "Zuhören starten / beenden", "Iniciar / detener la escucha"),
    "once": ("Listen once", "Принять одну фразу", "Einmal zuhören", "Escuchar una vez"),
    "screen": ("Ask about the screen…", "Задать вопрос об экране…",
               "Frage zum Bildschirm…", "Preguntar sobre la pantalla…"),
    "freefall": ("Control the screen with Freefall", "Управление экраном через Freefall",
                 "Bildschirm mit Freefall steuern", "Controlar la pantalla con Freefall"),
    "install_freefall": ("Install Freefall…", "Установить Freefall…",
                         "Freefall installieren…", "Instalar Freefall…"),
    "examples": ("Example commands", "Примеры команд", "Beispielbefehle", "Ejemplos de comandos"),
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
    "brain": ("AI provider", "Провайдер ИИ", "KI-Anbieter", "Proveedor de IA"),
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


def dialog(t, title, options=None, message=""):
    args = ["rofi", "-dmenu", "-i", "-no-auto-select", "-theme", str(THEME), "-p", title,
            "-mesg", message or t["back"]]
    if options is None:
        args += ["-format", "f", "-theme-str", 'entry { placeholder: ""; }']
    else:
        style = 'entry { placeholder: "' + t["search"] + '"; }'
        # Show the voice controls below the tenth row even on a 720p display.
        if len(options) > 10:
            style += ' listview { lines: 14; } element { padding: 3px 10px; }'
        args += ["-no-custom", "-format", "i", "-theme-str", style]
    result = subprocess.run(args, input="\n".join(options.values()) if options else "",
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
    choices["gemini"] += "   · " + KEYS["gemini"]
    brain = dialog(t, t["brain"], choices)
    if not brain:
        return
    # Never carry a previous provider's endpoint or key variable into a new one.
    patch = dict(brain=brain, mode="local", model="", endpoint="", key_env=KEYS.get(brain, ""))
    if brain in ("ollama", "local", "openai", "openrouter", "custom"):
        hint = t["key"] + " · " + KEYS[brain] if brain in KEYS else names[brain]
        model = dialog(t, t["model"], message=hint)
        if not model:
            return
        patch["model"] = model
    if brain == "custom":
        endpoint = dialog(t, t["url"], message="https://example.org/v1")
        if not endpoint:
            return
        try:
            url = urlsplit(endpoint)
            if (url.scheme != "https" or not url.hostname or url.port == 0 or url.username is not None
                    or url.query or url.fragment or "\\" in endpoint or any(c.isspace() for c in endpoint)):
                raise ValueError
        except ValueError:
            subprocess.run(["rofi", "-theme", str(THEME), "-e", t["invalid"]])
            return
        patch["endpoint"] = endpoint
    if brain not in PRIVATE:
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


def menu(cfg, save, run):
    while True:
        language = cfg["language"]
        index = list(LANGUAGES).index(language)
        t = {key: row[index] for key, row in LABELS.items()}
        names = dict(PROVIDERS, off=t["off"], custom=t["custom"])
        profiles = profile_names(cfg)
        voices = {"auto": t["auto"]}
        voices.update({v: v.split("-", 1)[1].capitalize() for v in models.VOICES[cfg["reply_language"]]})
        values = {"mode": t[cfg["mode"]], "brain": names[cfg["brain"]],
                  "language": LANGUAGES[language], "reply_language": LANGUAGES[cfg["reply_language"]],
                  "profile": profiles[cfg["profile"]], "voice": voices[cfg["voice"]],
                  "speak": t["on" if cfg["speak"] else "off"]}
        rows = {k: t[k] for k in ("toggle", "once")}
        rows["tasks"] = tr(cfg, "tasks")
        freefall = freefall_command()
        rows["freefall"] = t["freefall" if freefall else "install_freefall"]
        rows.update({k: t[k] for k in ("examples", "setup")})
        rows.update({k: f"{t[k]}   ·   {value}" for k, value in values.items()})
        rows["doctor"] = t["doctor"]
        key = dialog(t, "OMVOID Voice", rows, t["keys"])
        if not key:
            return
        if key == "tasks":
            choices = {"screen": t["screen"], "project": tr(cfg, "project"), "code": tr(cfg, "code")}
            if cfg["mode"] != "cloud":
                choices["plan"] = tr(cfg, "plan")
            key = dialog(t, tr(cfg, "tasks"), choices)
            if not key:
                continue
        if key in ("toggle", "once", "screen", "setup", "project", "code", "plan"):
            # A completed first download returns to the menu with the mic still off.
            configured = run(key)
            if not configured:
                return
            cfg = configured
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
            dialog(t, t[key], dict(enumerate(actions.examples(language))))
            continue
        if key == "brain":
            patch = provider_settings(t, names)
        elif key == "speak":
            patch = {"speak": not cfg["speak"]}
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
                if cfg["brain"] == "off" or (value == "cloud" and cfg["brain"] in PRIVATE):
                    hint = t["external" if value == "cloud" else "first"]
                    subprocess.run(["rofi", "-theme", str(THEME), "-e", hint])
                    continue
                if cfg["brain"] not in PRIVATE and not consent(t, value, names, cfg):
                    continue
        if patch:
            cfg = save(patch)
