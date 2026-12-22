"""Optional offline intent selection. A model can propose a review, never run a command."""

import json
import re
from functools import lru_cache

import actions
import local_ai
import planner
import settings


_NEGATIVE = re.compile(r"\b(?:no|not|never|don['’]t|не|нет|нельзя|никогда|nicht|kein|keine|nunca)\b", re.I)
_TOPIC = ("You are a topic classifier. Classify the request into one category.\nExamples:\nWhy is water blue? => general\n"
          "Write a Python app => coding\nЧто такое солнце? => general\nНапиши программу => coding\n"
          "Compare two academic papers in detail => research\nReturn just the label.")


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
    question = actions.is_question(text, language)
    # This classifier can only choose one step. Never let it drop part of a request.
    if not question and (_NEGATIVE.search(text) or re.search(r"[;|\x60$<>]", text)
                         or planner.compound(text, language)):
        return unknown
    model = local_ai.installed_model(cfg)
    if model is None:
        return unknown
    if question:
        choices = ["general", "coding", "research", "unclear"]
        prompt = _TOPIC
    else:
        steps, _ = _commands("en" if language == "de" else language)
        _, topics = _commands(language)
        choices = [*steps, "question", "none"]
        prompt = ("Choose the most similar desktop command, question or none if no exact match. Options: "
                  + ", ".join(choices) + ". Return only the command.")
    grammar = "root ::= " + " | ".join(map(json.dumps, choices))
    try:
        answer = local_ai.ask([dict(role="system", content=prompt), dict(role="user", content=text)],
                              min(cfg.get("timeout", 60), 8), large=model == "4b",
                              runtime=cfg.get("_local_ai"), grammar=grammar)
    except RuntimeError:
        return unknown
    if answer not in choices or answer in ("unclear", "none"):
        return unknown
    if question:
        if answer in ("coding", "research") and cfg["mode"] == "hybrid" and settings.provider(cfg) in settings.EXTERNAL:
            return dict(route="answer", provider=settings.provider(cfg))
        return dict(route="answer", provider="builtin", model=model)
    if answer == "question":
        return dict(route="answer", provider="builtin", model=model) if text.endswith("?") else unknown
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
