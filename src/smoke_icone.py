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
_CLES_JOURNAL = ("journal.icone.ok", "journal.icone.ko")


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
    if not re.search(r"quitter\s*=\s*arret_propre\b", src):
        pb.append("« Quitter » de l'icône ne passe plus par arret_propre")
    if not re.search(r"if boucle_icone is not None:\s*\n\s*threading\.Thread\("
                     r"target=server\.serve_forever", src):
        pb.append("avec une boucle d'icône, serve_forever ne passe plus sur un fil")
    if not re.search(r"boucle_icone\(\)\s*\n\s*else:\s*\n\s*server\.serve_forever\(\)", src):
        pb.append("sans icône, l'ancien serve_forever sur le fil principal a disparu")
    if src and not pb:
        ok("main() : avec boucle d'icône → serveur sur un fil + boucle sur le principal ; "
           "sans icône → serve_forever comme avant ; « Quitter » = arret_propre")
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
        for cle in _CLES_UI + _CLES_JOURNAL:
            if not str(d.get(cle, "")).strip():
                manque.append(f"{lg}:{cle}")
        if "{err}" not in str(d.get("journal.icone.ko", "")):
            manque.append(f"{lg}:journal.icone.ko sans {{err}}")
    if manque:
        echec("clés de langue de l'icône manquantes", " ; ".join(manque))
    else:
        ok("les 4 libellés ui.icone.* et les 2 messages journal.icone.* existent en "
           "fr ET en")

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
