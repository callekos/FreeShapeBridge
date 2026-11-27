"""Describe and invoke features registered by the running FreeShape app."""

from math import isfinite

from freeshape import features as F, kernel as K, plugins
from lib_gab import ToolError


def _fields(spec):
    return {field["key"]: field for field in spec.fields
            if field["t"] != "info" and isinstance(field["key"], str)
            and not field["key"].startswith("_") and field["key"] != "op"}


def _scalar(value):
    return value is None or type(value) in (bool, int, str) or (type(value) is float and isfinite(value))


def catalog():
    features = []
    for spec in sorted(plugins.FEATURES.values(), key=lambda item: item.ftype):
        fields = []
        for field in _fields(spec).values():
            entry = {key: field[key] for key in ("key", "label", "default", "unit", "min", "int", "multi")
                     if key in field and _scalar(field[key])}
            entry["type"] = field["t"]
            if field["t"] == "choice":
                entry["choices"] = [value for value, _ in field["options"] if _scalar(value)]
            if field["t"] == "sel":
                entry["selection_kinds"] = sorted(field["want"])
            fields.append(entry)
        features.append({"feature_type": spec.ftype, "label": spec.label, "plugin": spec.plugin,
                         "boolean_operations": ["new", "add", "remove", "intersect"] if spec.boolean else [],
                         "fields": fields})
    return {"features": features}


def parameters(doc, feature_type, overrides):
    if not isinstance(feature_type, str) or feature_type not in plugins.FEATURES:
        raise ToolError("Select a feature registered by an installed FreeShape plugin.")
    spec = plugins.FEATURES[feature_type]
    fields = _fields(spec)
    allowed = set(fields)
    if spec.boolean:
        allowed.add("op")
    if not isinstance(overrides, dict) or set(overrides) - allowed:
        raise ToolError("Use only fields declared by the plugin feature.")
    values = spec.defaults(bool(doc.state.parts))
    if spec.boolean:
        values["op"] = overrides.get("op", "new")
        if values["op"] not in ("new", "add", "remove", "intersect"):
            raise ToolError("Choose new, add, remove, or intersect.")
    for key, field in fields.items():
        value = overrides.get(key, values.get(key))
        kind = field["t"]
        if kind == "sel":
            choices = value if isinstance(value, list) else None
            if (choices is None or (choices and "part" not in field["want"])
                    or (not field["multi"] and len(choices) > 1)
                    or any(not isinstance(part_id, str) or part_id not in doc.state.parts for part_id in choices)):
                raise ToolError(f"{key}: supply current part IDs for a part selection field, or an empty list.")
            value = [["part", part_id] for part_id in choices]
        elif kind == "num":
            if type(value) not in (int, float, str):
                raise ToolError(f"{key}: supply a number or a FreeShape expression.")
        elif kind == "choice":
            if not _scalar(value) or not any(type(value) is type(option) and value == option
                                             for option, _ in field["options"]):
                raise ToolError(f"{key}: choose a declared option.")
        elif (kind == "check" and type(value) is not bool) or (kind == "text" and not isinstance(value, str)):
            raise ToolError(f"{key}: supply the declared field type.")
        values[key] = value
    try:
        evaluated = F.prepare({"type": feature_type, "params": values}, doc.state)["params"]
    except K.KernelError as error:
        raise ToolError(str(error)) from None
    for key in spec.numeric_keys():
        value = evaluated[key]
        minimum = fields[key].get("min")
        if (type(value) not in (int, float) or not _scalar(value)
                or (fields[key].get("int") and int(value) != value)
                or (minimum is not None and value < minimum)):
            raise ToolError(f"{key}: the value does not satisfy the plugin's numeric requirements.")
    return values
