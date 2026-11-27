"""Build line profiles and edit native sketch angle dimensions."""

from math import isfinite

from freeshape import kernel as K
from freeshape.sketch import ORIGIN, Sketch
from lib_gab import ToolError

_CONSTRAINTS = {"length": ("distance", 1), "angle": ("angle", 2),
                "parallel": ("parallel", 2), "equal": ("equal", 2)}


def _number(value):
    return type(value) in (int, float) and -1e9 <= value <= 1e9 and isfinite(value)


def _indices(values, count):
    return (isinstance(values, list) and all(type(value) is int and 0 <= value < count for value in values)
            and len(set(values)) == len(values))


def _angle(value):
    return _number(value) and 0 < value < 180


def create(points, fixed, constraints):
    if (not isinstance(points, list) or not 3 <= len(points) <= 128
            or any(not isinstance(point, list) or len(point) != 2
                   or not all(_number(value) for value in point) for point in points)):
        raise ToolError("Provide 3 to 128 polygon vertices as coordinate pairs in mm.")
    if len({tuple(point) for point in points}) != len(points):
        raise ToolError("Provide distinct polygon vertices. The final edge closes the polygon.")
    if not _indices(fixed, len(points)):
        raise ToolError("Fixed vertices must be distinct indices into the polygon.")
    if not isinstance(constraints, list) or len(constraints) > 256:
        raise ToolError("Provide a list of up to 256 constraints.")

    sketch = Sketch()
    vertices = [sketch.add_point(*point) for point in points]
    edges = [sketch.add_line(vertices[i], vertices[(i + 1) % len(vertices)]) for i in range(len(vertices))]
    for index in fixed:
        sketch.add_constraint("fix", vertices[index], value=points[index])
    for constraint in constraints:
        if not isinstance(constraint, dict):
            raise ToolError("Each constraint needs a type and edge indices.")
        kind = constraint.get("type")
        if not isinstance(kind, str) or kind not in _CONSTRAINTS:
            raise ToolError("Choose length, angle, parallel, or equal.")
        native_kind, arity = _CONSTRAINTS[kind]
        indices = constraint.get("edges")
        if not _indices(indices, len(edges)) or len(indices) != arity:
            raise ToolError(f"{kind} needs {arity} distinct polygon edge indices.")
        dimensional = kind in ("length", "angle")
        fields = {"type", "edges", "value"} if dimensional else {"type", "edges"}
        if set(constraint) != fields:
            raise ToolError(f"Provide the declared fields for a {kind} constraint.")
        value = constraint.get("value")
        if kind == "angle" and not _angle(value):
            raise ToolError("Angles must be between 0 and 180 degrees.")
        if kind == "length" and not (_number(value) and value > 0):
            raise ToolError("Lengths must be positive.")
        sketch.add_constraint(native_kind, *(edges[i] for i in indices), value=value)
    solve(sketch)
    return sketch


def solve(sketch):
    if not sketch.solve():
        raise ToolError("FreeShape could not solve the sketch constraints.")


def set_angle(sketch, constraint_id, angle_degrees):
    if not _angle(angle_degrees):
        raise ToolError("Angles must be between 0 and 180 degrees.")
    constraint = next((item for item in sketch.constraints if item["id"] == constraint_id), None)
    if constraint is None or constraint["type"] != "angle":
        raise ToolError("Select an angle constraint in this sketch.")
    if "expr" in constraint:
        raise ToolError("Change the expression that drives this angle.")
    constraint["value"] = angle_degrees
    solve(sketch)


def describe(sketch, result):
    return {
        "degrees_of_freedom": sketch.status["dof"],
        "points_mm": [point for point_id, point in sketch.points.items() if point_id != ORIGIN],
        "constraints": [{"id": item["id"], "type": item["type"]} for item in sketch.constraints],
        "regions": [{"area_mm2": K.face_info(region)["area"]} for region in result.regions],
    }
