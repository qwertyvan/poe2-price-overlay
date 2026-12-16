"""Price everything in your own shop, read from the trade site (exact item text, nothing to copy).

MIT licensed. Prices come from poe2brain by lifan-builds
(https://github.com/lifan-builds/poe2brain), a separate GPL-3.0-only program you install yourself.
"""
import importlib.machinery
import importlib.util
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("overlay", str(HERE / "overlay.pyw"))
overlay = importlib.util.module_from_spec(importlib.util.spec_from_loader("overlay", loader))
loader.exec_module(overlay)

from poe2brain.mcp import common  # noqa: E402
from poe2brain.mcp.trade_tools import execute_price_check  # noqa: E402
from poe2brain.trade.item_parser import parse_clipboard_item, resolve_trade_category  # noqa: E402
from poe2brain.trade.trade2_client import DEFAULT_LEAGUE  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
if not overlay.CONFIG["my_account"]:
    sys.exit('Put your account name in settings.json first, like {"my_account": "Name#1234"}')
client = common.get_trade2_client()
rate = client._resolve_currency_rates(DEFAULT_LEAGUE)[0]["chaos"]


def patient(call, *args, **kwargs):
    for _ in range(6):
        try:
            return call(*args, **kwargs)
        except Exception as exc:
            wait = getattr(exc, "retry_after", None)
            if wait is None and "502" not in str(exc):
                raise
            time.sleep((wait or 5) + 1)
    raise RuntimeError("trade site stayed busy")


query = {"filters": {"trade_filters": {"filters": {"account": {"input": overlay.CONFIG["my_account"]}}}}}
found = patient(client.search, query, status_option="any", sort={"price": "desc"})
raw = []
for i in range(0, len(found.result), 10):
    raw += patient(client.fetch, found.result[i : i + 10], query_id=found.id)
CLASS = {
    "armour.gloves": "Gloves", "armour.boots": "Boots", "armour.helmet": "Helmets", "armour.chest": "Body Armours",
    "armour.quiver": "Quivers", "armour.shield": "Shields", "armour.focus": "Foci", "armour.buckler": "Bucklers",
    "accessory.ring": "Rings", "accessory.amulet": "Amulets", "accessory.belt": "Belts", "jewel": "Jewels",
    "weapon.bow": "Bows", "weapon.wand": "Wands", "weapon.staff": "Staves", "weapon.sceptre": "Sceptres",
    "weapon.warstaff": "Quarterstaves", "weapon.spear": "Spears", "weapon.dagger": "Daggers", "weapon.trap": "Traps",
    "weapon.crossbow": "Crossbows", "weapon.onemace": "One Hand Maces", "weapon.twomace": "Two Hand Maces",
    "weapon.twosword": "Two Hand Swords",
}


def clean(text):
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text)


def game_text(item, listing):
    """Rebuild the text the game would copy, so it is priced the same way."""
    rarity = item.get("rarity") or "Rare"
    parts = [[f"Rarity: {rarity}", *([listing.item_name] if listing.item_name else []), listing.base_type]]
    props = []
    for prop in item.get("properties") or []:
        values = ", ".join(str(v[0]) for v in prop.get("values") or [])
        if values:
            props.append(f"{clean(prop['name'])}: {values}")
    parts += [props, [f"Requires: Level {listing.required_level}"] if listing.required_level else []]
    parts.append([f"Item Level: {listing.item_level}"])
    parts.append([m for m in listing.mod_lines if m.endswith("(implicit)")])
    parts.append([re.sub(r" \((fractured|crafted|desecrated)\)$", "", m) for m in listing.mod_lines
                  if not m.endswith(("(implicit)", "(rune)", "(skill)", "(enchant)"))])
    parts.append(["Corrupted"] if listing.corrupted else [])
    return "\n--------\n".join("\n".join(p) for p in parts if p)


items = {entry["id"]: entry["item"] for entry in raw}
print(f"{found.total} items in your shop, 1 chaos = {rate:.1f} exalted")
for listing in client.parse_listings(raw):
    started = time.time()
    text = game_text(items[listing.listing_id], listing)
    category = resolve_trade_category(parse_clipboard_item(text))
    if category in CLASS:
        text = f"Item Class: {CLASS[category]}\n{text}"
    try:
        data = patient(execute_price_check, text, league=DEFAULT_LEAGUE, roll_tolerance=0.9, securable_only=False, slot=None)
        head, _, detail, unsure = overlay.verdict(data, rate)
        if unsure:
            try:
                matches = patient(overlay.close_matches, text, client, rate)
            except Exception as exc:
                matches = []
                detail += f" [closer search failed: {exc}]"[:80]
            head, _, detail = overlay.ask_claude(text, f"{head}. {detail}", matches)
    except Exception as exc:
        head, detail = "NOT PRICED", str(exc)[:110]
    now = f"{listing.price_amount:g} {listing.price_currency}" if listing.price_amount else "no price"
    print(f"{listing.item_name or ''} | {listing.base_type} | now {now} | {head} | {detail} | {'; '.join(listing.mod_lines)[:230]}", flush=True)
    time.sleep(max(0, 4 - (time.time() - started)))
