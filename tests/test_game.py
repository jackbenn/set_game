import re

import pytest
from fastapi.testclient import TestClient

import main
from main import find_set, is_set, third_card


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "settle_seconds", lambda moved, dealt: 0)
    main.games.clear()
    main.init_db()
    return TestClient(main.app)


def start_game(client, dims=5, players=("Alice", "Bob"), penalty=True, auto_deal=False):
    data = {"name": players[0], "dims": dims, "claim_seconds": 15}
    if penalty:
        data["penalty"] = "1"
    if auto_deal:
        data["auto_deal"] = "1"
    r = client.post("/set/games/create", follow_redirects=False, data=data)
    code = re.search(r"lobby/(\w+)", r.headers["location"]).group(1)
    for name in players[1:]:
        client.post("/set/games/join", data={"game_id": code, "name": name})
    client.post(f"/set/games/{code}/start", data={"pid": 1})
    return code


def api(client, code, path, body):
    return client.post(f"/set/api/game/{code}/{path}", json=body).json()


def test_rules():
    for dims in (3, 4, 5):
        for a in range(0, 3**dims, 7):
            for b in range(1, 3**dims, 11):
                if a != b:
                    assert is_set([a, b, third_card(a, b, dims)], dims)
    assert not is_set([0, 1, 3], 4)
    assert not is_set([0, 0, 0], 4)


def test_pages(client):
    code = start_game(client)
    for path in ["/set/", "/set/how-to-play", f"/set/game/{code}?pid=1"]:
        assert client.get(path).status_code == 200


def test_deal_sizes(client):
    for dims, n, group in ((5, 20, 4), (4, 12, 3), (3, 8, 2)):
        code = start_game(client, dims=dims)
        state = client.get(f"/set/api/game/{code}/state").json()
        assert len(state["board"]) == n
        assert state["deck_count"] == 3**dims - n
        assert state["group"] == group


def test_custom_deal_is_ignored(client):
    r = client.post("/set/games/create", follow_redirects=False,
                    data={"name": "Ann", "dims": 5, "start_cards": "9"})
    code = re.search(r"lobby/(\w+)", r.headers["location"]).group(1)
    client.post(f"/set/games/{code}/start", data={"pid": 1})
    assert len(client.get(f"/set/api/game/{code}/state").json()["board"]) == 20


def test_claims_and_scoring(client):
    code = start_game(client)
    board = client.get(f"/set/api/game/{code}/state").json()["board"]
    assert api(client, code, "claim", {"pid": 1})["ok"]
    assert not api(client, code, "claim", {"pid": 2})["ok"]
    found = find_set(board, 5)
    bad = next([a, b, c] for a in board for b in board for c in board
               if len({a, b, c}) == 3 and not is_set([a, b, c], 5))
    res = api(client, code, "select", {"pid": 1, "cards": bad})
    assert res["result"] == "fail"
    assert res["state"]["players"][0]["score"] == -1
    if found:
        api(client, code, "claim", {"pid": 2})
        res = api(client, code, "select", {"pid": 2, "cards": found})
        assert res["result"] == "found"
        assert res["state"]["players"][1]["sets"] == 1
        assert len(res["state"]["board"]) == 20
        assert not set(found) & set(res["state"]["board"])


def test_no_sets_vote_needs_everyone_here(client):
    code = start_game(client)
    for pid in (1, 2):
        client.get(f"/set/api/game/{code}/state?pid={pid}")
    assert len(api(client, code, "nosets", {"pid": 1, "on": True})["state"]["board"]) == 20
    state = api(client, code, "nosets", {"pid": 2, "on": True})["state"]
    assert len(state["board"]) == 24
    assert state["no_sets"] == []
    # with extra cards out, a found set isn't replaced
    found = find_set(state["board"], 5)
    api(client, code, "claim", {"pid": 1})
    assert len(api(client, code, "select", {"pid": 1, "cards": found})["state"]["board"]) == 21


def test_no_sets_deals_three_in_the_81_card_game(client):
    code = start_game(client, dims=4)
    for pid in (1, 2):
        api(client, code, "nosets", {"pid": pid, "on": True})
    assert len(client.get(f"/set/api/game/{code}/state").json()["board"]) == 15


@pytest.mark.parametrize("dims", [3, 4])
def test_plays_to_the_end(client, dims):
    code = start_game(client, dims=dims)
    for _ in range(200):
        state = client.get(f"/set/api/game/{code}/state?pid=1").json()
        if state["status"] == "complete":
            break
        found = find_set(state["board"], dims)
        if found:
            api(client, code, "claim", {"pid": 1})
            api(client, code, "select", {"pid": 1, "cards": found})
        else:
            api(client, code, "nosets", {"pid": 1, "on": True})
            api(client, code, "nosets", {"pid": 2, "on": True})
    assert state["status"] == "complete"
    assert state["deck_count"] == 0
    assert find_set(state["board"], dims) is None


def rig_no_set(code, dims):
    """Put a set-free table in front of a deck of all the other cards."""
    game = main.games[code]
    board = []
    for c in range(3**dims):
        if len(board) < game["start_cards"] and not find_set(board + [c], dims):
            board.append(c)
    assert len(board) == game["start_cards"]
    game["board"] = board
    game["deck"] = [c for c in range(3**dims) if c not in board]
    return list(board)


@pytest.mark.parametrize("dims", [3, 4, 5])
def test_auto_deal(client, dims):
    code = start_game(client, dims=dims, auto_deal=True)
    board = rig_no_set(code, dims)
    state = client.get(f"/set/api/game/{code}/state").json()
    extra = len(state["board"]) - len(board)
    assert state["board"][:len(board)] == board
    assert extra > 0 and extra % state["group"] == 0
    assert find_set(state["board"], dims)
    assert state["event"]["text"] == f"No set: {extra} more cards"


def test_auto_deal_is_off_by_default(client):
    code = start_game(client)
    board = rig_no_set(code, 5)
    assert client.get(f"/set/api/game/{code}/state").json()["board"] == board


def test_auto_deal_waits_for_a_found_set_to_be_shown(client):
    code = start_game(client, auto_deal=True)
    board = rig_no_set(code, 5)
    main.games[code]["settle_until"] = main.time.time() + 60
    assert client.get(f"/set/api/game/{code}/state").json()["board"] == board
    main.games[code]["settle_until"] = 0
    assert len(client.get(f"/set/api/game/{code}/state").json()["board"]) > len(board)


def test_auto_deal_timer_needs_no_request(client, monkeypatch):
    """The deal comes on its own after a set, pushed over the WebSocket."""
    monkeypatch.setattr(main, "settle_seconds", lambda moved, dealt: 0.2)
    with client:
        code = start_game(client, auto_deal=True)
        board = rig_no_set(code, 5)
        # Swap in a set whose replacements bring back the set-free table
        game = main.games[code]
        a = game["deck"][0]
        found = next([a, b, third_card(a, b, 5)] for b in game["deck"][1:]
                     if third_card(a, b, 5) in game["deck"])
        game["deck"] = [c for c in game["deck"] if c not in found] + board[:3]
        game["board"] = found + board[3:]
        with client.websocket_connect(f"/set/ws/{code}/1") as ws:
            api(client, code, "claim", {"pid": 1})
            assert api(client, code, "select", {"pid": 1, "cards": found})["result"] == "found"
            for _ in range(6):
                state = ws.receive_json()["state"]
                if state["event"]["kind"] == "deal":
                    break
            assert len(state["board"]) > 20 and find_set(state["board"], 5)


def test_auto_deal_plays_to_the_end_without_votes(client):
    code = start_game(client, dims=4, auto_deal=True)
    for _ in range(40):
        state = client.get(f"/set/api/game/{code}/state?pid=1").json()
        if state["status"] == "complete":
            break
        api(client, code, "claim", {"pid": 1})
        api(client, code, "select", {"pid": 1, "cards": find_set(state["board"], 4)})
    assert state["status"] == "complete" and state["deck_count"] == 0


def test_misses_counted_without_penalty(client):
    code = start_game(client, penalty=False)
    board = client.get(f"/set/api/game/{code}/state").json()["board"]
    bad = next([a, b, c] for a in board for b in board for c in board
               if len({a, b, c}) == 3 and not is_set([a, b, c], 5))
    api(client, code, "claim", {"pid": 1})
    player = api(client, code, "select", {"pid": 1, "cards": bad})["state"]["players"][0]
    assert player["misses"] == 1
    assert player["score"] == 0


def test_no_claim_until_new_cards_are_shown(client, monkeypatch):
    monkeypatch.setattr(main, "settle_seconds", lambda moved, dealt: 60)
    code = start_game(client)
    board = client.get(f"/set/api/game/{code}/state").json()["board"]
    found = find_set(board, 5)
    if not found:
        pytest.skip("no set in this deal")
    api(client, code, "claim", {"pid": 1})
    api(client, code, "select", {"pid": 1, "cards": found})
    res = api(client, code, "claim", {"pid": 2})
    assert not res["ok"] and "new cards" in res["reason"]


def make_game(board, deck, start=18):
    return {"id": "TEST", "dims": 5, "start_cards": start, "board": board, "deck": deck,
            "no_sets": [], "settle_until": 0, "status": "active", "claim": None}


def test_collect_refills_in_place():
    game = make_game(list(range(18)), [100, 101, 102, 103])
    main.collect(game, [2, 7, 11])
    assert game["board"] == [0, 1, 103, 3, 4, 5, 6, 102, 8, 9, 10, 101] + list(range(12, 18))


def test_collect_fills_holes_from_the_end():
    # 21 cards out, start is 18: no refill; the last cards fill the holes
    game = make_game(list(range(21)), [100])
    main.collect(game, [3, 9, 19])
    assert game["board"] == [0, 1, 2, 18, 4, 5, 6, 7, 8, 20] + list(range(10, 18))
    # a set taken from the end moves nothing
    game = make_game(list(range(21)), [100])
    main.collect(game, [18, 19, 20])
    assert game["board"] == list(range(18))


def test_collect_with_a_short_deck():
    # one card left in the deck: it fills the first hole, the rest close up
    game = make_game(list(range(18)), [100])
    main.collect(game, [0, 5, 10])
    assert game["board"] == [100, 1, 2, 3, 4, 16, 6, 7, 8, 9, 17, 11, 12, 13, 14, 15]


@pytest.mark.parametrize("board, found, deck, extra", [
    (18, [2, 7, 11], [100, 101, 102], main.DEAL_SECONDS),       # replaced in place
    (21, [3, 9, 19], [100], main.MOVE_SECONDS),                 # cards move
    (21, [18, 19, 20], [100], 0),                               # taken from the end
    (18, [0, 5, 10], [100], main.MOVE_SECONDS + main.DEAL_SECONDS),
])
def test_settling_takes_as_long_as_the_animation(board, found, deck, extra):
    game = make_game(list(range(board)), list(deck))
    before = main.time.time()
    main.collect(game, found)
    assert game["settle_until"] - before == pytest.approx(
        main.SHOW_SECONDS + main.CLEAR_SECONDS + extra, abs=0.05)
