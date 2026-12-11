#!/usr/bin/env python3
"""
smoke_icone.py — Wing Bridge
=============================
Icône « l'app tourne » (`wing_icone.py`) : icône du Dock avec son point (macOS),
bouton de la barre des tâches avec son trait (Windows). Voir smoke_core.py pour ok/echec/note/section.

🔒 Rien ici n'ouvre de vraie icône ni ne lance de boucle d'application : on
vérifie les portes (désactivation, root), le fail-safe, le câblage dans `main()`,
les libellés et le comportement du délégué macOS (appelé directement).
"""

import inspect
import json
import os
import re
import sys
import threading
import time

from smoke_core import HERE, ok, echec, note, section

_CLES_UI = ("ui.icone.titre", "ui.icone.info", "ui.icone.ouvrir", "ui.icone.quitter")
_CLES_JOURNAL = ("journal.icone.ok", "journal.icone.ko", "journal.moteur.arret_icone")
_CLES_VOILE = ("ui.bridge.arrete.titre", "ui.bridge.arrete.texte")


def test_icone_app(ui):
    """L'icône n'empêche jamais l'app de démarrer, et « Quitter » passe par l'arrêt propre.

    Réinjections : porte WING_SANS_ICONE ignorée ; root non écarté ; exception de
    l'icône qui remonte ; serveur plus déplacé sur un fil ; « Quitter » = terminate
    brut ; délégué qui laisse macOS terminer ; clé de langue manquante ; Windows :
    icône de zone de notification revenue, fenêtre non réduite, « Fermer » qui détruit
    au lieu de passer par l'arrêt propre, fil qui lève sans journal.
    """
    section("85. Icône « l'app tourne » : jamais bloquante, « Quitter » = arrêt propre")
    import wing_icone

    # (a) portes : variable de secours, et root (repli administrateur)
    var0 = os.environ.get("WING_SANS_ICONE")
    plat0, euid0 = sys.platform, getattr(os, "geteuid", None)
    try:
        os.environ["WING_SANS_ICONE"] = "1"
        sys.platform = "darwin"
        a = (wing_icone.disponible(),
             wing_icone.preparer(lambda: None, lambda: None))
        os.environ.pop("WING_SANS_ICONE", None)
        os.geteuid = lambda: 0                         # lancé en root (repli admin)
        b = wing_icone.disponible()
        os.geteuid = lambda: 501
        c = wing_icone.disponible()
    finally:
        sys.platform = plat0
        if euid0 is not None:
            os.geteuid = euid0
        elif hasattr(os, "geteuid"):
            del os.geteuid
        if var0 is None:
            os.environ.pop("WING_SANS_ICONE", None)
        else:
            os.environ["WING_SANS_ICONE"] = var0
    if a == (False, None) and b is False and c is True:
        ok("WING_SANS_ICONE=1 → aucune icône ; lancé en root (repli admin) → aucune "
           "icône ; utilisateur normal → icône proposée")
    else:
        echec("les portes de l'icône ne se comportent pas comme annoncé",
              f"WING_SANS_ICONE={a} (attendu (False, None)) · root={b} (attendu "
              f"False) · utilisateur={c} (attendu True)")

    # (b) fail-safe : une exception de l'icône ne remonte JAMAIS, l'app sert comme avant
    sauv = (wing_icone.disponible, wing_icone._preparer_macos,
            wing_icone._preparer_windows, sys.platform)
    traces, res = [], {}
    try:
        def _boum(*a, **k):
            raise RuntimeError("icône cassée")
        wing_icone.disponible = lambda: True
        wing_icone._preparer_macos = _boum
        wing_icone._preparer_windows = _boum
        for plat in ("darwin", "win32"):
            sys.platform = plat
            try:
                res[plat] = wing_icone.preparer(
                    lambda: None, lambda: None,
                    log=lambda cle, **kw: traces.append(cle))
            except Exception as e:                      # ne doit PAS arriver
                res[plat] = f"A LEVÉ {e!r}"
    finally:
        (wing_icone.disponible, wing_icone._preparer_macos,
         wing_icone._preparer_windows, sys.platform) = sauv
    if res == {"darwin": None, "win32": None} and traces == ["journal.icone.ko"] * 2:
        ok("une icône qui plante : preparer() renvoie None sans lever et le journal "
           "le dit (macOS et Windows) — l'app démarre quand même")
    else:
        echec("l'échec de l'icône n'est pas absorbé", f"{res} · journal : {traces}")

    # (c) main() : serveur déplacé sur un fil seulement quand une boucle existe
    try:
        src = inspect.getsource(ui.main)
    except Exception as e:
        src = ""
        echec("main() illisible — contrôle aveugle", str(e))
    pb = []
    if "wing_icone.preparer(" not in src:
        pb.append("main() n'appelle plus wing_icone.preparer")
    if not re.search(r"quitter\s*=\s*_quitter_depuis_icone\b", src):
        pb.append("« Quitter » de l'icône n'est plus branché sur _quitter_depuis_icone")
    if not re.search(r"ouvrir\s*=\s*_ouvrir_depuis_icone\b", src):
        pb.append("« Ouvrir » de l'icône n'est plus branché sur _ouvrir_depuis_icone")
    # « Quitter » = le MÊME arrêt propre que ⏻ Quitter, journalisé AVANT (sans cette
    # ligne l'arrêt depuis l'icône ne laissait aucune trace — constaté sur l'Asus).
    mq = re.search(r"def _quitter_depuis_icone\(\):\s*\n(?P<c>(?:[ \t]+[^\n]*\n|\s*\n)+)", src)
    if not mq:
        pb.append("_quitter_depuis_icone a disparu de main()")
    else:
        corps = "\n".join(l.split("#")[0] for l in mq.group("c").splitlines())
        i_log = corps.find('log("journal.moteur.arret_icone")')
        i_arret = corps.find("arret_propre()")
        if i_log < 0 or i_arret < 0 or i_log > i_arret:
            pb.append("_quitter_depuis_icone ne journalise plus AVANT arret_propre()")
    mo = re.search(r"def _ouvrir_depuis_icone\(\):\s*\n(?P<c>(?:[ \t]+[^\n]*\n|\s*\n)+)", src)
    if not mo:
        pb.append("_ouvrir_depuis_icone a disparu de main()")
    else:
        corps = "\n".join(l.split("#")[0] for l in mo.group("c").splitlines())
        for jeton in ("activer_fenetre_page()", "_ouvrir_url(url)"):
            if jeton not in corps:
                pb.append(f"_ouvrir_depuis_icone n'utilise plus {jeton}")
    if not re.search(r"if boucle_icone is not None:\s*\n\s*threading\.Thread\("
                     r"target=server\.serve_forever", src):
        pb.append("avec une boucle d'icône, serve_forever ne passe plus sur un fil")
    if not re.search(r"boucle_icone\(\)\s*\n\s*else:\s*\n\s*server\.serve_forever\(\)", src):
        pb.append("sans icône, l'ancien serve_forever sur le fil principal a disparu")
    if src and not pb:
        ok("main() : avec boucle d'icône → serveur sur un fil + boucle sur le principal ; "
           "sans icône → serve_forever comme avant ; « Quitter » = arret_propre journalisé "
           "avant ; « Ouvrir » ramène la fenêtre de la page (Windows) avant d'ouvrir un onglet")
    elif src:
        echec("câblage de l'icône dans main() faussé", " ; ".join(pb))
    if not callable(getattr(ui, "arret_propre", None)):
        echec("arret_propre introuvable : « Quitter » de l'icône ne pourrait rien arrêter")

    # (d) « Quitter » ne tue jamais l'app à sec : aucun terminate / exit direct dans l'icône
    code = (HERE / "wing_icone.py").read_text(encoding="utf-8")
    code_sans_com = "\n".join(l.split("#")[0] for l in code.splitlines())
    brut = [m for m in (".terminate_(", "sys.exit(", "os._exit(", "os.kill(")
            if m in code_sans_com]
    if brut:
        echec("l'icône arrête l'app sans passer par arret_propre (wing non rendue, "
              "assistant clavier orphelin)", ", ".join(brut))
    else:
        ok("aucun arrêt brut dans wing_icone.py (terminate / exit / kill) : l'arrêt "
           "est celui, propre, qu'on lui fournit")

    # (e) libellés présents en français ET en anglais
    manque = []
    for lg in ("fr", "en"):
        d = json.loads((HERE / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        for cle in _CLES_UI + _CLES_JOURNAL + _CLES_VOILE:
            if not str(d.get(cle, "")).strip():
                manque.append(f"{lg}:{cle}")
        if "{err}" not in str(d.get("journal.icone.ko", "")):
            manque.append(f"{lg}:journal.icone.ko sans {{err}}")
    if manque:
        echec("clés de langue de l'icône manquantes", " ; ".join(manque))
    else:
        ok("les 4 libellés ui.icone.*, les messages journal.icone.* / arret_icone et les "
           "2 textes du voile « moteur arrêté » existent en fr ET en")

    # (f) délégué macOS : appelé directement (pas de boucle, pas d'icône réelle)
    if sys.platform != "darwin":
        note("délégué du Dock : contrôle exécuté sur macOS seulement")
    else:
        try:
            import objc          # noqa: F401
            import AppKit        # noqa: F401
        except Exception as e:
            note(f"délégué du Dock non vérifié ici (pyobjc absent : {e})")
        else:
            appels = {"ouvrir": 0, "quitter": 0}
            boucle = wing_icone.preparer(
                lambda: appels.__setitem__("ouvrir", appels["ouvrir"] + 1),
                lambda: appels.__setitem__("quitter", appels["quitter"] + 1))
            if not callable(boucle):
                echec("preparer() ne renvoie pas de boucle sur macOS", repr(boucle))
            else:
                import objc
                delegue = objc.lookUpClass("_Delegue").alloc().init()
                rep = delegue.applicationShouldTerminate_(None)
                reouv = delegue.applicationShouldHandleReopen_hasVisibleWindows_(None, False)
                fin = time.time() + 2
                while time.time() < fin and not (appels["ouvrir"] and appels["quitter"]):
                    time.sleep(0.02)
                if rep == 0 and appels["quitter"] == 1 and reouv is True \
                        and appels["ouvrir"] == 1:
                    ok("Dock : « Quitter » (⌘Q compris) annule le terminate de macOS et "
                       "lance NOTRE arrêt ; un clic sur l'icône rouvre la page")
                else:
                    echec("le délégué du Dock se comporte mal",
                          f"terminate→{rep} (attendu 0) · quitter×{appels['quitter']} "
                          f"(attendu 1) · reopen→{reouv} (attendu True) · "
                          f"ouvrir×{appels['ouvrir']} (attendu 1)")

                # Cmd+Tab (activation de l'app, sans fenêtre à montrer) ramène la page,
                # avec deux gardes : pas pendant les premières secondes après le
                # lancement, pas deux fois de suite. Même délégué, même compteur.
                def _activer(attente=0.3):
                    delegue.applicationDidBecomeActive_(None)
                    time.sleep(attente)
                    return appels["ouvrir"]
                t0 = wing_icone._T0
                try:
                    # A. app « installée », JUSTE après le clic Dock (qui a posé _derniere)
                    wing_icone._T0 = time.monotonic() - 100
                    n_apres_clic = _activer()
                    # B. app « jeune », anti-doublon refroidi : seule la garde des
                    #    premières secondes peut encore refuser
                    time.sleep(2.1)
                    wing_icone._T0 = time.monotonic()
                    n_jeune = _activer()
                    # C. app « installée », rien de récent : ouvre
                    wing_icone._T0 = time.monotonic() - 100
                    n_ouvre = _activer()
                    # D. aussitôt après : jamais deux fois de suite
                    n_doublon = _activer()
                finally:
                    wing_icone._T0 = t0
                if (n_apres_clic, n_jeune, n_ouvre, n_doublon) == (1, 1, 2, 2):
                    ok("Dock : Cmd+Tab ramène la page — ignoré dans les 6 s après le "
                       "lancement, ignoré juste après un clic sur l'icône, ouvre ensuite, "
                       "jamais deux fois de suite")
                else:
                    echec("Cmd+Tab (activation de l'app) ne se comporte pas comme annoncé",
                          f"ouvertures cumulées : juste après le clic={n_apres_clic} (attendu 1) · "
                          f"app jeune={n_jeune} (attendu 1) · ensuite={n_ouvre} "
                          f"(attendu 2) · aussitôt après={n_doublon} (attendu 2)")

    # (g) Windows : bouton de la barre des tâches (fenêtre toujours réduite), PAS d'icône
    #     de zone de notification ; lecture de source (la boucle de messages ne
    #     s'exécute que sous Windows)
    pb = []
    if "Shell_NotifyIconW" in code_sans_com:
        pb.append("une icône de zone de notification est revenue (Shell_NotifyIconW)")
    for jeton in ("WS_EX_APPWINDOW", "SW_SHOWMINNOACTIVE"):
        if jeton not in code_sans_com:
            pb.append(f"{jeton} absent : plus de bouton dans la barre des tâches / "
                      f"fenêtre non réduite")
    m = re.search(r"if msg == WM_SYSCOMMAND[^\n]*:\s*\n(?P<c>(?:[ \t]{16,}[^\n]*\n)+)",
                  code_sans_com)
    if not m or "_ouvrir()" not in m.group("c") or "return 0" not in m.group("c"):
        pb.append("restaurer/agrandir ne fait plus « ouvrir la page + fenêtre reste "
                  "réduite (return 0) »")
    m = re.search(r"if msg == WM_CLOSE:\s*\n(?P<c>(?:[ \t]{16,}[^\n]*\n)+)", code_sans_com)
    if not m or "quitter" not in m.group("c") or "return 0" not in m.group("c") \
            or "DestroyWindow" in m.group("c") or "PostQuitMessage" in m.group("c"):
        pb.append("« Fermer la fenêtre » ne passe plus par l'arrêt propre (quitter) "
                  "avec return 0")
    if pb:
        echec("bouton de barre des tâches Windows mal conçu", " ; ".join(pb))
    else:
        ok("Windows : bouton de barre des tâches (fenêtre réduite, aucune icône de zone "
           "de notification) ; clic = ouvre la page sans restaurer ; « Fermer la "
           "fenêtre » = arrêt propre (lecture de source — NON exécuté ici)")

    # (h) Windows : un fil d'icône qui lève est journalisé (garde de _preparer_windows) —
    #     EXÉCUTÉ : le fil tourne hors du try de preparer()
    fil0 = wing_icone._fil_windows
    traces = []
    try:
        def _plante(*a, **k):
            raise OSError("fenêtre refusée")
        wing_icone._fil_windows = _plante
        wing_icone._preparer_windows(lambda: None, lambda: None,
                                     lambda cle, **kw: traces.append((cle, kw)))
        fin = time.time() + 3
        while time.time() < fin and not traces:
            time.sleep(0.02)
    finally:
        wing_icone._fil_windows = fil0
    if traces and traces[0][0] == "journal.icone.ko" and "err" in traces[0][1]:
        ok("Windows : si le fil de l'icône lève, « journal.icone.ko » est écrit (le fil "
           "tourne hors du try de preparer())")
    else:
        echec("l'échec du fil de l'icône Windows n'est pas journalisé", f"{traces}")

    # (i) Windows : ramener la fenêtre de la page ne lève JAMAIS et renvoie False quand
    #     elle est introuvable ou hors Windows (l'appelant ouvre alors la page).
    # ⚠️ Portable : sur une VRAIE machine Windows, l'appel réel trouverait la fenêtre
    # de la page ouverte (et la mettrait au premier plan pendant le build !). On
    # remplace donc ctypes.WinDLL par une fonction qui LÈVE, sur toutes les plateformes
    # (constaté sur l'Asus : le contrôle d'origine y renvoyait True).
    import ctypes
    plat0 = sys.platform
    avait_windll = hasattr(ctypes, "WinDLL")
    windll0 = getattr(ctypes, "WinDLL", None)

    def _windll_qui_leve(*a, **k):
        raise OSError("API Windows indisponible (simulé)")

    res = {}
    try:
        sys.platform = "linux"
        res["hors_windows"] = wing_icone.activer_fenetre_page()
        sys.platform = "win32"
        ctypes.WinDLL = _windll_qui_leve
        try:
            res["erreur_windows"] = wing_icone.activer_fenetre_page()
        except Exception as e:                           # ne doit PAS arriver
            res["erreur_windows"] = f"A LEVÉ {e!r}"
    finally:
        sys.platform = plat0
        if avait_windll:
            ctypes.WinDLL = windll0
        else:
            try:
                del ctypes.WinDLL
            except AttributeError:
                pass
    if res == {"hors_windows": False, "erreur_windows": False}:
        ok("Windows : activer_fenetre_page() renvoie False (hors Windows, ou si l'API "
           "échoue) sans jamais lever — la page est alors ouverte normalement")
    else:
        echec("activer_fenetre_page() ne se comporte pas comme annoncé", f"{res}")

    # (j) bridge.js : le voile « Wing Bridge est arrêté » — EXÉCUTÉ dans node avec un
    #     DOM factice : pas avant 3 sondages ratés d'affilée, retiré au premier réussi
    _controle_voile_js(HERE)

    # (m) pastille « Bridge » wing DÉBRANCHÉE : orange « en attente », plus de vert
    #     avec la dernière cadence connue (signalé par l'auteur le 10/12/2026)
    _controle_pastille_bridge_sans_wing(HERE)

    # (k) démarrage : pas de 2ᵉ onglet quand l'ancien s'est reconnecté
    _controle_ouverture_demarrage(HERE)

    # (l) macOS : App Nap désactivé AVANT app.run() (sans quoi la boucle USB tombe à ~7,7 Hz)
    _controle_app_nap(HERE)

    # (n) Windows : fenêtre dédiée (navigateur Chromium en mode application)
    _controle_fenetre_dediee(HERE, ui)

    # (o) Windows : onglet caché derrière d'autres → sélectionné par UI Automation
    _controle_onglet_cache(HERE)
    # (p) la page qui n'a jamais démarré se recharge une fois ; catalogues avec délai
    _controle_demarrage_page(HERE)


_SCRIPT_VOILE = r'''
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const m1 = src.match(/let echecsPoll = 0;[\s\S]*?\nfunction voileMoteurArrete[\s\S]*?\n\}\n/);
const m2 = src.match(/async function poll\(\) \{[\s\S]*?\n\}\n/);
const m3 = src.match(/async function quitApp\(\) \{[\s\S]*?\n\}\n/);
const m4 = src.match(/async function hardReset\(\) \{[\s\S]*?\n\}\n/);
if (!m1 || !m2 || !m3 || !m4) { console.log("@@" + JSON.stringify({erreur: "fonctions introuvables"})); process.exit(0); }
const corps = m1[0] + m2[0] + m3[0] + m4[0] + `
return {poll, quitApp, hardReset, presente: () => !!document.getElementById("voileMoteurArrete"),
        texte: () => (document.getElementById("voileMoteurArrete") || {}).texte};`;

// Un monde neuf par scénario : DOM factice, api commandée, confirm accepté.
function monde() {
  const els = {};
  const w = {innerHTML: [], reponse: "echec"};
  const document = {
    getElementById: (id) => els[id] || null,
    createElement: () => { const e = {style: {}, children: [], setAttribute() {}, remove() { delete els[this.id]; },
      appendChild(c) { this.children.push(c); } }; return e; },
    body: { appendChild: (e) => { els[e.id] = e; e.texte = e.children.map(c => c.textContent).join("|"); },
            set innerHTML(v) { w.innerHTML.push(v); } },
    querySelector: () => null,
  };
  const api = async () => { if (w.reponse === "echec") throw new Error("injoignable"); return {}; };
  const sessionStorage = {getItem: () => null, setItem() {}};
  const t = (k) => "T:" + k;
  const tHtml = (k) => "H:" + k;
  const confirm = () => true;
  const fetch = async () => { throw new Error("hors ligne"); };
  const setTimeout = () => 0;
  w.o = new Function("document", "api", "sessionStorage", "t", "location", "tHtml", "confirm",
                     "fetch", "setTimeout", corps)(
    document, api, sessionStorage, t, {reload() {}}, tHtml, confirm, fetch, setTimeout);
  return w;
}

(async () => {
  const sortie = {};
  // 1. Coupure venue d'ailleurs (Dock, plantage) : 3 échecs → voile ; un succès le retire.
  let w = monde(); const etapes = [];
  for (let i = 0; i < 3; i++) { await w.o.poll(); etapes.push(w.o.presente()); }
  sortie.texte = w.o.texte();
  w.reponse = "ok"; await w.o.poll(); etapes.push(w.o.presente());
  sortie.etapes = etapes;
  // 2. ⏻ Quitter confirmé : voile TOUT DE SUITE, un seul message, et un sondage réussi
  //    (le moteur répond encore un instant) ne le retire PAS.
  w = monde(); w.reponse = "ok";
  await w.o.quitApp();
  sortie.quit = {voile: w.o.presente(), innerHTML: w.innerHTML.length};
  await w.o.poll();
  sortie.quit.apres_succes = w.o.presente();
  w.reponse = "echec"; for (let i = 0; i < 4; i++) await w.o.poll();
  sortie.quit.apres_echecs = w.o.presente();
  // 3. 🔄 : la page « redémarrage » a son propre message → jamais de voile.
  w = monde(); w.reponse = "ok";
  await w.o.hardReset();
  w.reponse = "echec"; for (let i = 0; i < 5; i++) await w.o.poll();
  sortie.reset = {voile: w.o.presente(), innerHTML: w.innerHTML.length};
  console.log("@@" + JSON.stringify(sortie));
})();
'''


def _controle_voile_js(HERE_):
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    node = shutil.which("node") or next(
        (c for c in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if os.path.exists(c)), None)
    bridge = (HERE_ / "ui" / "bridge.js").read_text(encoding="utf-8")
    pb = []
    if 't("ui.bridge.arrete.titre")' not in bridge or 't("ui.bridge.arrete.texte")' not in bridge:
        pb.append("les textes du voile ne passent plus par t() (non traduits)")
    # Un SEUL message d'arrêt : l'ancienne page « Bridge arrêté » (innerHTML) est partie,
    # clé comprise (sinon deux messages se superposent — constaté sur Mac).
    if "arrete_page" in bridge:
        pb.append("bridge.js référence encore ui.bridge.arrete_page (second message d'arrêt)")
    for lg in ("fr", "en"):
        cat = json.loads((HERE_ / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        if "ui.bridge.arrete_page" in cat:
            pb.append(f"la clé ui.bridge.arrete_page traîne encore dans {lg}.json")
    if not node:
        if pb:
            echec("voile « moteur arrêté » mal câblé", " ; ".join(pb))
        note("node introuvable — comportement du voile « moteur arrêté » NON exécuté")
        return
    d = Path(tempfile.mkdtemp())
    try:
        f = d / "voile.js"
        f.write_text(_SCRIPT_VOILE, encoding="utf-8")
        r = subprocess.run([node, str(f), str(HERE_ / "ui" / "bridge.js")],
                           capture_output=True, text=True, timeout=30)
    finally:
        import shutil as _sh
        _sh.rmtree(d, ignore_errors=True)
    l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
    res = json.loads(l[0][2:]) if l else {"erreur": (r.stderr or r.stdout)[-300:]}
    if "erreur" in res:
        echec("le contrôle du voile n'a pas pu s'exécuter — contrôle aveugle", res["erreur"])
        return
    if res.get("etapes") != [False, False, True, False]:
        pb.append(f"présence du voile après 1, 2, 3 échecs puis un succès : "
                  f"{res.get('etapes')} (attendu [False, False, True, False])")
    if "ui.bridge.arrete.titre" not in str(res.get("texte")):
        pb.append("le voile n'affiche pas le texte traduit")
    q = res.get("quit") or {}
    if q != {"voile": True, "innerHTML": 0, "apres_succes": True, "apres_echecs": True}:
        pb.append(f"⏻ Quitter : {q} (attendu voile posé tout de suite, aucun second message "
                  f"innerHTML, voile CONSERVÉ par un sondage réussi puis par les échecs)")
    rz = res.get("reset") or {}
    if rz.get("voile") is not False or rz.get("innerHTML") != 1:
        pb.append(f"🔄 : {rz} (attendu : jamais de voile pendant le redémarrage, la page "
                  f"« redémarrage » écrite une seule fois)")
    if pb:
        echec("voile « moteur arrêté » faux", " ; ".join(pb))
    else:
        ok("page : le voile « Wing Bridge est arrêté » n'apparaît qu'au 3ᵉ sondage raté "
           "d'affilée (textes traduits) et disparaît au premier succès ; ⏻ Quitter le pose "
           "tout de suite, SEUL message, et un sondage réussi ne le retire pas ; 🔄 n'en "
           "montre jamais (exécuté dans node)")


def _controle_ouverture_demarrage(HERE_):
    """Démarrage : le navigateur s'ouvre après 3 s, et PAS si un onglet est revenu."""
    import re
    import textwrap
    src = (HERE_ / "wing_ui.py").read_text(encoding="utf-8")
    m = re.search(r"^( +)def _ouvrir_navigateur\(\):\n(.*?)^\1threading\.Timer\(([\d.]+), "
                  r"_ouvrir_navigateur\)\.start\(\)", src, re.S | re.M)
    if not m:
        echec("_ouvrir_navigateur introuvable dans wing_ui.py — contrôle aveugle")
        return
    corps, delai = m.group(0), m.group(3)
    pb = []
    i_actif, i_ouvre = corps.find("_ui_active()"), corps.find("_ouvrir_url(url)")
    if i_actif < 0 or i_ouvre < 0 or i_actif > i_ouvre:
        pb.append("_ui_active() n'est plus testé AVANT _ouvrir_url (2ᵉ onglet à la relance)")
    if float(delai) < 3.0:
        pb.append(f"ouverture différée de {delai} s (< 3 s : l'ancien onglet n'a pas le temps "
                  f"de se reconnecter)")
    # Exécution : vrai corps de la fonction, dépendances factices.
    fonction = textwrap.dedent(m.group(0)).split("threading.Timer")[0]
    res = {}
    for nom, actif in (("onglet_revenu", True), ("aucun_onglet", False)):
        appels, traces = [], []
        g = {"_ui_active": lambda a=actif: a,
             "_ouvrir_url": lambda u, ap=appels: ap.append(u) or True,
             "log": lambda cle, **k: traces.append(cle), "url": "http://x"}
        exec(fonction, g)
        g["_ouvrir_navigateur"]()
        res[nom] = (len(appels), traces)
    if res["onglet_revenu"] != (0, ["journal.demarrage.onglet_reconnecte"]):
        pb.append(f"onglet revenu : {res['onglet_revenu']} (attendu : rien d'ouvert, "
                  f"journal onglet_reconnecte)")
    if res["aucun_onglet"] != (1, ["journal.demarrage.navigateur_ok"]):
        pb.append(f"aucun onglet : {res['aucun_onglet']} (attendu : une ouverture)")
    for lg in ("fr", "en"):
        cat = json.loads((HERE_ / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        if "journal.demarrage.onglet_reconnecte" not in cat:
            pb.append(f"clé journal.demarrage.onglet_reconnecte absente de {lg}.json")
    if pb:
        echec("ouverture du navigateur au démarrage fausse", " ; ".join(pb))
    else:
        ok("démarrage : le navigateur s'ouvre après 3 s, sauf si un onglet déjà ouvert s'est "
           "reconnecté (exécuté avec _ui_active / _ouvrir_url factices)")


# ── (l) App Nap ───────────────────────────────────────────────────────────────
# 🐛 MESURÉ (wing branchée, même build, mode bridge) : avec l'icône du Dock la boucle USB
# tombait à ~7,7 Hz au lieu de ~31 Hz (macOS met en « App Nap » une app du Dock sans
# fenêtre visible). Désactiver App Nap AVANT `app.run()` (qui ne rend jamais la main) et
# GARDER la référence de l'activité ramène ~31 Hz. Le contrôle exécute la vraie `boucle()`
# dans un process à part, avec NSApplication / NSProcessInfo factices.
_SCRIPT_NAP = r'''
import sys, json
sys.path.insert(0, sys.argv[1]); mode = sys.argv[2]
import AppKit, Foundation, wing_icone
ordre = []
options = []
class App:
    def setActivationPolicy_(self, *a): pass
    def setApplicationIconImage_(self, *a): pass
    def setDelegate_(self, *a): pass
    def run(self): ordre.append("run")
class NSApp:
    @staticmethod
    def sharedApplication(): return App()
class Info:
    def beginActivityWithOptions_reason_(self, o, r):
        if mode == "echec": raise RuntimeError("simulé")
        ordre.append("nap"); options.append(o); return object()
class NSPI:
    @staticmethod
    def processInfo(): return Info()
AppKit.NSApplication = NSApp
Foundation.NSProcessInfo = NSPI
logs = []
b = wing_icone.preparer(lambda: None, lambda: None, log=lambda *a, **k: logs.append(a[0]))
b()
print("@@" + json.dumps({"ordre": ordre, "logs": logs, "garde": hasattr(b, "_activite"), "options": options}))
'''


def _jouer_nap(HERE_, mode):
    import subprocess
    r = subprocess.run([sys.executable, "-c", _SCRIPT_NAP, str(HERE_), mode],
                       capture_output=True, text=True, timeout=40,
                       env={**os.environ, "WING_SANS_ICONE": ""})
    l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
    return json.loads(l[0][2:]) if l else {"erreur": (r.stderr or r.stdout)[-300:]}


def _controle_app_nap(HERE_):
    """App Nap désactivé avant app.run(), référence gardée, échec journalisé sans bloquer."""
    src = (HERE_ / "wing_icone.py").read_text(encoding="utf-8")
    i_nap = src.find("beginActivityWithOptions_reason_")
    i_run = src.find("app.run()")
    pb = []
    if i_nap < 0:
        pb.append("beginActivityWithOptions_reason_ absent : App Nap n'est plus désactivé")
    elif i_run < 0 or i_nap > i_run:
        pb.append("App Nap est désactivé APRÈS app.run() (qui ne rend jamais la main)")
    if "boucle._activite" not in src:
        pb.append("la référence de l'activité n'est plus conservée (libérée = App Nap revient)")
    if pb:
        echec("App Nap mal désactivé dans l'icône macOS", " ; ".join(pb))
        return
    if sys.platform != "darwin":
        ok("App Nap : désactivé avant app.run() avec référence gardée (lecture de source ; "
           "exécution sur macOS seulement)")
        return
    try:
        import objc      # noqa: F401
        import AppKit    # noqa: F401
    except Exception as e:
        note(f"App Nap : exécution non faite ici (pyobjc absent : {e})")
        return
    normal, panne = _jouer_nap(HERE_, "normal"), _jouer_nap(HERE_, "echec")
    if "erreur" in normal or "erreur" in panne:
        echec("le script App Nap a planté — contrôle aveugle",
              str(normal.get("erreur") or panne.get("erreur")))
        return
    if normal.get("ordre") != ["nap", "run"]:
        pb.append(f"ordre des appels {normal.get('ordre')} (attendu : App Nap puis run)")
    if not normal.get("garde"):
        pb.append("référence de l'activité non conservée (boucle._activite)")
    if "journal.icone.ko" in normal.get("logs", []):
        pb.append("journal.icone.ko écrit alors que tout va bien")
    opts = normal.get("options") or []
    if len(opts) != 1:
        pb.append(f"options d'activité non relevées : {opts}")
    else:
        if opts[0] & (1 << 20):
            pb.append("l'activité garde le bit IdleSystemSleepDisabled (1<<20) : l'app empêcherait "
                      "le Mac de s'endormir")
        if (opts[0] & (0xFF << 32)) != (0xFF << 32):
            pb.append("l'activité a perdu LatencyCritical (0xFF<<32)")
    if panne.get("ordre") != ["run"] or "journal.icone.ko" not in panne.get("logs", []):
        pb.append(f"échec d'App Nap : {panne} (attendu : run quand même + journal.icone.ko)")
    if pb:
        echec("App Nap : comportement de boucle() faux", " ; ".join(pb))
    else:
        ok("App Nap désactivé AVANT app.run() sans bloquer la veille du Mac (bit 1<<20 absent, "
           "LatencyCritical présent), référence conservée ; si l'appel échoue, "
           "journal.icone.ko et l'app tourne quand même (boucle() exécutée avec AppKit factice)")


_SCRIPT_PASTILLE = r'''
const fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
const m = src.match(/function majSanteBridge\(s\) \{[\s\S]*?\n\}\n/);
if (!m) { console.log("@@" + JSON.stringify({erreur: "majSanteBridge introuvable"})); process.exit(0); }
let derniere = null;
const setHealth = (id, cls, val) => { derniere = {id, cls, val}; };
const t = (k, p) => (p && p.hz !== undefined) ? ` · ${p.hz} Hz` : "T:" + k;
const plural = (k, n, p) => "P:" + k;
const majSanteBridge = new Function("setHealth", "t", "plural", m[0] + "\nreturn majSanteBridge;")(setHealth, t, plural);
function cas(s) { derniere = null; majSanteBridge(s); return derniere; }
const saine = {hz: 31.5, vides: 0, t_read: 1};
const lente = {hz: 7.7, vides: 0, t_read: 1};
console.log("@@" + JSON.stringify({
  a: cas({mode: "bridge", wing: false, boucle: saine, thread_mort: {}}),
  b: cas({mode: "bridge", wing: true,  boucle: saine, thread_mort: {}}),
  c: cas({mode: "bridge", wing: true,  boucle: lente, thread_mort: {}}),
  d: cas({mode: "bridge", wing: false, boucle: saine, thread_mort: {usb_loop: true}}),
  e: cas({mode: "idle",   wing: false, boucle: saine, thread_mort: {}}),
  f: cas({mode: "idle",   wing: false, boucle: {hz: 14.9, vides: 2, t_read: 5, ecritures_ko: 3, erreurs_tour: 1}, thread_mort: {}}),
  f2: cas({mode: "idle",  wing: false, boucle: {hz: 7.7, vides: 3, t_read: 9, claim: "x"}, thread_mort: {}}),
  g: cas({mode: "learn",  wing: false, boucle: {hz: 14.9, vides: 2, t_read: 5}, thread_mort: {}}),
  h: cas({mode: "idle",   wing: true,  boucle: {hz: 14.9, vides: 0, t_read: 1}, thread_mort: {}}),
  h2: cas({mode: "bridge", wing: true, boucle: {hz: 9, vides: 2, t_read: 5, ecritures_ko: 3}, thread_mort: {}}),
  i: cas({mode: "idle",   wing: false, reprise_bridge: true,  boucle: {hz: 14.9, vides: 2, t_read: 5}, thread_mort: {}}),
  i2: cas({mode: "idle",  wing: false, reprise_bridge: false, boucle: {hz: 14.9, vides: 2, t_read: 5}, thread_mort: {}}),
}));
'''


def _statut_reprise_bridge():
    """/api/status expose `reprise_bridge` = resume_mode == "bridge", même en mode idle."""
    import etat
    import wing_statut
    pb = []
    try:
        for mode, resume, attendu in (("idle", "bridge", True), ("idle", None, False),
                                      ("bridge", None, False)):
            with etat.injecter() as E:
                E.STATE.update(mode=mode, resume_mode=resume)
                v = wing_statut.statut().get("reprise_bridge")
            if v is not attendu:
                pb.append(f"statut reprise_bridge={v!r} pour mode={mode} resume_mode={resume} "
                          f"(attendu {attendu})")
    except Exception as ex:
        pb.append(f"statut illisible : {type(ex).__name__}: {ex}")
    return pb


def _controle_pastille_bridge_sans_wing(HERE_):
    """Pastille « Bridge » : mode bridge + wing absente = orange « en attente de la wing »,
    SANS cadence. Les autres états ne bougent pas. Exécuté dans node (vrai majSanteBridge)."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    pb = []
    for lg in ("fr", "en"):
        cat = json.loads((HERE_ / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        if not cat.get("ui.sante.bridge.attente_wing"):
            pb.append(f"clé ui.sante.bridge.attente_wing absente de {lg}.json")
    node = shutil.which("node") or next(
        (c for c in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if os.path.exists(c)), None)
    bridge = (HERE_ / "ui" / "bridge.js").read_text(encoding="utf-8")
    if not node:
        i_att = bridge.find("ui.sante.bridge.attente_wing")
        i_bri = bridge.find('else if (s.mode === "bridge") {')
        if i_att < 0 or (i_bri >= 0 and i_att > i_bri):
            pb.append("la branche « wing absente » manque ou vient APRÈS la branche bridge")
        if pb:
            echec("pastille Bridge sans wing mal câblée", " ; ".join(pb))
        else:
            ok("pastille Bridge : branche « en attente de la wing » avant la branche bridge")
        note("node introuvable — pastille Bridge sans wing NON exécutée (lecture de source)")
        return
    d = Path(tempfile.mkdtemp())
    try:
        f = d / "pastille.js"
        f.write_text(_SCRIPT_PASTILLE, encoding="utf-8")
        r = subprocess.run([node, str(f), str(HERE_ / "ui" / "bridge.js")],
                           capture_output=True, text=True, timeout=30)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
    res = json.loads(l[0][2:]) if l else {"erreur": (r.stderr or r.stdout)[-300:]}
    if "erreur" in res:
        echec("le contrôle de la pastille Bridge n'a pas pu s'exécuter — contrôle aveugle",
              res["erreur"])
        return
    a, b, c, dd, e, f, f2, g, h, h2, i1, i2 = (res.get(k) or {} for k in
                                      ("a", "b", "c", "d", "e", "f", "f2", "g", "h", "h2", "i", "i2"))
    # Chemin Windows « errno 5 » : reconnexion automatique = mode idle + bridge ATTENDU.
    if i1.get("cls") != "warn" or i1.get("val") != "T:ui.sante.bridge.attente_wing":
        pb.append(f"repos + bridge attendu (reprise_bridge), wing absente : {i1} "
                  f"(attendu orange « en attente de la wing », sans cadence)")
    if i2.get("cls") != "off" or "Hz" in str(i2.get("val", "")):
        pb.append(f"repos sans bridge attendu, wing absente : {i2} (attendu « arrêté » sans Hz)")
    if a.get("cls") != "warn" or a.get("val") != "T:ui.sante.bridge.attente_wing":
        pb.append(f"bridge + wing absente : {a} (attendu orange « en attente de la wing », "
                  f"sans cadence)")
    if b.get("cls") != "on" or b.get("val") != "T:ui.sante.bridge.actif · 31.5 Hz":
        pb.append(f"bridge + wing branchée saine : {b} (attendu vert « actif » + cadence)")
    if c.get("cls") != "warn" or not str(c.get("val", "")).startswith("T:ui.sante.bridge.lent"):
        pb.append(f"bridge + wing branchée lente : {c} (attendu orange « lent »)")
    if dd.get("cls") != "" or dd.get("val") != "T:ui.sante.bridge.usb_morte":
        pb.append(f"thread USB mort, wing absente : {dd} (attendu rouge, PRIORITAIRE)")
    if e.get("cls") != "off" or not str(e.get("val", "")).startswith("T:ui.sante.bridge.arrete"):
        pb.append(f"mode repos, wing absente : {e} (attendu « arrêté »)")
    # Wing absente : AUCUN chiffre périmé (cadence, vides, écritures refusées) dans la pastille.
    for nom, cas_, cls_attendue in (("repos", f, "off"), ("repos, cadence périmée LENTE", f2, "off"),
                                  ("apprentissage", g, "warn")):
        v = str(cas_.get("val", ""))
        if cas_.get("cls") != cls_attendue or "Hz" in v or "P:" in v or "lent" in v:
            pb.append(f"mode {nom}, wing absente : {cas_} (attendu {cls_attendue!r} sans Hz ni détail)")
    # Wing présente : comportement d'avant strictement inchangé.
    if h.get("cls") != "off" or "14.9 Hz" not in str(h.get("val", "")):
        pb.append(f"mode repos, wing branchée : {h} (attendu « arrêté » + cadence affichée)")
    if h2.get("cls") != "warn" or "P:ui.sante.bridge.ecritures_ko" not in str(h2.get("val", "")) \
            or not str(h2.get("val", "")).startswith("T:ui.sante.bridge.lent"):
        pb.append(f"bridge lent + écritures refusées, wing branchée : {h2} (attendu « lent » + détails)")
    pb += _statut_reprise_bridge()
    if pb:
        echec("pastille Bridge : état faux quand la wing est débranchée", " ; ".join(pb))
    else:
        ok("pastille Bridge : wing débranchée → orange « en attente de la wing » sans cadence ; "
           "wing branchée saine/lente, thread mort et repos inchangés (exécuté dans node)")


_PF = r"C:\Program Files"
_PF86 = r"C:\Program Files (x86)"
_LAD = r"C:\Users\u\AppData\Local"
_FF = _PF + r"\Mozilla Firefox\firefox.exe"
_IE = _PF + r"\Internet Explorer\iexplore.exe"
_EDGE = _PF86 + r"\Microsoft\Edge\Application\msedge.exe"
_CHROME = _PF + r"\Google\Chrome\Application\chrome.exe"
_OPERA = _LAD + r"\Programs\Opera\opera.exe"
_CLE_UC = (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations"
           r"\http\UserChoice")


def _jouer_fenetre(wing_icone, prog_id, commandes, presents, plat="win32", popen_leve=False):
    """Exécute `ouvrir_fenetre_dediee` avec un faux registre / faux disque / faux Popen.
    Renvoie (résultat, appels Popen [(args, kwargs)], traces journal, lectures registre)."""
    appels, traces, lectures = [], [], []

    def lire(racine, chemin, valeur=""):
        lectures.append((racine, chemin))
        if racine == "HKCU" and chemin == _CLE_UC and valeur == "ProgId":
            return prog_id
        if racine == "HKCR" and chemin.endswith(r"\shell\open\command"):
            return commandes.get(chemin[:-len(r"\shell\open\command")])
        return None

    def popen(args, **kw):
        if popen_leve:
            raise OSError("boom")
        appels.append((args, kw))

    sauv = (wing_icone._lire_registre, wing_icone._existe, wing_icone.subprocess.Popen,
            sys.platform, {k: os.environ.get(k) for k in
                           ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData")})
    try:
        wing_icone._lire_registre = lire
        wing_icone._existe = lambda c: c in presents
        wing_icone.subprocess.Popen = popen
        sys.platform = plat
        os.environ["ProgramFiles"], os.environ["ProgramFiles(x86)"] = _PF, _PF86
        os.environ["LocalAppData"] = _LAD
        r = wing_icone.ouvrir_fenetre_dediee("http://127.0.0.1:8765",
                                             log=lambda c, **k: traces.append((c, k)))
    finally:
        (wing_icone._lire_registre, wing_icone._existe, wing_icone.subprocess.Popen,
         sys.platform, env0) = sauv
        for k, v in env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return r, appels, traces, lectures


def _controle_fenetre_dediee(HERE_, ui):
    """Windows : la page s'ouvre dans une fenêtre sans onglets, quel que soit le
    navigateur ; repli sur l'onglet sinon. Tout est simulé (aucun vrai registre)."""
    import wing_icone
    pb = []
    opera_cmd = '"' + _OPERA + '" -- "%1"'
    ie_cmd = r'"C:\Program Files\Internet Explorer\iexplore.exe" %1'
    ff_cmd = r'"C:\Program Files\Mozilla Firefox\firefox.exe" -osint -url "%1"'

    def cas(nom, attendu_exe, **kw):
        r, ap, tr, _ = _jouer_fenetre(wing_icone, **kw)
        if attendu_exe is None:
            if r is not False or ap:
                pb.append(f"{nom} : attendu repli (False, rien lancé), obtenu {r} {ap}")
        elif r is not True or not ap or ap[0][0][0] != attendu_exe:
            pb.append(f"{nom} : attendu {attendu_exe}, obtenu {r} {[a[0] for a in ap]}")
        return r, ap, tr

    # (1) défaut = Opera installé par utilisateur (OperaStable, commande « -- "%1" »)
    r, ap, tr = cas("défaut OperaStable", _OPERA, prog_id="OperaStable",
                    commandes={"OperaStable": opera_cmd}, presents={_OPERA, _EDGE})
    # arguments exacts
    if ap:
        args, kw = ap[0]
        # Opera IGNORE --app quand il tourne déjà (Asus) : --new-window, JAMAIS --app
        if args != [_OPERA, "--new-window", "http://127.0.0.1:8765"]:
            pb.append(f"Opera : arguments inattendus {args}")
        if any(x.startswith("--app") for x in args):
            pb.append("Opera ne doit JAMAIS recevoir --app (page jamais chargée)")
        if kw.get("shell"):
            pb.append("shell=True : interdit")
        if any("user-data-dir" in a for a in args):
            pb.append("--user-data-dir : l'app ne doit pas imposer un profil dédié")
        if not kw.get("creationflags", 0) & 0x08000000:
            pb.append("pas de CREATE_NO_WINDOW (console qui clignote)")
    if tr != [("journal.fenetre.dediee", {"nav": "opera"})]:
        pb.append(f"journal : {tr}")
    # (2) défaut = Firefox, Edge présent : on lance FIREFOX (jamais Edge) en nouvelle fenêtre
    r, ap, tr = cas("Firefox par défaut", _FF, prog_id="FirefoxURL-1",
                    commandes={"FirefoxURL-1": ff_cmd}, presents={_EDGE, _FF})
    if ap and ap[0][0] != [_FF, "-new-window", "http://127.0.0.1:8765"]:
        pb.append(f"Firefox : arguments inattendus {ap[0][0]}")
    # (3) défaut = Internet Explorer (enregistré mais non-Chromium) : repli, PAS Edge
    cas("iexplore ignoré", None, prog_id="IE.HTTP", commandes={"IE.HTTP": ie_cmd},
        presents={_EDGE, _IE})
    # (4) défaut = Edge / Chrome : celui-là
    _r, _ap, _tr = cas("défaut Edge", _EDGE, prog_id="MSEdgeHTM", commandes={"MSEdgeHTM": '"' + _EDGE + '" --single-argument %1'},
        presents={_EDGE, _CHROME})
    if _ap and _ap[0][0] != [_EDGE, "--app=http://127.0.0.1:8765", "--no-first-run"]:
        pb.append(f"Edge : attendu --app, obtenu {_ap[0][0]}")
    _r, _ap, _tr = cas("défaut Chrome (Edge présent)", _CHROME, prog_id="ChromeHTML",
        commandes={"ChromeHTML": '"' + _CHROME + '" -- "%1"'}, presents={_EDGE, _CHROME})
    if _ap and _ap[0][0][1] != "--app=http://127.0.0.1:8765":
        pb.append(f"Chrome : attendu --app, obtenu {_ap[0][0]}")
    # (5) défaut inconnu, illisible ou exécutable disparu : repli onglet, jamais un autre navigateur
    cas("défaut inconnu", None, prog_id="Autre", commandes={"Autre": r'"C:\x\autre.exe" %1'},
        presents={_EDGE, _CHROME, r"C:\x\autre.exe"})
    cas("défaut illisible", None, prog_id=None, commandes={}, presents={_EDGE, _CHROME})
    cas("défaut disparu", None, prog_id="OperaStable", commandes={"OperaStable": opera_cmd},
        presents={_EDGE, _CHROME})
    # (6) Popen qui lève : jamais d'exception, False
    try:
        r, ap, tr, _ = _jouer_fenetre(wing_icone, prog_id="OperaStable",
                                      commandes={"OperaStable": opera_cmd},
                                      presents={_OPERA}, popen_leve=True)
        if r is not False or tr:
            pb.append(f"Popen qui lève : attendu False sans journal, obtenu {r} {tr}")
    except Exception as e:
        pb.append(f"Popen qui lève : l'exception remonte ({e!r})")
    # (7) hors Windows : False, ni registre ni lancement
    r, ap, tr, lec = _jouer_fenetre(wing_icone, prog_id="OperaStable",
                                    commandes={"OperaStable": opera_cmd},
                                    presents={_OPERA}, plat="darwin")
    if r is not False or ap or lec:
        pb.append(f"hors Windows : doit être sans effet, obtenu {r} {ap} {lec}")

    # (8) _ouvrir_url : fenêtre dédiée d'abord, sinon webbrowser.open ; Mac inchangé
    res = {}
    class _TimerFaux:
        armes = []
        def __init__(self, delai, fn, args=()):
            self.delai, self.fn, self.args, self.daemon = delai, fn, args, False
        def start(self):
            _TimerFaux.armes.append((self.delai, self.fn, self.args, self.daemon))
    sauv = (sys.platform, wing_icone.ouvrir_fenetre_dediee, ui.webbrowser.open, ui.log,
            ui.threading.Timer)
    ui.threading.Timer = _TimerFaux
    try:
        for nom, plat, dediee in (("win_ok", "win32", True), ("win_repli", "win32", False),
                                  ("mac", "darwin", True)):
            ouvertes, traces, dediees = [], [], []
            sys.platform = plat
            wing_icone.ouvrir_fenetre_dediee = \
                lambda u, log=None, d=dediee, l=dediees: l.append(u) or d
            ui.webbrowser.open = lambda u, o=ouvertes: o.append(u) or True
            ui.log = lambda c, **k: traces.append(c)
            if plat == "darwin":
                os_geteuid = getattr(os, "geteuid", None)
                os.geteuid = lambda: 501
            try:
                r = ui._ouvrir_url("http://x")
            finally:
                if plat == "darwin":
                    if os_geteuid is not None:
                        os.geteuid = os_geteuid
                    else:
                        del os.geteuid
            res[nom] = (r, len(dediees), len(ouvertes), traces)
    finally:
        (sys.platform, wing_icone.ouvrir_fenetre_dediee, ui.webbrowser.open, ui.log,
         ui.threading.Timer) = sauv
    # le filet est armé UNE fois (fenêtre dédiée lancée), jamais sur repli ni sur Mac
    if len(_TimerFaux.armes) != 1 or _TimerFaux.armes[0][1] is not ui._verifier_fenetre \
            or _TimerFaux.armes[0][3] is not True \
            or _TimerFaux.armes[0][0] != ui.DELAI_VERIF_FENETRE_S:
        pb.append(f"filet non armé comme prévu (Timer daemon, _verifier_fenetre) : "
                  f"{[(a[0], a[1].__name__, a[3]) for a in _TimerFaux.armes]}")
    if ui.DELAI_VERIF_FENETRE_S <= ui.UI_PING_FRAIS_S:
        pb.append("délai du filet <= fraîcheur du battement : repli prématuré")
    # _verifier_fenetre : sans battement → onglet + journal ; avec → rien ; jamais d'exception
    sv = (ui.webbrowser.open, ui.log, ui._ui_active)
    try:
        for nom, actif, leve in (("sans_battement", False, False), ("avec_battement", True, False),
                                 ("open_leve", False, True)):
            ouv, tr = [], []
            def _open(u, o=ouv, l=leve):
                o.append(u)
                if l:
                    raise RuntimeError("boom")
                return True
            ui.webbrowser.open = _open
            ui.log = lambda c, t=tr, **k: t.append(c)
            ui._ui_active = lambda a=actif: a
            try:
                ui._verifier_fenetre("http://x")
            except Exception as e:
                pb.append(f"_verifier_fenetre ({nom}) lève : {e!r}")
            if nom == "sans_battement" and (ouv != ["http://x"] or tr != ["journal.fenetre.repli"]):
                pb.append(f"sans battement : attendu onglet + log repli, obtenu {ouv} {tr}")
            if nom == "avec_battement" and (ouv or tr):
                pb.append(f"avec battement : ne doit rien faire, obtenu {ouv} {tr}")
    finally:
        ui.webbrowser.open, ui.log, ui._ui_active = sv
    attendu = {"win_ok": (True, 1, 0, []),
               "win_repli": (True, 1, 1, ["journal.fenetre.repli"]),
               "mac": (True, 0, 1, [])}
    if res != attendu:
        pb.append(f"_ouvrir_url : {res} (attendu {attendu})")

    # (9) clés de langue
    for lg in ("fr", "en"):
        cat = json.loads((HERE_ / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        for cle in ("journal.fenetre.dediee", "journal.fenetre.repli"):
            if cle not in cat:
                pb.append(f"clé {cle} absente de {lg}.json")
        if "{nav}" not in cat.get("journal.fenetre.dediee", ""):
            pb.append(f"{lg}.json : journal.fenetre.dediee sans {{nav}}")
    if pb:
        echec("fenêtre dédiée Windows : comportement incorrect", " ; ".join(pb))
    else:
        ok("Windows : fenêtre dédiée — toujours le navigateur par défaut (Chromium "
           "--app, Opera par utilisateur compris ; Firefox -new-window) ; Internet Explorer, inconnu ou illisible "
           "→ repli, jamais un autre navigateur ; arguments "
           "exacts, sans shell ni profil ; Popen qui lève → repli ; sans effet hors Windows ; "
           "filet : sans page connectée au bout de 30 s → onglet ordinaire ; Opera en --new-window (il ignore --app) ; "
           "_ouvrir_url retombe sur l'onglet (simulé, rien n'a tourné sur un vrai Windows)")


def _controle_onglet_cache(HERE_):
    """Windows : le clic sur le bouton retrouve l'onglet de la page même caché
    (UI Automation, `Select()`), sans jamais être pire qu'avant. Tout est simulé."""
    import base64
    import re
    import textwrap
    import wing_icone
    pb = []

    # (1) la commande : -EncodedCommand (UTF-16LE), Select jamais Invoke, pas de shell
    argv, script = wing_icone._commande_uia("Wing \u2192 grandMA3")
    if "-EncodedCommand" not in argv or argv[0] != "powershell.exe" \
            or "-NonInteractive" not in argv:
        pb.append(f"commande PowerShell inattendue : {argv[:6]}")
    else:
        try:
            decode = base64.b64decode(argv[argv.index("-EncodedCommand") + 1]).decode("utf-16-le")
        except Exception as e:
            decode = ""
            pb.append(f"-EncodedCommand n'est pas de l'UTF-16LE en base64 : {e!r}")
        for jeton in ("FindAll", "TabItem", "SelectionItemPattern", ".Select()",
                      "Wing \u2192 grandMA3", "SetForegroundWindow", "IsIconic",
                      "Chrome_WidgetWin_1", "MozillaWindowClass", wing_icone._JETON_UIA):
            if jeton not in decode:
                pb.append(f"le script UIA ne contient plus « {jeton} »")
        i_res, i_sel = decode.find("ShowWindow($h, 9)"), decode.find(".Select()")
        if i_res < 0 or i_sel < 0 or i_res > i_sel:
            pb.append("le script UIA doit RESTAURER la fenêtre réduite AVANT Select() "
                      "(sinon page noire à la restauration)")
        if "InvokePattern" in decode:
            pb.append("le script UIA utilise InvokePattern (un onglet se SÉLECTIONNE)")
        if "__TITRE__" in decode or "__JETON__" in decode:
            pb.append("marqueur non remplacé dans le script UIA")

    # (2) activer_onglet_page : jeton → True ; tout le reste → False ; jamais d'exception
    plat0, run0 = sys.platform, wing_icone.subprocess.run
    appels = []

    class _R:
        def __init__(self, out):
            self.stdout = out

    def jouer(plat, comportement):
        appels.clear()
        traces = []

        def faux_run(argv_, **kw):
            appels.append((argv_, kw))
            if isinstance(comportement, Exception):
                raise comportement
            return _R(comportement)
        wing_icone.subprocess.run = faux_run
        sys.platform = plat
        try:
            return wing_icone.activer_onglet_page(log=lambda c, **k: traces.append(c)), traces
        except Exception as e:
            return f"A LEVÉ {e!r}", traces
        finally:
            sys.platform = plat0
            wing_icone.subprocess.run = run0

    try:
        r, tr = jouer("win32", wing_icone._JETON_UIA + "\n")
        if r is not True or tr != ["journal.icone.onglet_active"]:
            pb.append(f"jeton UIA reçu : attendu True + journal, obtenu {r} {tr}")
        kw = appels[0][1] if appels else {}
        if not kw.get("timeout") or kw.get("shell"):
            pb.append(f"subprocess.run sans timeout ou avec shell : {kw}")
        if not kw.get("creationflags"):
            pb.append("subprocess.run sans CREATE_NO_WINDOW (fenêtre noire à chaque clic)")
        for nom, comp in (("sortie vide", ""), ("autre sortie", "OK\n"),
                          ("erreur PowerShell", "Exception...\n"),
                          ("délai dépassé", wing_icone.subprocess.TimeoutExpired("p", 6)),
                          ("exception", OSError("introuvable"))):
            r, tr = jouer("win32", comp)
            if r is not False or tr:
                pb.append(f"{nom} : attendu False sans journal, obtenu {r} {tr}")
        r, tr = jouer("darwin", wing_icone._JETON_UIA + "\n")
        if r is not False or appels:
            pb.append(f"hors Windows : doit renvoyer False sans rien lancer ({r}, {len(appels)} appel(s))")
    finally:
        sys.platform = plat0
        wing_icone.subprocess.run = run0

    # (3) le câblage : titre → UIA → _ouvrir_url, UIA même si ui_active est faux
    src = (HERE_ / "wing_ui.py").read_text(encoding="utf-8")
    m = re.search(r"^( +)def _ouvrir_depuis_icone\(\):\n(.*?)^\1def _quitter_depuis_icone",
                  src, re.S | re.M)
    if not m:
        pb.append("_ouvrir_depuis_icone introuvable dans wing_ui.py — contrôle aveugle")
    else:
        fonction = textwrap.dedent("".join(m.group(0).splitlines(True)[:-1]))
        cas = {}
        for nom, actif, titre, uia in (("titre_ok", True, True, True), ("uia_ok", True, False, True),
                                       ("rien_ne_marche", True, False, False),
                                       ("page_inactive_onglet_cache", False, False, True)):
            ordre = []

            class _W:
                @staticmethod
                def activer_fenetre_page(*a, **k):
                    ordre.append("titre")
                    return titre

                @staticmethod
                def activer_onglet_page(*a, **k):
                    ordre.append("uia")
                    return uia
            g = {"sys": type("S", (), {"platform": "win32"}), "_ui_active": lambda a=actif: a,
                 "wing_icone": _W, "_ouvrir_url": lambda u, o=ordre: o.append("url") or True,
                 "log": lambda *a, **k: None, "url": "http://x"}
            exec(fonction, g)
            g["_ouvrir_depuis_icone"]()
            cas[nom] = ordre
        attendu = {"titre_ok": ["titre"], "uia_ok": ["titre", "uia"],
                   "rien_ne_marche": ["titre", "uia", "url"],
                   "page_inactive_onglet_cache": ["titre", "uia"]}
        if cas != attendu:
            pb.append(f"ordre des essais du clic : {cas} (attendu {attendu})")

    # (4) clés de langue
    for lg in ("fr", "en"):
        cat = json.loads((HERE_ / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
        if "journal.icone.onglet_active" not in cat:
            pb.append(f"clé journal.icone.onglet_active absente de {lg}.json")
    if pb:
        echec("onglet caché (UI Automation) : comportement incorrect", " ; ".join(pb))
    else:
        ok("Windows : onglet caché → UI Automation (-EncodedCommand, Select jamais Invoke, "
           "sans shell, avec délai) ; seul le jeton donne True, tout le reste False sans lever ; "
           "clic : titre → UIA → onglet, UIA aussi quand ui_active est faux (page cachée bridée) (simulé, rien n'a "
           "tourné sur un vrai Windows)")


# ── (p) Démarrage de la page : filet contre l'onglet « inerte » ──────────────────────
# Constat Asus (11/12/2026, 1 démarrage à froid sur 6) : HTML affiché, pastilles à « … »,
# init JS jamais démarrée, rien ne relançait. Cause NON établie : on pose un filet.
_SCRIPT_CATALOGUES = r"""
const vm = require("vm"), fs = require("fs");
const src = fs.readFileSync(process.argv[2], "utf8");
async function jouer(nom, faux_fetch) {
  const bac = {console: {warn() {}, log() {}}, setTimeout, clearTimeout, Promise,
               AbortController, localStorage: {getItem() { return null; }, setItem() {}},
               navigator: {language: "fr"}, document: {documentElement: {setAttribute() {}}},
               fetch: faux_fetch};
  bac.window = bac;
  vm.createContext(bac);
  vm.runInContext(src, bac);
  const t0 = Date.now();
  const fin = await Promise.race([bac.I18N_PRET.then(() => "resolu"),
                                  new Promise((r) => setTimeout(() => r("PAS RESOLU"), 8000))]);
  const cat = vm.runInContext("CATALOGUE.fr.cle", bac);
  return {fin, ms: Date.now() - t0, cle: cat === undefined ? null : cat};
}
(async () => {
  const sortie = {};
  sortie.normal = await jouer("normal", async () => ({ok: true, json: async () => ({cle: "v"})}));
  sortie.pendu = await jouer("pendu", () => new Promise(() => {}));
  console.log("@@" + JSON.stringify(sortie));
  process.exit(0);
})();
"""

_SCRIPT_SURVEILLANCE = r"""
const vm = require("vm"), fs = require("fs");
const code = fs.readFileSync(process.argv[2], "utf8");
function jouer({vivant, voile, stocke, stockage_leve}) {
  let reloads = 0, minuteur = null, ecrit = null;
  const maintenant = 1000000000000;
  const bac = {
    window: {__WING_VIVANT: vivant},
    document: {getElementById: (id) => (voile && id === "voileMoteurArrete") ? {} : null},
    sessionStorage: {
      getItem() { if (stockage_leve) throw new Error("bloqué"); return stocke == null ? null : String(stocke); },
      setItem(k, v) { if (stockage_leve) throw new Error("bloqué"); ecrit = [k, v]; }},
    location: {reload() { reloads++; }},
    setTimeout(f, ms) { minuteur = {f, ms}; return 1; },
    Date: {now: () => maintenant}};
  bac.window.sessionStorage = bac.sessionStorage;
  let exception = null;
  try { vm.runInNewContext(code, Object.assign(bac, {})); } catch (e) { exception = String(e); }
  const delai = minuteur ? minuteur.ms : null;
  try { if (minuteur) minuteur.f(); } catch (e) { exception = String(e); }
  return {reloads, delai, exception, ecrit: !!ecrit};
}
const maintenant = 1000000000000;
console.log("@@" + JSON.stringify({
  jamais_demarre: jouer({vivant: false}),
  deja_recharge: jouer({vivant: false, stocke: maintenant - 5000}),
  recharge_ancien: jouer({vivant: false, stocke: maintenant - 120000}),
  vivant: jouer({vivant: true}),
  voile: jouer({vivant: false, voile: true}),
  stockage_bloque: jouer({vivant: false, stockage_leve: true})}));
"""


def _controle_demarrage_page(HERE_):
    """La page qui n'a jamais démarré se recharge UNE fois ; les catalogues ont un délai."""
    import re
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    pb = []
    html = (HERE_ / "wing_ui.html").read_text(encoding="utf-8")
    init = (HERE_ / "ui" / "init.js").read_text(encoding="utf-8")
    i18n = (HERE_ / "ui" / "i18n.js").read_text(encoding="utf-8")

    # (a) statique : le script inline, AVANT les scripts defer, garde + délai ≥ 10 s
    m = re.search(r"<script>((?:(?!</script>).)*?wingRechargeDemarrage(?:(?!</script>).)*?)</script>",
                  html, re.S)
    premier_defer = html.find('<script src="/ui/core.js" defer>')
    code = m.group(1) if m else ""
    if not m:
        pb.append("script de surveillance de démarrage introuvable dans wing_ui.html (inline)")
    else:
        if premier_defer < 0 or m.start() > premier_defer:
            pb.append("la surveillance de démarrage vient APRÈS les scripts defer")
        d = re.search(r"DELAI_MS\s*=\s*(\d+)", code)
        if not d or int(d.group(1)) < 10000:
            pb.append("délai de la surveillance < 10 s (une machine lente serait rechargée à tort)")
        for jeton in ("sessionStorage", "__WING_VIVANT", "location.reload", "voileMoteurArrete",
                      "MIN_ENTRE_MS"):
            if jeton not in code:
                pb.append(f"la surveillance n'utilise plus {jeton}")
    corps = re.search(r"function demarrerInterface\(\) \{(.*?)appliquerLangue\(LANG\)", init, re.S)
    if not corps or "__WING_VIVANT = true" not in corps.group(1):
        pb.append("demarrerInterface ne pose plus window.__WING_VIVANT AVANT son premier travail")
    if "AbortController" not in i18n or "CATALOGUE_DELAI_MS" not in i18n \
            or "Promise.race" not in i18n:
        pb.append("chargerCatalogues n'a plus de délai (Promise.race / AbortController)")

    node = shutil.which("node") or next(
        (c for c in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if os.path.exists(c)), None)
    if node and m:
        d = Path(tempfile.mkdtemp())
        try:
            (d / "surv.js").write_text(_SCRIPT_SURVEILLANCE, encoding="utf-8")
            (d / "code.js").write_text(code, encoding="utf-8")
            r = subprocess.run([node, str(d / "surv.js"), str(d / "code.js")],
                               capture_output=True, text=True, timeout=30)
            l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
            res = json.loads(l[0][2:]) if l else None
            if res is None:
                pb.append("la surveillance n'a pas pu être exécutée : " + (r.stderr or r.stdout)[-200:])
            else:
                a, b, c, v, vo, sb = (res[k] for k in ("jamais_demarre", "deja_recharge",
                                       "recharge_ancien", "vivant", "voile", "stockage_bloque"))
                if a["reloads"] != 1 or a["delai"] is None or a["delai"] < 10000 or not a["ecrit"]:
                    pb.append(f"page jamais démarrée : {a} (attendu 1 rechargement après ≥ 10 s, horodaté)")
                if b["reloads"] != 0:
                    pb.append(f"déjà rechargée dans la minute : {b} (attendu aucun 2ᵉ rechargement)")
                if c["reloads"] != 1:
                    pb.append(f"rechargement vieux de 2 min : {c} (attendu 1 rechargement)")
                if v["reloads"] != 0:
                    pb.append(f"init démarrée : {v} (attendu aucun rechargement)")
                if vo["reloads"] != 0:
                    pb.append(f"voile « moteur arrêté » affiché : {vo} (attendu aucun rechargement)")
                if sb["reloads"] != 0 or sb["exception"]:
                    pb.append(f"stockage bloqué : {sb} (attendu aucune exception NI boucle de rechargements)")
            (d / "cat.js").write_text(_SCRIPT_CATALOGUES, encoding="utf-8")
            r = subprocess.run([node, str(d / "cat.js"), str(HERE_ / "ui" / "i18n.js")],
                               capture_output=True, text=True, timeout=40)
            l = [x for x in r.stdout.splitlines() if x.startswith("@@")]
            res = json.loads(l[0][2:]) if l else None
            if res is None:
                pb.append("i18n.js n'a pas pu être exécuté : " + (r.stderr or r.stdout)[-200:])
            else:
                n, p_ = res["normal"], res["pendu"]
                if n["fin"] != "resolu" or n["cle"] != "v" or n["ms"] > 2000:
                    pb.append(f"catalogue normal : {n} (attendu résolu vite, contenu chargé)")
                if p_["fin"] != "resolu" or not (4000 <= p_["ms"] <= 7000):
                    pb.append(f"fetch qui ne se règle jamais : {p_} (attendu I18N_PRET résolu "
                              f"après ~5 s — sinon toute l'init reste bloquée)")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if pb:
        echec("démarrage de la page (filet contre l'onglet inerte) : comportement incorrect",
              " ; ".join(pb))
    else:
        ok("démarrage de la page : surveillance inline AVANT les scripts (≥ 10 s, un rechargement "
           "par minute, jamais sans stockage ni voile), __WING_VIVANT posé au début de l'init, "
           "catalogues avec délai de 5 s" + ("" if node else " (node introuvable : lecture de "
           "source seule)") + " — cause de l'onglet inerte NON établie, ceci est un filet")
        if not node:
            note("node introuvable — surveillance de démarrage et délai des catalogues NON exécutés")
