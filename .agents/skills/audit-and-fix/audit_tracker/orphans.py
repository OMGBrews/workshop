"""What a record the tracker cannot place is, and when ``done`` may drop it.

A record is keyed by a path. When that path is not in the cache's ``paths``
table, the record is one of three things, and each is handled differently:

- **Mis-key** — the key names a path the tracker knows, spelled wrongly: a
  trailing ``/``, a leading ``./``, or different letter case. The record is
  counted under the path it names and reported until someone fixes the key
  by hand. It is never swept.
- **Still tracked** — Git still tracks the path, but refresh left it out of
  ``paths``: a symlink, a path a submodule owns, or a file under a declared
  subject repository's root. The record is skipped and never swept.
- **Orphan** — Git does not track the path in the current checkout. For a
  directory key, "tracked" means at least one tracked path lies under it.

The classification reads Git, not ``paths``, because ``paths`` is narrower
than "what Git tracks": treating every absence from ``paths`` as a deletion
would sweep the records of symlinks and submodule paths.

An orphan is **swept** — removed from the record file that ``done`` is
writing — only when its path is also absent from the default branch, found
through the local ``refs/remotes/<remote>/HEAD`` symbolic ref. If there is no
unique default branch nothing is swept. A rename is a deletion: the old
record goes and the new path starts as never audited.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import git_utils

GITLINK_MODE = git_utils.GITLINK_MODE


def normalize(key: str) -> str:
    """``key`` without ``./`` segments, empty segments, or trailing slashes.

    ``./pkg``, ``.//pkg/`` and ``pkg//`` all become ``pkg``. A key that names
    the repository root under another spelling (``./``, ``.//``) normalizes
    to the root's own key, ``.``.
    """
    parts = [part for part in key.split("/") if part not in ("", ".")]
    return "/".join(parts) or git_utils.ROOT


def _is_sign(char: str) -> bool:
    """A character whose lower case is a letter it is not the capital of.

    The Kelvin, Ohm and Angstrom signs and the Greek capital theta symbol
    lower to ``k``, ``ω``, ``å`` and ``θ``, but the capitals of those letters
    are other characters: they are signs, not another case of the letter.
    Titlecase digraphs (``ǅ``) and letters whose capital is several characters
    (``ß``, ``ᾳ``) round-trip by other routes and are not signs.
    """
    lower = char.lower()
    if lower == char or len(lower) != 1:
        return False
    capital = lower.upper()
    return len(capital) == 1 and capital != char and lower.title() != char


def _fold_char(char: str) -> str:
    if _is_sign(char):
        return char
    capital = char.upper()
    if len(capital) == 1:
        canonical = capital.lower()
        if len(canonical) == 1:
            return canonical
    lower = char.lower()
    return lower if len(lower) == 1 else char


def letter_fold(key: str) -> str:
    """``key`` with each character replaced by its case class's lower case.

    Narrower than :meth:`str.casefold` on purpose: it decides both which path
    a mis-keyed record is credited to and whether a record is dead, so only a
    letter-case difference may match. A character folds to the lower case of
    its capital, which joins variant lower cases to their letter (``ς``,
    ``ſ``, ``ı`` and ``µ`` to ``σ``, ``s``, ``i`` and ``μ``) and keeps real
    pairs like ``ẞ``/``ß`` and ``ǅ``/``ǆ``. Signs (see :func:`_is_sign`) and
    characters with no one-character case mapping are kept as written, so
    ``ß``/``ss``, the ``ﬁ`` ligature and ``İ`` stay distinct names.
    """
    if key.isascii():
        # No ASCII character is a sign or folds anywhere but its lower case.
        return key.lower()
    return "".join(_fold_char(char) for char in key)


@dataclass(frozen=True)
class TrackedTree:
    """The paths one Git tree (or index) tracks, as audit keys can name them.

    ``containers`` are paths whose whole subtree counts as tracked even though
    Git lists only the path itself: a gitlink (a submodule root) and, in the
    control repository, each declared subject's root.
    """

    files: frozenset[str]
    directories: frozenset[str]
    containers: tuple[str, ...]
    folded: frozenset[str] = field(default=frozenset())
    folded_containers: tuple[str, ...] = ()

    @classmethod
    def from_entries(
        cls, entries: Iterable[tuple[str, str]], containers: Iterable[str] = ()
    ) -> TrackedTree:
        files: set[str] = set()
        directories: set[str] = set()
        held = {normalize(path) for path in containers if path}
        for mode, path in entries:
            files.add(path)
            if mode == GITLINK_MODE:
                held.add(path)
            parts = path.split("/")
            for depth in range(1, len(parts)):
                directories.add("/".join(parts[:depth]))
        if files:
            directories.add(git_utils.ROOT)
        folded = frozenset(letter_fold(path) for path in files | directories)
        containers_sorted = tuple(sorted(held))
        return cls(
            frozenset(files),
            frozenset(directories),
            containers_sorted,
            folded,
            tuple(letter_fold(c) for c in containers_sorted),
        )

    def names(self, key: str) -> bool:
        """True if ``key``, exactly as spelled, is a path this tree tracks."""
        if key in self.files or key in self.directories:
            return True
        return any(key == c or key.startswith(c + "/") for c in self.containers)

    def tracks(self, key: str) -> bool:
        """True if Git tracks ``key`` under any spelling a mis-key could use.

        Deliberately generous: the answer decides whether a record may be
        deleted, so a near-miss counts as tracked.
        """
        for candidate in {key, normalize(key)}:
            if self.names(candidate):
                return True
            folded = letter_fold(candidate)
            if folded in self.folded:
                return True
            if any(folded == c or folded.startswith(c + "/") for c in self.folded_containers):
                return True
        return False


def checkout_tree(root: Path | None, containers: Collection[str] = ()) -> TrackedTree:
    """What the current checkout tracks: the index and ``HEAD`` together.

    Both, so that a path staged for deletion but still committed, or staged
    but not yet committed, counts as tracked. An unborn ``HEAD`` contributes
    nothing.
    """
    entries = list(git_utils.index_entries(root))
    base = Path(root) if root is not None else git_utils.repo_root()
    if git_utils.resolve_commit(base, "HEAD") is not None:
        entries.extend(git_utils.tree_entries("HEAD", root))
    return TrackedTree.from_entries(entries, containers)


def correct_spellings(key: str, known: Collection[str], folded: Mapping[str, list[str]]) -> list[str]:
    """Known paths that ``key`` is a mis-spelling of; empty when it is none."""
    norm = normalize(key)
    if norm != key and norm in known:
        return [norm]
    return sorted(path for path in folded.get(letter_fold(norm), []) if path != key)


def fold_index(known: Iterable[str]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for path in known:
        index.setdefault(letter_fold(path), []).append(path)
    return index


@dataclass(frozen=True)
class Classification:
    """The records in one file whose key is not a path the tracker knows."""

    miskeys: dict[str, list[str]]
    """Mis-keyed record → the known path(s) its key names."""
    still_tracked: list[str]
    orphans: list[str]
    unclassified: bool = False
    """Git could not be read, so ``orphans`` holds everything left over."""


class RepositoryView:
    """One repository as one command sees it.

    ``known`` is its ``paths`` rows. The checkout tree and the letter-fold
    index of ``known`` are built on first use and at most once, so a command
    that loads several record files and then sweeps one lists Git and folds
    the paths once per repository. ``root`` ``None`` means Git cannot be
    read: everything that is neither known nor a mis-key stays unclassified.
    """

    def __init__(
        self, root: Path | None, known: Iterable[str], containers: Iterable[str] = ()
    ) -> None:
        self.root = root
        self.known = frozenset(known)
        self.containers = tuple(containers)
        self._tree: TrackedTree | None = None
        self._tree_read = False
        self._folded: dict[str, list[str]] | None = None

    def tree(self) -> TrackedTree | None:
        """The checkout's tree, or ``None`` when it cannot be read."""
        if not self._tree_read:
            self._tree_read = True
            if self.root is not None:
                try:
                    self._tree = checkout_tree(self.root, self.containers)
                except (subprocess.CalledProcessError, OSError, ValueError):
                    self._tree = None
        return self._tree

    def folded(self) -> dict[str, list[str]]:
        if self._folded is None:
            self._folded = fold_index(self.known)
        return self._folded


def classify(keys: Iterable[str], view: RepositoryView) -> Classification:
    """Classify every key in ``keys`` that ``view`` does not know.

    Git is read, and the known paths folded, only when some key is unknown,
    so a clean record file costs nothing. A near-miss of a known path is a
    mis-key unless Git tracks the key, or its normalized form, as a path the
    tracker does not audit (a symlink whose name differs from an audited
    file only by case, say): then it is that path's record, still tracked.
    When the tree cannot be read, the non-mis-keys stay unclassified in
    ``orphans``.
    """
    known = view.known
    unknown = sorted(key for key in keys if key not in known)
    if not unknown:
        return Classification({}, [], [])
    current = view.tree()
    folded = view.folded()
    miskeys: dict[str, list[str]] = {}
    still: list[str] = []
    rest: list[str] = []
    for key in unknown:
        norm = normalize(key)
        if current is not None and (
            current.names(key) or (norm not in known and current.names(norm))
        ):
            still.append(key)
            continue
        spellings = correct_spellings(key, known, folded)
        if spellings:
            miskeys[key] = spellings
        else:
            rest.append(key)
    if current is None:
        return Classification(miskeys, still, rest, unclassified=bool(rest))
    still.extend(key for key in rest if current.tracks(key))
    orphaned = [key for key in rest if not current.tracks(key)]
    return Classification(miskeys, still, orphaned)


@dataclass(frozen=True)
class SweepResult:
    """What a sweep removed, and what it kept and why."""

    removed: list[str] = field(default_factory=list)
    kept_on_default: list[str] = field(default_factory=list)
    """Orphans the default branch still tracks: swept once the deletion lands."""
    kept_undetermined: list[str] = field(default_factory=list)
    """Orphans kept because no unique default branch could be found."""
    default_ref: str | None = None


@dataclass(frozen=True)
class Sweeper:
    """Decide which records ``done`` may remove from the file it writes,
    reusing ``view``'s checkout listing when the command already built it."""

    view: RepositoryView

    @property
    def root(self) -> Path | None:
        return self.view.root

    @property
    def containers(self) -> tuple[str, ...]:
        return self.view.containers

    def __call__(self, keys: Iterable[str], keep: str) -> SweepResult:
        candidates = [key for key in keys if key != keep]
        verdict = classify(candidates, self.view)
        if verdict.unclassified or not verdict.orphans:
            return SweepResult()
        try:
            ref = git_utils.default_branch(self.root)
        except (subprocess.CalledProcessError, OSError, ValueError):
            ref = None
        if ref is None:
            return SweepResult(kept_undetermined=list(verdict.orphans))
        try:
            published = TrackedTree.from_entries(
                git_utils.tree_entries(ref, self.root), self.containers
            )
        except (subprocess.CalledProcessError, OSError, ValueError):
            # Unreadable (including a name that is not UTF-8): undetermined.
            return SweepResult(kept_undetermined=list(verdict.orphans))
        removed = [key for key in verdict.orphans if not published.tracks(key)]
        kept = [key for key in verdict.orphans if published.tracks(key)]
        return SweepResult(removed=removed, kept_on_default=kept, default_ref=ref)
