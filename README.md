# PoE2 Price Overlay

Copy an item in Path of Exile 2 and its price shows up on top of the game. Made for playing with a controller, works with a keyboard too. Windows only.

- **Green:** worth selling (2 Chaos or more)
- **Yellow:** maybe (1 Chaos or more)
- **Grey:** skip it

Prices come from live listings on the official trade site. Orbs and runes show the price each and for the whole stack. When a price is unclear, the overlay can look for closer matches and ask Claude for a second opinion.

## Set up

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/). The overlay gets its prices through [poe2brain](https://github.com/lifan-builds/poe2brain), which has to sit **next to** this folder:

```powershell
git clone https://github.com/lifan-builds/poe2brain.git
git clone https://github.com/qwertyvan/poe2-price-overlay.git
cd poe2brain
uv sync
```

Then double-click `Price Overlay (on-off).bat`. Double-click it again to turn the overlay off.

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
| `my_account` | Your account name (`Name#1234`), so your own listings are ignored | empty |
| `list_at_chaos` | Green from this price | `2` |
| `maybe_at_chaos` | Yellow from this price | `1` |
| `show_seconds` | How long a price stays on screen | `12` |
| `position` | `top`, `top-left`, `top-right` or `bottom` | `top` |
| `text_size` | Text size | `15` |
| `ask_claude` | Ask Claude when the price is unclear | `true` |
| `read_screenshots` | Read items from new Steam screenshots of the game. Can misread numbers | `false` |

## Claude

Asking Claude needs [Claude Code](https://claude.com/claude-code) installed and signed in, and uses your own plan. It sends the item's text and the similar listings. With `read_screenshots` on, it also sends each new Steam screenshot of the game, including anything else visible in it, like chat. Without Claude Code the overlay still works and shows the quick price only.

## Price your whole shop

Set `my_account`, then run this from this folder. It takes a few minutes:

```powershell
..\poe2brain\.venv\Scripts\python.exe shop.py
```

## Good to know

- Prices are estimates based on what people are asking, not on what items sold for.
- It only reads the clipboard. It doesn't read the game's memory, press keys or trade for you.
- The trade site limits how often you can search. When that happens the overlay waits and tries again.
- Turn the overlay off before updating poe2brain.

## License

[MIT](LICENSE) for the code in this repo.

poe2brain is a separate program by lifan-builds under GPL-3.0-only with its own attribution terms. It isn't included here. If you distribute the two together, the GPL applies to the combined work.

This is an unofficial fan project, not affiliated with or endorsed by Grinding Gear Games, lifan-builds or Anthropic.
