"""Short-lived arithmetic context, optionally bound to a verified nested window."""
import re
import time

import actions
import computer
import controls
import review
import status_answers
import windows
from settings import LANGUAGES, tr


def forget(desk):
    desk.calculation = None


def opened(desk, window):
    desk.calculation = time.monotonic() + 60, window, ""


def _context(desk):
    state = desk.calculation
    return state[1:] if isinstance(state, tuple) and time.monotonic() < state[0] else (None, "")


def result(desk):
    return _context(desk)[1]


def request(text, cfg, desk):
    if cfg["mode"] == "cloud" or cfg["remote_stt"]:
        return
    lang = cfg["language"]
    i = LANGUAGES.index(lang)
    key = actions.request(re.sub(r"(?<=\d),(?=\d)", ".", text), lang)
    lead = ("(?:and )?now", "(?:а |и )?теперь", "(?:und )?jetzt", "(?:y )?ahora")[i]
    key = re.sub(rf"^(?:{lead}) ", "", key)
    window, previous = _context(desk)
    key = key.removeprefix(("agent ", "агент ", "agent ", "agente ")[i])
    close = ("close (?:(?:the )?calculator|it)", "закрой (?:калькулятор|его)", "schliesse den rechner", "cierra la calculadora")
    copy = ("copy (?:the )?result", "скопируй результат", "kopiere das ergebnis", "copia el resultado")
    decision = dict(route="command", action="desk", value="calculate", text=text, window=window, previous=previous)
    if isinstance(desk.calculation, tuple) and "?" not in text and "¿" not in text:
        if desk.calculation[1] and re.fullmatch(close[i], key):
            return dict(decision, op="close") if window else dict(route="info", text=tr(cfg, "focus_changed"))
        if re.fullmatch(copy[i], key):
            return dict(decision, op="copy") if previous else dict(route="info", text=tr(cfg, "no_answer"))
    if calc := status_answers.arithmetic(key, lang, previous):
        expression, number = calc
        answer = status_answers.number_reply(number, cfg["reply_language"], 9 if window else 8)
        if number is None:
            forget(desk)
            return dict(route="info", text=answer)
        return dict(decision, op="solve", expression=expression, answer=answer)


def run(cfg, desk, decision, speech):
    import automation
    import session
    op, window = decision["op"], decision["window"]
    previous = decision["previous"]
    value = decision.get("answer", previous)
    if cfg["mode"] == "cloud" or cfg["remote_stt"] or session.locked():
        raise RuntimeError(tr(cfg, "unknown"))
    if window or op == "copy":
        kind = {"solve": ("fill", "press"), "close": "close", "copy": "export"}[op]
        if not review.review(cfg, tr(cfg, "desk") if window else "OMVOID Voice", decision["text"],
                             decision.get("expression", previous), tr(cfg, "execute"), kind=kind,
                             speech=controls.review_voice(cfg, speech, [decision])):
            return
    if (window, previous) != _context(desk) or session.locked():
        raise RuntimeError(tr(cfg, "focus_changed"))
    forget(desk)
    if window:
        task = automation.Task(cfg, desk, "private", decision["text"])
        if task.gui("calculate", window, op, previous, decision.get("expression"), value) is not True:
            raise RuntimeError(tr(cfg, "focus_changed"))
    if op == "copy":
        actions.execute(dict(action="dictate", value=value))
        if computer._clipboard(LANGUAGES.index(cfg["language"])) != value:
            raise RuntimeError(tr(cfg, "no_answer"))
    desk.calculation = time.monotonic() + 60, None if op == "close" else window, value
    return value if op == "solve" else tr(cfg, "copied" if op == "copy" else "done")


def display(cfg, window, op, previous, expression, expected):
    """Runs on the nested accessibility bus. Never type through the host seat."""
    import gui
    error = tr(cfg, "focus_changed")
    current = gui._focused(window)
    if window[2].casefold() not in windows._PRODUCTS["calculator"]:
        raise RuntimeError(error)
    api, dbus_error = computer._api()
    try:
        target, items, _ = computer._snapshot(api, title=current["title"])
        if list(target[0]) != window:
            raise RuntimeError(error)
        field, = [node for k, _, node in items if k == "field" and computer._usable(api, k, node)]

        def read():
            return api.Text.get_text(field, 0, 100).replace("−", "-").replace(",", ".")

        if read() != previous.replace(",", ".") or gui._focused(window) != current:
            raise RuntimeError(error)
        if op == "copy":
            return True
        if op == "close":
            windows.dispatch("killclient", f"client,{window[0]}")
            for _ in range(25):
                if not any(w["window"] == window for w in gui.list_windows()):
                    return True
                time.sleep(.04)
            raise RuntimeError(error)
        equal, = [node for k, name, node in items if name == "=" and computer._usable(api, k, node)]
        decimal = "," if any(name == "," for _, name, _ in items) else "."
        equation = expression.translate(str.maketrans("-*/.", "−×÷" + decimal))
        if (field.set_text_contents(equation) and read() == expression.replace("*", "×").replace("/", "÷")
                and gui._focused(window) == current and equal.do_action(0)):
            for _ in range(30):
                time.sleep(.04)
                if read() == expected.replace(",", ".") and gui._focused(window) == current:
                    return True
    except (ValueError, dbus_error):
        pass
    raise RuntimeError(computer._LABELS["unverified"][LANGUAGES.index(cfg["language"])])
