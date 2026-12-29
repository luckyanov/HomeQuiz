import os
from pathlib import Path
import tempfile
with tempfile.TemporaryDirectory(dir=".") as scratch:
    os.environ["DATABASE_URL"]="sqlite:///"+str(Path(scratch).resolve()/"test.db")
    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import engine
    with TestClient(app) as c:
        def post(url,data=None,status=200):
            r=c.post(url,json=data)
            assert r.status_code==status,(url,r.status_code,r.text)
            return r.json() if status!=204 else None
        quiz=post("/quizzes",{"name":"Тест","questions":[dict(index=i,round_index=r,text=f"Вопрос {i}",question_type="text",correct_answer_pattern="да",points=1,options=[]) for i,r in [(1,1),(2,1),(3,2)]]},201)
        session=post("/admin/sessions",{"quiz_id":quiz["id"]})
        assert session["current_question_index"]==0,session
        base="/admin/sessions/"+str(session["id"])
        post(base+"/start")
        finish=base+"/questions/current/finish"
        post(finish,status=204)
        with c.websocket_connect(f"/ws?session_id={session['id']}") as ws:
            ws.send_json({"type":"hello","payload":{"role":"player","device_id":"test-device","player_name":"Команда"}})
            welcome=ws.receive_json()
            assert welcome["type"]=="welcome",welcome
            def answer(qid):
                ws.send_json({"type":"answer","payload":dict(session_id=session["id"],player_id=welcome["payload"]["player_id"],question_id=qid,answer_type="text",text="да",answer_time_ms=1300)})
                for _ in range(12):
                    msg=ws.receive_json()
                    if msg["type"]=="answer_ack":
                        return msg["payload"]
                raise AssertionError("Missing answer acknowledgement")
            for i in [1,2,3]:
                if i==3:
                    post(base+"/rounds/1/finish")
                    post(base+"/rounds/2/start")
                qid=post(base+f"/questions/{i}/start")["question_id"]
                if i==1:
                    post(base+"/pause")
                    assert answer(qid)["status"]=="error"
                    post(base+"/resume")
                    assert answer(qid)["status"]=="ok"
                    assert answer(qid)["error"]=="duplicate"
                result=post(finish)
                if i==1:
                    assert result["players"][0]["total_score"]==1,result
                else:
                    assert answer(qid)["error"]=="question_closed"
                post(finish,status=204)
            post(base+"/finish")
            assert c.get(base).json()["status"]=="finished"
            print("PASS")
    engine.dispose()
