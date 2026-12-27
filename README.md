# Set

The card game Set, online for any number of players, in the classic
four-attribute deck (81 cards), a five-attribute deck (243 cards) whose fifth
attribute is the orientation of the symbols, or a simple three-attribute deck
(27 cards) without shading.

Live at <https://bennetto.com/set/>.

## Getting started

### Setup

Python 3.9 or later; the deployed image runs 3.11, which `.python-version`
pins. With [uv](https://docs.astral.sh/uv/):

```bash
uv venv && uv pip install -r requirements-dev.txt
```

Without uv, name a Python 3.11 (`python3.11`) in place of `python3` if yours
is another version:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

### Run

```bash
.venv/bin/uvicorn main:app --reload
```

Then open <http://localhost:8000/set/>. Every route is under `/set`, so
`http://localhost:8000/` is a 404. To play with more than one player, open the
game in a second browser window and join with the code.

### Test

```bash
.venv/bin/python -m pytest
```

Through `python -m`, so the repo root is on the path and the tests can import
`main`.

### Not in this repo

Nothing is needed from outside. The SQLite database, `set_game.db`, is created
in the current directory on first start and is ignored by git; delete it to
start afresh.

The deployment lives in `bennetto-infra`, of which this repo is a submodule:
`docker/set-game.Dockerfile` builds it, the database sits in the
`set_game_data` volume, and nginx proxies `/set/` to it. Deploy through that
repo, not from here.

## How it works

### Stack

- **Backend:** FastAPI (`main.py`). Each game is one dict, kept in memory and
  saved whole as JSON to SQLite after every change, so a restart resumes games
  where they were.
- **Templates:** Jinja2 (`templates/`), with plain JavaScript in the pages
- **Cards:** drawn in the browser as SVG by `static/cards.js`
- **Caching:** pages and the API are sent with `Cache-Control: no-store`, so
  a phone never shows a saved copy. Static files are linked as
  `style.css?v=<hash of static/>`, so each deploy that changes them gets new
  links.
- **Realtime:** a WebSocket at `/set/ws/{code}/{pid}` pushes the full game
  state after every change; pages also poll `/set/api/game/{code}/state` every
  3 seconds as a fallback. Actions are POSTs to the API.

### Cards

A card is an integer from 0 to 3^d − 1, for d attributes. Its base-3 digits,
lowest first, are number, color, shading, shape and orientation, except in the
three-attribute deck, where they are number, color and shape, and every symbol
is solid (only `static/cards.js` needs to know). Three cards
are a set when every digit sums to 0 mod 3. Orientation rotates the whole group
of symbols by 0°, 60° or 120°.

### Play

- **Calling Set:** one player at a time holds the claim, for the host's chosen
  number of seconds (default 15). Their picks are shown to everyone. A third
  pick is checked at once: a set scores, a non-set ends the claim, and so does
  running out of time. If the host turns on the penalty (it's off by
  default), a miss costs a point.
- **Dealing:** cards come in groups, two at a time for 27 cards, three for
  81 and four for 243 (`DECKS` in `main.py`). The deal is 8 cards for 27, 12
  for 81 and 20 for 243, fixed for each deck. On a wide screen the table has
  one row per card of a group, filled a column at a time; on a phone it has a
  group per row, filled across. The two are the same arrangement turned 90°, a computer's columns
  being a phone's rows. A found set is replaced from the deck, in the same
  spaces, unless more than the starting number of cards are out (or the deck
  runs short). Then the last cards on the table move into the empty spaces and
  the table gets smaller, so those cards come from the right on a computer and
  from the bottom on a phone.
- **Showing a set:** every page shows a found set for 1.5 seconds, the same as
  a miss. Then one thing changes at a time, so the cards you remember are easy
  to keep track of: the set fades out (0.2 seconds), any cards that move slide
  into the empty spaces (0.5), and new cards turn over (0.3). New cards glow
  for about 3 seconds. Nobody can call Set until the new cards are over, but
  can while they glow. `SHOW_SECONDS`, `CLEAR_SECONDS`, `MOVE_SECONDS` and
  `DEAL_SECONDS` in `main.py` and `SHOW`, `CLEAR`, `MOVE` and `DEAL` in
  `templates/game.html` must match.
- **Cards that stay don't move:** on a wide screen, the table's left edge and
  card size leave room for one column more than the starting deal, so adding or
  losing it shifts nothing. If more columns are out than fit, all the cards
  slide or shrink together. On a phone, extra cards only add rows.
- **Misses** are counted whether or not the penalty is on, and shown at the
  end; the penalty only decides whether they come off the score.
- **No sets:** each player can toggle it. Once every player who is present has
  (an open WebSocket, or a poll within the last 12 seconds), one more group is
  dealt (two, three or four cards) and the votes clear. Votes also clear
  whenever the board changes. When someone votes, everyone else's background
  pulses blue twice and the status bar says who it was.
- **Automatic dealing:** a host setting, off by default. Whenever the table has
  no set, groups are dealt until it has one or the deck is out: at the start as
  part of the deal, and after a found set once it has been shown and replaced.
  There is then always a set, so the No sets button becomes "Deal more", with
  the same vote, for when nobody can find it.
- **End:** the game ends as soon as the deck is empty and no set is left.
- Players can join a game in progress.

With 20 cards of 243 there is no set about 0.4% of the time, against roughly
2–3% for 12 cards of 81 (by simulation; 18 cards of 243 is 2.4%, 12 of 243 is
38%). More cards out make a set likelier to be there but harder to spot, and
20 keeps that from getting tiring. In the 27-card deck, 8 cards have no set
2.8% of the time (counted exactly), 9 cards 0.04%, and any 10 always have one.

### API

```
GET  /set/api/game/{code}/state?pid=N   the full public state
POST /set/api/game/{code}/claim         {pid}
POST /set/api/game/{code}/select        {pid, cards: [...]}   (the whole selection)
POST /set/api/game/{code}/nosets        {pid, on}
```

### Pages

```
/set/                     create or join a game
/set/how-to-play          the rules
/set/lobby/{code}?pid=N   waiting room
/set/game/{code}?pid=N    the table
```

Player ids are numbered per game and carried in the URL, as in
taking_the_story: anyone with a game's link and a pid can act as that player.
