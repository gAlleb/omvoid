"""OMVOID Voice command line and on-demand desktop integration."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

STARTED = time.time_ns()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import actions
import brains
import models
import session
import settings
from settings import load, tr, provider, INTERNAL, EXTERNAL, LANGUAGES, CONFIG
from speech import Speech, read_wav, write_wav


def notify(message, error=False):
    if sys.stderr.isatty() or not os.getenv("WAYLAND_DISPLAY") or not shutil.which("notify-send"):
        print(message, file=sys.stderr if error else sys.stdout)
    else:
        subprocess.run(["notify-send", "-a", "OMVOID Voice", "-u", "critical" if error else "normal",
                        "OMVOID Voice", message], timeout=5)


def choose(cfg, title, message, choices, gui=False):
    if sys.stdin.isatty() and not gui:
        print(title, message, sep="\n")
        for i, choice in enumerate(choices, 1):
            print(f"{i}. {choice}")
        answer = input("> ").strip()
        return int(answer) - 1 if answer.isdecimal() and 0 < int(answer) <= len(choices) else None
    if not os.getenv("WAYLAND_DISPLAY"):
        raise RuntimeError("Use a terminal or run omvoid-voice setup --yes")
    import menu
    return menu.dialog(menu.labels(cfg), title, dict(enumerate(choices)), message)


def save(patch):
    cfg = load(patch)
    # No previous session can keep forwarding audio transcripts after a privacy change.
    if patch.keys() != {"effect"}:
        session.stop()
    return cfg


def menu_save(patch):
    # Turning off remote processing must never depend on downloading a model.
    if patch.get("remote_stt") is False or (patch.get("server_voice") == "" and load()["server_voice"]):
        return save(patch)
    # Keep the previous working language if the user cancels a model download.
    if patch.keys() & {"language", "reply_language", "profile", "voice", "speak", "smart_turn", "brain",
                       "router", "remote_stt", "server_voice", "tts_adapter"}:
        candidate = load(patch, persist=False)
        if models.installed("silero") and (models.missing(candidate) or ai_size(candidate)):
            if not setup(candidate, gui=True):
                return load()
    return save(patch)


def ai_size(cfg, *, upgrade=False):
    import local_ai
    if provider(cfg) == "builtin":
        return local_ai.download_mb(cfg["model"] == "4b", upgrade=upgrade)
    if cfg.get("router") and cfg["mode"] != "cloud" and not cfg.get("remote_stt"):
        return local_ai.download_mb(local_ai.installed_model(cfg) == "4b", upgrade=upgrade)
    return 0


def setup(cfg, yes=False, gui=False, dictate=False):
    pending = models.missing(cfg)
    patch = {}
    if pending and not yes and not models.installed("silero") and not cfg["remote_stt"]:
        import menu
        choices = [cfg["language"]] + [lang for lang in LANGUAGES if lang != cfg["language"]]
        title = "OMVOID Voice · " + menu.LABELS["language"][LANGUAGES.index(cfg["language"])]
        picked = choose(cfg, title, tr(cfg, "setup"), [menu.LANGUAGES[k] for k in choices], gui)
        if picked is None:
            return
        patch["language"] = choices[picked]
        choice = load(patch, persist=False)
        if dictate:
            choice = {**choice, "mode": "local", "brain": "off", "speak": False}
        names = menu.profile_names(choice)
        profiles = list(names)
        recommended, ai_choice = models.recommend(choice["language"])
        labels = []
        for p in profiles:
            amount = models.megabytes(models.missing({**choice, "profile": p}))
            mark = "★ " if models.profile({**choice, "profile": p}) == recommended else ""
            labels.append(f"{mark}{names[p]}  ·  {amount:.1f} MB")
        idx = choose(choice, "OMVOID Voice", tr(choice, "setup") + "  ·  " + choice["language"].upper(),
                     [tr(choice, "cancel"), *labels], gui)
        if not idx:
            return
        patch["profile"] = profiles[idx - 1]
        if cfg["brain"] == "off" and not dictate:
            import local_ai
            options = [f"{'★ ' if k == ai_choice else ''}{name}  ·  +{local_ai.download_mb(k == 'qwen4'):.1f} MB"
                       for k, name in local_ai.NAMES.items()]
            ai = choose(choice, "OMVOID Voice", tr(choice, "offline_ai"),
                        [tr(choice, "commands"), *options], gui)
            if ai is None:
                return
            if ai:
                patch.update(brain="builtin", model="4b" if ai == 2 else "")
    elif pending and not yes and settings.requires_confirmation(cfg, "download"):
        if set(pending) <= set(models.TURN_ASSETS):
            label = "Smart Turn 3.2"
        elif pending == [models.voice(cfg)]:
            label = "Piper · " + models.voice(cfg)
        else:
            label = models.RECOGNIZERS[models.profile(cfg)] + " · " + cfg["language"].upper()
        option = f"{tr(cfg, 'download')}  ·  {models.megabytes(pending):.1f} MB"
        if choose(cfg, "OMVOID Voice", label, [tr(cfg, "cancel"), option], gui) != 1:
            return
    if not yes and settings.requires_confirmation(cfg, "download") and ai_size(cfg, upgrade=True):
        import local_ai
        choice = local_ai.choice(cfg) if provider(cfg) == "builtin" else (
            "qwen4" if local_ai.installed_model(cfg) == "4b" else "builtin")
        option = f"{tr(cfg, 'download')}  ·  {local_ai.NAMES[choice]}  ·  {ai_size(cfg, upgrade=True):.1f} MB"
        if choose(cfg, "OMVOID Voice", tr(cfg, "offline_ai"), [tr(cfg, "cancel"), option], gui) != 1:
            return
    if patch:
        cfg = load(patch, persist=False)
        if dictate:
            cfg = {**cfg, "mode": "local", "brain": "off", "speak": False}
    if models.missing(cfg) or ai_size(cfg, upgrade=True):
        display = session.Display(cfg)
        def progress(line):
            display.send(state="loading", title=tr(cfg, "loading"), text=line)
            if not display.hud:
                print(line, flush=True)
        try:
            if models.missing(cfg):
                models.install(cfg, progress)
            if ai_size(cfg, upgrade=True):
                import local_ai
                large = cfg["model"] == "4b" if provider(cfg) == "builtin" else local_ai.installed_model(cfg) == "4b"
                local_ai.setup(progress, large=large)
        finally:
            display.close()
    models.runtime(cfg)
    if patch:
        cfg = save(patch)
    notify(tr(cfg, "ready"))
    return cfg


def doctor(cfg):
    tools = ["pw-record", "pw-play", "mmsg", "rofi", "wl-copy", "wl-paste", "ydotool", "swayosd-client",
             "playerctl", "wpctl", "brightnessctl", "notify-send", "grim", "slurp", "pgrep", "rg"]
    try:
        import gi
        gi.require_version("GtkLayerShell", "0.1")
        import cairo
        overlay = True
    except (ImportError, ValueError):
        overlay = False
    try:
        import computer
        computer._api()
        accessibility = True
    except RuntimeError:
        accessibility = False
    if cfg["interrupt"] or cfg["duck"]:
        tools.append("pactl")
    if cfg["speaker_interrupt"]:
        tools.extend(("pw-cli", "pw-dump", "setpriv"))
    if cfg["key_env"] == brains.KEYRING:
        tools.append("secret-tool")
    pending = models.missing(cfg)
    if not pending:
        models.runtime(cfg)
    ai_mb = ai_size(cfg)
    speech, ai = models.recommend(cfg["language"])
    import interrupt
    import local_ai
    state = session.active()
    sound = interrupt.diagnostics(cfg)
    sound["aec_active"] = state.get("aec_active", False)
    model = local_ai.installed_model(cfg)
    local_name = local_ai.NAMES["qwen4" if model == "4b" else "builtin"] if model is not None else None
    return dict(hardware=models.hardware(), recommended=dict(recognition=speech, answers=ai),
                router=cfg["router"], local_model=local_name, remote_stt=cfg["remote_stt"],
                confirmations=cfg["confirmations"], project_access=cfg["project_access"],
                voice_confirm=cfg["confirmations"] and cfg["voice_confirm"],
                **{"confirm_" + k: settings.requires_confirmation(cfg, k) for k in settings.CONFIRM_KINDS},
                desktop_agent=cfg["desktop_agent"], agent_desktop=cfg["agent_desktop"],
                agent_browser=cfg["agent_browser"], agent_progress=cfg["agent_progress"],
                idle_timeout=cfg["idle_timeout"], **sound,
                at_spi=accessibility, duck=cfg["duck"], speaker_interrupt=cfg["speaker_interrupt"],
                language=cfg["language"], reply_language=cfg["reply_language"],
                recognition_language="auto" if models.profile(cfg) == "parakeet" else cfg["language"],
                profile="server" if cfg["remote_stt"] else models.profile(cfg),
                voice=(cfg["server_voice"] or cfg["tts_adapter"] or models.voice(cfg)) if cfg["speak"] else None,
                smart_turn=cfg["smart_turn"] and models.turn_installed(), interrupt=cfg["interrupt"],
                mode=cfg["mode"], brain=provider(cfg), installed_cli=list(brains.available()),
                missing_tools=[name for name in tools if not shutil.which(name)], hud=overlay, effect=cfg["effect"],
                download_mb=round(models.megabytes(pending) + ai_mb, 1),
                missing_assets=pending + (["builtin"] if ai_mb else []),
                config=str(CONFIG), data=str(models.DATA), state=state or "idle")


def waybar():
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    previous = None
    while True:
        state = session.active()
        try:
            cfg = load()
        except (ValueError, OSError):
            cfg = settings.resolve({})
        sleeping = state.get("state") == "background"
        title = session.tasks.label(cfg, "background") if sleeping else tr(cfg, "active" if state else "idle") + "  ·  Super+Alt+V"
        tooltip = (title + "\n" +
                   tr(cfg, "settings") + "\n" +
                   cfg["language"].upper() + "  ·  " + cfg["mode"] + "  ·  " + provider(cfg))
        if state.get("pending"):
            tooltip += f'\n{tr(cfg, "pending")} {state["pending"]}'
        if cfg["remote_stt"] or cfg["server_voice"]:
            tooltip += "\n" + tr(cfg, "remote_input" if cfg["remote_stt"] else "remote_output")
        if not state and not cfg["remote_stt"]:
            tooltip += "\n" + tr(cfg, "dictating") + "  ·  Ctrl+Super+V"
            tooltip += "\n" + tr(cfg, "hold")
        data = {"text": "󰚩" if sleeping else "󰍬" if state else "󰍭", "tooltip": tooltip, "class": state.get("state", "idle")}
        if data != previous:
            print(json.dumps(data, ensure_ascii=False), flush=True)
            previous = data
        time.sleep(0.65)


def screen_region(cfg, gui=False):
    selected = provider(cfg)
    if selected == "off":
        raise RuntimeError(tr(cfg, "choose"))
    if selected in ("gemini", "builtin"):
        raise RuntimeError(f"{selected} does not support screen input")
    if settings.requires_confirmation(cfg, "screen") and choose(
            cfg, "OMVOID Voice", tr(cfg, "region").format(selected), [tr(cfg, "cancel"), tr(cfg, "select")], gui) != 1:
        return None
    if session.locked():
        raise RuntimeError("The session is locked")
    region = subprocess.run(["slurp"], text=True, stdout=subprocess.PIPE)
    if region.returncode or not region.stdout.strip():
        return None
    return subprocess.check_output(["grim", "-g", region.stdout.strip(), "-"], timeout=15)


def start(cfg, command, gui=False):
    if session.active():
        raise RuntimeError("Already listening. Stop with Super+Alt+V first.")
    if cfg["remote_stt"] and command not in ("toggle", "start", "once"):
        raise RuntimeError("Switch back to local recognition for desktop tasks")
    task = command if command in ("plan", "project", "code", "type", "computer", "agent") else None
    if task == "agent" and not session.tasks.agent_enabled(cfg):
        raise RuntimeError(tr(cfg, "agent_mode"))
    if task in ("project", "code") and provider(cfg) == "off":
        raise RuntimeError(tr(cfg, "choose"))
    if task == "plan" and cfg["mode"] == "cloud":
        raise RuntimeError("Choose local or hybrid mode to control the desktop")
    if command in ("dictate", "type", "computer"):
        brain = provider(cfg) if command == "computer" and provider(cfg) in INTERNAL else "off"
        cfg = dict(cfg, mode="local", brain=brain, speak=False, router=False)
    if models.missing(cfg) or ai_size(cfg):
        # Setting up a model never starts microphone capture implicitly.
        return setup(cfg, gui=gui, dictate=command in ("dictate", "type", "computer"))
    service = Path.home() / ".config/service/omvoid-voice"
    if (command == "toggle" and not cfg.get("_temporary") and not models.PREVIEW and ROOT == (Path.home() / ".local/share/omvoid").resolve()
            and (service / "down").exists() and (service / "supervise/ok").exists()):
        subprocess.run(["sv", "once", service], check=True)
        return
    image = None
    if command == "screen":
        image = screen_region(cfg, gui)
        if image is None:
            return
    session.run(cfg, once=command in ("once", "screen", "dictate", "type", "computer"), image=image,
                dictate=command == "dictate", task=task)


def select_brain(args):
    name, *options = args.selection
    if name in ("agent", "api") and options:
        name = options.pop(0)
    if name not in INTERNAL | EXTERNAL | {"off"} or len(options) > 1:
        raise ValueError("Choose off, builtin, ollama, local, codex, claude, gemini, openai, openrouter or custom")
    if name == "builtin" and options not in ([], ["4b"]):
        raise ValueError("Use brain builtin or brain builtin 4b")
    if name == "off" and options:
        raise ValueError("This option takes no extra model name")
    if name in {"openai", "openrouter", "custom", "local", "ollama"} and not options:
        raise ValueError("Specify a model name")
    if name == "custom" and not args.endpoint:
        raise ValueError("Specify --endpoint https://…")
    patch = dict(brain=name, model=options[0] if options else "", endpoint=args.endpoint,
                 key_env=args.key_env or (brains.KEYS[name] if name == "custom" else ""), mode="local")
    if name in {"local", "ollama", "custom"}:
        brains.endpoint(name, patch)
    if name in EXTERNAL:
        # Selecting a backend is separate from permission to send text to it.
        print("External answers stay off until you select 'omvoid-voice mode hybrid' or 'mode cloud'.")
    return patch


_SWITCHES = ("smart-turn", "interrupt", "duck", "speaker-interrupt", "router",
             "confirmations", "voice-confirm", "confirm-close", "remote-stt")


def parser():
    p = argparse.ArgumentParser(prog="omvoid-voice", description="On-demand speech for Mango. Default: toggle.")
    commands = p.add_subparsers(dest="command")
    for name in ("toggle", "start", "stop", "once", "dictate", "menu", "status", "doctor", "examples", "screen", "waybar"):
        q = commands.add_parser(name)
        if name in ("start", "once", "toggle"):
            q.add_argument("--voice", choices=[v for pack in models.VOICES.values() for v in pack])
            q.add_argument("--language", choices=LANGUAGES)
    hold = commands.add_parser("type", help="dictate into the focused field or terminal").add_mutually_exclusive_group()
    hold.add_argument("--hold", action="store_true", help="capture until release, up to 30 seconds")
    hold.add_argument("--release", action="store_true", help="finish held dictation")
    commands.add_parser("computer", help="inspect or operate the active accessible window locally")
    commands.add_parser("project", help="ask about files in a folder you select")
    commands.add_parser("agent", help="start a project conversation with Codex or Claude").add_argument(
        "folder", nargs="?", help="project folder, otherwise open the folder chooser")
    commands.add_parser("code", help="apply validated edits to a selected project")
    commands.add_parser("plan", help="run a sequence of validated desktop actions")
    commands.add_parser("models", help="list local models and missing downloads without changing settings")
    q = commands.add_parser("setup", help="download local speech models and exit with the microphone off")
    q.add_argument("--yes", action="store_true", help="download the configured profile without prompts")
    commands.add_parser("effect").add_argument("value", choices=(*settings.CHOICES["effect"], *settings.user_effects()))
    for key in ("mode", "language", "reply_language", "profile"):
        commands.add_parser(key.replace("_", "-")).add_argument("value", choices=settings.CHOICES[key])
    commands.add_parser("voice").add_argument("value", help="on, off, auto or a voice ID")
    for name in _SWITCHES:
        hint = "Off skips all Voice approvals, including actions and sharing data with AI." if name == "confirmations" else None
        q = commands.add_parser(name, help=hint, description=hint)
        q.add_argument("value", choices=("on", "off"))
        if name == "confirmations":
            q.add_argument("kind", nargs="?", choices=settings.CONFIRM_KINDS, help="Omit to change the master switch")
    for name in ("speech-server", "server-voice", "tts-adapter"):
        commands.add_parser(name).add_argument("value", help="explicit selection or off")
    commands.add_parser("server-voices", help="list voices on the configured HTTPS server")
    q = commands.add_parser("brain", help="e.g. brain agent codex, brain ollama qwen3:4b")
    q.add_argument("selection", nargs="+")
    q.add_argument("--endpoint", default="")
    q.add_argument("--key-env", default="", help="environment variable name, never a secret")
    for key in ("test", "ask", "say"):
        q = commands.add_parser(key, help={"test": "preview a command without executing it or contacting AI",
                                         "ask": "ask the configured model without microphone access",
                                         "say": "speak text or write a WAV"}[key])
        q.add_argument("text", nargs="+")
        if key == "say":
            q.add_argument("--output", type=Path)
            q.add_argument("--voice", choices=[v for pack in models.VOICES.values() for v in pack])
            q.add_argument("--language", choices=LANGUAGES)
    commands.add_parser("transcribe", help="decode a local 16 kHz mono WAV without taking actions").add_argument("wav", type=Path)
    return p


def main(*argv, gui=False):
    if argv == ("_answer",):
        return session.worker()
    args = parser().parse_args(argv)
    cmd = args.command or "toggle"
    if cmd == "stop":
        session.stop()
        return
    if cmd == "waybar":
        return waybar()
    if cmd == "toggle" and (session.wake() or session.stop()):
        return
    release = settings.RUNTIME / "dictation-ended"
    if cmd == "type" and args.release:
        settings.RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
        release.touch()
        return
    cfg = load()
    if cmd == "type" and args.hold:
        # A quick tap can end while the model or the target window is loading.
        cfg.update(smart_turn=False, _hold=lambda: not release.exists() or release.stat().st_mtime_ns < STARTED)
    if getattr(args, "language", None) or getattr(args, "voice", None):
        code = args.language or args.voice.split("-", 1)[0]
        choice = dict(reply_language=code, voice=args.voice or "auto", speak=True, tts_adapter="", server_voice="")
        if args.language and cmd != "say":
            choice["language"] = code
        cfg = load(choice, persist=False)
        cfg["_temporary"] = True
    if cmd == "server-voices":
        import speech_io
        print(*speech_io.voices(cfg), sep="\n")
        return
    if cmd == "menu":
        import menu
        return menu.menu(cfg, menu_save, lambda command: main(command, gui=True))
    if cmd == "setup":
        return setup(cfg, args.yes, gui)
    if cmd == "agent":
        cfg["_project_path"] = args.folder
    if cmd in ("start", "once", "toggle", "screen", "dictate", "project", "code", "plan", "type", "computer", "agent"):
        return start(cfg, cmd, gui)
    if cmd in ("status", "doctor"):
        output = doctor(cfg) if cmd == "doctor" else session.active() or {"state": "idle"}
        print(json.dumps(output, indent=2, ensure_ascii=False))
    elif cmd == "examples":
        import menu
        for title, phrases in menu.examples(cfg).items():
            print(title, *("  " + phrase for phrase in phrases), "", sep="\n")
    elif cmd == "models":
        import menu
        print(menu.recommendation(cfg, menu.labels(cfg)))
        for row in menu.model_rows(cfg, menu.labels(cfg)).values():
            print(row.replace("\t", "  ·  "))
    elif cmd == "transcribe":
        print(Speech(dict(cfg, remote_stt=False, speak=False, smart_turn=False)).transcribe(read_wav(args.wav)))
    elif cmd in ("test", "ask", "say"):
        text = " ".join(args.text)
        if cmd == "test":
            decision = session.route(text, cfg)
            if decision["route"] == "command" and decision["action"] not in (
                    "app", "window", "voice", "cancel_answer", "cancel_all", "forget", "show_answer", "edit_project",
                    "manage_window", "computer", "control", "lookup", "edit_text", "insert_answer", "agent_status",
                    "cancel_agent", "leave_project", "freefall", "desk", "page", "draft"):
                decision["argv"] = actions.prepare(decision)
            print(json.dumps(decision, ensure_ascii=False))
        elif cmd == "ask":
            decision = session.route(text, cfg)
            if decision["route"] == "info":
                print(decision["text"])
                return
            if provider(cfg) == "off" or decision["route"] == "transcript":
                raise RuntimeError(tr(cfg, "choose"))
            print(brains.ask(text, {**cfg, "language": cfg["reply_language"]}, []))
        elif not cfg["speak"]:
            raise RuntimeError("Enable speech with omvoid-voice voice on")
        elif args.output:
            write_wav(args.output, *Speech(cfg).synthesize(text))
        else:
            Speech(cfg).say(text)
    else:
        if cmd == "brain":
            patch = select_brain(args)
        elif cmd == "voice":
            patch = {"speak": args.value != "off"}
            if args.value not in ("on", "off"):
                patch.update(voice=args.value, server_voice="", tts_adapter="")
        elif cmd == "confirmations" and args.kind:
            patch = {"confirm_" + args.kind: args.value == "on"}
        elif cmd == "confirm-close":
            patch = dict(confirm_close=args.value == "on", confirm_close_group=args.value == "on")
        elif cmd in _SWITCHES:
            patch = {cmd.replace("-", "_"): args.value == "on"}
        elif cmd in ("speech-server", "tts-adapter", "server-voice"):
            import speech_io
            value = "" if args.value == "off" else args.value
            if cmd == "speech-server":
                patch = dict(speech_server=value, remote_stt=False, server_voice="")
            else:
                if cmd == "tts-adapter" and value and value not in speech_io.adapters(cfg["reply_language"]):
                    raise ValueError("No such voice adapter for the reply language")
                patch = dict(tts_adapter="", server_voice="", speak=True)
                patch[cmd.replace("-", "_")] = value
        elif cmd == "reply-language":
            patch = {"reply_language": args.value}
        else:
            patch = {cmd: args.value}
        new = save(patch)
        print(f"confirmations {args.value} {args.kind or ''}".rstrip() if cmd == "confirmations" else
              new["effect"] if cmd == "effect" else
              f"{new['language']} · {new['mode']} · {provider(new)} · {models.profile(new)}")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (OSError, ValueError, ImportError, RuntimeError, subprocess.SubprocessError) as error:
        notify(str(error), True)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
