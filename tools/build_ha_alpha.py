"""Build a local, self-contained HA alpha ZIP; never deploy or publish it."""

import json
import zipfile
from pathlib import Path

from check_public_tree import brand_icon_error


def main():
    root = Path(__file__).resolve().parents[1]
    component = root / "custom_components/inateck_wallbox"
    version = json.loads((component / "manifest.json").read_text())["version"]
    files = sorted(
        p for p in component.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    )
    if any(
        p.is_symlink()
        or (
            p.suffix not in (".py", ".json")
            and p.name not in {"LICENSE", "services.yaml"}
            and not (
                p.suffix == ".png" and brand_icon_error(p, p.relative_to(root)) is None
            )
        )
        for p in files
    ):
        raise ValueError("Unexpected alpha source file; review before packaging")
    target = root / "dist" / ("inateck-wallbox-ha-" + version + ".zip")
    target.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            # Checkout timestamps and local permissions are not source changes.
            entry = zipfile.ZipInfo(
                path.relative_to(root).as_posix(), (1980, 1, 1, 0, 0, 0)
            )
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, path.read_bytes())
    print(
        f"Built {target.name}: {len(files)} component files. Not deployed or published."
    )


if __name__ == "__main__":
    main()
