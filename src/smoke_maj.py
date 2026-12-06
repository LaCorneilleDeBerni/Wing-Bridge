#!/usr/bin/env python3
"""
smoke_maj.py — Wing Bridge
===========================
Recherche de mise à jour (`wing_maj.py`) : le SEUL appel sortant de l'app.
Voir smoke_core.py pour ok/echec/note/section/HERE.

🔒 Aucun contrôle ne touche Internet : `wing_maj._requete` est toujours
remplacée. La preuve que la recherche ne casse rien repose sur des pannes
simulées (délai dépassé, réponse piégée, JSON cassé).
"""

import json
import re
import types

import etat
from smoke_core import HERE, ok, echec, note, section


def _charger_copie(source, nom="wing_maj_copie"):
    """Module-copie compilé depuis `source` (pour réinjecter un bug)."""
    m = types.ModuleType(nom)
    exec(compile(source, nom, "exec"), m.__dict__)
    return m


def _reponse(tag, url="https://github.com/LaCorneilleDeBerni/Wing-Bridge/releases/tag/x"):
    return json.dumps({"tag_name": tag, "html_url": url}).encode()


_SCRIPTS_CERTIFICATS = ("build_server.sh", "build_app.sh", "build_windows.ps1",
                        "build_zip_macos.sh", "build_zip_windows.ps1")


def _defauts_certificats(textes):
    """Chaque script de build embarque / exige les certificats TLS ?"""
    d = []
    for nom in ("build_server.sh", "build_app.sh"):
        t = textes[nom]
        if "--collect-data certifi" not in t or "certifi/cacert.pem" not in t:
            d.append(f"{nom} : certifi non embarqué ou non vérifié dans le bundle")
    t = textes["build_windows.ps1"]
    if "'--collect-data', 'certifi'" not in t or "certifi\\cacert.pem" not in t:
        d.append("build_windows.ps1 : certifi non embarqué ou non vérifié dans le bundle")
    for nom in ("build_zip_macos.sh", "build_zip_windows.ps1"):
        if "cacert.pem" not in textes[nom] or "certifi" not in textes[nom]:
            d.append(f"{nom} : le zip final n'est pas contrôlé pour cacert.pem")
    return d


def _defauts_maj(m, courante="1.0.3"):
    """Tout ce qui cloche dans le module `m` (liste vide = rien). Sans réseau."""
    d = []

    def essai(nom, attendu, f):
        try:
            r = f()
        except ValueError:
            r = "lève ValueError"        # JSONDecodeError en est une
        except Exception as e:
            r = f"lève {type(e).__name__}"
        if r != attendu:
            d.append(f"{nom} : {r!r} (attendu {attendu!r})")

    ver = lambda t: m.lire_reponse(_reponse(t), courante)
    # (1) la comparaison est NUMÉRIQUE, version par version
    essai("1.0.10 > 1.0.9", "1.0.10",
          lambda: (m.lire_reponse(_reponse("v1.0.10"), "1.0.9") or {}).get("version"))
    essai("v1.0.4 > 1.0.3", "1.0.4", lambda: (ver("v1.0.4") or {}).get("version"))
    essai("même version", None, lambda: ver("v1.0.3"))
    essai("version plus ancienne", None, lambda: ver("v1.0.2"))
    essai("2.0.0 > 1.9.9", "2.0.0",
          lambda: (m.lire_reponse(_reponse("2.0.0"), "1.9.9") or {}).get("version"))
    # (2) tout ce qui n'est pas une version propre est refusé
    for t in ("v1.0.4-rc1", "latest", "1.0", "1.0.4.5", "", None, 5, ["1.0.4"],
              "v1.0.4\n; x"):
        essai(f"tag {t!r} refusé", "lève ValueError",
              lambda t=t: (m.lire_reponse(json.dumps({"tag_name": t}).encode(),
                                          courante) and "accepté"))
    for brut in (b"pas du json", b"[]", b"null", b"{}", b""):
        essai(f"réponse {brut!r} refusée", "lève ValueError",
              lambda b=brut: (m.lire_reponse(b, courante) and "accepté"))
    # (3) la page proposée est TOUJOURS dans ce dépôt
    for url in ("https://evil.example/x", "http://github.com/LaCorneilleDeBerni/Wing-Bridge/releases",
                "javascript:alert(1)", "https://github.com/autre/depot/releases/tag/v9",
                None, 7):
        r = m.lire_reponse(_reponse("v9.0.0", url), courante)
        if not (r and str(r["url"]).startswith("https://github.com/LaCorneilleDeBerni/Wing-Bridge/releases")):
            d.append(f"url piégée {url!r} → {r}")
    return d


def _defauts_verifier(m):
    """`verifier()` / `_du()` / `statut()` sous pannes simulées, état isolé."""
    d = []
    with etat.injecter() as E:
        def lance(f):
            m._requete = f
            try:
                return m.verifier()
            except Exception as e:
                d.append(f"verifier() a LEVÉ {type(e).__name__}")
                return None

        def delai():
            raise TimeoutError("délai dépassé")

        # panne : silence à l'écran, UNE ligne dans le journal technique avec la cause
        import wing_ui
        lignes = []
        vrai_log = wing_ui.log
        wing_ui.log = lambda cle, **p: lignes.append((cle, p))
        try:
            r = lance(delai)
            if not lignes or lignes[0][0] != "journal.maj.echec" \
                    or "TimeoutError" not in str(lignes[0][1].get("err")):
                d.append(f"un échec n'est pas journalisé avec sa cause : {lignes}")
            lignes.clear()
            lance(lambda: _reponse("v99.0.0"))
            if [c for c, _ in lignes] != ["journal.maj.disponible"]:
                d.append(f"nouvelle version non journalisée : {lignes}")
        finally:
            wing_ui.log = vrai_log
        E.MAJ.update(disponible=None, verifie=None, essai=None, echec=False)
        # panne : silence, état propre, pas de « vérifié »
        r = lance(delai)
        if r is not False or not E.MAJ["echec"] or E.MAJ["verifie"] is not None \
                or E.MAJ["en_cours"] or E.MAJ["essai"] is None:
            d.append(f"après un délai dépassé : {r} {E.MAJ}")
        # réponse piégée : même traitement
        r = lance(lambda: b"<html>pas du json</html>")
        if r is not False or not E.MAJ["echec"] or E.MAJ["disponible"] is not None:
            d.append(f"après une réponse piégée : {r} {E.MAJ}")
        # nouvelle version : posée, échec effacé
        r = lance(lambda: _reponse("v99.0.0"))
        if r is not True or E.MAJ["echec"] or not E.MAJ["disponible"] \
                or E.MAJ["disponible"]["version"] != "99.0.0" or not E.MAJ["verifie"]:
            d.append(f"après une version plus récente : {r} {E.MAJ}")
        # à jour : la proposition précédente disparaît
        r = lance(lambda: _reponse("v" + m.wing_release.VERSION))
        if r is not True or E.MAJ["disponible"] is not None:
            d.append(f"après « à jour » : {r} {E.MAJ}")
        # une panne ne fait PAS disparaître ce qu'on savait (statut inchangé)
        lance(lambda: _reponse("v99.0.0"))
        lance(delai)
        if not E.MAJ["disponible"]:
            d.append("une panne passagère a effacé la nouvelle version connue")
        # recherche déjà en cours : refusée sans appel réseau
        appels = []
        E.MAJ["en_cours"] = True
        lance(lambda: appels.append(1) or _reponse("v99.0.0"))
        E.MAJ["en_cours"] = False
        if appels:
            d.append("deux recherches simultanées")
        # cadence : 24 h après un succès, 1 h après un échec, jamais si décochée
        E.MAJ.update(essai=1000.0, echec=False)
        cad = [(m._du(1000.0 + 3600), False), (m._du(1000.0 + 86400), True)]
        E.MAJ.update(essai=1000.0, echec=True)
        cad += [(m._du(1000.0 + 600), False), (m._du(1000.0 + 3600), True)]
        E.MAJ["essai"] = None
        cad += [(m._du(5.0), True)]
        E.SETTINGS["verifier_maj"] = False
        cad += [(m._du(1e12), False)]
        if [a for a, b in cad] != [b for a, b in cad]:
            d.append(f"cadence : {[a for a, b in cad]} (attendu {[b for a, b in cad]})")
        # décoché : /api/status ne propose rien
        E.MAJ["disponible"] = {"version": "99.0.0", "url": "https://github.com/x"}
        st = m.statut()
        if st["disponible"] is not None or st["actif"] is not False:
            d.append(f"décoché mais proposé : {st}")
    return d


def test_recherche_maj(ui):
    """La recherche de mise à jour : sûre, silencieuse, éteignable.

    Réinjections (copies du module avec UN bug chacune) : comparaison par
    chaînes (`1.0.10` < `1.0.9`), page de release non confinée, échec noté
    comme réussite, exception qui s'échappe, version plus ancienne proposée,
    case décochée ignorée.
    """
    section("83. Recherche de mise à jour : silencieuse, confinée, éteignable")
    import wing_maj
    import wing_release

    src = (HERE / "wing_maj.py").read_text(encoding="utf-8")
    sauve_req = wing_maj._requete
    try:
        # (a) comparaison, tags, URL — module réel
        d = _defauts_maj(wing_maj)
        if d:
            echec("analyse de la réponse GitHub fausse", " ; ".join(d[:6]))
        else:
            ok("tags comparés numériquement (1.0.10 > 1.0.9), préversions et "
               "réponses piégées refusées, page de release toujours dans ce dépôt")

        # (b) pannes simulées, cadence, case décochée
        d = _defauts_verifier(wing_maj)
        if d:
            echec("la recherche se comporte mal sous panne", " ; ".join(d[:6]))
        else:
            ok("délai dépassé / JSON cassé : silence, aucun « vérifié » ; nouvelle "
               "version retenue ; une panne ne l'efface pas ; 24 h / 1 h / case décochée")

        # (c) réinjections
        mutations = {
            "comparaison par chaînes": (
                "return tuple(int(x) for x in m.groups()) if m else None",
                "return m.groups() if m else None"),
            "page non confinée": (
                "    return (isinstance(url, str) and len(url) < 300",
                "    return True or (isinstance(url, str) and len(url) < 300"),
            "échec noté comme succès": (
                'etat.E.MAJ["echec"] = not abouti',
                'etat.E.MAJ["echec"] = False'),
            "exception qui s'échappe": (
                "    except Exception as e:\n        cause = ",
                "    except ZeroDivisionError as e:\n        cause = "),
            "version plus ancienne proposée": (
                "if dist <= loc:", "if dist == loc:"),
            "échec non journalisé": (
                '            core.log("journal.maj.echec", err=cause)',
                '            pass'),
            "case décochée ignorée": (
                "    if not actif():\n        return False\n    t = ",
                "    t = "),
        }
        vues, ratees = [], []
        for nom, (avant, apres) in mutations.items():
            if src.count(avant) != 1:
                ratees.append(f"{nom} (motif introuvable : le contrôle a dérivé du code)")
                continue
            copie = _charger_copie(src.replace(avant, apres))
            try:
                rouge = _defauts_maj(copie) + _defauts_verifier(copie)
            except Exception as e:           # une copie cassée compte comme vue
                rouge = [f"lève {type(e).__name__}"]
            (vues if rouge else ratees).append(nom)
        if ratees:
            echec("réinjection NON détectée — contrôle aveugle", " ; ".join(ratees))
        else:
            ok(f"réinjections : {len(vues)} bugs semés dans une copie du module "
               "→ tous vus rouges")
    finally:
        wing_maj._requete = sauve_req

    # (d) câblage : case, route, statut, persistance, démarrage, bandeau
    from smoke_core import _poster
    fuites = []
    appels = []
    sauv = (ui.save_settings, wing_maj.verifier_en_fil)
    try:
        ui.save_settings = lambda *a, **k: True
        wing_maj.verifier_en_fil = lambda: appels.append(1)
        with etat.injecter() as E:
            r1 = _poster(ui, "/api/maj", {"actif": False})
            if r1.get("ok") is not True or E.SETTINGS["verifier_maj"] is not False \
                    or appels:
                fuites.append(f"décocher : {r1} / appels {appels}")
            r2 = _poster(ui, "/api/maj", {"actif": True})
            if E.SETTINGS["verifier_maj"] is not True or len(appels) != 1:
                fuites.append(f"cocher : {r2} / appels {appels}")
            E.SETTINGS["verifier_maj"] = False
            r3 = _poster(ui, "/api/maj/verifier", {})
            if r3.get("ok") is not False or len(appels) != 1:
                fuites.append(f"« vérifier » avec la case décochée : {r3}")
            E.SETTINGS["verifier_maj"] = True
            _poster(ui, "/api/maj/verifier", {})
            if len(appels) != 2:
                fuites.append("« vérifier maintenant » ne lance rien")
            import wing_statut
            st = json.loads(json.dumps(wing_statut.statut()))
            if "maj" not in st or st["maj"].get("courante") != wing_release.VERSION:
                fuites.append(f"/api/status sans « maj » : {st.get('maj')}")
    except Exception as e:
        fuites.append(f"câblage : {type(e).__name__}: {e}")
    finally:
        ui.save_settings, wing_maj.verifier_en_fil = sauv
    # persistance : la case est relue au démarrage
    reglages = (HERE / "wing_reglages.py").read_text(encoding="utf-8")
    if '"verifier_maj"' not in reglages.split("def load_settings")[1].split("def save_settings")[0]:
        fuites.append("load_settings ne relit pas verifier_maj")
    # démarrage : fil lancé par main() seulement
    ui_py = (HERE / "wing_ui.py").read_text(encoding="utf-8")
    if "wing_maj.demarrer()" not in ui_py.split("def main(")[1]:
        fuites.append("main() ne démarre pas la recherche")
    # un seul endroit parle à Internet
    for f in sorted(HERE.glob("wing_*.py")):
        if f.name in ("wing_maj.py", "wing_release.py"):
            continue
        t = f.read_text(encoding="utf-8")
        if "api.github.com" in t:
            fuites.append(f"{f.name} parle à GitHub (seul wing_maj.py le peut)")
    # le bandeau et la carte existent ; le JS revérifie l'adresse avant de l'ouvrir
    html = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    bridge = (HERE / "ui" / "bridge.js").read_text(encoding="utf-8")
    for ident in ('id="majBar"', 'id="carteMaj"', 'id="majActif"'):
        if ident not in html:
            fuites.append(f"balisage : {ident} absent")
    if "majMaj(s.maj)" not in bridge:
        fuites.append("bridge.js n'appelle plus majMaj")
    if js.count('startsWith("https://github.com/")') < 2:
        fuites.append("parametres.js n'est plus gardé sur l'adresse (bandeau + ouverture)")
    if fuites:
        echec("recherche de mise à jour mal câblée", " ; ".join(fuites))
    else:
        ok("câblage : case → route → réglage persistant relu au démarrage, "
           "« vérifier maintenant » refusé si décochée, /api/status expose `maj`, "
           "fil lancé par main() seulement, GitHub n'est joint que par wing_maj.py")

    # (d bis) certificats TLS : embarqués EXPLICITEMENT et exigés du bundle et des zips
    manques = _defauts_certificats({n: (HERE / n).read_text(encoding="utf-8")
                                    for n in _SCRIPTS_CERTIFICATS})
    rouge = _defauts_certificats({n: t.replace("certifi", "xxxxxx")
                                  for n, t in
                                  {n: (HERE / n).read_text(encoding="utf-8")
                                   for n in _SCRIPTS_CERTIFICATS}.items()})
    if manques:
        echec("les certificats TLS ne sont pas garantis dans l'app figée",
              " ; ".join(manques))
    elif len(rouge) < len(_SCRIPTS_CERTIFICATS):
        echec("réinjection NON détectée — contrôle aveugle", str(rouge))
    else:
        ok("certifi : --collect-data aux 3 builds (Mac serveur, Mac complet, Windows), "
           "cacert.pem exigé du bundle ET des 2 zips ; réinjection (mot retiré) → "
           "les 5 scripts sont vus rouges")

    # (e) la version publiée suit le CHANGELOG (pas le numéro de build)
    ch = (HERE.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    entetes = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", ch, re.M)
    if wing_maj.analyser_version(wing_release.VERSION) is None:
        echec("wing_release.VERSION n'est pas une version x.y.z", wing_release.VERSION)
    elif not entetes or entetes[0] != wing_release.VERSION:
        echec("wing_release.VERSION ne suit pas le CHANGELOG",
              f"VERSION={wing_release.VERSION}, dernier en-tête daté du CHANGELOG="
              f"{entetes[0] if entetes else 'aucun'} — les deux changent ENSEMBLE, "
              "au moment de publier")
    else:
        ok(f"version publiée {wing_release.VERSION} = dernier en-tête daté du CHANGELOG "
           "(≠ numéro de build, qui change à chaque build)")
