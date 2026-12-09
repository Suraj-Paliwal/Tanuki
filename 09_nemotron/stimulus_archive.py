"""Old clip sets are kept, never deleted (2026-12-09).

A session freezes the manifest of the clips it used (session.json "stimuli"), and rendering a
set again never gives byte-identical audio. So before any clip set is replaced
(voice_lab.render_study: the Voice Preview's stimuli/study, and every voice set from
tools/render_voice_sets.py), its current version is copied to

    <parent>/_archive/<set name>/<rendered_at>-<manifest digest>/

and checked file by file against the copy before the render may replace anything. An
archived version is never overwritten or deleted. The iPad's clip route and the replay look
there for a session's exact clips, by SHA-256 (clip_dirs). Archives hold study audio
and stay outside Git (.gitignore).

Why: on 2026-12-09 a re-render replaced the clips of the voice set P01-S01 had used, and the
only copy (a ".previous" folder) was deleted; the session could no longer be replayed with
its own voice (reviews/REPLAY-002).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

ARCHIVE = "_archive"


class ArchiveError(RuntimeError):
    pass


def archive_root(set_dir: Path) -> Path:
    set_dir = Path(set_dir)
    return set_dir.parent / ARCHIVE / set_dir.name


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _same_tree(a: Path, b: Path) -> bool:
    """Every file of a is in b with the same bytes."""
    for f in a.rglob("*"):
        if f.is_file():
            g = b / f.relative_to(a)
            if not g.is_file() or _digest(f) != _digest(g):
                return False
    return True


def archive_set(set_dir: Path, root: Path | None = None) -> Path | None:
    """Keep the current version of a clip set before it is replaced; None when there is no set.
    root: the archive folder to use (default: the set's own, archive_root(set_dir)); a leftover
    "<set>.previous" is archived under the live set's folder, where lookups search (R65-F01).
    Raises ArchiveError when the copy cannot be completed and checked: the caller must then not
    replace the set."""
    set_dir = Path(set_dir)
    m = set_dir / "manifest.json"
    if not set_dir.is_dir() or not any(set_dir.iterdir()):
        return None
    raw = m.read_bytes() if m.is_file() else b""
    try:
        stamp = (json.loads(raw).get("rendered_at") or "unknown") if raw else "no-manifest"
    except ValueError:
        stamp = "unreadable-manifest"
    # A digest of every file (names and bytes) makes the name unique per version: two versions with
    # the same or no date never share a folder, and the same version is archived once.
    tag = hashlib.sha256(b"".join(f.relative_to(set_dir).as_posix().encode() + b"/" + _digest(f).encode()
                                  for f in sorted(set_dir.rglob("*")) if f.is_file())).hexdigest()[:12]
    name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(stamp)) + "-" + tag
    dest = (Path(root) if root is not None else archive_root(set_dir)) / name
    if dest.exists():
        if _same_tree(set_dir, dest):
            return dest
        raise ArchiveError(f"{dest} exists but does not hold this set: not replaced; check it by hand")
    partial = dest.with_name(dest.name + ".partial")
    try:
        if partial.exists():
            shutil.rmtree(partial)
        shutil.copytree(set_dir, partial)
        if not _same_tree(set_dir, partial):
            raise ArchiveError(f"the copy of {set_dir.name} in {partial} does not match: not replaced")
        partial.rename(dest)
    except OSError as e:
        raise ArchiveError(f"{set_dir.name} could not be archived ({e}): not replaced") from None
    return dest


def archived_versions(set_dir: Path) -> list[Path]:
    """Archived versions of a set, newest name first (complete ones only)."""
    root = archive_root(set_dir)
    if not root.is_dir():
        return []
    return sorted((d for d in root.iterdir() if d.is_dir() and not d.name.endswith(".partial")), reverse=True)


def clip_dirs(current: Path | None) -> list[Path]:
    """Where a session's clips can be, in order: its set as it is now, then that set's archived
    versions. `current` is the set folder the session used (a voice set or the default clips)."""
    if current is None:
        return []
    return [Path(current), *archived_versions(Path(current))]


def find_clip(name: str, digest: str, dirs: list[Path]) -> tuple[bytes | None, bool]:
    """(bytes matching digest, or None; whether some other file of that name was found)."""
    other = False
    for d in dirs:
        try:
            body = (Path(d) / name).read_bytes()
        except OSError:
            continue
        if hashlib.sha256(body).hexdigest() == digest:
            return body, other
        other = True
    return None, other
