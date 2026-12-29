"""Exercise the API on an isolated database, including 20 simultaneous players."""
from contextlib import ExitStack
from io import BytesIO
import os
from pathlib import Path
import tempfile

from PIL import Image


def main():
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        root = Path(scratch).resolve()
        os.environ["DATABASE_URL"] = "sqlite:///" + str(root / "test.db")
        os.environ["STATIC_DIR"] = str(root / "static")
        from fastapi.testclient import TestClient
        from app.main import app
        from app.db import engine
        try:
            with TestClient(app) as client:
                run(client)
        finally:
            engine.dispose()


def run(client):
    def post(path, data=None, code=200):
        response = client.post(path, json=data)
        assert response.status_code == code, (path, response.text)
        return response.json() if response.content else None

    assert client.get("/health").json()["database"] == "ok"
    assert client.get("/openapi.json").status_code == 200
    image = BytesIO()
    Image.new("RGB", (4, 8), "blue").save(image, "PNG")
    files = {"file": ("sample.png", image.getvalue(), "image/png")}
    upload = client.post("/admin/upload", files=files)
    assert upload.status_code == 201
    url = upload.json()["url"]
    assert client.get(url).content == image.getvalue()
    for name in ("broken.png", "unsupported.txt"):
        assert client.post("/admin/upload", files={"file": (name, b"broken")}).status_code == 400
    quiz = post("/quizzes", {"name": "Проверка", "questions": [{
        "index": 1, "round_index": 1, "text": "2 + 2", "image_url": url,
        "question_type": "single_choice", "points": 3,
        "options": [{"text": "4", "is_correct": True}, {"text": "3", "is_correct": False}],
    }]}, 201)
    q = quiz["questions"][0]
    assert client.get("/quizzes/1").json()["questions"][0]["options"][0]["is_correct"] is None
    post("/admin/sessions", {"quiz_id": 404}, 404)
    post("/sessions/", {"quiz_id": quiz["id"]}, 201)
    player = post("/players/", {"display_name": "Запас", "color": "#00aabb"}, 201)
    post("/players/join-session?session_id=1&player_id=1")
    assert client.get("/sessions/1/players").json()[0]["color"] == "#00aabb"
    avatar = client.post("/players/1/avatar", files=files)
    assert avatar.status_code == 200, avatar.text
    assert client.get(avatar.json()["avatar_url"]).status_code == 200
    base = "/admin/sessions/1"
    assert client.get(base + "/clients").json()[0]["avatar_url"] == avatar.json()["avatar_url"]
    assert client.delete(base + "/players/1").status_code == 204
    assert client.delete("/quizzes/1").status_code == 409
    post("/sessions/1/start")
    with client.websocket_connect("/ws?session_id=999") as ws:
        ws.send_json({"type": "hello", "payload": {"device_id": "missing"}})
        assert ws.receive_json()["payload"]["code"] == "session_not_found"

    def join(stack, **profile):
        ws = stack.enter_context(client.websocket_connect("/ws?session_id=1"))
        ws.send_json({"type": "hello", "payload": {"role": "player", **profile}})
        welcome = ws.receive_json()["payload"]
        state = ws.receive_json()["payload"]
        assert ws.receive_json()["type"] == "player_update"
        return ws, welcome, state

    with ExitStack() as stack:
        teams = [join(stack, device_id=f"team-{i}", player_name=f"Команда {i}") for i in range(20)]
        assert sum(row["is_online"] for row in client.get(base + "/clients").json()) == 20
        post(base + "/questions/1/start")
        for i, (ws, welcome, _) in enumerate(teams):
            event = ws.receive_json()
            assert event["type"] == "question" and event["payload"]["image_url"] == url
            ws.send_json({"type": "answer", "payload": {
                "player_id": welcome["player_id"], "session_id": 1, "question_id": q["id"],
                "answer_type": "choice", "option_id": q["options"][i % 2]["id"], "answer_time_ms": 800,
            }})
        for ws, _, _ in teams:
            assert ws.receive_json()["payload"]["status"] == "ok"
        result = post(base + "/questions/current/finish")
        assert result["correct_answer"]["text"] == "4"
        assert len(result["players"]) == 20
        assert sum(row["total_score"] for row in result["players"]) == 30
        for ws, _, _ in teams:
            assert ws.receive_json()["type"] == "question_result"
    assert not any(row["is_online"] for row in client.get(base + "/clients").json())
    with ExitStack() as stack:
        _, welcome, state = join(stack, player_token=teams[0][1]["player_token"])
        assert welcome["player_id"] == teams[0][1]["player_id"]
        assert state["player_score"] == 3 and state["has_answered_current"]
    post("/sessions/1/finish")
    print("PASS — uploads, REST, 20 players, scoring, disconnect and reconnect")


if __name__ == "__main__":
    main()
