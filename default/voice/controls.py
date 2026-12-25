"""Explicit desktop controls. No model output enters this dispatcher."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote_plus

import actions
import review
from settings import LANGUAGES, requires_confirmation, tr

# Fixed commands only. An optional tool can be missing on a minimal installation.
_TOOLS = {
    "audio": "pavucontrol", "bluetooth": "blueman-manager", "wifi": "alacritty -e nmtui",
    "monitor": "wdisplays", "menu": "omvoid-menu", "apps": "omvoid-app-menu", "power": "wlogout",
    "clipboard": "rofi -modi clipboard:cliphist-rofi-img -show clipboard -show-icons",
    "agents": "omvoid-launch-agent --set",
    "play": "playerctl play-pause", "stop": "playerctl stop",
    "dnd": "dunstctl set-paused toggle", "clear": "dunstctl close-all",
    "bar": "pkill -USR1 -x waybar", "lock": "swaylock", "record": "omvoid-cmd-screenrecord region",
    "screensaver": "swaylock --color 000000",
    "awake": "caffeine start --activate --time 01:00", "idle": "caffeine start --deactivate",
    "balanced": "powerprofilesctl set balanced", "saver": "powerprofilesctl set power-saver",
    "performance": "powerprofilesctl set performance", "wallpaper": "omvoid-theme-bg-next",
    "next_theme": "omvoid-theme-next", "private": "omvoid-launch-browser --private",
}
_PHRASES = {
    "audio": ("open audio settings", "открой настройки звука", "öffne audioeinstellungen", "abre ajustes de sonido"),
    "bluetooth": ("open bluetooth", "открой блютуз|открой bluetooth", "öffne bluetooth", "abre bluetooth"),
    "wifi": ("open wi-fi settings|open network settings", "открой настройки сети", "öffne netzwerkeinstellungen", "abre ajustes de red"),
    "monitor": ("open display settings", "открой настройки экрана", "öffne anzeigeeinstellungen", "abre ajustes de pantalla"),
    "menu": ("open the menu|open omvoid menu", "открой меню", "öffne das menü", "abre el menú"),
    "apps": ("open app launcher", "открой список приложений", "öffne app-starter", "abre aplicaciones"),
    "clipboard": ("open clipboard history", "открой историю буфера обмена", "öffne zwischenablage", "abre el portapapeles"),
    "emoji": ("open emoji picker", "открой эмодзи", "öffne emojis", "abre emojis"),
    "power": ("open power menu", "открой меню питания", "öffne power-menü", "abre el menú de energía"),
    "agents": ("choose an agent", "выбери агента", "agent auswählen", "elige un agente"),
    "models": ("show local models", "покажи локальные модели", "zeige lokale modelle", "muestra modelos locales"),
    "timers": ("show timers|list timers", "покажи таймеры", "zeige timer", "muestra los temporizadores"),
    "play": ("toggle playback", "переключи воспроизведение", "wiedergabe umschalten", "alterna reproducción"),
    "stop": ("stop playback|stop music", "останови воспроизведение|останови музыку", "stoppe die musik", "para la música"),
    "track": ("what's playing|what is playing|what song is playing", "что играет|что сейчас играет", "was läuft gerade", "qué está sonando"),
    "dnd": ("toggle do not disturb", "переключи режим не беспокоить", "nicht stören umschalten", "alterna no molestar"),
    "clear": ("clear notifications", "очисти уведомления", "lösche benachrichtigungen", "borra las notificaciones"),
    "bar": ("toggle the bar|toggle waybar", "переключи панель", "leiste umschalten", "alterna la barra"),
    "lock": ("lock the screen|lock screen|lock my screen", "заблокируй экран", "sperre den bildschirm", "bloquea la pantalla"),
    "screensaver": ("start screensaver", "включи заставку", "starte bildschirmschoner", "inicia el salvapantallas"),
    "record": ("toggle screen recording", "переключи запись экрана", "bildschirmaufnahme umschalten", "alterna grabación de pantalla"),
    "color": ("pick a color|pick a colour", "выбери цвет", "wähle eine farbe", "elige un color"),
    "awake": ("keep awake for an hour", "не засыпай один час", "eine stunde wach bleiben", "no suspendas durante una hora"),
    "idle": ("resume idle locking", "верни автоблокировку", "automatische sperre aktivieren", "restaura el bloqueo automático"),
    "animations_on": ("enable animations", "включи анимации", "animationen einschalten", "activa las animaciones"),
    "animations_off": ("disable animations", "выключи анимации", "animationen ausschalten", "desactiva las animaciones"),
    "night_on": ("enable night light|turn on night light", "включи ночной свет|включи ночной режим",
                 "nachtlicht einschalten", "activa la luz nocturna"),
    "night_off": ("disable night light|turn off night light", "выключи ночной свет|выключи ночной режим",
                  "nachtlicht ausschalten", "desactiva la luz nocturna"),
    "balanced": ("balanced power mode", "сбалансированный режим питания", "ausgewogener modus", "modo equilibrado"),
    "saver": ("enable power saver", "включи энергосбережение", "energiesparmodus aktivieren", "activa el ahorro de energía"),
    "performance": ("enable performance mode", "включи режим производительности", "leistungsmodus aktivieren", "activa el modo de rendimiento"),
    "wallpaper": ("next wallpaper|next background|change background|change wallpaper", "следующие обои", "nächster hintergrund", "siguiente fondo"),
    "next_theme": ("next theme", "следующая тема", "nächstes thema", "siguiente tema"),
    "private": ("open private browser", "открой браузер инкогнито", "öffne privaten browser", "abre navegador privado"),
    "weather": ("open weather", "открой погоду", "öffne wetter", "abre el tiempo"),
    "speed": ("open speed test", "открой тест скорости", "öffne speedtest", "abre prueba de velocidad"),
}
_PREFIX = {
    "theme": ("set theme to|switch theme to", "включи тему|установи тему", "wechsle zum thema", "cambia al tema"),
    "google": ("search google for", "найди в гугле|найди в google", "suche bei google nach", "busca en google"),
    "web": ("search the web for", "найди в интернете|поищи в интернете", "suche im internet nach", "busca en internet"),
    "github": ("search github for", "найди на гитхабе|найди на github", "suche auf github nach", "busca en github"),
    "youtube": ("search youtube for", "найди на ютубе|найди на youtube", "suche auf youtube nach", "busca en youtube"),
    "site": ("open website|open", "открой сайт|открой", "öffne die webseite|öffne", "abre el sitio|abre"),
}
SEARCH = {"google": "https://www.google.com/search?q=", "brave": "https://search.brave.com/search?q=",
          "github": "https://github.com/search?q=",
          "youtube": "https://www.youtube.com/results?search_query="}
_WEB = {**SEARCH, "weather": "https://wttr.in/", "speed": "https://speed.cloudflare.com/"}
_PRIVATE = ("in (?:a )?private (?:window|mode)|privately|incognito", "(?:в режиме )?инкогнито|в приватном окне",
            "im privaten fenster|privat", "en privado|en una ventana privada|en incógnito")


def _site(text, query, i):
    private = re.fullmatch(rf"(.+?) (?:{_PRIVATE[i]})", query)
    url = (private[1] if private else query).removeprefix("https://")
    host, slash, path = url.partition("/")
    host = host.replace((" dot ", " точка ", " punkt ", " punto ")[i], ".")
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,24}", host) or host.endswith(".desktop"):
        return
    if slash:
        # The path is case-sensitive. Recover it from the transcript before normalization.
        original = re.search(r"(?<=[A-Za-z])/([a-zA-Z0-9._~/?#=&+-]*)", text)
        if not original or original[1].rstrip(".?").lower() != path or "--private" in path:
            return
        path = original[1][:len(path)]
    return dict(action="control", value="private_site" if private else "site", query=host + slash + path)


def parse(text, language, *, browser=False, engine="google"):
    if not text.isprintable() or len(text) > 400:
        return
    key = actions.request(text, language)
    i = LANGUAGES.index(language)
    for name, forms in _PHRASES.items():
        if key in forms[i].split("|"):
            return dict(action="control", value=name)
    for name, prefixes in _PREFIX.items():
        for prefix in prefixes[i].split("|"):
            if not key.startswith(prefix + " "):
                continue
            query = key[len(prefix) + 1:]
            if name == "site":
                return _site(text, query, i)
            if browser and (match := re.search(rf"\b{prefix}\s+(.+)", text.strip(" .!?¡¿…"), re.I)):
                query = match[1]
            if name != "theme" or re.fullmatch(r"[\w][\w -]{0,64}", query):
                return dict(action="control", value=engine if name == "web" else name, query=query)
    if browser:
        # A bare "find" is a web search only in a browser or workspace plan.
        prefix = (r"search for|look up|find", r"(?:найди|поищи)(?! (?:в|на) )", r"suche nach|finde",
                  r"(?:busca|encuentra)(?! en )")[i]
        if engine == "brave":
            prefix = (r"search(?: for)?|look up|find", r"найди(?: в браузере)?|поищи(?! в браузере )",
                      r"suche nach|finde", r"busca|encuentra")[i]
        if match := re.fullmatch(rf"(?:{prefix})\s+(.+)", text.strip(" .!?¡¿…"), re.I):
            return dict(action="control", value=engine, query=match[1])


def web_url(step):
    op, query = step["value"], step.get("query", "")
    if op in _WEB:
        # The browser wrapper expands its --private flag even inside a URL.
        return _WEB[op] + quote_plus(query).replace("--private", "%2D%2Dprivate")
    if op in ("site", "private_site"):
        return "https://" + query
    raise ValueError("Unknown web action")


def review_voice(cfg, speech, steps):
    if (cfg.get("confirmations") is False or not cfg.get("voice_confirm") or cfg["remote_stt"]
            or cfg["server_voice"] or cfg["tts_adapter"]):
        return
    # Only fixed search destinations can share a query after spoken approval.
    if all(step["value"] in SEARCH for step in steps if step["action"] in ("control", "web")):
        return speech


def run(cfg, decision, text, *, speech=None):
    import session
    op, query = decision["value"], decision.get("query", "")
    done = tr(cfg, "done", reply=True)

    def approved(details, kind):
        voice = review_voice(cfg, speech, [decision])
        accepted = review.review(cfg, "OMVOID Voice", text, details, tr(cfg, "execute"), kind=kind, speech=voice)
        return accepted and not session.locked()

    if op == "track":
        song = subprocess.check_output(["playerctl", "metadata", "--format", "{{artist}} — {{title}}"],
                                       text=True, timeout=3).strip()
        return " ".join(song.split())[:180] or done
    if op == "emoji":
        copy = ("Copy", "Скопировать", "Kopieren", "Copiar")[LANGUAGES.index(cfg["language"])]
        value = review.entry("Emoji", tr(cfg, "cancel"), copy)
        if not value or session.locked():
            return
        subprocess.run(["wl-copy"], input=value.encode(), check=True, timeout=4)
        return tr(cfg, "copied")
    if op == "color":
        point = subprocess.check_output(["slurp", "-p"], text=True, timeout=30).strip()
        pixel = subprocess.check_output(["grim", "-s", "1", "-g", point, "-t", "ppm", "-"], timeout=4)
        if not pixel.startswith(b"P6\n1 1\n255\n") or len(pixel) != 14:
            raise RuntimeError("Could not sample a single pixel")
        color = "#" + pixel[-3:].hex()
        subprocess.run(["wl-copy"], input=color.encode(), check=True, timeout=4)
        return color
    if op in ("animations_on", "animations_off"):
        import windows
        for key in ("animations", "layer_animations"):
            windows.dispatch(f"setoption,{key},{int(op == 'animations_on')}")
        return done
    if op in ("night_on", "night_off"):
        # A Wayland gamma client must stay connected. Only stop our own named instance.
        argv = ["omvoid-voice-nightlight", "-m", "wayland", "-O", "4000"]
        match = ["-u", str(os.getuid()), "-fx", " ".join(argv)]
        if op == "night_off":
            rc = subprocess.run(["pkill", *match], timeout=3).returncode
            if rc not in (0, 1):
                raise RuntimeError("Could not disable night light")
        elif subprocess.run(["pgrep", *match], stdout=subprocess.DEVNULL, timeout=3).returncode:
            binary = shutil.which("gammastep")
            if not binary:
                raise RuntimeError("Night light requires gammastep")
            # A compositor without gamma ramps leaves gammastep running with a warning.
            with tempfile.TemporaryFile() as log:
                process = subprocess.Popen(argv, executable=binary, start_new_session=True, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=log, env=dict(os.environ, LC_ALL="C"))
                try:
                    process.wait(timeout=.35)
                except subprocess.TimeoutExpired:
                    if b"Zero outputs support gamma adjustment" not in os.pread(log.fileno(), 4096, 0):
                        return done
                    process.terminate()
            raise RuntimeError("Cannot set Wayland color temperature")
        return done
    if op == "models":
        import menu
        t = menu.labels(cfg)
        rows = menu.model_rows(cfg, t)
        if not requires_confirmation(cfg, "preview"):
            return "\n".join(rows.values()).replace("\t", " · ")
        menu.dialog(t, "OMVOID Voice", rows)
        return done
    if op == "timers":
        import timers
        names = [f.stem.partition("-")[2] or "⏱" for f in timers._DIR.glob("*.fifo") if f.is_fifo()]
        return f"⏱ {len(names)}  " + ", ".join(names[:12])
    if op in _WEB or op in ("site", "private_site"):
        url = web_url(decision)
        if not approved(url, "search" if op in SEARCH else "link"):
            return
        argv = ["omvoid-launch-browser", "--private", url] if op == "private_site" else ["omvoid-launch-browser", url]
    elif op == "theme":
        folder = Path.home() / ".config/omvoid/themes"
        names = [p.name for p in folder.iterdir() if p.is_dir() and p.name == query.replace(" ", "-")]
        if len(names) != 1:
            raise RuntimeError("Unknown theme")
        argv = ["omvoid-theme-set", names[0]]
    else:
        argv = _TOOLS[op].split()
        if op in ("record", "clear", "awake", "agents", "lock", "screensaver") and not approved(
                text, "lock" if op == "screensaver" else op):
            return
        if op == "monitor" and not shutil.which("wdisplays"):
            outputs = subprocess.check_output(["wlr-randr"], text=True, timeout=3)
            return review.show(cfg, "Mango · wlr-randr", text, outputs, done)
    if op in ("play", "stop", "bar", "dnd", "clear", "balanced", "saver", "performance"):
        subprocess.run(argv, check=True, timeout=5)
    else:
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return done
