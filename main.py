"""Online Set, in the classic four attributes or with a fifth (orientation).

All of a game's state lives in one dict, held in memory and saved as JSON to
SQLite after every change, so a restart picks games up where they were.
"""

import asyncio
import hashlib
import json
import random
import sqlite3
import string
import time
import uuid
from contextlib import contextmanager
from itertools import combinations
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

PREFIX = "/set"

app = FastAPI()
templates = Jinja2Templates(directory="templates")
templates.env.globals["prefix"] = PREFIX
app.mount(f"{PREFIX}/static", StaticFiles(directory="static"), name="static")

# Pages link to static files as style.css?v=<hash of the static files>, so a
# deploy that changes them changes the links, and browsers can't go on using
# old copies alongside new pages.
templates.env.globals["v"] = hashlib.sha1(b"".join(
    f.read_bytes() for f in sorted(Path("static").iterdir()) if f.is_file()
)).hexdigest()[:10]


@app.middleware("http")
async def no_store(request: Request, call_next):
    """Pages and game state must never come from a browser's cache: a phone
    showing a saved copy shows an old table, or old code."""
    response = await call_next(request)
    if "/static/" not in request.url.path:
        response.headers["Cache-Control"] = "no-store"
    return response

DB_PATH = "set_game.db"

# A player counts as present (for the "no sets" vote) with an open WebSocket,
# or if their page polled within this many seconds.
PRESENCE_SECONDS = 12

# Each deck is dealt and laid out in groups: twos for 27 cards, threes for
# 81, fours for 243. The table has that many cards per column on a wide
# screen and per row on a phone, and No sets deals one more group.
DECKS = {
    3: {"start": 8, "group": 2},
    4: {"start": 12, "group": 3},
    5: {"start": 20, "group": 4},
}


def group_size(game: dict) -> int:
    return DECKS[game["dims"]]["group"]

# After a set is found, every page shows it for SHOW_SECONDS, fades it out,
# slides any cards that move into the empty spaces, then turns over the new
# cards. templates/game.html has the same values. Nobody can call Set until
# that's over.
SHOW_SECONDS = 1.5
CLEAR_SECONDS = 0.2
MOVE_SECONDS = 0.5      # only if cards move
DEAL_SECONDS = 0.3      # only if there are new cards


def settle_seconds(moved: bool, dealt: bool) -> float:
    return (SHOW_SECONDS + CLEAR_SECONDS + (MOVE_SECONDS if moved else 0)
            + (DEAL_SECONDS if dealt else 0))


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ── Set logic ──────────────────────────────────────────────────────────────────
# A card is an integer 0 .. 3**dims - 1; its base-3 digits are its attributes,
# in the order number, color, shading, shape, orientation.

def digits(card: int, dims: int) -> list[int]:
    return [(card // 3**k) % 3 for k in range(dims)]


def is_set(cards: list[int], dims: int) -> bool:
    if len(cards) != 3 or len(set(cards)) != 3:
        return False
    ds = [digits(c, dims) for c in cards]
    return all(sum(d[k] for d in ds) % 3 == 0 for k in range(dims))


def third_card(a: int, b: int, dims: int) -> int:
    da, db = digits(a, dims), digits(b, dims)
    return sum(((-(x + y)) % 3) * 3**k for k, (x, y) in enumerate(zip(da, db)))


def find_set(board: list[int], dims: int) -> list[int] | None:
    on_board = set(board)
    for a, b in combinations(board, 2):
        c = third_card(a, b, dims)
        if c in on_board:
            return [a, b, c]
    return None


# ── Storage ────────────────────────────────────────────────────────────────────

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS games (
                id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                updated REAL NOT NULL
            )
        """)


games: dict[str, dict] = {}


def save(game: dict):
    game["version"] += 1
    with get_db() as db:
        db.execute(
            "INSERT OR REPLACE INTO games (id, state, updated) VALUES (?, ?, ?)",
            (game["id"], json.dumps(game), time.time()),
        )


def load(game_id: str) -> dict | None:
    game_id = game_id.strip().upper()
    if game_id in games:
        return games[game_id]
    with get_db() as db:
        row = db.execute("SELECT state FROM games WHERE id = ?", (game_id,)).fetchone()
    if not row:
        return None
    game = json.loads(row[0])
    for p in game["players"]:          # games saved before misses were counted apart
        if "misses" not in p:
            p["misses"] = p.pop("penalties", 0)
    game.setdefault("settle_until", 0)
    game.setdefault("auto_deal", False)
    games[game_id] = game
    return game


def require_game(game_id: str) -> dict:
    game = load(game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return game


def make_code(length=5) -> str:
    while True:
        code = "".join(random.choices(string.ascii_uppercase, k=length))
        if not load(code):
            return code


def find_player(game: dict, pid: int) -> dict:
    for p in game["players"]:
        if p["id"] == pid:
            return p
    raise HTTPException(status_code=404, detail="Player not found")


# ── Connections ────────────────────────────────────────────────────────────────

connections: dict[str, dict[int, WebSocket]] = {}
last_seen: dict[str, dict[int, float]] = {}
background_tasks: set[asyncio.Task] = set()


def touch(game_id: str, pid: int):
    last_seen.setdefault(game_id, {})[pid] = time.time()


def present_pids(game: dict) -> set[int]:
    now = time.time()
    ws = connections.get(game["id"], {})
    seen = last_seen.get(game["id"], {})
    pids = {p["id"] for p in game["players"]
            if p["id"] in ws or now - seen.get(p["id"], 0) < PRESENCE_SECONDS}
    return pids or {p["id"] for p in game["players"]}


def public_state(game: dict) -> dict:
    present = present_pids(game)
    claim = game["claim"]
    return {
        "id": game["id"],
        "status": game["status"],
        "dims": game["dims"],
        "start_cards": game["start_cards"],
        "group": group_size(game),
        "claim_seconds": game["claim_seconds"],
        "penalty": game["penalty"],
        "auto_deal": game["auto_deal"],
        "host": game["host"],
        "board": game["board"],
        "deck_count": len(game["deck"]),
        "players": [
            {
                "id": p["id"],
                "name": p["name"],
                "sets": p["sets"],
                "misses": p["misses"],
                "score": score(game, p),
                "present": p["id"] in present,
                "no_sets": p["id"] in game["no_sets"],
            }
            for p in game["players"]
        ],
        "claim": None if not claim else {
            "pid": claim["pid"],
            "deadline": claim["deadline"],
            "selected": claim["selected"],
        },
        "no_sets": game["no_sets"],
        "voters_needed": len(present),
        "settle_until": game["settle_until"],
        "event": game["event"],
        "version": game["version"],
        "server_time": time.time(),
    }


def score(game: dict, player: dict) -> int:
    return player["sets"] - (player["misses"] if game["penalty"] else 0)


async def broadcast(game: dict):
    message = {"type": "state", "state": public_state(game)}
    dead = []
    for pid, ws in list(connections.get(game["id"], {}).items()):
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(pid)
    for pid in dead:
        connections.get(game["id"], {}).pop(pid, None)


# ── Game actions (synchronous: no awaits, so no interleaving) ──────────────────

def set_event(game: dict, kind: str, text: str, pid: int | None = None,
              cards: list[int] | None = None):
    game["event"] = {
        "seq": (game["event"] or {}).get("seq", 0) + 1,
        "kind": kind,
        "text": text,
        "pid": pid,
        "cards": cards or [],
        "at": time.time(),
    }


def board_changed(game: dict):
    """Clear the votes and end the game if the deck is out and no set is left."""
    game["no_sets"] = []
    if not game["deck"] and not find_set(game["board"], game["dims"]):
        game["status"] = "complete"
        game["claim"] = None
        log(f"game={game['id']} complete")


def deal_group(game: dict) -> int:
    """Add one more group of cards to the table; returns how many were dealt."""
    n = min(group_size(game), len(game["deck"]))
    game["board"] += [game["deck"].pop() for _ in range(n)]
    board_changed(game)
    return n


def deal_until_set(game: dict) -> int:
    """Add groups until there's a set or the deck is out; returns the cards dealt."""
    n = 0
    while game["deck"] and not find_set(game["board"], game["dims"]):
        n += deal_group(game)
    return n


def deal(game: dict):
    game["deck"] = list(range(3 ** game["dims"]))
    random.shuffle(game["deck"])
    n = game["start_cards"]
    game["board"], game["deck"] = game["deck"][:n], game["deck"][n:]
    board_changed(game)
    if game["auto_deal"]:
        deal_until_set(game)


def collect(game: dict, cards: list[int]):
    """Take a found set off the board, moving as few cards as possible.

    Up to the starting count, new cards from the deck go in the empty spaces.
    Any spaces still empty (extra cards were out, or the deck ran low) are
    filled with the last cards on the board, which sit at the right on a wide
    screen and at the bottom on a phone, and the board gets shorter.
    """
    board = [None if c in cards else c for c in game["board"]]
    holes = [i for i, c in enumerate(board) if c is None]
    refill = max(0, game["start_cards"] - (len(board) - len(holes)))
    dealt = min(refill, len(holes), len(game["deck"]))
    for i in holes[:dealt]:
        board[i] = game["deck"].pop()
    length = sum(c is not None for c in board)
    holes = [i for i in range(length) if board[i] is None]
    movers = [i for i in range(length, len(board)) if board[i] is not None]
    for hole, mover in zip(holes, movers):
        board[hole] = board[mover]
    game["board"] = board[:length]
    game["settle_until"] = time.time() + settle_seconds(bool(movers), dealt > 0)
    board_changed(game)


def fail_claim(game: dict, kind: str, text: str, cards: list[int] | None = None):
    player = find_player(game, game["claim"]["pid"])
    player["misses"] += 1
    set_event(game, kind, text, player["id"], cards)
    game["claim"] = None


def expire_claim_if_due(game: dict) -> bool:
    claim = game["claim"]
    if claim and time.time() >= claim["deadline"]:
        name = find_player(game, claim["pid"])["name"]
        fail_claim(game, "timeout", f"{name} ran out of time", claim["selected"])
        return True
    return False


def auto_deal_if_due(game: dict) -> bool:
    """If the host chose it, deal more cards when the table has no set, once
    the last found set has been shown and replaced."""
    if not game["auto_deal"] or game["claim"] or time.time() < game["settle_until"]:
        return False
    n = deal_until_set(game)
    if n:
        set_event(game, "deal", f"No set: {n} more card{'s' if n != 1 else ''}")
    return n > 0


def check_votes(game: dict) -> bool:
    """Deal another group of cards once everyone present has said there's no set."""
    if game["status"] != "active" or game["claim"] or not game["no_sets"]:
        return False
    if not present_pids(game) <= set(game["no_sets"]):
        return False
    if game["deck"]:
        n = deal_group(game)
        set_event(game, "deal", f"{n} more card{'s' if n != 1 else ''}")
    else:
        # The game would have ended if no set were left, so there is one.
        game["no_sets"] = []
        set_event(game, "still", "The deck is empty, but there's still a set on the table")
    return True


async def refresh(game: dict):
    """Resolve anything that came due on its own (a timeout, an
    automatic deal, a departed voter)."""
    if game["status"] != "active":
        return
    changed = expire_claim_if_due(game)
    changed = auto_deal_if_due(game) or changed
    changed = check_votes(game) or changed
    if changed:
        save(game)
        await broadcast(game)


async def claim_timer(game_id: str, claim_id: str, seconds: float):
    await asyncio.sleep(seconds + 0.05)
    game = load(game_id)
    if game and game["claim"] and game["claim"]["id"] == claim_id:
        await refresh(game)


async def settle_timer(game_id: str, seconds: float):
    await asyncio.sleep(seconds + 0.05)
    game = load(game_id)
    if game:
        await refresh(game)


def run_in_background(coro):
    task = asyncio.create_task(coro)
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)


# ── Pages ──────────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    init_db()
    log("Server started")


@app.get(PREFIX, response_class=HTMLResponse)
@app.get(f"{PREFIX}/", response_class=HTMLResponse)
async def index(request: Request, error: str = ""):
    return templates.TemplateResponse("index.html", {"request": request, "error": error})


@app.get(f"{PREFIX}/how-to-play", response_class=HTMLResponse)
async def how_to_play(request: Request):
    return templates.TemplateResponse("how_to_play.html", {"request": request})


@app.post(f"{PREFIX}/games/create")
async def create_game(
    name: str = Form(...),
    dims: int = Form(5),
    claim_seconds: int = Form(15),
    penalty: str = Form(""),
    auto_deal: str = Form(""),
):
    dims = dims if dims in DECKS else 5
    start = DECKS[dims]["start"]
    game = {
        "id": make_code(),
        "status": "waiting",
        "dims": dims,
        "start_cards": start,
        "claim_seconds": max(5, min(60, claim_seconds)),
        "penalty": bool(penalty),
        "auto_deal": bool(auto_deal),
        "players": [{"id": 1, "name": name.strip()[:30] or "Host",
                     "sets": 0, "misses": 0}],
        "host": 1,
        "deck": [],
        "board": [],
        "claim": None,
        "no_sets": [],
        "event": None,
        "settle_until": 0,
        "version": 0,
        "created": time.time(),
    }
    games[game["id"]] = game
    save(game)
    log(f"game={game['id']} created by {name!r}: {dims} attributes, {start} cards")
    return RedirectResponse(f"{PREFIX}/lobby/{game['id']}?pid=1", status_code=303)


@app.post(f"{PREFIX}/games/join")
async def join_game(game_id: str = Form(...), name: str = Form(...)):
    game = load(game_id)
    code = game_id.strip().upper()
    if not game:
        return RedirectResponse(f"{PREFIX}/?error=Game+{code}+not+found", status_code=303)
    if game["status"] == "complete":
        return RedirectResponse(f"{PREFIX}/?error=Game+{code}+is+over", status_code=303)
    pid = max(p["id"] for p in game["players"]) + 1
    game["players"].append({"id": pid, "name": name.strip()[:30] or f"Player {pid}",
                            "sets": 0, "misses": 0})
    save(game)
    await broadcast(game)
    log(f"game={game['id']} joined by {name!r} (pid={pid})")
    page = "lobby" if game["status"] == "waiting" else "game"
    return RedirectResponse(f"{PREFIX}/{page}/{game['id']}?pid={pid}", status_code=303)


@app.get(f"{PREFIX}/lobby/{{game_id}}", response_class=HTMLResponse)
async def lobby(request: Request, game_id: str, pid: int):
    game = require_game(game_id)
    if game["status"] != "waiting":
        return RedirectResponse(f"{PREFIX}/game/{game['id']}?pid={pid}")
    player = find_player(game, pid)
    return templates.TemplateResponse("lobby.html", {
        "request": request, "game": game, "player": player,
        "is_host": pid == game["host"],
    })


@app.post(f"{PREFIX}/games/{{game_id}}/start")
async def start_game(game_id: str, pid: int = Form(...)):
    game = require_game(game_id)
    if pid != game["host"]:
        raise HTTPException(status_code=403)
    if game["status"] == "waiting":
        game["status"] = "active"
        deal(game)
        set_event(game, "start", "Game on!")
        save(game)
        await broadcast(game)
        log(f"game={game['id']} started with {len(game['players'])} players")
    return RedirectResponse(f"{PREFIX}/game/{game['id']}?pid={pid}", status_code=303)


@app.get(f"{PREFIX}/game/{{game_id}}", response_class=HTMLResponse)
async def game_page(request: Request, game_id: str, pid: int):
    game = require_game(game_id)
    if game["status"] == "waiting":
        return RedirectResponse(f"{PREFIX}/lobby/{game['id']}?pid={pid}")
    player = find_player(game, pid)
    return templates.TemplateResponse("game.html", {
        "request": request, "game": game, "player": player,
    })


# ── API ────────────────────────────────────────────────────────────────────────

class PidBody(BaseModel):
    pid: int


class SelectBody(BaseModel):
    pid: int
    cards: list[int]


class VoteBody(BaseModel):
    pid: int
    on: bool


@app.get(f"{PREFIX}/api/game/{{game_id}}/state")
async def get_state(game_id: str, pid: int = 0):
    game = require_game(game_id)
    if pid:
        touch(game["id"], pid)
    await refresh(game)
    return JSONResponse(public_state(game))


@app.post(f"{PREFIX}/api/game/{{game_id}}/claim")
async def claim(game_id: str, body: PidBody):
    game = require_game(game_id)
    player = find_player(game, body.pid)
    touch(game["id"], body.pid)
    await refresh(game)
    if game["status"] != "active":
        return JSONResponse({"ok": False, "reason": "The game isn't running"})
    if game["claim"]:
        other = find_player(game, game["claim"]["pid"])["name"]
        return JSONResponse({"ok": False, "reason": f"{other} called it first"})
    if time.time() < game["settle_until"]:
        return JSONResponse({"ok": False, "reason": "Wait for the new cards"})
    seconds = game["claim_seconds"]
    game["claim"] = {"id": uuid.uuid4().hex, "pid": body.pid,
                     "deadline": time.time() + seconds, "selected": []}
    set_event(game, "claim", f"{player['name']} called Set!", body.pid)
    save(game)
    run_in_background(claim_timer(game["id"], game["claim"]["id"], seconds))
    await broadcast(game)
    return JSONResponse({"ok": True, "state": public_state(game)})


@app.post(f"{PREFIX}/api/game/{{game_id}}/select")
async def select(game_id: str, body: SelectBody):
    game = require_game(game_id)
    player = find_player(game, body.pid)
    touch(game["id"], body.pid)
    await refresh(game)
    claim = game["claim"]
    if not claim or claim["pid"] != body.pid:
        return JSONResponse({"ok": False, "reason": "Your time ran out",
                             "state": public_state(game)})
    cards = []
    for c in body.cards:
        if c in game["board"] and c not in cards:
            cards.append(c)
    claim["selected"] = cards[:3]
    result = "selecting"
    if len(cards) >= 3:
        cards = cards[:3]
        if is_set(cards, game["dims"]):
            player["sets"] += 1
            game["claim"] = None
            set_event(game, "found", f"{player['name']} found a set", body.pid, cards)
            collect(game, cards)
            if game["auto_deal"]:
                run_in_background(settle_timer(
                    game["id"], max(0, game["settle_until"] - time.time())))
            result = "found"
        else:
            fail_claim(game, "fail", f"{player['name']}: not a set", cards)
            result = "fail"
    save(game)
    await broadcast(game)
    return JSONResponse({"ok": True, "result": result, "state": public_state(game)})


@app.post(f"{PREFIX}/api/game/{{game_id}}/nosets")
async def no_sets(game_id: str, body: VoteBody):
    game = require_game(game_id)
    find_player(game, body.pid)
    touch(game["id"], body.pid)
    await refresh(game)
    if game["status"] == "active":
        votes = set(game["no_sets"])
        if body.on:
            votes.add(body.pid)
        else:
            votes.discard(body.pid)
        game["no_sets"] = sorted(votes)
        check_votes(game)
        save(game)
        await broadcast(game)
    return JSONResponse({"ok": True, "state": public_state(game)})


# ── WebSocket (pushes only; actions go through the API) ────────────────────────

@app.websocket(f"{PREFIX}/ws/{{game_id}}/{{pid}}")
async def websocket_endpoint(ws: WebSocket, game_id: str, pid: int):
    game = load(game_id)
    if not game:
        await ws.close()
        return
    await ws.accept()
    connections.setdefault(game["id"], {})[pid] = ws
    touch(game["id"], pid)
    await broadcast(game)
    try:
        while True:
            await ws.receive_text()   # keepalive pings from the page
            touch(game["id"], pid)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        log(f"WS error game={game['id']} pid={pid}: {e}")
    finally:
        if connections.get(game["id"], {}).get(pid) is ws:
            connections[game["id"]].pop(pid, None)
        last_seen.get(game["id"], {}).pop(pid, None)
        await refresh(game)      # a departed player may have been the last vote
        await broadcast(game)
