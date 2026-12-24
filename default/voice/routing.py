"""Identify requests for a desktop plan and optional offline command suggestions."""

import json
import re
from functools import lru_cache

import actions
import local_ai
import planner
from settings import LANGUAGES


_SETUP = (
    r"(?:set up|prepare|organize|arrange) (?:my |a |the )?(?:[\w-]+ )?(?:workspace|desktop|windows)",
    r"(?:подготовь|организуй|собери|настрой|расположи) (?:(?:мне|мой|мое|мои) )?(?:рабочее (?:пространство|место)|рабочий стол|окна)",
    r"(?:bereite|organisiere|ordne|richte) (?:mir )?(?:meine[nr]? |die |den )?(?:arbeitsfläche|arbeitsplatz|desktop|fenster)",
    r"(?:prepara|organiza|ordena|configura) (?:mi |mis |el |las )?(?:espacio de trabajo|escritorio|ventanas)",
)


def plan_request(text, language):
    """Only an explicit desktop task may prompt for sharing a planning request."""
    if not text.isprintable() or len(text) > 500 or planner.NEGATIVE.search(text) or re.search(r"[;|\x60$<>]", text):
        return False
    setup = _SETUP[LANGUAGES.index(language)] + r"\b"
    if re.match(setup, actions.request(text, language)):
        return True
    # The user can also name the apps first and ask to arrange the windows last.
    parts = planner._parts(text, language)
    if len(parts) < 2 or not re.match(setup, parts[-1], re.I):
        return False
    first = actions.parse(parts[0], language, fixed_only=True)
    return bool(first and first["action"] == "launch")


@lru_cache(maxsize=4)
def _commands(language):
    choices = {}
    for name, value in actions._COMMANDS:
        if name in planner._ALLOWED:
            key = name if value is None else f"{name}.{value}"
            step = dict(action=name) if value is None else dict(action=name, value=value)
            choices[planner._label(language, key, step).lower()] = step
    # Generic verbs shared by different actions cannot corroborate a target.
    topics = {}
    for phrase, (name, value) in actions._rules(language)[0].items():
        for word in phrase.split():
            if len(word) >= 3:
                topics.setdefault(word, set()).add((name, value) if name == "launch" else name)
    return choices, {word: next(iter(kinds)) for word, kinds in topics.items() if len(kinds) == 1}


def decide(text, cfg):
    unknown = {"route": "unknown"}
    if (not cfg.get("router") or cfg.get("remote_stt") or cfg.get("mode") not in ("hybrid", "local")
            or not isinstance(text, str) or not text.isprintable() or len(text) > 240
            or len(text.split()) < 2 or not any(c.isalpha() for c in text)):
        return unknown
    language = cfg["language"]
    # This classifier can only choose one step. Never let it drop part of a request.
    if planner.NEGATIVE.search(text) or re.search(r"[;|\x60$<>]", text) or planner.compound(text, language):
        return unknown
    model = local_ai.installed_model(cfg)
    if model is None:
        return unknown
    steps, _ = _commands("en" if language == "de" else language)
    _, topics = _commands(language)
    choices = [*steps, "none"]
    prompt = ("Choose the most similar desktop command, or none for a question or no exact match. Options: "
              + ", ".join(choices) + ". Return only the command.")
    grammar = "root ::= " + " | ".join(map(json.dumps, choices))
    try:
        answer = local_ai.ask([dict(role="system", content=prompt), dict(role="user", content=text)],
                              min(cfg.get("timeout", 60), 8), large=model == "4b",
                              runtime=cfg.get("_local_ai"), grammar=grammar, tokens=12)
    except RuntimeError:
        return unknown
    if answer not in steps:
        return unknown
    step = steps[answer]
    name, value = step["action"], step.get("value")
    words = actions.request(text, language).split()
    topic = (name, value) if name == "launch" else name
    if not any(topics.get(word) == topic for word in words):
        return unknown
    digits = re.findall(r"\d+", text)
    if digits and (name != "workspace" or digits != [str(value)]):
        return unknown
    if name == "workspace" and isinstance(value, int):
        if not digits and not set(actions.vocabulary(language)["numbers"][value - 1]).intersection(words):
            return unknown
    return dict(route="plan", steps=[step.copy()])
