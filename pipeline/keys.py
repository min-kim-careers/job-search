"""The owner's keys: saved in Settings (secrets.json, next to the database), or else from .env. Never return or log a key."""
import json
import os

from pipeline import db


def _path():
    return db.PATH.with_name("secrets.json")  # ignored by git, and not in the database or its backups


def _saved():
    return json.loads(_path().read_text()) if _path().exists() else {}


def is_saved(name):
    """True if it was saved in Settings."""
    return name in _saved()


def get(name):
    """"" if not set."""
    return _saved().get(name) or os.environ.get(name, "")


def save(**values):
    """Save by name; an empty value removes one. Only the folder's owner can read the file."""
    data = {k: v for k, v in (_saved() | values).items() if v}
    new = _path().with_name("secrets.json.new")  # written in full first, so a crash can't leave half a file
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f)
    if os.getuid() == 0:  # Docker runs as root: hand the file to whoever owns the folder
        folder = new.parent.stat()
        os.chown(new, folder.st_uid, folder.st_gid)
    os.replace(new, _path())
