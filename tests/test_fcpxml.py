"""FCPXML per Final Cut Pro: struttura, tempi al fotogramma e file prodotti.

Con LEADERKIT_FCPXML_DTD=/percorso/FCPXMLv1_10.dtd (scaricabile da Apple) e xmllint valida anche contro il DTD.
"""

import os
import shutil
import subprocess
import sys
import wave
import xml.etree.ElementTree as ET
from fractions import Fraction

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fcpxml  # noqa: E402
from leaderkit.timecode import FrameRate, tc_to_frames  # noqa: E402

STD = {p["id"]: p for p in fcpxml.load_standards()["presets"]}
DTD = os.environ.get("LEADERKIT_FCPXML_DTD")


def secs(text):
    assert text.endswith("s")
    return Fraction(text[:-1])


def make(sid, fps="25", df=False, program=None, **fields):
    rate = FrameRate.parse(fps, df)
    p = fcpxml.plan(STD[sid], rate, program or 600 * rate.nominal)
    text, files = fcpxml.build(STD[sid], p, rate, 1920, 1080, fields, os.path.abspath("x"))
    return rate, p, ET.fromstring(text), files, text


@pytest.mark.parametrize("fps,df", [("23.976", False), ("24", False), ("25", False), ("29.97", True), ("60", False)])
@pytest.mark.parametrize("sid", sorted(STD))
def test_spine_is_continuous_and_on_frames(sid, fps, df, tmp_path):
    rate, p, root, _, text = make(sid, fps, df)
    seq = root.find(".//sequence")
    assert secs(seq.get("tcStart")) == p["start"] / rate.exact
    assert seq.get("tcFormat") == ("DF" if df else "NDF")
    at = Fraction(0)
    for el in seq.find("spine"):
        assert secs(el.get("offset")) == at
        for t in [el.get("duration")] + [c.get(k) for c in el for k in ("offset", "start", "duration") if c.get(k)]:
            assert (secs(t) * rate.exact).denominator == 1   # sempre sul fotogramma
        kinds = [c.tag for c in el if c.tag in ("asset-clip", "marker")]
        assert kinds == sorted(kinds)                        # il DTD vuole i clip collegati prima dei marker
        at += secs(el.get("duration"))
    assert at == secs(seq.get("duration"))
    ids = {e.get("id") for e in root.find("resources")}
    assert {e.get("ref") for e in seq.iter() if e.get("ref") and e.tag != "text-style"} <= ids
    if DTD and shutil.which("xmllint"):
        f = tmp_path / "x.fcpxml"
        f.write_text(text, encoding="utf-8")
        subprocess.check_call(["xmllint", "--noout", "--dtdvalid", DTD, str(f)])


def test_cinema_24_matches_the_leader():
    rate, p, root, _, _ = make("cinema_dcp", "24", program=2400)

    def f(tc):
        return tc_to_frames(tc, rate)
    assert (p["start"], p["ffoa"], p["pop"]) == (f("00:59:50:00"), f("01:00:08:00"), f("01:00:06:00"))
    head = [i for i in p["items"] if i[0] < p["ffoa"]]
    assert head[1] == (f("01:00:00:00"), 1, "text", "PICTURE START")
    assert [(i[3], i[1]) for i in head[2:]] == [("8", 23), ("7", 24), ("6", 24), ("5", 24), ("4", 24), ("3", 24), ("2", 1)]
    tail = [i for i in p["items"] if i[0] > p["lfoa"]]
    assert tail == [(p["lfoa"] + 48, 1, "digit", "2"), (p["lfoa"] + 1 + 96, 72, "text", "END OF PROGRAM")]
    assert [a[0] for a in p["audio"]] == [p["pop"], p["lfoa"] + 48]


def test_dpp_sync_and_bars():
    rate, p, root, files, _ = make("dpp_uk")
    assert p["sync"] == tc_to_frames("09:59:57:06", rate)
    assert (p["sync"], 2, "white", None) in p["items"]
    assert p["audio"][0][:3] == (tc_to_frames("09:59:30:00", rate), 500, -18)


def test_slate_text_keeps_special_characters_and_lines():
    _, _, root, _, _ = make("cinema_dcp", "24", titolo="A & <B>")
    slate = next(t for t in root.iter("title") if t.get("name") == "Slate")
    lines = "".join(slate.find("text").itertext()).split("\n")
    assert lines[1] == "A & <B>" and "FFOA 01:00:08:00" in lines[-1]


def test_cli_writes_media_and_never_overwrites(tmp_path, capsys):
    out = tmp_path / "leader"
    args = ["--standard", "rai_tv", "--risoluzione", "160x90", "-o", str(out)]
    assert fcpxml.main(args) == 0
    root = ET.parse(str(out / "LeaderKit rai_tv.fcpxml")).getroot()
    for rep in root.iter("media-rep"):
        assert os.path.exists(rep.get("src")[len("file://"):])
    with wave.open(str(next(out.glob("*_20s.wav")))) as w:
        assert w.getnframes() == 20 * 48000
    before = sorted((f.name, f.stat().st_mtime_ns) for f in out.iterdir())
    assert fcpxml.main(args) == 1 and "esiste" in capsys.readouterr().err
    assert before == sorted((f.name, f.stat().st_mtime_ns) for f in out.iterdir())


def test_errors_are_explained(tmp_path, capsys):
    assert fcpxml.main(["--standard", "cinema_dcp", "--durata", "00:00:00:00", "-o", str(tmp_path / "a")]) == 1
    assert fcpxml.main(["--risoluzione", "grande", "-o", str(tmp_path / "b")]) == 1
    assert capsys.readouterr().err.count("Errore:") == 2 and not list(tmp_path.iterdir())
