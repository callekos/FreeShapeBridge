def register(api):
    def build(ctx):
        height = ctx["height"] * (2 if ctx["style"] == "double" else 1)
        return ctx.geom.box(ctx["width"], 20, height)

    api.add_feature(
        "bridge-test-box", "Bridge test box", build,
        fields=[api.number("width", "Width", 10, minimum=1),
                api.number("height", "Height", 5, minimum=1),
                api.choice("style", "Style", ["single", "double"]),
                api.note("An independently measurable test box.")],
    )
