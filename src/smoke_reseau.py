#!/usr/bin/env python3
"""
smoke_reseau.py — Wing Bridge
==============================
Accès au réseau sous Windows (`wing_reseau.py`) : l'écoute DMX (Art-Net / sACN),
qui déclenche l'invite du pare-feu, ne s'ouvre qu'APRÈS la demande de l'utilisateur.
Voir smoke_core.py pour ok/echec/note/section.

🔒 Joué dans un process séparé (le fil d'écoute ne s'arrête pas), sur des ports
LIBRES (jamais 6454/5568 : l'app peut tourner ici), comme test_dmx_local.
"""

import json
import re
import subprocess
import sys

import etat
from smoke_core import HERE, ok, echec, note, section

# Argument 1 : dossier des sources ; 2 : « normal » ou une mutation de la porte.
_SCRIPT = r'''
import sys, time, threading, socket, json
sys.path.insert(0, sys.argv[1]); mut = sys.argv[2]
import etat, wing_reseau, wing_connexion as wc
def libre():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("", 0))
    p = s.getsockname()[1]; s.close(); return p
wc.ARTNET_PORT, wc.SACN_PORT = libre(), libre()
wing_reseau.propose = lambda: True              # comme un Windows distribué
if mut == "porte_absente":
    wing_reseau.autorise = lambda: True         # bug : on ouvre sans attendre
if mut == "porte_fermee":
    wing_reseau.autorise = lambda: False        # bug : on n'ouvre JAMAIS
etat.E.SETTINGS["reseau_demande"] = False
threading.Thread(target=wc.dmx_listener, daemon=True).start()
time.sleep(1.3); avant = bool(etat.E.DMX["ecoute"])
etat.E.SETTINGS["reseau_demande"] = True        # ce que fait POST /api/reseau/demander
time.sleep(1.5); apres = bool(etat.E.DMX["ecoute"])
print("@@" + json.dumps({"avant": avant, "apres": apres}))
'''


def _jouer(mutation="normal"):
    r = subprocess.run([sys.executable, "-c", _SCRIPT, str(HERE), mutation],
                       capture_output=True, text=True, timeout=40)
    l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
    return json.loads(l[0][2:]) if l else {"erreur": r.stderr[-300:]}


def test_acces_reseau(ui):
    """L'invite du pare-feu vient APRÈS l'explication, et rien ne casse ailleurs.

    Réinjections : porte absente (ouvre sans attendre) ; porte jamais ouverte ;
    migration qui coupe le DMX d'un utilisateur existant.
    """
    section("84. Accès au réseau : l'écoute DMX attend la demande (Windows distribué)")
    import wing_reseau

    # (a) la porte — vrai fil, vrai moteur d'écoute
    normal = _jouer("normal")
    if "erreur" in normal:
        echec("le script d'écoute a planté — contrôle aveugle", normal["erreur"][-300:])
        return
    if normal == {"avant": False, "apres": True}:
        ok("écoute fermée tant que la demande n'est pas faite, ouverte ensuite "
           "(sans relancer l'app)")
    else:
        echec("la porte devant l'écoute DMX ne se comporte pas comme annoncé",
              str(normal))
    r1, r2 = _jouer("porte_absente"), _jouer("porte_fermee")
    if r1.get("avant") is True and r2.get("apres") is False:
        ok("réinjections (porte absente → ouvre avant la demande ; porte jamais "
           "ouverte → reste sourde) → toutes deux vues rouges")
    else:
        echec("réinjection NON détectée — contrôle aveugle", f"{r1} / {r2}")

    # (b) hors Windows distribué : aucune porte, aucune carte, comportement d'avant
    if wing_reseau.propose() or wing_reseau.statut() is not None \
            or wing_reseau.autorise() is not True:
        echec("hors Windows distribué, l'accès réseau devrait être sans effet",
              f"propose={wing_reseau.propose()} statut={wing_reseau.statut()}")
    else:
        ok("Mac / sources : pas de porte, pas de carte (statut null), écoute libre")

    # (c) statut Windows : demande / écoute, lus dans l'état
    propose0 = wing_reseau.propose
    try:
        wing_reseau.propose = lambda: True
        with etat.injecter() as E:
            E.SETTINGS["reseau_demande"] = False
            a = wing_reseau.statut()
            E.SETTINGS["reseau_demande"] = True
            E.DMX["ecoute"] = True
            b = wing_reseau.statut()
            c = wing_reseau.autorise()
    finally:
        wing_reseau.propose = propose0
    if a == {"demande": False, "ecoute": False} and b == {"demande": True, "ecoute": True} and c:
        ok("statut Windows : {demande, ecoute} lus dans l'état")
    else:
        echec("statut réseau faux", f"{a} / {b} / {c}")

    # (d) route : refus hors Windows, effet + sauvegarde sous Windows
    from smoke_core import _poster
    sauv = (ui.save_settings, ui.log, wing_reseau.propose)
    saves = []
    try:
        ui.save_settings = lambda *a, **k: saves.append(1) or True
        ui.log = lambda *a, **k: None
        with etat.injecter() as E:
            hors = _poster(ui, "/api/reseau/demander", {})
            intact = E.SETTINGS["reseau_demande"] is False and not saves
            wing_reseau.propose = lambda: True
            sous = _poster(ui, "/api/reseau/demander", {})
            pose = E.SETTINGS["reseau_demande"] is True and len(saves) == 1
    finally:
        ui.save_settings, ui.log, wing_reseau.propose = sauv
    if hors.get("ok") is not True and intact and sous.get("ok") is True and pose:
        ok("POST /api/reseau/demander : refusé hors Windows distribué (rien d'écrit), "
           "réglage posé et sauvegardé sous Windows")
    else:
        echec("route /api/reseau/demander incorrecte", f"{hors} {intact} {sous} {pose}")

    # (e) migration : un réglage d'une version d'avant (fichier SANS la clé) garde
    #     son DMX ; une première installation (pas de fichier) passe par l'explication
    import tempfile
    from pathlib import Path
    import wing_reglages as wr
    sauv = (wr.SETTINGS_FILE, ui.log)
    d = Path(tempfile.mkdtemp())
    res = {}
    try:
        ui.log = lambda *a, **k: None
        for nom, contenu in (("ancien", {"ma3_ip": "127.0.0.1", "ma3_port": 8000}),
                             ("nouveau_oui", {"reseau_demande": True}),
                             ("nouveau_non", {"reseau_demande": False}),
                             ("aucun_fichier", None)):
            f = d / f"{nom}.json"
            if contenu is not None:
                f.write_text(json.dumps(contenu), encoding="utf-8")
            wr.SETTINGS_FILE = f
            with etat.injecter() as E:
                wr.load_settings()
                res[nom] = E.SETTINGS["reseau_demande"]
    finally:
        wr.SETTINGS_FILE, ui.log = sauv
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    attendu = {"ancien": True, "nouveau_oui": True, "nouveau_non": False,
               "aucun_fichier": False}
    if res == attendu:
        ok("migration : réglages d'avant (sans la clé) → demande réputée faite (le "
           "DMX n'est pas coupé) ; pas de fichier → explication d'abord")
    else:
        echec("migration des réglages fausse", f"{res} (attendu {attendu})")
    # (f) câblage UI : carte masquée/affichée, bouton, isolation du poll
    html = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    bridge = (HERE / "ui" / "bridge.js").read_text(encoding="utf-8")
    pb = []
    for ident in ('id="reseauLigne"', 'id="reseauBtn"'):
        if ident not in html:
            pb.append(f"balisage : {ident} absent")
    if "majReseau(s.reseau)" not in bridge:
        pb.append("bridge.js n'appelle plus majReseau")
    if 'id === "demander_reseau"' not in js:
        pb.append("_mrAction ne gère plus demander_reseau")
    # Un `hidden` doit réellement masquer : `.reglage {display:flex}` l'écrasait
    # (constaté sur l'Asus : la ligne restait visible après la demande).
    if not re.search(r"(?m)^\s*\[hidden\]\s*\{[^}]*display:\s*none\s*!important", html):
        pb.append("aucune règle globale [hidden]{display:none !important} : "
                  "`.reglage` (display:flex) écrase l'attribut hidden")
    if pb:
        echec("accès au réseau mal câblé dans l'interface", " ; ".join(pb))
    else:
        ok("interface : ligne Paramètres, bouton, carton et poll câblés")
