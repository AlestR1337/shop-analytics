"""Локальные исправления интерфейса Superset 6.0.0."""

import json
import re
from pathlib import Path


ASSETS_DIR = Path("/app/superset/static/assets")

OLD = 'label:{show:!!y,position:F?"right":"top",'
NEW = 'label:{show:!!y,position:V==="bar"&&F&&g&&!v?"inside":F?"right":"top",'
EXPECTED_BAR_COUNT = 1
EXPECTED_MAP_COUNT = 2

# Ограничиваем изменение подсказками городов нашего магазина.
SHOP_CITIES = (
    "Москва", "Санкт-Петербург", "Новосибирск", "Екатеринбург", "Краснодар", "Казань",
    "Нижний Новгород", "Уфа", "Самара", "Ростов-на-Дону", "Челябинск", "Омск",
    "Красноярск", "Пермь", "Воронеж", "Тюмень", "Иркутск", "Хабаровск", "Владивосток", "Сочи",
)
ORDER_LABELS = ("total_orders", "SUM(orders)", "Количество заказов", "Заказы")

TOOLTIP = re.compile(r'(?P<factory>\(0,[\w$.]+\)|[\w$.]+)\("div",\{className:"deckgl-tooltip",children:\[')


def patch_map_tooltip(content: str) -> tuple[str, int]:
    """Заменяет подсказку карты заказов, сохраняя остальные карты."""
    matches = []

    for match in TOOLTIP.finditer(content):
        start = match.start()
        end = content.find("]})", match.end(), match.end() + 1800)
        if end == -1:
            continue
        end += 3
        original = content[start:end]
        if not all(token in original for token in ('"Longitude and Latitude"', '"Category"', ".cat_color", ".metric")):
            continue

        factory = match.group("factory")
        cities = json.dumps(SHOP_CITIES, ensure_ascii=False)
        labels = json.dumps(ORDER_LABELS, ensure_ascii=False)
        # React-элемент содержит уже вычисленные подписи и значения.
        # Не зависим от внутренних параметров formData и палитры дашборда.
        replacement = (
            '((shopTip)=>{'
            'const shopRows=shopTip?.props?.children;'
            'if(!Array.isArray(shopRows)||shopRows.length!==3)return shopTip;'
            'const shopCity=shopRows[1]?.props?.value;'
            'const shopMetric=shopRows[2]?.props;'
            'const shopLabel=String(shopMetric?.label??"").replace(/:\\s*$/, "").trim();'
            f'if(!{cities}.includes(shopCity)||!{labels}.includes(shopLabel)'
            '||shopMetric?.value==null||!Number.isFinite(Number(shopMetric.value)))return shopTip;'
            f'return {factory}("div",{{className:"deckgl-tooltip",children:['
            f'{factory}("div",{{children:{factory}("strong",{{children:shopCity}})}}),'
            f'{factory}("div",{{children:"Количество заказов: "+Number(shopMetric.value).toLocaleString("ru-RU")}})'
            ']});'
            f'}})({original})'
        )
        matches.append((start, end, replacement))

    for start, end, replacement in reversed(matches):
        content = content[:start] + replacement + content[end:]

    return content, len(matches)


def main() -> None:
    """Применяет патчи при ожидаемом количестве совпадений в Superset 6.0.0."""
    changes = []
    bar_count = 0
    map_count = 0

    for path in ASSETS_DIR.rglob("*.js"):
        content = path.read_text(encoding="utf-8")
        count = content.count(OLD)
        updated = content.replace(OLD, NEW)
        updated, tooltip_count = patch_map_tooltip(updated)
        bar_count += count
        map_count += tooltip_count
        if count or tooltip_count:
            changes.append((path, updated))
            print(f"Frontend patch targets: {path.name}, bar={count}, map={tooltip_count}", flush=True)

    if bar_count != EXPECTED_BAR_COUNT or map_count != EXPECTED_MAP_COUNT:
        raise RuntimeError(
            f"Expected bar={EXPECTED_BAR_COUNT}, map={EXPECTED_MAP_COUNT}; "
            f"found bar={bar_count}, map={map_count}"
        )

    for path, content in changes:
        path.write_text(content, encoding="utf-8")
        print(f"Frontend patch applied successfully: {path.name}")

    print("Horizontal bar labels and Shop Analytics map tooltip: OK")


if __name__ == "__main__":
    main()
