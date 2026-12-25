"""A frozen copy of the show and every file it references, so that an edit during a run cannot change the run."""
import json
import os
import re
import shutil
from pathlib import Path

import magicproj as m

m.MAGIC_PREFS = ""                  # Magic's preferences file holds a secret: the library must not read it


def freeze(repo, dest):
    """Copy to `dest` -> its vj-show folder. A file of the repository keeps its place under dest; another file goes
    to dest/external/<its path>. References to them in out/Show.magic and looks.json point at the copies.
    dest/missing.json lists referenced files that do not exist."""
    repo, dest = Path(repo).resolve(), Path(dest).resolve()
    show, copy = repo / "vj-show", dest / "vj-show"
    skip = shutil.ignore_patterns("out", "data", "__pycache__", ".pytest_cache", ".work")
    for folder in ("vj-show", "mmv-core/scripts", "mmv-shaders-isf-glsl/scripts"):   # the code that runs
        shutil.copytree(repo / folder, dest / folder, ignore=skip)
    missing = []

    def take(source, target):
        if target.exists():
            return
        if source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        else:
            missing.append(str(source))

    def moved(path):
        """The copy of a referenced file, and its .vs companion."""
        source = Path(os.path.normpath(path))
        target = dest / (source.relative_to(repo) if source.is_relative_to(repo) else
                         Path("external") / source.relative_to("/"))
        take(source, target)
        if source.with_suffix(".vs").exists():
            take(source.with_suffix(".vs"), target.with_suffix(".vs"))
        return target

    take(repo / "docs" / "vj-show" / "index.html", dest / "docs" / "vj-show" / "index.html")
    looks = copy / "looks.json"
    text = looks.read_text()
    for slot in set(re.findall(r'"([^"]+\.fs)"', text)):
        target = moved(show / slot)
        if os.path.isabs(slot):
            text = text.replace(json.dumps(slot), json.dumps(str(target)))
    looks.write_text(text)

    (copy / "out").mkdir()
    if (show / "out" / "Show.magic").exists():
        root = m.read(str(show / "out" / "Show.magic"))
        for node in root.iter("Node"):
            if node.get("isfFilename"):
                node.set("isfFilename", str(moved(node.get("isfFilename"))))
        for value in root.iter("InputValue"):           # a generated file of the show is no part of the build
            if value.get("value", "").startswith(str(show / "out")):
                value.set("value", "")
        m.write(str(copy / "out" / "Show.magic"), root)
    else:
        missing.append(str(show / "out" / "Show.magic"))

    (copy / "data").mkdir()
    for name in ("models", "lyrics.db", "lyrics.db-wal", "lyrics.db-shm"):     # large and only read
        if (show / "data" / name).exists():
            (copy / "data" / name).symlink_to(show / "data" / name)
    for name in ("song-words", "midimix.json"):
        source = show / "data" / name
        if source.is_dir():
            shutil.copytree(source, copy / "data" / name)
        elif source.exists():
            shutil.copy(source, copy / "data" / name)
    (dest / "missing.json").write_text(json.dumps(sorted(set(missing))))
    return copy
