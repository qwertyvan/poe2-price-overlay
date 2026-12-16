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

trade = overlay.Trade(overlay.CONFIG["league"])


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
        easy = overlay.plain_answer(text)
        data = None if easy else patient(trade.price, text, account)
        head, _, detail, unsure = (*easy, False) if easy else overlay.verdict(data)
        if unsure and overlay.CONFIG["ask_claude"]:
            try:
                head, _, detail = overlay.ask_claude(text, f"{head}. {detail}", overlay.describe(data["levels"]))
            except Exception:  # no Claude, or no usable answer: keep the quick price
                detail += ", could be worth more"
    except overlay.TradeError as error:
        head, detail = "NOT PRICED", str(error)
    print(f"{mine['name']} | {mine['base']} | now {mine['price']} | {head} | {detail} | {'; '.join(mine['mods'])[:230]}", flush=True)
