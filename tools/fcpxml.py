#!/usr/bin/env python3
"""Leader, slate, countdown, sync e coda per Final Cut Pro, come progetto FCPXML (sperimentale).

    python3 tools/fcpxml.py --standard cinema_dcp --fps 24 --durata 01:30:00:00 --titolo "Il film"

Crea una cartella con il file .fcpxml, i toni WAV e le immagini (barre, bianco): in Final Cut Pro
File > Importa > XML. Il progetto ha testa, un gap PROGRAMMA della durata scelta (da sostituire con il montato),
coda e marker. Standard e durate vengono da fx/standards.json, come nei generatori per Resolve: gli stessi elementi
cadono sugli stessi fotogrammi. La grafica no: qui sono titoli "Basic Title", senza taratura, quadranti ne' orologio.

Verificato contro il DTD FCPXML 1.10 di Apple, NON ancora aperto in Final Cut Pro.
"""

import argparse
import math
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from build_fx import load_standards  # noqa: E402
from leaderkit import media  # noqa: E402
from leaderkit.timecode import FrameRate, TimecodeError, frames_to_tc, tc_to_frames  # noqa: E402

VERSION = "1.10"
RATES = ("23.976", "24", "25", "29.97", "30", "50", "59.94", "60")   # quelle dei progetti di Final Cut Pro
TITLE_UID = ".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti"
BARS_100 = ((255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0),
            (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0))   # come bars_stack() di build_fx.py


class FcpError(ValueError):
    pass


def png(width, height, colors):
    """PNG RGB 8 bit a bande verticali uguali."""
    row = b"\x00" + b"".join(bytes(colors[x * len(colors) // width]) for x in range(width))
    return (b"\x89PNG\r\n\x1a\n" + media._png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + media._png_chunk(b"IDAT", zlib.compress(row * height, 9)) + media._png_chunk(b"IEND", b""))


def _half_up(x):
    return int(math.floor(x + 0.5))   # come Genera


def plan(std, rate, program, reel=1):
    """Elementi, audio e marker in fotogrammi assoluti (origine 00:00:00:00). program: durata in fotogrammi."""
    n = rate.nominal
    if program < 1:
        raise FcpError("La durata del programma deve essere di almeno un fotogramma.")
    ffoa = std["ffoa"]
    if std.get("ffoa_hour_per_reel"):
        ffoa = "%02d%s" % (reel, ffoa[2:])
    ffoa = tc_to_frames(ffoa, rate)
    lfoa = ffoa + program - 1
    secs = {k: _half_up((std.get(k) or 0) * n) for k in ("bars", "slate", "gap", "countdown", "tail")}
    start = ffoa - secs["bars"] - secs["slate"] - secs["gap"] - secs["countdown"]
    end = lfoa + 1 + secs["tail"]
    if start < 0:
        raise FcpError("Il leader inizierebbe prima di 00:00:00:00.")
    items, audio, markers = [], [], [(ffoa, "FFOA"), (lfoa, "LFOA")]
    level = std.get("pop_dbfs") or -20
    at = start
    if secs["bars"]:
        if str(std["bars_type"]) != "100":
            raise FcpError("Barre '%s' non ancora disponibili per Final Cut Pro." % std["bars_type"])
        items.append((at, secs["bars"], "bars", None))
        audio.append((at, secs["bars"], std.get("bars_dbfs") or -18, "Tono di line-up"))
        markers.append((at, "BARS"))
        at += secs["bars"]
    if secs["slate"]:
        items.append((at, secs["slate"], "slate", None))
        markers.append((at, "CLOCK" if std.get("clock") else "SLATE"))
    pop = sync = None
    count = std.get("countdown") or 0
    if count:
        first = ffoa - count * n
        items.append((first, 1, "text", "PICTURE START"))
        for d in range(count, 2, -1):
            skip = 1 if d == count else 0
            items.append((ffoa - d * n + skip, n - skip, "digit", str(d)))
        if std.get("pop"):
            pop = ffoa - 2 * n
            items.append((pop, 1, "digit", "2"))
            audio.append((pop, 1, level, "2-pop"))
            markers.append((pop, "2-POP"))
    if std.get("sync_flash"):
        fl = std["sync_flash"]
        sync = ffoa - _half_up(fl["before_s"] * n)
        items.append((sync, max(1, _half_up(fl["frames_at_25"] * n / 25.0)), "white", None))
        audio.append((sync, 1, fl.get("dbfs") or level, "Sync"))
        markers.append((sync, "SYNC"))
    if secs["tail"]:
        markers.append((lfoa + 1, "CODA"))
        if (std.get("tail_pop") or std.get("tail_flash")) and secs["tail"] >= 2 * n:
            tp = lfoa + 2 * n
            items.append((tp, 1, "white", None) if std.get("tail_flash") else (tp, 1, "digit", "2"))
            audio.append((tp, 1, level, "Tail pop"))
            markers.append((tp, "TAIL CLAP" if std.get("tail_flash") else "TAIL POP"))
        a = lfoa + 1 + int(math.ceil((std.get("card_from") or 0) * n))
        b = min(end, lfoa + 1 + int(math.ceil((std.get("card_to") or 0) * n)))
        if b > a and std.get("card_text"):
            items.append((a, b - a, "text", std["card_text"]))
    m = std.get("markers") or {}
    step = _half_up((m.get("every_min") or 0) * 60 * n)
    k = 1
    while step and ffoa + k * step < lfoa:
        markers.append((ffoa + k * step, ("Fine rullo %d" if m["kind"] == "reel" else "Break %d") % k))
        k += 1
    items.sort()
    for x, y in zip(items, items[1:]):
        if x[0] + x[1] > y[0]:
            raise FcpError("Elementi sovrapposti a %s." % frames_to_tc(y[0], rate))
    return {"start": start, "ffoa": ffoa, "lfoa": lfoa, "end": end, "picture_start": ffoa - count * n,
            "pop": pop, "sync": sync, "items": items, "audio": sorted(audio), "markers": sorted(markers)}


def slate_text(std, p, rate, width, height, fields):
    def tc(f):
        return "—" if f is None else frames_to_tc(f, rate)
    lines = [std["heading"], fields.get("titolo") or "SENZA TITOLO"]
    lines += ["%s   %s" % (label, fields[key]) for key, label in
              (("regia", "REGIA"), ("versione", "VERSIONE"), ("data", "DATA")) if fields.get(key)]
    lines.append("DURATA %s  ·  %s  ·  %d × %d" % (tc(p["lfoa"] - p["ffoa"] + 1), rate.label(), width, height))
    values = {"ps": tc(p["picture_start"]), "ffoa": tc(p["ffoa"]), "lfoa": tc(p["lfoa"]),
              "pop": tc(p["pop"]), "sync": tc(p["sync"])}
    for line in std.get("slate_lines") or []:
        lines.append(re.sub(r"\{(\w+)\}", lambda mt: values.get(mt.group(1), mt.group(0)), line))
    return "\n".join(lines)


def build(std, p, rate, width, height, fields, folder):
    """(testo FCPXML, {nome file: funzione che lo scrive}). folder: dove staranno i media (percorso assoluto)."""
    fd = 1 / rate.exact

    def t(frames):
        v = frames * fd
        return "%ds" % v if v.denominator == 1 else "%d/%ds" % (v.numerator, v.denominator)

    name = "%s - %s" % (fields.get("titolo") or "LeaderKit", std["name"])
    root = ET.Element("fcpxml", version=VERSION)
    res = ET.SubElement(root, "resources")
    ET.SubElement(res, "format", id="r1", frameDuration=t(1), width=str(width), height=str(height),
                  colorSpace="1-1-1 (Rec. 709)")
    ET.SubElement(res, "effect", id="r2", name="Basic Title", uid=TITLE_UID)
    files, refs = {}, {}

    def asset(filename, writer, **attrs):
        if filename not in refs:
            refs[filename] = "a%d" % (len(refs) + 1)
            files[filename] = writer
            a = ET.SubElement(res, "asset", id=refs[filename], name=os.path.splitext(filename)[0], start="0s", **attrs)
            ET.SubElement(a, "media-rep", kind="original-media", src=Path(folder, filename).as_uri())
        return refs[filename]

    def still(kind):
        if "still" not in refs:
            refs["still"] = "r3"
            ET.SubElement(res, "format", id="r3", name="FFVideoFormatRateUndefined", width=str(width),
                          height=str(height), colorSpace="1-13-1")
        colors = BARS_100 if kind == "bars" else ((255, 255, 255),)

        def write(path):
            with open(path, "wb") as fh:
                fh.write(png(width, height, colors))
        return asset("LeaderKit_%s_%dx%d.png" % (kind, width, height), write, duration="0s", hasVideo="1", format="r3")

    def tone(length, level):
        long = length > 1
        # il tono di line-up dura quanto le barre (secondi reali, per eccesso); il pop si rifila sulla timeline
        secs = int(math.ceil(rate.real_seconds(length))) if long else 1

        def write(path):
            media.write_tone_wav(path, 1000.0, level, secs if long else 0.25, secs)
        return asset("LeaderKit_1kHz_%s%gdBFS_%ds.wav" % ("m" if level < 0 else "", abs(level), secs), write,
                     duration="%ds" % secs, hasAudio="1", audioSources="1", audioChannels="1", audioRate="48000")

    event = ET.SubElement(root, "event", name="LeaderKit")
    seq = ET.SubElement(ET.SubElement(event, "project", name=name), "sequence", format="r1",
                        duration=t(p["end"] - p["start"]), tcStart=t(p["start"]),
                        tcFormat="DF" if rate.drop_frame else "NDF", audioLayout="stereo", audioRate="48k")
    spine = ET.SubElement(seq, "spine")
    # storyline primaria continua: gli elementi, nero dove non c'e' niente, il programma come gap da sostituire
    blocks = p["items"] + [(p["ffoa"], p["lfoa"] - p["ffoa"] + 1, "program", None), (p["end"], 0, None, None)]
    line, at = [], p["start"]
    for b in sorted(blocks, key=lambda b: b[0]):
        if b[0] > at:
            line.append((at, b[0] - at, "black", None))
        if b[1]:
            line.append(b)
        at = max(at, b[0] + b[1])
    for i, (start, length, kind, text) in enumerate(line, 1):
        common = {"offset": t(start - p["start"]), "start": "0s", "duration": t(length)}
        if kind in ("black", "program"):
            el = ET.SubElement(spine, "gap", name="PROGRAMMA" if kind == "program" else "Nero", **common)
        elif kind in ("bars", "white"):
            el = ET.SubElement(spine, "video", ref=still(kind), name="Barre" if kind == "bars" else "Sync", **common)
        else:
            if kind == "slate":
                text = slate_text(std, p, rate, width, height, fields)
            el = ET.SubElement(spine, "title", ref="r2", name="Slate" if kind == "slate" else text, **common)
            # corpo in punti riferito a un quadro alto 1080, come fa Final Cut
            size = {"slate": 44, "digit": 420, "text": 90}[kind]
            ET.SubElement(ET.SubElement(el, "text"), "text-style", ref="ts%d" % i).text = text
            ET.SubElement(ET.SubElement(el, "text-style-def", id="ts%d" % i), "text-style", font="Helvetica Neue",
                          fontFace="Bold", fontSize=str(size), fontColor="1 1 1 1", alignment="center")
        for a_at, a_len, level, label in p["audio"]:        # il DTD vuole prima i clip collegati, poi i marker
            if start <= a_at < start + length:
                ET.SubElement(el, "asset-clip", ref=tone(a_len, level), lane="-1", offset=t(a_at - start), name=label,
                              start="0s", duration=t(a_len), audioRole="effects")
        for m_at, label in p["markers"]:
            if start <= m_at < start + length:
                ET.SubElement(el, "marker", start=t(m_at - start), duration=t(1), value=label,
                              note=frames_to_tc(m_at, rate))
    _indent(root)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'
            + ET.tostring(root, encoding="unicode") + "\n"), files


def _indent(root):
    """Rientri, tranne dentro <text>: li' gli spazi finirebbero nel titolo."""
    saved = [(e, list(e)) for e in root.iter("text")]
    for e, kids in saved:
        for k in kids:
            e.remove(k)
    ET.indent(root)
    for e, kids in saved:
        e.text = None
        for k in kids:
            k.tail = None
            e.append(k)


def default_program(data, std, rate):
    cat = std["category"]
    slots = data["slots"].get(cat)
    if not slots:
        raise FcpError("Per lo standard '%s' indica la durata del programma con --durata HH:MM:SS:FF." % std["id"])
    return slots[std.get("slot_default", data["slot_defaults"].get(cat, 0))][1] * rate.nominal


def main(argv=None):
    data = load_standards()
    ids = [p["id"] for p in data["presets"]]
    ap = argparse.ArgumentParser(description="Leader per Final Cut Pro in FCPXML (sperimentale).")
    ap.add_argument("--standard", choices=ids, default="cinema_dcp")
    ap.add_argument("--fps", choices=RATES, default="25")
    ap.add_argument("--df", action="store_true", help="timecode drop-frame (29.97 e 59.94)")
    ap.add_argument("--risoluzione", default="1920x1080", help="LARGHEZZAxALTEZZA")
    ap.add_argument("--durata", help="durata del programma HH:MM:SS:FF (senza: lo slot tipico dello standard)")
    ap.add_argument("--rullo", type=int, choices=range(1, 24), default=1, metavar="1-23")
    for f in ("titolo", "regia", "versione", "data"):
        ap.add_argument("--" + f, default="")
    ap.add_argument("-o", "--cartella", help="cartella da creare (senza: 'LeaderKit <standard>' qui)")
    a = ap.parse_args(argv)
    std = data["presets"][ids.index(a.standard)]
    try:
        size = re.match(r"^(\d{2,5})x(\d{2,5})$", a.risoluzione)
        if not size:
            raise FcpError("Risoluzione non valida: scrivila come 1920x1080.")
        width, height = int(size.group(1)), int(size.group(2))
        rate = FrameRate.parse(a.fps, a.df)
        # una durata non e' un orario: si conta senza drop-frame, come fa Genera
        program = tc_to_frames(a.durata, FrameRate(rate.exact)) if a.durata else default_program(data, std, rate)
        p = plan(std, rate, program, a.rullo)
        folder = os.path.abspath(a.cartella or "LeaderKit " + a.standard)
        text, files = build(std, p, rate, width, height, vars(a), folder)
        try:
            os.makedirs(folder)
        except FileExistsError:
            raise FcpError("'%s' esiste gia': scegli un'altra cartella con -o (non sovrascrivo niente)." % folder)
    except (FcpError, TimecodeError) as exc:
        print("Errore: %s" % exc, file=sys.stderr)
        return 1
    for name, write in files.items():
        write(os.path.join(folder, name))
    out = os.path.join(folder, "LeaderKit %s.fcpxml" % a.standard)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    if std.get("rates") and rate.label_number() not in std["rates"]:
        print("ATTENZIONE: %s non e' tra le frequenze dello standard (%s)." % (rate.label(), ", ".join(std["rates"])))
    print("Creato: %s" % out)
    print("Inizio %s  FFOA %s  LFOA %s" % tuple(frames_to_tc(p[k], rate) for k in ("start", "ffoa", "lfoa")))
    print("In Final Cut Pro: File > Importa > XML. Non spostare la cartella prima dell'importazione.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
