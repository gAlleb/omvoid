"""Per-user preferences. Language detection needs no network or system change."""
import json
import os
from pathlib import Path
import re
import tempfile

import models

HOME = Path.home()
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "omvoid/voice.json"
if models.PREVIEW:
    CONFIG = Path(models.PREVIEW) / "voice.json"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or HOME / ".local/state") / "omvoid/voice"
LANGUAGES = ("en", "ru", "de", "es")
INTERNAL = {"local", "ollama", "builtin"}
EXTERNAL = {"codex", "claude", "gemini", "openai", "openrouter", "custom"}
CONFIRM_GROUPS = {
    "desktop": ("close", "close_group", "plan", "search", "link", "record", "lock", "awake", "clear"),
    "input": ("terminal", "enter", "input", "insert", "replace", "preview"),
    "agent": ("agent_context", "launch", "press", "fill", "gesture", "browser", "desk", "desk_close", "export"),
    "sharing": ("screen", "page", "text", "planning", "research"),
    "projects": ("project", "files", "edits", "diagnosis"),
    "services": ("provider", "agents", "freefall", "remote_stt", "server_voice", "download", "remove"),
}
CONFIRM_KINDS = tuple(k for group in CONFIRM_GROUPS.values() for k in group)


def requires_confirmation(cfg, kind):
    if kind is None:
        return cfg.get("confirmations", True)
    if isinstance(kind, tuple):
        return any(requires_confirmation(cfg, k) for k in kind)
    if kind not in CONFIRM_KINDS:
        raise ValueError(f"Unknown confirmation: {kind}")
    default = cfg.get("confirm_close", True) if kind == "close_group" else True
    return cfg.get("confirmations", True) and cfg.get("confirm_" + kind, default)


DEFAULT = dict(language="auto", reply_language="auto", profile="auto", profiles={}, speak=True, voice="auto",
               mode="local", brain="off", model="", endpoint="", key_env="", effect="panel",
               idle_timeout=45, silence_ms=550, timeout=60, speed=1.0, microphone="",
               smart_turn=False, interrupt=True, duck=False, speaker_interrupt=False,
               router=False, confirmations=True, voice_confirm=False,
               project_access="read",
               desktop_agent="ask", agent_desktop="private", agent_browser=True, agent_progress=True,
               speech_server="", remote_stt=False, server_voice="", tts_adapter="")
DEFAULT.update({"confirm_" + kind: True for kind in CONFIRM_KINDS})
CHOICES = dict(language=(*LANGUAGES, "auto"), reply_language=(*LANGUAGES, "auto"),
               mode=("local", "hybrid", "cloud"), profile=("auto", "tiny", "parakeet"),
               desktop_agent=("ask", "off"), agent_desktop=("private", "window"),
               project_access=("read", "edit"),
               effect=("panel", "edge", "halo", "ribbons"), brain=INTERNAL | EXTERNAL | {"off"})
RANGES = dict(idle_timeout=(5, 600), silence_ms=(250, 2000), timeout=(1, 300), speed=(0.5, 2.0))


def locale_language():
    locale = next((os.environ[n] for n in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")
                   if os.environ.get(n)), "en")
    code = locale[:2].lower()
    return code if code in LANGUAGES else "en"


def user_effects():
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "omvoid/voice/effects"
    entries = {}
    if folder.is_dir() and not folder.is_symlink():
        for path in sorted(folder.glob("*.py")):
            if not re.fullmatch(r"[a-zA-Z0-9][\w-]{0,47}", path.stem) or path.is_symlink():
                continue
            try:
                st = path.stat()
                if path.is_file() and st.st_uid == os.getuid() and not st.st_mode & 0o022:
                    entries["user:" + path.stem] = path
            except OSError:
                continue
    return entries


def language_profile(cfg, code):
    # An explicit language always leaves Parakeet's automatic detection.
    if code == cfg["language"] and cfg["profile"] != "parakeet":
        return cfg["profile"]
    return cfg["profiles"].get(code, "auto")


def resolve(raw):
    if not isinstance(raw, dict) or raw.keys() - DEFAULT.keys():
        raise ValueError(f"Invalid preference in {CONFIG}")
    cfg = {**DEFAULT, **raw}
    # Older profiles used the same preference for one window and an entire group.
    if "confirm_close_group" not in raw:
        cfg["confirm_close_group"] = cfg["confirm_close"]
    for key, value in cfg.items():
        if key in RANGES:
            lo, hi = RANGES[key]
            if key == "idle_timeout" and type(value) is int and value == 0:
                continue
            if type(value) not in (float, int) or not lo <= value <= hi or (key != "speed" and type(value) != int):
                raise ValueError(f"Expected {key} in {lo}..{hi}")
        elif type(value) != type(DEFAULT[key]) or (isinstance(value, str) and not value.isprintable()):
            raise ValueError(f"Invalid {key}")
        if key == "effect" and value.startswith("user:"):
            if value not in user_effects():
                cfg[key] = "panel"
        elif key in CHOICES and value not in CHOICES[key]:
            raise ValueError(f"Invalid {key}")
    if any(lang not in LANGUAGES or value not in ("auto", "tiny") for lang, value in cfg["profiles"].items()):
        raise ValueError("Invalid language profile")
    if cfg["language"] == "auto":
        cfg["language"] = locale_language()
    if cfg["reply_language"] == "auto":
        cfg["reply_language"] = cfg["language"]
    if cfg["voice"] != "auto" and cfg["voice"] not in models.VOICES[cfg["reply_language"]]:
        raise ValueError("Voice does not match the reply language")
    if cfg["mode"] == "cloud" and cfg["brain"] not in EXTERNAL:
        raise ValueError("Choose an external provider first")
    if cfg["mode"] == "hybrid" and cfg["brain"] == "off":
        raise ValueError("Choose a provider first")
    if cfg["mode"] == "local" and cfg["brain"] in EXTERNAL:
        # Keep the external selection on disk, out of the active offline session.
        import local_ai
        model = local_ai.installed_model(cfg)
        cfg.update(brain="builtin" if model is not None else "off", model=model or "", endpoint="", key_env="")
    if cfg["speech_server"] or cfg["remote_stt"] or cfg["server_voice"] or cfg["tts_adapter"]:
        import speech_io
        speech_io.validate(cfg)
    return cfg


def load(patch=None, *, persist=True):
    raw = json.loads(CONFIG.read_text().strip() or "{}") if CONFIG.exists() else {}
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid preferences in {CONFIG}")
    # Keep existing offline installations usable without a forced download.
    if "smart_turn" not in raw:
        raw["smart_turn"] = models.turn_installed()
    if patch:
        if "effect" in patch and patch["effect"] not in CHOICES["effect"] and patch["effect"] not in user_effects():
            raise ValueError("Invalid effect")
        if "language" in patch or "profile" in patch:
            current = resolve(raw)
            lang = patch.get("language", current["language"])
            if lang == "auto":
                lang = locale_language()
            raw["profile"] = language_profile(current, lang)
            if current["profile"] != "parakeet":
                raw["profiles"] = {**current["profiles"], current["language"]: current["profile"]}
        raw.setdefault("confirm_close_group", raw.get("confirm_close", True))
        raw.update(patch)
        if patch.keys() & {"language", "reply_language"} and "voice" not in patch:
            reply = resolve({**raw, "voice": "auto"})["reply_language"]
            if raw.get("voice") not in models.VOICES[reply]:
                raw["voice"] = "auto"
            if raw.get("tts_adapter"):
                import speech_io
                if raw["tts_adapter"] not in speech_io.adapters(reply):
                    raw["tts_adapter"] = ""
    cfg = resolve(raw)
    if patch and persist:
        CONFIG.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.NamedTemporaryFile("w", dir=CONFIG.parent, delete=False) as out:
            json.dump({**DEFAULT, **raw}, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(out.name, CONFIG)
    if cfg["remote_stt"] and raw.get("reply_language", "auto") == "auto":
        cfg["_follow_speech"] = True
    return cfg


def provider(cfg):
    if (cfg["mode"] == "local" or cfg.get("remote_stt")) and cfg["brain"] not in INTERNAL:
        return "off"
    return cfg["brain"]


def source_name(cfg):
    brain = provider(cfg)
    if brain == "builtin":
        import local_ai
        return local_ai.NAMES[local_ai.choice(cfg)]
    if brain == "off":
        return tr(cfg, "local")
    return {"openai": "OpenAI", "openrouter": "OpenRouter", "custom": "HTTPS", "local": "localhost"}.get(brain, brain.title())


def tr(cfg, key, reply=False):
    code = cfg["reply_language" if reply else "language"]
    return STRINGS[key][LANGUAGES.index(code)]


STRINGS = {
    "draft": ("Draft", "Черновик", "Entwurf", "Borrador"),
    "no_draft": ("No draft. Say “Start a draft”.", "Черновик пуст. Скажи «Начни черновик».",
                 "Kein Entwurf. Sage „Entwurf starten“.", "Sin borrador. Di «Inicia un borrador»."),
    "need_vision": ("This model accepts text only. Try a visible browser page or dictate the error.",
                    "Эта модель работает с текстом. Открой страницу браузера или продиктуй ошибку.",
                    "Dieses Modell braucht Text. Öffne die Seite im Browser oder diktiere den Fehler.",
                    "Este modelo necesita texto. Abre la página en el navegador o dicta el error."),
    "diagnosis": ("Share this diagnosis with the project agent?", "Передать разбор ошибки агенту проекта?",
                  "Diagnose mit dem Projektagenten teilen?", "¿Compartir el diagnóstico con el agente del proyecto?"),
    "clarify": ("Agent asks · reply now", "Агент уточняет · ответь сейчас",
                "Rückfrage · jetzt antworten", "Pregunta del agente · responde ahora"),
    "agent": ("Work with an agent", "Поручить задачу агенту", "Mit einem Agenten arbeiten", "Trabajar con un agente"),
    "agent_mode": ("Choose Codex or Claude in Hybrid with local recognition.",
                   "Выбери Codex или Claude в гибридном режиме с локальным распознаванием.",
                   "Codex oder Claude im Hybridmodus mit lokaler Spracherkennung wählen.",
                   "Elige Codex o Claude en modo híbrido con reconocimiento local."),
    "agent_read": ("Read only", "Только чтение", "Nur lesen", "Solo lectura"),
    "agent_ask": ("Confirm changes", "Подтверждать изменения", "Änderungen bestätigen", "Confirmar cambios"),
    "agent_auto": ("Apply validated edits immediately", "Применять проверенные правки сразу",
                   "Geprüfte Änderungen sofort anwenden", "Aplicar cambios validados de inmediato"),
    "agent_permissions": ("Read only by default. Review shows a diff before writing. Trust allows direct edits. Codex can run commands at any level with the chosen file permissions. The CLI may retain the conversation.",
                          "По умолчанию доступно чтение. С подтверждением ты увидишь разницу перед записью. Доверие разрешает прямые правки. Codex может выполнять команды с выбранными правами на файлы. CLI может сохранить разговор.",
                          "Standard ist Lesen. Bei Bestätigung siehst du vorab die Änderungen. Vertrauen erlaubt direkte Änderungen. Codex kann Befehle mit den gewählten Dateirechten ausführen. Die CLI kann den Verlauf speichern.",
                          "Por defecto solo lectura. Con confirmación verás los cambios antes de escribir. Con confianza se permiten cambios directos. Codex puede ejecutar comandos con los permisos elegidos. La CLI puede guardar la conversación."),
    "agent_workspace": ("Trust this project for this conversation", "Доверять проекту до конца разговора",
                        "Projekt für dieses Gespräch vertrauen", "Confiar en el proyecto durante esta conversación"),
    "agent_hint": ("The agent can read files and send data to its service. Follow-ups stay in this project until “Leave project”.",
                   "Агент может читать файлы и отправлять данные провайдеру. Следующие вопросы получит этот же агент. Для выхода скажи «Выйди из проекта».",
                   "Der Agent kann Dateien lesen und Daten an seinen Dienst senden. Beenden mit „Projekt verlassen“.",
                   "El agente puede leer archivos y enviar datos a su servicio. Para salir di «Sal del proyecto»."),
    "agent_busy": ("Still working on the project", "Ещё работаю над проектом",
                   "Ich arbeite noch am Projekt", "Sigo trabajando en el proyecto"),
    "agent_ready": ("Ready for a project task", "Жду задачу по проекту", "Bereit für eine Projektaufgabe", "Listo para otra tarea"),
    "working_read": ("Reading project files", "Читаю файлы проекта", "Lese Projektdateien", "Leyendo archivos"),
    "working_edit": ("Preparing changes", "Готовлю изменения", "Bereite Änderungen vor", "Preparando cambios"),
    "working_command": ("Running a command", "Выполняю команду", "Führe Befehl aus", "Ejecutando un comando"),
    "agent_out": ("Project closed", "Вышел из проекта", "Projekt verlassen", "Proyecto cerrado"),
    "enter": ("Press Enter? This can submit a form.", "Нажать Enter? Форма может отправиться.",
              "Eingabe drücken? Das kann ein Formular abschicken.", "¿Pulsar Intro? Puede enviar un formulario."),
    "freefall": ("Open Freefall", "Открыть Freefall", "Freefall öffnen", "Abrir Freefall"),
    "desk": ("Agent desktop", "Стол агента", "Agenten-Desktop", "Escritorio del agente"),
    "desk_open": ("Agent desktop open in a separate window", "Стол агента открыт в отдельном окне",
                  "Agenten-Desktop im eigenen Fenster geöffnet", "Escritorio del agente en otra ventana"),
    "desk_hidden": ("Agent desktop hidden. Say “Show the agent desktop”.",
                    "Стол агента свёрнут. Скажи «Покажи стол агента».",
                    "Agenten-Desktop minimiert. Sage „Zeige den Agenten-Desktop“.",
                    "Escritorio del agente oculto. Di «Muestra el escritorio del agente»."),
    "desk_closed": ("Agent desktop closed", "Стол агента закрыт", "Agenten-Desktop geschlossen", "Escritorio del agente cerrado"),
    "desk_once": ("Start a conversation with Super+Alt+V to keep the agent desktop open.",
                  "Для стола агента начни разговор через Super+Alt+V. После разовой команды стол закроется.",
                  "Für den Agenten-Desktop ein Gespräch mit Super+Alt+V starten.",
                  "Inicia una conversación con Super+Alt+V para mantener abierto el escritorio del agente."),
    "desk_hint": ("Apps run as your user on a temporary Mango desktop. Voice deletes this profile when it stops. Say “Show the agent desktop” to complete browser setup.",
                  "Приложения работают от твоего имени. При остановке Voice окна закроются, а временный профиль удалится. Для первой настройки браузера скажи «Покажи стол агента».",
                  "Temporärer Mango-Desktop mit neuem Profil, keine Sicherheits-Sandbox. Beim Beenden werden Apps geschlossen und das Profil gelöscht.",
                  "Escritorio temporal de Mango con un perfil nuevo, sin aislamiento de seguridad. Al salir se cierran las aplicaciones y se borra el perfil."),
    "desk_close": ("Close these apps and delete the temporary profile?", "Закрыть эти приложения и удалить временный профиль?",
                   "Apps schließen und temporäres Profil löschen?", "¿Cerrar las aplicaciones y borrar el perfil temporal?"),
    "remote_input": ("Audio goes to a speech server", "Аудио уходит на сервер речи",
                     "Audio geht an den Sprachserver", "El audio se envía al servidor de voz"),
    "remote_output": ("Replies go to a speech server", "Текст ответов уходит на сервер озвучки",
                      "Antworten gehen an den Sprachserver", "Las respuestas se envían al servidor de voz"),
    "pending": ("Tasks", "Задач", "Aufgaben", "Tareas"),
    "heard": ("Transcript", "Распознано", "Transkript", "Transcripción"),
    "no_answer": ("No answer yet", "Пока нет ответа", "Noch keine Antwort", "Aún no hay respuestas"),
    "screen": ("Screen", "Экран", "Bildschirm", "Pantalla"),
    "research": ("Send just this request to Codex for live web search?",
                 "Отправить только этот запрос в Codex для поиска в интернете?",
                 "Nur diese Anfrage zur Websuche an Codex senden?",
                 "¿Enviar solo esta solicitud a Codex para buscar en Internet?"),
    "research_mode": ("Web research requires Codex in Hybrid mode", "Для поиска с ответом выбери Codex и гибридный режим",
                      "Webrecherche erfordert Codex im Hybridmodus", "La búsqueda con respuesta requiere Codex en modo híbrido"),
    "forgot": ("Context cleared", "Контекст очищен", "Kontext gelöscht", "Contexto borrado"),
    "no_context": ("No previous selection", "Сначала выбери область или проект",
                   "Noch keine Auswahl", "No hay selección previa"),
    "type": ("Dictate into the focused field", "Диктовать в активное поле", "Ins aktive Feld diktieren", "Dictar en el campo activo"),
    "hold": ("Hold Super+F8 to dictate into a field", "Удерживай Super+F8 для диктовки в поле",
             "Super+F8 zum Diktieren ins Feld halten", "Mantén Super+F8 para dictar en el campo"),
    "computer": ("Control the active window", "Управлять активным окном", "Aktives Fenster bedienen", "Controlar la ventana activa"),
    "local": ("Local", "Локально", "Lokal", "Local"),
    "listening": ("Listening", "Слушаю", "Höre zu", "Escuchando"),
    "dictating": ("Dictate to clipboard", "Диктуй в буфер обмена", "In die Zwischenablage diktieren",
                  "Dictar al portapapeles"),
    "writing": ("Dictation", "Диктовка", "Diktat", "Dictado"),
    "say_text": ("Say the text", "Произнеси текст", "Text sprechen", "Di el texto"),
    "terminal_paste": ("Paste in terminal?", "Вставить в терминал?", "Ins Terminal einfügen?", "¿Pegar en la terminal?"),
    "focus_changed": ("Window changed. Try again.", "Окно сменилось. Повтори команду.",
                      "Fenster gewechselt. Bitte wiederholen.", "Cambió la ventana. Repite la orden."),
    "draft_limit": ("Dictation exceeds 4096 characters", "Диктовка длиннее 4096 символов",
                    "Diktat länger als 4096 Zeichen", "El dictado supera los 4096 caracteres"),
    "loading": ("Loading models", "Загружаю модели", "Lade Modelle", "Cargando modelos"),
    "processing": ("Recognizing", "Распознаю", "Erkennung", "Reconociendo"),
    "thinking": ("Thinking", "Думаю", "Denke nach", "Pensando"),
    "busy": ("Three questions in progress. Try again after a reply.", "Уже три вопроса в работе. Дождись ответа.",
             "Drei Fragen in Arbeit. Warte auf eine Antwort.", "Hay tres preguntas pendientes. Espera una respuesta."),
    "ambiguous": ("Several windows match. Choose one in the window overview.",
                  "Подходят несколько окон. Выбери нужное в обзоре окон.",
                  "Mehrere Fenster passen. Wähle eines in der Fensterübersicht.",
                  "Hay varias ventanas. Elige una en la vista general."),
    "done": ("Done", "Готово", "Erledigt", "Listo"),
    "stopped": ("Microphone off", "Микрофон выключен", "Mikrofon aus", "Micrófono apagado"),
    "copied": ("Copied to clipboard", "Текст в буфере обмена", "Text kopiert", "Texto copiado"),
    "unknown": ("Please repeat the command", "Повтори команду", "Bitte Befehl wiederholen", "Repite el comando"),
    "try_help": ("Try saying “Help”", "Скажи «Помощь» для примеров", "Sag „Hilfe“ für Beispiele", "Di «Ayuda» para ver ejemplos"),
    "examples": ("Try saying “{}”. Say “Stop” to finish.", "Попробуй сказать «{}». Чтобы закончить, скажи «Стоп».",
                 "Sag zum Beispiel „{}“. Zum Beenden sag „Stopp“.", "Prueba a decir «{}». Para terminar, di «Detente»."),
    "cancel": ("Cancel", "Отмена", "Abbrechen", "Cancelar"),
    "download": ("Download", "Скачать", "Herunterladen", "Descargar"),
    "offline_ai": ("Optional offline answers", "Ответы без интернета по желанию",
                   "Optionale Offline-Antworten", "Respuestas sin conexión opcionales"),
    "commands": ("Commands and dictation only", "Только команды и диктовка",
                 "Nur Befehle und Diktat", "Solo comandos y dictado"),
    "setup": ("Offline speech · no account needed", "Речь обрабатывается на компьютере",
              "Lokale Sprache · ohne Konto", "Voz local · sin cuenta"),
    "ready": ("Models ready. Start listening when you are ready.", "Модели готовы. Теперь можно включить прослушивание.",
              "Modelle bereit. Du kannst jetzt die Aufnahme starten.", "Modelos listos. Ya puedes iniciar la escucha."),
    "region": ("Send a selected screen region to {}?", "Отправить выбранную область экрана в {}?",
               "Bildschirmausschnitt an {} senden?", "¿Enviar la región seleccionada a {}?"),
    "select": ("Select region", "Выбрать область", "Bereich wählen", "Seleccionar área"),
    "error": ("Voice error", "Ошибка голосового помощника", "Sprachfehler", "Error de voz"),
    "tasks": ("Screen, projects and apps…", "Экран, проекты и приложения…",
              "Bildschirm, Projekte und Apps…", "Pantalla, proyectos y aplicaciones…"),
    "project": ("Ask about a project…", "Задать вопрос о проекте…",
                "Zum Projekt fragen…", "Preguntar sobre un proyecto…"),
    "code": ("Propose code changes…", "Подготовить правки кода…",
             "Codeänderungen vorschlagen…", "Proponer cambios de código…"),
    "plan": ("Plan desktop actions…", "Составить план действий на рабочем столе…",
             "Desktop-Aktionen planen…", "Planificar acciones del escritorio…"),
    "send": ("Send to {}", "Отправить в {}", "An {} senden", "Enviar a {}"),
    "apply": ("Apply changes", "Применить изменения", "Änderungen übernehmen", "Aplicar cambios"),
    "execute": ("Run actions", "Выполнить действия", "Aktionen ausführen", "Ejecutar acciones"),
    "review": ("Review before sending", "Проверь данные перед отправкой",
               "Vor dem Senden prüfen", "Revisar antes de enviar"),
    "files": ("File names to share", "Имена файлов для отправки",
              "Zu sendende Dateinamen", "Nombres de archivos para compartir"),
    "proposed": ("Review proposed changes", "Проверь предложенные изменения",
                 "Vorgeschlagene Änderungen prüfen", "Revisar cambios propuestos"),
    "planned": ("Review desktop actions", "Проверь действия на рабочем столе",
                "Desktop-Aktionen prüfen", "Revisar acciones del escritorio"),
    "cancelled": ("Cancelled", "Отменено", "Abgebrochen", "Cancelado"),
    "applied": ("Changes applied", "Изменения применены", "Änderungen übernommen", "Cambios aplicados"),
    "no_files": ("No matching source files", "Подходящих файлов не нашлось",
                 "Keine passenden Dateien", "No se encontraron archivos adecuados"),
    "small_context": ("Too much text for Qwen. Choose a smaller folder or a different model.",
                      "Слишком много текста для Qwen. Выбери папку поменьше или другую модель.",
                      "Zu viel Text für Qwen. Wähle einen kleineren Ordner oder ein anderes Modell.",
                      "Demasiado texto para Qwen. Elige una carpeta más pequeña u otro modelo."),
    "invalid_plan": ("Could not validate the proposal. Nothing was applied.",
                     "Не удалось проверить предложение. Изменения не применены.",
                     "Vorschlag ungültig. Keine Änderungen.", "Propuesta no válida. No se aplicaron cambios."),
    "no_plan": ("No plan returned. Say the commands in order.", "ИИ не составил план. Скажи команды по порядку.",
                "Kein Plan. Nenne die Befehle der Reihe nach.", "No hay plan. Di los comandos en orden."),
    "incomplete_plan": ("The AI missed or reordered steps. Nothing ran.", "ИИ пропустил или переставил шаги. Ничего не запущено.",
                        "Schritte fehlen oder sind vertauscht. Nichts gestartet.", "Faltan pasos o cambió el orden. No se ejecutó nada."),
    "plan_destination": ("The plan must start on workspace {}.", "Первым шагом нужен переход на рабочий стол {}.",
                         "Der Plan muss auf Arbeitsfläche {} beginnen.", "El plan debe comenzar en el escritorio {}."),
    "one_workspace": ("Name one workspace for the group.", "Назови один рабочий стол для всей группы.",
                      "Nenne eine Arbeitsfläche für die Gruppe.", "Indica un escritorio para el grupo."),
    "choose": ("Choose a model in Voice settings", "Выбери модель в настройках Voice",
               "Modell in Voice auswählen", "Elige un modelo en Voice"),
    "idle": ("Start listening", "Начать прослушивание", "Zuhören starten", "Empezar a escuchar"),
    "active": ("Stop listening", "Остановить прослушивание", "Zuhören beenden", "Dejar de escuchar"),
    "settings": ("Right click · Settings", "Правая кнопка · Настройки", "Rechtsklick · Einstellungen",
                 "Clic derecho · Ajustes"),
}
