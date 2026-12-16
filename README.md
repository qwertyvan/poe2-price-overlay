# PoE2 Price Overlay

Copy an item in Path of Exile 2 and its price shows up on top of the game. Made for playing with a controller, works with a keyboard too. Windows only.

The box is drawn in the style of the game's own item boxes, with the item's picture and the price in orbs.

- **Green:** worth selling (2 Chaos or more)
- **Yellow:** maybe (1 Chaos or more)
- **Grey:** skip it

Item prices come from live listings on the official trade site, currency prices from [poe.ninja](https://poe.ninja/poe2). Orbs and runes show the price each and for the whole stack. For magic and rare items that could be worth something, the overlay can ask Claude for a second opinion.

## Set up

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer. Nothing else is needed.
2. Download this repo (**Code → Download ZIP**) and unpack it.
3. Double-click `Price Overlay (on-off).bat`. Double-click it again to turn the overlay off.

If you have [uv](https://docs.astral.sh/uv/), you can skip step 1: the launcher uses it.

Run the game in borderless or windowed mode so the overlay can show on top of it.

## Use

**Keyboard:** hover an item and press Ctrl+C.

**Controller:** in Steam, open the game's controller settings and set a spare button to Ctrl+C. Select an item in your inventory and press it.

Since patch 1.0, pressing Ctrl+C in controller mode with the stash or a merchant tab open jumps to the search box instead of copying. This is [a problem in the game](https://pathofexile2.com/community/post/6453), so copy from your inventory for now.

Every item you check is also saved to `scanned-items.txt` on your PC.

## Settings

Copy `settings.example.json` to `settings.json`, change what you want and restart the overlay. Every setting is optional.

| Setting | What it does | Default |
|---|---|---|
| `league` | League name, like `Standard`. Empty means the current softcore league | empty |
| `my_account` | Your account name (`Name#1234`), so your own listings are ignored | empty |
| `list_at_chaos` | Green from this price | `2` |
| `maybe_at_chaos` | Yellow from this price | `1` |
| `show_seconds` | How long a price stays on screen | `12` |
| `position` | `top`, `top-left`, `top-right` or `bottom` | `top` |
| `text_size` | Text size | `15` |
| `ask_claude` | Ask Claude about magic and rare items that could be worth something | `true` |
| `read_screenshots` | Read items from new Steam screenshots of the game. Can misread numbers | `false` |

## Claude

Asking Claude needs [Claude Code](https://claude.com/claude-code) installed and signed in, and uses your own plan. It sends the item's text and the similar listings. With `read_screenshots` on, it also sends each new Steam screenshot of the game, including anything else visible in it, like chat. Without Claude Code the overlay still works and shows the quick price only.

## Price your whole shop

Set `my_account`, then run this from this folder. It takes a few minutes:

```powershell
py shop.py
```

## Good to know

- Prices are estimates based on what people are asking, not on what items sold for.
- It only reads the clipboard. It doesn't read the game's memory, press keys or trade for you.
- The trade site limits how often you can search. It allows about 30 searches in 5 minutes, shared with your browser. The overlay slows down to stay under that, and tells you when you have to wait.
- Only works with the game in English.

## License

[MIT](LICENSE)

Item and orb pictures belong to Grinding Gear Games. They are not part of this repo: the overlay loads them from the game's own image server while it runs, and keeps them in `cache` on your PC.

This is an unofficial fan project, not affiliated with or endorsed by Grinding Gear Games, poe.ninja or Anthropic.
