"""Tests for orphan classification, the ``done`` sweep, mis-key reporting, and
the cold-cache ``refresh``.

Every case runs the real CLI against a real temporary Git repository: the
behaviour under test is how the tracker reads Git (the index, ``HEAD``, the
default branch's tree, symlinks and gitlinks), so faking Git would test the
fakes. The default branch is simulated by pointing
``refs/remotes/origin/HEAD`` at a local ``refs/remotes/origin/main``.
"""


import support

import contextlib
import io
import json
import os
import unittest

from audit_tracker import cli, db, records

CONFIG_TOML = """
[audit_types.code-quality]
targets = [
  { kind = "file", include = ["**/*.py", "*.py"] },
  { kind = "directory", include = ["**"] },
]
"""

AUDITED = {
    "last_audited_at": "2026-01-01T00:00:00+00:00",
    "last_audit_commit": "0" * 40,
}


class OrphanTestBase(support.RepoTestCase):
    def setUp(self) -> None:
        super().setUp()
        support.run_git(self.repo, "config", "user.email", "test@example.invalid")
        support.run_git(self.repo, "config", "user.name", "Test")
        self.config = support.write_file(self.tmp / "audits.toml", CONFIG_TOML)
        self.db_path = self.tmp / "audits.db"

    # Git ---------------------------------------------------------------

    def commit(self, message: str = "c") -> str:
        support.run_git(self.repo, "add", "-A", "--", ".", ":!docs/work/audits")
        support.run_git(self.repo, "commit", "-q", "--allow-empty", "-m", message)
        return self.rev("HEAD")

    def rev(self, revision: str) -> str:
        import subprocess

        return subprocess.run(
            ["git", "rev-parse", revision], cwd=self.repo, check=True,
            capture_output=True, text=True,
        ).stdout.strip()

    def publish(self, sha: str | None = None, remote: str = "origin") -> None:
        """Make ``sha`` (default ``HEAD``) the remote's default branch."""
        sha = sha or self.rev("HEAD")
        support.run_git(self.repo, "update-ref", f"refs/remotes/{remote}/main", sha)
        support.run_git(
            self.repo, "symbolic-ref", f"refs/remotes/{remote}/HEAD",
            f"refs/remotes/{remote}/main",
        )

    # Records -----------------------------------------------------------

    def seed_records(self, keys: dict[str, dict[str, str]]) -> None:
        path = self.records_dir / "code-quality.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"audits": keys}, indent=2, sort_keys=True) + "\n")

    def record_keys(self) -> set[str]:
        data = json.loads((self.records_dir / "code-quality.json").read_text())
        return set(data["audits"])

    # CLI ---------------------------------------------------------------

    def run_cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--db", str(self.db_path), "--config", str(self.config), *args])
        return code, out.getvalue(), err.getvalue()

    def done(self, path: str = "keep.py") -> tuple[int, str]:
        code, _out, err = self.run_cli("done", path, "code-quality")
        return code, err

    def loaded(self) -> dict[str, str]:
        conn = db.connect(self.db_path)
        try:
            return {
                row["path"]: row["last_audited_at"]
                for row in conn.execute(
                    "SELECT path, last_audited_at FROM audits WHERE audit_type = 'code-quality'"
                )
            }
        finally:
            conn.close()


class SweepTest(OrphanTestBase):
    """``done`` sweeps a record only when both trees have lost its path."""

    def setUp(self) -> None:
        super().setUp()
        support.write_file(self.repo / "keep.py")
        support.write_file(self.repo / "gone.py")
        support.write_file(self.repo / "olddir/inner.py")
        self.commit("initial")
        support.run_git(self.repo, "rm", "-q", "gone.py", "olddir/inner.py")
        self.commit("delete")

    def test_removes_records_absent_from_checkout_and_default_branch(self) -> None:
        self.publish()
        self.seed_records({"gone.py": AUDITED, "olddir": AUDITED, "keep.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"keep.py"})
        self.assertIn("swept orphan record 'gone.py'", err)
        self.assertIn("swept orphan record 'olddir'", err)
        self.assertIn("refs/remotes/origin/main", err)

    def test_sweep_leaves_the_rest_of_the_file_byte_identical(self) -> None:
        self.publish()
        support.write_file(self.repo / "other.py")
        self.commit("other")
        self.publish()
        self.seed_records(
            {"gone.py": AUDITED, "keep.py": AUDITED, "other.py": {**AUDITED, "notes": "n"}}
        )
        before = json.loads((self.records_dir / "code-quality.json").read_text())

        self.done()

        after = json.loads((self.records_dir / "code-quality.json").read_text())
        self.assertEqual(after["audits"]["other.py"], before["audits"]["other.py"])
        self.assertEqual(set(after["audits"]), {"keep.py", "other.py"})

    def test_keeps_a_record_the_default_branch_still_tracks(self) -> None:
        # The default branch is the commit before the deletion.
        self.publish(self.rev("HEAD~1"))
        self.seed_records({"gone.py": AUDITED, "olddir": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"gone.py", "olddir", "keep.py"})
        self.assertNotIn("swept", err)
        self.assertIn("still tracks", err)

    def test_sweeps_nothing_without_a_default_branch(self) -> None:
        self.seed_records({"gone.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"gone.py", "keep.py"})
        self.assertIn("no unique default branch", err)

    def test_sweeps_nothing_when_remotes_disagree(self) -> None:
        self.publish(remote="origin")
        support.run_git(self.repo, "update-ref", "refs/remotes/fork/trunk", self.rev("HEAD"))
        support.run_git(
            self.repo, "symbolic-ref", "refs/remotes/fork/HEAD", "refs/remotes/fork/trunk"
        )
        self.seed_records({"gone.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertIn("gone.py", self.record_keys())
        self.assertIn("no unique default branch", err)

    def test_an_unrelated_ref_with_a_non_utf8_name_does_not_block_the_sweep(self) -> None:
        self.publish()
        import subprocess

        subprocess.run(
            ["git", "update-ref", b"refs/remotes/fork/feat-\xff", self.rev("HEAD")],
            cwd=self.repo, check=True, capture_output=True,
        )
        self.seed_records({"gone.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"keep.py"})
        self.assertIn("swept orphan record 'gone.py'", err)

    def test_sweeps_nothing_when_the_default_ref_is_dangling(self) -> None:
        support.run_git(
            self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"
        )
        self.seed_records({"gone.py": AUDITED})

        self.done()

        self.assertIn("gone.py", self.record_keys())

    def test_unreadable_default_branch_still_records_the_audit(self) -> None:
        # The default branch tracks a name that is not UTF-8.
        import subprocess

        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"], cwd=self.repo, input=b"x\n",
            check=True, capture_output=True,
        ).stdout.decode().strip()
        support.run_git(self.repo, "read-tree", "HEAD")
        subprocess.run(
            ["git", "update-index", "--add", "--cacheinfo", f"100644,{blob},bad"],
            cwd=self.repo, check=True, capture_output=True,
        )
        tree_listing = subprocess.run(
            ["git", "ls-tree", "-z", "HEAD"], cwd=self.repo, check=True, capture_output=True
        ).stdout
        entry = b"100644 blob " + blob.encode() + b"\tbad\xff.txt\0"
        tree = subprocess.run(
            ["git", "mktree", "-z"], cwd=self.repo, input=tree_listing + entry,
            check=True, capture_output=True,
        ).stdout.decode().strip()
        support.run_git(self.repo, "read-tree", "HEAD")
        published = subprocess.run(
            ["git", "commit-tree", tree, "-p", "HEAD", "-m", "bad name"], cwd=self.repo,
            check=True, capture_output=True,
        ).stdout.decode().strip()
        self.publish(published)
        self.seed_records({"gone.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"gone.py", "keep.py"})
        self.assertIn("no unique default branch", err)

    def test_keeps_a_record_for_a_symlink_staged_but_not_committed(self) -> None:
        # Only the index has it: not HEAD, not the default branch, not `paths`.
        self.publish()
        os.symlink("keep.py", self.repo / "newlink.py")
        support.run_git(self.repo, "add", "newlink.py")
        self.seed_records({"newlink.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertIn("newlink.py", self.record_keys())
        self.assertNotIn("swept", err)

    def test_keeps_a_near_miss_of_a_path_only_the_default_branch_has(self) -> None:
        # gone.py is deleted in the checkout but still on the default branch.
        self.publish(self.rev("HEAD~1"))
        keys = {"GONE.py", "./gone.py", "olddir/"}
        self.seed_records({key: AUDITED for key in keys})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), keys | {"keep.py"})
        self.assertNotIn("swept", err)
        self.assertIn("still tracks", err)

    def test_keeps_a_record_whose_deletion_is_staged_but_not_committed(self) -> None:
        # The default branch never had it; HEAD has it; the index has lost it.
        self.publish()
        support.write_file(self.repo / "staged.py")
        self.commit("add staged.py")
        support.run_git(self.repo, "rm", "-q", "staged.py")
        self.seed_records({"staged.py": AUDITED})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertIn("staged.py", self.record_keys())
        self.assertNotIn("swept", err)


class StillTrackedTest(OrphanTestBase):
    """Paths Git tracks but refresh leaves out of ``paths`` are never swept."""

    def setUp(self) -> None:
        super().setUp()
        support.write_file(self.repo / "keep.py")
        support.write_file(self.repo / "target.py")
        os.symlink("target.py", self.repo / "link.py")
        # A gitlink entry: a submodule root as the superproject's index sees it.
        commit = self.commit("initial")
        support.run_git(
            self.repo, "update-index", "--add", "--cacheinfo", f"160000,{commit},vendored"
        )
        # Committed directly: `add -A` would stage the gitlink's deletion,
        # since nothing is checked out at vendored/.
        support.run_git(self.repo, "commit", "-q", "-m", "gitlink")
        self.publish()

    def test_keeps_symlink_and_submodule_records(self) -> None:
        self.seed_records(
            {"link.py": AUDITED, "vendored": AUDITED, "vendored/inside.py": AUDITED}
        )

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(
            self.record_keys(), {"link.py", "vendored", "vendored/inside.py", "keep.py"}
        )
        self.assertNotIn("swept", err)

    def test_keeps_near_misses_of_paths_the_tracker_does_not_audit(self) -> None:
        # Case and ./ variants of a gitlink, a path under it, and a symlink.
        keys = {"VENDORED/inside.py", "Vendored", "./link.py", "LINK.py", "link.py/"}
        self.seed_records({key: AUDITED for key in keys})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), keys | {"keep.py"})
        self.assertNotIn("swept", err)

    def test_symlink_named_like_an_audited_file_is_not_a_miskey(self) -> None:
        # Link.py is an ordinary file; link.py is the tracked symlink.
        support.write_file(self.repo / "Link.py")
        support.run_git(self.repo, "add", "Link.py")
        support.run_git(self.repo, "commit", "-q", "-m", "case twin")
        self.publish()
        for key in ("link.py", "./link.py", "link.py/"):
            with self.subTest(key):
                self.seed_records({key: AUDITED})

                code, _out, err = self.run_cli("status", "code-quality")

                self.assertEqual(code, 0, err)
                self.assertNotIn("mis-keyed", err)
                self.assertIn("git still tracks", err)
                self.assertEqual(self.loaded(), {})

    def test_loader_does_not_call_them_orphans(self) -> None:
        self.seed_records({"link.py": AUDITED, "vendored/inside.py": AUDITED})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertNotIn("orphan", err)
        self.assertIn("git still tracks", err)
        self.assertIn("link.py", err)


class MisKeyTest(OrphanTestBase):
    """A near-miss key is a mis-key: reported, counted, never swept."""

    SPELLINGS = {
        "trailing slash": ("pkg/", "pkg"),
        "leading ./": ("./pkg/mod.py", "pkg/mod.py"),
        "letter case": ("PKG/Mod.py", "pkg/mod.py"),
        "doubled slash after ./": (".//pkg/mod.py/", "pkg/mod.py"),
    }

    def setUp(self) -> None:
        super().setUp()
        support.write_file(self.repo / "keep.py")
        support.write_file(self.repo / "pkg/mod.py")
        self.commit("initial")
        self.publish()

    def test_each_spelling_is_reported_and_counted_under_the_correct_path(self) -> None:
        for name, (key, correct) in self.SPELLINGS.items():
            with self.subTest(name):
                self.seed_records({key: AUDITED})

                code, _out, err = self.run_cli("status", "code-quality")

                self.assertEqual(code, 0, err)
                # Treated as an ordinary orphan, it would say "orphan".
                self.assertNotIn("orphan", err)
                self.assertIn("mis-keyed record", err)
                self.assertIn(repr(key), err)
                self.assertIn(repr(correct), err)
                self.assertEqual(self.loaded(), {correct: AUDITED["last_audited_at"]})

    def test_each_spelling_survives_done(self) -> None:
        for name, (key, _correct) in self.SPELLINGS.items():
            with self.subTest(name):
                self.seed_records({key: AUDITED})

                code, err = self.done()

                self.assertEqual(code, 0, err)
                self.assertIn(key, self.record_keys())
                self.assertNotIn("swept", err)

    def test_correctly_spelled_record_wins_even_when_older(self) -> None:
        newer = {**AUDITED, "last_audited_at": "2026-06-01T00:00:00+00:00"}
        self.seed_records({"pkg/": newer, "pkg": AUDITED})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertIn("already has a record", err)
        self.assertEqual(self.loaded(), {"pkg": AUDITED["last_audited_at"]})

    def test_root_spelled_with_a_slash_is_a_miskey_of_the_root(self) -> None:
        self.config.write_text(
            CONFIG_TOML.replace('include = ["**"]', 'include = [".", "**"]')
        )
        self.seed_records({"./": AUDITED})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertNotIn("orphan", err)
        self.assertIn("mis-keyed record", err)
        self.assertEqual(self.loaded(), {".": AUDITED["last_audited_at"]})
        self.done()
        self.assertIn("./", self.record_keys())

    def test_two_spellings_of_one_path_count_the_latest_review(self) -> None:
        newer = {**AUDITED, "last_audited_at": "2026-06-01T00:00:00+00:00"}
        self.seed_records({"./pkg": AUDITED, "pkg/": newer})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertIn("'./pkg' and 'pkg/'", err)
        self.assertNotIn("already has a record", err)
        self.assertEqual(self.loaded(), {"pkg": newer["last_audited_at"]})

    def test_correctly_spelled_record_wins_when_both_exist(self) -> None:
        newer = {**AUDITED, "last_audited_at": "2026-06-01T00:00:00+00:00"}
        self.seed_records({"pkg/": AUDITED, "pkg": newer})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertIn("mis-keyed record", err)
        self.assertIn("'pkg/'", err)
        self.assertEqual(self.loaded(), {"pkg": newer["last_audited_at"]})

    def test_unicode_letter_case_variants_are_miskeys(self) -> None:
        # Real case pairs that a round-trip test on each character misses.
        pairs = {
            "\u039b\u038c\u0393\u039f\u03a3.py": "\u03bb\u03cc\u03b3\u03bf\u03c2.py",
            "GRO\u1e9e.py": "gro\u00df.py",
            "\u01c5emal.py": "\u01c6emal.py",
            "\u1fbcx.py": "\u1fb3x.py",
            # Variant lower cases: long s, dotless i, micro sign, theta symbol.
            "CLA\u017fS.py": "class.py",
            "f\u0131le.py": "FILE.py",
            "\u00b5s.py": "\u039cS.py",
            "\u03d1eta.py": "\u0398ETA.py",
        }
        for new in pairs.values():
            support.write_file(self.repo / new)
        self.commit("unicode")
        self.publish()
        self.seed_records({old: AUDITED for old in pairs})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertNotIn("orphan", err)
        self.assertEqual(set(self.loaded()), set(pairs.values()))
        code, err = self.done()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), set(pairs) | {"keep.py"})

    def test_names_that_differ_by_more_than_letter_case_are_not_miskeys(self) -> None:
        # Unicode case folding would equate these; they are different names.
        pairs = {
            "strasse.py": "Straße.py",
            "\u212aelvin.py": "kelvin.py",
            "\ufb01x.py": "fix.py",
            "\u03f4.py": "\u0398.py",
        }
        for old, new in pairs.items():
            support.write_file(self.repo / new)
        self.commit("look-alikes")
        self.publish()
        self.seed_records({old: AUDITED for old in pairs})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertNotIn("mis-keyed", err)
        self.assertEqual(self.loaded(), {})
        code, err = self.done()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), {"keep.py"})

    def test_ambiguous_case_match_is_reported_and_not_counted(self) -> None:
        support.write_file(self.repo / "Pkg/mod.py")
        self.commit("case twin")
        self.publish()
        self.seed_records({"PKG/mod.py": AUDITED})

        code, _out, err = self.run_cli("status", "code-quality")

        self.assertEqual(code, 0, err)
        self.assertIn("mis-keyed record", err)
        self.assertNotIn("orphan", err)
        self.assertEqual(self.loaded(), {})
        self.done()
        self.assertIn("PKG/mod.py", self.record_keys())


SUBJECT_CONFIG = """
[repositories.library]
path = "library"

[audit_types.code-quality]
targets = [
  { kind = "file", include = ["*.py"] },
  { repository = "library", kind = "file", include = ["**/*.py", "*.py"] },
]
"""


class SubjectRepositoryTest(OrphanTestBase):
    """A declared subject is classified and swept in its own repository, and
    the control repository never sweeps a record under the subject's root."""

    def setUp(self) -> None:
        super().setUp()
        self.config.write_text(SUBJECT_CONFIG)
        # A plain nested clone the control repository ignores: only the
        # declared subject root, not a gitlink, keeps its paths "tracked".
        support.write_file(self.repo / ".gitignore", "library/\n")
        support.write_file(self.repo / "keep.py")
        self.commit("control")
        self.publish()
        self.library = self.repo / "library"
        self.library.mkdir()
        support.run_git(self.library, "init", "-q", ".")
        support.run_git(self.library, "config", "user.email", "test@example.invalid")
        support.run_git(self.library, "config", "user.name", "Test")
        support.write_file(self.library / "tool.py")
        support.write_file(self.library / "gone.py")
        support.write_file(self.library / "target.py")
        os.symlink("target.py", self.library / "link.py")
        support.run_git(self.library, "add", "-A")
        support.run_git(self.library, "commit", "-q", "-m", "subject")
        support.run_git(self.library, "rm", "-q", "gone.py")
        support.run_git(self.library, "commit", "-q", "-m", "delete")
        support.run_git(self.library, "update-ref", "refs/remotes/origin/main", "HEAD")
        support.run_git(
            self.library, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"
        )

    def subject_records(self) -> set[str]:
        path = self.records_dir / "library" / "code-quality.json"
        return set(json.loads(path.read_text())["audits"])

    def test_subject_sweep_reads_the_subject_repository(self) -> None:
        path = self.records_dir / "library" / "code-quality.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"audits": {
            "gone.py": AUDITED, "link.py": AUDITED, "LINK.py": AUDITED,
        }}))

        code, _out, err = self.run_cli("done", "tool.py", "code-quality", "--repository", "library")

        self.assertEqual(code, 0, err)
        self.assertEqual(self.subject_records(), {"tool.py", "link.py", "LINK.py"})
        self.assertIn("swept orphan record 'gone.py'", err)

    def test_control_keeps_records_under_the_subject_root(self) -> None:
        keys = {"library/tool.py", "Library/gone.py", "library"}
        self.seed_records({key: AUDITED for key in keys})

        code, err = self.done()

        self.assertEqual(code, 0, err)
        self.assertEqual(self.record_keys(), keys | {"keep.py"})
        self.assertNotIn("swept", err)


class LetterFoldTest(unittest.TestCase):
    """``letter_fold`` joins exactly the letter-case relations, over every
    code point: a missed pair would sweep a mis-key, a spurious one would
    credit a record to a different name."""

    def test_folds_every_case_relation_and_nothing_else(self) -> None:
        from audit_tracker.orphans import _is_sign, letter_fold

        chars = [chr(i) for i in range(0x110000) if not 0xD800 <= i <= 0xDFFF]

        def relations(char: str) -> set[str]:
            return {
                other
                for other in (char.upper(), char.lower(), char.title())
                if len(other) == 1 and other != char
            }

        missed = [
            (char, other)
            for char in chars
            if not _is_sign(char)
            for other in relations(char)
            if not _is_sign(other) and letter_fold(char) != letter_fold(other)
        ]
        self.assertEqual(missed, [])

        groups: dict[str, list[str]] = {}
        for char in chars:
            groups.setdefault(letter_fold(char), []).append(char)
        for members in (group for group in groups.values() if len(group) > 1):
            reached = {members[0]}
            frontier = [members[0]]
            while frontier:
                current = frontier.pop()
                for other in members:
                    if other not in reached and (
                        other in relations(current) or current in relations(other)
                    ):
                        reached.add(other)
                        frontier.append(other)
            self.assertEqual(sorted(reached), sorted(members), [hex(ord(m)) for m in members])

        # Superset, not equality: a later Unicode version may add a sign.
        self.assertLessEqual(
            {"0x3f4", "0x2126", "0x212a", "0x212b"},
            {hex(ord(char)) for char in chars if _is_sign(char)},
        )


class ColdCacheRefreshTest(OrphanTestBase):
    """An explicit ``refresh`` on a cold cache reports only real orphans."""

    def test_first_refresh_reports_what_a_second_reports(self) -> None:
        support.write_file(self.repo / "keep.py")
        support.write_file(self.repo / "pkg/mod.py")
        self.commit("initial")
        self.seed_records({"keep.py": AUDITED, "pkg": AUDITED, "gone.py": AUDITED})
        self.assertFalse(self.db_path.exists())

        first_code, _out, first = self.run_cli("refresh")
        second_code, _out, second = self.run_cli("refresh")

        self.assertEqual((first_code, second_code), (0, 0), first + second)
        orphan_lines = [line for line in first.splitlines() if "orphan" in line]
        self.assertEqual(len(orphan_lines), 1, first)
        self.assertIn("gone.py", orphan_lines[0])
        self.assertNotIn("keep.py", orphan_lines[0])
        self.assertEqual(
            orphan_lines, [line for line in second.splitlines() if "orphan" in line]
        )
        self.assertEqual(set(self.loaded()), {"keep.py", "pkg"})


if __name__ == "__main__":
    unittest.main()
