import re

import pytest
from fastapi.testclient import TestClient

import main
from main import find_set, is_set, third_card


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "test.db"))
    main.games.clear()
    main.init_db()
    return TestClient(main.app)


def start_game(client, dims=5, players=("Alice", "Bob")):
    r = client.post("/set/games/create", follow_redirects=False,
                    data={"name": players[0], "dims": dims, "claim_seconds": 15, "penalty": "1"})
    code = re.search(r"lobby/(\w+)", r.headers["location"]).group(1)
    for name in players[1:]:
        client.post("/set/games/join", data={"game_id": code, "name": name})
    client.post(f"/set/games/{code}/start", data={"pid": 1})
    return code


def api(client, code, path, body):
    return client.post(f"/set/api/game/{code}/{path}", json=body).json()


def test_rules():
    for dims in (4, 5):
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
    for dims, n in ((5, 18), (4, 12)):
        code = start_game(client, dims=dims)
        state = client.get(f"/set/api/game/{code}/state").json()
        assert len(state["board"]) == n
        assert state["deck_count"] == 3**dims - n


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
        assert len(res["state"]["board"]) == 18
        assert not set(found) & set(res["state"]["board"])


def test_no_sets_vote_needs_everyone_here(client):
    code = start_game(client)
    for pid in (1, 2):
        client.get(f"/set/api/game/{code}/state?pid={pid}")
    assert len(api(client, code, "nosets", {"pid": 1, "on": True})["state"]["board"]) == 18
    state = api(client, code, "nosets", {"pid": 2, "on": True})["state"]
    assert len(state["board"]) == 21
    assert state["no_sets"] == []
    # with extra cards out, a found set isn't replaced
    found = find_set(state["board"], 5)
    api(client, code, "claim", {"pid": 1})
    assert len(api(client, code, "select", {"pid": 1, "cards": found})["state"]["board"]) == 18


def test_plays_to_the_end(client):
    code = start_game(client, dims=4)
    for _ in range(200):
        state = client.get(f"/set/api/game/{code}/state?pid=1").json()
        if state["status"] == "complete":
            break
        found = find_set(state["board"], 4)
        if found:
            api(client, code, "claim", {"pid": 1})
            api(client, code, "select", {"pid": 1, "cards": found})
        else:
            api(client, code, "nosets", {"pid": 1, "on": True})
            api(client, code, "nosets", {"pid": 2, "on": True})
    assert state["status"] == "complete"
    assert state["deck_count"] == 0
    assert find_set(state["board"], 4) is None
