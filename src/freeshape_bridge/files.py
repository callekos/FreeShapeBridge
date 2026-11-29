"""File operations limited to the directory configured for this FreeShape session."""

from functools import cache
from hashlib import sha256
from inspect import signature
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from freeshape import kernel as K
from lib_gab import ToolError


def _directory():
    configured = os.environ.get("FREESHAPE_BRIDGE_DIRECTORY")
    if not configured or not Path(configured).is_absolute():
        raise ToolError("Set FREESHAPE_BRIDGE_DIRECTORY to an absolute directory path.")
    path = Path(configured).resolve()
    if not path.is_dir():
        raise ToolError("The configured bridge directory does not exist.")
    return path


def workspace_file(filename, suffixes):
    if (not isinstance(filename, str) or not filename or filename in {".", ".."}
            or any(char in filename for char in "/\\:\0")
            or Path(filename).suffix.lower() not in suffixes):
        raise ToolError("Provide a filename in the bridge directory with a supported extension.")
    target = _directory() / filename
    if target.is_symlink():
        raise ToolError("Choose a file that is not a symbolic link.")
    return target



def supports_guarded_open(host):
    # Host API v2 shipped on master before the allow keyword was added.
    return host is not None and "allow" in signature(host.open).parameters


def workspace_guard(root):
    def allow(path):
        candidate = Path(path)
        try:
            return (candidate.resolve(strict=True).parent == root
                    and not candidate.is_symlink() and candidate.is_file()
                    and candidate.suffix.lower() in {".fshape", ".fcad", ".fasm", ".fdwg"})
        except (OSError, RuntimeError):
            return False

    return allow

def studio_link_lookup(owner):
    """Make a lazy UID lookup for one assembly or drawing open."""

    @cache
    def files_by_uid():
        matches = {}
        for candidate in owner.parent.iterdir():
            if candidate.suffix.lower() != ".fshape" or candidate.is_symlink() or not candidate.is_file():
                continue
            try:
                with candidate.open("rb") as stream:
                    data = json.load(stream)
            except (OSError, ValueError, RecursionError):
                continue
            if isinstance(data, dict) and data.get("format") == "freeshape":
                uid = data.get("uid")
                if isinstance(uid, str) and uid:
                    matches.setdefault(uid, []).append(candidate)
        return matches

    def find(uid):
        if not isinstance(uid, str) or not uid:
            raise ToolError("The linked Part Studio has no file path or ID.")
        matches = files_by_uid().get(uid, [])
        if len(matches) > 1:
            names = ", ".join(sorted(path.name for path in matches))
            raise ToolError(f"Several Part Studio files have the link's ID: {names}.")
        if not matches:
            raise ToolError("No Part Studio file in the bridge directory has the link's ID.")
        return matches[0]

    return find


def linked_path(source, owner, suffix, *, studio_lookup=None):
    relpath, path = source.get("relpath"), source.get("path")
    raw = relpath or path
    if relpath is None and path is None and studio_lookup is not None and suffix == ".fshape":
        return studio_lookup(source.get("uid"))
    if not isinstance(raw, str) or not raw:
        raise ToolError("The linked model needs a path in the bridge directory.")
    linked = Path(raw)
    if not linked.is_absolute():
        linked = owner.parent / linked
    if linked.parent.resolve() != owner.parent:
        raise ToolError("A linked model is outside the bridge directory.")
    return workspace_file(linked.name, {suffix})


def _document_file(doc):
    if not doc.path:
        raise ToolError("Save this document in FreeShape before saving it through the bridge.")
    path = Path(doc.path)
    suffix = {"studio": ".fshape", "assembly": ".fasm", "drawing": ".fdwg"}[doc.kind]
    target = workspace_file(path.name, {suffix})
    if path.parent.resolve() != target.parent or not target.is_file():
        raise ToolError("The active document must be an existing file in the bridge directory.")
    return target


def backing_file(doc):
    target = _document_file(doc)
    revision = sha256()
    try:
        with target.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                revision.update(block)
    except OSError as error:
        raise ToolError(f"Could not read the backing file: {error.strerror}") from None
    return {"filename": target.name, "disk_revision": revision.hexdigest()}


def save(doc, filename, disk_revision):
    target = _document_file(doc)
    temporary = target.with_name(target.name + ".tmp")
    if os.path.lexists(temporary):
        raise ToolError("The document's temporary save path is already in use.")
    if backing_file(doc) != {"filename": filename, "disk_revision": disk_revision}:
        raise ToolError("The backing file changed. Check the file before trying to save again.")
    try:
        doc.save()
    except OSError as error:
        raise ToolError(f"FreeShape could not save the document: {error.strerror}") from None
    doc.notify()
    return {"filename": target.name}



def save_new(doc, target):
    if doc.path:
        raise ToolError("The document already has a backing file.")

    def write(temporary):
        doc.path = str(target)
        try:
            payload = doc.to_json()
        finally:
            doc.path = None
        temporary.write_text(payload, encoding="utf-8")

    publish_new(target, write)
    doc.path = str(target)
    doc.dirty = False
    doc.notify()
    return backing_file(doc)

def export_part(doc, part_id, filename):
    path = workspace_file(filename, {".step", ".stp", ".stl"})
    part = doc.state.parts.get(part_id) if isinstance(part_id, str) else None
    if part is None:
        raise ToolError("Select an existing part.")
    exporter = K.export_stl if path.suffix.lower() == ".stl" else K.export_step
    publish_new(path, lambda temporary: exporter([part.shape], temporary))
    return {"filename": path.name, "part_id": part.id}


def publish_new(path, write):
    try:
        with TemporaryDirectory(dir=path.parent) as staging:
            temporary = Path(staging) / path.name
            write(temporary)
            with temporary.open("rb+") as stream:
                os.fsync(stream.fileno())
            os.link(temporary, path)
    except FileExistsError:
        raise ToolError("A file with that name already exists.") from None
    except (OSError, K.KernelError) as error:
        raise ToolError(f"FreeShape could not export the file: {error}") from None


def read_step(filename):
    path = workspace_file(filename, {".step", ".stp"})
    if not path.is_file():
        raise ToolError("The STEP file does not exist in the bridge directory.")
    try:
        items = K.import_step_with_colors(path)
        if not items:
            raise ToolError("The STEP file did not contain any importable shapes.")
        brep, metadata = K.pack_import(items)
    except (OSError, K.KernelError) as error:
        raise ToolError(f"FreeShape could not read the STEP file: {error}") from None
    return {"brep": brep, "meta": metadata, "filename": path.name}
