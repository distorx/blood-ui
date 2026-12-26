#!/usr/bin/env bash
# Build finalized component and demo registries into public/r/.
set -eu

root="$(cd "$(dirname "$0")/.." && pwd)"

exec python3 - "$root" <<'PY'
import json
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
components_dir = root / "registry" / "components"
demos_dir = root / "registry" / "demos"
out_dir = root / "public" / "r"


def load_raw(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path.relative_to(root)}: {exc}") from exc

    for key in ("name", "title", "description", "files"):
        if key not in data:
            raise SystemExit(f"Missing required field '{key}' in {path.relative_to(root)}")

    if not isinstance(data["name"], str) or not data["name"]:
        raise SystemExit(f"Field 'name' must be a non-empty string in {path.relative_to(root)}")
    if not isinstance(data["title"], str) or not data["title"]:
        raise SystemExit(f"Field 'title' must be a non-empty string in {path.relative_to(root)}")
    if not isinstance(data["description"], str):
        raise SystemExit(f"Field 'description' must be a string in {path.relative_to(root)}")
    if not isinstance(data["files"], list) or not all(isinstance(f, str) and f for f in data["files"]):
        raise SystemExit(f"Field 'files' must be a list of file paths in {path.relative_to(root)}")

    deps = data.get("dependencies", [])
    if not isinstance(deps, list) or not all(isinstance(d, str) and d for d in deps):
        raise SystemExit(f"Field 'dependencies' must be a list of strings in {path.relative_to(root)}")

    data["dependencies"] = deps
    return data


def read_source_file(rel_path: str, owner: Path) -> dict:
    full = (root / rel_path).resolve()
    try:
        full.relative_to(root.resolve())
    except ValueError as exc:
        raise SystemExit(f"Path '{rel_path}' in {owner.relative_to(root)} escapes repo root") from exc
    if not full.is_file():
        raise SystemExit(f"Missing source file '{rel_path}' referenced by {owner.relative_to(root)}")
    return {
        "name": rel_path,
        "content": full.read_text(encoding="utf-8"),
    }


def add_unique(target: list, seen: set, entry: dict) -> None:
    if entry["name"] not in seen:
        seen.add(entry["name"])
        target.append(entry)


def main() -> None:
    if not components_dir.is_dir():
        raise SystemExit(f"Missing raw components registry directory: {components_dir.relative_to(root)}")

    raw_components: dict[str, tuple[Path, dict]] = {}
    for path in sorted(components_dir.glob("*.json")):
        data = load_raw(path)
        name = data["name"]
        if name in raw_components:
            prev = raw_components[name][0]
            raise SystemExit(
                f"Duplicate component name '{name}' in {prev.relative_to(root)} and {path.relative_to(root)}"
            )
        raw_components[name] = (path, data)

    out_dir.mkdir(parents=True, exist_ok=True)
    written: set[str] = set()

    # Stage 1: finalize component registries into public/r/<name>.json.
    built_components: dict[str, dict] = {}
    visiting: set[str] = set()

    def build_component(name: str) -> dict:
        if name in built_components:
            return built_components[name]
        if name in visiting:
            raise SystemExit(f"Circular component dependency detected involving '{name}'")
        if name not in raw_components:
            raise SystemExit(f"Unknown component dependency '{name}'")

        visiting.add(name)
        path, data = raw_components[name]
        files: list[dict] = []
        seen: set[str] = set()

        for rel_path in data["files"]:
            add_unique(files, seen, read_source_file(rel_path, path))

        for dep in data["dependencies"]:
            dep_registry = build_component(dep)
            for dep_file in dep_registry["files"]:
                add_unique(files, seen, dep_file)

        visiting.remove(name)

        final_doc = {
            "title": data["title"],
            "description": data["description"],
            "files": files,
        }
        built_components[name] = final_doc

        out_name = f"{name}.json"
        (out_dir / out_name).write_text(json.dumps(final_doc, indent=2) + "\n", encoding="utf-8")
        written.add(out_name)
        return final_doc

    for comp_name in sorted(raw_components):
        build_component(comp_name)

    # Stage 2: finalize demo registries using the built component registries in public/r/.
    demo_count = 0
    if demos_dir.is_dir():
        seen_demo_names: dict[str, Path] = {}
        for path in sorted(demos_dir.rglob("*.json")):
            data = load_raw(path)
            name = data["name"]
            if name in raw_components:
                raise SystemExit(
                    f"Demo registry '{name}' in {path.relative_to(root)} collides with component of the same name"
                )
            if name in seen_demo_names:
                prev = seen_demo_names[name]
                raise SystemExit(
                    f"Duplicate demo name '{name}' in {prev.relative_to(root)} and {path.relative_to(root)}"
                )
            seen_demo_names[name] = path

            files: list[dict] = []
            seen: set[str] = set()

            for rel_path in data["files"]:
                add_unique(files, seen, read_source_file(rel_path, path))

            for dep in data["dependencies"]:
                dep_path = out_dir / f"{dep}.json"
                if not dep_path.is_file():
                    raise SystemExit(
                        f"Demo '{name}' ({path.relative_to(root)}) depends on missing component registry '{dep}'"
                    )
                dep_doc = json.loads(dep_path.read_text(encoding="utf-8"))
                for dep_file in dep_doc["files"]:
                    add_unique(files, seen, dep_file)

            final_doc = {
                "title": data["title"],
                "description": data["description"],
                "files": files,
            }
            out_name = f"{name}.json"
            (out_dir / out_name).write_text(json.dumps(final_doc, indent=2) + "\n", encoding="utf-8")
            written.add(out_name)
            demo_count += 1

    # Remove stale generated JSON files.
    for existing in out_dir.glob("*.json"):
        if existing.name not in written:
            os.remove(existing)

    print(f"Built {len(built_components)} component and {demo_count} demo registries in public/r/")


main()
PY
