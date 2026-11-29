"""Build a portable FreeShape plugin from the two published wheel layouts."""

from argparse import ArgumentParser
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile


def bundle(bridge, gab, output):
    entry = "freeshape_bridge/plugin/freeshape_gabs.py"
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(bridge) as bridge_wheel, ZipFile(gab) as gab_wheel:
        loader = bridge_wheel.read(entry)
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            archive.writestr("freeshape_gabs.py", loader)
            for wheel, package in [(bridge_wheel, "freeshape_bridge"), (gab_wheel, "lib_gab")]:
                sources = 0
                licenses = 0
                for item in wheel.namelist():
                    path = PurePosixPath(item)
                    if path.is_absolute() or ".." in path.parts or not path.parts:
                        raise ValueError(f"Unexpected wheel entry: {item}")
                    if path.parts[0] == package and path.suffix == ".py" and item != entry:
                        archive.writestr("freeshape_gabs_vendor/" + item, wheel.read(item))
                        sources += 1
                    elif path.parts[0].endswith(".dist-info") and path.name == "LICENSE":
                        archive.writestr(f"freeshape_gabs_vendor/licenses/{package}.txt", wheel.read(item))
                        licenses += 1
                if not sources or not licenses:
                    raise ValueError(f"The wheel is missing {package} sources or its license")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("bridge", type=Path)
    parser.add_argument("gab", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bundle(args.bridge, args.gab, args.output)
