"""Installer macOS (packaging/macos): lo script dopo l'installazione toglie ogni LeaderKit vecchio dai template
di Fusion e lascia solo il nuovo; il disinstallatore toglie tutto. Eseguiti con bash su percorsi finti."""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAC = os.path.join(ROOT, "packaging", "macos")
FUSION = "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion"


def touch(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def setup(tmp_path):
    root, home = tmp_path / "root", tmp_path / "home"
    touch(str(root / "Library/Application Support/LeaderKit/LeaderKit.drfx"), "nuovo")
    user = home / FUSION
    for old in ("LeaderKit-1.1.0.drfx", "LeaderKit-0.14.0.drfx", "LeaderKit.drfx", "leaderkit-1.3.0.drfx"):
        touch(str(user / "Templates" / old), "vecchio")
    touch(str(user / "Templates/Altro.drfx"))                                  # di un altro autore: resta
    touch(str(user / "Templates/Edit/Generators/LeaderKit/LeaderKit.setting"))
    touch(str(user / "Templates/Edit/Generators/Altro/Altro.setting"))
    touch(str(user / "Scripts/Utility/LeaderKit.py"))
    touch(str(user / "LeaderKit/presets-user/mio.json"))                       # preset dell'utente: restano
    touch(str(user / "LeaderKit/VERSION"))
    touch(str(root / FUSION / "Templates/LeaderKit-1.0.0.drfx"), "vecchio")
    touch(str(home / ".leaderkit/LeaderKit_Taratura_1920x1080_x.png"))        # immagini delle timeline: restano
    return root, home


def run(script, root, home, *args, **env):
    e = dict(os.environ, LEADERKIT_ROOT=str(root), LEADERKIT_HOME=str(home), HOME=str(home),
             LEADERKIT_YES="1", LEADERKIT_NO_SUDO="1", **env)
    return subprocess.run(["bash", script] + list(args), env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


def test_postinstall_replaces_every_old_version(tmp_path):
    root, home = setup(tmp_path)
    out = run(os.path.join(MAC, "scripts", "postinstall"), root, home)
    assert out.returncode == 0, out.stderr
    tpl = home / FUSION / "Templates"
    drfx = sorted(p for p in os.listdir(str(tpl)) if p.lower().endswith(".drfx"))
    assert drfx == ["Altro.drfx", "LeaderKit.drfx"]
    assert (tpl / "LeaderKit.drfx").read_text() == "nuovo"
    assert not (tpl / "Edit/Generators/LeaderKit").exists() and (tpl / "Edit/Generators/Altro/Altro.setting").exists()
    assert not (home / FUSION / "Scripts/Utility/LeaderKit.py").exists()
    assert (home / FUSION / "LeaderKit/presets-user/mio.json").exists()
    assert not (root / FUSION / "Templates/LeaderKit-1.0.0.drfx").exists()
    assert (home / ".leaderkit/LeaderKit_Taratura_1920x1080_x.png").exists()
    # una seconda installazione lascia lo stesso stato
    assert run(os.path.join(MAC, "scripts", "postinstall"), root, home).returncode == 0
    assert sorted(os.listdir(str(tpl))) == ["Altro.drfx", "Edit", "LeaderKit.drfx"]


def test_uninstaller(tmp_path):
    root, home = setup(tmp_path)
    cmd = os.path.join(MAC, "Disinstalla LeaderKit.command")
    dry = run(cmd, root, home, "--dry-run")
    assert dry.returncode == 0 and "LeaderKit-1.1.0.drfx" in dry.stdout
    assert (home / FUSION / "Templates/LeaderKit-1.1.0.drfx").exists()
    out = run(cmd, root, home)
    assert out.returncode == 0, out.stderr
    tpl = home / FUSION / "Templates"
    assert sorted(os.listdir(str(tpl))) == ["Altro.drfx", "Edit"]
    assert not (root / "Library/Application Support/LeaderKit").exists()
    assert (home / FUSION / "LeaderKit/presets-user/mio.json").exists()
    assert "non e' installato" in run(cmd, root, home).stdout


def test_packaging_files():
    """Script eseguibili (il Finder e l'installer li lanciano solo cosi') e versione mai scritta a mano."""
    for p in ("scripts/postinstall", "Disinstalla LeaderKit.command", "build_dmg.sh"):
        assert os.access(os.path.join(MAC, p), os.X_OK), p
    for p in ("distribution.xml", "resources/welcome.html", "resources/conclusion.html"):
        assert "@VERSION@" in open(os.path.join(MAC, p), encoding="utf-8").read(), p
    xml = open(os.path.join(MAC, "distribution.xml")).read()
    assert "it.mecena.leaderkit.pkg" in xml and "LeaderKit-component.pkg" in xml
    assert "it.mecena.leaderkit.pkg" in open(os.path.join(MAC, "build_dmg.sh")).read()


def test_linux_run(tmp_path):
    """Il .run toglie le versioni vecchie, mette la nuova, tiene i dati; se e' rovinato non tocca nulla."""
    sys.path.insert(0, os.path.join(ROOT, "packaging", "linux"))
    import build_run
    drfx = tmp_path / "x.drfx"
    drfx.write_bytes(bytes(range(256)) * 40)
    path = build_run.build(str(drfx), str(tmp_path))
    home = tmp_path / "home con spazi"
    fusion = home / ".local/share/DaVinciResolve/Fusion"
    for old in ("LeaderKit-1.1.0.drfx", "LeaderKit.drfx", "leaderkit-1.3.0.drfx", "Altro.drfx"):
        touch(str(fusion / "Templates" / old), "vecchio")
    touch(str(fusion / "LeaderKit/presets-user/mio.json"))
    touch(str(home / ".leaderkit/LeaderKit_Taratura_x.png"))
    env = dict((k, v) for k, v in os.environ.items() if k != "XDG_DATA_HOME")
    env["HOME"] = str(home)

    def sh(p, *args):
        return subprocess.run(["sh", str(p)] + list(args), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    bad = tmp_path / "rovinato.run"
    bad.write_bytes(open(path, "rb").read()[:-200])
    assert sh(bad).returncode == 1
    assert sorted(os.listdir(str(fusion / "Templates"))) == ["Altro.drfx", "LeaderKit-1.1.0.drfx", "LeaderKit.drfx",
                                                              "leaderkit-1.3.0.drfx"]
    for _ in range(2):
        out = sh(path)
        assert out.returncode == 0, out.stderr
        assert sorted(os.listdir(str(fusion / "Templates"))) == ["Altro.drfx", "LeaderKit.drfx"]
    assert (fusion / "Templates/LeaderKit.drfx").read_bytes() == drfx.read_bytes()
    assert sh(path, "--uninstall").returncode == 0
    assert os.listdir(str(fusion / "Templates")) == ["Altro.drfx"]
    assert (fusion / "LeaderKit/presets-user/mio.json").exists()
    assert (home / ".leaderkit/LeaderKit_Taratura_x.png").exists()
