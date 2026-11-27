import json

from freeshape import plugins
from freeshape_bridge import plugin_features


def test_catalog_ignores_nonserializable_defaults_and_options(monkeypatch):
    unsupported = object()
    spec = plugins.FeatureSpec(
        "plugin:test", "Test", lambda ctx: None, [
            plugins.Api.choice("mode", "Mode", ["standard", (unsupported, "Internal")], default=unsupported),
            plugins.Api.select("part", "Part", kinds={"part", "region"}),
            plugins.Api.note("This is a UI note."),
        ], "fixture",
    )
    monkeypatch.setattr(plugins, "FEATURES", {spec.ftype: spec})
    [feature] = json.loads(json.dumps(plugin_features.catalog(), allow_nan=False))["features"]
    by_key = {field["key"]: field for field in feature["fields"]}
    assert set(by_key) == {"mode", "part"}
    assert by_key["mode"]["choices"] == ["standard"]
    assert "default" not in by_key["mode"]
    assert by_key["part"]["selection_kinds"] == ["part", "region"]
