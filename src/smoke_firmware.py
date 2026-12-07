#!/usr/bin/env python3
"""
smoke_firmware.py — Wing Bridge
===============================
Contrôle de l'extraction du firmware depuis une capture (wing_firmware_extract).

Pourquoi ce contrôle. Le firmware n'est plus livré avec la distribution OSS :
chacun le reconstruit depuis SA capture. Si l'extracteur ressort des octets
faux, ou si `verify()` accepte un firmware qui ne correspond pas, l'utilisateur
enverrait un blob douteux à sa wing — et il n'a AUCUN moyen de s'en rendre
compte seul. Ce contrôle garde les trois promesses du module :

  • l'extracteur ressort EXACTEMENT les octets présents dans la capture ;
  • verify() REFUSE une taille fausse ET une empreinte fausse ;
  • une capture sans séquence d'upload lève une erreur CLAIRE (ExtractionError),
    jamais une exception nue.

⚠️ Ce contrôle ne dépend PAS du blob livré (`wing_firmware.bin`) : il travaille
sur une capture SYNTHÉTIQUE (motif connu, pas le firmware de MA — voir
fixtures/generer_capture_exemple.py). C'est exactement le découplage visé.
"""

import sys
from pathlib import Path

from smoke_core import HERE, ok, echec, note, section


def test_firmware_capture():
    """La capture intégrée du firmware (wing_firmware_capture.py, Windows).

    Trois promesses tenues SANS matériel ni USBPcap installé :
      • le module s'importe sur N'IMPORTE QUELLE plateforme (garde
        `sys.platform` — aucun appel Windows-only au niveau module) ;
      • les deux routes HTTP existent et pointent vers une méthode RÉELLE
        de Handler (un nom qui change d'un côté sans l'autre serait un
        bouton qui ne répond pas — cf. `test_boutons_honnetes`, même famille
        de piège) ;
      • la règle produit centrale — « ne désinstaller QUE ce qu'on a
        soi-même installé » — est vérifiée sur les 4 combinaisons possibles
        de _doit_garder_flag_installe(), la fonction PURE qui en décide.
    """
    section("49. Capture intégrée du firmware (USBPcap)")
    try:
        import wing_firmware_capture as fwc
    except Exception as e:
        echec("wing_firmware_capture ne s'importe pas",
              f"{type(e).__name__}: {e}")
        return
    ok("wing_firmware_capture s'importe (garde sys.platform respectée)")

    # ── Routage : les deux endpoints existent et répondent à un vrai bouton ──
    try:
        import wing_handler
    except Exception as e:
        echec("wing_handler ne s'importe pas", f"{type(e).__name__}: {e}")
        return
    routes = dict(wing_handler.Handler.ROUTES_POST)
    attendues = {
        "/api/firmware/capture": "_post_firmware_capture",
        "/api/firmware/remove_capture_component": "_post_firmware_remove_capture_component",
    }
    for chemin, methode in attendues.items():
        nom = routes.get(chemin)
        if nom is None:
            echec(f"route absente : {chemin}")
            continue
        if nom != methode:
            echec(f"route {chemin} pointe vers {nom!r}, {methode!r} attendu")
            continue
        if not callable(getattr(wing_handler.Handler, nom, None)):
            echec(f"Handler.{nom} n'existe pas — {chemin} répondrait 500")
            continue
        ok(f"{chemin} → Handler.{nom}")

    # ── La règle produit : ne désinstaller QUE ce qu'on a soi-même installé ──
    cas = [
        # (installed_by_us, uninstall_ok)              -> flag attendu
        (False, None,  False),   # jamais installé par nous : rien à garder
        (False, True,  False),   # idem, même si un uninstall_ok traîne
        (True,  True,  False),   # installé PAR NOUS, nettoyage confirmé RÉUSSI
        (True,  False, True),    # installé PAR NOUS, nettoyage confirmé ÉCHOUÉ
        (True,  None,  True),    # installé PAR NOUS, nettoyage JAMAIS confirmé
    ]
    tous_bons = True
    for installed_by_us, uninstall_ok, attendu in cas:
        obtenu = fwc._doit_garder_flag_installe(installed_by_us, uninstall_ok)
        if obtenu != attendu:
            tous_bons = False
            echec("_doit_garder_flag_installe() se trompe",
                  f"installed_by_us={installed_by_us}, uninstall_ok={uninstall_ok!r} "
                  f"→ {obtenu!r} (attendu {attendu!r})")
    if tous_bons:
        ok("_doit_garder_flag_installe() : ne garde le flag QUE si installé "
           "par nous ET nettoyage non confirmé (5/5 cas)")

    # ── Assistant à cartons : les détections et l'état de carton ─────────────
    # L'assistant (cartons 1→7) repose sur deux détections qui ACTIVENT le clic
    # « Suivant » (elles ne font plus avancer, depuis le 13/11/2026). Elles
    # doivent exister, être multiplateformes (rendre False proprement hors
    # Windows / sans matériel), et CAPTURE_STATE doit exposer la progression
    # à l'UI (cartons, pastilles, suivant_possible).
    manque = [n for n in ("gma2_onpc_lance", "wing_sur_bus", "_phase", "_attendre",
                          "_attendre_suivant", "suivant_capture", "_SondeAbsenceDurable")
              if not callable(getattr(fwc, n, None))]
    if manque:
        echec("l'assistant à cartons a perdu une brique",
              "absent(s) de wing_firmware_capture : " + ", ".join(manque))
    else:
        try:
            d1 = fwc.gma2_onpc_lance()
            d2 = fwc.wing_sur_bus()
        except Exception as e:
            echec("une détection d'étape lève au lieu de rendre un bool",
                  f"{type(e).__name__}: {e}")
        else:
            if isinstance(d1, bool) and isinstance(d2, bool):
                ok("détections d'étape OK (gma2_onpc_lance / wing_sur_bus "
                   "rendent un bool, sans matériel ni Windows)")
            else:
                echec("une détection d'étape ne rend pas un bool",
                      f"gma2_onpc_lance→{d1!r}, wing_sur_bus→{d2!r}")

    # ── Étape 2 : une absence DURABLE, pas un clignement (Asus, 12/11/2026) ──
    # Tentative 1 sur l'Asus : « Débranche ta wing » a avancé SANS aucun
    # débranchement, puis « wing revue sur le bus ». Un seul échantillon
    # « absente » suffisait — or une ré-énumération (firmware poussé par
    # grandMA2 onPC) sort la wing du bus ~1,3 s (docs/HARDWARE.md). On simule
    # wing_sur_bus() rendant T, F, T, T puis F×n : l'étape ne doit PAS avancer
    # sur le F isolé, et DOIT avancer sur la série. Timeout et annulation
    # doivent rester respectés.
    # Le seuil est ALIGNÉ sur celui de la boucle USB pour la même question
    # (wing_ui.ABSENCE_REELLE_S = 5 s) : la constante est recopiée dans
    # wing_firmware_capture (pas d'import de wing_ui au niveau module), c'est
    # donc ICI qu'on empêche les deux de dériver l'une de l'autre.
    # Réinjection : passer `consecutifs=1` dans wing_absente_durablement() (ou
    # ABSENCE_DURABLE_ECHANTILLONS = 1) fait retomber ce contrôle à ROUGE.
    import inspect as _inspect
    import wing_ui as _core
    if not callable(getattr(fwc, "wing_absente_durablement", None)) \
            or not hasattr(fwc, "ABSENCE_DURABLE_ECHANTILLONS"):
        echec("l'étape 2 n'exige plus une absence durable de la wing",
              "attendu : wing_absente_durablement() + ABSENCE_DURABLE_ECHANTILLONS")
    elif (fwc.ABSENCE_DURABLE_ECHANTILLONS - 1) * 1.0 < _core.ABSENCE_REELLE_S:
        echec("l'étape 2 exige une absence plus courte que la boucle USB (incohérence)",
              f"ABSENCE_DURABLE_ECHANTILLONS = {fwc.ABSENCE_DURABLE_ECHANTILLONS!r} "
              f"→ {fwc.ABSENCE_DURABLE_ECHANTILLONS - 1} s à 1 Hz, "
              f"< wing_ui.ABSENCE_REELLE_S = {_core.ABSENCE_REELLE_S} s")
    else:
        n = fwc.ABSENCE_DURABLE_ECHANTILLONS
        sauv_bus = fwc.wing_sur_bus
        try:
            # A — présente, UN clignement, présente ×2, puis absence franche.
            seq = [True, False, True, True] + [False] * n
            vus = []
            def faux_bus():
                v = seq[len(vus)] if len(vus) < len(seq) else False
                vus.append(v)
                return v
            fwc.wing_sur_bus = faux_bus
            fwc._ANNULER.clear()
            r_serie = fwc.wing_absente_durablement(5.0, intervalle=0.01)
            sondes = len(vus)
            # B — clignements perpétuels (T, F, T, F…) : jamais validé → timeout.
            compteur = []
            def clignote():
                compteur.append(1)
                return len(compteur) % 2 == 1
            fwc.wing_sur_bus = clignote
            r_clignote = fwc.wing_absente_durablement(0.3, intervalle=0.01)
            # C — annulation demandée : False tout de suite, wing absente ou pas.
            fwc.wing_sur_bus = lambda: False
            fwc._ANNULER.set()
            r_annule = fwc.wing_absente_durablement(5.0, intervalle=0.01)
        finally:
            fwc.wing_sur_bus = sauv_bus
            fwc._ANNULER.clear()
        attendu = len(seq)
        if r_serie is not True or sondes != attendu:
            echec("l'étape 2 valide le débranchement sur un échantillon « absente » isolé",
                  f"wing_sur_bus() sondée {sondes}× (attendu {attendu} : T, F, T, T "
                  f"puis F×{n}), rendu {r_serie!r}")
        elif r_clignote is not False:
            echec("l'étape 2 valide le débranchement sur des clignements perpétuels",
                  f"rendu {r_clignote!r} au lieu de False (timeout)")
        elif r_annule is not False:
            echec("wing_absente_durablement() ignore l'annulation (_ANNULER)",
                  f"rendu {r_annule!r}")
        else:
            ok(f"étape 2 : un échantillon « absente » isolé n'avance pas, {n} d'affilée "
               f"(≈{n - 1} s à 1 Hz, ≥ ABSENCE_REELLE_S = {_core.ABSENCE_REELLE_S} s) "
               "oui ; clignements → timeout ; annulation respectée")
        # Garde STATIQUE : les deux « débranche ta wing » de capturer_firmware
        # (cartons 1 et 5) passent par la sonde à état _SondeAbsenceDurable —
        # un retour à `_attendre(lambda: not wing_sur_bus(), …)` nu (un seul
        # échantillon) serait le bug de l'Asus réintroduit. La sonde est aussi
        # ce sur quoi repose wing_absente_durablement() : une seule règle.
        try:
            src_cap = _inspect.getsource(fwc.capturer_firmware)
            bloc1 = src_cap.split("Carton 1/7", 1)[1].split("Carton 2/7", 1)[0]
            bloc5 = src_cap.split("Carton 5/7", 1)[1].split("Carton 6/7", 1)[0]
        except (IndexError, OSError, TypeError):
            src_cap, bloc1, bloc5 = "", "", ""
        if "_attendre(lambda: not wing_sur_bus()" in src_cap:
            echec("capturer_firmware juge encore un débranchement sur UN échantillon",
                  "`_attendre(lambda: not wing_sur_bus(), …)` nu — bug de l'Asus")
        elif "_SondeAbsenceDurable()" not in bloc1 or "_SondeAbsenceDurable()" not in bloc5:
            echec("un « débranche ta wing » (carton 1 ou 5) ne passe pas par _SondeAbsenceDurable",
                  f"carton 1 : {'_SondeAbsenceDurable()' in bloc1}, carton 5 : "
                  f"{'_SondeAbsenceDurable()' in bloc5}")
        elif "_SondeAbsenceDurable()" not in _inspect.getsource(fwc.wing_absente_durablement):
            echec("wing_absente_durablement() ne repose plus sur _SondeAbsenceDurable",
                  "deux implémentations de la règle « absence durable » dériveraient")
        else:
            ok("cartons 1 et 5 + wing_absente_durablement() : une seule sonde "
               "d'absence durable (_SondeAbsenceDurable), jamais _attendre() nu")
    # ── Garde d'architecture : Windows x64 seulement, PAS Windows ARM ───────
    # USBPcap (pilote-filtre noyau) et grandMA2 onPC n'existent qu'en x64.
    # capture_supportee() sert à l'UI pour MASQUER la carte — un faux positif
    # ici = un bouton qui ne peut pas marcher (même famille que
    # `test_boutons_honnetes`).
    if not callable(getattr(fwc, "capture_supportee", None)):
        echec("wing_firmware_capture.capture_supportee absente",
              "la garde Windows-x64 / anti-ARM a disparu")
    else:
        import os as _os
        attendu = sys.platform.startswith("win") and not fwc._windows_arm()
        if fwc.capture_supportee() is not attendu:
            echec("capture_supportee() se trompe de plateforme",
                  f"→ {fwc.capture_supportee()!r} (attendu {attendu!r})")
        else:
            # Réinjection : un hôte « ARM » doit fermer la capture, quelle que
            # soit la plateforme de test (on force la variable d'env que
            # Windows pose sous émulation).
            _sauv = _os.environ.get("PROCESSOR_ARCHITEW6432")
            _os.environ["PROCESSOR_ARCHITEW6432"] = "ARM64"
            try:
                arm_vu = fwc._windows_arm()
                res = fwc.capturer_firmware()
                if sys.platform.startswith("win"):
                    if not arm_vu:
                        echec("_windows_arm() rate PROCESSOR_ARCHITEW6432=ARM64")
                    elif res.get("ok") is not False:
                        echec("capturer_firmware() ne refuse pas sur hôte ARM",
                              repr(res))
                    else:
                        ok("garde d'architecture : ARM réinjecté → capture "
                           "masquée et refusée (Windows x64 seulement)")
                else:
                    # Hors Windows _windows_arm() reste False (garde sys.platform)
                    # et capturer_firmware() refuse déjà « hors Windows ».
                    if arm_vu or res.get("ok") is not False:
                        echec("garde d'architecture incohérente hors Windows",
                              f"_windows_arm()={arm_vu!r}, capturer→{res!r}")
                    else:
                        ok("garde d'architecture : capture indisponible hors "
                           "Windows x64 (anti-ARM vérifié)")
            finally:
                if _sauv is None:
                    _os.environ.pop("PROCESSOR_ARCHITEW6432", None)
                else:
                    _os.environ["PROCESSOR_ARCHITEW6432"] = _sauv

    cle_phase = {"phase", "phase_total", "phase_titre", "chemin"}
    if cle_phase <= set(fwc.CAPTURE_STATE):
        ok("CAPTURE_STATE expose la progression de l'assistant "
           "(phase / phase_total / phase_titre / chemin)")
    else:
        echec("CAPTURE_STATE ne porte pas la progression de l'assistant",
              "manque : " + ", ".join(sorted(cle_phase - set(fwc.CAPTURE_STATE))))

    # ── Délai minimum de LISIBILITÉ d'un carton ─────────────────────────────
    # Les transitions AUTOMATIQUES (carton 7 → « Wing connectée », titres de
    # fin) ne doivent pas « clignoter » : chaque carton reste affiché AU MOINS
    # _PHASE_MIN_S. L'ancienne surcharge de 10 s sur « Débranche ta wing »
    # (_PHASE_TENIR) n'a plus d'objet : ce geste est un carton à clic.
    # Réinjection : ramener _phase() à une simple assignation (retirer
    # l'attente) fait retomber ce contrôle à ROUGE.
    import time as _t
    if not hasattr(fwc, "_PHASE_MIN_S") or not hasattr(fwc, "_phase_horodate") \
            or not hasattr(fwc, "_phase_min"):
        echec("_phase() n'a plus de garde-temps (le carton peut « clignoter »)",
              "attendu : _PHASE_MIN_S + _phase_horodate + _phase_min")
    else:
        fwc._reset_state()
        t0 = _t.monotonic()
        fwc._phase(1, "première")          # jamais retardée (horodate à 0)
        premiere = _t.monotonic() - t0
        t1 = _t.monotonic()
        fwc._phase(2, "deuxième")          # doit tenir la 1re ~_PHASE_MIN_S
        seconde = _t.monotonic() - t1
        # 3e appel : on impose 10 s de tenue au 2e carton puis on ANNULE pour
        # ne pas bloquer le smoke 10 s : _phase() coupe son attente sur _ANNULER.
        fwc._phase_min[0] = 10.0
        fwc._ANNULER.set()
        t2 = _t.monotonic()
        fwc._phase(3, "troisième")
        troisieme = _t.monotonic() - t2
        fwc._reset_state()
        marge = fwc._PHASE_MIN_S - 0.4
        if premiere > 0.5:
            echec("_phase() retarde le PREMIER carton", f"{premiere:.2f} s")
        elif seconde < marge:
            echec("_phase() ne tient pas le carton précédent assez longtemps",
                  f"{seconde:.2f} s < {marge:.2f} s (la consigne clignote)")
        elif troisieme > 2.0:
            echec("_phase() n'interrompt pas son attente sur une annulation",
                  f"{troisieme:.2f} s alors que _ANNULER est posé")
        else:
            ok(f"_phase() tient chaque carton ≥ {fwc._PHASE_MIN_S} s, "
               "coupe net sur annulation")

    # ── Annuler la démarche « à tout moment » ──────────────────────────────
    # Le bouton pose _ANNULER ; la capture s'arrête proprement (et retire
    # USBPcap si besoin). Route + fonction publique doivent exister.
    routes2 = dict(wing_handler.Handler.ROUTES_POST)
    if routes2.get("/api/firmware/capture/cancel") != "_post_firmware_capture_cancel":
        echec("route d'annulation absente",
              f"table : {routes2.get('/api/firmware/capture/cancel')!r}")
    elif not callable(getattr(wing_handler.Handler, "_post_firmware_capture_cancel", None)):
        echec("Handler._post_firmware_capture_cancel n'existe pas")
    elif not callable(getattr(fwc, "annuler_capture", None)):
        echec("wing_firmware_capture.annuler_capture absente")
    else:
        fwc._reset_state()
        r_inactif = fwc.annuler_capture()          # rien en cours
        fwc.CAPTURE_STATE["actif"] = True
        r_actif = fwc.annuler_capture()            # simulate capture en cours
        pose = fwc._ANNULER.is_set()
        fwc._reset_state()
        if not r_inactif.get("ok"):
            echec("annuler_capture() sans capture en cours devrait être un no-op OK",
                  repr(r_inactif))
        elif not (r_actif.get("ok") and r_actif.get("annulation") and pose):
            echec("annuler_capture() ne pose pas le drapeau d'arrêt", repr(r_actif))
        else:
            ok("annuler la démarche : route + drapeau _ANNULER, no-op si rien "
               "en cours, arrêt propre demandé sinon")

    _controle_messages_capture(fwc)
    _controle_usbpcap_ambigu(fwc)
    _controle_fin_wing_reprise(fwc)
    _controle_assistant_cartons(fwc, wing_handler)
    _controle_chantier_f(fwc)
    _controle_mise_en_route()


def _controle_assistant_cartons(fwc, wing_handler):
    """L'assistant est SEMI-AUTOMATIQUE : 7 cartons validés par un clic.

    Décision de l'auteur (13/11/2026) : les deux échecs connus (Dell, Asus
    12/11) viennent d'un assistant qui AVANÇAIT TOUT SEUL sur une détection
    fausse ou trop tôt. Quatre promesses, chacune vue ROUGE par réinjection
    (sorties dans le rapport du chantier E, docs/WINDOWS.md) :
      (1) `_attendre_suivant()` ne rend la main QUE sur un clic vu alors que
          la détection est verte : un clic au rouge est ignoré (et journalisé),
          l'annulation coupe net, `abandon()` aussi, et le filet de temps
          finit par rendre False sans jamais valider ;
      (2) dans `capturer_firmware`, chaque partie AUTOMATIQUE (élévation /
          installation, extraction, retrait d'USBPcap) est précédée de
          l'attente du clic du carton qui la déclenche (1 → 2, 2 → 3, 5 → 6) ;
          et la fenêtre passée au script élevé couvre les filets Python (sinon
          le script retire USBPcap seul, 360 s après la fin de sa capture) ;
      (3) la route POST /api/firmware/capture/suivant existe, refuse (409) sans
          capture active ou hors attente, et pose l'événement sinon ;
      (4) côté interface, « Suivant » n'est actif que sur suivant_possible
          (fwSuivantActif, exécutée dans node) et l'état des cartons suit
          `phase` / `interrompu_au` (fwEtatCarton).
    """
    import inspect
    import json
    import re as _re
    import subprocess
    import time as _t

    # ── (1) _attendre_suivant : clic au rouge ignoré, clic au vert rend la main
    journal = []
    sauv_log = fwc._log
    fwc._log = lambda cle, **p: journal.append((cle, p))
    try:
        fwc._reset_state()
        fwc.CAPTURE_STATE["actif"] = True
        appels = []

        def detection():
            # 1er tour : ROUGE + un clic posé → doit être IGNORÉ.
            # 2e tour : rouge, pas de clic.  3e tour : VERT + clic → rend la main.
            n = len(appels) + 1
            appels.append(n)
            if n == 1:
                fwc._SUIVANT.set()
                return [fwc._pastille("x", "rouge", "firmware.pastille.ma2_ko")]
            if n == 2:
                return [fwc._pastille("x", "rouge", "firmware.pastille.ma2_ko")]
            fwc._SUIVANT.set()
            return [fwc._pastille("x", "vert", "firmware.pastille.ma2_ok")]

        r_clic = fwc._attendre_suivant(1, detection, timeout_s=5.0, intervalle=0.01)
        nb_appels = len(appels)
        cles = [c for c, _ in journal]
        attente_apres = fwc.CAPTURE_STATE["attente_utilisateur"]
        possible_apres = fwc.CAPTURE_STATE["suivant_possible"]
        # Filet : détection verte mais PERSONNE ne clique → False, jamais True.
        journal.clear()
        r_filet = fwc._attendre_suivant(
            2, lambda: [fwc._pastille("x", "vert", "firmware.pastille.ma2_ok")],
            timeout_s=0.05, intervalle=0.01)
        cles_filet = [c for c, _ in journal]
        # Annulation : False tout de suite, même détection verte + clic posé.
        fwc._ANNULER.set()
        fwc._SUIVANT.set()
        t0 = _t.monotonic()
        r_annule = fwc._attendre_suivant(
            3, lambda: [fwc._pastille("x", "vert", "firmware.pastille.ma2_ok")],
            timeout_s=5.0, intervalle=0.01)
        d_annule = _t.monotonic() - t0
        fwc._ANNULER.clear()
        # Abandon : la condition extérieure rend le carton caduc → False.
        journal.clear()
        r_abandon = fwc._attendre_suivant(
            4, lambda: [fwc._pastille("x", "vert", "firmware.pastille.ma2_ok")],
            timeout_s=5.0, intervalle=0.01, abandon=lambda: True)
        cles_abandon = [c for c, _ in journal]
    finally:
        fwc._log = sauv_log
        fwc._reset_state()
    if r_clic is not True or nb_appels != 3:
        echec("(1) _attendre_suivant : le clic au ROUGE a été accepté (ou le vert refusé)",
              f"rendu {r_clic!r} après {nb_appels} détection(s) — attendu True après 3 "
              "(rouge+clic ignoré, rouge, vert+clic pris)")
    elif "journal.fw.capture_suivant_ignore" not in cles \
            or "journal.fw.capture_suivant_clic" not in cles:
        echec("(1) _attendre_suivant : clic ignoré / clic pris non journalisés", repr(cles))
    elif attente_apres or possible_apres:
        echec("(1) _attendre_suivant laisse attente_utilisateur / suivant_possible à vrai en sortant",
              f"attente={attente_apres!r}, possible={possible_apres!r}")
    elif r_filet is not False or "journal.fw.capture_suivant_expire" not in cles_filet:
        echec("(1) _attendre_suivant : le filet de temps ne rend pas False (ou sans journal)",
              f"rendu {r_filet!r}, journal {cles_filet!r}")
    elif r_annule is not False or d_annule > 1.0:
        echec("(1) _attendre_suivant ignore l'annulation",
              f"rendu {r_annule!r} en {d_annule:.2f} s")
    elif r_abandon is not False or "journal.fw.capture_carton_abandon" not in cles_abandon:
        echec("(1) _attendre_suivant : `abandon()` n'interrompt pas l'attente",
              f"rendu {r_abandon!r}, journal {cles_abandon!r}")
    else:
        ok("(1) _attendre_suivant : clic au rouge ignoré + journalisé, clic au vert "
           "rend la main, filet → False, annulation et abandon coupent net")

    # ── (2) audit de source : chaque partie automatique attend SON clic ─────
    src = inspect.getsource(fwc.capturer_firmware)

    def _bloc(n):
        try:
            return src.split(f"Carton {n}/7", 1)[1].split(f"Carton {n + 1}/7", 1)[0]
        except IndexError:
            return ""
    blocs = {n: _bloc(n) for n in range(1, 7)}
    attendu = {
        # carton : (clic attendu dans ce carton, partie automatique du suivant)
        1: ("_attendre_suivant(1,", "_lancer_eleve("),
        2: ("_attendre_suivant(2,", "extract_from_pcapng("),
        5: ("_attendre_suivant(5,", "_feu_vert_nettoyage()"),
    }
    defauts = []
    for n, (clic, auto) in attendu.items():
        b_clic, b_auto = blocs[n], blocs[n + 1]
        if not b_clic or not b_auto:
            defauts.append(f"marqueur « Carton {n}/7 » ou « Carton {n + 1}/7 » introuvable")
            continue
        if clic not in b_clic:
            defauts.append(f"carton {n} : aucun `{clic}` avant la partie automatique "
                           f"du carton {n + 1} ({auto})")
        if auto not in b_auto:
            defauts.append(f"carton {n + 1} : `{auto}` attendu dans ce bloc")
    for n in (3, 4, 6):
        if f"_attendre_suivant({n}," not in blocs[n]:
            defauts.append(f"carton {n} : pas d'attente du clic « Suivant »")
    # Le script élevé ne doit jamais retirer USBPcap de lui-même pendant qu'on
    # attend un clic : sa fenêtre couvre 4 cartons × TIMEOUT_CLIC_S.
    f_fen = getattr(fwc, "_fenetre_script_s", None)
    if not callable(f_fen):
        defauts.append("_fenetre_script_s absente (TimeoutS du script élevé non dimensionné)")
    elif f_fen(150.0) < 4 * fwc.TIMEOUT_CLIC_S + 150.0 + fwc.GRACE_APRES_WING_S:
        defauts.append(f"_fenetre_script_s(150) = {f_fen(150.0)} s < 4 × TIMEOUT_CLIC_S "
                       f"+ 150 + grâce : le script retirerait USBPcap avant les filets Python")
    elif '"TimeoutS": str(_fenetre_script_s(timeout_s))' not in src:
        defauts.append("le script élevé ne reçoit pas _fenetre_script_s(timeout_s) en TimeoutS")
    if fwc.TIMEOUT_CLIC_S < 600.0:
        defauts.append(f"TIMEOUT_CLIC_S = {fwc.TIMEOUT_CLIC_S} s : un filet, pas un moteur — "
                       "au moins 10 min")
    if defauts:
        echec("(2) une partie automatique de capturer_firmware part sans le clic « Suivant »",
              " ; ".join(defauts))
    else:
        ok("(2) capturer_firmware : élévation, extraction et retrait d'USBPcap sont "
           "chacun précédés de l'attente du clic du carton qui les déclenche ; "
           f"fenêtre du script ≥ 4 × {int(fwc.TIMEOUT_CLIC_S)} s")

    # ── (3) la route « Suivant » : 409 sans capture / hors attente, événement sinon
    routes = dict(wing_handler.Handler.ROUTES_POST)
    nom = routes.get("/api/firmware/capture/suivant")
    if nom != "_post_firmware_capture_suivant" \
            or not callable(getattr(wing_handler.Handler, nom or "", None)):
        echec("(3) route /api/firmware/capture/suivant absente ou sans méthode",
              f"table : {nom!r}")
    else:
        def _poster_suivant():
            h = wing_handler.Handler.__new__(wing_handler.Handler)
            rendu = {}
            h._json = lambda d, code=200: rendu.update(d, _code=code)
            h._post_firmware_capture_suivant({})
            return rendu
        fwc._reset_state()
        # Aucune capture active — avec un `attente_utilisateur` résiduel à
        # vrai, pour que ce cas ne soit pas confondu avec « hors attente » :
        # réinjection (retirer le test `actif` de suivant_capture) → 200 → ROUGE.
        fwc.CAPTURE_STATE["attente_utilisateur"] = True
        r_inactif = _poster_suivant()                       # aucune capture
        fwc.CAPTURE_STATE["actif"] = True
        fwc.CAPTURE_STATE["attente_utilisateur"] = False
        r_auto = _poster_suivant()                          # partie automatique
        pose_auto = fwc._SUIVANT.is_set()
        fwc.CAPTURE_STATE["attente_utilisateur"] = True
        fwc.CAPTURE_STATE["suivant_possible"] = True
        r_attente = _poster_suivant()                       # en attente du clic
        pose_attente = fwc._SUIVANT.is_set()
        fwc._reset_state()
        if r_inactif.get("_code") != 409 or r_inactif.get("ok") is not False:
            echec("(3) /api/firmware/capture/suivant sans capture active ne répond pas 409",
                  repr(r_inactif))
        elif r_auto.get("_code") != 409 or pose_auto:
            echec("(3) /api/firmware/capture/suivant pendant une partie automatique "
                  "ne répond pas 409 (ou pose l'événement)", f"{r_auto!r}, posé={pose_auto}")
        elif r_attente.get("_code") != 200 or not r_attente.get("ok") or not pose_attente:
            echec("(3) /api/firmware/capture/suivant en attente ne pose pas l'événement",
                  f"{r_attente!r}, posé={pose_attente}")
        else:
            ok("(3) /api/firmware/capture/suivant : 409 sans capture, 409 hors attente, "
               "200 + événement _SUIVANT posé en attente")

    # ── (4) l'interface n'active « Suivant » que sur suivant_possible ───────
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    m_actif = _re.search(r"^function fwSuivantActif\(cap\) \{.*?^\}", js, _re.S | _re.M)
    m_etat = _re.search(r"^function fwEtatCarton\(i, cap\) \{.*?^\}", js, _re.S | _re.M)
    m_spin = _re.search(r"^function fwSpinnerCarton\(i, cap\) \{.*?^\}", js, _re.S | _re.M)
    m_vert = _re.search(r"^function fwCartonVertAttente\(cap\) \{.*?^\}", js, _re.S | _re.M)
    m_aff = _re.search(r"^function fwEtatCartonAffiche\(i, cap\) \{.*?^\}", js, _re.S | _re.M)
    m_neutre = _re.search(r"^function fwConsigneNeutre\(i, cap\) \{.*?^\}", js, _re.S | _re.M)
    if not m_actif or not m_etat or not m_spin or not m_vert or not m_aff or not m_neutre:
        echec("(4) fwSuivantActif / fwEtatCarton / fwSpinnerCarton / fwCartonVertAttente / "
              "fwEtatCartonAffiche / fwConsigneNeutre introuvables dans ui/parametres.js")
        return
    if "btn.disabled = !fwSuivantActif(cap)" not in js:
        echec("(4) le bouton « Suivant » n'est pas piloté par fwSuivantActif",
              "attendu : `btn.disabled = !fwSuivantActif(cap)` dans _fwCaptureCartons")
        return
    node = None
    for cand in ("node", "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        try:
            subprocess.run([cand, "--version"], capture_output=True, timeout=5)
            node = cand
            break
        except Exception:
            continue
    if not node:
        note("(4) node introuvable — fwSuivantActif non exécutée (audit statique seul)")
        return
    etats = {
        "vert":        {"actif": True,  "attente_utilisateur": True,  "suivant_possible": True},
        "rouge":       {"actif": True,  "attente_utilisateur": True,  "suivant_possible": False},
        "automatique": {"actif": True,  "attente_utilisateur": False, "suivant_possible": True},
        "fini":        {"actif": False, "attente_utilisateur": True,  "suivant_possible": True},
    }
    script = (m_actif.group(0) + "\n" + m_etat.group(0) + "\n" + m_spin.group(0) + "\n"
              + m_vert.group(0) + "\n" + m_aff.group(0) + "\n" + m_neutre.group(0) + "\nconst E = " + json.dumps(etats)
              + ";\nconst R = {}; for (const k in E) R[k] = fwSuivantActif(E[k]);"
              "\nR.nul = fwSuivantActif(null);"
              # Icône d'attente : carton 6 en cours (partie automatique / attente de clic /
              # échec, actif=false), puis un autre carton, un carton à venir, puis null.
              "\nR.spin = {auto: fwSpinnerCarton(6, {actif: true, phase: 6, attente_utilisateur: false}),"
              " clic: fwSpinnerCarton(6, {actif: true, phase: 6, attente_utilisateur: true}),"
              " echec: fwSpinnerCarton(6, {actif: false, phase: 6, ok: false, attente_utilisateur: false}),"
              " autre: fwSpinnerCarton(5, {actif: true, phase: 6, attente_utilisateur: false}),"
              " a_venir: fwSpinnerCarton(7, {actif: true, phase: 6, attente_utilisateur: false}),"
              " nul: fwSpinnerCarton(6, null)};"
              "\nR.cartons = [1,2,3,4,5,6,7].map(i => fwEtatCarton(i, {phase: 6, interrompu_au: 3}));"
              # 03/12/2026 : carton VERT qui attend le clic (carton 3, phase 3) -> libellé
              # « fait » (pas « en cours ») et consigne neutre ; carton non vert ou partie
              # automatique -> « en cours » et consigne du serveur ; carton suivant -> à venir.
              "\nconst VERT = {actif: true, phase: 3, attente_utilisateur: true, suivant_possible: true};"
              "\nconst ROUGE = {actif: true, phase: 3, attente_utilisateur: true, suivant_possible: false};"
              "\nconst AUTO = {actif: true, phase: 3, attente_utilisateur: false, suivant_possible: false};"
              "\nR.vert_attente = {aff: fwEtatCartonAffiche(3, VERT), neutre: fwConsigneNeutre(3, VERT),"
              " suivant: fwEtatCartonAffiche(4, VERT), neutre_suivant: fwConsigneNeutre(4, VERT),"
              " precedent: fwEtatCartonAffiche(2, VERT), brut: fwEtatCarton(3, VERT)};"
              "\nR.pas_vert = {rouge: [fwEtatCartonAffiche(3, ROUGE), fwConsigneNeutre(3, ROUGE)],"
              " auto: [fwEtatCartonAffiche(3, AUTO), fwConsigneNeutre(3, AUTO)]};"
              # Capture terminée avec succès : phase 7, actif=false, ok=true -> tout « fait ».
              "\nconst FINI = {actif: false, ok: true, phase: 7, phase_total: 7, attente_utilisateur: false, suivant_possible: false};"
              "\nR.fini_ok = [1,2,3,4,5,6,7].map(i => fwEtatCartonAffiche(i, FINI));"
              "\nR.fini_echec = [1,2,3,4,5,6,7].map(i => fwEtatCarton(i, {actif: false, ok: false, phase: 3}));"
              "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        echec("(4) fwSuivantActif a planté dans node", r.stderr[:300])
        return
    res = json.loads(r.stdout)
    attendu_cartons = ["fait", "fait", "fait", "saute", "saute", "en_cours", "a_venir"]
    if res.get("vert") is not True:
        echec("(4) « Suivant » reste inactif alors que le serveur dit suivant_possible", repr(res))
    elif any(res.get(k) for k in ("rouge", "automatique", "fini", "nul")):
        echec("(4) « Suivant » s'active sans suivant_possible (détection rouge, partie "
              "automatique, capture finie ou état nul)", repr(res))
    elif res.get("cartons") != attendu_cartons:
        echec("(4) fwEtatCarton se trompe (phase 6, interrompu au 3)",
              f"{res.get('cartons')!r} ≠ {attendu_cartons!r}")
    elif res.get("vert_attente") != {"aff": "fait", "neutre": True, "suivant": "a_venir",
                                     "neutre_suivant": False, "precedent": "fait", "brut": "en_cours"}:
        echec("(4) carton VERT en attente du clic : libellé « fait » (pas « en cours ») et "
              "consigne neutre attendus ; le carton suivant reste « à venir » jusqu'au clic",
              repr(res.get("vert_attente")))
    elif res.get("pas_vert") != {"rouge": ["en_cours", False], "auto": ["en_cours", False]}:
        echec("(4) carton NON vert (détection rouge, partie automatique) : doit rester « en cours » "
              "avec la consigne du serveur", repr(res.get("pas_vert")))
    elif res.get("fini_ok") != ["fait"] * 7:
        echec("(4) capture terminée avec SUCCÈS : les 7 cartons doivent être « fait » (le carton 7 "
              "restait « en cours »)", repr(res.get("fini_ok")))
    elif res.get("fini_echec") != ["fait", "fait", "en_cours", "a_venir", "a_venir", "a_venir", "a_venir"]:
        echec("(4) capture terminée en ÉCHEC : le carton où elle a échoué doit rester repérable",
              repr(res.get("fini_echec")))
    elif res.get("spin") != {"auto": True, "clic": False, "echec": False, "autre": False,
                             "a_venir": False, "nul": False}:
        echec("(4) icône d'attente : visible seulement sur le carton EN COURS pendant une partie "
              "AUTOMATIQUE (pas en attente de clic, ni après échec, ni sur un autre carton)",
              repr(res.get("spin")))
    else:
        ok("(4) carton vert en attente du clic : « fait » + consigne neutre ; capture réussie : "
           "7 cartons « fait » (node)")
        ok("(4) interface : « Suivant » actif sur suivant_possible seulement (4 états + nul, "
           "exécutés dans node) ; cartons fait / sauté / en cours / à venir cohérents ; "
           "icône d'attente sur la seule partie automatique du carton en cours")
    if "fwEtatCartonAffiche(i, cap)" not in js or "fwConsigneNeutre(i, cap)" not in js \
            or "ui.param.fw.carton.consigne_prete" not in js:
        echec("(4) _fwCaptureCartons n'emploie plus fwEtatCartonAffiche / fwConsigneNeutre "
              "(libellé « fait » et consigne neutre du carton vert)")
    # Audit de source de l'icône d'attente : posée à côté du texte d'état du carton,
    # sobre (aucune couleur vive en dur), sans animation si « moins de mouvement ».
    html_s = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    m_css = _re.search(r"\.fwSpinner \{[^}]*\}", html_s)
    pb_s = []
    if not m_css or "animation: fwTourne" not in m_css.group(0):
        pb_s.append("règle CSS .fwSpinner (animation fwTourne) absente")
    elif _re.search(r"#[0-9a-fA-F]{3,8}\b|rgb", m_css.group(0)):
        pb_s.append("la roue d'attente porte une couleur en dur : seulement les variables du thème")
    if not _re.search(r"@media \(prefers-reduced-motion: reduce\) \{ \.fwSpinner \{ animation: none; \} \}", html_s):
        pb_s.append("pas de @media (prefers-reduced-motion: reduce) qui coupe l'animation")
    if "@keyframes fwTourne" not in html_s:
        pb_s.append("@keyframes fwTourne absent")
    if "if (fwSpinnerCarton(i, cap))" not in js or 'roue.className = "fwSpinner"' not in js:
        pb_s.append("_fwCaptureCartons ne pose plus la roue d'attente (fwSpinnerCarton)")
    if pb_s:
        echec("(4) icône d'attente : " + " ; ".join(pb_s))
    else:
        ok("(4) icône d'attente : CSS sobre (variables du thème), coupée sous prefers-reduced-motion, "
           "posée par _fwCaptureCartons")


def _controle_chantier_f(fwc):
    """Chantier F (16/11/2026) : retours du test réel de l'assistant sur l'Asus.

    Cinq promesses, chacune vue ROUGE par réinjection (rapport du chantier F) :
      (a) `button.btn:disabled` existe (grisé, curseur interdit) — « Suivant »
          bloqué restait jaune plein ;
      (b) le panneau se FERME dès que actif=false sans échec à montrer
          (succès, annulation) ; modal seulement pendant la capture ; le bouton
          « Capturer » disparaît pendant ;
      (c) un seul bloc « Repli manuel », dernier de la carte, avec les deux imports ;
      (d) une annulation voulue a sa clé de journal, distincte de l'échec ;
      (e) « firmware manquant » renvoie vers « Capturer » si s.capture non null,
          vers l'import sinon — et toutes les clés existent en fr ET en en.
    """
    import json
    import re as _re
    import subprocess
    html = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    jsb = (HERE / "ui" / "bridge.js").read_text(encoding="utf-8")
    fr = json.loads((HERE / "locales" / "fr.json").read_text(encoding="utf-8"))
    en = json.loads((HERE / "locales" / "en.json").read_text(encoding="utf-8"))

    # (a) règle CSS
    m = _re.search(r"button\.btn:disabled[^{]*\{[^}]*\}", html)
    if not m or "not-allowed" not in m.group(0) or "opacity" not in m.group(0):
        echec("(5a) pas de règle `button.btn:disabled` (grisé + not-allowed) dans wing_ui.html")
    else:
        ok("(5a) règle `button.btn:disabled` présente (opacité réduite, curseur interdit)")

    # (d) clé de journal d'annulation
    h = (HERE / "wing_handler.py").read_text(encoding="utf-8")
    cle = "journal.fw.capture_annulee_utilisateur"
    i_ann = h.find('elif res.get("annule")')
    i_ko = h.find('core.log("journal.fw.capture_ko"')
    if not (0 < i_ann < i_ko) or cle not in h[i_ann:i_ko]:
        echec("(5d) une annulation voulue n'a pas sa propre clé de journal (avant le « capture_ko »)")
    elif cle not in fr or cle not in en or fr[cle] == fr.get("journal.fw.capture_ko") \
            or "échou" in fr[cle] or "failed" in en[cle]:
        echec("(5d) clé de journal d'annulation absente en fr/en ou qui parle d'échec")
    else:
        ok("(5d) annulation voulue : clé de journal distincte et neutre (fr + en)")

    # (b)(c)(e) en node
    node = None
    for cand in ("node", "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        try:
            subprocess.run([cand, "--version"], capture_output=True, timeout=5)
            node = cand
            break
        except Exception:
            continue
    m_aff = _re.search(r"^function fwAffichageCapture\(cap, configure\) \{.*?^\}", js, _re.S | _re.M)
    m_cles = _re.search(r"^function clesFirmwareManquant\(s\) \{.*?^\}", jsb, _re.S | _re.M)
    if not m_aff or not m_cles:
        echec("(5) fwAffichageCapture / clesFirmwareManquant introuvables")
        return
    if not node:
        note("(5) node introuvable — décisions d'affichage non exécutées")
        return
    script = (m_aff.group(0) + "\n" + m_cles.group(0) + """
const cas = {
  actif:   {actif: true,  phase: 3, ok: null},
  succes:  {actif: false, phase: 7, ok: true},
  annule:  {actif: false, phase: 2, ok: false, annule: true},
  echec:   {actif: false, phase: 4, ok: false, annule: false},
  neuf:    {actif: false, phase: 0, ok: null},
};
const R = {};
for (const k in cas) R[k] = fwAffichageCapture(cas[k]);
R.nul = fwAffichageCapture(null);
R.cfg_ok = fwAffichageCapture(cas.neuf, true);
R.cfg_ko = fwAffichageCapture(cas.neuf, false);
R.cfg_sans = fwAffichageCapture(cas.neuf);
R.cfg_nul = fwAffichageCapture(null, true);
const fw = {configure: false};
R.cles = {
  win_sans: clesFirmwareManquant({firmware: fw, wing: false, capture: {}}),
  win_ram:  clesFirmwareManquant({firmware: fw, wing: true,  capture: {}}),
  mac_sans: clesFirmwareManquant({firmware: fw, wing: false, capture: null}),
  mac_ram:  clesFirmwareManquant({firmware: fw, wing: true,  capture: null}),
};
process.stdout.write(JSON.stringify(R));""")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        echec("(5) décisions d'affichage : plantage node", r.stderr[:300])
        return
    R = json.loads(r.stdout)
    if not (R["actif"]["modal"] and R["actif"]["progress"]) or R["actif"]["capturer"]:
        echec("(5b) pendant la capture : modal absent, ou bouton « Capturer » encore visible", repr(R["actif"]))
    elif R["succes"]["progress"] or R["annule"]["progress"] or R["annule"]["modal"] or R["neuf"]["progress"]:
        echec("(5b) le panneau reste ouvert alors que actif=false sans échec à montrer", repr(R))
    elif not R["echec"]["progress"] or R["echec"]["modal"]:
        echec("(5b) après un échec : cartons (pastille rouge + Réessayer) attendus, non modaux", repr(R["echec"]))
    else:
        ok("(5b) panneau modal pendant la capture seulement ; fermé après succès/annulation, "
           "gardé (non modal) après échec ; « Capturer » masqué pendant (node)")
    # (c) repli manuel : UN bloc repliable, DERNIER de la carte Firmware, qui
    # contient le bouton de capture et les deux imports ; le bouton de capture
    # n'est visible que si la capture intégrée existe (s.capture non null).
    carte = html[html.index('id="firmwareCard"'):min(html.index(m) for m in (
        "<!-- ═══ Raccourci Bureau", "<!-- ═══ Zone de désinstallation")
        if m in html)]
    m_rep = _re.search(r'<details class="help" id="hFirmware"[^>]*>.*?</details>', carte, _re.S)
    defauts_c = []
    if not m_rep:
        defauts_c.append("le bloc <details id=\"hFirmware\"> (repli manuel) est introuvable")
    else:
        rep_ = m_rep.group(0)
        apres = carte[m_rep.end():]
        if _re.sub(r"\s", "", _re.sub(r"<!--.*?-->", "", apres, flags=_re.S)) != "</div>":
            defauts_c.append("le repli manuel n'est pas le DERNIER élément de la carte Firmware")
        if " open" in m_rep.group(0).split(">")[0]:
            defauts_c.append("le repli manuel doit être fermé par défaut")
        for besoin in ('onclick="fwImportCapture()"',):
            if besoin not in rep_:
                defauts_c.append(f"{besoin} n'est plus dans le repli manuel")
        if 'id="fwCaptureBtn"' in rep_:
            defauts_c.append("le bouton de capture est entré dans le repli : il doit rester dans #fwCaptureBloc")
        if carte.count('onclick="fwImportCapture()"') != 1:
            defauts_c.append("le bouton d'import .pcapng existe en double dans la carte")
        if 'fwImportBin()' in carte:
            defauts_c.append("le bouton « Importer un firmware (.bin) » est revenu dans la carte : "
                             "l'import .bin passe par la Mise en route")
        m_bloc = _re.search(r'<div id="fwCaptureBloc".*?<div id="fwCaptureConfirm"', carte, _re.S)
        if not m_bloc or 'id="fwCaptureBtn"' not in m_bloc.group(0):
            defauts_c.append("#fwCaptureBtn n'est plus en tête de #fwCaptureBloc")
    if "fwManuel" in html or "fwManuel" in js or "manuel_lien" in html or "manuel_lien" in fr or "manuel_lien" in en:
        defauts_c.append("l'ancien mécanisme (lien « Repli manuel », classe .fwManuel) est revenu")
    if R["nul"]["capturer"] is not False or R["nul"]["bloc"] is not False:
        defauts_c.append(f"s.capture null (macOS/Linux) : bouton de capture masqué attendu {R['nul']!r}")
    if R["neuf"]["capturer"] is not True or R["actif"]["capturer"] is not False:
        defauts_c.append(f"s.capture non null : bouton de capture visible hors capture, masqué pendant {R['neuf']!r}")
    # (5c) bouton « Capturer » : PRINCIPAL seulement tant que le firmware est
    # absent ; secondaire (visible, sans `primary`) une fois en place, pour ne
    # pas faire concurrence à « Mise en route ».
    if R["cfg_ko"]["principal"] is not True or R["cfg_sans"]["principal"] is not True \
            or R["cfg_ko"]["capturer"] is not True:
        defauts_c.append(f"firmware absent : « Capturer » doit rester le bouton principal {R['cfg_ko']!r}")
    if R["cfg_ok"]["principal"] is not False or R["cfg_ok"]["capturer"] is not True:
        defauts_c.append(f"firmware en place : « Capturer » doit être visible mais secondaire {R['cfg_ok']!r}")
    if R["actif"]["principal"] is not False or R["cfg_nul"]["principal"] is not False:
        defauts_c.append("« Capturer » principal alors qu'il est masqué (capture active / s.capture null)")
    if 'classList.toggle("primary", aff.principal)' not in js or "_fwConfigure = configure" not in js \
            or "fwAffichageCapture(cap, _fwConfigure)" not in js:
        defauts_c.append("majFirmware/majCapture ne propagent plus « firmware en place » au bouton de capture")
    # Carte Firmware : paragraphe d'en-tête COURT (le détail est derrière le « ? »).
    if "aide('firmware')" not in carte:
        defauts_c.append("le « ? » de la carte Firmware (aide('firmware')) a disparu")
    for lang, cat in (("fr", fr), ("en", en)):
        if len(cat.get("ui.param.fw.txt", "")) > 190 or "Mac" in cat.get("ui.param.fw.txt", ""):
            defauts_c.append(f"ui.param.fw.txt ({lang}) est redevenu long : le détail va dans aide.firmware.*")
        for suf in ("titre", "court", "html"):
            if f"aide.firmware.{suf}" not in cat:
                defauts_c.append(f"aide.firmware.{suf} absente de {lang}.json")
    if defauts_c:
        echec("(5c) repli manuel : " + " ; ".join(defauts_c))
    else:
        ok("(5c) repli manuel : <details> fermé, DERNIER de la carte, contenant les deux imports ; "
           "capture restée dans #fwCaptureBloc, visible seulement si s.capture non null ; "
           "« Capturer » principal seulement firmware absent, secondaire une fois en place ; "
           "en-tête de carte court + « ? » (node)")
    c = R["cles"]
    attendu = {
        "win_sans": ("ui.sante.wing.fw_manque_capture", "ui.bridge.fw_banniere.txt_capture"),
        "win_ram": ("ui.sante.wing.fw_manque_en_ram_capture", "ui.bridge.fw_banniere.txt_en_ram_capture"),
        "mac_sans": ("ui.sante.wing.fw_manque", "ui.bridge.fw_banniere.txt"),
        "mac_ram": ("ui.sante.wing.fw_manque_en_ram", "ui.bridge.fw_banniere.txt_en_ram"),
    }
    faux = [k for k, (p_, b_) in attendu.items() if (c[k]["pastille"], c[k]["banniere"]) != (p_, b_)]
    manquantes = [k for p_b in attendu.values() for k in p_b if k not in fr or k not in en]
    if faux or manquantes:
        echec("(5e) « firmware manquant » ne renvoie pas vers Capturer (Windows) / l'import (ailleurs), "
              "ou clés absentes en fr/en", f"faux={faux} manquantes={manquantes}")
    elif "ui.param.fw.aucun_capture" not in fr or "ui.param.fw.aucun_capture" not in en \
            or 'cap ? "ui.param.fw.aucun_capture"' not in js:
        echec("(5e) message « Aucun firmware » : variante capture absente")
    else:
        # Journal du moteur (journal.init.fw_non_configure) : le chemin principal est
        # « Paramètres → Mise en route » ; capture et import ne viennent qu'en REPLI.
        # Le libellé cité est celui du bouton réel (ui.mr.ouvrir), jamais recopié.
        pj = []
        for lang, cat in (("fr", fr), ("en", en)):
            mr = cat.get("ui.mr.ouvrir", "?")
            # Les trois messages du journal qui renvoient l'utilisateur vers le firmware,
            # et le bouton du bandeau : même vocabulaire, jamais l'ancien libellé.
            for cle in ("journal.init.fw_non_configure", "journal.init.bootloader_fw_absent",
                        "journal.init.fw_empreinte", "ui.bridge.fw_banniere.bouton"):
                txt = cat.get(cle, "")
                if mr not in txt:
                    pj.append(f"{lang} : {cle} ne renvoie pas vers « {mr} » (Mise en route)")
                elif cle.startswith("journal.") and "import" in txt.lower() \
                        and txt.lower().index("import") < txt.index(mr):
                    pj.append(f"{lang} : {cle} cite l'import AVANT la Mise en route (chemin principal)")
                if "Configurer le firmware" in txt or "Configure the firmware" in txt:
                    pj.append(f"{lang} : {cle} : l'ancien libellé « Configurer le firmware » est revenu")
        html_src = html
        if 'data-i18n="ui.bridge.fw_banniere.bouton">' + fr.get("ui.bridge.fw_banniere.bouton", "?") + "</button>" not in html_src:
            pj.append("wing_ui.html : le bouton du bandeau diffère de fr.json")
        if "Configurer le firmware" in html_src:
            pj.append("wing_ui.html : l'ancien libellé « Configurer le firmware » est revenu")
        if pj:
            echec("(5e) journal « firmware non configuré » périmé", " ; ".join(pj))
        else:
            ok("(5e) « firmware non configuré » : renvoie vers « Capturer » si s.capture non null, "
               "vers l'import sinon (4 cas dans node, clés fr + en) ; le journal du moteur renvoie "
               "vers « Mise en route », capture/import en repli")


def _controle_mise_en_route():
    """Chantier 3a (16/11/2026) : l'assistant de mise en route unique.

    Promesses, chacune vue ROUGE par réinjection (rapport du chantier 3a) :
      (a) cartonsMiseEnRoute, exécutée dans node sur firmware présent/absent ×
          Windows/autre × OSC ok/ko × plugin ok/ko : les 4 cartons sont
          TOUJOURS là (aucune étape sautée), dans l'ordre, la pastille est
          cohérente avec la détection, « Suivant » n'est actif qu'au vert (ou à
          l'orange de la vérification) ;
      (b) le carton Firmware propose la capture sous Windows et l'import
          (.bin / .pcapng) ailleurs, jamais l'inverse ;
      (c) audit de source : l'assistant réutilise fwImportBin, fwImportCapture,
          fwCaptureAmorcer, pluginInstaller, configGuideeDemarrer ; aucun
          auto-skip (pas d'avance sans clic « Suivant ») ;
      (d) toutes les clés du carton existent en fr ET en en ;
      (g) passage 2a : les cartons Raccourcis clavier et Sauvegarde / Démarrage
          — pastille = détection réelle (shcuts_horodate + Accessibilité de
          Wing Keyboard ; s.mode === "bridge"), jamais verts sans elle, et leurs
          actions réemploient shcutsEnvoyer / sauvegarderConfigWizard /
          allerDemarrerBridge.
    """
    import json
    import re as _re
    import subprocess
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    fr = json.loads((HERE / "locales" / "fr.json").read_text(encoding="utf-8"))
    en = json.loads((HERE / "locales" / "en.json").read_text(encoding="utf-8"))
    # (e) La fenêtre doit être VISIBLE : aucun ancêtre de #mrModal / #mrFond ne
    # doit être masqué en permanence (display:none). Constat de l'auteur
    # (16/11/2026, build #263) : placée dans #fwCaptureBloc (masqué hors
    # capture), elle s'ouvrait invisible — « il ne se passe rien ». Les
    # contrôles sur la logique pure ne pouvaient pas le voir.
    from html.parser import HTMLParser
    class _Anc(HTMLParser):
        VOIDS = {"br", "img", "input", "hr", "meta", "link"}
        def __init__(self):
            super().__init__(); self.pile = []; self.cachees = {}
        def handle_starttag(self, tag, attrs):
            if tag in self.VOIDS:
                return
            a = dict(attrs)
            self.pile.append((tag, a.get("id"), (a.get("style") or "").replace(" ", "")))
            if a.get("id") in ("mrModal", "mrFond"):
                self.cachees[a["id"]] = [i for (_t, i, st) in self.pile[:-1]
                                         if "display:none" in st]
        def handle_endtag(self, tag):
            if tag in self.VOIDS:
                return
            for k in range(len(self.pile) - 1, -1, -1):
                if self.pile[k][0] == tag:
                    del self.pile[k:]
                    break
    _anc = _Anc()
    _anc.feed((HERE / "wing_ui.html").read_text(encoding="utf-8"))
    for _id in ("mrModal", "mrFond"):
        if _id not in _anc.cachees:
            echec(f"(6e) #{_id} introuvable dans wing_ui.html")
        elif _anc.cachees[_id]:
            echec(f"(6e) #{_id} est dans un conteneur masqué ({_anc.cachees[_id]}) : "
                  "la fenêtre de mise en route s'ouvrirait invisible")
    noms = ("_oscConfigOk", "detectionsMiseEnRoute", "plateformeMiseEnRoute",
            "cartonsMiseEnRoute", "mrSuivantActif")
    morceaux = []
    for nom in noms:
        m = _re.search(r"^function " + nom + r"\(.*?^\}", js, _re.S | _re.M)
        if not m:
            echec(f"(6) {nom} introuvable dans ui/parametres.js")
            return
        morceaux.append(m.group(0))
    node = None
    for cand in ("node", "/opt/homebrew/bin/node", "/usr/local/bin/node"):
        try:
            subprocess.run([cand, "--version"], capture_output=True, timeout=5)
            node = cand
            break
        except Exception:
            continue
    if not node:
        note("(6) node introuvable — cartonsMiseEnRoute non exécutée")
        return
    script = "\n".join(morceaux) + """
const ma3 = (ok) => ({actif: ok, entree: true, port_attendu: 8000,
                      configs: [{port: 8000, recoit: true, rec_cmd: true}]});
const R = [];
for (const fw of [false, true]) for (const win of [false, true])
for (const osc of [false, true]) for (const plug of [false, true, "arrete"])
for (const verif of ["rouge", "passee", "faite"])
for (const envoye of [false, true])
for (const acces of ["ok", "ko", "windows", "absent"])
for (const bridge of [false, true])
for (const dirty of [false, true])
for (const [rb, rs] of [[null, null], [false, null], [true, null], [null, false], [null, true], [false, false], [true, true]]) {
  const s = {raccourci: rb === null ? null : {existe: rb}, reseau: rs === null ? null : {demande: rs, ecoute: rs}, firmware: {configure: fw}, capture: win ? {actif: false} : null,
             osc: {reachable: osc ? "ok" : "off", ma3: osc && plug === true ? ma3(true) : null},
             sonde: {present: !!plug, actif: plug === true},
             shcuts_horodate: envoye ? 1700000000 : null,
             console: {enabled: acces !== "absent", trusted: acces === "ok" || acces === "windows",
                       windows: acces === "windows"},
             mode: bridge ? "bridge" : "idle", dirty: dirty};
  const c = cartonsMiseEnRoute(s, plateformeMiseEnRoute(s),
    {verifFaite: verif === "faite", verifPassee: verif === "passee"});
  R.push({rb, rs, fw, win, osc, plug: plug === true, arret: plug === "arrete", verif, envoye, acces, bridge, dirty, plateforme: plateformeMiseEnRoute(s),
          cartons: c, suivants: c.map(mrSuivantActif)});
}
process.stdout.write(JSON.stringify(R));
"""
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        echec("(6) cartonsMiseEnRoute a planté dans node", r.stderr[:300])
        return
    cas = json.loads(r.stdout)
    attendu_ids = ["firmware", "osc", "plugin", "verification", "raccourcis", "sauvegarde", "demarrage", "fin"]
    cles = set()
    for c in cas:
        etiq = {k: c[k] for k in ("rb", "rs", "fw", "win", "osc", "plug", "verif", "envoye", "acces", "bridge")}
        ids = [x["id"] for x in c["cartons"]]
        # Raccourci Bureau : carton FACULTATIF, présent seulement si s.raccourci
        # non nul (Windows distribué), toujours juste après le firmware.
        att = list(attendu_ids)
        if c["rb"] is not None:
            att.insert(1, "raccourci_bureau")
        # Accès au réseau : carton FACULTATIF (s.reseau non nul = Windows
        # distribué), tout de suite après le firmware, AVANT le raccourci.
        if c["rs"] is not None:
            att.insert(1, "reseau")
        if ids != att:
            echec("(6a) une étape manque ou change d'ordre dans la liste", f"{etiq} → {ids}")
            return
        cartons8 = [x for x in c["cartons"] if x["id"] not in ("raccourci_bureau", "reseau")]
        res = next((x for x in c["cartons"] if x["id"] == "reseau"), None)
        if res is not None:
            if (res["pastille"], [a["id"] for a in res["actions"]], res["suivantPossible"]) != (
                    ("vert", [], True) if c["rs"] else ("orange", ["demander_reseau"], True)):
                echec("(6k) carton Accès au réseau : vert sans action une fois demandé, "
                      "sinon orange avec « Continuer » ; jamais bloquant", f"{etiq} → {res}")
                return
            cles.update([res["texte"]] + [a["cle"] for a in res["actions"]])
        bur = next((x for x in c["cartons"] if x["id"] == "raccourci_bureau"), None)
        if bur is not None:
            existe = bool(c["rb"])
            if (bur["pastille"], [a["id"] for a in bur["actions"]], bur["suivantPossible"]) != (
                    ("vert", [], True) if existe else ("orange", ["creer_raccourci"], True)):
                echec("(6j) carton Raccourci Bureau : vert sans action si le raccourci existe, "
                      "sinon orange avec « Créer » ; jamais bloquant", f"{etiq} → {bur}")
                return
            cles.update([bur["texte"]] + [a["cle"] for a in bur["actions"]])
        fw, osc, plug, verif, rac, sauv, dem, fin = cartons8
        # (6g) Raccourcis : vert SEULEMENT si envoyés ET Accessibilité accordée
        # (ou Windows) ; Démarrage : vert SEULEMENT si le bridge tourne.
        rac_ok = c["envoye"] and c["acces"] in ("ok", "windows")
        if (rac["pastille"] == "vert") != rac_ok:
            echec("(6g) carton Raccourcis : pastille incohérente avec la détection "
                  "(envoi + Accessibilité)", f"{etiq} → {rac['pastille']}")
            return
        if sauv["pastille"] != ("orange" if c["dirty"] else "vert"):
            echec("(6g) carton Sauvegarde : pastille incohérente avec s.dirty "
                  "(vert = rien à enregistrer)", f"{etiq} dirty={c['dirty']} → {sauv['pastille']}")
            return
        if fin["pastille"] != "vert" or fin["actions"] or not c["suivants"][-1]:
            echec("(6g) carton final « Bonne utilisation » : doit être vert, sans action", f"{etiq} {fin}")
            return
        if (dem["pastille"] == "vert") != c["bridge"] or c["suivants"][-2] != c["bridge"]:
            echec("(6g) carton Démarrage : pastille incohérente avec l'état du bridge",
                  f"{etiq} → {dem['pastille']}")
            return
        if [a["id"] for a in rac["actions"]] != ["envoyer_raccourcis"] or rac.get("note") != "ui.mr.rac.shcuts" \
                or rac.get("aideSujet") not in ("raccourcis", "accessibilite"):
            echec("(6g) carton Raccourcis : action d'envoi, note ShCuts ou « ? » manquants", f"{etiq} {rac}")
            return
        cles.add(rac["note"])
        if [a["id"] for a in dem["actions"]] != ([] if c["bridge"] else ["demarrer"]):
            echec("(6g) carton Démarrage : actions Sauvegarder / Démarrer incohérentes", f"{etiq} {dem}")
            return
        for x, sv in zip(c["cartons"], c["suivants"]):
            cles.add(x["texte"])
            cles.update(a["cle"] for a in x["actions"])
            # (6f) Carton Plugin : le champ de l'emplacement + l'avertissement
            # Overwrite / Merge / Cancel accompagnent « Installer le plugin »,
            # et lui seul (jamais sur « Relancer », jamais au vert).
            if x["id"] == "plugin":
                if c["arret"] and c["osc"] and x["texte"] != "ui.mr.plugin.rouge_arrete" and x["pastille"] != "vert":
                    echec("(6f) plugin posé mais muet (OSC prêt) : le carton doit dire « installé mais ne répond pas »", f"{etiq} {x}")
                    return
                if x["texte"] == "ui.mr.plugin.rouge_arrete" \
                        and [a["id"] for a in x["actions"]] != ["relancer_plugin", "installer_plugin"]:
                    echec("(6f) carton Plugin « installé mais muet » : doit proposer Relancer ET "
                          "Réinstaller (la case peut manquer dans le pool d'un autre show)", f"{x}")
                    return
                installe = any(a["id"] == "installer_plugin" for a in x["actions"])
                if installe != (x.get("champ") == "plugin_slot"):
                    echec("(6f) carton Plugin : champ d'emplacement absent avec "
                          "« Installer le plugin » (ou présent sans lui)", f"{etiq} {x}")
                    return
                if installe:
                    cles.add(x.get("note", ""))
                    avert = fr.get(x.get("note"), "") + en.get(x.get("note"), "")
                    if not all(m in fr.get(x.get("note"), "") and m in en.get(x.get("note"), "")
                               for m in ("Overwrite", "Merge", "Cancel")):
                        echec("(6f) l'avertissement du carton Plugin ne cite pas "
                              "Overwrite, Merge et Cancel (fr + en)", avert[:200])
                        return
                    if x.get("aide") != "pluginSlot":
                        echec("(6f) carton Plugin : pas de « ? » vers la rubrique pluginSlot", f"{x}")
                        return
            if sv != (x["pastille"] in ("vert", "orange")):
                echec("(6a) « Suivant » incohérent avec la pastille", f"{etiq} {x['id']}")
                return
            if x["pastille"] == "rouge" and not x["actions"] and x["id"] in ("firmware", "verification", "raccourcis", "demarrage"):
                echec("(6a) carton rouge sans action pour le faire", f"{etiq} {x['id']}")
                return
            if x["pastille"] == "orange" and x["id"] not in ("verification", "sauvegarde", "raccourci_bureau", "reseau"):
                echec("(6a) orange ailleurs qu'à la vérification", f"{etiq} {x['id']}")
                return
        if (fw["pastille"] == "vert") != c["fw"] or (osc["pastille"] == "vert") != c["osc"] \
                or (plug["pastille"] == "vert") != c["plug"]:
            echec("(6a) pastille incohérente avec la détection", f"{etiq}")
            return
        # (6l) Carton OSC vert : le texte « déjà en place » n'est permis que si la
        # sonde a vu la ligne OSC (ma3(true) ⇔ plug) ; port écouté seul → texte
        # prudent (Receive Command invisible sans sonde : carton vert à tort
        # constaté sur un PC Windows réel avec Receive Command = No).
        if c["osc"]:
            att_txt = "ui.mr.osc.vert" if c["plug"] else "ui.mr.osc.vert_partiel"
            if osc["texte"] != att_txt:
                echec("(6l) carton OSC vert : texte « déjà en place » sans preuve de la sonde",
                      f"{etiq} → {osc['texte']} (attendu {att_txt})")
                return
            cles.add(osc["texte"])
        if verif["pastille"] != {"rouge": "rouge", "passee": "orange", "faite": "vert"}[c["verif"]]:
            echec("(6a) pastille de vérification incohérente", f"{etiq} → {verif['pastille']}")
            return
        acts = [a["id"] for a in fw["actions"]]
        if c["plateforme"] != ("windows" if c["win"] else "autre"):
            echec("(6b) plateforme mal déduite de s.capture", f"{etiq}")
            return
        if not c["fw"]:
            attendu = ["capturer"] if c["win"] else ["import_bin", "import_capture"]
            if acts != attendu:
                echec("(6b) le carton Firmware propose la mauvaise action "
                      "(capture sous Windows, import ailleurs)", f"{etiq} → {acts}")
                return
    manquantes = sorted(k for k in cles if k not in fr or k not in en)
    manquantes += sorted(f"ui.mr.{i}.titre" for i in attendu_ids + ["raccourci_bureau", "reseau"]
                         if f"ui.mr.{i}.titre" not in fr or f"ui.mr.{i}.titre" not in en)
    if manquantes:
        echec("(6d) clés de l'assistant de mise en route absentes en fr/en", ", ".join(manquantes))
        return
    ok(f"(6a) cartonsMiseEnRoute ({len(cas)} combinaisons dans node) : 8 cartons toujours "
       "listés (9 avec le raccourci Bureau, Windows distribué), pastille = détection, « Suivant » au vert (ou orange de la vérification) seulement")
    ok("(6b) carton Firmware : capture sous Windows, import .bin / .pcapng ailleurs")
    ok("(6g) cartons Raccourcis (envoi + Accessibilité) et Démarrage (bridge qui tourne) : "
       "vert seulement si la détection le dit, note ShCuts « non vérifiable » et « ? » présents")
    ok("(6d) toutes les clés de l'assistant existent en fr et en en")

    # (6m) Raccourcis ↔ MA3 : le carton Raccourcis et les deux pastilles (DMX en
    # haut, raccourcis dans l'onglet Touches) lisent l'état RÉEL (api/status.shcuts
    # et .dmx), pas une date d'envoi. Fonctions pures exécutées dans node.
    js_b = (HERE / "ui" / "bridge.js").read_text(encoding="utf-8")
    morceaux_b = []
    for nom in ("etatPastilleDmx", "etatPastilleShcuts"):
        mb = _re.search(r"^function " + nom + r"\(.*?^\}", js_b, _re.S | _re.M)
        if not mb:
            echec(f"(6m) {nom} introuvable dans ui/bridge.js")
            return
        morceaux_b.append(mb.group(0))
    script_m = "\n".join(morceaux + morceaux_b) + """
const base = {firmware: {configure: true}, capture: null,
  osc: {reachable: "ok", ma3: null}, sonde: {present: true, actif: true},
  console: {enabled: true, trusted: true, windows: false}, mode: "idle", dirty: false};
const rac = (s) => cartonsMiseEnRoute(Object.assign({}, base, s), "autre", {})
  .find(c => c.id === "raccourcis");
const R = {
  jamais:   rac({shcuts_horodate: null, shcuts: {possible: true, verifiable: true, a_jour: true}}),
  vert:     rac({shcuts_horodate: 1, shcuts: {possible: true, verifiable: true, a_jour: true}}),
  derive:   rac({shcuts_horodate: 1, shcuts: {possible: true, verifiable: true, a_jour: false, a_renvoyer: 2}}),
  nonverif: rac({shcuts_horodate: 1, shcuts: {possible: true, verifiable: false, a_jour: false}}),
  absent:   rac({shcuts_horodate: 1}),
  dmx: [etatPastilleDmx({}), etatPastilleDmx({dmx: {actif: false, pps: 40}}),
        etatPastilleDmx({dmx: {actif: true, pps: 40, source: "sACN"}}),
        etatPastilleDmx({dmx: {actif: true, pps: 0}})],
  pas: [etatPastilleShcuts({}), etatPastilleShcuts({shcuts: {possible: true, verifiable: false}}),
        etatPastilleShcuts({shcuts: {possible: true, verifiable: true, a_jour: true}}),
        etatPastilleShcuts({shcuts: {possible: true, verifiable: true, a_jour: false, a_renvoyer: 3}})],
};
process.stdout.write(JSON.stringify(R));
"""
    rm = subprocess.run([node, "-e", script_m], capture_output=True, text=True, timeout=30)
    if rm.returncode != 0:
        echec("(6m) le test des pastilles / du carton a planté dans node", rm.stderr[:300])
        return
    M = json.loads(rm.stdout)
    pb = []
    if M["jamais"]["pastille"] != "rouge":
        pb.append(f"jamais envoyé → {M['jamais']['pastille']} (attendu rouge)")
    if M["vert"]["pastille"] != "vert":
        pb.append(f"envoyé et conforme → {M['vert']['pastille']} (attendu vert)")
    if not (M["derive"]["pastille"] == "orange" and M["derive"]["suivantPossible"]
            and M["derive"]["texte"] == "ui.mr.rac.a_renvoyer"
            and any(a["id"] == "envoyer_raccourcis" for a in M["derive"]["actions"])):
        pb.append(f"MA3 ne tient plus nos touches → {M['derive']} (attendu orange, non bloquant, avec « Envoyer »)")
    if M["nonverif"]["pastille"] != "vert" or M["absent"]["pastille"] != "vert":
        pb.append("sans preuve de la sonde, le carton doit garder la règle d'avant (date d'envoi)")
    d0, d1, d2, d3 = M["dmx"]
    if d0 is not None or d1 is not None:
        pb.append(f"pastille DMX affichée alors que la sortie DMX est inactive : {d0} {d1}")
    if not (d2 and d2["cls"] == "on" and d2["pps"] == 40) or not (d3 and d3["cls"] == ""):
        pb.append(f"pastille DMX : {d2} / {d3} (attendu vert 40 pps / rouge)")
    p0, p1, p2, p3 = M["pas"]
    if [p0["etat"], p1["etat"], p2["etat"], p3["etat"]] != ["absent", "inconnu", "sync", "renvoyer"] \
            or p3["n"] != 3:
        pb.append(f"pastille raccourcis : {M['pas']}")
    for nom_cle in ("ui.sante.dmx", "ui.sante.dmx.diffusion", "ui.sante.dmx.aucun",
                    "ui.touches.pastille.sync", "ui.touches.pastille.renvoyer",
                    "ui.touches.pastille.inconnu", "ui.touches.pastille.absent",
                    "ui.mr.rac.a_renvoyer"):
        if nom_cle not in fr or nom_cle not in en:
            pb.append(f"clé {nom_cle} absente de fr/en")
    if pb:
        echec("(6m) carton Raccourcis / pastilles DMX et raccourcis", " ; ".join(pb))
    else:
        ok("(6m) carton Raccourcis : orange « à renvoyer » quand MA3 ne tient plus nos touches "
           "(sinon règle d'avant) ; pastille DMX seulement si la sortie est active (vert / rouge) ; "
           "pastille raccourcis : synchronisés / à renvoyer / non vérifiable / absent (node)")

    # (f) audit de source du champ d'emplacement dans le carton Plugin : rendu
    # AVANT la barre de boutons, réutilise savePluginSlot (donc /api/plugin_slot,
    # validation et repli serveur), « ? » ouvrant la rubrique, libellé et
    # avertissement lus au catalogue ; la rubrique d'aide existe fr + en.
    i_champ = js.find('c.champ === "plugin_slot"')
    i_barre = js.find("if (c.actions.length) {", i_champ)
    corps_champ = js[i_champ:i_barre] if i_champ >= 0 and i_barre > i_champ else ""
    pb = []
    if not corps_champ:
        pb.append("le rendu du champ d'emplacement est absent, ou après la barre de boutons")
    else:
        for motif in ('id = "mrSlotInput"', 'savePluginSlot(champ.value, "mrMsg")',
                      "aide(c.aide)", 'className = "aide"', "ui.mr.plugin.slot_label",
                      "t(c.note)"):
            if motif not in corps_champ:
                pb.append(f"{motif!r} manque dans le champ d'emplacement")
    if '"/api/plugin_slot"' not in js:
        pb.append("/api/plugin_slot n'est plus appelé par ui/parametres.js")
    if 'ui.mr.plugin.slot_label' not in fr or 'ui.mr.plugin.slot_label' not in en:
        pb.append("ui.mr.plugin.slot_label absent de fr/en")
    for sujet_cle in ("aide.pluginSlot.titre", "aide.pluginSlot.court", "aide.pluginSlot.html"):
        if sujet_cle not in fr or sujet_cle not in en:
            pb.append(f"{sujet_cle} absent de fr/en")
    if '"ui.nav.parametres", ["pluginSlot", "firmware"]' not in (HERE / "ui" / "aides.js").read_text(encoding="utf-8"):
        pb.append("pluginSlot n'est pas classée sous ui.nav.parametres (AIDES_PAR_ONGLET)")
    if pb:
        echec("(6f) champ d'emplacement du carton Plugin : " + " ; ".join(pb))
        return
    ok("(6f) carton Plugin : champ d'emplacement + « ? » + avertissement Overwrite / "
       "Merge / Cancel (fr + en) avant « Installer le plugin », via savePluginSlot "
       "(/api/plugin_slot), emplacement enregistré avant l'installation")

    # (c) audit de source : réemploi, aucun auto-skip
    m_rendu = _re.search(r"^function assistantMiseEnRouteSuivant\(\) \{.*?^\}", js, _re.S | _re.M)
    m_act = _re.search(r"^function _mrAction\(id\) \{.*?^\}", js, _re.S | _re.M)
    if not m_rendu or not m_act:
        echec("(6c) assistantMiseEnRouteSuivant / _mrAction introuvables")
        return
    m_inst = _re.search(r"^async function _mrInstallerPlugin\(\) \{.*?^\}", js, _re.S | _re.M)
    if not m_inst or "pluginInstaller(" not in m_inst.group(0) \
            or "savePluginSlot(" not in m_inst.group(0) \
            or m_inst.group(0).find("savePluginSlot(") > m_inst.group(0).find("pluginInstaller("):
        echec("(6f) _mrInstallerPlugin doit enregistrer l'emplacement (savePluginSlot) "
              "AVANT d'appeler pluginInstaller")
        return
    m_env = _re.search(r"^async function _mrEnvoyerRaccourcis\(\) \{.*?^\}", js, _re.S | _re.M)
    if not m_env or 'shcutsEnvoyer("mrShcutsBtn", "mrShcutsEtat")' not in m_env.group(0):
        echec("(6g) _mrEnvoyerRaccourcis doit appeler shcutsEnvoyer (même envoi que le bouton de l'onglet Touches)")
        return
    m_dem = _re.search(r"^async function _mrDemarrer\(\) \{.*?^\}", js, _re.S | _re.M)
    if not m_dem or "toggleBridge()" not in m_dem.group(0):
        echec("(6g) _mrDemarrer() introuvable ou ne démarre pas le bridge (toggleBridge)")
        return
    if "assistantMiseEnRouteFermer" in m_dem.group(0) or "click()" in m_dem.group(0) or 'data-tab' in m_dem.group(0):
        echec("(6g) _mrDemarrer() ferme la fenêtre ou change d'onglet : le carton doit passer "
              "au vert sur place avant le carton « Bonne utilisation »")
        return
    m_suiv = _re.search(r"^function assistantMiseEnRouteSuivant\(\) \{.*?^\}", js, _re.S | _re.M)
    if not m_suiv or 'nav button[data-tab="bridge"]' not in m_suiv.group(0) \
            or m_suiv.group(0).index("assistantMiseEnRouteFermer") > m_suiv.group(0).index('data-tab="bridge"'):
        echec("(6g) « Terminer » (dernier carton) doit fermer la fenêtre puis ouvrir l'onglet Bridge")
        return
    # (6h) Le texte d'aide « Suivant s'active… » disparaît sur le DERNIER carton
    # (le bouton s'y appelle « Terminer ») et reste sur les autres.
    m_aide_s = _re.search(r"^function mrAideSuivantVisible\(i, total\) \{.*?^\}", js, _re.S | _re.M)
    if not m_aide_s:
        echec("(6h) mrAideSuivantVisible introuvable")
        return
    r_h = subprocess.run([node, "-e", m_aide_s.group(0) + """
const R = {tous: [0,1,2,3,4,5,6,7].map(i => mrAideSuivantVisible(i, 8)), un_seul: mrAideSuivantVisible(0, 1)};
process.stdout.write(JSON.stringify(R));"""], capture_output=True, text=True, timeout=20)
    if r_h.returncode != 0:
        echec("(6h) mrAideSuivantVisible a planté dans node", r_h.stderr[:300])
        return
    R_h = json.loads(r_h.stdout)
    if R_h["tous"] != [True] * 7 + [False] or R_h["un_seul"] is not False:
        echec("(6h) le texte d'aide « Suivant » doit être visible sauf sur le dernier carton", repr(R_h))
        return
    if 'id="mrAideSuivant"' not in (HERE / "wing_ui.html").read_text(encoding="utf-8") \
            or "mrAideSuivantVisible(_mr.i, cartons.length)" not in js \
            or 'getElementById("mrAideSuivant")' not in js:
        echec("(6h) le texte d'aide « Suivant » (#mrAideSuivant) n'est plus piloté par le carton courant")
        return
    ok("(6h) dernier carton (« Terminer ») : le texte « Suivant s'active… » est masqué, "
       "visible sur les 7 autres (node)")
    # (6i) Mise en route ouverte JUSTE APRÈS une capture réussie (03/12/2026) : départ
    # au premier carton NON vert (jamais « Firmware » déjà vert), sinon le dernier ;
    # ouverture normale : carton 1 ; bandeau de transition masqué à la fermeture.
    m_dep = _re.search(r"^function mrIndexDepart\(cartons, apresCapture\) \{.*?^\}", js, _re.S | _re.M)
    m_ouv = _re.search(r"^function assistantMiseEnRouteOuvrir\(i, apresCapture\) \{.*?^\}", js, _re.S | _re.M)
    m_fer = _re.search(r"^function assistantMiseEnRouteFermer\(\) \{.*?^\}", js, _re.S | _re.M)
    if not m_dep or not m_ouv or not m_fer:
        echec("(6i) mrIndexDepart / assistantMiseEnRouteOuvrir(i, apresCapture) / Fermer introuvables")
        return
    r_i = subprocess.run([node, "-e", m_dep.group(0) + """
const V = {pastille: "vert"}, R_ = {pastille: "rouge"}, O = {pastille: "orange"};
const R = {
  fw_vert: mrIndexDepart([V, R_, R_, R_, R_, O, R_, V], true),
  normal: mrIndexDepart([V, R_, R_, R_, R_, O, R_, V], false),
  fw_rouge: mrIndexDepart([R_, V, V, V, V, V, V, V], true),
  orange: mrIndexDepart([V, V, V, V, V, O, V, V], true),
  tout_vert: mrIndexDepart([V, V, V, V, V, V, V, V], true),
  bureau: mrIndexDepart([V, O, R_, R_, R_, R_, O, R_, V], true),
  vide: mrIndexDepart([], true)};
process.stdout.write(JSON.stringify(R));"""], capture_output=True, text=True, timeout=20)
    if r_i.returncode != 0:
        echec("(6i) mrIndexDepart a planté dans node", r_i.stderr[:300])
        return
    R_i = json.loads(r_i.stdout)
    if R_i != {"fw_vert": 1, "normal": 0, "fw_rouge": 0, "orange": 5, "tout_vert": 7, "bureau": 1, "vide": 0}:
        echec("(6i) carton de départ après capture : premier NON vert (sinon le dernier), "
              "carton 1 hors capture", repr(R_i))
        return
    html_i = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    pb_i = []
    if "mrIndexDepart(_mrCartons(), true)" not in m_ouv.group(0):
        pb_i.append("assistantMiseEnRouteOuvrir n'emploie plus mrIndexDepart après capture")
    if "assistantMiseEnRouteOuvrir(0, true)" not in js:
        pb_i.append("majCapture n'ouvre plus la Mise en route en mode « après capture »")
    if 'id="mrBandeau"' not in html_i or 'data-i18n="ui.mr.bandeau_apres_capture"' not in html_i:
        pb_i.append("#mrBandeau absent de wing_ui.html")
    if '_mr.apresCapture = false' not in m_fer.group(0) or 'getElementById("mrBandeau")' not in m_fer.group(0):
        pb_i.append("la fermeture ne masque plus le bandeau de transition")
    if "(_mr.ouvert && _mr.apresCapture)" not in js:
        pb_i.append("le rendu n'affiche plus le bandeau seulement après une capture")
    for lg, cat in (("fr", fr), ("en", en)):
        for cle in ("ui.mr.bandeau_apres_capture", "ui.param.fw.carton.consigne_prete"):
            if not cat.get(cle):
                pb_i.append(f"clé {cle} absente en {lg}")
    if fr.get("ui.mr.bandeau_apres_capture") and fr["ui.mr.bandeau_apres_capture"] not in html_i:
        pb_i.append("le texte de repli de #mrBandeau diffère de fr.json")
    if pb_i:
        echec("(6i) transition capture -> Mise en route : " + " ; ".join(pb_i))
        return
    ok("(6i) Mise en route après une capture réussie : départ au premier carton non vert (node), "
       "bandeau de transition masqué à la fermeture, clés fr/en présentes")
    for _id in ("mrShcutsEtat", "mrShcutsBtn"):
        if f'id="{_id}"' not in (HERE / "wing_ui.html").read_text(encoding="utf-8"):
            echec(f"(6g) #{_id} absent de wing_ui.html (message / bouton fixes de l'envoi)")
            return
    manque = [f for f in ("fwImportBin(", "fwImportCapture(", "fwCaptureAmorcer(",
                          "_mrInstallerPlugin(", "configGuideeDemarrer(", "fwExport(",
                          "_mrEnvoyerRaccourcis(", 'sauvegarderConfigWizard("mrMsg")',
                          "_mrDemarrer(")
              if f not in m_act.group(0)]
    if manque:
        echec("(6c) l'assistant ne réutilise pas les fonctions existantes", ", ".join(manque))
    elif "mrSuivantActif(" not in m_rendu.group(0):
        echec("(6c) « Suivant » de l'assistant n'est pas gardé par mrSuivantActif")
    elif "disabled = !mrSuivantActif(" not in js:
        echec("(6c) le bouton « Suivant » n'est pas piloté par mrSuivantActif")
    elif _re.search(r"_mr\.i\+\+", js) and len(_re.findall(r"_mr\.i\+\+", js)) != 1:
        echec("(6c) l'assistant avance à plusieurs endroits (auto-skip possible)")
    else:
        ok("(6c) assistant : réemploi de fwImportBin / fwImportCapture / fwCaptureAmorcer / "
           "pluginInstaller / configGuideeDemarrer ; avance seulement par « Suivant » (gardé)")


def _controle_fin_wing_reprise(fwc):
    """Fin de capture « wing pas reprise » : l'avertissement et les pastilles
    rouges doivent disparaître dès que la wing est connectée (Asus, 03/12/2026 :
    ils restaient affichés alors que la wing l'était depuis un moment)."""
    base = {"actif": False, "ok": True, "annule": False, "phase": 7,
            "etape": "AVERTISSEMENT", "note": "AVERTISSEMENT",
            "pastilles": [{"cle": "connectee", "etat": "rouge", "texte": "x"}],
            "fin_wing_pas_reprise": {"o": 34624, "chemin": "C:/f.bin", "note": None}}
    defauts = []
    r = fwc.promouvoir_fin_wing_reprise(dict(base), True)
    if "AVERTISSEMENT" in r["etape"] or r["note"] is not None:
        defauts.append("wing connectée : l'avertissement reste")
    if any(p["etat"] != "vert" for p in r["pastilles"]) or len(r["pastilles"]) != 2:
        defauts.append("wing connectée : pastilles pas toutes vertes")
    if "34624" not in r["etape"]:
        defauts.append("la fin normale n'indique pas la taille du firmware")
    if fwc.promouvoir_fin_wing_reprise(dict(base), False) != base:
        defauts.append("wing absente : l'état est modifié à tort")
    for ch, v in (("actif", True), ("ok", False), ("annule", True)):
        d = dict(base); d[ch] = v
        if fwc.promouvoir_fin_wing_reprise(d, True) != d:
            defauts.append(f"état « {ch}={v} » promu à tort")
    d = dict(base); d["fin_wing_pas_reprise"] = None
    if fwc.promouvoir_fin_wing_reprise(d, True) != d:
        defauts.append("sans fin « wing pas reprise », l'état est modifié")
    if base["etape"] != "AVERTISSEMENT":
        defauts.append("la fonction modifie son entrée")
    # Durable : la wing se débranche de nouveau → la fin reste promue.
    st = dict(base)
    fwc.appliquer_promotion_fin_wing_reprise(st, True)
    r2 = fwc.appliquer_promotion_fin_wing_reprise(st, False)
    if "AVERTISSEMENT" in r2["etape"] or r2["fin_wing_pas_reprise"] is not None:
        defauts.append("la promotion retombe quand la wing se débranche")
    st2 = dict(base)
    fwc.appliquer_promotion_fin_wing_reprise(st2, False)
    if st2 != base:
        defauts.append("wing absente : l'état partagé est modifié")
    # Interface : message de fin sans doublon, et mis à jour à la promotion.
    js = (Path(HERE) / "ui" / "parametres.js").read_text(encoding="utf-8")
    if "function _fwTexteFinCapture" not in js or "indexOf(note) >= 0" not in js:
        defauts.append("le message de fin peut afficher l'avertissement deux fois")
    if "_fwResultatFin !== null" not in js or js.count("_fwResultatFin = null") < 2:
        defauts.append("le message de fin ne suit pas la promotion (ou écrase un autre message)")
    src = (Path(HERE) / "wing_statut.py").read_text(encoding="utf-8")
    if "appliquer_promotion_fin_wing_reprise" not in src:
        defauts.append("wing_statut.py n'applique pas la promotion")
    if defauts:
        echec("fin de capture « wing pas reprise » : état final périmé",
              " ; ".join(defauts))
    else:
        ok("fin « wing pas reprise » : promue en fin normale dès que la wing "
           "est connectée, intacte sinon")


def _controle_usbpcap_ambigu(fwc):
    """USBPcap installé AILLEURS ou à moitié retiré : on ne l'écrase jamais.

    Règle de l'auteur : l'app ne retire ni n'écrase un USBPcap qui n'est pas le
    sien. Avant, seule l'existence de USBPcapCMD.exe sous Program Files
    comptait : un USBPcap posé ailleurs (Wireshark, dossier perso), ou dont
    l'exe manquait alors que le service/pilote existait, était « absent » →
    l'installeur /S passait par-dessus puis NOTRE désinstallation le retirait.
      (a) table de cas de `calculer_etat_usbpcap` (sources injectées) ;
      (b) `usbpcap_present()` ne dit vrai que pour « présent » ;
      (c) la capture refuse AVANT toute élévation/installeur (ordre dans
          capturer_firmware et dans le .ps1), DeleteFlag=1 gardant son
          message dédié ; (d) messages fr/en en parité.
    ⚠️ PAS DE WINDOWS ICI : (c) lit le code, rien n'a tourné sous PowerShell.
    Réinjection (03/12/2026) : ancienne détection exe seule, refus retiré,
    refus placé après l'installeur → ROUGE (voir docs/WINDOWS.md).
    """
    import inspect
    import json
    import re as _re
    PF, PF86, SR = r"C:\Program Files", r"C:\Program Files (x86)", r"C:\Windows"
    K_SVC = fwc._CLE_SERVICE
    K_CLS = fwc._CLE_CLASSE_USB
    K_UN, K_UN86 = fwc._CLES_UNINSTALL

    def etat(fichiers=(), registre=None):
        reg = registre or {}
        fich = {f.lower() for f in fichiers}
        return fwc.calculer_etat_usbpcap(
            [PF, PF86, None], lambda c, v: reg.get((c, v)),
            lambda c: c.lower() in fich, SR)

    exe = r"\USBPcap\USBPcapCMD.exe"
    cas = [
        ("rien", etat(), "absent", None),
        ("exe standard", etat([PF + exe]), "present", PF + r"\USBPcap"),
        ("exe x86", etat([PF86 + exe]), "present", PF86 + r"\USBPcap"),
        ("exe via Uninstall InstallLocation",
         etat([r"D:\Outils\USBPcap\USBPcapCMD.exe"],
              {(K_UN, "InstallLocation"): r"D:\Outils\USBPcap"}),
         "present", r"D:\Outils\USBPcap"),
        ("exe via UninstallString entre guillemets (Wow6432Node)",
         etat([r"E:\W\USBPcap\USBPcapCMD.exe"],
              {(K_UN86, "UninstallString"): '"E:\\W\\USBPcap\\Uninstall.exe" /S'}),
         "present", r"E:\W\USBPcap"),
        ("service seul", etat(registre={(K_SVC, None): True}), "ambigu", None),
        ("pilote seul", etat([SR + r"\System32\drivers\USBPcap.sys"]), "ambigu", None),
        ("UpperFilters seul",
         etat(registre={(K_CLS, "UpperFilters"): ["PartMgr", "USBPcap"]}), "ambigu", None),
        ("entrée Uninstall seule sans exe",
         etat(registre={(K_UN, None): True}), "ambigu", None),
        ("Uninstall qui pointe un dossier vide",
         etat(registre={(K_UN, None): True, (K_UN, "InstallLocation"): r"D:\vide"}),
         "ambigu", None),
        ("UpperFilters sans USBPcap", etat(registre={(K_CLS, "UpperFilters"): ["PartMgr"]}),
         "absent", None),
    ]
    faux = [f"{n} → {e['etat']}/{e['dossier']} (attendu {att}/{dos})"
            for n, e, att, dos in cas if (e["etat"], e["dossier"]) != (att, dos)]
    df = etat(registre={(K_SVC, None): True, (K_SVC, "DeleteFlag"): 1})
    if faux:
        echec("calculer_etat_usbpcap se trompe", " ; ".join(faux))
    elif not (df["etat"] == "ambigu" and df["suppression_en_attente"]) \
            or cas[5][1]["suppression_en_attente"]:
        echec("DeleteFlag=1 n'est pas distingué du service ambigu simple", repr(df))
    elif cas[5][1]["indices"] != ["service"] or cas[6][1]["indices"] != ["pilote"]:
        echec("indices ambigus mal nommés", repr([c[1]["indices"] for c in cas]))
    else:
        ok(f"état d'USBPcap : {len(cas)} cas (absent, exe standard/x86/Uninstall, "
           "service, pilote, UpperFilters, Uninstall seul) → bon état ; "
           "DeleteFlag=1 distinct")

    # (b) usbpcap_present() compatible : vrai seulement pour « présent ».
    orig = fwc.etat_usbpcap
    try:
        res = {}
        for etat_nom in ("absent", "present", "ambigu"):
            fwc.etat_usbpcap = lambda e=etat_nom: {"etat": e, "dossier": None,
                                                   "indices": [], "suppression_en_attente": False}
            res[etat_nom] = fwc.usbpcap_present()
    finally:
        fwc.etat_usbpcap = orig
    if res != {"absent": False, "present": True, "ambigu": False}:
        echec("usbpcap_present() n'est pas vrai SEULEMENT pour « présent »", repr(res))
    elif fwc.etat_usbpcap()["etat"] != "absent" and not sys.platform.startswith("win"):
        echec("hors Windows, etat_usbpcap() n'est pas neutre")
    else:
        ok("usbpcap_present() : vrai seulement pour « présent » ; neutre hors Windows")

    # (c) refus AVANT élévation/installeur : ordre dans le code.
    src = inspect.getsource(fwc.capturer_firmware)
    i_etat = src.find("etat_usbpcap()")
    i_refus = src.find('_echec(_L("firmware.echec.usbpcap_ambigu"')
    i_excl = src.find('CAPTURE_STATE["usb_exclusif"] = True')
    i_lance = src.find("_lancer_eleve(")
    garde = _re.search(r'etat_pcap\["etat"\] == "ambigu" and not etat_pcap\["suppression_en_attente"\]', src)
    ps_code = _code_ps_local(Path(fwc.SCRIPT_CAPTURE).read_text(encoding="utf-8-sig"))
    j_deflag = ps_code.find("if (Test-DesinstallationEnAttente)")
    j_ambigu = ps_code.find("Get-UsbpcapIndicesAmbigus)")
    j_throw = ps_code.find("throw", j_ambigu)
    j_inst = ps_code.find("Start-ProcessAvecTimeout -FilePath $InstallerPath")
    if not (0 <= i_etat < i_refus < i_excl < i_lance) or not garde:
        echec("capturer_firmware : le refus « ambigu » n'est pas AVANT l'élévation "
              "(ou n'exempte pas DeleteFlag=1)",
              f"etat {i_etat}, refus {i_refus}, usb_exclusif {i_excl}, élévation {i_lance}, garde {bool(garde)}")
    elif not (0 <= j_deflag < j_ambigu < j_throw < j_inst):
        echec("script élevé : le refus « ambigu » n'est pas AVANT l'installeur "
              "(ou après le test DeleteFlag perdu)",
              f"deflag {j_deflag}, ambigu {j_ambigu}, throw {j_throw}, installeur {j_inst}")
    elif "Get-UsbpcapDossiersUninstall" not in ps_code.split("function Find-UsbpcapDir")[1].split("function ")[0]:
        echec("Find-UsbpcapDir (capture) ne cherche pas dans le dossier de l'entrée Uninstall")
    elif "Get-UsbpcapDossiersUninstall" not in _code_ps_local(
            Path(fwc.SCRIPT_RETIRER).read_text(encoding="utf-8-sig")).split("function Find-UsbpcapDir")[1].split("function ")[0]:
        echec("Find-UsbpcapDir (retrait) ne cherche pas dans le dossier de l'entrée Uninstall")
    else:
        ok("capture : refus « USBPcap ambigu » AVANT élévation et AVANT l'installeur "
           "(Python + script élevé), DeleteFlag=1 gardé ; Find-UsbpcapDir suit l'entrée Uninstall")

    # (d) messages fr/en : parité, mêmes placeholders, contenu.
    try:
        fr = json.loads((HERE / "locales" / "fr.json").read_text(encoding="utf-8"))
        en = json.loads((HERE / "locales" / "en.json").read_text(encoding="utf-8"))
    except Exception as e:
        echec("catalogues fr/en illisibles", f"{type(e).__name__}: {e}")
        return
    cles = ("firmware.echec.usbpcap_ambigu", "journal.fw.capture_usbpcap_ambigu")
    ph = lambda t: sorted(_re.findall(r"\{(\w+)\}", t))
    if any(k not in fr or k not in en for k in cles):
        echec("clé(s) « USBPcap ambigu » absente(s) de fr/en", repr(cles))
    elif any(ph(fr[k]) != ph(en[k]) for k in cles):
        echec("placeholders fr/en différents pour « USBPcap ambigu »")
    elif "ne l'écrase pas" not in fr[cles[0]] or "USBPcapCMD.exe" not in fr[cles[0]] \
            or "Redémarre Windows" not in fr[cles[0]] \
            or "does not overwrite" not in en[cles[0]] or "Restart Windows" not in en[cles[0]]:
        echec("le message « USBPcap ambigu » ne dit pas l'essentiel", fr[cles[0]])
    elif 'firmware.echec.besoin_redemarrage' not in fr:
        echec("le message d'attente de redémarrage existant a disparu")
    else:
        ok("messages « USBPcap ambigu » fr/en : mêmes placeholders, disent "
           "« ne l'écrase pas / redémarre / retire-le toi-même »")


def _code_ps_local(texte):
    """Code d'un .ps1 sans les lignes de commentaire (# …) ni <# … #>."""
    import re
    texte = re.sub(r"<#.*?#>", "", texte, flags=re.S)
    return "\n".join("" if l.lstrip().startswith("#") else l for l in texte.splitlines())


def _controle_messages_capture(fwc):
    """Les messages de la capture ne se contredisent plus (Asus, 12/11/2026).

    Trois constats sur un journal réel, trois promesses :
      (1) la fenêtre de grâce ne CONCLUT pas avant la dernière passe
          d'extraction : le bloc vient APRÈS l'extraction dans la boucle, se
          signale UNE fois, et son texte annonce ce qui se passe (arrêt
          demandé, extraction qui continue) — plus « sans transfert
          exploitable — arrêt de la capture » suivi de « blob valide extrait » ;
      (2) la raison d'un échec « aucun transfert » est choisie d'après ce que
          la capture a VU (`_cle_aucun_transfert`, fonction pure) : wing déjà
          sur le bus à l'ouverture de l'enregistrement d'abord, grandMA2 onPC
          en dernier — plus « vérifie que grandMA2 onPC tourne » alors qu'il
          tournait ;
      (3) à la reprise (étape 7), « firmware pas démarré » dit que la wing
          peut encore démarrer seule AVANT de faire débrancher — plus
          « débranche » suivi la même seconde de « auto-démarrage tardif ».
    Réinjection : remettre l'ancien ordre / l'ancienne clé / l'un des anciens
    textes fait retomber le sous-contrôle correspondant à ROUGE (vérifié le
    13/11/2026, voir docs/WINDOWS.md).
    """
    import inspect
    import json
    import re as _re
    try:
        fr = json.loads((HERE / "locales" / "fr.json").read_text(encoding="utf-8"))
        en = json.loads((HERE / "locales" / "en.json").read_text(encoding="utf-8"))
    except Exception as e:
        echec("catalogues fr/en illisibles pour le contrôle des messages de capture",
              f"{type(e).__name__}: {e}")
        return
    src = inspect.getsource(fwc.capturer_firmware)

    # ── (1) fenêtre de grâce : après l'extraction, une fois, texte honnête ──
    cle_grace = "journal.fw.capture_fenetre_ecoulee"
    i_ext = src.find("extract_from_pcapng")
    i_grace = src.find(cle_grace)
    une_fois = _re.search(
        r"if not grace_signalee:\s*\n\s*grace_signalee = True\s*\n\s*_log\(\s*\""
        + _re.escape(cle_grace), src)
    ancienne = "journal.fw.capture_sans_transfert"
    if ancienne in src or ancienne in fr or ancienne in en:
        echec("la fenêtre de grâce annonce encore « sans transfert — arrêt de la "
              "capture » (clé journal.fw.capture_sans_transfert)",
              "ce message précédait « blob valide extrait » sur l'Asus le 12/11/2026")
    elif i_grace < 0 or cle_grace not in fr or cle_grace not in en:
        echec("clé journal.fw.capture_fenetre_ecoulee absente (code ou catalogues)")
    elif i_ext < 0 or i_ext > i_grace:
        echec("la fenêtre de grâce conclut AVANT la passe d'extraction du tour",
              f"extract_from_pcapng à {i_ext}, {cle_grace} à {i_grace} — "
              "l'extraction doit précéder")
    elif not une_fois:
        echec("la fenêtre de grâce n'est pas signalée UNE seule fois",
              "attendu : `if not grace_signalee: grace_signalee = True; _log(…)`")
    elif any(mot in fr[cle_grace] for mot in ("sans transfert", "arrêt de la capture")) \
            or "continue" not in fr[cle_grace]:
        echec("le texte fr de la fenêtre de grâce conclut encore (ou ne dit pas "
              "que l'extraction continue)", fr[cle_grace])
    elif "no usable transfer" in en[cle_grace] or "keeps running" not in en[cle_grace]:
        echec("le texte en de la fenêtre de grâce conclut encore", en[cle_grace])
    else:
        ok("(1) fenêtre de grâce : après l'extraction, signalée une fois, "
           "texte qui ne conclut pas avant le verdict")

    # ── (2) raison d'échec « aucun transfert » : d'après ce qui a été vu ─────
    f = getattr(fwc, "_cle_aucun_transfert", None)
    cas = [
        # (enregistrement_ouvert, wing_deja_la, wing_vue, ma2_tourne) → clé
        ((True, True, True, True), "firmware.echec.aucun_transfert_wing_deja_la"),
        ((True, True, True, False), "firmware.echec.aucun_transfert_wing_deja_la"),
        ((True, False, False, True), "firmware.echec.aucun_transfert_wing_jamais_vue"),
        ((True, False, True, False), "firmware.echec.aucun_transfert_ma2_ferme"),
        ((True, False, True, True), "firmware.echec.aucun_transfert"),
        ((False, None, False, False), "firmware.echec.aucun_transfert"),
    ]
    gen_fr = fr.get("firmware.echec.aucun_transfert", "")
    gen_en = en.get("firmware.echec.aucun_transfert", "")
    if not callable(f):
        echec("wing_firmware_capture._cle_aucun_transfert absente",
              "la raison d'échec doit être choisie d'après ce que la capture a vu")
    elif "_cle_aucun_transfert(" not in src:
        echec("capturer_firmware() n'utilise pas _cle_aucun_transfert()")
    else:
        faux = [f"{args} → {f(*args)!r} (attendu {att!r})"
                for args, att in cas if f(*args) != att]
        manque = [k for _, k in cas if k not in fr or k not in en]
        if faux:
            echec("_cle_aucun_transfert() se trompe de message", " ; ".join(faux))
        elif manque:
            echec("clé(s) d'échec « aucun transfert » absente(s) des catalogues",
                  ", ".join(sorted(set(manque))))
        elif "Vérifie que grandMA2 onPC tourne" in gen_fr \
                or "AVANT de lancer grandMA2" not in gen_fr:
            echec("le message générique fr envoie encore vérifier grandMA2 onPC en "
                  "premier (ou ne dit pas de débrancher AVANT de le lancer)", gen_fr)
        elif "Check that grandMA2 onPC is running" in gen_en \
                or "BEFORE launching grandMA2" not in gen_en:
            echec("le message générique en envoie encore vérifier grandMA2 onPC en "
                  "premier", gen_en)
        elif "AVANT de lancer grandMA2" not in fr["firmware.echec.aucun_transfert_wing_deja_la"]:
            echec("le message « wing déjà là » ne dit pas de débrancher AVANT de "
                  "lancer grandMA2 onPC")
        else:
            ok(f"(2) raison « aucun transfert » : {len(cas)} cas vus → bonne clé ; "
               "textes fr/en : débrancher AVANT grandMA2 onPC d'abord, onPC en dernier")

    # ── (3) étape 7 : « peut encore démarrer seule » AVANT « débranche » ────
    k_bl, k_susp = "journal.init.bootloader_fw_pas_demarre", "journal.wing.suspendu"
    t_fr, t_en = fr.get(k_bl, ""), en.get(k_bl, "")
    i_fr_auto, i_fr_deb = t_fr.find("toute seule"), t_fr.lower().find("débranche")
    i_en_auto, i_en_deb = t_en.find("on its own"), t_en.lower().find("unplug")
    if i_fr_auto < 0 or i_fr_deb < 0 or i_fr_auto > i_fr_deb:
        echec("fr : « Wing en bootloader » fait débrancher sans dire d'abord que "
              "la wing peut encore démarrer seule",
              f"{t_fr} — sur l'Asus, « auto-démarrage tardif… reprise » suivait "
              "la même seconde")
    elif i_en_auto < 0 or i_en_deb < 0 or i_en_auto > i_en_deb:
        echec("en : « Wing in bootloader » makes you unplug before saying it may "
              "still boot on its own", t_en)
    elif "seule" not in fr.get(k_susp, "") or "itself" not in en.get(k_susp, ""):
        echec("« Tentatives suspendues » ne dit pas qu'elles reprennent aussi si la "
              "wing finit de démarrer seule", fr.get(k_susp, ""))
    else:
        ok("(3) étape 7 : « peut encore démarrer seule (~30 s) » précède "
           "« débranche » (fr + en), « suspendues » le dit aussi")


_FIXTURES = HERE / "fixtures"


def _charger_fixture():
    """Rend (module_extract, module_generateur, chemin_capture)."""
    sys.path.insert(0, str(_FIXTURES))
    import wing_firmware_extract as fwx
    import generer_capture_exemple as gen
    capture = _FIXTURES / "capture_exemple.pcapng"
    return fwx, gen, capture


def test_firmware_extract():
    section("48. Extraction du firmware depuis une capture")
    try:
        fwx, gen, capture = _charger_fixture()
    except Exception as e:
        echec("module d'extraction ou fixture introuvable",
              f"{type(e).__name__}: {e}")
        return

    if not capture.exists():
        echec("capture d'exemple absente",
              f"{capture} — la régénérer : python fixtures/generer_capture_exemple.py")
        return

    attendu = gen.firmware_exemple()

    # 1. L'extracteur ressort EXACTEMENT les octets d'exemple.
    try:
        obtenu = fwx.extract_from_pcapng(str(capture))
    except Exception as e:
        echec("l'extraction de la capture d'exemple a échoué",
              f"{type(e).__name__}: {e}")
        return
    if obtenu == attendu:
        ok(f"extraction fidèle ({len(obtenu)} o, octets identiques au motif d'exemple)")
    else:
        echec("l'extracteur ne rend pas les octets attendus",
              f"{len(obtenu)} o obtenus, {len(attendu)} o attendus ; "
              f"identiques : {obtenu == attendu}")

    # 2. verify() refuse une TAILLE fausse.
    ok_court, _ = fwx.verify(b"\x00" * 100)
    if ok_court is False:
        ok("verify() refuse une taille fausse")
    else:
        echec("verify() a accepté une taille fausse (100 o)")

    # 3. verify() refuse une EMPREINTE fausse (bonne taille, mauvais contenu).
    #    Les octets d'exemple ont justement la bonne longueur (34 624 o) mais PAS
    #    l'empreinte du vrai firmware — c'est le cas idéal pour ce test.
    ok_hash, msg_hash = fwx.verify(attendu)
    if ok_hash is False and "sha256" in msg_hash:
        ok("verify() refuse une empreinte fausse (bonne taille, mauvais hash)")
    else:
        echec("verify() a accepté une empreinte fausse",
              f"retour : ({ok_hash!r}, {msg_hash!r})")

    # 4. Une capture SANS séquence d'upload → ExtractionError claire (pas nue).
    #    On fabrique un pcapng minimal avec un seul paquet USB anodin (pas le
    #    Hello), pour prouver que le parseur va au bout mais ne trouve rien.
    try:
        sans_seq = (gen._shb() + gen._idb()
                    + gen._epb(gen._usbpcap(gen.DEVICE, fwx.EP_OUT, False,
                                            b"\x05\x90\x00\x00"), ts=0))
        chemin_sans = _FIXTURES / "_smoke_sans_sequence.tmp.pcapng"
        chemin_sans.write_bytes(sans_seq)
    except Exception as e:
        note(f"impossible de fabriquer la capture sans-séquence : {e}")
        return
    try:
        try:
            fwx.extract_from_pcapng(str(chemin_sans))
            echec("une capture sans séquence n'a PAS levé d'erreur")
        except fwx.ExtractionError as e:
            if str(e):
                ok("capture sans séquence → ExtractionError avec message clair")
            else:
                echec("ExtractionError levée mais sans message")
        except Exception as e:
            echec("capture sans séquence → exception NUE (pas ExtractionError)",
                  f"{type(e).__name__}: {e}")
    finally:
        try:
            chemin_sans.unlink()
        except OSError:
            pass
