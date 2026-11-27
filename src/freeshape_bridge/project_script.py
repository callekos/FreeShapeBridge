"""Export the active FreeShape document and its open linked documents."""

from collections import Counter

from freeshape import script
from lib_gab import ToolError

from .files import publish_new, workspace_file


def export(window, document, filename):
    target = workspace_file(filename, {".py"})
    open_documents = list(window.docs.values())
    identifiers = Counter(doc.uid for doc in open_documents)
    linked = script.linked(open_documents, document)
    if any(identifiers[doc.uid] > 1 for doc in linked):
        raise ToolError("Close duplicate copies of project documents before exporting.")
    if not linked:
        raise ToolError("Open the project documents before exporting.")
    try:
        source = script.dump(linked)
        compile(source, target.name, "exec")
    except (ValueError, SyntaxError) as error:
        raise ToolError(f"FreeShape could not generate a project script: {error}") from None
    publish_new(target, lambda temporary: temporary.write_text(source, encoding="utf-8"))
    return {"filename": target.name, "document_kinds": [doc.kind for doc in linked]}
