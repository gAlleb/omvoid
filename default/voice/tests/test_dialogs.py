"""Check review and menu behavior without a real desktop, microphone or installer."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
import menu
import models
import review
import settings


class ReviewDialogs(unittest.TestCase):
    @patch("review._gtk", side_effect=AssertionError("unexpected review"))
    def test_no_dialog_voice_or_inferred_access_when_disabled(self, gtk):
        cfg = settings.resolve(dict(confirmations=False, voice_confirm=True))
        speech = Mock()
        self.assertTrue(review.review(cfg, "Plan", "", "Open", "Run", speech=speech))
        self.assertFalse(review.review(cfg, "Project", "", "", "Choose", choices={"workspace": "Edit"}))
        self.assertEqual(review.show(cfg, "Draft", "", "Text"), "Text")
        speech.confirm.assert_not_called()
        gtk.assert_not_called()

    def test_mixed_plan_shows_one_review_when_either_step_needs_it(self):
        import tasks
        cfg = settings.resolve(dict(language="en", confirm_plan=False, confirm_search=False))
        steps = [dict(action="workspace", value=8), dict(action="web", value="google", query="Mango", on=8)]
        gtk = MagicMock()
        gtk.Dialog.return_value.run.return_value = gtk.ResponseType.CANCEL
        with patch("review._gtk", return_value=(Mock(), gtk, Mock())), patch("session.locked", return_value=False), \
                patch("planner._workspace", return_value=("DP", 1)), patch("planner._launch") as launch, \
                patch("actions.execute") as dispatch:
            for flag in ("confirm_plan", "confirm_search"):
                self.assertIsNone(tasks.run({**cfg, flag: True}, Mock(), "plan", "Search", steps=steps))
            self.assertEqual(gtk.Dialog.call_count, 2)
            launch.assert_not_called()
            dispatch.assert_not_called()
            self.assertTrue(tasks.run(cfg, Mock(), "plan", "Search", steps=steps))
            launch.assert_called_once()
            dispatch.assert_called_once()
            self.assertEqual(gtk.Dialog.call_count, 2)

    def test_close_reaches_compositor_before_return(self):
        cfg = settings.resolve({"language": "en"})
        gtk = MagicMock()
        with patch("review._gtk", return_value=(Mock(), gtk, Mock())):
            for accept in (True, False):
                dialog = gtk.Dialog.return_value
                dialog.reset_mock()
                dialog.run.return_value = gtk.ResponseType.ACCEPT if accept else gtk.ResponseType.CANCEL
                result = review.review(cfg, "Review desktop actions", "Open Terminal, Open Terminal,",
                                       "1. Open terminal\n2. Open terminal", "Run actions")
                self.assertEqual(result, accept)
                dialog.assert_has_calls([call.destroy(), call.get_display().sync()])
            chooser = gtk.FileChooserDialog.return_value
            chooser.run.return_value = gtk.ResponseType.CANCEL
            self.assertIsNone(review.choose_folder(cfg))
            chooser.assert_has_calls([call.destroy(), call.get_display().sync()])


class VoiceMenu(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.home), "PATH": str(self.home)}))
        self.terminal = self.enterContext(patch("menu.subprocess.run"))
        self.launch = self.enterContext(patch("menu.subprocess.Popen"))

    def test_confirmation_switch_preserves_preferences_and_only_changes_prompts(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop") as stop, \
                patch("session.active", return_value={}), patch("builtins.print"):
            cfg = settings.load(dict(language="ru", mode="hybrid", brain="codex", voice_confirm=True,
                                     confirm_close=False, agent_browser=False))
            self.assertTrue(cfg["confirmations"])
            keys = ["settings", "confirmations", "confirmations", "back", "permissions", "project_access", "edit",
                    "back", "advanced", "back", "confirmations", "confirmations", "back", None, None]
            with patch("menu.dialog", side_effect=keys) as dialog:
                menu.menu(cfg, main.menu_save, Mock())
            pages = [c.args[2] for c in dialog.call_args_list]
            self.assertEqual(pages[4]["confirmations"], pages[5]["confirmations"])
            self.assertIn(menu.labels(cfg)["on"], pages[5]["desktop_agent"])
            self.assertEqual(pages[6].keys(), {"read", "edit"})
            self.assertFalse({"voice_confirm", "confirm_close"} & pages[9].keys())
            self.assertEqual(settings.load(), dict(cfg, project_access="edit"))
            for value in ("off", "on"):
                main.main("confirmations", value)
                self.assertEqual(settings.load(), dict(cfg, project_access="edit", confirmations=value == "on"))
            self.assertEqual(stop.call_count, 5)
            for invalid in (dict(confirmations=0), dict(confirmations="off"), dict(project_access="workspace")):
                with self.assertRaises(ValueError):
                    settings.load(invalid)

    def test_every_confirmation_can_be_changed_under_the_master_switch(self):
        for language in settings.LANGUAGES:
            cfg = settings.resolve(dict(language=language, confirmations=False))
            labels = menu.labels(cfg)
            for name, kinds in settings.CONFIRM_GROUPS.items():
                keys = ["confirm_" + key for key in kinds]
                with patch("menu.dialog", side_effect=["rules", name, *keys, "back", None, None]) as dialog:
                    current = cfg.copy()
                    def save(patch):
                        current.update(patch)
                        return current
                    menu.confirmation_menu(current, labels, save)
                self.assertEqual(list(dialog.call_args_list[2].args[2]), [*keys, "back"])
                self.assertEqual(dialog.call_args_list[-2].kwargs["selected"], name)
                self.assertFalse(current["confirmations"])
                self.assertFalse(any(settings.requires_confirmation(current, k) for k in settings.CONFIRM_KINDS))
                current["confirmations"] = True
                self.assertEqual([k for k in settings.CONFIRM_KINDS if not settings.requires_confirmation(current, k)],
                                 list(kinds))

    def test_confirmation_menu_separates_global_state_rules_and_method(self):
        for lang in settings.LANGUAGES:
            cfg = settings.resolve(dict(language=lang, confirmations=False, confirm_search=False))
            labels = menu.labels(cfg)
            def save(change):
                cfg.update(change)
                return cfg
            keys = ["confirmations", "voice_confirm", True, "confirmations", "confirmations", None]
            with patch("menu.dialog", side_effect=keys) as dialog:
                menu.confirmation_menu(cfg, labels, save)
            off, on, method, voice, disabled, restored = [c.args[2] for c in dialog.call_args_list]
            self.assertEqual(off, {"confirmations": labels["confirm_enable"], "rules": labels["rules_saved"] + "…",
                                   "back": labels["previous"]})
            self.assertEqual(on["confirmations"], labels["confirm_disable"])
            self.assertEqual(method, {False: labels["button_only"], True: labels["button_voice"]})
            self.assertIn(labels["button_voice"], voice["voice_confirm"])
            self.assertEqual(disabled, off)
            self.assertEqual(voice, restored)
            self.assertFalse(cfg["confirm_search"])
            self.assertTrue(cfg["voice_confirm"])

    def test_legacy_close_flag_and_individual_cli_choices_survive_reload(self):
        config = self.home / "voice.json"
        config.write_text('{"confirm_close":false}')
        with patch.object(settings, "CONFIG", config), patch("session.stop"), patch("builtins.print"):
            self.assertFalse(settings.load()["confirm_close_group"])
            main.main("confirmations", "on", "close_group")
            main.main("confirmations", "off", "terminal")
            main.main("confirmations", "off")
            main.main("confirmations", "on")
            cfg = settings.load()
            self.assertFalse(cfg["confirm_close"])
            self.assertTrue(cfg["confirm_close_group"])
            self.assertFalse(cfg["confirm_terminal"])
            self.assertTrue(cfg["confirm_enter"])
            with self.assertRaises(ValueError):
                settings.load({"confirm_edits": "off"})

    def test_no_rofi_for_approval_or_error_when_disabled(self):
        cfg = settings.resolve(dict(confirmations=False))
        with patch("menu.dialog", side_effect=AssertionError("unexpected Rofi")), patch("main.notify") as notify:
            self.assertTrue(menu.confirm(cfg, {}, "Download", "OK", kind="download"))
            menu.error(cfg, "Missing CLI")
            notify.assert_called_once_with("Missing CLI", error=True)
        self.terminal.assert_not_called()

    def test_examples_menu_and_cli_follow_permissions_without_running_anything(self):
        cfg = settings.resolve(dict(language="ru", mode="hybrid", brain="codex", agent_browser=False))
        with patch("menu.dialog", side_effect=["examples", 2, None]) as dialog, \
                patch("session.routines.names", return_value=["Мой день"]), patch("main.load", return_value=cfg), \
                patch("builtins.print") as output:
            run = Mock()
            menu.menu(cfg, Mock(), run)
            main.main("examples")
        rows = list(dialog.call_args_list[1].args[2].values())
        self.assertEqual(rows[0], "Мой день\tМои фразы")
        self.assertIn("Введи текст привет\tВвод текста", rows)
        self.assertNotIn("Агент в браузере", str(rows))
        self.assertEqual([row.partition("\t")[0] for row in rows],
                         [s.strip() for c in output.call_args_list for s in c.args[1:] if s])
        run.assert_not_called()

    def test_no_setup_or_capture_confirmation_still_requires_a_selected_region(self):
        cfg = settings.resolve(dict(mode="hybrid", brain="codex", confirmations=False))
        with patch("main.choose", side_effect=AssertionError("unexpected question")), \
                patch("models.installed", return_value=True), patch("models.missing", return_value=["silero"]), \
                patch("models.runtime"), patch("models.install") as install, patch("main.notify"), \
                patch("session.Display"), patch("session.locked", return_value=False), \
                patch("subprocess.check_output", return_value=b"image") as capture:
            main.setup(cfg)
            install.assert_called_once()
            self.terminal.return_value = Mock(returncode=1, stdout="")
            self.assertIsNone(main.screen_region(cfg))
            capture.assert_not_called()
            self.terminal.return_value = Mock(returncode=0, stdout="10,20 30x40")
            self.assertEqual(main.screen_region(cfg), b"image")
            capture.assert_called_once_with(["grim", "-g", "10,20 30x40", "-"], timeout=15)

    def test_effect_menu_previews_only_when_idle(self):
        for language, effect in (("ru", "edge"), ("en", "panel"), ("de", "halo"), ("es", "ribbons")):
            cfg = settings.resolve(dict(language=language))
            t = menu.labels(cfg)
            save = Mock(return_value={**cfg, "effect": effect})
            active = {"state": "listening"} if effect == "halo" else {}
            with patch("session.active", return_value=active), patch("session.preview_effect") as preview, \
                    patch("menu.dialog", side_effect=["settings", "effect", effect, None, None]) as dialog:
                menu.menu(cfg, save, Mock())
            _, before, picker, after, _ = dialog.call_args_list
            self.assertEqual(before.args[2]["effect"], t["effect"] + "\t" + t["panel"])
            self.assertEqual(tuple(picker.args[2]), settings.CHOICES["effect"])
            if language == "ru":
                self.assertEqual(list(picker.args[2].values()), ["Панель", "Подсветка края", "Кольцо", "Ленты"])
            self.assertEqual(picker.kwargs["selected"], "panel")
            save.assert_called_once_with({"effect": effect})
            self.assertEqual(after.args[2]["effect"], t["effect"] + "\t" + t[effect])
            if active:
                preview.assert_not_called()
            else:
                preview.assert_called_once_with(save.return_value, t[effect])

    def test_effect_cli_saves_only_valid_choices_without_stopping_voice(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop") as stop, \
                patch("builtins.print"):
            self.assertEqual(settings.load()["effect"], "panel")
            for effect in ("edge", "halo", "ribbons", "panel"):
                main.main("effect", effect)
                self.assertEqual(settings.load()["effect"], effect)
            with self.assertRaisesRegex(ValueError, "Invalid effect"):
                settings.load({"effect": "unknown"})
            stop.assert_not_called()
            main.save({"effect": "edge", "speak": False})
            stop.assert_called_once_with()

    def test_first_use_conversation_and_navigation(self):
        cfg = settings.resolve({"language": "ru", "brain": "codex", "mode": "hybrid"})
        for installed, active, keys in (
            (False, {}, ["setup", "examples", "settings", "freefall"]),
            (True, {}, ["toggle", "once", "dictate", "freefall", "tasks", "examples", "settings"]),
            (True, {"state": "listening"}, ["stop", "examples", "settings"]),
        ):
            with patch("models.installed", return_value=installed), patch("session.active", return_value=active), \
                    patch("menu.dialog", side_effect=["settings", "speech", None, "back", None]) as dialog:
                menu.menu(cfg, Mock(), Mock())
            root, settings_page, voice, back, home = dialog.call_args_list
            self.assertEqual(list(root.args[2]), keys)
            self.assertIn("speech", settings_page.args[2])
            self.assertIn("smart_turn", voice.args[2])
            self.assertEqual(settings_page.args, back.args)
            self.assertEqual(root.args, home.args)
            if installed:
                self.assertIn("Codex CLI", root.args[3])

    def test_agent_permissions_are_scoped_and_validated(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop") as stop:
            cfg = settings.load({"language": "ru", "confirm_close": False})
            defaults = dict(desktop_agent="ask", agent_desktop="private", agent_browser=True, agent_progress=True)
            self.assertEqual({key: cfg[key] for key in defaults}, defaults)
            choices = ["settings", "permissions", "agent_desktop", "window", "agent_browser", "agent_progress",
                       "desktop_agent", "off", "desktop_agent", "off", "agent_desktop", None, "back", None, None]
            with patch("menu.dialog", side_effect=choices) as dialog:
                menu.menu(cfg, main.menu_save, Mock())
            self.assertEqual(stop.call_count, 4)
            self.assertEqual(settings.load(), dict(cfg, desktop_agent="off", agent_desktop="window",
                                                   agent_browser=False, agent_progress=False))
            self.assertEqual(tuple(dialog.call_args_list[3].args[2]), ("private", "window"))
            self.assertEqual(tuple(dialog.call_args_list[7].args[2]), ("ask", "off"))
            self.assertEqual(dialog.call_args_list[-2].kwargs["selected"], "permissions")
            for key, value in (("desktop_agent", "always"), ("agent_desktop", "screen"),
                               ("agent_browser", 1), ("agent_progress", "off")):
                with self.assertRaises(ValueError):
                    settings.load({key: value})

    def test_agent_menu_reuses_provider_and_project_choices(self):
        self.enterContext(patch("models.installed", return_value=True))
        active = self.enterContext(patch("session.active", return_value={}))
        for language in settings.LANGUAGES:
            cfg = settings.resolve(dict(language=language, mode="hybrid", brain="codex"))
            run, save = Mock(return_value=None), Mock()
            with patch("menu.provider_settings", return_value=None) as choose, \
                    patch("menu.dialog", side_effect=["settings", "permissions", "brain", "agent"]) as dialog:
                menu.menu(cfg, save, run)
            _, options, page, _ = dialog.call_args_list
            self.assertIn(page.args[1], options.args[2]["permissions"])
            self.assertIn("Super+Alt+V", page.args[3])
            self.assertIn("Codex", page.args[2]["brain"])
            self.assertIn("agent", page.args[2])
            choose.assert_called_once()
            run.assert_called_once_with("agent")
            save.assert_not_called()
        for change in ({"mode": "cloud"}, {"remote_stt": True}, {}):
            active.return_value = {} if change else {"state": "listening"}
            with patch("menu.dialog", side_effect=["settings", "permissions", None, None, None]) as dialog:
                menu.menu(dict(cfg, **change), save, run)
            rows = dialog.call_args_list[2].args[2]
            self.assertNotIn("agent", rows)
            self.assertEqual("desktop_agent" in rows, not change)

    def test_background_has_an_explicit_resume_action_and_speech_reports_aec(self):
        cfg = settings.resolve(dict(language="ru"))
        with patch("models.installed", return_value=True), patch("session.wake") as wake, \
                patch("session.active", return_value=dict(state="background")), \
                patch("menu.dialog", return_value="resume") as dialog:
            menu.menu(cfg, Mock(), Mock(side_effect=AssertionError))
            self.assertEqual(list(dialog.call_args.args[2])[:2], ["resume", "stop"])
            wake.assert_called_once()
        for module, active, status in ((False, False, "aec_missing"), (True, False, "aec_ready"), (True, True, "aec_active")):
            with patch("interrupt.diagnostics", return_value={"webrtc_aec": module}), \
                    patch("session.active", return_value=dict(aec_active=active)), \
                    patch("menu.dialog", side_effect=["settings", "speech", None, None, None]) as dialog:
                menu.menu(cfg, Mock(), Mock())
                self.assertIn(menu.labels(cfg)[status], dialog.call_args_list[2].args[3])

    def test_silence_menu_preserves_custom_values_and_distinguishes_zero_from_escape(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop") as stop:
            cfg = settings.load({"language": "ru", "idle_timeout": 90})
            for picked in (None, 0, 120, 45):
                selection = ["settings", "speech", "idle_timeout", picked, None, None, None]
                with patch("menu.dialog", side_effect=selection) as dialog:
                    menu.menu(cfg, main.menu_save, Mock())
                picker = dialog.call_args_list[3]
                self.assertEqual(picker.kwargs["selected"], cfg["idle_timeout"])
                self.assertIn(cfg["idle_timeout"], picker.args[2])
                self.assertIn(0, picker.args[2])
                expected = cfg["idle_timeout"] if picked is None else picked
                cfg = settings.load()
                self.assertEqual(cfg["idle_timeout"], expected)
                self.assertTrue(dialog.call_args_list[4].args[2]["idle_timeout"].endswith(picker.args[2][expected]))
            self.assertEqual(stop.call_count, 3)
            for invalid in (-1, False, 0.0, 1, 601):
                with self.assertRaises(ValueError):
                    settings.resolve(dict(idle_timeout=invalid))

    def test_close_confirmation_is_independent_of_spoken_approval(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop"), \
                patch("session.active", return_value={}), patch("builtins.print"):
            cfg = settings.load({"language": "ru", "voice_confirm": True})
            self.assertTrue(cfg["confirm_close"])
            selection = ["settings", "confirmations", "rules", "desktop", "confirm_close", None, None, None, None, None]
            with patch("menu.dialog", side_effect=selection) as dialog:
                menu.menu(cfg, main.menu_save, Mock())
            for index, value in ((4, "ask_first"), (5, "skip")):
                self.assertEqual(dialog.call_args_list[index].args[2]["confirm_close"],
                                 "Закрытие одного окна\t" + menu.labels(cfg)[value])
            self.assertFalse(settings.load()["confirm_close"])
            self.assertTrue(settings.load()["confirm_close_group"])
            for value in ("on", "off"):
                main.main("confirm-close", value)
                cfg = settings.load()
                self.assertTrue(cfg["voice_confirm"])
                with patch("interrupt.diagnostics", return_value={}), patch("computer._api"), \
                        patch("models.missing", return_value=["silero"]):
                    self.assertIs(main.doctor(cfg)["confirm_close"], value == "on")
                    self.assertIs(main.doctor(cfg)["confirm_close_group"], value == "on")

    def test_model_overview_distinguishes_selected_downloaded_and_missing(self):
        for language in settings.LANGUAGES:
            cfg = settings.resolve(dict(language=language, mode="hybrid", brain="codex"))
            t = menu.labels(cfg)
            installed = set(models.assets(cfg)) | {"parakeet"}
            with patch("models.installed", side_effect=installed.__contains__), \
                    patch("local_ai.download_mb", return_value=0):
                rows = menu.model_rows(cfg, t)
                self.assertNotIn("setup", rows)
                self.assertIn(t["selected"], rows[models.profile(cfg)])
                for key in ("parakeet", "builtin"):
                    self.assertIn(t["installed"], rows[key])
                self.assertIn(settings.tr(cfg, "download"), rows["tiny"])
                self.assertIn("1/8", rows["piper"])
                installed.remove(models.profile(cfg))
                self.assertIn("setup", menu.model_rows(cfg, t))

    def test_piper_chooses_reply_language_and_shows_only_the_missing_download(self):
        cfg = settings.resolve(dict(language="ru"))
        with patch("models.installed", side_effect={"ru-irina"}.__contains__), \
                patch("menu.dialog", side_effect=["en-ryan", "use"]) as dialog:
            patch_ = menu.choose_model(cfg, menu.labels(cfg), "piper", "Piper")
        self.assertEqual(patch_, dict(voice="en-ryan", reply_language="en", speak=True))
        self.assertIn("Выбрано", dialog.call_args_list[0].args[2]["ru-irina"])
        self.assertIn("Скачать", dialog.call_args_list[0].args[2]["en-ryan"])

    def select(self, language="en"):
        save, run = Mock(), Mock()
        with patch("menu.dialog", return_value="freefall") as dialog:
            menu.menu(settings.resolve({"language": language}), save, run)
        save.assert_not_called()
        run.assert_not_called()
        rows = dialog.call_args.args[2]
        self.assertEqual(list(rows)[3], "freefall")
        return rows["freefall"]

    def test_invalid_api_and_cancelled_consent_preserve_the_previous_provider(self):
        cfg = settings.resolve({"language": "en"})
        for url in ("https://host.example:0", "https://host.example/?key=test",
                    "http://localhost", "https://host.example/v1"):
            choices = ["settings", "brain", "custom", "model", url, None, None, None]
            with patch("menu.dialog", side_effect=choices):
                save = Mock()
                menu.menu(cfg, save, Mock())
                save.assert_not_called()
        self.assertEqual(self.terminal.call_count, 3)

    def test_return_from_private_requires_consent_for_saved_provider(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop"), \
                patch("local_ai.installed_model", return_value=""), patch("models.installed", return_value=True):
            settings.load(dict(language="ru", mode="hybrid", brain="codex"))
            cfg = settings.load(dict(mode="local"))
            for accepted in (None, False, True):
                choices = ["settings", "mode", "hybrid", accepted, None, None]
                with patch("menu.dialog", side_effect=choices) as dialog:
                    menu.menu(cfg, main.menu_save, Mock())
                root, page, _, consent, updated, _ = dialog.call_args_list
                self.assertIn("Qwen3 0.6B", root.args[3])
                self.assertIn("Qwen3 0.6B", page.args[2]["brain"])
                self.assertIn("Codex CLI", consent.args[3])
                self.assertIn("Codex CLI" if accepted else "Qwen", updated.args[2]["brain"])
                self.assertEqual(settings.load()["mode"], "hybrid" if accepted else "local")

    def test_choosing_qwen_in_hybrid_keeps_the_mode(self):
        cfg = settings.resolve(dict(language="ru", mode="hybrid", brain="codex"))
        with patch("menu.dialog", return_value="qwen4"):
            change = menu.provider_settings(menu.labels(cfg), menu.PROVIDERS, cfg)
        self.assertEqual((change["mode"], change["brain"], change["model"]), ("hybrid", "builtin", "4b"))

    def test_first_mode_selection_offers_only_compatible_providers(self):
        with patch.object(settings, "CONFIG", self.home / "voice.json"), patch("session.stop"), \
                patch("brains.available", return_value={"codex": "codex"}), patch("models.installed", return_value=False):
            for mode, pick in (("hybrid", ["builtin"]), ("cloud", ["codex", "skip", True])):
                cfg = settings.load(dict(language="ru", mode="local", brain="off"))
                choices = ["settings", "mode", mode, *pick, None, None]
                with patch("menu.dialog", side_effect=choices) as dialog:
                    menu.menu(cfg, main.menu_save, Mock())
                options = dialog.call_args_list[3].args[2]
                self.assertNotIn("off", options)
                self.assertEqual("builtin" in options, mode == "hybrid")
                self.assertEqual(settings.load()["mode"], mode)
                self.assertEqual(settings.load()["brain"], pick[0])

    def test_missing_install_opens_only_the_interactive_installer(self):
        for index, language in enumerate(settings.LANGUAGES):
            self.assertEqual(self.select(language), menu.LABELS["install_freefall"][index])
            args, kwargs = self.terminal.call_args
            self.assertEqual(args[0], [menu.ROOT / "bin/omvoid-launch-tui", menu.ROOT / "bin/omvoid-menu",
                                       "--run", menu.ROOT / "bin/omvoid-install-freefall"])
            self.assertEqual(kwargs["env"]["TERMINAL"], "alacritty")
        self.launch.assert_not_called()

    def test_existing_install_prefers_the_mango_helper_even_without_a_symlink(self):
        folder = self.home / ".local/share/freefall-skydive"
        folder.mkdir(parents=True)
        helper = folder / "mango-tray"
        helper.touch(mode=0o700)
        self.assertIsNone(menu.freefall_command())
        (folder / "freefall").touch(mode=0o700)
        self.assertEqual(self.select("ru"), "Управление экраном через Freefall")
        self.assertEqual(self.launch.call_args.args[0], [helper])
        self.terminal.assert_not_called()

    def test_standalone_install_opens_only_the_bar(self):
        binary = self.home / "freefall"
        binary.touch(mode=0o700)
        self.assertEqual(self.select(), "Control the screen with Freefall")
        self.assertEqual(self.launch.call_args.args[0], [str(binary), "--mode", "linux", "--bar"])
        self.terminal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
