"""Named FreeShape versions and undoable restoration."""

from freeshape import history
from lib_gab import ToolError


def _describe(version):
    return {key: version[key] for key in ("id", "name", "note", "time", "auto") if key in version}


def list_versions(doc):
    return {"versions": [_describe(version) for version in doc.versions]}


def create(doc, name, note):
    if not isinstance(name, str) or not name.strip() or not isinstance(note, str):
        raise ToolError("Provide a nonempty version name and a note.")
    result = history.create(doc, name.strip(), note)
    doc.dirty = True
    doc.notify()
    return _describe(result)


def restore(doc, version_id, *, pinned_configurations=()):
    version = history.version(doc, version_id)
    if version is None:
        raise ToolError("Select an existing version ID.")
    snapshot = history.expanded(doc, version)
    available = {row["name"] for row in (snapshot.get("configs") or {}).get("rows", [])}
    dropped = set(pinned_configurations) - available
    if dropped:
        raise ToolError(f"Open linked documents still use: {', '.join(sorted(dropped))}.")
    _, errors = history.state_of(doc, snapshot)
    if errors:
        feature_id, message = next(iter(errors.items()))
        raise ToolError(f"The version could not rebuild. {feature_id}: {message}")
    current = history.current(doc)
    latest = history.expanded(doc, doc.versions[-1])
    if current != {key: latest.get(key) for key in current}:
        history.create(doc, f"Before restoring {version['name']}")
    history.restore(doc, version_id)
    return {"restored_version_id": version_id}
