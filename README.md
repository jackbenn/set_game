# Set

The card game Set, online for any number of players, in the classic
four-attribute deck (81 cards) or a five-attribute deck (243 cards) whose fifth
attribute is the orientation of the symbols.

Live at <https://bennetto.com/set/>.

## Getting started

### Setup

Python 3.9 or later; the deployed image runs 3.11.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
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
.venv/bin/pytest
```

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
lowest first, are number, color, shading, shape and orientation. Three cards
are a set when every digit sums to 0 mod 3. Orientation rotates the whole group
of symbols by 0°, 60° or 120°.

### Play

- **Calling Set:** one player at a time holds the claim, for the host's chosen
  number of seconds (default 15). Their picks are shown to everyone. A third
  pick is checked at once: a set scores, a non-set ends the claim, and so does
  running out of time. If the host turns on the penalty (it's off by
  default), a miss costs a point.
- **Dealing:** the starting deal is 12 cards for 81, 18 for 243. A found set
  is replaced from the deck, in the same spaces, unless more than the starting
  number of cards are out (or the deck runs short). Then the last cards on the
  table move into the empty spaces and the table gets smaller. On a wide screen
  the table is three rows filled a column at a time, so those cards come from
  the right; on a phone it's rows of four, so they come from the bottom.
- **Showing a set:** every page shows a found set for 1.5 seconds, the same as
  a miss, then the empty spaces for 0.4 seconds, with any cards about to move
  highlighted, then the new cards. Nobody can call Set until that's over.
  `SHOW_SECONDS` and `GAP_SECONDS` in `main.py` and `SHOW` and `GAP` in
  `templates/game.html` must match.
- **Misses** are counted whether or not the penalty is on, and shown at the
  end; the penalty only decides whether they come off the score.
- **No sets:** each player can toggle it. Once every player who is present has
  (an open WebSocket, or a poll within the last 12 seconds), three cards are
  dealt and the votes clear. Votes also clear whenever the board changes.
- **End:** the game ends as soon as the deck is empty and no set is left.
- Players can join a game in progress.

18 cards for the 243-card deck gives about the same chance of no set showing
as 12 cards does in the 81-card game (roughly 2–3%, by simulation); 12 cards
of 243 have no set about 38% of the time.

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
