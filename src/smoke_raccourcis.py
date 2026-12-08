#!/usr/bin/env python3
"""
smoke_raccourcis.py — Wing Bridge
==================================
Domaine raccourcis clavier du test de fumée : raccourcis console par défaut,
unicité, forme garantie par la migration (partagée avec smoke_profils.py côté
appelant), envoi vers MA3, confirmation par la sonde, appui long universel.
Voir smoke_core.py pour ok/echec/note/section.
"""

import etat
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from smoke_core import HERE, ok, echec, note, section


# Scancodes US de référence (jeu 1, IBM PC/AT), écrits ICI en dur, pas relus de
# la table testée : le contrôle compare le code à une référence indépendante.
SCANCODES_US_PONCTUATION = {
    "minus": 0x0C, "equal": 0x0D, "leftbracket": 0x1A, "rightbracket": 0x1B,
    "semicolon": 0x27, "apostrophe": 0x28, "quote": 0x28, "grave": 0x29,
    "backslash": 0x2B, "comma": 0x33, "period": 0x34, "slash": 0x35}


SCANCODES_US_LETTRES_CHIFFRES = {
    **dict(zip("qwertyuiop", range(0x10, 0x1A))),
    **dict(zip("asdfghjkl", range(0x1E, 0x27))),
    **dict(zip("zxcvbnm", range(0x2C, 0x33))),
    **dict(zip("1234567890", range(0x02, 0x0C)))}


def _controle_ponctuation_scancode(wm):
    """Windows : la ponctuation nommée part par SCANCODE de position US.

    Mesure sur Windows 11 AZERTY : « minus » (VK 0xBD) → scancode 0, « semicolon »
    (VK 0xBA) → 0x1B ; MA3 ne réagissait pas. Contrôle statique + fonction pure
    `evenement_touche` (aucun appel Windows) : NAMED_SCAN_US couvre chaque
    ponctuation de TOUCHES_NOMMEES avec le bon scancode, l'appui ET le relâchement
    portent KEYEVENTF_SCANCODE, les lettres/chiffres/touches non OEM restent par VK (lettres : mesuré, grandMA3
    lit la lettre de la disposition, pas la position).
    ⚠️ Que MA3 réagisse réellement n'est PAS vérifié ici (test réel Windows)."""
    import wing_keyboard_windows as ww
    pb = []
    ponct = {n for n in wm.TOUCHES_NOMMEES if n in SCANCODES_US_PONCTUATION}
    if ponct != set(SCANCODES_US_PONCTUATION):
        pb.append(f"TOUCHES_NOMMEES a changé : {sorted(set(SCANCODES_US_PONCTUATION) ^ ponct)}")
    table = getattr(ww, "NAMED_SCAN_US", None)
    if not isinstance(table, dict):
        pb.append("NAMED_SCAN_US absente")
        table = {}
    for nom, sc in SCANCODES_US_PONCTUATION.items():
        if table.get(nom) != sc:
            pb.append(f"{nom} : scancode {table.get(nom)!r}, attendu {sc:#04x}")
        if nom not in ww.NAMED_VK:
            pb.append(f"{nom} absent de NAMED_VK")
    src_w = (HERE / "wing_keyboard_windows.py").read_text(encoding="utf-8")
    faux_scan = lambda vk: 0x99         # scancode de disposition : ne doit PAS servir
    try:
        for nom, sc in SCANCODES_US_PONCTUATION.items():
            vk = ww.NAMED_VK[nom]
            bas = ww.evenement_touche(vk, False, faux_scan)
            haut = ww.evenement_touche(vk, True, faux_scan)
            if bas != (0, sc, ww.KEYEVENTF_SCANCODE):
                pb.append(f"{nom} appui : {bas}")
            if haut != (0, sc, ww.KEYEVENTF_SCANCODE | ww.KEYEVENTF_KEYUP):
                pb.append(f"{nom} relâchement : {haut}")
        for vk in (0x0D, 0x70, 0x11, 0x10, 0x12, 0x1B, 0x25):  # Enter, F1, Ctrl, Maj, Alt, Esc, ←
            ev = ww.evenement_touche(vk, False, faux_scan)
            if ev != (vk, 0x99, 0):
                pb.append(f"VK {vk:#04x} ne devait pas changer de chemin : {ev}")
        # Lettres a–z et chiffres 0–9 : PAS de scancode US (mesuré 03/12/2026 sur
        # AZERTY : « a » par scancode US 0x1E ne donnait rien, 0x10 donnait « At »).
        # Ils partent par VK, avec le scancode de la disposition.
        for c in SCANCODES_US_LETTRES_CHIFFRES:
            vk = ord(c.upper())
            for relache in (False, True):
                ev = ww.evenement_touche(vk, relache, faux_scan)
                attendu = (vk, 0x99, ww.KEYEVENTF_KEYUP if relache else 0)
                if ev != attendu:
                    pb.append(f"« {c} » {'relâchement' if relache else 'appui'} : {ev}, "
                              f"attendu {attendu} (par VK de la disposition)")
        # Résolution : lettre minuscule seule, chiffre seul et « + » sont
        # MAINTENABLES (appui long, 03/12/2026 : Store maintenu ne marchait pas,
        # `key_down` les tapait) → (vk, [], None) ; combo → VK avec « scancode US »
        # dans le journal ; majuscule seule → None (garde son Maj, tap).
        for spec, vk_att in (("s", 0x53), ("m", 0x4D), ("a", 0x41), ("1", 0x31),
                             ("0", 0x30), ("+", 0xBB)):
            r = ww.resolve_spec(spec)
            if r != (vk_att, [], None):
                pb.append(f"resolve_spec({spec!r}) = {r}, attendu ({vk_att:#04x}, [], None)")
        for spec in ("M", "S", "A"):
            if ww.resolve_spec(spec) is not None:
                pb.append(f"resolve_spec({spec!r}) devrait rester None (majuscule seule)")
        # Appui ET relâchement de s / 1 / + : exactement les triplets du tap
        # (VK + scancode de la disposition, SANS Maj ; « + » = Equal, scancode US
        # 0x0D), séparés dans le temps.
        for spec, att_bas, att_haut in (
                ("s", (0x53, 0x99, 0), (0x53, 0x99, ww.KEYEVENTF_KEYUP)),
                ("1", (0x31, 0x99, 0), (0x31, 0x99, ww.KEYEVENTF_KEYUP)),
                ("+", (0, 0x0D, ww.KEYEVENTF_SCANCODE),
                 (0, 0x0D, ww.KEYEVENTF_SCANCODE | ww.KEYEVENTF_KEYUP))):
            r = ww.resolve_spec(spec)
            if not r:
                continue
            bas = ww.evenement_base_combo(r[0], r[1], False, faux_scan)
            haut = ww.evenement_base_combo(r[0], r[1], True, faux_scan)
            if bas != att_bas or haut != att_haut:
                pb.append(f"{spec!r} appui/relâchement : {bas} / {haut}, attendu {att_bas} / {att_haut}")
        # Comportement réel de key_down / key_up / type_spec avec un faux envoi
        # (aucun appel Windows) : « s » est ENFONCÉ puis RELÂCHÉ séparément, sans
        # « appui long impossible » ; le tap de type_spec = celui de type_char.
        memo_ww = {k: getattr(ww, k) for k in ("_send_events", "flog", "_scan", "_win", "_tap")}
        try:
            envoyes, journal, taps = [], [], []
            ww._send_events = lambda ev: envoyes.append(list(ev))
            ww.flog = lambda m: journal.append(m)
            ww._scan = faux_scan
            ww._tap = lambda vk, mods=(), combo=False: taps.append((vk, list(mods), combo))
            class _U32:
                @staticmethod
                def VkKeyScanW(ch):
                    return ord(ch.upper())          # lettre minuscule : VK, sans Maj
            ww._win = lambda: {"user32": _U32}
            ww._held.clear()
            for spec, att_bas, att_haut in (
                    ("s", (0x53, 0x99, 0), (0x53, 0x99, ww.KEYEVENTF_KEYUP)),
                    ("1", (0x31, 0x99, 0), (0x31, 0x99, ww.KEYEVENTF_KEYUP)),
                    ("+", (0, 0x0D, ww.KEYEVENTF_SCANCODE),
                     (0, 0x0D, ww.KEYEVENTF_SCANCODE | ww.KEYEVENTF_KEYUP))):
                envoyes.clear(); journal.clear()
                ww.key_down(spec)
                if envoyes != [[att_bas]]:
                    pb.append(f"key_down({spec!r}) a envoyé {envoyes}, attendu [[{att_bas}]]")
                ww.key_up(spec)
                if envoyes != [[att_bas], [att_haut]]:
                    pb.append(f"key_up({spec!r}) : envois {envoyes}, attendu appui puis {att_haut}")
                if any("impossible" in m for m in journal):
                    pb.append(f"key_down({spec!r}) logue encore « appui long impossible » : {journal}")
                if not (any(f"⬇ « {spec} » maintenue" in m for m in journal)
                        and any(f"⬆ « {spec} » relâchée" in m for m in journal)):
                    pb.append(f"journal de maintien incomplet pour {spec!r} : {journal}")
                # Tap : type_spec doit produire le MÊME _tap que type_char.
                taps.clear(); ww.type_char(spec); ref = list(taps)
                taps.clear(); ww.type_spec(spec); got = list(taps)
                if not ref or got != ref:
                    pb.append(f"tap de {spec!r} : type_spec {got} != type_char {ref}")
            # Majuscule seule : toujours un tap avec son Maj (inchangé).
            ww._win = lambda: {"user32": type("U", (), {"VkKeyScanW": staticmethod(
                lambda ch: ord(ch.upper()) | (1 << 8))})}
            taps.clear(); ww.type_spec("S")
            if taps != [(0x53, [ww.VK_SHIFT], False)]:
                pb.append(f"type_spec('S') : {taps}, attendu un tap avec Maj")
            if ww._held:
                pb.append(f"_held non purgé : {ww._held}")
        finally:
            for k, v in memo_ww.items():
                setattr(ww, k, v)
            ww._held.clear()
        r = ww.resolve_spec("Ctrl+M")
        if (not r or r[0] != ord("M") or
                "combo « Ctrl+M » → scancode US 0x32 (position physique)" not in (r[2] or "")):
            pb.append(f"resolve_spec('Ctrl+M') = {r} (journal attendu : scancode US 0x32)")
        # COMBOS (au moins un modificateur) : la base lettre/chiffre part par
        # scancode US (mesuré : Ctrl+M), les modificateurs restent en VK ; sans
        # modificateur → VK de la disposition ; majuscule seule → garde son Maj.
        for spec, mods_vk, base in (("Ctrl+M", [0x11], "m"), ("Ctrl+Z", [0x11], "z"),
                                    ("Ctrl+Alt+V", [0x11, 0x12], "v"),
                                    ("Ctrl+Alt+G", [0x11, 0x12], "g"),
                                    ("Alt+S", [0x12], "s"), ("Ctrl+1", [0x11], "1")):
            r = ww.resolve_spec(spec)
            if not r or r[1] != mods_vk:
                pb.append(f"resolve_spec({spec!r}) = {r}, modificateurs attendus {mods_vk}")
                continue
            sc = SCANCODES_US_LETTRES_CHIFFRES[base]
            for relache in (False, True):
                ev = ww.evenement_base_combo(r[0], r[1], relache, faux_scan)
                att = (0, sc, ww.KEYEVENTF_SCANCODE | (ww.KEYEVENTF_KEYUP if relache else 0))
                if ev != att:
                    pb.append(f"{spec} base {'relâchement' if relache else 'appui'} : {ev}, attendu {att}")
                for m in r[1]:
                    evm = ww.evenement_touche(m, relache, faux_scan)
                    if evm != (m, 0x99, ww.KEYEVENTF_KEYUP if relache else 0):
                        pb.append(f"{spec} modificateur {m:#04x} : {evm} (doit rester en VK)")
            if f"scancode US {sc:#04x} (position physique)" not in (r[2] or ""):
                pb.append(f"{spec} : journal {r[2]!r} sans « scancode US {sc:#04x} »")
        for c in ("m", "a", "1"):          # seuls (liste de mods vide) : par VK
            vk = ord(c.upper())
            for relache in (False, True):
                ev = ww.evenement_base_combo(vk, [], relache, faux_scan)
                att = (vk, 0x99, ww.KEYEVENTF_KEYUP if relache else 0)
                if ev != att:
                    pb.append(f"« {c} » seul {'relâchement' if relache else 'appui'} : {ev}, attendu {att}")
        # Ponctuation nommée avec modificateur : inchangée (déjà scancode US).
        if ww.evenement_base_combo(ww.NAMED_VK["minus"], [0x11], False, faux_scan) != \
                (0, 0x0C, ww.KEYEVENTF_SCANCODE):
            pb.append("Ctrl+minus : la ponctuation doit rester par scancode US")
        if ww.resolve_spec("M") is not None:
            pb.append("une majuscule seule ne doit pas perdre son Maj")
        m_tc = re.search(r"^def type_char\(ch: str\):.*?^def ", src_w, re.S | re.M)
        if not m_tc or not re.search(
                r'if ch == "\+":(?:\s*#[^\n]*)*\s+_tap\(NAMED_VK\["equal"\], \[\]\)', m_tc.group(0)):
            pb.append("type_char(\"+\") doit envoyer Equal SANS Maj (en ShCuts, Maj = touche MA : "
                      "« + » affichait « Next » dans grandMA3)")
        if hasattr(ww, "SCAN_US_LETTRES") or hasattr(ww, "SCAN_US_CHIFFRES"):
            pb.append("SCAN_US_LETTRES/SCAN_US_CHIFFRES sont revenues")
        if m_tc and re.search(r"SCAN_US_LETTRES|SCAN_US_CHIFFRES|_SCAN_US_PAR_VK|KEYEVENTF_SCANCODE",
                           m_tc.group(0)):
            pb.append("type_char utilise une table de scancode US (lettres/chiffres par VK)")
        if not m_tc or not re.search(r"if len\(ch\) == 1 and ch\.isdigit\(\):\s+_tap\(0x30 \+ int\(ch\), \[\]\)",
                                     m_tc.group(0)):
            pb.append("type_char : chiffre = VK de la rangée du haut SANS Maj (0x30 + chiffre)")
    except Exception as e:
        pb.append(f"{type(e).__name__}: {e}")
    # Audit de source : appui, relâchement, tap et appui long passent TOUS par
    # _ev_down/_ev_up → evenement_touche (aucune construction de triplet à côté).
    src = (HERE / "wing_keyboard_windows.py").read_text(encoding="utf-8")
    if not re.search(r"def _ev_down\(vk\):\s+return evenement_touche\(vk, False\)", src):
        pb.append("_ev_down ne passe plus par evenement_touche")
    if not re.search(r"def _ev_up\(vk\):\s+return evenement_touche\(vk, True\)", src):
        pb.append("_ev_up ne passe plus par evenement_touche")
    # Base de combo : tap, appui long et relâchement passent par la MÊME fonction
    # pure ; type_char (caractère seul, Maj compris) n'y passe jamais.
    if not re.search(r"_tap\(vk, mods, combo=True\)", src):
        pb.append("type_spec : la base d'un combo doit passer par _tap(..., combo=True)")
    if not re.search(r"ev = \[_ev_down\(m\) for m in mods\] \+ \[evenement_base_combo\(vk, mods, False\)\]", src):
        pb.append("key_down : la base du combo ne passe plus par evenement_base_combo")
    if not re.search(r'evenement_base_combo\(held\["vk"\], held\["mods"\], True\)', src):
        pb.append("key_up : la base du combo ne passe plus par evenement_base_combo")
    m_tc2 = re.search(r"^def type_char\(ch: str\):.*?^def ", src, re.S | re.M)
    if m_tc2 and ("combo=True" in m_tc2.group(0) or "evenement_base_combo" in m_tc2.group(0)):
        pb.append("type_char ne doit pas utiliser la base de combo (lettres seules par VK)")
    if len(re.findall(r"\b_scan\b", src)) != 2:     # sa définition + son seul usage
        pb.append("un triplet est construit hors evenement_touche (appel de _scan en trop)")
    msg = (ww.resolve_spec("minus") or (0, 0, ""))[2] or ""
    if "scancode US 0x0c" not in msg:
        pb.append(f"ligne de journal absente pour « minus » : {msg!r}")
    if pb:
        echec("ponctuation Windows : pas injectée par scancode de position US",
              " ; ".join(pb))
    else:
        ok(f"Windows : {len(SCANCODES_US_PONCTUATION)} ponctuations : appui et "
           "relâchement par scancode US + KEYEVENTF_SCANCODE ; lettres, chiffres "
           "et touches non OEM seuls par VK de la disposition ; base d'un combo "
           "lettre/chiffre (Ctrl+M…) par scancode US, modificateurs en VK (envoi "
           "réel : non vérifié sur Windows, seul Ctrl+M mesuré)")


def test_raccourcis(wm, wk):
    section("7. Raccourcis console par défaut")
    _controle_ponctuation_scancode(wm)
    try:
        wk.LAYOUT = wk.build_layout_map()
    except Exception as e:
        note(f"disposition clavier illisible ({e}) — contrôle sauté")
        return
    if not wk.LAYOUT:
        note("disposition clavier vide — contrôle sauté")
        return
    mauvais = []
    for token, spec in wm.CONSOLE_KEY_DEFAULTS.items():
        if not spec:
            continue
        if wk.resolve_spec(spec) is None and len(spec) != 1:
            mauvais.append(f"{token} → « {spec} »")
    if mauvais:
        echec(f"{len(mauvais)} raccourci(s) par défaut non résolvable(s)",
              "\n".join(mauvais))
    else:
        ok(f"{len(wm.CONSOLE_KEY_DEFAULTS)} raccourcis par défaut résolvables")


# ── Unicité des raccourcis console ────────────────────────────────────────────
#
# Le doublon se détecte sans rien connaître de MA3 : deux tokens distincts ne
# peuvent pas légitimement produire la même frappe, puisque MA3 ne saurait pas
# lequel des deux on veut.
#
# En BONUS, quand MA3 est installé : on compare à sa table de raccourcis réelle
# et on SIGNALE les écarts sans les traiter comme des fautes. L'utilisateur a le
# droit de remapper ses raccourcis dans MA3 (cas vu pour Assign), et
# l'app a le droit de s'en écarter volontairement. Mais un écart qu'on ne voit
# pas est un écart qui coûte une soirée.

def _raccourcis_ma3():
    """Table de raccourcis MA3 ACTIVE, si elle est sur cette machine.
    Retourne ({KeyCode: frappe}, nom du fichier) ou (None, None)."""
    rep = (Path.home() / "MALightingTechnology" / "gma3_library"
           / "userprofiles" / "keyboardshortcuts")
    if not rep.is_dir():
        return None, None
    actifs = []
    for f in sorted(rep.glob("*.xml")):
        t = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'KeyboardShortcutsActive="([^"]*)"', t)
        if m and m.group(1).lower() == "yes":
            actifs.append((f, t))
    if not actifs:
        return None, None
    f, t = actifs[-1]
    table = {a: b for a, b in
             re.findall(r'KeyCode="([^"]+)"\s+Shortcut="([^"]*)"', t)}
    return (table or None), f.name


# ── Une frappe = une seule fonction : détection, route, interface ────────────
#
# Étend la section 17 : la table PAR DÉFAUT est sans doublon, mais
# l'utilisateur peut en créer un en saisissant une frappe déjà prise. Trois
# portes, chacune vue rouge par réinjection :
#   (a) normalisation + détection (fonctions pures de wing_mapper) ;
#   (b) route /api/console/key : refus SANS « remplacer » (profil inchangé),
#       remplacement atomique AVEC ;
#   (c) interface : les deux champs de saisie passent par
#       poserRaccourciConsole (ui/core.js), exécutée dans node.

def _controle_conflit_saisie(wm, ui):
    # (a) fonctions pures
    cas_conflit = [("Ctrl+Shift+S", "shift + control+s"), ("Cmd+K", "command+k"),
                   ("Alt+X", "Option+x"), ("Alt+X", "opt+X"), ("s", "S"),
                   ("Ctrl+Alt+F", "alt+ctl+f")]
    mauvais = []
    for a, b in cas_conflit:
        if wm.conflit_raccourci({"A": a}, "B", b) != "A":
            mauvais.append(f"« {a} » / « {b} » devraient être en conflit")
    if wm.conflit_raccourci({"A": "x", "C": ""}, "B", "") is not None:
        mauvais.append("une frappe vide est signalée en conflit")
    if wm.conflit_raccourci({"A": "", "C": ""}, "B", "  ") is not None:
        mauvais.append("des espaces seuls sont signalés en conflit")
    if wm.conflit_raccourci({"A": "s"}, "A", "s") is not None:
        mauvais.append("un token est en conflit avec lui-même")
    if wm.conflit_raccourci({"A": "Ctrl+S"}, "B", "Ctrl+Shift+S") is not None:
        mauvais.append("deux frappes différentes signalées en conflit")
    if wm.conflit_raccourci({"A": "+"}, "B", "+") != "A":
        mauvais.append("« + » seul non reconnu")
    if wm.conflit_raccourci({"A": "minus"}, "B", "-") != "A":
        mauvais.append("« - » et « minus » devraient être en conflit")
    if mauvais:
        echec("détection de conflit de raccourci fautive", " ; ".join(mauvais))
    else:
        ok(f"conflit de frappe : {len(cas_conflit)} écritures différentes de la "
           "même frappe détectées ; vide, même token, frappes distinctes jamais")

    # (b) la route
    from smoke_core import _poster
    sauve_log, sauve_dirty = ui.log, ui.mark_dirty
    marques = []
    injection = etat.injecter()
    injection.__enter__()
    try:
        ui.log = lambda *a, **k: None
        ui.mark_dirty = lambda *a, **k: marques.append(1)
        etat.E.PROFILE["console_keys"].update({"Store": "s", "Move": "m"})
        avant = json.dumps(etat.E.PROFILE["console_keys"], sort_keys=True)
        refus = _poster(ui, "/api/console/key", {"token": "Move", "key": "S"})
        apres_refus = json.dumps(etat.E.PROFILE["console_keys"], sort_keys=True)
        n_refus = len(marques)
        meme = _poster(ui, "/api/console/key", {"token": "Store", "key": "s"})
        rempl = _poster(ui, "/api/console/key",
                        {"token": "Move", "key": "S", "remplacer": True})
        cles = dict(etat.E.PROFILE["console_keys"])
        n_total = len(marques)
        # ponctuation seule : enregistrée sous son NOM de touche
        norm = _poster(ui, "/api/console/key", {"token": "Move", "key": "-",
                                       "remplacer": True})
        nom_moins = etat.E.PROFILE["console_keys"].get("Move")
        _poster(ui, "/api/console/key", {"token": "Move", "key": ".",
                                       "remplacer": True})
        nom_point = etat.E.PROFILE["console_keys"].get("Move")
        plus = _poster(ui, "/api/console/key", {"token": "Move", "key": "+",
                                       "remplacer": True})
        nom_plus = etat.E.PROFILE["console_keys"].get("Move")
        _poster(ui, "/api/console/key", {"token": "Move", "key": "Ctrl+M",
                                       "remplacer": True})
        nom_ctrl = etat.E.PROFILE["console_keys"].get("Move")
    finally:
        injection.__exit__(None, None, None)
        ui.log, ui.mark_dirty = sauve_log, sauve_dirty
    ennuis = []
    if refus.get("ok") or refus.get("conflit") != "Store" or not refus.get("raison"):
        ennuis.append(f"refus attendu avec conflit=Store et raison : {refus}")
    if apres_refus != avant or n_refus:
        ennuis.append("le refus a modifié le profil ou marqué « sale »")
    if not meme.get("ok"):
        ennuis.append(f"même token + même frappe refusé : {meme}")
    if not rempl.get("ok") or cles.get("Move") != "S" or cles.get("Store") != "":
        ennuis.append(f"remplacement incorrect : {rempl}, Move={cles.get('Move')!r}, "
                      f"Store={cles.get('Store')!r}")
    if not (norm.get("ok") and norm.get("key") == "minus" and nom_moins == "minus"):
        ennuis.append(f"« - » saisi devrait être enregistré « minus » : {norm}, "
                      f"profil={nom_moins!r}")
    if nom_point != "period":
        ennuis.append(f"« . » saisi devrait devenir « period » : {nom_point!r}")
    if not (plus.get("key") == "+" and nom_plus == "+"):
        ennuis.append(f"« + » doit rester « + » : {plus}, profil={nom_plus!r}")
    if nom_ctrl != "Ctrl+M":
        ennuis.append(f"« Ctrl+M » ne doit pas changer : {nom_ctrl!r}")
    if n_total - n_refus != 2:        # « même frappe » (1) + remplacement (1)
        ennuis.append(f"un seul mark_dirty par écriture attendu, vu "
                      f"{n_total - n_refus} pour 2 écritures")
    if ennuis:
        echec("route /api/console/key : conflit mal géré", " ; ".join(ennuis))
    else:
        ok("route /api/console/key : doublon refusé sans « remplacer » (profil "
           "inchangé, rien marqué), remplacement atomique avec (l'autre → vide, "
           "un mark_dirty)")

    # (c) l'interface
    js = {f.name: f.read_text(encoding="utf-8")
          for f in sorted((HERE / "ui").glob("*.js"))}
    m = re.search(r"^async function poserRaccourciConsole\(.*?^\}",
                  js.get("core.js", ""), re.S | re.M)
    if not m:
        echec("poserRaccourciConsole introuvable dans ui/core.js")
        return
    hors = [n for n, c in js.items() if n != "core.js" and "/api/console/key" in c]
    dans_corps = m.group(0).count("/api/console/key")
    reste_core = "/api/console/key" in js["core.js"].replace(m.group(0), "")
    pas_via = [n for n in ("profils.js", "touches.js")
               if "poserRaccourciConsole(" not in js.get(n, "")]
    if hors or reste_core or dans_corps != 2 or pas_via:
        echec("un point de saisie contourne la confirmation de remplacement",
              f"appels directs hors de la fonction partagée : {hors}"
              f"{' + core.js' if reste_core else ''} ; appels dans la fonction : "
              f"{dans_corps} (attendu 2) ; points de saisie sans elle : {pas_via}")
        return
    node = shutil.which("node") or next(
        (c for c in ("/opt/homebrew/bin/node", "/usr/local/bin/node")
         if Path(c).exists()), None)
    if not node:
        note("node introuvable — poserRaccourciConsole non exécutée (audit statique seul)")
        ok("les deux champs de saisie passent par poserRaccourciConsole (audit statique)")
        return
    script = (m.group(0) + """
let appels, reponses, oui, alertes, confirms, profile;
function t(c, p) { return c + JSON.stringify(p || {}); }
async function api(chemin, corps) { appels.push(corps); return reponses.shift(); }
function confirm(msg) { confirms.push(msg); return oui; }
function alert(msg) { alertes.push(msg); }
async function cas(rep, o) {
  appels = []; reponses = rep; oui = o; confirms = []; alertes = [];
  profile = {console_keys: {Store: "s", Move: "m"}};
  const r = await poserRaccourciConsole("Move", " S ");
  return {r, appels, confirms: confirms.length, alertes: alertes.length,
          cles: profile.console_keys};
}
(async () => {
  const R = {};
  R.libre = await cas([{ok: true}], true);
  R.oui = await cas([{ok: false, conflit: "Store", raison: "x"}, {ok: true}], true);
  R.non = await cas([{ok: false, conflit: "Store", raison: "x"}], false);
  R.invalide = await cas([{ok: false, raison: "frappe invalide"}], true);
  R.norm = await cas([{ok: true, key: "minus"}], true);
  process.stdout.write(JSON.stringify(R));
})();
""")
    r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        echec("poserRaccourciConsole a planté dans node", r.stderr[:300])
        return
    R = json.loads(r.stdout)
    ennuis = []
    L, O, N, I = R["libre"], R["oui"], R["non"], R["invalide"]
    if not L["r"]["applique"] or len(L["appels"]) != 1 or L["confirms"]:
        ennuis.append(f"cas libre : {L}")
    if not (O["r"]["applique"] and O["r"]["autre"] == "Store" and len(O["appels"]) == 2
            and O["appels"][1].get("remplacer") is True and O["confirms"] == 1
            and O["cles"] == {"Store": "", "Move": "S"}):
        ennuis.append(f"cas « oui » : {O}")
    if not (N["r"]["applique"] is False and len(N["appels"]) == 1 and N["confirms"] == 1
            and N["cles"] == {"Store": "s", "Move": "m"}):
        ennuis.append(f"cas « non » : {N}")
    M = R["norm"]
    if not (M["r"]["applique"] and M["r"].get("valeur") == "minus"
            and M["cles"].get("Move") == "minus"):
        ennuis.append(f"cas frappe normalisée par le serveur : {M}")
    if I["r"]["applique"] or I["confirms"] or I["alertes"] != 1:
        ennuis.append(f"cas frappe invalide : {I}")
    if ennuis:
        echec("poserRaccourciConsole se comporte mal (node)", " ; ".join(ennuis))
    else:
        ok("interface : les deux champs passent par poserRaccourciConsole ; "
           "libre = 1 envoi, « oui » = renvoi avec remplacer + les deux tokens "
           "mis à jour, « non » = rien changé, frappe invalide = alerte (node)")


def test_raccourcis_uniques(wm, ui=None):
    section("17. Unicité des raccourcis console")
    if ui is not None:
        _controle_conflit_saisie(wm, ui)
    table = wm.CONSOLE_KEY_DEFAULTS
    par_frappe = {}
    for token, spec in table.items():
        if spec:
            par_frappe.setdefault(spec.lower(), []).append(token)
    doublons = {s: t for s, t in par_frappe.items() if len(t) > 1}
    if doublons:
        echec(f"{len(doublons)} frappe(s) partagée(s) par plusieurs touches",
              "\n".join(f"« {s} » → {', '.join(t)}  (MA3 ne peut pas deviner "
                        f"laquelle on veut)" for s, t in doublons.items()))
    else:
        ok(f"{len(par_frappe)} frappes distinctes, aucune partagée")

    # Go+ / Go- / Pause : GRANDES touches de MA3 (DEF_GO, DEF_GOBACK, DEF_PAUSE),
    # qui EXÉCUTENT sur l'executor sélectionné — pas les petites (GO, GOBACK,
    # PAUSE) qui n'entrent que le mot-clé dans la ligne de commande (constaté sur
    # un Mac réel). Go- ne peut pas être « Ctrl+Espace » : pris par macOS.
    pb = []
    for token, kc, frappe in (("Go+", "DEF_GO", "space"), ("Go-", "DEF_GOBACK", "Alt+b"),
                              ("Pause", "DEF_PAUSE", "Alt+space")):
        if wm.keycode_de(token) != kc:
            pb.append(f"{token} → {wm.keycode_de(token)} (attendu {kc})")
        if table.get(token) != frappe:
            pb.append(f"défaut de {token} = {table.get(token)!r} (attendu {frappe!r})")
    if any((table.get(t) or "").lower() == "ctrl+space" for t in ("Go+", "Go-", "Pause")):
        pb.append("un défaut utilise Ctrl+Espace (macOS l'intercepte)")
    # Migration : l'ancien défaut resté tel quel est corrigé ; un choix de l'utilisateur, jamais.
    m = wm.migrate_profile({"console_keys": {"Go+": "Ctrl+G", "Go-": "Ctrl+Alt+G",
                                             "Pause": "Ctrl+Shift+P"}})["console_keys"]
    if (m.get("Go+"), m.get("Go-"), m.get("Pause")) != ("space", "Alt+b", "Ctrl+Shift+P"):
        pb.append(f"migration : {m.get('Go+')!r}, {m.get('Go-')!r}, {m.get('Pause')!r}")
    m2 = wm.migrate_profile({"console_keys": {"Pause": "Ctrl+P"}})["console_keys"]
    if m2.get("Pause") != "Alt+space":
        pb.append(f"migration de Pause (ancien défaut Ctrl+P) : {m2.get('Pause')!r}")
    if pb:
        echec("Go+ / Go- / Pause : mauvaises touches de MA3", " ; ".join(pb))
    else:
        ok("Go+ / Go- / Pause : grandes touches de MA3 (DEF_GO, DEF_GOBACK, DEF_PAUSE ; "
           "space, Alt+b, Alt+space), anciens défauts migrés, choix utilisateur intact")

    # Comparaison à la table réelle de MA3 — informative, jamais bloquante.
    ma3, fichier = _raccourcis_ma3()
    if not ma3:
        note("aucune table de raccourcis MA3 active sur cette machine "
             "— comparaison sautée")
        return
    def _norm(s):
        return (s or "").replace("+", "").replace(" ", "").lower()

    ecarts, connus, compares = [], [], 0
    for token, spec in table.items():
        ref = ma3.get(wm.keycode_de(token))
        if ref is None or not spec:
            continue
        compares += 1
        if _norm(ref) != _norm(spec):
            ligne = f"{token} : app « {spec} » / MA3 « {ref} »"
            # L'écart n'est « assumé » que tant que la touche vaut la valeur
            # documentée — sinon c'est un choix de l'utilisateur, à signaler.
            (connus if wm.ecart_assume(token, spec) else ecarts).append(ligne)
    if ecarts:
        note(f"{len(ecarts)}/{compares} écart(s) NON documenté(s) avec "
             f"{fichier} : " + " · ".join(ecarts) +
             "  — vérifier sur la console AVANT de « corriger » : la table ne "
             "liste qu'une liaison, MA3 en accepte d'autres")
    else:
        ok(f"{compares} raccourcis conformes à {fichier} "
           f"({len(connus)} écart(s) assumé(s))")


# ── L'app écrit son fichier de raccourcis ET applique dans MA3 ───────────────
#
#   • ne PAS réécrire quand MA3 est déjà d'accord (sinon le fichier est
#     réécrit à chaque clic — et la première version le faisait, à cause
#     d'une comparaison sensible à la casse : « S » ≠ « s ») ;
#   • ne PAS accumuler de copies dans le dossier de MA3 ;
#   • ne PAS toucher aux 33 touches que l'app ne gère pas (pavé numérique,
#     touches X, écrans onPC) — les écraser effacerait des réglages qu'elle
#     n'a jamais vus.
#
# Le contrôle travaille sur une COPIE du dossier : il ne touche jamais à la
# vraie configuration de grandMA3.

def _norm_spec(s):
    return "+".join(p.strip().lower() for p in str(s or "").split("+") if p.strip())


def test_shcuts(wv, wm):
    section("19. Envoi des raccourcis vers MA3")
    import shutil
    reel = Path.home() / ("MALightingTechnology/gma3_library/userprofiles"
                          "/keyboardshortcuts")
    sources = sorted(reel.glob("*.xml")) if reel.is_dir() else []
    if not sources:
        note("aucune table de raccourcis MA3 sur cette machine — contrôle sauté")
        return

    bac = Path(tempfile.mkdtemp(prefix="wingshcuts-"))
    # Bac SÉPARÉ pour le settings.json de test : `bac` sert de MA3_SHCUTS_DIR
    # et le contrôle (c) plus bas vérifie que RIEN ne s'y accumule au-delà des
    # fichiers copiés depuis `sources` — y déposer aussi settings.json le
    # ferait échouer pour une raison qui n'a rien à voir avec ce qu'il vérifie.
    bac_settings = Path(tempfile.mkdtemp(prefix="wingsettings-"))
    envoyes = []

    class _OSCespion:
        def send_message(self, addr, valeur):
            envoyes.append(valeur)

    import wing_reglages as wr
    sauve = (wv.MA3_SHCUTS_DIR, etat.E.OSC, json.loads(json.dumps(etat.E.PROFILE)),
             wv.ma3_etat, wr.SETTINGS_FILE, etat.E.SETTINGS.get("shcuts_horodate"))
    try:
        for f in sources:
            shutil.copy2(f, bac / f.name)
        wv.MA3_SHCUTS_DIR, etat.E.OSC = bac, _OSCespion()
        # ⚠️ REDIRIGÉ DÈS ICI, avant le premier appel à shcuts_envoyer() :
        # _marquer_shcuts_envoyes() (appelée à CHAQUE succès, y compris (a) et
        # (b) plus bas) écrit sinon dans le VRAI settings.json de cette
        # machine — vécu une fois pendant ce développement (valeur de test
        # retrouvée dans le settings.json réel, lu par un serveur en marche).
        wr.SETTINGS_FILE = bac_settings / "settings.json"
        # ⚠️ SONDE NEUTRALISÉE. Elle lit le VRAI MA3 ; ces contrôles-ci portent
        # sur la logique de fichier, dans un bac à sable. Sans ce leurre, la
        # console réelle contredisait la copie et le test échouait pour une
        # raison qui n'a rien à voir avec ce qu'il vérifie (« un 2e envoi
        # réécrit alors que MA3 est déjà d'accord »).
        # La vérification PAR la sonde est contrôlée juste après, avec une
        # sonde simulée dont on maîtrise le contenu.
        wv.ma3_etat = lambda: {"actif": False}

        cible = bac / f"{wv.MA3_SHCUTS_NOM}.xml"
        if not cible.exists():
            note(f"{cible.name} absent — l'app partira du gabarit d'origine")
        avant = cible.read_bytes() if cible.exists() else None
        # ⚠️ On passe par le parseur RÉEL : lui seul rend TOUTES les valeurs
        # d'un KeyCode (OOPS en a deux) et ignore les entrées d'executor.
        # Une regex maison ici testerait autre chose que ce qui tourne.
        toutes = lambda t: {k: " / ".join(v)
                            for k, v in wv._shcuts_par_touche(t).items()}
        orig = toutes(avant.decode("utf-8")) if avant else {}

        # Frappe LIBRE pour l'essai : en prendre une au hasard tombe sur une
        # collision (« F7 » appartient à X7) et le test se mordrait la queue.
        occupees = {p.strip().lower()
                    for v in orig.values() for p in v.split(" / ")}
        libres = [f"Ctrl+Alt+Shift+F{i}" for i in range(1, 13)
                  if f"ctrl+alt+shift+f{i}" not in occupees]
        if len(libres) < 2:
            note("pas assez de frappes libres — essais d'écriture sautés")
            return
        libre, libre2 = libres[0], libres[1]
        libre3 = libres[2] if len(libres) > 2 else None

        # a) déjà d'accord → aucune écriture, aucun envoi
        wv.shcuts_envoyer()                       # met à niveau une 1re fois
        envoyes.clear()
        apres1 = cible.read_bytes()
        r = wv.shcuts_envoyer()
        if not r.get("inchange"):
            echec("un 2e envoi réécrit alors que MA3 est déjà d'accord",
                  f"modifiés : {r.get('modifies')}")
        elif envoyes:
            echec("un 2e envoi parle à MA3 pour rien", str(envoyes))
        elif cible.read_bytes() != apres1:
            echec("un 2e envoi modifie le fichier alors que rien n'a changé")
        else:
            ok("rien n'est réécrit ni envoyé quand MA3 est déjà d'accord")

        # b) une vraie modification passe, et elle SEULE
        depart = toutes(cible.read_text(encoding="utf-8"))
        etat.E.PROFILE.setdefault("console_keys", {})["Store"] = libre
        envoyes.clear()
        r = wv.shcuts_envoyer()
        final = toutes(cible.read_text(encoding="utf-8"))
        bouges = [k for k in depart if depart.get(k) != final.get(k)]
        geres = {wm.keycode_de(t) for t, s in wm.CONSOLE_KEY_DEFAULTS.items() if s}
        hors = [k for k in bouges if k not in geres]
        if hors:
            echec(f"{len(hors)} touche(s) NON gérée(s) par l'app ont été "
                  f"modifiées", ", ".join(hors))
        elif "STORE" not in bouges:
            echec("la modification demandée n'a pas été écrite",
                  f"bougées : {bouges}")
        elif len(envoyes) != 1:
            echec("l'import n'a pas été demandé exactement une fois", str(envoyes))
        else:
            ok(f"seules les touches gérées bougent ({len(bouges)} : "
               f"{', '.join(bouges)})")

        # b-bis) UN ÉCART ASSUMÉ QUE L'UTILISATEUR MODIFIE DOIT PARTIR.
        #
        # 🐛 Signalé. « Assign » figurait dans ECARTS_ASSUMES ; remplacé par
        # Ctrl+Alt+B puis « Envoyer les raccourcis »… et rien n'est parti,
        # pendant que le
        # bouton affichait « MA3 est déjà d'accord ». Le réglage était avalé
        # en silence ET le message était faux.
        # L'exclusion suit désormais la VALEUR : dès qu'elle change, c'est le
        # choix de l'utilisateur qui gagne.
        for token, (valeur, _) in wm.ECARTS_ASSUMES.items():
            kc = wm.keycode_de(token)
            if kc not in toutes(cible.read_text(encoding="utf-8")):
                continue
            etat.E.PROFILE["console_keys"][token] = "Ctrl+Alt+F9"
            e = wv.shcuts_etat()
            vus = [x["touche"] for x in e["ecarts"]]
            if kc not in vus:
                echec(f"« {token} » modifié par l'utilisateur n'est PAS "
                      f"détecté comme écart",
                      f"il reste traité comme assumé alors qu'il ne vaut plus "
                      f"« {valeur} » — réglage avalé en silence")
            else:
                envoyes.clear()
                wv.shcuts_envoyer()
                final2 = toutes(cible.read_text(encoding="utf-8"))
                if _norm_spec(final2.get(kc)) != _norm_spec("Ctrl+Alt+F9"):
                    echec(f"« {token} » modifié n'a pas été écrit dans MA3",
                          f"fichier : {final2.get(kc)}")
                else:
                    ok(f"« {token} » modifié par l'utilisateur est bien envoyé")
            etat.E.PROFILE["console_keys"][token] = valeur
            wv.shcuts_envoyer()

        # b-ter) COLLISION : une frappe déjà prise par une AUTRE touche de MA3
        # ne doit PAS être écrite.
        #
        # 🐛 Vécu : « Assign » mis sur Ctrl+Alt+F en croyant la combinaison
        # libre — SELFIX l'avait déjà. MA3 a affiché
        # SelectFixtures à la place d'Assign, sans un mot. Deux touches sur la
        # même frappe : la console ne peut pas deviner laquelle on veut.
        table_ma3 = toutes(cible.read_text(encoding="utf-8"))
        pris = {v: k for k, v in table_ma3.items() if v}
        if pris:
            frappe, proprio = next(iter(pris.items()))
            victime = next((t for t in wm.CONSOLE_KEY_DEFAULTS
                            if wm.keycode_de(t) in table_ma3
                            and wm.keycode_de(t) != proprio), None)
            if victime:
                garde = cible.read_bytes()
                etat.E.PROFILE["console_keys"][victime] = frappe
                e = wv.shcuts_etat()
                envoyes.clear()
                r = wv.shcuts_envoyer()
                if not e.get("collisions"):
                    echec(f"collision non détectée : « {victime} » sur "
                          f"« {frappe} », déjà pris par {proprio}")
                elif r.get("ok") or envoyes:
                    echec("une frappe en collision a quand même été envoyée",
                          f"{victime} → {frappe} (déjà à {proprio})")
                elif cible.read_bytes() != garde:
                    echec("le fichier a été modifié malgré la collision")
                else:
                    ok(f"une frappe déjà prise ({frappe} → {proprio}) est "
                       f"refusée, fichier intact")
                del etat.E.PROFILE["console_keys"][victime]

        # b-quater) ORTHOGRAPHE DE MA3. Une frappe juste mais mal capitalisée
        # doit être corrigée, pas déclarée conforme.
        #
        # 🐛 Vécu : « Update » mis sur « n » ; l'app a écrit
        # `Shortcut="n"` alors que MA3 note ses lettres en MAJUSCULE, et la
        # touche est restée sans effet dans la console — tout en tapant bien
        # « n » quand les raccourcis étaient désactivés. Pire : la comparaison
        # insensible à la casse déclarait ensuite le fichier conforme, donc la
        # faute s'installait à demeure.
        vocab = wv._shcuts_vocabulaire(cible.read_text(encoding="utf-8"))
        cas = [("n", "N"), ("ctrl+alt+b", "Ctrl+Alt+B"), ("pageup", "PageUp")]
        faux = [f"« {s} » → « {wv._shcut_style_ma3(s, vocab)} » "
                f"(attendu « {att} »)"
                for s, att in cas if wv._shcut_style_ma3(s, vocab) != att]
        # Ponctuation seule → nom de touche MA3 (MA3 refuse « - » : « Illegal
        # value »), jamais de frappe vide, frappes à modificateur inchangées.
        cas_p = [("-", "Minus"), ("minus", "Minus"), (".", "Period"),
                 ("/", "Slash"), (",", "Comma"), ("=", "Equal"),
                 ("[", "LeftBracket"), ("]", "RightBracket"), ("+", "+"),
                 ("Ctrl+Z", "Ctrl+Z"), ("Ctrl+M", "Ctrl+M")]
        faux += [f"« {s} » → « {wv._shcut_style_ma3(s, vocab)} » "
                 f"(attendu « {att} »)"
                 for s, att in cas_p if wv._shcut_style_ma3(s, vocab) != att]
        vides = [s for s in "-./,=[];'`+nS" if not wv._shcut_style_ma3(s, vocab)]
        if vides:
            faux.append(f"frappe vide envoyée pour {vides}")
        if faux:
            echec("l'orthographe de MA3 n'est pas respectée", "\n".join(faux))
        else:
            ok("les frappes sont écrites dans l'orthographe de MA3 "
               "(n → N, pageup → PageUp, « - » → Minus, « . » → Period, jamais vide)")

        # b-quinquies) LA COMMANDE ENVOYÉE À MA3.
        #
        # ❌ `Import KeyboardShortcut Library "…"` a été RÉFUTÉE sur console :
        # envoyée cinq fois, jamais appliquée — la touche ne
        # répondait qu'après un Import fait à la main dans le menu de MA3.
        # ✅ `Set KeyboardShortcut <n> Property "Shortcut" "<v>"` s'applique
        # immédiatement, avec <n> = position dans le fichier (confirmé par
        # `List KeyboardShortcut` : 120 ASSIGN, 122 UPDATE, 123 STORE).
        envoyes.clear()
        etat.E.PROFILE["console_keys"]["Update"] = libre2
        wv.shcuts_envoyer()
        time.sleep(0.6)                       # les envois sont espacés
        if any("Import" in c for c in envoyes):
            echec("l'app envoie encore la commande Import, réfutée sur console",
                  str(envoyes))
        elif not any(c.startswith("Set KeyboardShortcut ") for c in envoyes):
            echec("aucune commande « Set KeyboardShortcut » envoyée",
                  str(envoyes))
        else:
            # Le numéro doit correspondre à la position réelle dans le fichier.
            cmd = next(c for c in envoyes if c.startswith("Set KeyboardShortcut"))
            no = int(cmd.split()[2])
            entrees = wv._shcuts_entrees(cible.read_text(encoding="utf-8"),
                                         executors=True)
            reel = entrees[no - 1][1] if 0 < no <= len(entrees) else "?"
            if reel != "UPDATE":
                echec(f"le n° envoyé ne désigne pas la bonne touche",
                      f"« {cmd} » → position {no} = {reel}, attendu UPDATE")
            else:
                ok(f"commande immédiate correcte : n°{no} = UPDATE")

        # c) rien ne s'accumule dans le dossier
        noms = sorted(p.name for p in bac.iterdir())
        parasites = [n for n in noms if n.endswith((".part", ".tmp"))
                     or n not in {f.name for f in sources}]
        if parasites:
            echec("des fichiers s'accumulent dans le dossier de MA3",
                  ", ".join(parasites))
        else:
            ok(f"aucune copie créée ({len(noms)} fichier(s), comme au départ)")

        # d) le compte des touches ne change pas
        if len(final) != len(depart):
            echec("le nombre de raccourcis a changé",
                  f"{len(depart)} → {len(final)}")
        else:
            ok(f"les {len(final)} raccourcis de MA3 sont tous conservés")

        # e) HORODATAGE DU DERNIER ENVOI RÉUSSI (SETTINGS["shcuts_horodate"]).
        #
        # Persisté par _marquer_shcuts_envoyes() (wing_raccourcis.py), appelée
        # aux DEUX points de succès de shcuts_envoyer() — « déjà d'accord »
        # ET « vraiment envoyé » — voir docs/KEYBOARD_MAPPING.md. SETTINGS_FILE
        # est déjà redirigé vers le bac de test depuis le tout début de cette
        # fonction (voir plus haut) : (a), (b) et (b-quinquies) ont donc déjà
        # écrit un horodate dedans, sans jamais toucher au vrai settings.json.
        import wing_raccourcis as wraccourcis
        if libre3 is None:
            note("pas de 3e frappe libre — contrôle de l'horodatage sauté")
        else:
            etat.E.SETTINGS["shcuts_horodate"] = None
            avant_h = etat.E.SETTINGS.get("shcuts_horodate")
            r_inchange = wv.shcuts_envoyer()  # déjà à jour depuis (a)/(b-quinquies)
            apres_h1 = etat.E.SETTINGS.get("shcuts_horodate")
            if not r_inchange.get("inchange") or not apres_h1:
                echec("l'horodatage n'est pas posé sur un envoi « déjà à jour »",
                      f"avant={avant_h} après={apres_h1} r={r_inchange}")
            elif not wr.SETTINGS_FILE.is_file():
                echec("shcuts_envoyer() n'a pas persisté l'horodatage sur disque",
                      str(wr.SETTINGS_FILE))
            else:
                # Frappe INÉDITE (libre3, jamais utilisée plus haut) : réutiliser
                # libre2 ici entrerait en collision avec « Update », déjà réglé
                # dessus par (b-quinquies) — shcuts_envoyer() refuserait
                # d'écrire, et ce contrôle mesurerait une fausse panne.
                time.sleep(0.01)
                etat.E.PROFILE["console_keys"]["Store"] = libre3
                r_reel = wv.shcuts_envoyer()
                apres_h2 = etat.E.SETTINGS.get("shcuts_horodate")
                if r_reel.get("inchange") or not apres_h2 or apres_h2 <= apres_h1:
                    echec("l'horodatage n'avance pas sur un envoi RÉEL",
                          f"après (a jour)={apres_h1} après (envoi)={apres_h2} "
                          f"r={r_reel}")
                else:
                    # RÉINJECTION ROUGE : sans _marquer_shcuts_envoyes(), ce
                    # contrôle doit échouer — sinon il ne prouve rien.
                    sauve_marquer = wraccourcis._marquer_shcuts_envoyes
                    wraccourcis._marquer_shcuts_envoyes = lambda: None
                    try:
                        time.sleep(0.01)
                        etat.E.PROFILE["console_keys"]["Store"] = libre
                        wv.shcuts_envoyer()
                        apres_h3 = etat.E.SETTINGS.get("shcuts_horodate")
                        if apres_h3 != apres_h2:
                            echec("réinjection ratée : l'horodate avance encore "
                                  "sans _marquer_shcuts_envoyes() — ce contrôle "
                                  "ne prouverait rien", f"{apres_h2} → {apres_h3}")
                        else:
                            ok("horodatage du dernier envoi persisté (SETTINGS + "
                               "disque), avance à chaque succès ; réinjection "
                               "(marquage neutralisé) le fige bien")
                    finally:
                        wraccourcis._marquer_shcuts_envoyes = sauve_marquer
        # ── Le vocabulaire des noms de touches vient du fichier D'ORIGINE de MA3,
        #    jamais de WingBridge.xml (que l'app écrit). Vécu sur l'Asus : « - » écrit
        #    à la place de « Minus » (n°136) dans NOTRE fichier a fait oublier
        #    « Minus » ; l'app a alors envoyé « minus » → MA3 « Illegal value ».
        _modele = ('<KeyboardShortcuts>\n'
                   '<KeyboardShortcut KeyCode="MINUS" Shortcut="%s"/>\n'
                   '<KeyboardShortcut KeyCode="MINUS" Shortcut="kpSubtract"/>\n'
                   '</KeyboardShortcuts>\n')
        bac_v = Path(tempfile.mkdtemp(prefix="wb_vocab_"))
        sauve_dir = wv.MA3_SHCUTS_DIR
        try:
            wv.MA3_SHCUTS_DIR = bac_v
            (bac_v / f"{wraccourcis.MA3_SHCUTS_ORIGINE}.xml").write_text(_modele % "Minus", encoding="utf-8")
            (bac_v / f"{wraccourcis.MA3_SHCUTS_NOM}.xml").write_text(_modele % "-", encoding="utf-8")
            texte_notre = (bac_v / f"{wraccourcis.MA3_SHCUTS_NOM}.xml").read_text(encoding="utf-8")
            v = wraccourcis._shcuts_vocab_depuis_ma3(texte_notre)
            res = wraccourcis._shcut_style_ma3("minus", v)
            if res != "Minus":
                echec("le vocabulaire apprend de notre propre fichier : « minus » part en "
                      "minuscules alors que MA3 dit « Minus » (Illegal value)",
                      f"_shcut_style_ma3('minus') = {res!r}")
            else:
                ok("vocabulaire des noms de touches appris du fichier d'ORIGINE de MA3 : "
                   "« minus » part en « Minus » même si WingBridge.xml a perdu « Minus »")
        finally:
            wv.MA3_SHCUTS_DIR = sauve_dir
            shutil.rmtree(bac_v, ignore_errors=True)
    except Exception as e:
        echec("le contrôle des raccourcis a levé une exception",
              f"{type(e).__name__}: {e}")
    finally:
        wv.MA3_SHCUTS_DIR, etat.E.OSC = sauve[0], sauve[1]
        etat.E.PROFILE.clear()
        etat.E.PROFILE.update(sauve[2])
        wv.ma3_etat = sauve[3]
        wr.SETTINGS_FILE = sauve[4]
        etat.E.SETTINGS["shcuts_horodate"] = sauve[5]
        shutil.rmtree(bac, ignore_errors=True)


# ── La sonde MA3 confirme (ou dément) ce qu'on a envoyé ───────────────────────
#
# 🎯 Besoin : « faisons confirmation honnête, je veux de la
# sûreté ». Jusque-là l'app relisait SON PROPRE fichier pour annoncer le
# succès — MA3 fermé, elle disait la même chose. La sonde tourne DANS la
# console : elle seule prouve quelque chose.
#
# Ce contrôle simule une sonde et vérifie les deux verdicts, car c'est le
# DÉMENTI qui a de la valeur : un outil de vérification qui ne sait que dire
# « tout va bien » ne vérifie rien.

def test_shcuts_sonde(wv, wm):
    section("20. Confirmation par la sonde MA3")
    import shutil
    # 🐛 Côté interface : `shcutsEnvoyer()` ne doit PAS conclure à l'échec au
    # premier `non_applique` vu pendant l'attente (MA3 applique les touches
    # espacées de 0,15 s, la sonde relit ensuite) — sinon un « ⛔ MA3 n'a pas
    # appliqué » périmé reste affiché pour un envoi qui a pris.
    js = (Path(__file__).parent / "ui" / "touches.js").read_text(encoding="utf-8")
    debut = js.find("async function shcutsEnvoyer(")
    fin = js.find("\n}\n", debut)
    corps = js[debut:fin] if debut >= 0 and fin > debut else ""
    if not corps:
        echec("shcutsEnvoyer() introuvable dans ui/touches.js")
    elif re.search(r"non_applique[^\n]*\)\.length\)\s*\{[^}]*return", corps):
        echec("shcutsEnvoyer() abandonne dès le 1er « non_applique » vu",
              "un retard normal de MA3 est pris pour un échec définitif")
    else:
        ok("shcutsEnvoyer() attend la fin du délai avant d'affirmer que MA3 "
           "n'a pas appliqué")
    reel = Path.home() / ("MALightingTechnology/gma3_library/userprofiles"
                          "/keyboardshortcuts")
    sources = sorted(reel.glob("*.xml")) if reel.is_dir() else []
    if not sources:
        note("aucune table de raccourcis MA3 — contrôle sauté")
        return
    bac = Path(tempfile.mkdtemp(prefix="wingsonde-"))
    sauve = (wv.MA3_SHCUTS_DIR, wv.ma3_etat, json.loads(json.dumps(etat.E.PROFILE)))
    try:
        for f in sources:
            shutil.copy2(f, bac / f.name)
        wv.MA3_SHCUTS_DIR = bac
        cible = bac / f"{wv.MA3_SHCUTS_NOM}.xml"
        if not cible.exists():
            note(f"{cible.name} absent — contrôle sauté")
            return
        entrees = wv._shcuts_entrees(cible.read_text(encoding="utf-8"),
                                     executors=True)

        def sonde(frappes):
            """Sonde simulée : une entrée par position, comme la vraie."""
            return lambda: {"actif": True, "page": None, "executors": [],
                            "raccourcis": [{"no": i + 1, "frappe": f}
                                           for i, f in enumerate(frappes)],
                            "raccourcis_via": "simulée"}

        # a) MA3 tient exactement ce que dit le fichier → tout est confirmé
        wv.ma3_etat = sonde([sc or "" for _, _, sc in entrees])
        d = wv.shcuts_etat()
        if not d.get("sonde"):
            echec("la sonde n'est pas exploitée", str(d.get("sonde_via")))
        elif d.get("non_applique"):
            echec("un désaccord est signalé alors que MA3 est identique",
                  str(d["non_applique"]))
        elif not d.get("confirmes"):
            echec("aucune touche confirmée alors que tout correspond")
        else:
            ok(f"{d['confirmes']} touches confirmées dans MA3")

        # b) LE CAS QUI COMPTE : MA3 n'a PAS appliqué. Le fichier est correct,
        # la console tient l'ancienne valeur — exactement la panne de la
        # commande « Import », qui écrivait sans que MA3 relise.
        i_up = next((i for i, (_, kc, _) in enumerate(entrees)
                     if kc == "UPDATE"), None)
        if i_up is None:
            note("UPDATE absent du fichier — démenti non testé")
        else:
            frappes = [sc or "" for _, _, sc in entrees]
            frappes[i_up] = "Ctrl+Alt+Shift+F12"      # MA3 tient autre chose
            wv.ma3_etat = sonde(frappes)
            d = wv.shcuts_etat()
            vus = [x["touche"] for x in d.get("non_applique", [])]
            if "UPDATE" not in vus:
                echec("un raccourci NON appliqué par MA3 n'est pas détecté",
                      f"la console tient « Ctrl+Alt+Shift+F12 », le fichier "
                      f"autre chose — non_applique = {d.get('non_applique')}")
            elif d.get("a_jour"):
                echec("« à jour » annoncé alors que MA3 n'a pas appliqué")
            else:
                ok("un raccourci non appliqué par MA3 est démenti")

            # b-ter) 🐛 MA3 a VIDÉ un raccourci (aucune frappe). Constaté sur un Mac
            # réel : DEF_GO (Space) vidé après un envoi voisin ; l'app disait
            # « à jour » et ne le restaurait pas, car une entrée sans frappe était
            # ignorée par la jointure avec la sonde.
            i_go = next((i for i, (_, kc, _) in enumerate(entrees) if kc == "DEF_GO"), None)
            if i_go is None:
                note("DEF_GO absent du fichier — raccourci vidé non testé")
            else:
                frappes_v = [sc or "" for _, _, sc in entrees]
                frappes_v[i_go] = ""                 # MA3 ne tient plus rien
                wv.ma3_etat = sonde(frappes_v)
                dv = wv.shcuts_etat()
                vus_v = [x["touche"] for x in dv.get("non_applique", [])]
                if "DEF_GO" not in vus_v:
                    echec("un raccourci VIDÉ par MA3 n'est pas détecté",
                          f"non_applique = {dv.get('non_applique')}")
                elif dv.get("a_jour"):
                    echec("« à jour » annoncé alors que MA3 a perdu un raccourci")
                else:
                    ok("un raccourci vidé par MA3 est démenti (et sera ré-émis)")
                # Résumé borné pour /api/status (carton + pastille) : MA3 tient tout → à jour ;
                # DEF_GO vidé → à renvoyer ≥ 1 ; sonde absente → non vérifiable.
                import wing_raccourcis as _wr
                resume = []
                for cas_r, st in (("conforme", sonde([sc or "" for _, _, sc in entrees])),
                                  ("vidé", sonde(frappes_v)),
                                  ("sans sonde", lambda: {"actif": False})):
                    wv.ma3_etat = st
                    _wr._RESUME["v"] = None            # ignorer le cache de 3 s
                    resume.append((cas_r, _wr.shcuts_resume()))
                _wr._RESUME["v"] = None
                (_, rc), (_, rv), (_, rs) = resume
                if not (rc["verifiable"] and rc["a_jour"] and rc["a_renvoyer"] == 0) \
                        or not (rv["verifiable"] and not rv["a_jour"] and rv["a_renvoyer"] >= 1) \
                        or rs["verifiable"]:
                    echec("shcuts_resume (pastille / carton) incohérent", str(resume))
                else:
                    ok("shcuts_resume : conforme → à jour ; raccourci vidé → à renvoyer ; "
                       "sans sonde → non vérifiable")
                # Renvoi AUTOMATIQUE : grandMA3 retrouve ses raccourcis par défaut à chaque
                # lancement (Go- redevenu Ctrl+Space sous Windows). Seulement bridge
                # démarré + plugin qui répond + écart ; jamais en boucle.
                import wing_raccourcis as _wr2
                appels, envoyer_orig = [], _wr2.shcuts_envoyer
                mode_orig = etat.E.STATE["mode"]
                auto_orig = etat.E.SETTINGS.get("shcuts_auto")
                try:
                    _wr2.shcuts_envoyer = lambda force=False: appels.append(1) or {"ok": True}
                    res = {}
                    for cas_a, mode, auto, st, delai in (
                            ("bridge + écart", "bridge", True, sonde(frappes_v), 0),
                            ("bridge arrêté", "idle", True, sonde(frappes_v), 0),
                            ("réglage coupé", "bridge", False, sonde(frappes_v), 0),
                            ("conforme", "bridge", True, sonde([sc or "" for _, _, sc in entrees]), 0)):
                        _wr2._AUTO["essais"] = []
                        etat.E.STATE["mode"] = mode
                        etat.E.SETTINGS["shcuts_auto"] = auto
                        wv.ma3_etat = st
                        _wr2._RESUME["v"] = None
                        n0 = len(appels)
                        _wr2.shcuts_auto_tick(maintenant=1000.0)
                        res[cas_a] = len(appels) - n0
                    # limites : pas deux fois à moins de 20 s, pas plus de 3 par fenêtre
                    _wr2._AUTO["essais"] = []
                    etat.E.STATE["mode"], etat.E.SETTINGS["shcuts_auto"] = "bridge", True
                    wv.ma3_etat = sonde(frappes_v)
                    n1 = len(appels)
                    for t_ in (2000.0, 2005.0, 2030.0, 2060.0, 2090.0):
                        _wr2._RESUME["v"] = None
                        _wr2.shcuts_auto_tick(maintenant=t_)
                    cadence = len(appels) - n1
                    if res != {"bridge + écart": 1, "bridge arrêté": 0, "réglage coupé": 0, "conforme": 0} \
                            or cadence != 3:
                        echec("renvoi automatique des raccourcis incorrect",
                              f"{res} ; 5 ticks espacés → {cadence} envois (attendu 3 : pause 20 s, max 3)")
                    else:
                        ok("renvoi automatique : seulement bridge démarré + plugin + écart ; "
                           "pas si coupé / conforme ; pas deux fois en 20 s, 3 au plus par fenêtre")
                finally:
                    _wr2.shcuts_envoyer = envoyer_orig
                    _wr2._AUTO["essais"] = []
                    etat.E.STATE["mode"] = mode_orig
                    if auto_orig is None:
                        etat.E.SETTINGS.pop("shcuts_auto", None)
                    else:
                        etat.E.SETTINGS["shcuts_auto"] = auto_orig
                wv.ma3_etat = sonde(frappes)       # b-bis repart de la sonde du cas (b)

            # b-bis) 🐛 LE MÊME CAS, CÔTÉ ENVOI. Constaté en test réel sur
            # l'app buildée : le fichier est déjà bon, la console tient
            # autre chose (touches déréglées dans MA3) —
            # `a_jour` est faux, mais l'envoi ne calculait « quoi envoyer »
            # que d'après le FICHIER : 0 commande partie, `ok` renvoyé, et
            # l'étape D du wizard annonçait « Raccourcis envoyés ». Détecter
            # ne suffit pas : l'envoi doit AGIR sur ce que la sonde démentit.
            import time
            import wing_reglages as wr
            envoyes = []

            class _OSCespion:
                def send_message(self, addr, valeur):
                    envoyes.append(valeur)

            bac_settings = Path(tempfile.mkdtemp(prefix="wingsettings-"))
            sauve_env = (etat.E.OSC, wr.SETTINGS_FILE,
                         etat.E.SETTINGS.get("shcuts_horodate"))
            try:
                etat.E.OSC = _OSCespion()
                wr.SETTINGS_FILE = bac_settings / "settings.json"
                r = wv.shcuts_envoyer()
                time.sleep(0.4)      # les commandes partent en Timer espacés
                attendu = f'Set KeyboardShortcut {i_up + 1} Property "Shortcut"'
                if r.get("inchange") or not r.get("ok"):
                    echec("l'envoi ne réagit pas à un raccourci non appliqué "
                          "par MA3", str({k: r.get(k) for k in
                                          ("ok", "inchange", "erreur")}))
                elif not any("Ctrl+Alt+Shift+F12" in f and f.startswith("UPDATE")
                             for f in (r.get("modifies") or [])):
                    echec("le journal d'envoi montre l'ancienne valeur du FICHIER, pas celle que MA3 tient",
                          f"modifies = {r.get('modifies')}")
                elif not any(c.startswith(attendu) for c in envoyes):
                    echec("« envoyé » renvoyé mais AUCUNE commande Set pour la "
                          "touche que MA3 n'a pas appliquée",
                          f"attendu « {attendu} … », parti : {envoyes}")
                else:
                    ok("l'envoi ré-émet la touche que la sonde démentit "
                       "(fichier déjà bon, MA3 en retard)")
            finally:
                etat.E.OSC, wr.SETTINGS_FILE = sauve_env[0], sauve_env[1]
                etat.E.SETTINGS["shcuts_horodate"] = sauve_env[2]
                shutil.rmtree(bac_settings, ignore_errors=True)

        # c) GARDE-FOU : listes de longueurs différentes → aucune jointure.
        # Comparer par position deux listes décalées comparerait des touches
        # sans rapport : pire que pas de vérification.
        wv.ma3_etat = sonde([sc or "" for _, _, sc in entrees][:-3])
        d = wv.shcuts_etat()
        if d.get("sonde"):
            echec("la jointure se fait malgré des listes de tailles "
                  "différentes", f"{len(entrees)} vs {len(entrees) - 3}")
        else:
            ok("des listes désynchronisées coupent la vérification "
               "au lieu de comparer n'importe quoi")
    except Exception as e:
        echec("le contrôle de la sonde a levé une exception",
              f"{type(e).__name__}: {e}")
    finally:
        wv.MA3_SHCUTS_DIR, wv.ma3_etat = sauve[0], sauve[1]
        etat.E.PROFILE.clear()
        etat.E.PROFILE.update(sauve[2])
        shutil.rmtree(bac, ignore_errors=True)


def test_appui_long_universel(ui):
    """Toute touche console relaie sa VRAIE durée d'appui, sans réglage.

    🔑 Exigence : « je veux que tout soit implémenté par défaut pour ne pas
    avoir à cocher de case appui long ». Le principe était
    déjà écrit dans le projet : le maintien est NATIF côté MA3 (Clear maintenu
    = ClearAll). On relaie la durée, MA3 décide.

    Ce contrôle vérifie les trois propriétés qui comptent :
      1. un appui enfonce la touche (`hold_down`), il ne la tape pas ;
      2. le relâchement la relâche (`hold_up`), avec le MÊME spec ;
      3. ça vaut pour n'importe quelle touche, sans réglage préalable.

    ⚠️ Et surtout : l'appariement se fait par **bouton physique**. Si le profil
    change entre l'appui et le relâchement, on doit relâcher ce qu'on a
    réellement enfoncé — sinon une touche reste bloquée dans MA3, ce qui est
    bien pire qu'une frappe manquée. C'est la leçon du bug « appui et
    relâchement ont divergé ».
    """
    section("31. Appui long : toutes les touches, sans réglage")
    file, vrai = [], ui.KEYQ if hasattr(ui, "KEYQ") else None
    sauve_profil = json.loads(json.dumps(etat.E.PROFILE))
    envois = []
    memo = {k: getattr(ui, k) for k in ("enqueue_key", "enqueue_key_down",
                                        "enqueue_key_up")}
    try:
        ui.enqueue_key      = lambda spec: envois.append(("tap", spec)) or True
        ui.enqueue_key_down = lambda spec: envois.append(("down", spec)) or True
        ui.enqueue_key_up   = lambda spec: envois.append(("up", spec)) or True
        etat.E.MAINTIENS.clear()

        btn = 0x21
        etat.E.PROFILE["buttons"][f"0x{btn:02x}"] = "Clear"
        etat.E.PROFILE["console_keys"]["Clear"] = "c"
        ui.console_helper_alive = lambda: True

        ui.handle_button_bridge(btn)
        ui.handle_button_release(btn)

        ennuis = []
        if ("tap", "c") in envois:
            ennuis.append("la touche a été TAPÉE au lieu d'être enfoncée "
                          "(la durée d'appui n'est plus relayée)")
        if ("down", "c") not in envois:
            ennuis.append("aucun enfoncement à l'appui")
        if ("up", "c") not in envois:
            ennuis.append("aucun relâchement — la touche resterait bloquée dans MA3")
        if envois and envois[0][0] != "down":
            ennuis.append(f"le 1er envoi est « {envois[0][0]} », attendu « down »")
        if etat.E.MAINTIENS:
            ennuis.append(f"maintien non purgé après relâchement : {etat.E.MAINTIENS}")

        # Le profil change ENTRE l'appui et le relâchement : on doit quand même
        # relâcher ce qui a été enfoncé.
        envois.clear()
        time.sleep(0.08)          # au-delà de l'anti-rebond (60 ms)
        ui.handle_button_bridge(btn)
        etat.E.PROFILE["console_keys"]["Clear"] = "z"      # l'utilisateur remappe
        ui.handle_button_release(btn)
        if ("up", "c") not in envois:
            ennuis.append("après remappage, on relâche la mauvaise touche "
                          f"(envois : {envois}) — « c » devait être relâché")

        if ennuis:
            echec("l'appui long universel ne se comporte pas comme prévu",
                  " ; ".join(ennuis))
        else:
            ok("appui = enfoncé, relâchement = relâché, apparié par bouton "
               "physique même après remappage")
    except Exception as e:
        echec("le contrôle d'appui long a levé une exception",
              f"{type(e).__name__}: {e}")
    finally:
        for k, v in memo.items():
            setattr(ui, k, v)
        etat.E.PROFILE.clear(); etat.E.PROFILE.update(sauve_profil)
        etat.E.MAINTIENS.clear()


def test_cmd_buf_verrouille():
    """`cmd_buf` : lecture ET écriture protégées par LE MÊME verrou, partout.

    🐛 Bugs liés (#9, #10) : `wing_boutons.handle_button_bridge` lisait
    `cmd_buf` une seule fois, sous `core.LOCK`, tout en haut de la fonction —
    puis écrivait dessus bien plus loin, HORS verrou, sur cette valeur
    potentiellement périmée. Pendant ce temps, `wing_handler._post_mode`
    (remise à zéro de `cmd_buf` au changement de mode) écrivait `STATE` en
    plusieurs instructions successives SANS JAMAIS prendre le verrou. Une
    frappe en cours pendant un changement de mode pouvait donc faire
    réapparaître une commande périmée juste après une remise à zéro voulue.

    ⚠️ AUDIT DE SOURCE, pas un contrôle comportemental : la fenêtre de course
    tient en quelques instructions, trop étroite pour qu'un test à quelques
    threads l'expose de façon fiable via le seul GIL — même limite déjà
    documentée pour le verrou de `connect_wing()`
    (smoke_hardware.py::test_connect_wing_verrou_et_boucle). On vérifie donc
    que chaque écriture est immédiatement précédée d'un `with core.LOCK:`.
    """
    section("58. cmd_buf : lecture et écriture sous le même verrou")
    ennuis = []
    FENETRE = 15    # lignes précédentes scrutées — voir les cas comptés en revue

    # ── wing_boutons.py : chaque écriture de cmd_buf, verrou juste au-dessus ──
    src = (HERE / "wing_boutons.py").read_text(encoding="utf-8") \
        .replace("etat.E.", "core.").splitlines()  # etat.E.X ramené à core.X : mêmes motifs d'audit (D1, 25/09/2026)
    cible = 'core.STATE["cmd_buf"] = '
    trouvees_boutons = 0
    for i, ligne in enumerate(src):
        if cible in ligne and not ligne.strip().startswith("#"):
            trouvees_boutons += 1
            fenetre = src[max(0, i - FENETRE):i]
            if not any("with core.LOCK:" in l for l in fenetre):
                ennuis.append(f"wing_boutons.py:{i + 1} — écriture de cmd_buf "
                              f"sans `with core.LOCK:` dans les {FENETRE} "
                              f"lignes précédentes : {ligne.strip()!r}")
    if trouvees_boutons == 0:
        ennuis.append("aucune écriture de cmd_buf trouvée dans "
                      "wing_boutons.py — le contrôle ne teste plus rien")

    # ── wing_handler.py : _post_mode écrit STATE sous verrou ────────────────
    txt = (HERE / "wing_handler.py").read_text(encoding="utf-8") \
        .replace("etat.E.", "core.")  # etat.E.X ramené à core.X : mêmes motifs d'audit (D1, 25/09/2026)
    i0 = txt.find("def _post_mode(")
    if i0 == -1:
        ennuis.append("wing_handler._post_mode introuvable")
    else:
        i1 = txt.find("\n    def ", i0 + 1)
        bloc = txt[i0:i1 if i1 != -1 else len(txt)].splitlines()
        champs = ('core.STATE["mode"] = ', 'core.STATE["resume_mode"] = ',
                 'core.STATE["last_event"] = ', 'core.STATE["cmd_buf"] = ')
        trouvees_mode = 0
        for champ in champs:
            for i, ligne in enumerate(bloc):
                if champ in ligne:
                    trouvees_mode += 1
                    fenetre = bloc[max(0, i - FENETRE):i]
                    if not any("with core.LOCK:" in l for l in fenetre):
                        ennuis.append(f"_post_mode : écriture {champ.strip()!r} "
                                      f"sans `with core.LOCK:` proche : "
                                      f"{ligne.strip()!r}")
        if trouvees_mode == 0:
            ennuis.append("aucune écriture STATE trouvée dans _post_mode — "
                          "le contrôle ne teste plus rien")

    if ennuis:
        echec("cmd_buf/STATE encore écrit(e) hors verrou quelque part",
              " ; ".join(ennuis))
    else:
        ok(f"{trouvees_boutons} écriture(s) de cmd_buf (wing_boutons.py) et "
           f"les écritures STATE de _post_mode toutes protégées par core.LOCK")


def test_double_clic_casse(ui):
    """Double-appui → commande MA3 : la casse est corrigée, comme _post_assign.

    🐛 `_post_double_clic` n'appliquait pas `core.corriger_casse()`,
    contrairement à `_post_assign` : un mot-clé MA3 mal capitalisé
    (« saveshow » au lieu de « SaveShow ») était stocké TEL QUEL et échoue en
    SILENCE à l'exécution. La commande de double-appui part justement en OSC
    direct (jamais par une frappe clavier relayée — voir
    docs/KEYBOARD_MAPPING.md, section « Double-appui → commande MA3 ») : elle
    est exactement aussi exposée à ce piège qu'une assignation normale.
    """
    section("59. Double-appui → commande MA3 : casse corrigée")
    import wing_handler

    class _FauxHandler:
        def _json(self, obj, code=200):
            pass

    sauve_profil = json.loads(json.dumps(etat.E.PROFILE))
    try:
        etat.E.PROFILE.setdefault("double_clic", {})
        wing_handler.Handler._post_double_clic(
            _FauxHandler(), {"token": "Menu", "commande": "saveshow"})
        obtenu = etat.E.PROFILE.get("double_clic", {}).get("Menu")
        if obtenu != "SaveShow":
            echec("la casse n'est pas corrigée avant enregistrement",
                  f"stocké : {obtenu!r} (attendu « SaveShow »)")
        else:
            ok("« saveshow » corrigé en « SaveShow » avant stockage, "
               "comme pour _post_assign")

        # Une commande déjà bien capitalisée ne doit RIEN changer d'autre.
        wing_handler.Handler._post_double_clic(
            _FauxHandler(), {"token": "Menu", "commande": "Highlight"})
        if etat.E.PROFILE["double_clic"].get("Menu") != "Highlight":
            echec("une commande déjà correcte a été altérée",
                  repr(etat.E.PROFILE["double_clic"].get("Menu")))
    except Exception as e:
        echec("le contrôle double-appui/casse a levé une exception",
              f"{type(e).__name__}: {e}")
    finally:
        etat.E.PROFILE.clear()
        etat.E.PROFILE.update(sauve_profil)
