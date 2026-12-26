from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_streamlit_workflow(tmp_path, monkeypatch):
    app = Path(__file__).resolve().parents[1] / "app.py"
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(str(app), default_timeout=20).run()
    assert not at.exception
    assert at.title[0].value == "기업 업무 자동화"
    next(b for b in at.button if b.label == "업무 실행").click().run()
    assert not at.exception
    at.radio[0].set_value("근거 및 승인").run()
    assert not at.exception
    assert any(b.label == "승인" for b in at.button)
    next(b for b in at.button if b.label == "승인").click().run()
    assert not at.exception
    assert any("승인 완료" in s.value for s in at.success)
