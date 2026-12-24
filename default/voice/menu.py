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
from settings import CHOICES, EXTERNAL, INTERNAL, language_profile, load, provider, source_name, tr, user_effects


ROOT = Path(__file__).resolve().parents[2]
THEME = Path(__file__).with_name("menu.rasi")
LANGUAGES = {"en": "English", "ru": "Русский", "de": "Deutsch", "es": "Español"}
PROVIDERS = {"off": "", "builtin": "Qwen3 0.6B · offline", "qwen4": "Qwen3 4B · offline",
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
    "permissions": ("Agent and permissions", "Агент и разрешения", "Agent und Berechtigungen", "Agente y permisos"),
    "confirmations": ("Confirmations", "Подтверждения", "Bestätigungen", "Confirmaciones"),
    "confirmations_hint": ("Without confirmations, Voice acts and shares data with the selected AI immediately.",
                           "Без подтверждений Voice сразу выполняет команды и отправляет данные выбранному ИИ.",
                           "Ohne Bestätigung führt Voice Aufgaben sofort aus und sendet Daten an die gewählte KI.",
                           "Sin confirmaciones, Voice actúa y envía datos a la IA elegida de inmediato."),
    "project_access": ("Project access", "Доступ к проекту", "Projektzugriff", "Acceso al proyecto"),
    "project_edit": ("Edits through Voice", "Правки через Voice", "Änderungen über Voice", "Cambios mediante Voice"),
    "agent_model": ("AI for tasks and answers", "ИИ для задач и ответов",
                    "KI für Aufgaben und Antworten", "IA para tareas y respuestas"),
    "desktop_agent": ("App control", "Управление приложениями", "App-Steuerung", "Control de aplicaciones"),
    "ask": ("Ask every time", "Спрашивать каждый раз", "Jedes Mal fragen", "Preguntar siempre"),
    "agent_desktop": ("Where to work", "Где выполнять задачи", "Arbeitsbereich", "Dónde trabajar"),
    "private": ("Separate Mango desktop", "Отдельный стол Mango", "Eigener Mango-Desktop", "Escritorio Mango aparte"),
    "window": ("Window focused when you start speaking", "Активное окно в начале фразы",
               "Aktives Fenster zu Beginn der Anfrage", "Ventana activa al empezar a hablar"),
    "agent_browser": ("Browser with a separate profile", "Браузер с отдельным профилем",
                      "Browser mit eigenem Profil", "Navegador con perfil independiente"),
    "agent_progress": ("Show progress", "Показывать ход работы", "Fortschritt anzeigen", "Mostrar progreso"),
    "open_project": ("Open project and choose permissions…", "Открыть проект и выбрать права…",
                     "Projekt öffnen und Rechte wählen…", "Abrir proyecto y elegir permisos…"),
    "permissions_hint": ("Voice asks before controlling your window or opening a browser.\nChoose file permissions when opening a project.",
                         "Подтверждай доступ к окну и запуск браузера каждый раз.\nПрава на файлы выбираешь при открытии проекта.",
                         "Aktives Fenster und Browserstart jedes Mal bestätigen.\nDateirechte beim Öffnen des Projekts wählen.",
                         "Confirma cada uso de la ventana activa o inicio del navegador.\nElige permisos de archivo al abrir un proyecto."),
    "advanced": ("Advanced", "Дополнительно", "Erweitert", "Avanzado"),
    "router": ("Command suggestions from Qwen", "Подсказки Qwen для команд",
               "Befehlsvorschläge von Qwen", "Sugerencias de comandos de Qwen"),
    "voice_confirm": ("Confirm actions by voice", "Подтверждать действия голосом",
                      "Aktionen per Sprache bestätigen", "Confirmar acciones por voz"),
    "confirm_close": ("Confirm window closing", "Подтверждать закрытие окон",
                      "Schließen von Fenstern bestätigen", "Confirmar el cierre de ventanas"),
    "advanced_hint": ("Qwen suggests one action. Your chosen AI answers questions and makes plans.",
                      "Qwen подсказывает одно действие. Выбранный ИИ отвечает и составляет планы.",
                      "Qwen schlägt eine Aktion vor. Die gewählte KI antwortet und plant.",
                      "Qwen sugiere una acción. La IA elegida responde y crea planes."),
    "speech_server": ("Speech server", "Сервер речи", "Sprachserver", "Servidor de voz"),
    "remote_stt": ("Send audio to server", "Передавать голос на сервер", "Audio an Server senden", "Enviar audio al servidor"),
    "server_voice": ("Server voice", "Голос с сервера", "Serverstimme", "Voz del servidor"),
    "tts_adapter": ("Voice plug-in", "Модуль озвучки", "Sprachmodul", "Módulo de voz"),
    "remote_warning": ("Audio leaves this device. Desktop actions and external AI are disabled.",
                       "Аудио уходит на сервер. Управление рабочим столом и внешний ИИ отключены.",
                       "Audio geht an den Server. Desktopbefehle und externe KI sind gesperrt.",
                       "El audio sale del dispositivo. Se desactivan las acciones y la IA externa."),
    "send_replies": ("Send reply text to the speech server?", "Отправлять текст ответов на сервер озвучки?",
                     "Antworten an den Sprachserver senden?", "¿Enviar las respuestas al servidor de voz?"),
    "speech": ("Speech and voice", "Речь и голос", "Sprache und Stimme", "Habla y voz"),
    "idle_timeout": ("Stop after silence", "Отключение при тишине", "Bei Stille beenden", "Terminar tras un silencio"),
    "until_stopped": ("Until stopped", "До команды «Стоп»", "Bis zum Stopp", "Hasta detenerlo"),
    "seconds": ("{} s", "{} с", "{} s", "{} s"),
    "minutes": ("{} min", "{} мин", "{} Min.", "{} min"),
    "effect": ("Appearance", "Оформление", "Darstellung", "Apariencia"),
    "panel": ("Panel", "Панель", "Leiste", "Panel"),
    "edge": ("Edge glow", "Подсветка края", "Leuchtender Rand", "Borde luminoso"),
    "halo": ("Halo", "Кольцо", "Lichtring", "Anillo"),
    "ribbons": ("Ribbons", "Ленты", "Bänder", "Cintas"),
    "welcome": ("Set up voice control", "Настроить голосовое управление",
                "Sprachsteuerung einrichten", "Configurar el control por voz"),
    "intro": ("Choose your language and download offline speech. No account needed.",
              "Выбери язык и скачай модели речи. Можно без аккаунта и без облака.",
              "Sprache wählen und lokale Sprachmodelle laden. Kein Konto nötig.",
              "Elige tu idioma y descarga los modelos de voz locales. No necesitas cuenta."),
    "hybrid_status": ("Local commands  ·  Questions → {}", "Команды локально  ·  Вопросы → {}",
                      "Lokale Befehle  ·  Fragen → {}", "Órdenes locales  ·  Preguntas → {}"),
    "local_status": ("Private  ·  Questions → {}", "Локальный  ·  Вопросы → {}",
                     "Lokal  ·  Fragen → {}", "Local  ·  Preguntas → {}"),
    "cloud_status": ("All speech → {}", "Все фразы → {}", "Alle Sätze → {}", "Todas las frases → {}"),
    "speech_hint": ("Speaker interruption requires PipeWire WebRTC and voice interruption.",
                    "Для динамиков нужны WebRTC в PipeWire и включённое прерывание голосом.",
                    "Lautsprecher benötigen PipeWire WebRTC und Sprachunterbrechung.",
                    "Los altavoces requieren PipeWire WebRTC e interrupción por voz."),
    "speaker_interrupt": ("Interrupt on speakers", "Перебивать при работе через динамики",
                          "Über Lautsprecher unterbrechen", "Interrumpir con altavoces"),
    "duck": ("Lower media volume while listening", "Приглушать музыку и видео",
             "Medien leiser stellen", "Bajar la música y los vídeos"),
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
    "examples_hint": ("Search by topic or phrase. Say it during a conversation. Enter only closes the list.",
                      "Ищи по теме или фразе. Команду произнеси во время разговора. Enter закрывает список.",
                      "Nach Thema oder Satz suchen. Im Gespräch laut sagen. Enter schließt die Liste.",
                      "Busca por tema o frase. Dila durante la conversación. Intro cierra la lista."),
    "personal": ("My phrases", "Мои фразы", "Meine Sätze", "Mis frases"),
    "models": ("Local models", "Локальные модели", "Lokale Modelle", "Modelos locales"),
    "setup": ("Download for current settings", "Скачать для текущих настроек",
              "Für aktuelle Einstellungen laden", "Descargar para la configuración actual"),
    "installed": ("Downloaded", "Скачано", "Installiert", "Descargado"),
    "selected": ("Selected", "Выбрано", "Ausgewählt", "Seleccionado"),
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
    "recommended": ("Suggested for this CPU and RAM", "Рекомендуем для этого компьютера", "Für diese CPU und RAM", "Según CPU y memoria"),
    "storage": ("Disk usage", "Место на диске", "Speicherplatz", "Espacio en disco"),
    "runtime": ("Shared files", "Общие файлы", "Gemeinsame Dateien", "Archivos compartidos"),
    "remove": ("Remove from disk", "Удалить с диска", "Vom Gerät löschen", "Eliminar del disco"),
    "inactive": ("Only unused models can be removed while Voice is idle.",
                 "Останови Voice для удаления. Выбранные модели и общие файлы защищены.",
                 "Nur ungenutzte Modelle bei inaktivem Voice löschen.",
                 "Solo se pueden borrar modelos sin usar con Voice inactivo."),
    "use_voice": ("Choose this voice", "Выбрать этот голос", "Stimme auswählen", "Elegir esta voz"),
    "preview": ("Listen to a sample", "Послушать пример", "Probe anhören", "Escuchar una muestra"),
    "sample": ("This is how I sound. How can I help?", "Так звучит мой голос. Чем могу помочь?",
               "So klingt meine Stimme. Wie kann ich helfen?", "Así suena mi voz. ¿En qué puedo ayudarte?"),
    "qwen4_help": ("Offline text model for harder questions and plans. Slower than 0.6B on CPU.",
                   "Для сложных вопросов и планов без сети. Только текст. Работает медленнее 0.6B.",
                   "Offline-Textmodell für komplexe Fragen und Pläne. Langsamer als 0.6B.",
                   "Modelo de texto sin conexión para preguntas y planes complejos. Más lento que 0.6B."),
    "builtin_help": ("Small offline text model for simple questions. Check the steps in its plans.",
                     "Небольшая модель для простых вопросов без сети. Проверяй шаги в её планах.",
                     "Kleines Offline-Textmodell für einfache Fragen. Prüfe die Schritte im Plan.",
                     "Modelo pequeño sin conexión para preguntas sencillas. Revisa los pasos del plan."),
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
    "local_info": ("Local AI only", "Только локальный ИИ", "Nur lokale KI", "Solo IA local"),
    "hybrid_info": ("Local commands, AI for answers and plans", "Команды локально, ответы и планы от ИИ",
                    "Lokale Befehle, KI für Antworten und Pläne", "Comandos locales, IA para respuestas y planes"),
    "cloud_info": ("No desktop commands", "Без команд рабочего стола",
                   "Keine Desktop-Befehle", "Sin comandos de escritorio"),
    "brain": ("AI for answers and plans", "ИИ для ответов и планов",
              "KI für Antworten und Pläne", "IA para respuestas y planes"),
    "custom": ("Custom HTTPS API", "Свой API по HTTPS", "Eigene HTTPS-API", "API HTTPS propia"),
    "missing": ("CLI not found", "CLI не найден", "CLI fehlt", "No se encontró la CLI"),
    "model": ("Model name", "Название модели", "Modellname", "Nombre del modelo"),
    "url": ("HTTPS endpoint", "Адрес API по HTTPS", "HTTPS-Endpunkt", "URL de la API HTTPS"),
    "invalid": ("Check the HTTPS URL. Leave out keys and query parameters.",
                "Проверь адрес HTTPS. Ключи и параметры запроса указывать нельзя.",
                "HTTPS-Adresse ohne Schlüssel und Abfrageparameter eingeben.",
                "Usa una URL HTTPS sin claves ni parámetros de consulta."),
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


def examples(cfg):
    groups = {}
    if cfg["mode"] != "cloud" and not cfg["remote_stt"] and (phrases := session.routines.names()):
        groups[labels(cfg)["personal"]] = phrases
    return groups | actions.example_groups(cfg)


def idle_label(t, seconds):
    if not seconds:
        return t["until_stopped"]
    return t["seconds"].format(seconds) if seconds % 60 else t["minutes"].format(seconds // 60)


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


def confirm(cfg, t, title, accept, message=""):
    return not cfg["confirmations"] or dialog(t, title, {False: t["cancel"], True: accept}, message)


def error(cfg, message):
    if cfg["confirmations"]:
        subprocess.run(rofi() + ["-e", message])
    else:
        from main import notify
        notify(message, error=True)


def consent(cfg, t, mode, names, settings):
    provider = names[settings["brain"]]
    if settings["brain"] == "custom":
        provider = urlsplit(settings["endpoint"]).netloc
    message = t["ask_" + mode].format(escape(provider))
    return confirm(cfg, t, t[mode], t["allow"], message)


_CREDENTIALS = {
    "installed": ("CLI installed", "CLI установлен", "CLI installiert", "CLI instalada"),
    "check": ("Check sign-in", "Проверить вход", "Anmeldung prüfen", "Comprobar sesión"),
    "skip": ("Use without checking", "Выбрать без проверки", "Ohne Prüfung auswählen", "Usar sin comprobar"),
    "signed_in": ("Signed in", "Вход выполнен", "Angemeldet", "Sesión iniciada"),
    "failed": ("Couldn't confirm sign-in. Check the CLI in a terminal.",
               "Не удалось подтвердить вход. Проверь авторизацию в терминале.",
               "Anmeldung nicht bestätigt. Prüfe die CLI im Terminal.",
               "No se pudo confirmar la sesión. Comprueba la CLI en la terminal."),
    "key": ("API key", "Ключ API", "API-Schlüssel", "Clave de API"),
    "env": ("Environment variable", "Переменная окружения", "Umgebungsvariable", "Variable de entorno"),
    "saved": ("Use key from keyring", "Взять ключ из связки", "Schlüssel aus Schlüsselbund", "Usar clave del llavero"),
    "store": ("Save or replace key in keyring", "Сохранить или заменить ключ в связке",
              "Im Schlüsselbund speichern oder ersetzen", "Guardar o reemplazar la clave en el llavero"),
    "error": ("Check the API key, secret-tool and the desktop keyring.",
              "Проверь ключ API, secret-tool и системную связку ключей.",
              "API-Schlüssel, secret-tool und Schlüsselbund prüfen.",
              "Comprueba la clave, secret-tool y el llavero del escritorio."),
}


def _secret_input(title, t, save):
    import review
    return review.entry(title, t["cancel"], save, secret=True)


def answer_key(cfg):
    brain = provider(cfg)
    return local_ai.choice(cfg) if brain == "builtin" else brain


def provider_settings(t, names, cfg, *, mode=None):
    i = list(LANGUAGES).index(cfg["language"])
    c = {key: labels[i] for key, labels in _CREDENTIALS.items()}
    found = brains.available()
    choices = names.copy()
    for key in ("ollama", "codex", "claude", "gemini"):
        choices[key] += "\t" + (c["installed"] if key in found else t["missing"])
    choices["gemini"] += " · " + c["key"]
    if mode == "hybrid":
        del choices["off"]
    elif mode == "cloud":
        choices = {key: label for key, label in choices.items() if key in EXTERNAL}
    current = answer_key(cfg)
    brain = dialog(t, t["brain"], choices, selected=current)
    if not brain or (brain == current and brain in local_ai.NAMES):
        return
    if brain in ("codex", "claude", "gemini") and brain not in found:
        error(cfg, t["missing"])
        return
    if brain in ("codex", "claude") and cfg["confirmations"]:
        pick = dialog(t, names[brain], {"check": c["check"], "skip": c["skip"]})
        if not pick:
            return
        if pick == "check":
            if not brains.signed_in(brain):
                error(cfg, c["failed"])
                return
            names = {**names, brain: names[brain] + " · " + c["signed_in"]}
    # Never carry a previous provider's endpoint or key variable into a new one.
    patch = provider_defaults(brain, mode or cfg["mode"])
    if brain in ("ollama", "local", "openai", "openrouter", "custom"):
        model = dialog(t, t["model"], message=names[brain])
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
            error(cfg, t["invalid"])
            return
        patch["endpoint"] = endpoint
    if brain in EXTERNAL:
        if not consent(cfg, t, mode or "hybrid", names, patch):
            return
        patch["mode"] = mode or "hybrid"
    if brain in brains.KEYS:
        same = cfg["brain"] == brain and (brain != "custom" or cfg["endpoint"] == patch["endpoint"])
        previous = cfg["key_env"] if same else ""
        if previous and previous != brains.KEYRING:
            patch["key_env"] = previous
        destination = patch["endpoint"] or names[brain]
        rows = {"env": f"{c['env']} · {patch['key_env']}", "saved": c["saved"], "store": c["store"]}
        choice = dialog(t, c["key"], rows, escape(destination), selected="saved" if previous == brains.KEYRING else "env")
        if not choice:
            return
        if choice != "env":
            patch["key_env"] = brains.KEYRING
            try:
                if choice == "store":
                    secret = _secret_input(c["key"] + " · " + destination, t, c["store"])
                    if not secret:
                        return
                    brains.keyring(brain, patch, store=secret)
                else:
                    brains.keyring(brain, patch)
            except (ImportError, OSError, RuntimeError, ValueError):
                error(cfg, c["error"])
                return
    return patch


def provider_defaults(brain, mode="local"):
    model = "4b" if brain == "qwen4" else ""
    if model:
        brain = "builtin"
    mode = "hybrid" if mode == "hybrid" and brain in INTERNAL else "local"
    return dict(brain=brain, mode=mode, model=model, endpoint="", key_env=brains.KEYS.get(brain, ""))


def profile_names(cfg):
    lang = cfg["language"]
    default = models.RECOGNIZERS[models.BY_LANGUAGE[lang]]
    i = list(LANGUAGES).index(lang)
    return {"auto": f"{LABELS['by_language'][i]} · {default}",
            "parakeet": f"Parakeet v3 · {LABELS['detect'][i]}", "tiny": f"Whisper Tiny · {lang.upper()}"}


def model_status(cfg, t, key):
    if key in local_ai.NAMES:
        amount = local_ai.download_mb(key == "qwen4")
        selected = provider(cfg) == "builtin" and local_ai.choice(cfg) == key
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
        pending += local_ai.download_mb(cfg["model"] == "4b")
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
    for key, name in local_ai.NAMES.items():
        rows[key] = f"{name}\t{t['answers']}  ·  {model_status(cfg, t, key)}"
    groups, _ = models.storage(cfg)
    if groups:
        amount = models.disk_mb(p for group in groups.values() for p in group)
        rows["storage"] = f"{t['storage']}…\t{amount:.0f} {t['mb']}"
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
    elif key in local_ai.NAMES:
        active = provider(cfg) == "builtin" and local_ai.choice(cfg) == key
        choices[key] = t["selected"] if active else t["use"]
    choices["back"] = t["previous"]
    pick = dialog(t, title, choices, t[key + "_help"], selected=models.voice(cfg) if key == "piper" else language)
    if not pick or pick == "back":
        return
    if key == "piper":
        return choose_voice(cfg, t, pick)
    if key == "smart_turn":
        return {key: not cfg[key]}
    if key in local_ai.NAMES:
        return None if active else provider_defaults(key, cfg["mode"])
    profile = "auto" if key == models.BY_LANGUAGE[pick] else key
    return dict(profile=profile) if pick == language else dict(language=pick, profile=profile)


def recommendation(cfg, t):
    speech, ai = models.recommend(cfg["language"])
    return f"{t['recommended']} · {models.RECOGNIZERS[speech]} + {local_ai.NAMES[ai]}"


def storage_menu(cfg, t):
    groups, active = models.storage(cfg)
    labels = {**models.RECOGNIZERS, **local_ai.NAMES, "smart-turn": "Smart Turn", "runtime": t["runtime"]}
    rows = {}
    for key, paths in groups.items():
        name = labels.get(key, "Piper · " + key)
        mark = "✓ " if key in active else "" if cfg["confirmations"] else t["remove"] + " · "
        rows[key] = f"{mark}{name}\t{models.disk_mb(paths):.1f} {t['mb']}"
    key = dialog(t, t["storage"], {**rows, "back": t["previous"]}, t["inactive"])
    if key in groups and key not in active and not session.active():
        if confirm(cfg, t, t["remove"], t["remove"], rows[key].replace("\t", " · ")):
            models.remove(key)


def voice_patch(cfg, voice):
    patch = dict(voice=voice, speak=True)
    if cfg.get("tts_adapter") or cfg.get("server_voice"):
        patch.update(tts_adapter="", server_voice="")
    code = voice.split("-", 1)[0]
    if code != cfg["reply_language"]:
        patch["reply_language"] = code
    return patch


def ensure_voice(cfg, patch):
    candidate = {**cfg, **patch}
    keys = [k for k in models.synthesis_assets(candidate) if not models.installed(k)]
    if keys:
        t = labels(cfg)
        option = f"{tr(cfg, 'download')} · {models.megabytes(keys):.1f} {t['mb']}"
        if not confirm(cfg, t, "Piper · " + patch["voice"], option):
            return False
        models.install(candidate, keys=keys)
    return True


def sample(cfg):
    return LABELS["sample"][list(LANGUAGES).index(cfg["reply_language"])]


def choose_voice(cfg, t, voice):
    from speech import Speech
    patch = voice_patch(cfg, voice)
    rows = {"preview": t["preview"], "use": t["use_voice"], "back": t["previous"]}
    while True:
        pick = dialog(t, "Piper · " + voice, rows, t["piper_help"])
        if pick == "use":
            return patch
        if pick != "preview" or session.active() or not ensure_voice(cfg, patch):
            return
        candidate = {**cfg, **patch}
        Speech(candidate, synthesis=True).say(sample(candidate))


def freefall_command():
    # Older OMVOID installs have the tray helper but no symlink on PATH.
    folder = Path.home() / ".local/share/freefall-skydive"
    if all(shutil.which(str(folder / name)) for name in ("mango-tray", "freefall")):
        return [folder / "mango-tray"]
    binary = shutil.which("freefall")
    return [binary, "--mode", "linux", "--bar"] if binary else None


def launch_freefall(*, wait=False):
    cmd = freefall_command()
    if cmd:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)
        return
    cmd = [ROOT / "bin/omvoid-launch-tui", ROOT / "bin/omvoid-menu", "--run", ROOT / "bin/omvoid-install-freefall"]
    env = dict(os.environ, TERMINAL="alacritty")
    if wait:
        subprocess.run(cmd, env=env, check=True)
    else:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True, env=env)


def home(cfg, t, names, freefall):
    lang, mode = cfg["language"], cfg["mode"]
    ff = t["freefall" if freefall else "install_freefall"]
    if not models.installed("silero"):
        hint = t["intro"]
        rows = {"setup": t["welcome"], "examples": t["examples"],
                "settings": t["settings"] + "…", "freefall": ff}
    else:
        hint = t[mode + "_status"].format(names[answer_key(cfg)])
        if cfg["remote_stt"]:
            hint = t["remote_warning"]
        elif cfg["server_voice"]:
            hint = tr(cfg, "remote_output")
        hint = LANGUAGES[lang] + "  ·  " + hint
        if session.active():
            rows = {"stop": t["stop"]}
        else:
            rows = {"toggle": t["toggle"], "once": t["once"], "dictate": t["dictate"],
                    "freefall": ff, "tasks": tr(cfg, "tasks")}
        if cfg["remote_stt"]:
            rows.pop("tasks", None)
            rows.pop("dictate", None)
        rows.update(examples=t["examples"], settings=t["settings"] + "…")
    return dialog(t, "OMVOID Voice", rows, hint)


def menu(cfg, save, run):
    page, selected = "home", None
    settings_pages = ("speech", "models", "permissions", "advanced")
    custom = {name: path.stem for name, path in user_effects().items()}
    while True:
        language = cfg["language"]
        t = labels(cfg)
        t.update(custom)
        if not cfg["confirmations"]:
            t["ask"] = t["on"]
        confirmations = t["confirmations"] + "\t" + t["on" if cfg["confirmations"] else "off"]
        access = {"read": tr(cfg, "agent_read"), "edit": t["project_edit"]}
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
            rows = {"type": tr(cfg, "type"), "computer": tr(cfg, "computer"),
                    "screen": t["screen"], "project": tr(cfg, "project"), "code": tr(cfg, "code")}
            if cfg["mode"] != "cloud":
                rows["plan"] = tr(cfg, "plan")
            if session.tasks.agent_enabled(cfg):
                rows = {"agent": tr(cfg, "agent") + "\t" + names[provider(cfg)], **rows}
            rows["back"] = t["previous"]
            key = dialog(t, tr(cfg, "tasks").rstrip("…"), rows)
        else:
            if page == "settings":
                rows = {"language": t["language"] + "\t" + LANGUAGES[language],
                        "speech": t["speech"] + "…",
                        "effect": t["effect"] + "\t" + t[cfg["effect"]],
                        "mode": t["mode"] + "\t" + t[cfg["mode"]],
                        "brain": t["brain"] + "\t" + names[answer_key(cfg)],
                        "confirmations": confirmations,
                        "permissions": t["permissions"] + "…",
                        "models": t["models"] + "…", "advanced": t["advanced"] + "…", "doctor": t["doctor"]}
                hint = t[cfg["mode"] + "_info"]
                if cfg["server_voice"] or cfg["remote_stt"]:
                    hint = tr(cfg, "remote_input" if cfg["remote_stt"] else "remote_output")
                hint += "\n" + t["confirmations_hint"]
            elif page == "permissions":
                model = source_name(cfg) if provider(cfg) != "off" else t["off"]
                rows = {"brain": t["agent_model"] + "\t" + model, "confirmations": confirmations}
                if cfg["remote_stt"] or cfg["mode"] == "cloud":
                    hint = t["remote_warning" if cfg["remote_stt"] else "cloud_info"]
                else:
                    hint = t["permissions_hint"] if cfg["confirmations"] else t["confirmations_hint"]
                    for option in ("desktop_agent", "agent_desktop"):
                        rows[option] = t[option] + "\t" + t[cfg[option]]
                    for option in ("agent_browser", "agent_progress"):
                        rows[option] = t[option] + "\t" + t["on" if cfg[option] else "off"]
                    if session.tasks.agent_enabled(cfg):
                        if not cfg["confirmations"]:
                            rows["project_access"] = t["project_access"] + "\t" + access[cfg["project_access"]]
                        if models.installed("silero") and not session.active():
                            rows["agent"] = t["open_project"] if cfg["confirmations"] else tr(cfg, "agent") + "…"
                hint += "\nSuper+Alt+V — " + t["stop"]
            elif page == "advanced":
                import speech_io
                rows = {}
                hint = t["remote_warning"]
                if not cfg["remote_stt"]:
                    hint = t["cloud_info" if cfg["mode"] == "cloud" else "advanced_hint"]
                    if cfg["mode"] != "cloud":
                        rows["router"] = t["router"] + "\t" + t["on" if cfg["router"] else "off"]
                        if cfg["confirmations"]:
                            rows["confirm_close"] = t["confirm_close"] + "\t" + t["on" if cfg["confirm_close"] else "off"]
                            if not (cfg["tts_adapter"] or cfg["server_voice"]):
                                rows["voice_confirm"] = t["voice_confirm"] + "\t" + t["on" if cfg["voice_confirm"] else "off"]
                    if cfg["tts_adapter"] or speech_io.adapters(cfg["reply_language"]):
                        rows["tts_adapter"] = t["tts_adapter"] + "\t" + (cfg["tts_adapter"] or t["off"])
                rows["speech_server"] = t["speech_server"] + "\t" + (urlsplit(cfg["speech_server"]).hostname or t["off"])
                if cfg["speech_server"]:
                    rows["remote_stt"] = t["remote_stt"] + "\t" + t["on" if cfg["remote_stt"] else "off"]
                    if not cfg["remote_stt"]:
                        rows["server_voice"] = t["server_voice"] + "\t" + (cfg["server_voice"] or t["off"])
            elif page == "models":
                rows = model_rows(cfg, t)
                if selected is None and "setup" not in rows:
                    selected = models.profile(cfg)
                hint = recommendation(cfg, t) + "\n" + t["details"]
            else:
                rows = {"reply_language": t["reply_language"] + "\t" + LANGUAGES[cfg["reply_language"]],
                        "voice": t["voice"] + "\t" + (cfg["server_voice"] or cfg["tts_adapter"] or voices[cfg["voice"]]),
                        "profile": t["profile"] + "\t" + profiles[cfg["profile"]],
                        "idle_timeout": t["idle_timeout"] + "\t" + idle_label(t, cfg["idle_timeout"])}
                for option in ("speak", "interrupt", "speaker_interrupt", "duck", "smart_turn"):
                    rows[option] = t[option] + "\t" + t["on" if cfg[option] else "off"]
                if cfg["remote_stt"]:
                    rows.pop("profile")
                    rows.pop("smart_turn")
                hint = t["remote_warning" if cfg["remote_stt"] else "speech_hint"]
            rows["back"] = t["previous"]
            key = dialog(t, t[page], rows, hint, selected=selected)
        if not key or key == "back":
            page, selected = ("settings", page) if page in settings_pages else ("home", None)
            continue
        if key in ("tasks", "settings", *settings_pages):
            page, selected = key, None
            continue
        selected = key
        if page == "models":
            if key == "storage":
                storage_menu(cfg, t)
            elif key == "setup":
                cfg = run(key) or cfg
            else:
                patch = choose_model(cfg, t, key, rows[key].split("\t")[0])
                if patch and any(cfg[k] != v for k, v in patch.items()):
                    cfg = save(patch)
            continue
        if key in ("toggle", "stop", "once", "dictate", "screen", "setup", "agent", "project", "code", "plan", "type", "computer"):
            # A completed first download returns to the menu with the mic still off.
            configured = run(key)
            if not configured:
                return
            cfg = configured
            page = "home"
            continue
        if key == "freefall":
            launch_freefall(wait=True)
            return
        if key == "doctor":
            command = [ROOT / "bin/omvoid-voice", "doctor"]
            subprocess.run([ROOT / "bin/omvoid-launch-tui", ROOT / "bin/omvoid-menu", "--run", *command],
                           env=dict(os.environ, TERMINAL="alacritty"), check=True)
            return
        if key == "examples":
            rows = (phrase + "\t" + topic for topic, phrases in examples(cfg).items() for phrase in phrases)
            dialog(t, t[key], dict(enumerate(rows)), t["examples_hint"])
            continue
        if key == "brain":
            patch = provider_settings(t, names, cfg)
        elif key == "idle_timeout":
            current = cfg[key]
            options = {n: idle_label(t, n) for n in sorted({30, 45, 60, 120, 300, 600, current}) if n}
            options[0] = t["until_stopped"]
            value = dialog(t, t[key], options, selected=current)
            if value is None or value == current:
                continue
            patch = {key: value}
        elif key == "speech_server":
            option = dialog(t, t[key], {"url": "HTTPS…", "off": t["off"]}, "OMVOID_VOICE_SERVER_KEY")
            if not option:
                continue
            url = dialog(t, t[key], None, "https://…") if option == "url" else ""
            if url is None:
                continue
            patch = dict(speech_server=url, remote_stt=False, server_voice="")
        elif key in ("tts_adapter", "server_voice"):
            import speech_io
            if key == "server_voice" and cfg[key]:
                change = dialog(t, t[key], {"off": t["off"], "list": t[key] + "…"}, cfg[key])
                if not change:
                    continue
                if change == "off":
                    cfg = save({"server_voice": ""})
                    continue
            available = speech_io.voices(cfg) if key == "server_voice" else speech_io.adapters(cfg["reply_language"])
            value = dialog(t, t[key], {"": t["off"], **{v: v for v in available}}, selected=cfg[key])
            if value is None:
                continue
            if value and key == "server_voice" and not confirm(cfg, t, t[key], value, t["send_replies"]):
                continue
            patch = dict(tts_adapter="", server_voice="", speak=True)
            patch[key] = value
        elif key == "remote_stt":
            if not cfg[key] and not confirm(cfg, t, t[key], cfg["speech_server"], t["remote_warning"]):
                continue
            patch = dict(remote_stt=not cfg[key], server_voice="", tts_adapter="")
        elif key in ("speak", "interrupt", "speaker_interrupt", "duck", "smart_turn", "router",
                     "confirmations", "voice_confirm", "confirm_close", "agent_browser", "agent_progress"):
            patch = {key: not cfg[key]}
        else:
            inputs = {}
            for code, name in LANGUAGES.items():
                model = models.profile(dict(language=code, profile=language_profile(cfg, code)))
                inputs[code] = name + " · " + models.RECOGNIZERS[model]
            choices = {"language": inputs, "reply_language": {"auto": t["auto"], **LANGUAGES},
                       "profile": profiles, "voice": voices, "project_access": access,
                       "desktop_agent": {v: t[v] for v in CHOICES["desktop_agent"]},
                       "agent_desktop": {v: t[v] for v in CHOICES["agent_desktop"]},
                       "effect": {effect: t[effect] for effect in (*CHOICES["effect"], *custom)},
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
            if not value or (key in ("mode", "desktop_agent", "agent_desktop") and value == cfg[key]):
                continue
            patch = choose_voice(cfg, t, value) if key == "voice" and value != "auto" else {key: value}
            if key == "voice" and value == "auto":
                patch.update(tts_adapter="", server_voice="")
            if key == "mode" and value != "local":
                # The saved provider may differ from the active offline model.
                try:
                    target = load(patch, persist=False)
                except ValueError:
                    patch = provider_settings(t, names, cfg, mode=value)
                else:
                    if target["brain"] in EXTERNAL and not consent(cfg, t, value, names, target):
                        continue
        if patch:
            cfg = save(patch)
            if key == "effect" and not session.active():
                session.preview_effect(cfg, t[cfg["effect"]])
