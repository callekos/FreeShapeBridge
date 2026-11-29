"""Part Studio file, configuration, and source-link operations."""

from copy import copy, deepcopy
import json
from pathlib import Path

from freeshape import kernel as K
from freeshape.document import Document
from lib_gab import ToolError

from .files import linked_path, supports_guarded_open, workspace_file, workspace_guard


def open_file(window, filename, *, host=None):
    path = workspace_file(filename, {".fshape"})
    for doc in host.documents() if host else window.docs.values():
        if isinstance(doc, Document) and doc.path and Path(doc.path).resolve() == path:
            if host:
                host.activate(doc)
            else:
                window.tabs.setCurrentIndex(window._tab_index(doc))
            return
    try:
        if host:
            # Detect saved UID conflicts before the host changes the active tab.
            with path.open() as stream:
                data = json.load(stream)
            uid = data.get("uid")
            if uid and any(doc.uid == uid for doc in host.documents("studio")):
                raise ToolError("Close the other open copy of this Part Studio before opening this file.")
            if supports_guarded_open(host):
                host.open(path, allow=workspace_guard(path.parent))
                return
            if not any(feature.get("type") == "derived" for feature in data.get("features", [])):
                host.open(path)
                return
        doc = Document.load(str(path))
    except (OSError, ValueError, KeyError, RuntimeError, K.KernelError) as error:
        raise ToolError(f"Could not open the Part Studio: {error}") from None
    if window.studio_by_uid(doc.uid, load=False) is not None:
        raise ToolError("Close the other open copy of this Part Studio before opening this file.")
    doc.name = path.stem
    window._open_in_tab(doc)


def _check_build(doc, configuration, existing_errors):
    errors = {}
    doc.compute(doc.features, doc.active_count(), errors, config=configuration)
    for feature_id, error in errors.items():
        if error != existing_errors.get(feature_id):
            raise ToolError(f"{configuration} / {feature_id}: {error}")


def pinned_configurations(window, uid):
    for document in window.docs.values():
        sources = []
        if document.kind == "studio":
            sources = [feature["params"] for feature in document.features if feature["type"] == "derived"]
        elif document.kind == "assembly":
            sources = [instance["source"] for instance in document.instances]
        elif document.kind == "drawing" and document.source:
            sources = [document.source]
        for source in sources:
            if source.get("uid") == uid and source.get("config"):
                yield source["config"]


def set_table(window, doc, rows, active):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ToolError("Provide between 1 and 32 configuration rows.")
    names = set()
    features = {feature["id"] for feature in doc.features}
    variables = {str(feature["params"].get("name", "")).strip().lstrip("#")
                 for feature in doc.features if feature["type"] == "variable"}
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"name", "vars", "suppress"}:
            raise ToolError("Each configuration row needs a name and may include vars and suppress.")
        name = row.get("name")
        if not isinstance(name, str) or not name.strip() or name != name.strip() or name in names:
            raise ToolError("Give each configuration a unique, nonempty name.")
        names.add(name)
        overrides = row.get("vars", {})
        if (not isinstance(overrides, dict) or set(overrides) - variables
                or not all(isinstance(value, str) and value.strip() for value in overrides.values())):
            raise ToolError("Provide nonempty expressions for existing variables.")
        suppressed = row.get("suppress", [])
        if (not isinstance(suppressed, list)
                or any(not isinstance(feature_id, str) or feature_id not in features for feature_id in suppressed)):
            raise ToolError("Provide existing feature IDs to suppress.")
    order = [row["name"] for row in rows]
    if active not in order:
        raise ToolError("Select an active configuration from the supplied rows.")
    dropped = set(pinned_configurations(window, doc.uid)) - names
    if dropped:
        raise ToolError(f"Open linked documents still use: {', '.join(sorted(dropped))}.")
    active_index = order.index(active)
    rows = deepcopy(rows)
    candidate = copy(doc)
    candidate.configs = {"rows": rows, "active": active_index}
    candidate._cache = {}
    for name in order:
        _check_build(candidate, name, doc.errors)
    doc.set_configs(rows, active=active_index)
    return {}


def activate(doc, name):
    if name not in doc.config_names():
        raise ToolError("Select an existing configuration.")
    if name != doc.active_config():
        _check_build(doc, name, doc.errors)
        doc.checkpoint()
        doc.set_active_config(name)
    return {}


def _check_derivation_chain(window, destination, studio, path):
    pending = [(studio.uid, studio.features, path)]
    checked = set()
    while pending:
        uid, features, owner = pending.pop()
        if uid == destination.uid:
            raise ToolError("The link would create a circular derivation.")
        if uid in checked:
            continue
        checked.add(uid)
        for feature in features:
            if feature.get("type") != "derived":
                continue
            source = feature["params"]
            if source.get("uid") == destination.uid:
                raise ToolError("The link would create a circular derivation.")
            dependency = linked_path(source, owner, ".fshape")
            open_source = window.studio_by_uid(source.get("uid"), load=False)
            if open_source is not None:
                if not open_source.path or Path(open_source.path).resolve() != dependency:
                    raise ToolError("A derived link resolves to a different open Part Studio.")
                pending.append((open_source.uid, open_source.features, dependency))
                continue
            try:
                with dependency.open() as stream:
                    data = json.load(stream)
            except (OSError, ValueError) as error:
                raise ToolError("A Part Studio in the derived chain could not be read.") from error
            pending.append((data.get("uid"), data.get("features", []), dependency))


def derive_parameters(window, doc, filename, part_id, configuration):
    path = workspace_file(filename, {".fshape"})
    studio = window.studio_by_uid(None, str(path), load=True)
    if not path.is_file() or studio is None:
        raise ToolError("Choose an existing source Part Studio.")
    if studio is doc or studio.uid == doc.uid:
        raise ToolError("A Part Studio cannot derive from itself.")
    if window.studio_by_uid(studio.uid, str(path), load=True) is not studio:
        raise ToolError("Close the other open copy of the source Part Studio.")
    if studio.rollback is not None:
        raise ToolError("Restore the source Part Studio to the end of its feature history before deriving.")
    if configuration not in studio.config_names():
        raise ToolError("Select an existing configuration of the source Part Studio.")
    _check_derivation_chain(window, doc, studio, path)
    _check_build(studio, configuration, {})
    if not isinstance(part_id, str) or part_id not in studio.state_for(configuration).parts:
        raise ToolError("Select a part in that source configuration.")
    return {"uid": studio.uid, "path": str(path), "studio_name": studio.name,
            "parts": [part_id], "config": configuration}
