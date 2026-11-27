import pytest

from freeshape.document import Document
from lib_gab import ToolError
from freeshape_bridge import versions


def test_restore_of_broken_version_leaves_model_and_history_intact():
    doc = Document()
    bad = doc.make_feature("extrude")
    doc.add_feature(bad)
    assert bad["id"] in doc.errors
    checkpoint = versions.create(doc, "Broken model", "")
    doc.undo()
    assert not doc.features and not doc.errors and not doc.can_undo()

    with pytest.raises(ToolError, match="could not rebuild"):
        versions.restore(doc, checkpoint["id"])

    assert not doc.features and not doc.errors and not doc.can_undo()
    assert versions.list_versions(doc)["versions"] == [checkpoint]


def test_restore_cannot_drop_a_configuration_used_by_an_open_link():
    doc = Document()
    checkpoint = versions.create(doc, "Before configurations", "")
    doc.set_configs([{"name": "Long"}])
    with pytest.raises(ToolError, match="still use: Long"):
        versions.restore(doc, checkpoint["id"], pinned_configurations=["Long"])
    assert doc.config_names() == ["Long"]
    assert versions.list_versions(doc)["versions"] == [checkpoint]
