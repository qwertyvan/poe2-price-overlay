"""Price everything you have listed, read from the trade site (nothing to copy)."""
import importlib.machinery
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("overlay", str(HERE / "overlay.pyw"))
overlay = importlib.util.module_from_spec(importlib.util.spec_from_loader("overlay", loader))
loader.exec_module(overlay)

sys.stdout.reconfigure(encoding="utf-8")
account = overlay.CONFIG["my_account"]
if not account:
    sys.exit('Put your account name in settings.json first, like {"my_account": "Name#1234"}')

trade = overlay.Trade(overlay.CONFIG["league"], worth=overlay.CONFIG["maybe_at_chaos"],
                      sage_key=overlay.CONFIG["stashsage_key"])


def patient(call, *args):
    """A whole shop takes many searches, so sit out the trade site's limit instead of giving up."""
    for _ in range(10):
        try:
            return call(*args)
        except overlay.TradeError as error:
            if not error.retry_after:
                raise
            print(f"({error}, waiting)", flush=True)
            trade.wait(min(error.retry_after, 900))
    raise overlay.TradeError("Trade site stayed busy")


items = patient(trade.shop, account)
print(f"{len(items)} items in your shop")
for text, mine in items:
    try:
        result, data = overlay.plain_answer(text), None
        if not result:
            data = patient(trade.price, text, account)
            result = overlay.verdict(data)
        if result.get("unsure") and overlay.which_ai():
            try:
                result = overlay.ask_ai(text, result, data["levels"], data.get("model"))
            except Exception:  # no AI, or no usable answer: keep the quick price
                result["note"] = "could be worth more"
    except overlay.TradeError as error:
        result = {"title": "NOT PRICED", "detail": str(error)}
    notes = " | ".join(x for x in (result.get("detail"), result.get("note")) if x)
    print(f"{mine['name']} | {mine['base']} | now {mine['price']} | {overlay.headline(result)} | {notes} | "
          f"{'; '.join(mine['mods'])[:230]}", flush=True)
