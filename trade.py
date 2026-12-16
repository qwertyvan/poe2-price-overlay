"""Live Path of Exile 2 prices from copied item text. Standard library only.

Items come from the official trade site, currency and other stackables from poe.ninja.
"""
import calendar
import hashlib
import json
import re
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from pathlib import Path

TRADE = "https://www.pathofexile.com/api/trade2/"
NINJA = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
NINJA_ITEMS = "https://poe.ninja/poe2/api/economy/stash/current/item/overview"
NINJA_UNIQUES = {"weapon": "UniqueWeapons", "armour": "UniqueArmours", "accessory": "UniqueAccessories", "jewel": "UniqueJewels"}
NINJA_OTHER_UNIQUES = ("UniqueCharms", "UniqueFlasks", "UniqueTablets", "UniqueSanctumRelics")
NINJA_TYPES = (
    "Currency", "Fragments", "Runes", "Essences", "UncutGems", "Abyss", "Ritual", "Breach", "Delirium",
    "Expedition", "SoulCores", "Idols", "Verisium", "LineageSupportGems",
)
STASHSAGE = "https://stashsage-serve.fly.dev/predict"  # price models trained on public listings, needs a key
CACHE = Path(__file__).resolve().parent / "cache"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; price-overlay)",
    "Accept": "application/json",
    "Content-Type": "application/json",
}

CATEGORIES = {
    "ring": "accessory.ring", "amulet": "accessory.amulet", "belt": "accessory.belt",
    "helmet": "armour.helmet", "body armour": "armour.chest", "glove": "armour.gloves", "boot": "armour.boots",
    "quiver": "armour.quiver", "shield": "armour.shield",
    "tower shield": "armour.shield", "targe": "armour.shield", "crest shield": "armour.shield", "focus": "armour.focus", "foci": "armour.focus",
    "buckler": "armour.buckler", "bow": "weapon.bow", "crossbow": "weapon.crossbow", "wand": "weapon.wand",
    "sceptre": "weapon.sceptre", "staff": "weapon.staff", "stave": "weapon.staff",
    "quarterstaff": "weapon.warstaff", "quarterstave": "weapon.warstaff", "spear": "weapon.spear",
    "dagger": "weapon.dagger", "claw": "weapon.claw", "flail": "weapon.flail", "trap": "weapon.trap",
    "talisman": "weapon.talisman", "one hand mace": "weapon.onemace", "two hand mace": "weapon.twomace",
    "one hand sword": "weapon.onesword", "two hand sword": "weapon.twosword",
    "one hand axe": "weapon.oneaxe", "two hand axe": "weapon.twoaxe", "jewel": "jewel",
}
CASTER = ("weapon.wand", "weapon.sceptre", "weapon.staff")

# Stats that rarely change what someone pays.
JUNK = re.compile(
    r"attribute requirements|light radius|thorns|stun threshold|ailment threshold|stun buildup"
    r"|life regeneration|per enemy killed|duration on you|bleeding on you|poison on you", re.I)
# Stats people search for by themselves: a comparable item must have them too.
KEY = re.compile(r"to level of all|additional (arrow|projectile)|% increased movement speed|^# to spirit$", re.I)
ELEMENTAL_RES = re.compile(r"^#% to (fire|cold|lightning)( and (fire|cold|lightning))? resistances?$")
PSEUDO_RES = "pseudo.pseudo_total_elemental_resistance"
DEFENCE = re.compile(r"^#%? (increased|to) (maximum )?(armour|evasion|energy shield|block)\b[\w, ]*$")
WEAPON_DAMAGE = re.compile(
    r"^#% increased (physical|elemental) damage$|^adds # to # \w+ damage$|^#% increased attack speed$"
    r"|^# to accuracy rating$")
# Rolls below these add next to nothing to a price. Used when the item text doesn't show tiers.
WEAK_BELOW = {
    "# to maximum life": 50, "# to maximum mana": 60, "# to strength": 20, "# to dexterity": 20, "# to intelligence": 20,
    "# to all attributes": 8, "# to accuracy rating": 150, "#% increased spell damage": 20,
    "#% increased mana regeneration rate": 30, "#% to chaos resistance": 10, "gain # mana per enemy killed": 15,
    "gain # life per enemy killed": 40, "#% increased maximum energy shield": 20, "#% increased armour": 20,
    "#% increased evasion rating": 20, "#% increased rarity of items found": 10,
}
# Nice to have, but people don't search for them: only used when an item has little else.
FILLER = re.compile(
    r"^# to (strength|dexterity|intelligence|accuracy rating|maximum mana)$|to pierce|per enemy killed|per enemy hit"
    r"|regeneration|projectile speed|rarity of items|recouped|while your companion|companions have|duration")
WEAK_TIER = 6  # tier 1 is the best
NUMBER = r"[+-]?\d+(?:\.\d+)?"


class TradeError(Exception):
    """Something to show the player. retry_after is in seconds, when known."""

    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


def clean(text):
    """Trade site text marks links like [Resistances|Cold Resistance]."""
    return re.sub(r"\[(?:[^\]|]*\|)?([^\]]*)\]", r"\1", text)


def key_of(text):
    return re.sub(r"\s+", " ", re.sub(NUMBER, "#", text.replace("+#", "#"))).strip().lower()


def singular(key):
    return re.sub(r"s\b", "", re.sub(r"\ban additional\b", "# additional", key))


class Trade:
    def __init__(self, league="", on_wait=None, worth=1, patience=120, sage_key=""):
        """worth: chaos from which an item deserves a closer look. patience: longest pause before giving up."""
        self.worth, self.patience = worth, patience
        self.sage_key, self.sage_problem, self.sage_rest = sage_key.strip(), "", 0
        self.chosen_league, self._league = league, None
        self.on_wait = on_wait or (lambda seconds: None)
        self.lock = threading.RLock()
        self.rules, self.sent, self.hold, self.others = {}, defaultdict(deque), {}, {}
        self.memory = {}

    # --- web -----------------------------------------------------------------

    def wait(self, seconds):
        for left in range(int(seconds) + 1, 0, -1):
            self.on_wait(left)
            time.sleep(1)

    def pace(self, kind):
        """Stay below every limit the trade site told us about: going over blocks you for minutes."""
        while True:
            now = time.time()
            pause = self.hold.get(kind, 0) - now
            for limit, period in self.rules.get(kind, ()):
                recent = [t for t in self.sent[kind] if now - t < period]
                others, seen = self.others.get((kind, period), (0, 0))
                if now - seen > period / 2:
                    others = 0  # old news: ask again, the answer brings a fresh count
                room = max(limit - (2 if limit > 5 else 1), 1) - others
                if len(recent) >= room:
                    free = recent[-room] + period if room > 0 else now
                    pause = max(pause, min(free, seen + period / 2) - now if others else free - now)
            if pause <= 0:
                return
            if pause > self.patience:
                when = f"{pause / 60:.0f} min" if pause > 90 else f"{pause:.0f} seconds"
                raise TradeError(f"Trade site limit, free again in {when}", pause)
            self.wait(pause) if pause > 2 else time.sleep(pause + 0.05)

    def learn(self, kind, headers):
        now = time.time()
        for rule in (headers.get("X-Rate-Limit-Rules") or "").split(","):
            limits = headers.get(f"X-Rate-Limit-{rule.strip()}")
            state = headers.get(f"X-Rate-Limit-{rule.strip()}-State")
            if not limits or not state:
                continue
            self.rules[kind] = [tuple(map(int, part.split(":")[:2])) for part in limits.split(",")]
            for (_, period), part in zip(self.rules[kind], state.split(",")):
                hits, _, blocked = map(int, part.split(":"))
                # The browser and other tools share these limits, so count their searches too.
                mine = sum(now - t < period for t in self.sent[kind])
                self.others[kind, period] = (max(hits - mine, 0), now)
                if blocked:
                    self.hold[kind] = now + blocked

    def call(self, kind, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        with self.lock:
            for attempt in range(3):
                self.pace(kind)
                self.sent[kind].append(time.time())
                while len(self.sent[kind]) > 1000:
                    self.sent[kind].popleft()
                try:
                    request = urllib.request.Request(url, data=data, headers=HEADERS)
                    with urllib.request.urlopen(request, timeout=20) as reply:
                        self.learn(kind, reply.headers)
                        return json.load(reply)
                except urllib.error.HTTPError as error:
                    self.learn(kind, error.headers)
                    if error.code == 429:
                        pause = int(error.headers.get("Retry-After") or 30)
                        self.hold[kind] = time.time() + pause
                        continue  # pace() waits, or gives up when it is long
                    if error.code < 500:
                        try:
                            reason = json.load(error)["error"]["message"]
                        except (ValueError, KeyError, TypeError):
                            reason = error.reason
                        raise TradeError(f"Trade site said: {reason}") from None
                except (OSError, ValueError):
                    pass  # no connection, timed out or a broken reply
                if attempt < 2:
                    self.wait(4)
        raise TradeError("Trade site isn't answering", 60)

    def data(self, name):
        """The trade site's own lists, kept on disk for a day."""
        if name not in self.memory:
            file, saved, age = CACHE / f"{name}.json", None, 0
            try:
                saved, age = json.loads(file.read_text(encoding="utf-8")), time.time() - file.stat().st_mtime
            except (OSError, ValueError):
                pass
            if not saved or age > 86400:
                try:
                    fresh = self.call("data", TRADE + "data/" + name)["result"]
                    CACHE.mkdir(exist_ok=True)
                    file.write_text(json.dumps(fresh), encoding="utf-8")
                    saved = fresh
                except TradeError:
                    if not saved:  # an old list is better than no prices
                        raise
            self.memory[name] = saved
        return self.memory[name]

    @property
    def league(self):
        if not self._league:
            # The site lists the current softcore league first.
            self._league = self.chosen_league or self.data("leagues")[0]["id"]
        return self._league

    # --- pictures ------------------------------------------------------------

    def picture(self, link):
        """Path of a picture from the game's image server, downloaded once. None when there is none."""
        link = f"https://web.poecdn.com{link}" if (link or "").startswith("/") else link
        if not link or not link.startswith("https://web.poecdn.com/"):
            return None
        file = CACHE / "pictures" / f"{hashlib.sha1(link.encode()).hexdigest()}.png"
        if not file.exists():
            try:
                with urllib.request.urlopen(urllib.request.Request(link, headers=HEADERS), timeout=10) as reply:
                    data = reply.read(2_000_000)
            except OSError:
                return None
            if not data.startswith(b"\x89PNG"):
                return None
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        return file

    def orbs(self):
        """Pictures for the currencies prices are shown in."""
        links = {e["id"]: e.get("image") for g in self.data("static") for e in g["entries"]}
        return {name: self.picture(links.get(name)) for name in ("chaos", "exalted", "divine")}

    def known_pictures(self):
        if "pictures" not in self.memory:
            try:
                self.memory["pictures"] = json.loads((CACHE / "pictures.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.memory["pictures"] = {}
        return self.memory["pictures"]

    def remember_picture(self, item):
        """Every listing teaches us what one more item looks like."""
        name = item.get("name") if item.get("rarity") == "Unique" else item.get("baseType")
        known = self.known_pictures()
        if name and item.get("icon") and known.get(name) != item["icon"]:
            known[name] = item["icon"]
            CACHE.mkdir(exist_ok=True)
            (CACHE / "pictures.json").write_text(json.dumps(known), encoding="utf-8")

    def item_picture(self, text):
        """Picture of a copied item, when its type has been seen before. Never costs a search."""
        item = self.parse(text)
        if not item["names"]:
            return None
        full = item["names"][0].lower()
        link = next((e.get("image") for g in self.data("static") for e in g["entries"] if e["text"].lower() == full), None)
        name = item["names"][0] if item["rarity"] == "Unique" else item["base"]
        return self.picture(link or self.known_pictures().get(name))

    # --- currency ------------------------------------------------------------

    def ninja(self, kind):
        """{name: price in chaos} for one poe.ninja page, kept for half an hour."""
        saved = self.memory.get(("ninja", kind))
        if saved and time.time() - saved[0] < 1800:
            return saved[1]
        query = urllib.parse.urlencode({"league": self.league, "type": kind})
        reply = self.call("ninja", f"{NINJA}?{query}")
        prices = {}
        if reply.get("lines"):
            names = {x["id"]: x["name"] for x in reply.get("items") or []}
            chaos = reply["core"]["rates"]["chaos"]  # chaos per divine, prices are in divines
            prices = {names[x["id"]].lower(): x["primaryValue"] * chaos
                      for x in reply["lines"] if x["id"] in names and x.get("primaryValue")}
            if kind == "Currency":
                self.memory["ids"] = {x["id"]: x["primaryValue"] * chaos for x in reply["lines"]
                                      if x.get("primaryValue")}
                self.memory["ids"].update(chaos=1.0, divine=chaos)
        self.memory[("ninja", kind)] = (time.time(), prices)
        return prices

    def rates(self):
        self.ninja("Currency")
        return self.memory["ids"]

    def stackable(self, name):
        if name.lower() == "chaos orb":
            return 1.0
        for kind in NINJA_TYPES:
            price = self.ninja(kind).get(name.lower())
            if price:
                return price
        return None

    def typical_unique(self, item):
        """{"typical": chaos, "listed": count} from poe.ninja for a unique, or None. Costs no trade search."""
        kinds = [NINJA_UNIQUES.get(item["category"].split(".")[0])]
        for kind in kinds if kinds[0] else NINJA_OTHER_UNIQUES:
            for row in self.ninja_uniques(kind):
                if (row["name"], row["baseType"]) == (item["names"][0], item["base"]) and not row.get("corrupted"):
                    self.remember_picture({"rarity": "Unique", "name": row["name"], "icon": row.get("icon")})
                    chaos = row["primaryValue"] * self.rates()["divine"]
                    return {"typical": chaos, "listed": row.get("listingCount") or 0}
        return None

    def ninja_uniques(self, kind):
        saved = self.memory.get(("uniques", kind))
        if saved and time.time() - saved[0] < 1800:
            return saved[1]
        query = urllib.parse.urlencode({"league": self.league, "type": kind})
        rows = [r for r in self.call("ninja", f"{NINJA_ITEMS}?{query}").get("lines") or []
                if r.get("name") and r.get("baseType") and r.get("primaryValue")]
        self.memory["uniques", kind] = (time.time(), rows)
        return rows

    # --- StashSage -----------------------------------------------------------

    def model_price(self, text):
        """{"chaos", "low", "high", "similar": [...], "date"} from StashSage's models, or None. Costs no trade search."""
        if not self.sage_key or time.time() < self.sage_rest:
            return None
        league = re.sub(r"[^a-z0-9]+", "-", self.league.lower()).strip("-")
        body = json.dumps({"item_text": text, "league": league}).encode()
        request = urllib.request.Request(STASHSAGE, data=body, headers={**HEADERS, "X-API-Key": self.sage_key})
        try:
            with urllib.request.urlopen(request, timeout=20) as reply:
                answer = json.load(reply)
            rate = float(answer["currency_conversions"]["chaos_to_exalt"])
            chaos = float(answer["xgb"]["predictions"]["xgb"]) / rate
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                self.sage_problem, self.sage_rest = "StashSage didn't accept your key", time.time() + 600
            elif error.code == 429:
                self.sage_rest = time.time() + int(error.headers.get("Retry-After") or 30)
            elif error.code >= 500:
                self.sage_rest = time.time() + 120
            return None  # other codes: it doesn't know this kind of item
        except (OSError, ValueError, KeyError, TypeError):
            self.sage_rest = time.time() + 120
            return None
        self.sage_problem = ""
        knn = answer.get("knn") or {}
        return {
            "chaos": chaos, "date": str((answer.get("release") or {}).get("training_data_as_of") or "")[:10],
            "similar": [(n["price_exalts"] / rate, [m.get("display") or "" for m in n.get("mods") or []])
                        for n in (knn.get("neighbors") or [])[:8] if n.get("price_exalts")],
        }

    # --- searching -----------------------------------------------------------

    def search(self, query, sort="asc", status="available"):
        # "available" leaves out offline sellers nobody can buy from: their old prices mean nothing.
        body = {"query": {"status": {"option": status}, **query}, "sort": {"price": sort}}
        saved = self.memory.get(json.dumps(body))
        if saved and time.time() - saved[0] < 600:
            return saved[1]
        league = urllib.parse.quote(self.league)
        found = self.call("search", f"{TRADE}search/poe2/{league}", body)
        self.memory[json.dumps(body)] = (time.time(), found)
        return found

    def fetch(self, found, limit=10):
        rows = []
        for i in range(0, min(limit, len(found["result"])), 10):
            ids = ",".join(found["result"][i : min(i + 10, limit)])
            rows += self.call("fetch", f"{TRADE}fetch/{ids}?query={found['id']}&realm=poe2")["result"]
        return [r for r in rows if r]

    def listing(self, row):
        item, price = row["item"], row["listing"].get("price") or {}
        self.remember_picture(item)
        rate = self.rates().get(price.get("currency"))
        level = next((clean(str(r["values"][0][0])) for r in item.get("requirements") or []
                      if clean(r["name"]) == "Level"), "?")
        return {
            "chaos": price["amount"] * rate if rate and price.get("amount") else None,
            "price": f"{price['amount']:g} {price['currency']}" if price.get("amount") else "no price",
            "account": row["listing"]["account"]["name"],
            "name": item.get("name") or "", "base": item.get("baseType") or item.get("typeLine") or "",
            "level": level, "mods": mod_lines(item),
            "hours": hours_since(row["listing"].get("indexed")), "instant": row["listing"].get("fee") is not None,
        }

    def listings(self, found, skip_account=""):
        rows = [self.listing(r) for r in self.fetch(found)]
        return [r for r in rows if r["chaos"] and r["account"] != skip_account]

    # --- reading items -------------------------------------------------------

    def stats(self):
        """Look-up from stat wording to trade ids, for exact and loose wording."""
        if "stats" not in self.__dict__.get("ready", {}):
            exact, loose = defaultdict(list), defaultdict(list)
            for group in self.data("stats"):
                for entry in group["entries"]:
                    text = clean(entry["text"])
                    local = text.endswith(" (Local)")
                    text = text.removesuffix(" (Local)")
                    real = [m == "#" for m in re.findall(rf"#|{NUMBER}", text)]
                    row = (group["id"], entry["id"], local, real)
                    exact[key_of(text)].append(row)
                    loose[singular(key_of(text))].append(row)
            self.ready = {"stats": (exact, loose)}
        return self.ready["stats"]

    def find_stat(self, line, domain, category):
        """(wording, [trade ids], value) for one line of an item, or None."""
        exact, loose = self.stats()
        sign = 1
        for text in (line, re.sub(r"\breduced\b", "increased", line), re.sub(r"\bless\b", "more", line)):
            sign = 1 if text == line else -1
            key = key_of(text)
            rows = exact.get(key) or loose.get(singular(key))
            if rows:
                break
        else:
            return None
        group = {"unique": "explicit"}.get(domain, domain)
        usable = [r for r in rows if r[0] == group] or [r for r in rows if r[0] == "explicit"]
        if not usable:
            return None
        wants_local = category.startswith("armour") and DEFENCE.match(key) or (
            category.startswith("weapon") and WEAPON_DAMAGE.match(key))
        usable = [r for r in usable if r[2] == bool(wants_local)] or usable
        ids = list(dict.fromkeys(r[1] for r in usable))[:2]
        if group in ("fractured", "crafted", "desecrated"):  # most comparable items have it as a normal stat
            ids += [r[1] for r in rows if r[0] == "explicit" and r[2] == usable[0][2]][:1]
        numbers = [float(n) for n in re.findall(NUMBER, text)]
        if re.search(r"\ban additional\b", text):
            numbers.append(1.0)
        real = usable[0][3]
        values = [n for n, counts in zip(numbers, real) if counts] if len(real) == len(numbers) else numbers
        return key, ids, sign * statistics.mean(values) if values else None

    def bases(self):
        if "bases" not in self.memory:
            names = {e["type"] for g in self.data("items") for e in g["entries"]}
            self.memory["bases"] = sorted(names, key=len, reverse=True)
        return self.memory["bases"]

    def parse(self, text):
        sections = [[ln.strip() for ln in part.splitlines() if ln.strip()]
                    for part in re.split(r"(?m)^-{4,}\s*$", text.replace("\r\n", "\n"))]
        sections = [part for part in sections if part] or [[]]
        head = sections[0]
        field = {k: v for k, v in (ln.split(": ", 1) for ln in head if ": " in ln)}
        names = [ln for ln in head if ": " not in ln]
        item = {
            "class": field.get("Item Class", ""), "rarity": field.get("Rarity", ""), "names": names,
            "corrupted": any(ln in ("Corrupted", "Twice Corrupted") for part in sections for ln in part), "props": {}, "mods": [],
        }
        item["category"] = category_of(item["class"])
        full = names[-1] if names else ""
        item["base"] = full if full in self.bases() else next(
            (b for b in self.bases() if re.search(rf"(?<!\w){re.escape(b)}(?!\w)", full)), full)
        after_level = False
        for section in sections[1:]:
            if section and section[0].startswith("Item Level:"):
                after_level = True
                continue
            if not after_level and not section[0].startswith("{"):
                for ln in section:
                    if ": " in ln and not ln.endswith(")") or "(augmented)" in ln or re.search(r"\((fire|cold|lightning|chaos)\)", ln):
                        name, _, value = ln.partition(": ")
                        item["props"][name] = value
            item["mods"] += self.parse_mods(section, item["category"])
        return item

    def parse_mods(self, section, category):
        mods, domain, tier, i = [], None, None, 0
        while i < len(section):
            line = section[i]
            header = re.match(r"\{ (.*?)(?:Modifier|Enhancement)", line)
            if header:
                words = header.group(1).lower().split()
                domain = next((w for w in words if w in (
                    "implicit", "unique", "fractured", "crafted", "desecrated", "enchant", "rune")), "explicit")
                shown = re.search(r"\(Tier: (\d+)\)", line)
                tier = int(shown[1]) if shown else None
                i += 1
                continue
            own = domain or "explicit"
            tag = re.search(r" \((implicit|rune|enchant|fractured|crafted|desecrated)\)$", line)
            if tag:
                own, line = tag.group(1), line[: tag.start()]
            line = re.sub(r"(?<=\d)\(-?[\d.]+(?:-{1,2}[\d.]+)?\)", "", line).split(" — ")[0]
            found = None
            if i + 1 < len(section) and not section[i + 1].startswith("{"):
                found = self.find_stat(f"{line} {section[i + 1]}", own, category)
                i += bool(found)
            found = found or self.find_stat(line, own, category)
            if found:
                mods.append({"domain": own, "key": found[0], "ids": found[1], "value": found[2], "tier": tier})
            i += 1
        return mods

    # --- pricing -------------------------------------------------------------

    def filters(self, item):
        """What a comparable item must be, before looking at its modifiers."""
        kind, equipment = {}, {}
        if item["category"]:
            kind["category"] = {"option": item["category"]}
        kind["rarity"] = {"option": "nonunique" if item["category"] else item["rarity"].lower()}
        props = item["props"]
        if item["category"].startswith("weapon") and item["category"] not in CASTER:
            speed = float((re.search(NUMBER, props.get("Attacks per Second", "")) or ["0"])[0])
            hits = [sum(map(float, pair)) / 2 for name, value in props.items() if name.endswith("Damage")
                    for pair in re.findall(r"(\d+)-(\d+)", value.replace(",", ""))]
            if speed and hits:
                equipment["dps"] = {"min": round(sum(hits) * speed * 0.9)}
        elif item["category"].startswith("armour"):
            for name, short in (("Armour", "ar"), ("Evasion Rating", "ev"), ("Energy Shield", "es")):
                value = re.search(r"\d+", props.get(name, "").replace(",", ""))
                if value:
                    equipment[short] = {"min": round(int(value[0]) * 0.7)}
        out = {"type_filters": {"filters": kind}}
        if equipment:
            out["equipment_filters"] = {"filters": equipment}
        return out

    def wanted(self, item):
        """(must have, compared) stat filters for a magic or rare item."""
        totals, resist = {}, 0
        for mod in item["mods"]:
            key, value = mod["key"], mod["value"]
            if ELEMENTAL_RES.match(key) or key == "#% to all elemental resistances":
                resist += value * (3 if "all" in key else 2 if " and " in key else 1)
                continue
            if mod["domain"] in ("implicit", "rune", "enchant") or JUNK.search(key):
                continue
            if item["category"].startswith("armour") and DEFENCE.match(key):
                continue  # already in the armour, evasion and energy shield filters
            if item["category"].startswith("weapon") and item["category"] not in CASTER and WEAPON_DAMAGE.match(key):
                continue  # already in the damage per second filter
            same = totals.setdefault(tuple(mod["ids"]), {"key": key, "value": None, "tier": mod["tier"]})
            same["tier"] = min(same["tier"], mod["tier"]) if same["tier"] and mod["tier"] else None
            if value is not None:
                same["value"] = (same["value"] or 0) + value
        must, compared, filler = [], [], []
        for ids, stat in totals.items():
            value, limit = stat["value"], {}
            is_key = bool(KEY.search(stat["key"]))
            weak = stat["tier"] >= WEAK_TIER if stat["tier"] else (value or 0) < WEAK_BELOW.get(stat["key"], 0)
            if weak and not is_key:
                continue  # asking for junk rolls would only find luxury items that happen to have them too
            if value is not None:
                edge = value if is_key else round(value * 0.85, 2)
                limit = {"value": {"min": edge} if value >= 0 else {"max": edge}}
            group = must if is_key else filler if FILLER.search(stat["key"]) else compared
            group.append([{"id": i, **limit} for i in ids])
        if resist >= 25:
            compared.append([{"id": PSEUDO_RES, "value": {"min": round(resist * 0.85)}}])
        while filler and len(must) + len(compared) < 3:
            compared.append(filler.pop(0))
        return must, compared

    def price(self, text, skip_account=""):
        """{"each": chaos} for stackables, else {"levels": [...]} from closest to loosest match."""
        rarity = re.search(r"(?m)^Rarity: (\w+)\s*\n(?!-{4,})(.+)$", text.replace("\r\n", "\n"))
        if not rarity:
            raise TradeError("Can't read this item")
        if rarity[1] == "Currency":  # needs nothing from the trade site
            each = self.stackable(rarity[2].strip())
            if each:
                size = re.search(r"Stack Size: (\d[\d,.]*)/", text)
                return {"each": each, "count": int(re.sub(r"\D", "", size[1])) if size else 1}
        if rarity[1] == "Quest":
            raise TradeError("Quest items can't be sold")
        item = self.parse(text)
        if item["rarity"] == "Gem":
            query = {"type": item["base"], "filters": {}}
            level = re.search(r"(?m)^Level: (\d+)", text)
            if level:
                query["filters"] = {"misc_filters": {"filters": {"gem_level": {"min": int(level[1])}}}}
            return {"levels": [self.level(query, "Same gem", skip_account)], "exact": True}
        if item["rarity"] in ("Unique", "Currency", "Normal") or not item["category"] and not item["mods"]:
            query = {"type": item["base"], "filters": {}}
            if item["rarity"] == "Unique":
                query["name"] = item["names"][0]
            if item["rarity"] != "Currency":
                query["filters"] = {
                    "type_filters": {"filters": {"rarity": {"option": item["rarity"].lower()}}},
                    "misc_filters": {"filters": {"corrupted": {"option": str(item["corrupted"]).lower()}}},
                }
            typical = None
            if item["rarity"] == "Unique" and not item["corrupted"]:
                try:
                    typical = self.typical_unique(item)
                except TradeError:
                    pass  # poe.ninja is only a shortcut
            if typical and typical["listed"] >= 20 and typical["typical"] < 0.7 * self.worth:
                return typical
            return {"levels": [self.level(query, "Same item", skip_account)], "exact": True}
        if item["class"] == "Waystones":
            query = {"type": item["base"], "filters": {"type_filters": {"filters": {
                "rarity": {"option": item["rarity"].lower()}}}}}
            return {"levels": [self.level(query, "Same tier", skip_account)], "exact": True}

        model = self.model_price(text)
        if model and max([model["chaos"], *sorted(p for p, _ in model["similar"])[:3][-1:]]) < 0.35 * self.worth:
            return {"model": model, "levels": [], "exact": False}  # junk by a wide margin, keep the trade search

        must, compared = self.wanted(item)
        base = {"filters": self.filters(item)}
        if not item["category"] or item["category"] == "jewel":
            base["type"] = item["base"]
        groups = [self.group(alternatives, 1) for alternatives in must]
        levels, total = [], len(compared)
        if (item["category"].startswith("weapon") or item["category"] == "armour.quiver") and item["base"] in self.bases():
            # The type of a weapon or quiver decides much of its price, so compare with the same type first.
            need = total
            stats = groups + ([self.group([f for alt in compared for f in alt], need)] if need else [])
            label = f"Same type, {need + len(must)} of {total + len(must)} stats match"
            levels.append(self.level({**base, "type": item["base"], "stats": stats}, label, skip_account))
            found = levels[0]["listings"]
            if len(found) >= 3 and (settled(levels[0], self.worth) or need < 2):
                return {"levels": levels, "exact": False, "model": model}
            if len(found) >= 3:
                stats = groups + [self.group([f for alt in compared for f in alt], need - 1)]
                label = f"Same type, {need - 1 + len(must)} of {total + len(must)} stats match"
                levels.append(self.level({**base, "type": item["base"], "stats": stats}, label, skip_account))
                return {"levels": levels, "exact": False, "model": model}
        floor = max(total - 2, 1 if must or total < 3 else 2)
        start = total
        for need in range(start, floor - 1, -1) if total else [0]:
            stats = groups + ([self.group([f for alt in compared for f in alt], need)] if need else [])
            label = f"{need + len(must)} of {total + len(must)} stats match"
            levels.append(self.level({**base, "stats": stats}, label, skip_account))
            prices = sorted(x["chaos"] for x in levels[-1]["listings"])
            if len(prices) < 3:
                continue
            # Few exact matches mean picky sellers, so a price that matters gets checked one step wider.
            if settled(levels[-1], self.worth) or len(levels) > 1:
                break
        return {"levels": levels, "exact": False, "model": model}

    @staticmethod
    def group(filters, need):
        return {"type": "count", "value": {"min": need}, "filters": filters}

    def level(self, query, label, skip_account):
        found = self.search(query)
        rows = self.listings(found, skip_account) if found["result"] else []
        return {"label": label, "total": found["total"], "listings": rows}

    def shop(self, account):
        """Everything an account has listed, as (game text, listing)."""
        query = {"filters": {"trade_filters": {"filters": {"account": {"input": account}}}}}
        return [(game_text(row["item"]), self.listing(row)) for row in self.fetch(self.search(query, "desc", "any"), 100)]


def hours_since(stamp):
    try:
        return max(0.0, (time.time() - calendar.timegm(time.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ"))) / 3600)
    except (TypeError, ValueError):
        return 0.0


def ceiling(listings):
    """The most an item can be worth when these comparable ones are for sale, in chaos.

    Anyone can buy an instant buyout at once. One that is as good and still there after an hour shows
    that nobody pays more. Listings that need a message to the seller can be bait, so they count last.
    """
    instant = [x for x in listings if x["instant"]]
    proven = [x for x in instant if x["hours"] >= 1]
    prices = sorted(x["chaos"] for x in (proven or instant or listings))
    # One seller far below the rest may just want it gone, so let the second one count a little.
    return prices[0] ** 0.7 * prices[1] ** 0.3 if len(prices) > 1 else prices[0]


def settled(level, worth):
    """True when a search already says enough: junk, plenty of listings, or sellers who agree on the price."""
    prices = sorted(x["chaos"] for x in level["listings"])
    return ceiling(level["listings"]) < worth or level["total"] >= 150 or prices[2] <= 1.5 * prices[0]


def category_of(item_class):
    name = item_class.lower().replace("-handed", " hand").strip()
    return CATEGORIES.get(name) or CATEGORIES.get(name.removesuffix("s")) or ""


def mod_lines(item, tagged=False):
    """Readable modifier lines from a trade site item."""
    lines = []
    for kind in ("implicit", "enchant", "rune", "fractured", "explicit", "desecrated", "crafted"):
        for mod in item.get(f"{kind}Mods") or []:
            text = clean(mod["description"] if isinstance(mod, dict) else mod).replace("\n", " ")
            lines.append(f"{text} ({kind})" if kind != "explicit" and (tagged or kind == "implicit") else text)
    return lines


def game_text(item):
    """Rebuild the text the game would copy, so shop items are priced the same way."""
    props = []
    kind = ""
    for prop in item.get("properties") or []:
        values = ", ".join(str(v[0]) for v in prop.get("values") or [])
        if values:
            props.append(f"{clean(prop['name'])}: {values}")
        elif not kind:
            kind = clean(prop["name"])
    head = [f"Item Class: {kind}", f"Rarity: {item.get('rarity') or 'Rare'}"]
    head += [n for n in (item.get("name"), item.get("typeLine") or item.get("baseType")) if n]
    parts = [head, props, [f"Item Level: {item.get('ilvl', 0)}"]]
    for kind in ("implicit", "enchant", "rune", "fractured", "explicit", "desecrated", "crafted"):
        lines = []
        for mod in item.get(f"{kind}Mods") or []:
            tiers = re.findall(r"\d+", " ".join(str(m.get("tier") or "") for m in mod.get("mods") or [])) if isinstance(mod, dict) else []
            lines.append(f"{{ {'' if kind == 'explicit' else kind.title() + ' '}Modifier" + (f" (Tier: {min(map(int, tiers))})" if tiers else "") + " }")
            lines.append(clean(mod["description"] if isinstance(mod, dict) else mod).replace("\n", " "))
        parts.append(lines)
    parts.append(["Corrupted"] if item.get("corrupted") else [])
    parts.append(["Unidentified"] if item.get("identified") is False else [])
    return "\n--------\n".join("\n".join(p) for p in parts if p)
