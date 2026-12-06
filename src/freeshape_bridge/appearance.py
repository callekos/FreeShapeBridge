"""Part appearance controls for FreeShape Part Studios."""

import re

from lib_gab import ToolError


_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")


def _rgb(value):
    if isinstance(value, str):
        match = _HEX.fullmatch(value)
        if not match:
            raise ToolError("Choose a colour as #RRGGBB or three RGB values from 0 to 1.")
        raw = match.group(1)
        return tuple(int(raw[index:index + 2], 16) / 255 for index in (0, 2, 4))
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or any(type(channel) not in (int, float) or not 0 <= channel <= 1 for channel in value)):
        raise ToolError("Choose a colour as #RRGGBB or three RGB values from 0 to 1.")
    return tuple(float(channel) for channel in value)


def _part(doc, part_id):
    part = doc.state.parts.get(part_id) if isinstance(part_id, str) else None
    if part is None:
        raise ToolError("Select a current part ID.")
    return part


def inspect(doc):
    return {"parts": [{"part_id": part.id, "name": part.name,
                        "color_rgb": list(part.color),
                        "color_hex": "#" + "".join(f"{round(channel * 255):02X}" for channel in part.color),
                        "face_color_count": len(part.face_colors or {})}
                       for part in doc.state.parts.values()]}


def set_part_color(doc, part_id, color):
    _part(doc, part_id)
    rgb = _rgb(color)
    doc.set_part_override(part_id, color=list(rgb))
    return inspect(doc)


def reset_part_color(doc, part_id):
    _part(doc, part_id)
    override = doc.part_overrides.get(part_id, {})
    if "color" not in override:
        raise ToolError("This part has no colour override to reset.")
    doc.checkpoint()
    override.pop("color")
    if not override:
        doc.part_overrides.pop(part_id, None)
    doc.rebuild()
    return inspect(doc)
