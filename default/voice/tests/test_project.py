"""Project reviews and edits use only disposable, local test files."""

import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project


def change(path, old, new):
    return {"path": path, "old": old, "new": new}


class ProjectReview(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / "workspace"
        self.root.mkdir()
        self.enterContext(patch.dict(os.environ, {"HOME": str(self.home)}))

    def write(self, name, text="original\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        return path

    @unittest.skipUnless(shutil.which("rg"), "inventory needs ripgrep")
    def test_inventory_uses_ignore_rules_and_excludes_sensitive_paths(self):
        self.assertEqual(project.inventory(self.root), [])
        self.write(".gitignore", "ignored.py\n")
        for name in ("ignored.py", "auth.json", "credentials.txt", "api_token.py", ".env", ".env.json",
                     "api_key.json", "apikey.ini", "service-account.json", "src/api-key.toml",
                     "src/.env.toml", ".git/config", "node_modules/app.js", "build/app.js", "image.png",
                     "README", "main.py", "src/lib.py", "bin/omvoid-example", "src/deeper/note.md"):
            self.write(name)
        self.write("large.txt", "x" * (project._LIMIT + 1))
        (self.root / "alias.py").symlink_to(self.root / "main.py")
        self.assertEqual(project.inventory(self.root),
                         ["README", "main.py", "bin/omvoid-example", "src/lib.py", "src/deeper/note.md"])

    def test_inventory_rejects_home_files_and_linked_roots_before_scanning(self):
        link = self.home / "alias"
        link.symlink_to(self.root, target_is_directory=True)
        with patch("project.subprocess.Popen") as scan:
            for path in (self.home, link, self.write("file.py"), self.home / "missing"):
                with self.subTest(path=path), self.assertRaises(RuntimeError):
                    project.inventory(path)
            scan.assert_not_called()

    def test_paths_cannot_escape_or_name_hidden_data(self):
        outside = self.write("../other.py")
        for name in (str(outside), "../other.py", "src/../../other.py", "./main.py", "src//lib.py",
                     "src\\main.py", ".env", "src/.env.json", ".git/config", "a\nb.py", "private_key.txt"):
            with self.subTest(name=name):
                self.assertFalse(project.allowed(name))
                with self.assertRaises(RuntimeError):
                    project.read(self.root, name)
                with self.assertRaises(RuntimeError):
                    project.edits(self.root, {}, [change(name, "", "replaced")])
        self.assertEqual(outside.read_text(), "original\n")

    def test_exact_utf8_reads_and_rejected_content(self):
        text = "Пример ñ\r\nNo final newline"
        self.write("ok.txt", text)
        self.assertEqual(project.read(self.root, "ok.txt"), text)
        self.write("binary.txt", "a\0b")
        self.write("large.txt", "a" * (project._LIMIT + 1))
        self.write("invalid.txt").write_bytes(b"\xff\xfe")
        for name in ("binary.txt", "large.txt", "invalid.txt"):
            with self.subTest(name=name), self.assertRaises((RuntimeError, UnicodeError)):
                project.read(self.root, name)

    def test_linked_files_and_directories_cannot_be_read_or_overwritten(self):
        outside = self.write("../other/code.txt")
        (self.root / "linked.txt").symlink_to(outside)
        (self.root / "sub").symlink_to(outside.parent, target_is_directory=True)
        os.link(outside, self.root / "hard.txt")
        for name in ("linked.txt", "sub/code.txt", "hard.txt"):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                project.read(self.root, name)
            with self.assertRaises(RuntimeError):
                project.apply(self.root, {name: "original\n"}, {name: "changed\n"})
        with self.assertRaises(RuntimeError):
            project.edits(self.root, {}, [change("sub/new.txt", "", "no")])
        self.assertEqual(outside.read_text(), "original\n")
        self.assertFalse((outside.parent / "new.txt").exists())

    def test_preview_diff_apply_and_executable_permissions(self):
        script = self.write("run.sh", "#!/bin/sh\necho old\n")
        script.chmod(0o751)
        original = {"run.sh": project.read(self.root, "run.sh")}
        proposed = project.edits(self.root, original, [
            change("run.sh", "old", "intermediate"), change("run.sh", "intermediate", "new"),
            change("note.txt", "", "Новая строка"),
        ])
        diff = project.diff(original, proposed)
        self.assertIn("--- a/run.sh\n+++ b/run.sh\n", diff)
        self.assertIn("-echo old\n+echo new\n", diff)
        self.assertIn("--- /dev/null\n+++ b/note.txt\n", diff)
        self.assertIn("+Новая строка\n\\ No newline at end of file\n", diff)
        self.assertEqual(script.read_text(), original["run.sh"])
        self.assertFalse((self.root / "note.txt").exists())
        project.apply(self.root, original, proposed)
        self.assertEqual(script.read_text(), "#!/bin/sh\necho new\n")
        self.assertEqual(stat.S_IMODE(script.stat().st_mode), 0o751)
        self.assertEqual((self.root / "note.txt").read_text(), "Новая строка")
        self.assertEqual({p.name for p in self.root.iterdir()}, {"run.sh", "note.txt"})

    def test_refuses_unreviewed_files_and_ambiguous_or_empty_edits(self):
        other = self.write("other.txt")
        originals = {"a.txt": "aaa word word\n"}
        for proposal in ([], [change("other.txt", "", "replace")], [change("other.txt", "original", "new")],
                         [change("a.txt", "word", "new")], [change("a.txt", "aa", "new")],
                         [change("a.txt", "missing", "new")], [change("a.txt", "", "new")],
                         [change("a.txt", "aaa", "aaa")], [change("a.txt", "aaa word word", "")],
                         [change("new.txt", "", "a"), change("new.txt", "", "b")],
                         [{"path": "a.txt", "old": "aaa", "new": "new", "command": "ignored"}]):
            with self.subTest(proposal=proposal), self.assertRaises(RuntimeError):
                project.edits(self.root, originals, proposal)
        self.assertEqual(other.read_text(), "original\n")

    def test_rejects_invalid_programs_without_running_valid_ones(self):
        (self.root / "bin").mkdir()
        for name, content in (("a.py", "if True:"), ("a.py", "return 42"), ("b.json", "{"),
                              ("bin/omvoid-example", "#!/bin/bash\nif true; then"),
                              ("c.sh", "if true; then"), ("d.bash", "done"), ("e.txt", "a\0b")):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                project.edits(self.root, {}, [change(name, "", content)])
        marker = self.root / "marker"
        project.edits(self.root, {}, [change("test.py", "", f"open({str(marker)!r}, 'w').close()"),
                                      change("test.sh", "", f"touch '{marker}'")])
        self.assertFalse(marker.exists())

    def test_changes_after_preview_abort_before_any_files_are_written(self):
        first = self.write("a.txt")
        second = self.write("b.txt")
        originals = {p.name: project.read(self.root, p.name) for p in (first, second)}
        proposed = project.edits(self.root, originals, [change(name, "original", "new") for name in originals])
        second.write_text("someone else's edit")
        with self.assertRaises(RuntimeError):
            project.apply(self.root, originals, proposed)
        self.assertEqual(first.read_text(), "original\n")
        self.assertEqual(second.read_text(), "someone else's edit")
        self.assertEqual(set(self.root.iterdir()), {first, second})

    def test_new_target_or_symlink_substituted_after_preview(self):
        proposed = project.edits(self.root, {}, [change("created.txt", "", "new")])
        target = self.write("created.txt", "another user")
        with self.assertRaises(RuntimeError):
            project.apply(self.root, {}, proposed)
        self.assertEqual(target.read_text(), "another user")
        outside = self.write("../outside.txt", "another user")
        originals = {target.name: "another user"}
        target.unlink()
        target.symlink_to(outside)
        with self.assertRaises(RuntimeError):
            project.apply(self.root, originals, proposed)
        self.assertTrue(target.is_symlink())
        self.assertEqual(outside.read_text(), "another user")


if __name__ == "__main__":
    unittest.main()
