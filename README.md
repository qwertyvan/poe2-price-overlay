# PoE2 Price Overlay

Copy an item in Path of Exile 2 and its price shows up on top of the game. Made for playing with a controller, works with a keyboard too. Windows only.

The box is drawn in the style of the game's own item boxes, with the item's picture and the price in orbs.

- **Green:** worth selling (2 Chaos or more)
- **Yellow:** maybe (1 Chaos or more)
- **Grey:** skip it

Item prices come from live listings on the official trade site, currency prices from [poe.ninja](https://poe.ninja/poe2). Common cheap uniques also use poe.ninja's usual price, which ignores rolls; anything worth more is checked on the trade site. Orbs and runes show the price each and for the whole stack. For magic and rare items that could be worth something, the overlay can ask Claude or Gemini for a second opinion.

## Set up

1. [**Download PoE2-Price-Overlay.exe**](https://github.com/qwertyvan/poe2-price-overlay/releases/latest/download/PoE2-Price-Overlay.exe)
2. Double-click it and press **Start**. Nothing else to install.
3. Open it again any time to change settings or turn it off.

Windows may say "Windows protected your PC", because the file isn't signed by a paid publisher certificate. Click **More info → Run anyway** if you trust it. GitHub builds it from the code in this repo, and you can also [run the code yourself](#run-it-from-the-code).

Run the game in borderless or windowed mode so the overlay can show on top of it.

## Use

**Keyboard:** hover an item and press Ctrl+C.

**Controller:** in Steam, open the game's controller settings and set a spare button to Ctrl+C. Select an item in your inventory and press it.

Since patch 1.0, pressing Ctrl+C in controller mode with the stash or a merchant tab open jumps to the search box instead of copying. This is [a problem in the game](https://pathofexile2.com/community/post/6453), so copy from your inventory for now.

Every item you check is also saved to `scanned-items.txt`. The start window has a link to its folder.

## Second opinion from Claude or Gemini

This is optional. Without it you still get the quick price.

**Gemini (free tier):** get a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey), paste it into the start window and press **Start**. Google may use what you send on the free tier to improve its products.

**Claude:** needs a paid Claude plan or an API account, and uses your own allowance. Install [Claude Code](https://claude.com/claude-code) by running this in PowerShell, then run `claude` once and sign in:

```powershell
irm https://claude.ai/install.ps1 | iex
```

The AI gets the item's text, the quick price and the similar listings. It is only asked about magic and rare items that could be worth something, and never when nothing similar is listed. Keep your Gemini key private: it's stored as plain text in `settings.json` on your PC.

## Better prices for rare items with StashSage

Optional, and the biggest help for accuracy. [StashSage](https://rheinze08.github.io/StashSage/) is a free PoE2 project with price models trained on hundreds of thousands of public listings. With a key, the overlay asks it about magic and rare items, combines its price with what is for sale right now, and skips the trade search for clear junk.

Keys are free but approved by hand: [see how to ask for one](https://rheinze08.github.io/StashSage/#api-docs), then paste it into the start window. The item's text is sent to their server. StashSage is a separate project by Data WiseGuys, LLC and isn't connected to this one.

## Settings

The start window covers the basics. For the rest, edit `settings.json` in the overlay's folder (create it if it isn't there) and restart the overlay. `settings.example.json` shows the format. Every setting is optional.

| Setting | What it does | Default |
|---|---|---|
| `league` | League name, like `Standard`. Empty means the current softcore league | empty |
| `my_account` | Your account name (`Name#1234`), so your own listings are ignored | empty |
| `list_at_chaos` | Green from this price | `2` |
| `maybe_at_chaos` | Yellow from this price | `1` |
| `model_command` | For tinkerers: command that starts your own price model. It should answer `POST {"item_text": ...}` at `model_url` with `{"low": ..., "high": ...}` in Chaos | empty |
| `show_seconds` | How long a price stays on screen | `12` |
| `position` | `top`, `top-left`, `top-right` or `bottom` | `top` |
| `text_size` | Text size | `15` |
| `ai` | Who gives second opinions: `auto`, `claude`, `gemini` or `none` | `auto` |
| `gemini_key` | Your Gemini key | empty |
| `stashsage_key` | Your StashSage key | empty |
| `gemini_model` | Which Gemini model to ask | `gemini-4-hydrogen` |
| `read_screenshots` | Read items from new Steam screenshots of the game. Needs Claude or Gemini, sends them the whole screenshot (chat included), and can misread numbers | `false` |

## Run it from the code

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer, or [uv](https://docs.astral.sh/uv/).
2. Download this repo (**Code → Download ZIP**) and unpack it.
3. Double-click `Price Overlay (on-off).bat`. Double-click it again to turn the overlay off.

Settings and saved items are then in the same folder as the code.

## Price your whole shop

This needs the code version. Set `my_account` in `settings.json`, then run this from its folder. It takes a few minutes:

```powershell
py shop.py
```

## Good to know

- Prices are estimates. Nobody can see what items really sold for, so the overlay looks at comparable items that are still unsold: if an equal or better one has been up for hours, yours is worth less than that. Rare items can still be off by two times or more.
- It only reads the clipboard. It doesn't read the game's memory, press keys or trade for you.
- The trade site allows about 30 searches in 5 minutes, shared with your browser. A rare item takes one to three. When the limit hits, the overlay keeps your items in line and prices them by itself once it's over.
- Prices are remembered for two hours.
- Only works with the game in English.

## License

[MIT](LICENSE)

Item and orb pictures belong to Grinding Gear Games. They are not part of this repo: the overlay loads them from the game's own image server while it runs, and keeps them in `cache` on your PC.

This is an unofficial fan project, not affiliated with or endorsed by Grinding Gear Games, poe.ninja, StashSage, Anthropic or Google.
