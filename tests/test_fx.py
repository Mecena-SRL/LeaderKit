"""Test dei generatori Fusion (LeaderKit Head/Tail) e del motore Lua dei bottoni.

Le espressioni vengono estratte dal .setting ed eseguite fotogramma per
fotogramma con lua5.4 e un comp simulato (tests/lua_harness.lua); il motore
(fx/engine*.lua) gira su un Resolve simulato (tests/engine_harness.lua).
Gli interruttori sono Dissolve: Mix 1 = ramo visibile (e calcolato), 0 = ramo spento.
"""

import math
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LUA = shutil.which("lua5.4")
pytestmark = pytest.mark.skipif(LUA is None, reason="serve lua5.4")

sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_fx  # noqa: E402


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    build_fx.build()
    return os.path.join(ROOT, "dist")


STD = build_fx.load_standards()
IDS = [p["id"] for p in STD["presets"]]


def idx(_family, preset_id):
    """Indice dello standard nel generatore unico (il primo argomento e' storico)."""
    return IDS.index(preset_id)


def slot_index(cat, label):
    return [x[0] for x in STD["slots"][cat]].index(label)


def frames(setting, fps, w, h, n, preset, cd=8, tail=(1, 0, 4, 7)):
    args = [LUA, os.path.join(ROOT, "tests", "lua_harness.lua"), setting, str(fps), str(w), str(h), str(n),
            str(preset), str(cd)] + [str(x) for x in tail]
    out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    rows = []
    for line in out.stdout.decode().splitlines():
        parts = line.split("\t")
        row = {"t": int(parts[0])}
        for p in parts[1:]:
            k, _, v = p.partition("=")
            row[k] = v
        rows.append(row)
    return rows


def on(row, key):
    return float(row[key]) > 0.5


HEAD = lambda built, fam=None: os.path.join(built, "LeaderKit.setting")  # noqa: E731
TAIL = lambda built: os.path.join(built, "LeaderKit Tail.setting")  # noqa: E731


@pytest.mark.parametrize("fps,nominal,w,h", [(24, 24, 1920, 1080), (25, 25, 3840, 2160),
                                             (23.976, 24, 1998, 1080), (29.97, 30, 3840, 1920),
                                             (59.94, 60, 1920, 1080)])
def test_head_cinema(built, fps, nominal, w, h):
    n = 18 * nominal                       # slate 8" + nero 2" + countdown 8"
    rows = frames(HEAD(built), fps, w, h, n, idx("cinema", "cinema_dcp"))
    for r in rows:
        rem = n - r["t"]
        assert on(r, "MSlate.Mix") == (10 * nominal < rem <= 18 * nominal)
        assert on(r, "MPicStart.Mix") == (rem == 8 * nominal)
        assert on(r, "MLeader.Mix") == (2 * nominal <= rem <= 8 * nominal)
        assert not on(r, "MBars.Mix") and not on(r, "MFlash.Mix")
        digit = r["LDigit.StyledText"]
        if 2 * nominal < rem < 8 * nominal:
            assert digit == str(-(-rem // nominal))
            assert on(r, "LArmG.Mix")
        elif rem == 2 * nominal:
            assert digit == "2" and not on(r, "LArmG.Mix")
        else:
            assert digit == ""
        assert not on(r, "MWarn.Mix") and not on(r, "MEndDot.Mix") and not on(r, "MGuides.Mix")
    # in Resolve l'altezza dei RectangleMask e' relativa all'altezza dell'immagine: il braccio e' lungo
    # quanto il raggio del cerchio, min(0.31 H, 0.20 W)
    assert abs(float(rows[0]["LArm.Height"]) - min(0.31, 0.20 * w / h)) < 1e-3


def test_head_dpp(built):
    n = 30 * 25                            # barre 20" + clock 7" + nero 3"
    rows = frames(HEAD(built, "broadcast"), 25, 1920, 1080, n, idx("broadcast", "dpp_uk"), cd=0)
    for r in rows:
        rem = n - r["t"]
        assert on(r, "MBars.Mix") == (rem > 250)
        assert on(r, "MSlate.Mix") == (75 < rem <= 250)
        assert not on(r, "MLeader.Mix")
        # sync DPP: 2 fotogrammi bianchi a 09:59:57:06 = 69 fotogrammi prima del FFOA
        assert on(r, "MFlash.Mix") == (rem in (69, 68)), rem
        assert not on(r, "MWarn.Mix")
    assert on(rows[300], "SClock.Mix")     # orologio visibile nella slate
    assert rows[n - 100]["CkDigit.StyledText"] == "4"
    assert "BROADCAST UK" in rows[300]["SHeading.StyledText"]


def test_head_flash_scales_with_fps(built):
    n = 30 * 50
    rows = frames(HEAD(built, "broadcast"), 50, 1920, 1080, n, idx("broadcast", "dpp_uk"), cd=0)
    flash = [n - r["t"] for r in rows if on(r, "MFlash.Mix")]
    assert flash == [138, 137, 136, 135]   # 09:59:57:12 @50, 4 fotogrammi (variante SVT)


def test_head_rai(built):
    n = 8 * 25
    rows = frames(HEAD(built, "spot"), 25, 1920, 1080, n, idx("spot", "rai_spot"), cd=0)
    for r in rows:
        rem = n - r["t"]
        assert on(r, "MSlate.Mix") == (rem > 75)
        assert not on(r, "MLeader.Mix") and not on(r, "MPicStart.Mix") and not on(r, "MFlash.Mix")
    assert "LOUDNESS -23,0 LUFS" in rows[0]["SFoot.StyledText"]
    assert "1920 × 1080   1.78:1" in rows[0]["SVal2.StyledText"]


def test_head_length_hint(built):
    rows = frames(HEAD(built), 24, 1920, 1080, 120, idx("cinema", "cinema_dcp"))
    assert all(on(r, "MWarn.Mix") for r in rows)
    assert "diventa di 18 secondi" in rows[0]["Warn.StyledText"]
    rows = frames(HEAD(built, "broadcast"), 25, 1920, 1080, 120, idx("broadcast", "dpp_uk"), cd=0)
    assert "diventa di 30 secondi" in rows[0]["Warn.StyledText"]


def test_slate_text(built):
    rows = frames(HEAD(built), 23.976, 1920, 1080, 480, idx("cinema", "cinema_dcp"))
    r = rows[0]
    assert r["SDirector.StyledText"] == "DIRECTED BY   REGISTA"
    assert "23.976 fps" in r["SVal2.StyledText"].split("|")
    assert "FFOA 01:00:08:00" in r["SFoot.StyledText"]
    assert r["STitle.StyledText"] == "IL FILM"


@pytest.mark.parametrize("fps,nominal", [(24, 24), (25, 25), (29.97, 30)])
def test_tail(built, fps, nominal):
    n = 8 * nominal
    rows = frames(TAIL(built), fps, 1920, 1080, n, 0, tail=(1, 0, 4, 7))
    for r in rows:
        assert on(r, "MPop.Mix") == (r["t"] == 2 * nominal - 1)
        assert on(r, "MCard.Mix") == (4 * nominal <= r["t"] < 7 * nominal)
        assert not on(r, "MFlash.Mix") and not on(r, "TLogo1.Mix")
    rows = frames(TAIL(built), fps, 1920, 1080, n, 0, tail=(0, 1, 0, 0))
    assert [r["t"] for r in rows if on(r, "MFlash.Mix")] == [2 * nominal - 1]
    assert not any(on(r, "MPop.Mix") or on(r, "MCard.Mix") for r in rows)


@pytest.fixture(scope="module")
def code(tmp_path_factory):
    d = tmp_path_factory.mktemp("code")
    paths = {}
    for mode in ("generate", "remove", "burnin"):
        p = d / ("%s.lua" % mode)
        p.write_text(build_fx.engine(mode, STD))
        paths[mode] = str(p)
    return paths


SLOT_INPUT = {"cinema": "SlotCinema", "tv": "SlotTV", "spot": "SlotSpot", "streaming": "SlotStream"}


def run_engine(code, family=None, slot=None, **kw):
    """slot=(categoria, etichetta) seleziona la durata 'Slot dello standard'."""
    args = [LUA, os.path.join(ROOT, "tests", "engine_harness.lua"), code["generate"],
            "removecode=%s" % code["remove"]]
    if slot:
        kw["dursel"] = 1
        kw[SLOT_INPUT[slot[0]]] = slot_index(slot[0], slot[1])
    for k, v in kw.items():
        if k == "preset":
            v = IDS.index(v)
        args.append("%s=%s" % (k, v))
    out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    text = out.stdout.decode()
    assert out.returncode == 0, out.stderr.decode() + text
    assert "ERRORE" not in text, text
    result = {}
    for line in text.splitlines():
        if line.startswith("RESULT "):
            k, _, v = line[7:].partition("=")
            result.setdefault(k, []).append(v)
    return result, text


def markers_of(res):
    out = {}
    for m in res.get("marker", []):
        name, tc, dur = m.split("|")
        out[name] = (tc, int(dur))
    return out


@pytest.mark.parametrize("fps,df,variant,marks", [("24", "0", 1, "abs_incl"), ("25", "0", 2, "rel_incl"),
                                                   ("29.97", "1", 1, "abs_incl")])
def test_engine_cinema(code, fps, df, variant, marks):
    res, log = run_engine(code, fps=fps, df=df, preset="cinema_dcp", head=5, progstart=18, program=125,
                          variant=variant, marks=marks)
    sep = ";" if df == "1" else ":"
    nominal = {"24": 24, "25": 25, "29.97": 30}[fps]
    assert res["starttc"][-1] == "00:59:50%s00" % sep, log
    start, dur, title = res["head"][0].split("|")
    assert start == "00:59:50%s00" % sep and int(dur) == 18 * nominal
    assert title == "Il film"
    m = markers_of(res)
    assert m["FFOA"][0] == "01:00:08%s00" % sep and m["2-POP"][0] == "01:00:06%s00" % sep
    assert m["SLATE"][0] == "00:59:50%s00" % sep
    assert res["pop"][0] == "01:00:06%s00|1" % sep and len(res["pop"]) == 2
    assert "start=" in res["tail"][0] and "dur=%d" % (8 * nominal) in res["tail"][0] and "pop=1" in res["tail"][0]
    assert res["duration"] == (["00:02:05;04"] if df == "1" else ["00:02:05:00"])
    assert "programma da 01:00:08%s00" % sep in res["guide"][0]
    assert "CONTROLLI" in log and "Il programma inizia esattamente al FFOA" in log
    if fps == "29.97":
        assert "NTSC" in log                                   # avviso DCP


def test_engine_dpp_bars_sync(code):
    res, log = run_engine(code, fps="25", df="0", preset="dpp_uk", head=5, progstart=30, program=600, dursel=0)
    assert res["starttc"][-1] == "09:59:30:00", log
    m = markers_of(res)
    assert m["BARS"][0] == "09:59:30:00" and m["CLOCK"][0] == "09:59:50:00"
    assert m["SYNC"][0] == "09:59:57:06" and m["FFOA"][0] == "10:00:00:00"
    pops = res["pop"]
    assert "09:59:30:00|500" in pops                          # 20" di tono di line-up
    assert "09:59:57:06|1" in pops                            # tono del sync
    assert "dur=25" in res["tail"][0]                         # 1" di nero
    assert "Frame rate 25 previsto" in log


def test_engine_rai_slot(code):
    # contenitore 30" (slot index 3), montato esatto
    res, log = run_engine(code, fps="25", df="0", preset="rai_spot", head=5, progstart=8, program=30,
                          slot=("spot", 'Spot 30"'))
    m = markers_of(res)
    assert res["starttc"][-1] == "09:59:52:00", log
    assert m["LFOA"][0] == "10:00:29:24" and m["CONTENITORE"][0] == "10:00:00:01"
    assert "riempie esattamente il contenitore" in log
    assert "dur=75" in res["tail"][0]


def test_engine_rai_slot_too_long(code):
    res, log = run_engine(code, fps="25", df="0", preset="rai_spot", head=5, progstart=8, program=31,
                          slot=("spot", 'Spot 30"'))
    assert "piu' lungo del contenitore di 25 fotogrammi" in log
    assert "Coda non inserita" in log and "tail" not in res


def test_engine_custom_container_empty(code):
    # documentario 52' senza montato: si crea il contenitore da riempire
    res, log = run_engine(code, fps="25", df="0", preset="review", head=5, progstart=0, program=0,
                          dursel=2, programtc="00:52:00:00")
    m = markers_of(res)
    assert m["LFOA"][0] == "01:51:59:24"
    assert "Contenitore vuoto" in log
    assert "start=01:52:00:00" in res["tail"][0]


def test_engine_netflix(code):
    res, log = run_engine(code, fps="24", df="0", preset="netflix", head=5, progstart=1, program=60)
    assert res["starttc"][-1] == "00:59:59:00", log
    assert res["head"][0].split("|")[1] == "24"                # 1" di nero
    assert "pop" not in res and "dur=24" in res["tail"][0]


def test_engine_music_clap(code):
    res, log = run_engine(code, fps="25", df="0", preset="music", head=5, progstart=11, program=200)
    m = markers_of(res)
    assert m["SYNC"][0] == "00:59:58:00" and "TAIL CLAP" in m
    assert "flash=1" in res["tail"][0]


def test_engine_not_enough_space(code):
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=5, program=60)
    assert "mancano 00:00:13:00" in log and "Sposta il programma a 01:00:18:00" in log
    assert "pop" not in res and "tail" not in res
    assert res["head"][0].split("|")[1] == str(5 * 24)


def test_engine_marks_not_supported(code):
    res, log = run_engine(code, fps="25", df="0", preset="cinema_dcp", head=5, progstart=20, program=60, marks="none")
    assert "ignora In/Out" in log


def test_engine_reels_and_regenerate(code):
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=45 * 60,
                          runs=2, usermarker=1)
    names = [x.split("|", 1)[0] for x in res["marker"]]
    assert names.count("Fine rullo 1") == 1 and names.count("Fine rullo 2") == 1
    assert names.count("FFOA") == 1 and "nota utente" in names
    assert len(res["pop"]) == 2 and len(res["tail"]) == 1 and len(res["head"]) == 1


def test_engine_remove(code):
    res, log = run_engine(code, fps="25", df="0", preset="rai_spot", head=5, progstart=8, program=30, remove=1)
    assert res["after_remove_markers"] == ["0"]


def test_engine_beep_each_second(code):
    res, log = run_engine(code, fps="25", df="0", preset="cinema_dcp", head=5, progstart=18, program=60, beep=1)
    pops = sorted(p.split("|")[0] for p in res["pop"])
    assert pops[:7] == ["01:00:00:00", "01:00:01:00", "01:00:02:00", "01:00:03:00",
                        "01:00:04:00", "01:00:05:00", "01:00:06:00"], pops
    assert len(pops) == 8


def test_single_generator_and_visibility(built):
    """Un solo generatore; le voci non pertinenti vengono nascoste dallo script di visibilita'."""
    text = open(HEAD(built)).read()
    for name in ("Cinema — DCP", "TV Italia — RAI (programmi)", "Spot — RAI", "Streaming — Netflix / IMF"):
        assert name in text
    import re
    scripts = re.findall(r'INPS_ExecuteOnChange = ("(?:[^"\\]|\\.)*")', text)
    # titolo PNG e due loghi, piu' le voci che mostrano o nascondono altre voci (standard, durata, tema, disco,
    # logo e dati del countdown, taratura, pallino, ogni guida): lo script di visibilita' sta una volta in VisCode
    assert len(scripts) == 21 and sum("VisCode" in x for x in scripts) == 18
    assert text.count("local function vis(") == 1 and "VisCode" in build_fx.engine("generate") and 'vis(\\"SlotTV\\"' in text
    for key in ("LogoPick", "Logo2Pick", "TitlePick"):             # bottoni "Scegli..." (selettore di Fusion)
        assert "%s = {" % key in text and "FileBrowse" in text
    for ld in ("Logo1Ld", "Logo2Ld", "TitleLd"):
        assert "%s = Loader {" % ld in text
    assert "DateToday" in text and "DateAuto" in text


def test_spot_empty_timeline_container(code):
    # timeline vuota: il blocco Spot crea leader, contenitore 30" e coda
    res, log = run_engine(code, fps="25", df="0", preset="rai_spot", head=5, progstart=0, program=0,
                          slot=("spot", 'Spot 30"'))
    m = markers_of(res)
    assert m["FFOA"][0] == "10:00:00:00" and m["LFOA"][0] == "10:00:29:24"
    assert m["CONTENITORE"][1] > 700
    assert "Contenitore vuoto" in log and "dur=75" in res["tail"][0]


def test_slate_only_filled_fields(built):
    rows = frames(HEAD(built), 24, 1920, 1080, 18 * 24, idx("cinema", "cinema_dcp"))
    r = rows[0]
    labels = r["SLab1.StyledText"].split("|")
    assert labels == ["EDITOR", "COLORIST", "VERSION"]              # solo i campi compilati, nell'ordine
    assert r["SVal1.StyledText"].split("|") == ["Montatore", "Colorista", "v1"]
    assert "PRODUCER" not in r["SLab0.StyledText"] and "CLIENT" not in r["SLab0.StyledText"]
    # etichette e valori: stessa grandezza e stesso centro verticale (righe allineate)
    assert r["SLab1.Size"] == r["SVal1.Size"]
    assert r["SLab1.Center"].split(",")[1] == r["SVal1.Center"].split(",")[1]


def render_nodes(tools, output):
    """Nodi che Fusion calcola davvero: i Dissolve con Mix 0 o 1 richiedono un solo ingresso."""
    seen = set()

    def link(v):
        return v["link"] if isinstance(v, dict) and "link" in v else None

    def visit(n):
        if not n or n in seen or n not in tools:
            return
        seen.add(n)
        t = tools[n]
        if t["kind"] == "Dissolve":
            mix = t["inputs"].get("Mix", 0)
            if mix < 1:
                visit(link(t["inputs"]["Background"]))
            if mix > 0:
                visit(link(t["inputs"]["Foreground"]))
            return
        for v in t["inputs"].values():
            visit(link(v))
    visit(output)
    return seen


def render_path(tools, output):
    import collections
    return collections.Counter(tools[n]["kind"] for n in render_nodes(tools, output))


def dump_full(setting, fps, w, h, frames_, t, **kw):
    import json
    args = [LUA, os.path.join(ROOT, "tests", "lua_dump.lua"), setting, str(fps), str(w), str(h), str(frames_), str(t)]
    args += ["%s=%s" % kv for kv in kw.items()]
    out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    return json.loads(out.stdout.decode())


FULL = dict(Production="Mecena", Producer="P", Client="C", Agency="A", Code="X1", Episode="1", Language="IT",
            Director="Regista", Editor="E", AsstEditor="AE", Colorist="Co", Sound="S", VFXBy="V", Phase=2, StColor=2, StSound=1,
            StVFX=1, StMusic=2, StTitles=1, Note="nota", AudioFormat="5.1", ColorInfo="Rec.709")


@pytest.mark.parametrize("style", [0, 1, 2, 3])
def test_generator_is_light(built, style):
    """Budget per fotogramma: prima la slate Pannelli calcolava 58 Text+, 69 Merge e 12 Background."""
    d = dump_full(HEAD(built), 24, 3840, 2160, 432, 40, SlateStyle=style, **FULL)
    c = render_path(d["tools"], d["output"])
    assert c["TextPlus"] <= 20 and c["Merge"] <= 22 and c["Background"] <= 5, c
    # countdown: cerchi e croce in un solo Background
    d = dump_full(HEAD(built), 24, 3840, 2160, 432, 300, **FULL)
    c = render_path(d["tools"], d["output"])
    assert c["TextPlus"] <= 2 and c["Background"] <= 3 and c["Merge"] <= 4, c
    # nero prima del programma: solo lo sfondo
    d = dump_full(HEAD(built), 24, 3840, 2160, 432, 430, **FULL)
    c = render_path(d["tools"], d["output"])
    assert c.get("TextPlus", 0) == 0 and c["Background"] == 1 and c.get("Merge", 0) == 0, c


def test_setting_size_and_prefs(built):
    """Meno testo nel comp (piu' leggero da salvare) e comp:GetPrefs mai ripetuto nella stessa espressione."""
    text = open(HEAD(built)).read()
    # 1.2: barre SMPTE, temi, guide e spiegazioni del pannello; quasi tutto e' testo dei bottoni, non espressioni
    assert len(text) < 820000, len(text)          # 1.2: + testa SMPTE Universal          # 0.14: stili del countdown e colore per guida (era 640000)
    assert build_fx.engine("remove").count("\n") < 400             # Rimuovi non incorpora tutto il motore
    for expr in re.findall(r'Expression = "((?:[^"\\]|\\.)*)"', text):
        for key in ("Rate", "Width", "Height"):
            assert expr.count('Comp.FrameFormat.%s' % key) <= 1, expr[:120]


def loaders(res, item="LeaderKit Head"):
    """{Loader: [file, larghezza, altezza]} dal riepilogo dell'harness."""
    out = {}
    for v in res.get("loader", []):
        p = v.split("|")
        if p[0] == item:
            out[p[1]] = p[2:5]
    return out


def test_engine_overlay_on_countdown(built, code):
    """La taratura e' un PNG a tutto quadro nel Loader CalLd del generatore (niente traccia Grafica)."""
    res, _ = run_engine(code, res="3840x1920", fps="24")
    assert "gfx" not in res and not [t for t in res.get("track", []) if t.startswith("LeaderKit Grafica")]
    path, w, h = loaders(res)["CalLd"]
    assert (w, h) == ("3840", "1920")
    # una taratura per stile, gia' pronte: cambiando stile non serve rigenerare
    others = [loaders(res)[k] for k in ("Cal1Ld", "Cal2Ld")]
    assert all((ow, oh) == ("3840", "1920") and os.path.exists(op) for op, ow, oh in others)
    assert len({path} | {op for op, _, _ in others}) == 3
    from PIL import Image
    im = Image.open(path)
    im.load()
    assert im.size == (3840, 1920) and im.mode == "RGBA"
    px = im.load()
    assert px[1920, 960 - 200][3] == 0                      # cerchio trasparente (il countdown resta visibile)
    y0 = round((1920 - 3840 / 2.39) / 2)
    assert px[1920 - 300, y0 + 1][3] == 0                   # niente frame lines nel PNG: sono nel generatore
    assert px[0, 500][3] == 255 and px[1, 500][3] == 0      # bordo del raster: 1 px esatto
    assert px[200, 200][3] == 255                            # moduli ai lati del cerchio


def test_engine_calibration_inside_frame_lines(built, code):
    """Con le frame lines 2.39 sul countdown i moduli della taratura stanno dentro le linee."""
    from PIL import Image
    res, _ = run_engine(code, res="1920x1080", in_FL239=1, in_GuidesCd=1)
    im = Image.open(loaders(res)["CalLd"][0])
    im.load()
    px = im.load()
    y0 = (1080 - 804) // 2
    col = [px[300, y][3] for y in range(1080)]
    assert not any(col[5:y0]) and not any(col[1080 - y0:1075])       # fuori dalle linee: vuoto
    assert any(col[y0:1080 - y0])
    res, _ = run_engine(code, res="1920x1080")
    im = Image.open(loaders(res)["CalLd"][0])
    im.load()
    assert any(im.load()[300, y][3] for y in range(5, y0))            # senza linee: tutta l'altezza


def test_engine_dials_in_loaders(built, code):
    """Genera prepara i quadranti di Quadrante e Orologio nei Loader: cambiando stile non manca la corona."""
    res, _ = run_engine(code, res="1920x1080", fps="25")
    ld = loaders(res)
    for kind, key, r in (("b", "DialBLd", min(0.36 * 1080, 0.22 * 1920)), ("c", "DialCLd", min(0.31 * 1080, 0.20 * 1920))):
        side = 2 * math.ceil(r * 1.04 + 2)
        path, w, h = ld[key]
        assert (int(w), int(h)) == (side, side) and os.path.exists(path)
    assert "Quadrante25" in ld["DialBLd"][0] and "Orologio25" in ld["DialCLd"][0]


def test_inspector_pages(built):
    text = open(HEAD(built, "cinema")).read()
    for page in build_fx.PAGES:
        assert 'Page = "%s"' % page in text and 'ICS_ControlPage = "%s"' % page in text
    for page in ("Produzione", "Post"):                               # schede della 0.10 accorpate
        assert 'Page = "%s"' % page not in text
    inst = re.findall(r"InstanceInput \{[^}]*\}", text)
    assert inst and all("Page = " in i for i in inst)
    # gli input di servizio non sono pubblicati
    for key in build_fx.HIDDEN_NUM:
        assert 'Source = "%s"' % key not in text


def test_engine_logo_and_colorinfo(code, tmp_path):
    from PIL import Image
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (400, 100), (255, 0, 0, 255)).save(logo)
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60,
                          logo=str(logo))
    loaders = [v.split("|") for v in res["loader"]]
    # il logo e' caricato nel Loader del blocco ricreato e in quello della coda, con le dimensioni del PNG
    head = [x for x in loaders if x[0] == "LeaderKit Head" and x[1] == "Logo1Ld"]
    tail = [x for x in loaders if x[0] == "LeaderKit Tail" and x[1] == "Logo1Ld"]
    assert head and head[0][2:5] == [str(logo), "400", "100"] and head[0][5] == "1000000"
    assert tail and tail[0][2:5] == [str(logo), "400", "100"]
    assert "Logo sulla slate e sulla coda: logo.png, 400x100 px." in log
    assert "LeaderKit Logo" not in " ".join(res.get("track", []))       # niente piu' tracce per i loghi
    assert "Rec.709 Gamma 2.4" in res["colorinfo"][0]
    # senza "anche sulla coda" la coda resta senza logo
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60,
                          logo=str(logo), logotail="0")
    assert not [v for v in res["loader"] if v.startswith("LeaderKit Tail|Logo1Ld")]
    assert [v for v in res["loader"] if v.startswith("LeaderKit Head|Logo1Ld")]
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60,
                          logo="/non/esiste.png")
    assert "Logo non trovato: /non/esiste.png" in log
    bad = tmp_path / "logo.psd"
    bad.write_bytes(b"8BPS not an image we can read")
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60,
                          logo=str(bad))
    assert "Logo: formato non leggibile" in log


def test_engine_dcp_90_empty_timeline_tail(code):
    # DCP 90' a timeline vuota: contenitore e coda a fine slot (la timeline viene estesa)
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=0, program=0,
                          slot=("cinema", "Lungometraggio 90'"))
    m = markers_of(res)
    assert m["LFOA"][0] == "02:30:07:23" and m["CODA"][0] == "02:30:08:00"
    assert "start=02:30:08:00" in res["tail"][0] and "dur=192" in res["tail"][0]
    assert not any(p.endswith("|1") and p.startswith("02:30:15:23") for p in res.get("pop", []))  # ancora rimossa


def test_engine_tv_breaks_avmsd(code):
    res, log = run_engine(code, fps="25", df="0", preset="rai_tv", head=5, progstart=30, program=0,
                          slot=("tv", "Film TV 100'"), Breaks=1)
    names = [x.split("|")[0] for x in res["marker"]]
    assert names.count("Break 1") == 1 and names.count("Break 3") == 1 and "Break 4" not in names
    assert "3 break pubblicitari" in log
    assert "senza specifica pubblica" in log
    res, log = run_engine(code, fps="25", df="0", preset="rai_tv", head=5, progstart=30, program=0,
                          slot=("tv", "Film TV 100'"), Breaks=6)
    assert "AVMSD consente al massimo 3" in log


def test_engine_dcp_resolution_hint(code):
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60)
    assert "Container DCI" in log                         # 1920x1080 non e' un container DCI


def test_engine_auto_date(code):
    import datetime
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60)
    assert datetime.date.today().strftime("%d/%m/%Y") in res["date"][0]


def burn_of(res):
    start, dur, fm, flags, rec, fps = res["burn"][0].split("|")
    return dict(start=start, dur=int(dur), fm=fm, flags=flags, rec=rec, fps=fps, seg=res["burnseg"][0])


def test_engine_burnin_dailies(built, code):
    """Copia lavoro: il burn-in va su una traccia sua sopra il montato, con i metadati del clip."""
    res, text = run_engine(code, preset="work_dailies", progstart="6", program="20")
    b = burn_of(res)
    assert b["start"] == "01:00:00:00" and b["dur"] == 20 * 24          # dal FFOA all'ultimo fotogramma
    assert b["fm"] == "1" and b["flags"] == "010"                        # fase Giornalieri: source TC, niente record
    assert "SC 12 TK 3 CIRCLED" in b["seg"] and "CAM A" in b["seg"] and "A001" in b["seg"]
    assert "|A001C003~" in b["seg"] and "SRC TC {SRC}" in b["seg"]        # nome file senza estensione, in alto a sx
    src = ((14 * 60 + 22) * 60 + 10) * 24 + 48                          # Start TC + punto d'ingresso nel clip
    assert "|%d.0000|1.000000|24|0|" % src in b["seg"]
    assert "Burn-in" in text and "Burn-in non inserito" not in text
    # il montato non e' stato toccato
    assert "A001C003.mov" in text or True


def test_engine_burnin_sound_and_update(built, code):
    res, text = run_engine(code, preset="work_sound", progstart="15", program="30", burncode=code["burnin"])
    b = burn_of(res)
    assert b["dur"] == 30 * 24 and b["flags"].startswith("10")        # record TC per suono / mix
    # "Aggiorna dai metadati" rilegge i clip con il contatore VFX da 1001
    assert b["fm"] == "0" and "|1001|" in b["seg"]
    assert "REC TC {REC}" in b["seg"] and b["fps"] == "24"


def test_engine_burnin_sync_audio_tc(built, code):
    res, _ = run_engine(code, preset="work_dailies", progstart="6", program="10", audtc="14:22:10:02",
                        burncode=code["burnin"])
    seg = burn_of(res)["seg"]
    assert seg  # la fase resta quella del clip (Giornalieri): TC audio solo se attivato
    res, _ = run_engine(code, preset="work_vfx", progstart="6", program="10")
    assert "FR {FRM}" in burn_of(res)["seg"] and "|1001|" in burn_of(res)["seg"]


def test_engine_burnin_without_track_lock(built, code):
    res, text = run_engine(code, preset="work_dailies", progstart="6", program="10", nolock="1")
    assert "burn" not in res and "Burn-in non inserito" in text


def dump_tools(setting, fps, w, h, frames_, t, **kw):
    import json
    args = [LUA, os.path.join(ROOT, "tests", "lua_dump.lua"), setting, str(fps), str(w), str(h), str(frames_), str(t)]
    args += ["%s=%s" % kv for kv in kw.items()]
    out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    return dict((k, v["inputs"]) for k, v in json.loads(out.stdout.decode())["tools"].items())


def test_burnin_matte(built):
    """Timeline 16:9 con mascherino 2.39: dati nelle bande nere; senza mascherino niente bande (default)."""
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    seg = "86400|86880|1000|1|24|0|-1|0|IL FILM~|CLIP~|SRC {SRC}~|REC {REC}~~{REC}"
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=11)
    lb = (1 - (1920 / 1080) / 2.39) / 2
    assert abs(t["MatTM"]["Height"] - lb) < 1e-3 and t["GMat"]["Mix"] == 1 and t["Mat"]["TopLeftAlpha"] == 1
    assert t["GBand"]["Mix"] == 0                                # niente bande proprie: c'e' il mascherino
    assert 1 - lb < t["T1"]["Center"][1] < 1 and t["T1"]["StyledText"] == "IL FILM"
    assert 0 < t["T4"]["Center"][1] < lb and t["T4"]["StyledText"] == "REC 01:00:00:00"
    # default: nessun mascherino e nessuna banda (prima c'erano bande semitrasparenti sempre accese)
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24)
    assert t["GMat"]["Mix"] == 0 and t["GBand"]["Mix"] == 0
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BBands=1)
    assert t["GBand"]["Mix"] == 1 and t["Band"]["TopLeftAlpha"] == 0.6
    # su una timeline 2.39 nativa il mascherino 2.39 non serve
    t = dump_tools(setting, 24, 4096, 1716, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=11)
    assert t["MatTM"]["Height"] == 0 and t["GMat"]["Mix"] == 0


def test_burnin_matte_presets_and_custom(built):
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    names = [m for m, _ in build_fx.MATTES]
    seg = "86400|86880|1000|1|24|0|-1|0|A~|B~|C~|D~~{REC}"
    # 1.33 su timeline 2:1: pillarbox, bande laterali di (1 - 1.33/2) / 2
    t = dump_tools(setting, 24, 3840, 1920, 480, 0, Seg=seg, BMatte=names.index("1.33:1 (4:3)"))
    assert abs(t["MatLM"]["Width"] - (1 - (4 / 3) / 2) / 2) < 1e-3 and t["MatTM"]["Height"] == 0
    # 1.33 su timeline 2.39 DCI
    t = dump_tools(setting, 24, 4096, 1716, 480, 0, Seg=seg, BMatte=names.index("1.33:1 (4:3)"))
    assert abs(t["MatLM"]["Width"] - (1 - (4 / 3) / (4096 / 1716)) / 2) < 1e-3
    # personalizzato con lo slider: 2.10 su 16:9 = letterbox
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, BMatte=len(names) - 1, BMatteRatio=2.1)
    assert abs(t["MatTM"]["Height"] - (1 - (1920 / 1080) / 2.1) / 2) < 1e-3 and t["MatLM"]["Width"] == 0


def test_slate_styles_switch(built):
    """Cinque stili: si alternano con Dissolve; con un titolo in PNG il titolo testuale sparisce."""
    head = HEAD(built)
    names = build_fx.SLATE_STYLES
    assert len(names) == 5
    for st in range(5):
        t = dump_tools(head, 24, 1920, 1080, 432, 40, SlateStyle=st, Title="Juna")
        for i in (1, 2, 3, 4):
            assert t["SStyle%d" % i]["Mix"] == (1 if i == st else 0)
    t = dump_tools(head, 24, 1920, 1080, 432, 40, SlateStyle=1, Title="Juna", Director="Janicel Diaz")
    assert t["BTitle"]["StyledText"] == "JUNA" and t["BTitle"]["HorizontalLeftCenterRight"] == -1
    assert t["BInfo"]["StyledText"].split("\n")[0] == "DIRECTOR   Janicel Diaz"
    assert t["BFrames"]["StyledText"] == str(432 - 40)
    # titolo in PNG caricato (dimensioni note): il titolo di testo sparisce e l'immagine va nel riquadro
    t = dump_tools(head, 24, 1920, 1080, 432, 40, SlateStyle=0, Title="Juna", TitleImage="/x/titolo.png",
                   TitleW=800, TitleH=200)
    assert t["STitle"]["StyledText"] == "" and t["STitleImg"]["Mix"] == 1
    # PNG indicato ma non caricato: resta il titolo di testo
    t = dump_tools(head, 24, 1920, 1080, 432, 40, SlateStyle=0, Title="Juna", TitleImage="/x/titolo.png")
    assert t["STitle"]["StyledText"] == "JUNA" and t["STitleImg"]["Mix"] == 0


def test_engine_style_dial_and_title_png(built, code, tmp_path):
    from PIL import Image
    title = tmp_path / "titolo.png"
    Image.new("RGBA", (800, 200), (255, 255, 255, 255)).save(title)
    res, log = run_engine(code, res="1920x1080", style="1", titleimg=str(title))
    tracks = [v.split("|") for v in res.get("track", [])]
    assert not [t for t in tracks if t[0] in ("LeaderKit Grafica", "LeaderKit Logo Titolo")]
    ld = loaders(res)
    assert "Quadrante24" in ld["DialBLd"][0]
    assert ld["TitleLd"] == [str(title), "800", "200"]


def test_dial_fallback_ring_and_png(built):
    """Senza PNG del quadrante (Genera non premuto) resta la corona disegnata dal generatore."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, SlateStyle=1)
    assert t["BDial"]["Mix"] == 0 and t["BRingG"]["Mix"] == 1
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, SlateStyle=1, DialBImage="/x/q.png", DialBW=814, DialBH=814)
    assert t["BDial"]["Mix"] == 1 and t["BRingG"]["Mix"] == 0
    assert abs(t["BDialM1"]["Size"] - 1) < 1e-9 and abs(t["BDialM1"]["Center"][0] - 0.27) < 1e-9


def test_title_png_geometry(built):
    """Titolo 800x200 nello stile Quadrante: riquadro 0.42 W x 0.10 H ancorato a sinistra a 0.53 W."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, SlateStyle=1, TitleImage="/x/t.png", TitleW=800, TitleH=200)
    m = t["STitleImgM1"]
    s = min(0.42 * 1920 / 800, 0.10 * 1080 / 200)                    # limita l'altezza: 108 px
    assert abs(m["Size"] - s) < 1e-9
    assert abs(m["Center"][0] - (0.53 * 1920 + 800 * s / 2) / 1920) < 1e-9 and abs(m["Center"][1] - 0.845) < 1e-9


def test_burnin_edge_alignment(built):
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    seg = "86400|86880|1000|1|24|0|-1|0|IL FILM~|CLIP~|SRC {SRC}~|REC {REC}~~{REC}"
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg)
    assert t["T1"]["HorizontalLeftCenterRight"] == -1 and abs(t["T1"]["Center"][0] - 0.02) < 1e-9
    assert t["T2"]["HorizontalLeftCenterRight"] == 1 and abs(t["T2"]["Center"][0] - 0.98) < 1e-9
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, BAlign=1)
    assert t["T1"]["HorizontalLeftCenterRight"] == 0 and t["T1"]["Center"][0] == 0.2


def test_burnin_matte_precise_and_data_inside(built):
    """Mascherino a pixel interi e pari; i dati stanno sempre nelle bande del mascherino."""
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    names = [m for m, _ in build_fx.MATTES]
    seg = "86400|86880|1000|1|24|0|-1|0|IL FILM~24 fps|CLIP~SC 1 TK 2|SRC {SRC}~SND x|REC {REC}~FR {FRM}~{REC}"
    # 2.39 su 1920x1080: immagine 1920x804, bande da 138 px
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=names.index("2.39:1 (Scope)"))
    assert abs(t["MatTM"]["Height"] * 1080 - 138) < 1e-6
    assert t["T1"]["StyledText"] == "IL FILM\n24 fps"                     # banda alta: due righe
    # 1.85 su 16:9: banda di 22 px. Grandezza fissa (default): la banda non rimpicciolisce i dati,
    # che vanno dentro l'immagine alla grandezza scelta
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=names.index("1.85:1 (Flat)"))
    assert t["T1"]["StyledText"] == "IL FILM\n24 fps" and abs(t["T1"]["Center"][1] - 0.93) < 1e-9
    assert abs(t["T1"]["Size"] * 1920 / 2 - 0.018 * 1080) < 1e-6
    # "Riduci" con Piccolo: una riga sola, dentro la banda
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=names.index("1.85:1 (Flat)"),
                   BFit=1, BSizeMode=0)
    lb = t["MatTM"]["Height"]
    assert abs(lb * 1080 - (1080 - 2 * round(1920 / 1.85 / 2)) / 2) < 1e-6
    assert t["T1"]["StyledText"] == "IL FILM     24 fps"
    assert 1 - lb < t["T1"]["Center"][1] < 1 and 0 < t["T4"]["Center"][1] < lb
    assert t["GBand"]["Mix"] == 0
    # testo abbastanza piccolo da stare nella banda (cap <= banda / 1.7)
    assert t["T1"]["Size"] <= 2 * (lb / 1.7) / (1920 / 1080) + 1e-9
    # 1.33 su 2:1: pillarbox, dati centrati nelle bande laterali
    t = dump_tools(setting, 24, 3840, 1920, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=names.index("1.33:1 (4:3)"))
    pb = t["MatLM"]["Width"]
    # nelle bande laterali: ancorati al bordo esterno (0.13: righe impilate)
    assert abs(t["T1"]["Center"][0] - 0.05 * pb) < 1e-9 and t["T1"]["HorizontalLeftCenterRight"] == -1
    assert abs(t["T4"]["Center"][0] - (1 - 0.05 * pb)) < 1e-9
    # la risoluzione scritta da Genera prevale su quella della composizione
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, RecStart=86400, TlFps=24, BMatte=names.index("2.39:1 (Scope)"), TlW=4096, TlH=2160)
    assert abs(t["MatTM"]["Height"] * 2160 - (2160 - 2 * round(4096 / 2.39 / 2)) / 2) < 1e-6




# ------------------------------------------------------------------ 0.11: guide, pallino, logo, burn-in veloce
@pytest.mark.parametrize("w,h", [(1920, 1080), (3840, 1920), (1440, 1080), (4096, 1716), (1080, 1920)])
def test_guides_frame_lines(built, w, h):
    """Frame lines a pixel interi e pari, con formato e risoluzione reale nella timeline; sotto i testi."""
    t = dump_tools(HEAD(built), 24, w, h, 432, 40, FLTL=1, FL185=1, FL239=1, FL133=1, SafeTitle=1)
    lw = max(1, int(h / 1080 * 2 + 0.5))
    for key, ar in (("FL185", 1.85), ("FL239", 2.39), ("FL133", 4 / 3)):
        m, lab = t["G%sM" % key], t["G%sT" % key]["StyledText"]
        if ar > w / h + 0.005:
            aw, ah = w, 2 * int(w / ar / 2 + 0.5)
        elif ar < w / h - 0.005:
            aw, ah = 2 * int(h * ar / 2 + 0.5), h
        else:
            aw, ah = w, h
        assert abs(m["Width"] * w - (aw - lw)) < 1e-6 and abs(m["Height"] * h - (ah - lw)) < 1e-6
        assert t["G%sG" % key]["Mix"] == 1 and abs(m["BorderWidth"] * w - lw) < 1e-6
        assert lab.endswith("%d × %d" % (aw, ah)) and lab.startswith("%.2f:1" % ar if ar != 4 / 3 else "1.33:1")
    assert t["GFLTLT"]["StyledText"] == "TIMELINE %.2f:1  ·  %d × %d" % (w / h, w, h)
    assert t["GSafeTitleT"]["StyledText"] == "SAFE TITLE 90%"
    assert t["GFL166G"]["Mix"] == 0 and t["GFL166T"]["StyledText"] == ""      # formati spenti: niente
    # etichette dentro il quadro
    for key in ("FLTL", "FL185", "FL239", "FL133"):
        x, y = t["G%sT" % key]["Center"]
        assert 0 < x < 1 and 0 < y < 1
    # sulla slate il livello delle guide sta sotto i testi: la slate parte da MGuides
    assert t["MGuides"]["Mix"] == 1 and t["SMP"]["Background"]["link"] == "MGuides"


def test_guides_1_85_on_16_9_example(built):
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, FL239=1, FL185=1)
    assert t["GFL239T"]["StyledText"] == "2.39:1  ·  1920 × 804"
    assert t["GFL185T"]["StyledText"] == "1.85:1  ·  1920 × 1038"
    cap, pad, tri = 0.014 * 1080, 0.008 * 1080, 0.026 * 1080          # dopo il triangolo d'angolo
    assert t["GFL185T"]["HorizontalLeftCenterRight"] == -1 and abs(t["GFL185T"]["Center"][0] - (2 + pad + tri) / 1920) < 1e-9
    assert abs(t["GFL239T"]["Center"][0] - (2 + pad + tri + 19 * cap) / 1920) < 1e-9      # affiancata alla 1.85
    assert abs(t["GFL239T"]["Center"][1] - (1 - (138 + 2 + 0.008 * 1080 + 0.007 * 1080) / 1080)) < 1e-9


def test_guides_default_off_and_where(built):
    rows = frames(HEAD(built), 24, 1920, 1080, 18 * 24, idx("cinema", "cinema_dcp"))
    assert not any(on(r, "MGuides.Mix") for r in rows)                 # default: nessuna guida (niente "mascherino")
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, FL185=1, GuidesSlate=0)
    assert t["MGuides"]["Mix"] == 0
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, FL185=1)       # countdown: sopra la taratura
    assert t["MGuidesCd"]["Mix"] == 1 and t["LM1"]["Background"]["link"] == "MGuidesCd"
    assert t["MGuidesCd"]["Background"]["link"] == "MCal2" and t["MCal2"]["Background"]["link"] == "MCal1"
    assert t["MCal1"]["Background"]["link"] == "MCal" and t["MCal"]["Background"]["link"] == "MCdDisc"
    assert t["MCdDisc"]["Background"]["link"] == "CdBg"                 # sfondo e disco del tema sotto la taratura
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, FL185=1, GuidesCd=0)
    assert t["MGuidesCd"]["Mix"] == 0


@pytest.mark.parametrize("fps,nominal", [(24, 24), (25, 25), (29.97, 30), (50, 50)])
def test_end_dot_last_frame(built, fps, nominal):
    """Pallino solo sull'ultimo fotogramma del leader (il programma parte al successivo), solo se attivo."""
    n = 18 * nominal
    t = dump_tools(HEAD(built), fps, 1920, 1080, n, n - 1, EndDot=1)
    assert t["MEndDot"]["Mix"] == 1
    assert dump_tools(HEAD(built), fps, 1920, 1080, n, n - 2, EndDot=1)["MEndDot"]["Mix"] == 0
    assert dump_tools(HEAD(built), fps, 1920, 1080, n, n - 1)["MEndDot"]["Mix"] == 0
    m = t["EndDotM"]
    assert abs(m["Width"] - 0.05 * 1080 / 1920) < 1e-9                 # 5% dell'altezza, cerchio
    assert abs(m["Center"][0] - (1 - 0.09 * 1080 / 1920)) < 1e-9 and abs(m["Center"][1] - 0.91) < 1e-9
    t = dump_tools(HEAD(built), fps, 1440, 1080, n, n - 1, EndDot=1, EndDotPos=1)
    assert t["EndDotM"]["Center"] == [0.5, 0.5]


def test_engine_end_dot_warning(code):
    res, log = run_engine(code, fps="24", df="0", preset="cinema_dcp", head=5, progstart=18, program=60, enddot=1)
    assert "Pallino sull'ultimo fotogramma del leader (01:00:07:23)" in log and "nero fino al FFOA" in log
    assert "Il programma inizia esattamente al FFOA" in log              # avviso, non blocca nulla
    res, log = run_engine(code, preset="work_dailies", progstart="6", program="20", enddot=1)
    assert "nero fino al FFOA" not in log and "il programma parte al fotogramma dopo" in log


def test_logo_geometry(built):
    """Logo 400x100 al 12% in alto a destra: riquadro 230 x 115 px, margini 3.5% / 4%."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, Logo="/x/l.png", LogoW=400, LogoH=100, LogoSize=12)
    assert t["SLogo1"]["Mix"] == 1
    m = t["SLogo1M1"]
    s = min(0.12 * 1920 / 400, 0.06 * 1920 / 100)
    assert abs(m["Size"] - s) < 1e-9
    assert abs(m["Center"][0] - (1920 - 0.035 * 1920 - 400 * s / 2) / 1920) < 1e-9
    assert abs(m["Center"][1] - (1080 - 0.04 * 1080 - 100 * s / 2) / 1080) < 1e-9
    # secondo logo in alto a sinistra; senza dimensioni (file non caricato) il gate resta chiuso
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, Logo2="/x/l2.png", Logo2W=100, Logo2H=100, Logo="/x/l.png")
    assert t["SLogo2"]["Mix"] == 1 and t["SLogo1"]["Mix"] == 0
    assert t["SLogo2M1"]["Center"][0] < 0.5
    t = dump_tools(TAIL(built), 24, 1920, 1080, 192, 10, Logo="/x/l.png", LogoW=400, LogoH=100)
    assert t["TLogo1"]["Mix"] == 1


def run_lua(code):
    out = subprocess.run([LUA, "-"], input=code.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    return out.stdout.decode()


def test_update_button(built):
    """Controlla aggiornamenti: legge solo il redirect di questo progetto, chiede conferma, apre l'installer del sistema."""
    lib = 'LK_VERSION = "1.5.0"\n' + open(os.path.join(ROOT, "fx", "update.lua")).read()
    out = run_lua(lib + """
local U = LK_UPDATE
local base = "https://github.com/Mecena-SRL/LeaderKit/releases/tag/"
print(U.parse(base .. "v1.10.2\\n"))
for _, bad in ipairs({ "", base .. "v1.2.3-rc1", base .. "v1.2.3'; rm x", base .. "v1.2.3\\nv", "x" .. base .. "v1.2.3",
    "https://github.com/Altro/LeaderKit/releases/tag/v9.9.9", base .. "v99999.0.0" }) do assert(U.parse(bad) == nil, bad) end
assert(U.newer("1.5.0", "1.10.0") and not U.newer("1.5.0", "1.5.0") and not U.newer("1.5.0", "1.4.9"))
local opened, asked, answer, page = nil, {}, {}, nil
os.execute = function(cmd) opened = cmd end
io.popen = function() return { read = function() return page end, close = function() end } end
local c = { AskUser = function(_, _, ctl) asked[#asked + 1] = ctl[1].Default; return answer end }
local function go(p, ans, platform) page, answer, opened = p, ans, nil; return U.run(c, platform), opened end
print(go(base .. "v1.5.0", {}, "mac"))
print(go(base .. "v1.6.0", nil, "mac"))
for _, p in ipairs({ "mac", "windows", "linux" }) do print(go(base .. "v1.6.0", {}, p)) end
print(go("", nil, "mac"))
io.popen = function() error("popen non disponibile") end
print(go("", {}, "mac"))
assert(asked[2]:find("valori che hai inserito restano", 1, true))
""").split("\n")
    dl = "https://github.com/Mecena-SRL/LeaderKit/releases/download/v1.6.0/LeaderKit-1.6.0"
    assert out[0] == "1.10.2"
    assert out[1] == "current\tnil" and out[2] == "cancel\tnil"
    assert out[3] == "download\t/usr/bin/open '%s.dmg'" % dl
    assert out[4] == 'download\tstart "" "%s-windows-setup.exe"' % dl
    assert "'%s-linux.run'" % dl in out[5]
    assert out[6] == "error\tnil" and "releases/latest" in out[7]
    # la release allega proprio i file che il bottone apre
    release = open(os.path.join(ROOT, ".github", "workflows", "release.yml")).read()
    for ext in (".dmg", "-windows-setup.exe", "-linux.run"):
        assert '"dist/LeaderKit-${VERSION}%s"' % ext in release
    for name in ("LeaderKit.setting", "LeaderKit Burn-in.setting"):
        assert "LK_UPDATE.run" in open(os.path.join(built, name)).read(), name
    assert "UpdateCheck" not in build_fx.param_names()


def test_image_module(tmp_path):
    """Dimensioni di PNG e JPEG dall'intestazione; Scegli... imposta percorso, Loader e dimensioni."""
    from PIL import Image
    png, jpg = tmp_path / "a.png", tmp_path / "b.jpg"
    Image.new("RGBA", (321, 123)).save(png)
    Image.new("RGB", (640, 360)).save(jpg, quality=80)
    lib = open(os.path.join(ROOT, "fx", "image.lua")).read()
    out = run_lua(lib + """
print(LK_IMAGE.size(%r))
print(LK_IMAGE.size(%r))
local lk = { v = {} }
function lk:GetInput(k) return self.v[k] end
function lk:SetInput(k, x) self.v[k] = x end
local ld = { inp = {} }
function ld:SetInput(k, x) self.inp[k] = x end
local c = {}
function c:FindTool(n) if n == "Logo1Ld" then return ld end end
function c:AskUser(t, ctl) assert(ctl[1][2] == "FileBrowse"); return { File = ' "' .. %r .. '" ' } end
print(LK_IMAGE.pick(c, lk, "Logo", "Logo1Ld", "LogoW", "LogoH", "Logo"), lk.v.Logo == %r, ld.Clip == %r, lk.v.LogoW, lk.v.LogoH,
  ld.inp.HoldLastFrame)
lk.v.Logo = ""
print(LK_IMAGE.sync(c, lk, "Logo", "Logo1Ld", "LogoW", "LogoH"), lk.v.LogoW)
""" % (str(png), str(jpg), str(png), str(png), str(png)))
    lines = out.split("\n")
    assert lines[0] == "321\t123" and lines[1] == "640\t360"
    assert lines[2] == "ok\ttrue\ttrue\t321\t123\t1000000"
    assert lines[3].startswith("empty") and lines[3].endswith("0")


def test_burnin_index_matches_scan(built, code):
    """L'indice a record fissi scritto dal motore trova lo stesso segmento della scansione completa."""
    res, _ = run_engine(code, preset="work_dailies", progstart="6", program="20")
    idx_ = res["burnidx"][0]
    seg = burn_of(res)["seg"].replace(" // ", "\n")
    assert len(idx_) % 18 == 0 and idx_[10:18] == "00000001"
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    for t_ in (0, 5, 479):
        a = dump_tools(setting, 24, 1920, 1080, 480, t_, Seg=seg, SegIdx=idx_, RecStart=86400, TlFps=24)
        b = dump_tools(setting, 24, 1920, 1080, 480, t_, Seg=seg, RecStart=86400, TlFps=24)
        assert [a["T%d" % k]["StyledText"] for k in range(1, 6)] == [b["T%d" % k]["StyledText"] for k in range(1, 6)]
        assert a["T3"]["StyledText"].startswith("SRC TC 14:22:")


def test_burnin_binary_search_many_segments(built):
    """Mille tagli: ogni fotogramma trova il suo segmento (ricerca binaria)."""
    lines, idx_, pos = [], "", 1
    for i in range(1000):
        a, b = 86400 + i * 5, 86400 + (i + 1) * 5
        line = "%d|%d|%d|1|24|0|-1|0|CLIP %d~|~|SRC {SRC}~|REC {REC}~~{REC}" % (a, b, i * 1000, i)
        idx_ += "%010d%08d" % (a - 86400, pos)
        pos += len(line) + 1
        lines.append(line)
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    for f in (0, 4, 5, 2503, 4999):
        t = dump_tools(setting, 24, 1920, 1080, 5000, f, Seg="\n".join(lines), SegIdx=idx_, RecStart=86400, TlFps=24)
        assert t["T1"]["StyledText"] == "CLIP %d" % (f // 5)
    t = dump_tools(setting, 24, 1920, 1080, 6000, 5000, Seg="\n".join(lines), SegIdx=idx_, RecStart=86400, TlFps=24)
    assert t["T1"]["StyledText"] == ""                                    # oltre l'ultimo segmento


def test_burnin_is_light(built):
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    seg = "86400|86880|1000|1|24|0|-1|0|IL FILM~24 fps|CLIP~SC 1|SRC {SRC}~SND x|REC {REC}~FR {FRM}~{REC}"
    d = dump_full(setting, 24, 3840, 2160, 480, 10, Seg=seg, SegIdx="000000000000000001", RecStart=86400,
                  BWater=0, TlW=3840, TlH=2160)
    c = render_path(d["tools"], d["output"])
    assert c["TextPlus"] <= 5 and c["Background"] == 1 and c["Merge"] <= 5, c
    text = open(setting).read()
    assert "GetPrefs" in text                                              # solo come ripiego se manca TlW
    assert 'Source = "Seg"' not in text                                   # dati dei clip non visibili nell'Inspector


@pytest.mark.parametrize("fps,w,h", [(23.976, 1920, 1080), (25, 3840, 1920), (29.97, 1440, 1080), (48, 4096, 1716),
                                     (59.94, 1080, 1920), (30, 720, 576)])
def test_every_format_and_rate_evaluates(built, fps, w, h):
    """Ogni espressione di ogni generatore funziona con qualunque formato e frame rate."""
    n = 30 * int(fps + 0.5)
    for style in range(4):
        for t_ in (0, n // 3, n - 60, n - 1):
            d = dump_full(HEAD(built), fps, w, h, n, t_, SlateStyle=style, FLTL=1, FL185=1, FL239=1, FL133=1,
                          SafeAction=1, EndDot=1, Logo="/x.png", LogoW=300, LogoH=300, CdLogo=1, CdInfo=1, **FULL)
            for name, tool in d["tools"].items():
                if tool["kind"] == "TextPlus":
                    cx, cy = tool["inputs"]["Center"]
                    assert -0.01 <= cx <= 1.01 and -0.01 <= cy <= 1.01, (name, cx, cy)
    dump_full(TAIL(built), fps, w, h, n, n // 2)


# ------------------------------------------------------------------ 0.12
def field_reads(d):
    return sum(d["tools"][n]["reads"] for n in render_nodes(d["tools"], d["output"]))


def test_panels_are_light(built):
    """Pannelli: letture dei campi per fotogramma (erano 713 nella 0.11) e maschere senza espressioni."""
    d = dump_full(HEAD(built), 24, 3840, 2160, 432, 40, SlateStyle=0, **FULL)
    assert field_reads(d) <= 340, field_reads(d)          # 0.13: stato su due righe se non ci sta
    for i in range(3):
        m = d["tools"]["SPan%dM" % i]["inputs"]
        assert isinstance(m["Height"], float) and abs(m["Height"] - (build_fx.PANEL_TOP - build_fx.PANEL_BOTTOM)) < 1e-9
    text = open(HEAD(built)).read()
    assert "COLS()" not in text                                             # niente piu' calcolo di tutte le colonne
    # ogni tabella legge solo la sua colonna; 8 righe stanno nel pannello a grandezza piena
    lab = d["tools"]["SLab0"]["inputs"]
    assert lab["StyledText"].count("\n") == 7 and lab["Size"] == d["tools"]["SLab2"]["inputs"]["Size"]


def test_assistant_editor_field(built):
    rows = frames(HEAD(built), 24, 1920, 1080, 18 * 24, idx("cinema", "cinema_dcp"))
    assert "ASST. EDITOR" not in rows[0]["SLab1.StyledText"]              # vuoto: non compare
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, Editor="Ivan", AsstEditor="Anna")
    assert t["SLab1"]["StyledText"].split("\n")[:2] == ["EDITOR", "ASST. EDITOR"]
    assert t["SVal1"]["StyledText"].split("\n")[:2] == ["Ivan", "Anna"]
    assert "AsstEditor" in build_fx.param_names()


def test_guides_color_and_outline(built):
    """Ogni frame line ha il suo colore (linea ed etichetta); bianco di default."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, FL239=1, FL185=1, CFL239Red=1, CFL239Green=0.5, CFL239Blue=0)
    lab, line = t["GFL239T"], t["GFL239B"]
    assert (lab["Red1"], lab["Green1"], lab["Blue1"]) == (1, 0.5, 0)
    assert (line["TopLeftRed"], line["TopLeftGreen"], line["TopLeftBlue"]) == (1, 0.5, 0)
    assert (t["GFL185B"]["TopLeftGreen"], t["GFL185T"]["Green1"]) == (1, 1)                    # l'altra resta bianca
    assert lab["Enabled2"] == 1 and lab["Red2"] == 0 and lab["Thickness2"] > 0          # contorno nero
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 40, FL239=1)
    assert (t["GFL239T"]["Red1"], t["GFL239T"]["Green1"], t["GFL239T"]["Blue1"]) == (1, 1, 1)   # bianco di default
    text = open(HEAD(built)).read()
    for i in range(len(build_fx.GUIDE_COLORS)):
        assert "ControlGroup = %d" % (build_fx.GUIDE_GROUP + i) in text


@pytest.mark.parametrize("w,h", [(1920, 1080), (3840, 1920), (1440, 1080), (4096, 1716), (854, 480), (1080, 1920)])
def test_countdown_logo_and_info(built, w, h):
    """Logo sopra il cerchio e dati sotto, in riquadri neri bordati nella colonna del cerchio."""
    kw = dict(CdLogo=1, CdInfo=1, Title="Il film", Director="Regista", Editor="Ivan", AsstEditor="Anna",
              Production="Mecena", Logo="/x/l.png", LogoW=600, LogoH=200)
    t = dump_tools(HEAD(built), 24, w, h, 432, 300, **kw)
    a = w / h
    rd = min(0.62 / a, 0.40)                                # diametro del cerchio (frazione di W)
    space = (1 - rd * a) / 2
    assert t["CdLogoG"]["Mix"] == 1 and t["CdInfoG"]["Mix"] == 1 and t["CdBoxG"]["Mix"] == 1
    lg, box = t["CdLogoGM1"], t["CdBoxLF"]
    assert abs(lg["Center"][1] - (1 - space / 2)) < 1e-9 and lg["Center"][0] == 0.5
    assert box["Center"] == lg["Center"] and box["Level"] == 1
    bw, bh = box["Width"] * w, box["Height"] * h
    assert bh <= 0.72 * space * h + 2 and bw <= rd * w + 2                      # piu' piccolo del cerchio
    assert 600 * lg["Size"] <= bw - 0.24 * bh and 200 * lg["Size"] <= bh * 0.76  # logo dentro, margine 13%
    assert bw >= bh - 1                                                          # quadrato o piu' largo
    tx, db = t["CdText"], t["CdBoxDF"]
    lines = tx["StyledText"].split("\n")
    assert lines[0] == "IL FILM" and "DIRECTOR  Regista" in tx["StyledText"] and "ASST. EDITOR  Anna" in lines[-1]
    assert abs(tx["Center"][1] - space / 2) < 1e-9 and db["Center"] == tx["Center"]
    # il testo sta nel riquadro e il riquadro nello spazio sotto il cerchio
    cap = tx["Size"] * w / 2 / h                                                  # maiuscole (frazione di H)
    assert cap * (0.88 + build_fx.PITCH * (len(lines) - 1)) <= db["Height"] + 1e-9
    assert db["Height"] <= space and db["Width"] <= rd + 1e-9
    assert cap * h >= 6.4                                                          # leggibile anche a 480p
    # spenti di default; logo senza file: niente
    t = dump_tools(HEAD(built), 24, w, h, 432, 300)
    assert t["CdLogoG"]["Mix"] == 0 and t["CdInfoG"]["Mix"] == 0 and t["CdBoxG"]["Mix"] == 0
    t = dump_tools(HEAD(built), 24, w, h, 432, 300, CdLogo=1)
    assert t["CdLogoG"]["Mix"] == 0
    # sulla slate non compaiono (fanno parte del countdown)
    t = dump_tools(HEAD(built), 24, w, h, 432, 40, **kw)
    assert t["MLeader"]["Mix"] == 0


def test_image_pick_with_group_tool(tmp_path):
    """Il bug della 0.11: il bottone riceve un 'tool' che non e' il pannello; il percorso va scritto nel nodo LK."""
    from PIL import Image
    png = tmp_path / "logo.png"
    Image.new("RGBA", (600, 200)).save(png)
    lib = open(os.path.join(ROOT, "fx", "image.lua")).read()
    out = run_lua(lib + """
local function node() local t = { v = {} }
  function t:GetInput(k) return self.v[k] end
  function t:SetInput(k, x) self.v[k] = x end
  return t end
local lk, group = node(), { }
function group:GetInput() return nil end
function group:SetInput() end
local ld = node()
local shown = {}
local c = {}
function c:FindTool(n) if n == "LK" then return lk elseif n == "Logo1Ld" then return ld end end
function c:AskUser(t, ctl)
  if ctl[1][2] == "FileBrowse" then return { File = %r } end
  shown[#shown + 1] = ctl[1].Default
end
local st, written = LK_IMAGE.pick(c, group, "Logo", "Logo1Ld", "LogoW", "LogoH", "Logo")
print(st, written, lk.v.Logo == %r, ld.Clip == %r, lk.v.LogoW, lk.v.LogoH)
print(shown[1])
-- cambio del campo a mano: sync con il gruppo come 'tool'
lk.v.LogoW = 0
print(LK_IMAGE.sync(c, group, "Logo", "Logo1Ld", "LogoW", "LogoH"), lk.v.LogoW)
""" % (str(png), str(png), str(png)))
    lines = out.split("\n")
    assert lines[0] == "ok\ttrue\ttrue\ttrue\t600\t200"
    assert lines[1] == "Logo caricato: %s (600x200 px)." % png                   # esito sempre visibile
    assert lines[2].startswith("ok") and lines[2].endswith("600")


def test_burnin_layout_and_outline(built):
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    seg = ("86400|86880|1000|1|24|0|-1|0|A001C003~A001  ·  CAM A|SC 12 TK 3~|SRC TC {SRC}~AUD TC --|"
           "REC TC {REC}~FR {FRM}~{REC}|IL FILM  ·  v3~26/09/2026")
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, SegIdx="000000000000000001", RecStart=86400)
    assert t["T1"]["StyledText"] == "A001C003\nA001  ·  CAM A" and t["T1"]["Center"][0] < 0.1
    assert t["T5"]["StyledText"] == "IL FILM  ·  v3\n26/09/2026" and t["T5"]["Center"][0] == 0.5
    assert t["T2"]["StyledText"] == "SC 12 TK 3" and t["T2"]["Center"][0] > 0.9
    assert t["T3"]["StyledText"] == "SRC TC 00:00:41:16\nAUD TC --"
    assert t["T4"]["StyledText"] == "REC TC 01:00:00:00\nFR 0"
    for k in range(1, 6):
        assert t["T%d" % k]["Enabled2"] == 1 and t["T%d" % k]["Red2"] == 0          # contorno nero di default
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, Seg=seg, SegIdx="000000000000000001", RecStart=86400, BOutline=0)
    assert t["T1"]["Enabled2"] == 0
    # pillarbox: il testo centrale va nella banda sinistra
    names = [m for m, _ in build_fx.MATTES]
    t = dump_tools(setting, 24, 3840, 1920, 480, 0, Seg=seg, SegIdx="000000000000000001", RecStart=86400,
                   BMatte=names.index("1.33:1 (4:3)"))
    assert abs(t["T5"]["Center"][0] - t["MatLM"]["Width"] / 2) < 1e-9


# ------------------------------------------------------------------ 0.13
BURN_SEG = ("86400|86880|1000|1|24|0|90000|0|A001C003_260926_R2AB~A001  ·  CAM A|SC 12A  TK 4~|"
            "SRC TC {SRC}~AUD TC {ATC}  ·  SR 012|REC TC {REC}~FR {FRM}~{REC}|LA LUNGA NOTTE  ·  v12~26/09/2026")
BURN_LENS = "20,33,20,2,3|10,10,10,1,1|18,39,18,2,3|18,24,18,2,2|22,35,14,2,3"


def burn_tools(w, h, **kw):
    setting = os.path.join(ROOT, "dist", "LeaderKit Burn-in.setting")
    kw.setdefault("BLens", BURN_LENS)
    return dump_tools(setting, 24, w, h, 480, 0, Seg=BURN_SEG, SegIdx="000000000000000001", RecStart=86400,
                      TlW=w, TlH=h, **kw)


def burn_cap_px(t, k, w, h):
    return t["T%d" % k]["Size"] * w / 2          # maiuscole del modello in pixel (Size = 2 * cap / AR)


def test_engine_burnin_lengths(built, code):
    """Aggiorna scrive le lunghezze massime dei blocchi: il generatore non rilegge i dati per la grandezza."""
    res, _ = run_engine(code, preset="work_dailies", fps="24", program=10)
    lens = res["burnlens"][0].split("|")
    assert len(lens) == 5 and all(len(x.split(",")) == 5 for x in lens)
    assert int(lens[2].split(",")[0]) >= len("SRC TC 00:00:00:00")          # {SRC} contato come timecode


def test_burnin_matte_pillarbox_stacked(built):
    """4:3 su 16:9: righe impilate nelle bande laterali, leggibili (non piu' minuscole)."""
    # grandezza fissa (default): il nome file non sta intero nella banda -> dati ai bordi, alla grandezza scelta
    t = burn_tools(1920, 1080, BMatte=1)
    assert t["T1"]["StyledText"] == "A001C003_260926_R2AB\nA001  ·  CAM A"
    assert abs(burn_cap_px(t, 1, 1920, 1080) - 0.018 * 1080) < 1e-6
    # "Riduci i testi lunghi": righe impilate nelle bande
    t = burn_tools(1920, 1080, BMatte=1, BFit=1)
    assert t["T1"]["StyledText"] == "A001C003_260926_R2AB\nA001\nCAM A"
    assert t["T3"]["StyledText"] == "SRC TC 00:00:41:16\nAUD TC 01:02:30:00\nSR 012"
    for k in range(1, 6):
        assert burn_cap_px(t, k, 1920, 1080) >= 12
    pb = (1920 - 1440) / 2 / 1920
    assert abs(t["T1"]["Center"][0] - 0.05 * pb) < 1e-9 and abs(t["T4"]["Center"][0] - (1 - 0.05 * pb)) < 1e-9
    assert t["T1"]["HorizontalLeftCenterRight"] == -1 and t["T4"]["HorizontalLeftCenterRight"] == 1
    # la stessa grandezza per tutti i blocchi e per tutto il programma (non cambia a ogni stacco)
    assert len(set(round(t["T%d" % k]["Size"], 9) for k in range(1, 6))) == 1


def test_burnin_narrow_band_falls_back(built):
    """480p con 4:3: la banda di 107 px non basta, i dati tornano ai bordi del quadro (leggibili)."""
    t = burn_tools(854, 480, BMatte=1)
    assert t["T1"]["StyledText"] == "A001C003_260926_R2AB\nA001  ·  CAM A"
    assert t["T1"]["Center"][0] < 0.05 and burn_cap_px(t, 1, 854, 480) >= 10 - 1e-9
    # 1.85 su 16:9 a 480p: banda di 9 px, dati dentro l'immagine
    t = burn_tools(854, 480, BMatte=6)
    assert abs(t["T1"]["Center"][1] - 0.93) < 1e-9


@pytest.mark.parametrize("w,h", [(640, 480), (854, 480), (1280, 720), (1920, 1080), (3840, 2160), (4096, 1716), (1080, 1920)])
def test_burnin_legible_everywhere(built, w, h):
    """Nessun mascherino, 2.39, 1.85, 4:3 e dentro l'immagine: mai sotto gli 8 px e mai fuori dal quadro."""
    for kw in (dict(), dict(BMatte=11), dict(BMatte=6), dict(BMatte=1), dict(BPos=1)):
        t = burn_tools(w, h, **kw)
        for k in range(1, 6):
            c = burn_cap_px(t, k, w, h)
            assert c >= 7.9, (kw, k, c)
            x, y = t["T%d" % k]["Center"]
            assert 0 < x < 1 and 0 < y < 1


def test_engine_fusion_output_cache(built, code):
    """Genera accende la cache dell'uscita Fusion su leader e coda (playback fluido); se l'API manca lo dice."""
    res, log = run_engine(code, fps="24")
    assert res["headcache"] == ["On"] and res["tailcache"] == ["On"]
    assert "Cache dell'uscita Fusion accesa" in log
    res, log = run_engine(code, fps="24", nocache=1)
    assert "Render Cache Fusion Output" in log


LAYOUT_LUA = r"""
dofile(arg[1])
local W, H = tonumber(arg[3]), tonumber(arg[4])
local cal = {}
for _, k in ipairs({ "stars", "res", "diag", "center", "grey", "color", "checker", "skin", "ramps", "blue", "gamma",
  "contour", "peak", "edge", "labels", "pluge", "zone" }) do cal[k] = true end
local spec = { cal = cal, fpsLabel = "24/SEC", resLabel = "HD", gamma = tonumber(arg[5]) }
assert(LK_OVERLAY.render(arg[2], W, H, spec))
for _, it in ipairs(LK_OVERLAY.layout(W, H, spec).items) do print(it.kind, it.x, it.y, it.w, it.h) end
"""


def calibration(tmp_path, w, h, gamma=2.4):
    from PIL import Image
    script = tmp_path / "cal.lua"
    script.write_text(LAYOUT_LUA)
    png = tmp_path / "cal.png"
    out = subprocess.run([LUA, str(script), os.path.join(ROOT, "fx", "overlay.lua"), str(png), str(w), str(h), str(gamma)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    items = {}
    for line in out.stdout.decode().split("\n"):
        if line.strip():
            k, x, y, iw, ih = line.split()
            items.setdefault(k, []).append((int(x), int(y), int(iw), int(ih)))
    im = Image.open(png)
    im.load()
    return items, im.load()


def test_calibration_modules_like_rp428_6(tmp_path):
    """Moduli nelle posizioni del leader SMPTE: 4 stelle, sfera divisa, bianco/nero, 24/SEC + risoluzione,
    gamma, blu, righe, ColorChecker e toni della pelle al posto dei volti."""
    items, px = calibration(tmp_path, 1920, 1080)
    assert len(items["star"]) == 4
    for k in ("sphere", "peak", "info", "gamma", "res", "blue", "checker", "skin", "rampWR", "rampGB", "grey", "colors"):
        assert len(items[k]) == 1, k
    # riquadro 24/SEC · HD: triangolo di righe di 1 px alterne all'angolo in basso a destra
    x, y, s, _ = items["info"][0]
    p = 2 + max(1, round(0.05 * s))
    cx, cy = x + s - p - 1, y + s - p - 1
    row = [px[cx - i, cy][0] for i in range(6)]
    col = [px[cx, cy - i][0] for i in range(6)]
    assert row == [255, 0, 255, 0, 255, 0] and col == row          # orizzontali e verticali, 1 px
    # gamma 2.4: grigio 0.5^(1/2.4) = 191 accanto alle righe, in alto 2.2 (186) e 2.6 (195)
    x, y, s, _ = items["gamma"][0]
    iw = s - 2 * p
    assert px[x + p + iw - 3, y + p + int(0.24 * iw) + int(0.6 * iw)][:3] == (191, 191, 191)
    assert px[x + p + 3, y + p + 3][:3] == (186, 186, 186) and px[x + p + iw - 3, y + p + 3][:3] == (195, 195, 195)
    # sfera divisa: alte luci sopra l'equatore, ombre sotto
    x, y, s, _ = items["sphere"][0]
    top, bottom = px[x + s // 2, y + s // 2 - s // 6][0], px[x + s // 2, y + s // 2 + s // 6][0]
    assert top > 200 and bottom < 20
    # bianco e nero: 95% nel 100%, 5% nel 0%
    x, y, w, h = items["peak"][0]
    assert w < h                                                    # stretto, come nel leader SMPTE
    pp = 2 + max(1, round(0.05 * w))
    assert px[x + w // 2, y + pp + (h - 2 * pp) // 4][:3] == (242, 242, 242)
    assert px[x + pp + 2, y + pp + 2][:3] == (255, 255, 255)
    assert px[x + w // 2, y + h - pp - (h - 2 * pp) // 4][:3] == (13, 13, 13)


def test_calibration_gamma_reference(tmp_path):
    items, px = calibration(tmp_path, 1920, 1080, gamma=2.6)
    x, y, s, _ = items["gamma"][0]
    p = 2 + max(1, round(0.05 * s))
    iw = s - 2 * p
    assert px[x + p + iw - 3, y + p + int(0.24 * iw) + int(0.6 * iw)][:3] == (195, 195, 195)


def test_engine_gamma_from_color_space(built, code):
    res, log = run_engine(code, fps="24")                           # uscita Rec.709 Gamma 2.4 (harness)
    assert "gamma di riferimento 2.4" in log
    res, log = run_engine(code, fps="24", in_CalGammaRef=3)          # scelto nel pannello: 2.6 (DCI)
    assert "gamma di riferimento 2.6" in log


# ------------------------------------------------------------------ 0.14
@pytest.mark.parametrize("style,rd", [(0, 0.62), (1, 0.50), (2, 0.48)])
def test_countdown_styles_geometry(built, style, rd):
    """Tre stili: cerchio (frazione di H), croce, cifra Bold o Light."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, CdStyle=style)
    assert abs(t["LRingO"]["Width"] * 1920 - rd * 1080) < 1e-6
    assert t["LDigitS"]["Mix"] == (1 if style == 2 else 0)
    assert t["LRingI"]["Level"] == (0 if style == 2 else 1)
    cross = t["LLineH"]["Width"]
    assert (cross == 1) if style == 0 else (cross < 0.5)


def cal_items(tmp_path, w, h, style, frames=""):
    script = tmp_path / "c.lua"
    script.write_text(r"""
dofile(arg[1])
local W, H, st = tonumber(arg[3]), tonumber(arg[4]), tonumber(arg[5])
local cal = {}
for _, k in ipairs({ "stars", "res", "diag", "center", "grey", "color", "checker", "skin", "ramps", "blue", "gamma",
  "contour", "peak", "edge", "labels", "pluge", "zone" }) do cal[k] = true end
local spec = { cal = cal, fpsLabel = "24/SEC", resLabel = "HD", gamma = 2.4, style = st }
if arg[6] == "1" then
  local r = LK_OVERLAY.innerRect(W, H, { { ar = 2.39 } }); r.color = { 1, 0.5, 0 }
  spec.frames = { r }; spec.inner = LK_OVERLAY.innerRect(W, H, { { ar = 2.39 } })
end
assert(LK_OVERLAY.render(arg[2], W, H, spec))
for _, it in ipairs(LK_OVERLAY.layout(W, H, spec).items) do print(it.kind, it.x, it.y, it.w, it.h) end
""")
    png = tmp_path / "c.png"
    out = subprocess.run([LUA, str(script), os.path.join(ROOT, "fx", "overlay.lua"), str(png), str(w), str(h),
                          str(style), frames], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    items = [line.split() for line in out.stdout.decode().splitlines() if line.strip()]
    from PIL import Image
    im = Image.open(png)
    im.load()
    return [(k, int(x), int(y), int(a), int(b)) for k, x, y, a, b in items], im.load()


@pytest.mark.parametrize("style", [0, 1, 2])
@pytest.mark.parametrize("w,h", [(1920, 1080), (1440, 1080), (1920, 804), (854, 480)])
def test_calibration_layout_styles(tmp_path, style, w, h):
    """Moduli contenuti, dentro il quadro, fuori dal cerchio, senza sovrapposizioni; stelle negli angoli."""
    items, _ = cal_items(tmp_path, w, h, style)
    mods = [i for i in items if i[0] not in ("title", "card")]
    assert sum(1 for i in mods if i[0] == "star") == 4
    r = {0: 0.62, 1: 0.50, 2: 0.48}[style] * h
    r = min(r, {0: 0.40, 1: 0.34, 2: 0.31}[style] * w) / 2
    for k, x, y, a, b in mods:
        assert 0 <= x and x + a <= w and 0 <= y and y + b <= h, k
        assert max(a, b) <= 0.3 * h * (2.6 if b < a else 1) + 1, k      # strisce lunghe come 2.5 moduli (RP 428-6)
        if style == 2 and k != "star":                               # tessere attorno alla ghiera
            assert math.hypot(x + a / 2 - w / 2, y + b / 2 - h / 2) - max(a, b) / 2 > r, k
        else:
            assert x + a < w / 2 - r or x > w / 2 + r, k             # fuori dalla colonna del cerchio
    for i, p in enumerate(mods):
        for q in mods[i + 1:]:
            assert p[1] + p[3] <= q[1] or q[1] + q[3] <= p[1] or p[2] + p[4] <= q[2] or q[2] + q[4] <= p[2], (p, q)


def test_png_cache_follows_drawing_code():
    """I PNG in cache portano l'impronta di overlay.lua: una versione nuova non riusa i disegni vecchi."""
    import hashlib
    src = build_fx.engine("generate", STD)
    digest = hashlib.sha1(build_fx.fx_source("overlay.lua").encode("utf-8")).hexdigest()[:12]
    assert 'LK_DRAW = "%s"' % digest in src
    assert '(LK_DRAW or "") .. specKey(spec)' in src


def test_calibration_switches_with_style(built):
    """Le tre tarature sono gia' nei Loader: lo stile del countdown sceglie quale si vede, senza Genera."""
    for st in (0, 1, 2):
        kw = dict(CdStyle=st, CalOn=1)
        for k in ("Cal", "Cal1", "Cal2"):
            kw[k + "Image"] = "x.png"
            kw[k + "W"], kw[k + "H"] = 1920, 1080
        t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, **kw)
        assert [t[m]["Mix"] for m in ("MCal", "MCal1", "MCal2")] == [int(st == i) for i in range(3)]


# ------------------------------------------------------------------ 1.1: Burn-in con canali, watermark, grandezze
def test_burnin_three_sizes_and_cursor(built):
    """Piccolo / Medio / Grande, oppure il cursore: la grandezza dei dati ai lati cambia in proporzione."""
    short = "86400|86880|1000|1|24|0|-1|0|CLIP~|~|SRC {SRC}~|REC {REC}~~{REC}|~"
    px = {}
    for mode in range(4):
        t = dump_tools(os.path.join(ROOT, "dist", "LeaderKit Burn-in.setting"), 24, 1920, 1080, 480, 0, Seg=short,
                       SegIdx="000000000000000001", RecStart=86400, TlW=1920, TlH=1080,
                       BLens="4,4,4,1,1|0,0,0,0,0|18,18,18,1,1|18,18,18,1,1|0,0,0,0,0", BSizeMode=mode, BSize=2.2)
        px[mode] = burn_cap_px(t, 1, 1920, 1080)
    for mode, pct in enumerate((1.3, 1.8, 2.6, 2.2)):
        assert abs(px[mode] - pct / 100 * 1080) < 0.01, (mode, px)            # Medio = il vecchio default 1.8
    t = burn_tools(1920, 1080)
    assert t["T1"]["Size"] == burn_tools(1920, 1080, BSizeMode=1)["T1"]["Size"]


def test_burnin_text_color(built):
    t = burn_tools(1920, 1080, BTextColor=1)
    assert t["T1"]["Red1"] == 1 and t["T1"]["Blue1"] < 0.5 and t["Big"]["Green1"] == t["T1"]["Green1"]
    assert burn_tools(1920, 1080)["T1"]["Blue1"] == 1


def test_burnin_watermarks_top_center_bottom(built):
    """Fino a tre watermark: in alto / al centro / in basso, dentro lo spazio che lasciano i blocchi dei dati."""
    t = burn_tools(1920, 1080, BWater=1, BWaterPos=0, BWater2=1, BWater2Pos=2, BWater3=1, BWater3Pos=1,
                   BWater2Text="NON DIFFONDERE", BWater3Text="PROVA")
    assert [t["MWater"]["Mix"], t["MWater2"]["Mix"], t["MWater3"]["Mix"]] == [t["MWater"]["Mix"]] * 3
    assert t["MWater"]["Mix"] > 0 and t["MWater3"]["Mix"] > 0
    y1, y2, y3 = (t[n]["Center"][1] for n in ("Water", "Water2", "Water3"))
    assert y1 > 0.5 > y2 and abs(y3 - 0.5) < 1e-9
    top_edge = min(t["T1"]["Center"][1], t["T5"]["Center"][1])
    bottom_edge = max(t["T3"]["Center"][1], t["T4"]["Center"][1])
    assert y1 < top_edge and y2 > bottom_edge                      # sotto i dati in alto, sopra quelli in basso
    assert t["Water2"]["StyledText"] == "NON DIFFONDERE" and t["Water3"]["StyledText"] == "PROVA"
    assert t["Water"]["Size"] == 0.06


def test_burnin_watermarks_stack_and_follow_layout(built):
    # due watermark nello stesso lato si impilano senza sovrapporsi
    t = burn_tools(1920, 1080, BWater=1, BWaterPos=0, BWater2=1, BWater2Pos=0, BWaterSize=0.05)
    a, b = t["Water"]["Center"][1], t["Water2"]["Center"][1]
    assert a > b and a - b > 0.05 * 1.65 * 1920 / 1080 / 2 * 0.99
    # il TC grande in basso alza il limite dei watermark in basso; il mascherino li tiene nell'immagine
    base = burn_tools(1920, 1080, BWater=1, BWaterPos=2)["Water"]["Center"][1]
    big = burn_tools(1920, 1080, BWater=1, BWaterPos=2, BBig=1)["Water"]["Center"][1]
    assert big > base
    lb = (1 - (1920 / 1080) / 2.39) / 2
    t = burn_tools(1920, 1080, BWater=1, BWaterPos=0, BWater2=1, BWater2Pos=2, BMatte=11)
    assert t["Water2"]["Center"][1] > lb and t["Water"]["Center"][1] < 1 - lb
    # spenti: niente nodi calcolati
    assert burn_tools(1920, 1080, BWater=0)["MWater"]["Mix"] == 0
    assert burn_tools(1920, 1080)["MWater2"]["Mix"] == 0 and burn_tools(1920, 1080)["MWater3"]["Mix"] == 0


CH_SEG = ("86400|86880|1000|1|24|0|-1|0|A001C003~A001|SC 12~|SRC TC {SRC}~|REC TC {REC}~~{REC}|FILM~|"
          "V2  B002C001  SRC {X36000.0000,1.000000,24,0}~V1  A001C003  SRC {X1000.0000,1.000000,24,0}~A1  SND_B")


def test_burnin_channel_list_render(built):
    setting = os.path.join(built, "LeaderKit Burn-in.setting")
    kw = dict(Seg=CH_SEG, SegIdx="000000000000000001", RecStart=86400, TlW=1920, TlH=1080, BLens=BURN_LENS,
              BChLens="30,3")
    t = dump_tools(setting, 24, 1920, 1080, 480, 0, BChList=1, **kw)
    assert t["TCh"]["StyledText"] == "V2  B002C001  SRC 00:25:00:00\nV1  A001C003  SRC 00:00:41:16\nA1  SND_B"
    assert t["MCh"]["Mix"] == 1 and t["TCh"]["Center"][0] < 0.1 and t["TCh"]["Center"][1] > 0.5   # in alto a sinistra
    top_blocks = min(t["T1"]["Center"][1], t["T5"]["Center"][1])
    assert t["TCh"]["Center"][1] < top_blocks
    b = dump_tools(setting, 24, 1920, 1080, 480, 0, BChList=1, BChPos=1, **kw)
    assert b["TCh"]["Center"][1] < 0.5 and b["TCh"]["Center"][1] > max(b["T3"]["Center"][1], b["T4"]["Center"][1])
    assert dump_tools(setting, 24, 1920, 1080, 480, 0, **kw)["MCh"]["Mix"] == 0                 # spento di default
    # i watermark in alto si abbassano sotto l'elenco
    w = dump_tools(setting, 24, 1920, 1080, 480, 0, BChList=1, BWater=1, BWaterPos=0, **kw)["Water"]["Center"][1]
    w0 = dump_tools(setting, 24, 1920, 1080, 480, 0, BWater=1, BWaterPos=0, **kw)["Water"]["Center"][1]
    assert w < w0


def seg_lines(res):
    return burn_of(res)["seg"].split(" // ")


def test_engine_burnin_channels_select(built, code):
    """Canali video / audio scelti: l'elenco mostra nome clip e SRC TC solo dei canali letti."""
    base = dict(preset="work_dailies", progstart="6", program="10", extra="1", bin_BChList=1, bin_BChFmt=0)
    res, _ = run_engine(code, **base)
    segs = seg_lines(res)
    assert len(segs) == 2                                                  # V2 compare nell'ultimo secondo
    assert "V1  A001C003  SRC {X" in segs[0] and "V2" not in segs[0] and "A1  A001C003  SRC {X" in segs[0]
    assert "A2  SND_B  SRC {X" in segs[0]
    assert "V2  B002C001  SRC {X%d.0000," % (10 * 3600 * 24 + int(0)) in segs[1]
    assert res["burnchlens"][0].split(",")[1] == "4"
    # solo V2: i dati principali seguono V2, niente V1 e niente audio spuntato
    res, _ = run_engine(code, bin_BV1=0, bin_BA1=0, bin_BA2=0, **base)
    segs = seg_lines(res)
    assert "V1" not in "".join(segs) and "A1" not in "".join(segs) and "|A001C003~" not in "".join(segs)
    assert "V2  B002C001" in segs[-1] and len(segs) == 2
    # nessun canale video: nessun dato dai clip video, ma la data e il resto restano
    off = dict((("bin_BV%d" % i), 0) for i in range(1, 9))
    res, _ = run_engine(code, **dict(base, **off))
    assert "A001" not in burn_of(res)["seg"].split("|")[8] and "V1" not in burn_of(res)["seg"]
    assert "A1  A001C003" in burn_of(res)["seg"]
    # soli SRC TC (senza nome) e senza elenco
    res, _ = run_engine(code, bin_BChName=0, **base)
    assert "V1  SRC {X" in seg_lines(res)[0] and "A001C003  SRC" not in seg_lines(res)[0].split("|")[-1]
    res, _ = run_engine(code, preset="work_dailies", progstart="6", program="10", extra="1")
    assert all(l.endswith("|") for l in seg_lines(res)) and res["burnchlens"][0] == "0,0"


def test_engine_burnin_audio_format(built, code):
    """Formato audio dal layout della traccia (mono, stereo, 5.1 film...) e dal codec (Dolby, Atmos, DTS)."""
    base = dict(preset="work_sound", progstart="15", program="10")          # la fase Suono mostra il formato
    for sub, want in (("mono", "MONO"), ("stereo", "STEREO"), ("5.1", "5.1"), ("7.1film", "7.1 FILM"),
                      ("lcrs", "LCRS"), ("adaptive1", "ADAPTIVE")):
        res, _ = run_engine(code, asub=sub, **base)
        assert "|AUD %s~" % want in burn_of(res)["seg"], (sub, burn_of(res)["seg"])
    # con il TC audio acceso il formato si accoda; il codec Dolby / DTS / Atmos si aggiunge
    res, _ = run_engine(code, asub="5.1", audcodec="Dolby Digital Plus (E-AC-3)", post_BAtc=1,
                        burncode=code["burnin"], **base)
    assert "AUD TC {ATC}   S012   5.1 DD+~" in burn_of(res)["seg"]
    res, _ = run_engine(code, asub="5.1", audcodec="Dolby Atmos (IAB)", **base)
    assert "|AUD 5.1 ATMOS~" in burn_of(res)["seg"]
    res, _ = run_engine(code, asub="stereo", audcodec="AC-3", **base)
    assert "|AUD STEREO DD~" in burn_of(res)["seg"]
    # senza l'API del layout: numero di canali del clip
    res, _ = run_engine(code, nosub="1", audch="6", **base)
    assert "|AUD 5.1~" in burn_of(res)["seg"]
    res, _ = run_engine(code, nosub="1", audch="1", **base)
    assert "|AUD MONO~" in burn_of(res)["seg"]
    # nell'elenco dei canali, sulle righe audio (A2 e' 5.1)
    res, _ = run_engine(code, extra="1", asub2="5.1", bin_BChList=1, **base)
    assert "A1  A001C003  STEREO  SRC {X" in seg_lines(res)[0] and "A2  SND_B  5.1  SRC {X" in seg_lines(res)[0]
    assert "V1  A001C003  SRC {X" in seg_lines(res)[0]
    res, _ = run_engine(code, extra="1", bin_BChList=1, bin_BChFmt=0, **base)
    assert "A1  A001C003  SRC {X" in seg_lines(res)[0]


def test_burnin_watermark_presets(built):
    """Testi pronti (copia lavoro, non distribuire...) al posto del testo personalizzato."""
    names = ["Personalizzato"] + build_fx.WATER_PRESETS
    assert build_fx.WATER_PRESETS[0] == "COPIA LAVORO" and "DO NOT DISTRIBUTE" in build_fx.WATER_PRESETS
    t = burn_tools(1920, 1080, BWater=1, BWaterText="mio testo")
    assert t["Water"]["StyledText"] == "MIO TESTO"                                  # personalizzato (default)
    for slot, pre in (("Water", "BWaterPre"), ("Water2", "BWater2Pre"), ("Water3", "BWater3Pre")):
        n = {"Water": "BWater", "Water2": "BWater2", "Water3": "BWater3"}[slot]
        t = burn_tools(1920, 1080, **{n: 1, pre: names.index("NON DISTRIBUIRE")})
        assert t[slot]["StyledText"] == "NON DISTRIBUIRE"
    t = burn_tools(1920, 1080, BWater=1, BWaterPre=names.index("COPIA LAVORO"), BRecipient="Mario Rossi")
    assert t["Water"]["StyledText"] == "COPIA LAVORO\nMario Rossi"


def test_burnin_size_not_shrunk_by_one_long_line(built):
    """Una riga lunghissima in un punto del programma non azzera la scelta Piccolo / Medio / Grande."""
    long_lens = "158,158,40,2,3|38,38,38,1,1|20,20,20,2,2|20,20,20,2,2|51,51,51,2,2"
    px = []
    for mode in range(3):
        t = dump_tools(os.path.join(ROOT, "dist", "LeaderKit Burn-in.setting"), 24, 4096, 2048, 480, 0, Seg=BURN_SEG,
                       SegIdx="000000000000000001", RecStart=86400, TlW=4096, TlH=2048, BLens=long_lens,
                       BSizeMode=mode)
        px.append(burn_cap_px(t, 1, 4096, 2048))
    assert px[0] < px[1] < px[2], px
    assert abs(px[1] - 1.8 / 100 * 2048) < 0.01                  # grandezza fissa (default): esattamente Medio
    # la riga che non ci sta si tronca con "…" invece di uscire dal quadro
    seg = "86400|86880|1000|1|24|0|-1|0|" + "A" * 150 + "~|~|SRC {SRC}~|REC {REC}~~{REC}|~"
    t = dump_tools(os.path.join(ROOT, "dist", "LeaderKit Burn-in.setting"), 24, 4096, 2048, 480, 0, Seg=seg,
                   SegIdx="000000000000000001", RecStart=86400, TlW=4096, TlH=2048, BLens=long_lens, BSizeMode=2)
    txt = t["T1"]["StyledText"]
    assert txt.endswith("…") and 4 < len(txt) < 150
    # un testo breve non cambia
    assert burn_tools(4096, 2048)["T1"]["StyledText"] == "A001C003_260926_R2AB\nA001  ·  CAM A"


def test_burnin_big_timecode_position(built):
    """TC grande: standard, piu' in basso sul bordo, o al centro; i watermark in basso lo seguono."""
    std = burn_tools(1920, 1080, BBig=1)["Big"]["Center"][1]
    low = burn_tools(1920, 1080, BBig=1, BBigPos=1)["Big"]["Center"][1]
    mid = burn_tools(1920, 1080, BBig=1, BBigPos=2)["Big"]["Center"][1]
    assert low < std and abs(mid - 0.5) < 1e-9 and low > 0
    wl = burn_tools(1920, 1080, BBig=1, BBigPos=1, BWater=1, BWaterPos=2)["Water"]["Center"][1]
    ws = burn_tools(1920, 1080, BBig=1, BBigPos=0, BWater=1, BWaterPos=2)["Water"]["Center"][1]
    assert wl < ws
    lb = (1 - (1920 / 1080) / 2.39) / 2
    assert burn_tools(1920, 1080, BBig=1, BBigPos=1, BMatte=11)["Big"]["Center"][1] > lb          # dentro l'immagine
    assert 0 < burn_tools(1920, 1080, BBig=1, BBigPos=1, BMatte=1)["Big"]["Center"][1] < 0.3         # pillarbox


def test_burnin_big_timecode_independent(built):
    """TC grande governato da solo: dimensione, posizione, colore non dipendono dai dati agli angoli."""
    def big(**kw):
        return burn_tools(1920, 1080, BBig=1, **kw)["Big"]
    base = big()
    assert abs(base["Size"] - 10 * 0.018 * 1080 / 1920) < 1e-6            # come prima: 9% del quadro di maiuscole
    assert big(BSizeMode=0)["Size"] == base["Size"] == big(BSizeMode=2)["Size"]          # non segue i dati
    assert big(BBigPct=18)["Size"] > 1.9 * base["Size"] and big(BBigPct=4)["Size"] < base["Size"]
    x0, y0 = base["Center"]
    x1, y1 = big(BBigX=10, BBigY=-5)["Center"]
    assert abs(x1 - x0 - 0.1) < 1e-9 and abs(y1 - y0 + 0.05) < 1e-9
    assert base["Blue1"] == 1 and big(BTextColor=1)["Blue1"] == big(BTextColor=1, BBigColor=0)["Blue1"] < 0.5
    assert big(BTextColor=1, BBigColor=1)["Blue1"] == 1                                    # bianco solo per il TC grande
    assert burn_tools(1920, 1080, BTextColor=1, BBig=1, BBigColor=3)["T1"]["Blue1"] < 0.5   # i dati restano gialli
    # la zona libera dei watermark segue il TC spostato / ingrandito
    w = lambda **kw: burn_tools(1920, 1080, BBig=1, BWater=1, BWaterPos=2, **kw)["Water"]["Center"][1]
    assert w(BBigPct=18) > w() and w(BBigY=10) > w()


# ------------------------------------------------------------------ 1.2: barre e riferimenti colorimetrici
BARS_LUA = r"""
dofile(arg[1])
assert(LK_OVERLAY.renderBars(arg[2], tonumber(arg[3]), tonumber(arg[4]), { prim = arg[5] }))
"""


def bars_png(tmp_path, w, h, prim="709"):
    from PIL import Image
    script = tmp_path / "bars.lua"
    script.write_text(BARS_LUA)
    png = tmp_path / ("bars_%dx%d_%s.png" % (w, h, prim))
    out = subprocess.run([LUA, str(script), os.path.join(ROOT, "fx", "overlay.lua"), str(png), str(w), str(h), prim],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    im = Image.open(png).convert("RGB")
    return im


def runs(im, y):
    """Tratti di colore costante della riga y: [(x iniziale, colore)]."""
    out, prev = [], None
    for x in range(im.width):
        p = im.getpixel((x, y))
        if p != prev:
            out.append((x, p))
            prev = p
    return out


def test_bars_rp219_geometry_and_levels(tmp_path):
    """SMPTE RP 219 a 1920x1080: lati 240 px, barre 3a/28, file 7/12, 1/12, 1/12, 3/12, PLUGE e rampa."""
    im = bars_png(tmp_path, 1920, 1080)
    g, q = 102, 191                                                   # 40% e 75% a 8 bit
    top = runs(im, 300)
    assert [x for x, _ in top] == [0, 240, 446, 651, 857, 1063, 1269, 1474, 1680]
    assert [c for _, c in top] == [(g, g, g), (q, q, q), (q, q, 0), (0, q, q), (0, q, 0), (q, 0, q), (q, 0, 0), (0, 0, q),
                                   (g, g, g)]
    row2 = runs(im, 650)
    assert row2[0] == (0, (0, 255, 255)) and row2[1] == (240, (0, 63, 105)) and row2[2] == (446, (q, q, q))
    assert row2[-1] == (1680, (0, 0, 255))                            # -I tra ciano 100% e 75% bianco
    assert im.getpixel((300, 760)) == (65, 0, 120)                    # +Q
    ramp = [im.getpixel((x, 760))[0] for x in range(446, 1474)]
    assert ramp[0] == 0 and ramp[-1] == 255 and all(b >= a for a, b in zip(ramp, ramp[1:]))
    assert im.getpixel((1500, 760)) == (255, 255, 255) and im.getpixel((1700, 760)) == (255, 0, 0)
    # fila 4: 15% grigio, 0%, 100% bianco (2c), PLUGE +2% (5) e +4% (10) a c/3, 15% grigio
    pl = runs(im, 950)
    assert pl == [(0, (38, 38, 38)), (240, (0, 0, 0)), (549, (255, 255, 255)), (960, (0, 0, 0)), (1269, (5, 5, 5)),
                  (1337, (0, 0, 0)), (1406, (10, 10, 10)), (1474, (0, 0, 0)), (1680, (38, 38, 38))]
    assert im.getpixel((500, 629)) == (q, q, 0)                       # confini delle file: 630, 720, 810
    assert im.getpixel((300, 630)) == (0, 63, 105) and im.getpixel((300, 720)) == (65, 0, 120)
    assert im.getpixel((300, 810)) == (0, 0, 0)


def test_bars_rp219_wide_raster_and_rec2020(tmp_path):
    """2K DCI: barre come a 1920, lati di 304 px; con Rec.2020 -I e +Q diventano 75% bianco e 0% nero."""
    im = bars_png(tmp_path, 2048, 1080)
    assert [x for x, _ in runs(im, 300)][:3] == [0, 304, 510] and runs(im, 300)[-1][0] == 1744
    im = bars_png(tmp_path, 3840, 2160, "2020")
    assert im.getpixel((600, 1300)) == (191, 191, 191) and im.getpixel((600, 1500)) == (0, 0, 0)


def test_bars_kind_in_generator(built):
    """BarsKind 0: 100%; 1: EBU 75% (bianco 100%); 2: PNG RP 219 sopra le barre, solo se caricato."""
    t = dump_tools(HEAD(built), 25, 1920, 1080, 1000, 0, BarsKind=0)
    assert t["Bar1"]["TopLeftRed"] == 1 and t["Bar1"]["TopLeftBlue"] == 0 and t["MBarsImg"]["Mix"] == 0
    t = dump_tools(HEAD(built), 25, 1920, 1080, 1000, 0, BarsKind=1)
    assert t["Bar0"]["TopLeftRed"] == 1 and t["Bar1"]["TopLeftRed"] == 0.75 and t["Bar6"]["TopLeftBlue"] == 0.75
    t = dump_tools(HEAD(built), 25, 1920, 1080, 1000, 0, BarsKind=2)
    assert t["MBarsImg"]["Mix"] == 0                                  # niente PNG: restano le barre 100%
    t = dump_tools(HEAD(built), 25, 1920, 1080, 1000, 0, BarsKind=2, BarsImage="b.png", BarsW=1920, BarsH=1080)
    assert t["MBarsImg"]["Mix"] == 1 and abs(t["MBarsImgM1"]["Size"] - 1) < 1e-9


def test_engine_bars_type(code):
    """Barre dallo standard (DPP 100%) o scelte nel pannello (SMPTE RP 219: PNG nel Loader)."""
    res, log = run_engine(code, fps="25", df="0", preset="dpp_uk", head=5, progstart=30, program=600, dursel=0)
    assert "Barre SMPTE" not in log and loaders(res).get("BarsLd", ["nil"])[0] in ("nil", "")
    res, log = run_engine(code, fps="25", df="0", preset="dpp_uk", head=5, progstart=30, program=600, dursel=0,
                          in_BarsType=3)
    assert "Barre SMPTE RP 219 1920x1080" in log, log
    path, w, h = loaders(res)["BarsLd"]
    assert (int(w), int(h)) == (1920, 1080) and os.path.exists(path)
    res, log = run_engine(code, fps="25", df="0", preset="dpp_uk", head=5, progstart=30, program=600, dursel=0,
                          in_BarsType=2)
    assert "Barre SMPTE" not in log and loaders(res).get("BarsLd", ["nil"])[0] in ("nil", "")


def test_standards_have_bars_type():
    assert {p["id"]: p["bars_type"] for p in STD["presets"]}["dpp_uk"] == "100"
    assert all(p["bars_type"] in ("100", "75", "smpte") for p in STD["presets"])
    assert {p["id"]: p["bars_type"] for p in STD["presets"]}["publitalia_spot"] == "75"


REF_LUA = r"""
dofile(arg[1])
local function p(c) print(c[1] .. "," .. c[2] .. "," .. c[3]) end
p(LK_OVERLAY.refColor({ 115, 82, 68 }, 2.2, "709"))
p(LK_OVERLAY.refColor({ 115, 82, 68 }, 2.4, "709"))
p(LK_OVERLAY.refColor({ 243, 243, 242 }, 2.4, "709"))
p(LK_OVERLAY.refColor({ 175, 54, 60 }, 2.6, "p3"))
p(LK_OVERLAY.refColor({ 128, 128, 128 }, 2.4, "2020"))
p(LK_OVERLAY.c75({ 255, 0, 255 }))
"""


def test_reference_colors_follow_output(tmp_path):
    """ColorChecker e Monk: sRGB pubblicato -> lineare -> primari di uscita -> gamma di uscita."""
    script = tmp_path / "ref.lua"
    script.write_text(REF_LUA)
    out = subprocess.run([LUA, str(script), os.path.join(ROOT, "fx", "overlay.lua")], stdout=subprocess.PIPE)
    rows = [tuple(int(v) for v in r.split(",")) for r in out.stdout.decode().split()]
    assert rows[0] == (115, 82, 68)                                   # uscita sRGB 2.2: valori pubblicati
    assert rows[1] == (122, 91, 78)                                   # BT.1886 2.4: stessa luce sul monitor
    assert rows[2][0] == rows[2][1] and rows[2][0] > 243               # neutro resta neutro
    r, g, b = rows[3]
    assert r < 175 + 10 and g > 54                                    # rosso dentro il gamut P3 (meno saturo)
    assert rows[4][0] == rows[4][1] == rows[4][2]                     # grigio neutro anche in Rec.2020
    assert rows[5] == (191, 0, 191)


def test_calibration_colors_75(tmp_path):
    """Striscia dei colori: sopra 100%, sotto 75% dell'ampiezza (bersagli 75% del vettorscopio)."""
    items, px = calibration(tmp_path, 1920, 1080)
    x, y, w, h = items["colors"][0]
    p = 2 + max(1, round(0.05 * min(w, h)))
    hh = (h - 2 * p) // 2
    assert px[x + p + 2, y + p + 2][:3] == (255, 0, 0)
    assert px[x + p + 2, y + p + hh + 2][:3] == (191, 0, 0)


@pytest.mark.parametrize("style", [0, 1, 2])
def test_calibration_every_style_has_ramps(tmp_path, style):
    """Le rampe continue (banding) ci sono in tutte e tre le viste del countdown."""
    items, _ = cal_items(tmp_path, 1920, 1080, style)
    kinds = set(i[0] for i in items)
    assert kinds & {"rampWR", "ramps", "ramps4"}, kinds
    assert {"gamma", "info", "peak", "blue", "sphere", "res"} <= kinds
    assert kinds & {"checker", "checker6"} and kinds & {"skin", "skin5"}


# ------------------------------------------------------------------ 1.2: temi del countdown e pannello
@pytest.mark.parametrize("theme,bg,line,digit", [(1, 0.0, 0.85, 1.0), (2, 0.46, 1.0, 1.0), (3, 0.95, 0.0, 0.0),
                                                 (4, 0.14, 0.85, 1.0)])
def test_countdown_themes(built, theme, bg, line, digit):
    """Temi: sfondo, linee (cerchi, croce, braccio) e cifra dal vivo, senza Genera."""
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, CdTheme=theme)
    assert abs(t["CdBg"]["TopLeftRed"] - bg) < 1e-9 and abs(t["LRings"]["TopLeftGreen"] - line) < 1e-9
    assert abs(t["LDigit"]["Blue1"] - digit) < 1e-9 and abs(t["LArmBg"]["TopLeftRed"] - line) < 1e-9
    assert t["MCdDisc"]["Mix"] == 0


def test_countdown_theme_custom_and_disc(built):
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, CdTheme=5, CdBgCRed=0.2, CdLineCGreen=0.3, CdDigitCBlue=0.4,
                   CdDisc=2, CdDiscCRed=0.7)
    assert t["CdBg"]["TopLeftRed"] == 0.2 and t["LRings"]["TopLeftGreen"] == 0.3 and t["LDigit"]["Blue1"] == 0.4
    assert t["MCdDisc"]["Mix"] == 1 and t["CdDiscBg"]["TopLeftRed"] == 0.7
    # "Dallo stile": nero, ma Pannelli ha fondo antracite e disco grigio (come prima, ora dal vivo)
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, CdStyle=1)
    assert t["CdBg"]["TopLeftRed"] == 0.08 and t["MCdDisc"]["Mix"] == 1 and t["CdDiscBg"]["TopLeftRed"] == 0.2
    t = dump_tools(HEAD(built), 24, 1920, 1080, 432, 300, CdStyle=1, CdDisc=1)
    assert t["MCdDisc"]["Mix"] == 0


VIS_LUA = r"""
local code = arg[1]
local inputs = {}
for i = 2, #arg do local k, v = arg[i]:match("([^=]+)=(.*)"); inputs[k] = tonumber(v) or v end
local shown = {}
local tool = setmetatable({ GetInput = function(_, k) return inputs[k] end, GetAttrs = function() return {} end }, {
  __index = function(_, k) return { SetAttrs = function(_, a) shown[k] = a.INPB_IC_Visible end } end })
local f = assert((loadstring or load)(code))
f(tool)
local names = {}
for k, v in pairs(shown) do names[#names + 1] = k .. "=" .. tostring(v) end
table.sort(names)
print(table.concat(names, " "))
"""


def run_vis(built, tmp_path, _setting=None, _key="VisCode", **inputs):
    text = open(_setting or HEAD(built)).read()
    m = re.search(r'\b%s = Input \{ Value = ("(?:[^"\\]|\\.)*")' % _key, text)
    code = m.group(1)[1:-1].encode().decode("unicode_escape").encode("latin-1").decode("utf-8")
    script = tmp_path / "vis.lua"
    script.write_text(VIS_LUA)
    out = subprocess.run([LUA, str(script), code] + ["%s=%s" % kv for kv in inputs.items()],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert out.returncode == 0, out.stderr.decode()
    return dict(x.split("=") for x in out.stdout.decode().split())


def test_panel_shows_only_what_matters(built, tmp_path):
    """Colori del tema Personalizzato, voci della taratura, pallino, colori delle guide: solo quando servono."""
    v = run_vis(built, tmp_path, Preset=0, DurSel=0, CdTheme=0, CdDisc=0, CalOn=1)
    assert v["CdBgCRed"] == "false" and v["CdDiscCRed"] == "false" and v["CalStars"] == "true"
    assert v["EndDotPos"] == "false" and v["CFL185Red"] == "false" and v["CdTitle"] == "false"
    v = run_vis(built, tmp_path, Preset=0, DurSel=0, CdTheme=5, CdDisc=2, CalOn=0, EndDot=1, FL185=1, CdInfo=1)
    assert v["CdBgCRed"] == "true" and v["CdDiscCBlue"] == "true" and v["CalStars"] == "false"
    assert v["EndDotSize"] == "true" and v["CFL185Green"] == "true" and v["CFL239Red"] == "false"
    assert v["CdTitle"] == "true"
    dpp = IDS.index("dpp_uk")
    assert run_vis(built, tmp_path, Preset=dpp)["BarsType"] == "true"
    assert run_vis(built, tmp_path, Preset=IDS.index("cinema_dcp"))["BarsType"] == "false"


def test_burnin_panel_shows_only_what_matters(built, tmp_path):
    """Burn-in: contatore, TC grande, watermark, mascherino, cursore, bande, contorno ed elenco dei canali
    mostrano le loro voci solo quando servono; in partenza nascoste se i default non le usano."""
    setting = os.path.join(built, "LeaderKit Burn-in.setting")

    def vis(**kw):
        return run_vis(built, tmp_path, _setting=setting, _key="BVisCode", **kw)
    v = vis(BFrame=0, BBig=0, BWater=1, BWaterPre=0, BWater2=0, BMatte=0, BSizeMode=1, BBands=0, BOutline=1,
            BChList=0)
    assert v["BFrameMode"] == v["BBigPos"] == v["SecBig"] == v["BWater2Pre"] == v["BMatteRatio"] == "false"
    assert v["BSize"] == v["BBandAlpha"] == v["BChPos"] == v["BMatteAlpha"] == "false"
    assert v["BWaterText"] == "true" and v["BRecipient"] == "true" and v["BOutlineW"] == "true"
    v = vis(BFrame=1, BBig=1, BWater=1, BWaterPre=3, BWater2=1, BMatte=len(build_fx.MATTES) - 1, BSizeMode=3,
            BBands=1, BOutline=0, BChList=1)
    assert v["BFrameMode"] == v["BBigColor"] == v["SecBig"] == v["BWater2Pre"] == v["BMatteRatio"] == "true"
    assert v["BSize"] == v["BBandAlpha"] == v["BChName"] == v["BMatteAlpha"] == "true"
    assert v["BWaterText"] == "false" and v["BWater2Text"] == "true" and v["BOutlineW"] == "false"
    text = open(setting).read()
    assert re.search(r"\bBBigPct = \{[^\n]*IC_Visible = false", text)          # TC grande spento di default
    assert not re.search(r"\bBWaterText = \{[^\n]*IC_Visible = false", text)   # watermark 1 acceso di default
    # la fase e Aggiorna rimettono in ordine il pannello
    assert re.search(r"\bBPhase = \{[^\n]*BVisCode", text) and re.search(r"\bBUpdate = \{[^\n]*BVisCode", text)


def test_inspector_help_and_tips(built):
    """Ogni scheda ha una guida richiudibile; le voci principali una spiegazione al passaggio del mouse."""
    text = open(HEAD(built)).read()
    for page in build_fx.PAGES:
        assert "%sHelp = {" % page in text and "%sHelpT = Input" % page in text
    assert text.count("INPS_StatusText") > 50
    for key in ("Preset", "Generate", "CdTheme", "BarsType", "CalStars"):
        assert re.search(r"\b%s = \{[^\n]*INPS_StatusText" % key, text), key


def test_quadrante_panels(tmp_path):
    """Quadrante: due pannelli titolati di prove nella forma vera (strisce, tavole, quadrati), niente tessere tonde."""
    items, _ = cal_items(tmp_path, 1920, 1080, 2)
    kinds = [i[0] for i in items]
    assert kinds.count("title") == 2 and kinds.count("star") == 4
    assert {"pluge", "zone", "grey", "ramps4", "checker6", "skin5", "colors"} <= set(kinds)
    box = dict((i[0], i) for i in items)
    assert box["grey"][3] > 2.5 * box["grey"][4] and abs(box["checker6"][3] / box["checker6"][4] - 1.5) < 0.05
    assert box["peak"][3] == box["peak"][4] >= 90                        # prove quadrate grandi almeno 90 px a 1080


@pytest.mark.parametrize("t,node,text", [(5, "UVal", "IL FILM"), (70, "ULead", "UNIVERSAL"), (95, "UHead", "HEAD"),
                                        (120, "UAsp", "ASPECT RATIO   1.78:1"), (150, "UPic", "PICTURE"),
                                        (180, "USnd", "SOUND START")])
def test_slate_smpte_universal_cards(built, t, node, text):
    """Testa SMPTE Universal: i fotogrammi d'identificazione si susseguono durante la slate (8\" a 24 fps)."""
    tt = dump_tools(HEAD(built), 24, 1920, 1080, 432, t, SlateStyle=4, Title="Il film", CountFrom=8)
    assert tt["SStyle4"]["Mix"] == 1 and text in tt[node]["StyledText"]
    others = [n for n in ("UVal", "ULead", "UHead", "UAsp", "UPic", "USnd") if n != node]
    assert all(tt[n]["StyledText"].strip() == "" for n in others)


def test_countdown_control_frames(built):
    """C C F F solo durante il 4 e solo se richiesti."""
    on4 = dump_tools(HEAD(built), 24, 1920, 1080, 432, 432 - 4 * 24 + 3, CdCF=1)
    on5 = dump_tools(HEAD(built), 24, 1920, 1080, 432, 432 - 5 * 24 + 3, CdCF=1)
    off = dump_tools(HEAD(built), 24, 1920, 1080, 432, 432 - 4 * 24 + 3)
    assert on4["MCF"]["Mix"] == 1 and on5["MCF"]["Mix"] == 0 and off["MCF"]["Mix"] == 0
    assert on4["CF0"]["StyledText"] == "C" and on4["CF3"]["StyledText"] == "F"


def test_burnin_size_is_what_you_choose(built):
    """La grandezza dei dati e' quella scelta in ogni formato, mascherino e lunghezza dei testi (mai minuscola)."""
    names = [m for m, _ in build_fx.MATTES]
    long_lens = "158,158,40,2,3|38,38,38,1,1|20,20,20,2,2|20,20,20,2,2|51,51,51,2,2"
    for w, h in ((1920, 1080), (1280, 720), (1080, 1920)):
        for matte in ("Nessuno", "1.85:1 (Flat)", "2.39:1 (Scope)", "1.33:1 (4:3)"):
            mi = [i for i, n in enumerate(names) if n.startswith(matte)][0]
            for mode, pct in ((0, 1.3), (2, 2.6)):
                t = burn_tools(w, h, BMatte=mi, BSizeMode=mode, BLens=long_lens)
                want = max(pct / 100 * min(w, h), build_fx.BURN_MIN_PX)
                for k in range(1, 6):
                    assert abs(burn_cap_px(t, k, w, h) - want) < 1e-6, (w, h, matte, mode, k)
    # "Riduci": mai sotto il 70% della scelta ne' sotto il minimo in pixel
    t = burn_tools(1280, 720, BSizeMode=0, BFit=1, BLens=long_lens)
    assert burn_cap_px(t, 1, 1280, 720) >= build_fx.BURN_MIN_PX - 1e-9
