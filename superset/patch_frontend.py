"""Исправление положения подписей в горизонтальных диаграммах Superset 6.0.0."""

from pathlib import Path


ASSETS_DIR = Path("/app/superset/static/assets")

OLD = 'label:{show:!!y,position:F?"right":"top",'
NEW = 'label:{show:!!y,position:V==="bar"&&F&&g&&!v?"inside":F?"right":"top",'


def main() -> None:
    """Размещает подписи внутри горизонтальных столбцов с накоплением."""
    matches = []

    for path in ASSETS_DIR.rglob("*.js"):
        content = path.read_text(encoding="utf-8")
        count = content.count(OLD)

        if count:
            matches.append((path, count))

    total_matches = sum(count for _, count in matches)

    if total_matches != 1:
        raise RuntimeError(
            f"Expected exactly one frontend patch target, found {total_matches}"
        )

    path, _ = matches[0]
    content = path.read_text(encoding="utf-8")
    path.write_text(content.replace(OLD, NEW, 1), encoding="utf-8")

    print(f"Frontend patch applied successfully: {path.name}")


if __name__ == "__main__":
    main()