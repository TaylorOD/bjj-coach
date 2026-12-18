from app.outside import outside


def test_cleans_affiliate_tags_and_names_the_provider():
    o = outside("https://bjjfanatics.com/products/back-attacks?_pos=1&_sid=375&rfsn=6810091.f01b50", 125)
    assert o == {"provider": "BJJ Fanatics", "url": "https://bjjfanatics.com/products/back-attacks", "paid": True, "at": 125}
    assert outside("https://www.flograppling.com/video/123?utm_source=x")["url"] == "https://www.flograppling.com/video/123"
    assert outside("https://www.ufcfightpass.com/video/9")["paid"]
    assert not outside("https://www.instagram.com/p/C2_Cb/")["paid"]


def test_youtube_keeps_the_video_and_time_only():
    o = outside("https://www.youtube.com/watch?v=abc&t=30&si=tracking&feature=share")
    assert o["url"] == "https://www.youtube.com/watch?v=abc&t=30" and o["provider"] == "YouTube"


def test_never_sends_logins_local_or_odd_links():
    assert outside("https://user:pass@submeta.io/x")["url"] == "https://submeta.io/x"
    for bad in ["", None, "/mnt/tank/bjj/video.mp4", "file:///mnt/tank/x", "javascript:alert(1)",
                "http://192.168.68.75/ui", "http://[::1]/x", "http://localhost:8767/video/1",
                "https://bjj.tail071028.ts.net/api/clips", "http://nas.local/x", "ftp://flograppling.com/x"]:
        assert outside(bad) is None, bad


def test_unknown_sites_still_work_by_host():
    assert outside("https://kitdaletraining.com/course/1?token=abc") == {
        "provider": "kitdaletraining.com", "url": "https://kitdaletraining.com/course/1", "paid": False, "at": None}


def test_examples_carry_a_clean_link_when_not_on_youtube(tmp_path):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from build_examples import build_export
    from app.examples import Examples
    (tmp_path / "outlierdb").mkdir()
    f = tmp_path / "m.jsonl"
    clip = {"id": "c1", "note": "kimura trap from half guard", "hashtags": ["kimura"], "startingTimestamp": 754, "url": "u"}
    f.write_text(json.dumps({"id": "m1", "title": "A vs B", "footageType": "Competition", "videoId": "9",
                             "videoURL": "https://www.flograppling.com/video/9?utm_source=x", "url": "u", "clips": [clip]}),
                 encoding="utf-8")
    build_export(f, tmp_path / "outlierdb" / "examples.sqlite")
    ex = Examples(tmp_path)
    h = ex.find("kimura")[0]
    assert h["outside"] == {"provider": "FloGrappling", "url": "https://www.flograppling.com/video/9", "paid": True, "at": 754}
    assert ex.match_page("m1")["outside"]["provider"] == "FloGrappling"
