#!/usr/bin/env python3
"""
smoke_rapport.py — Wing Bridge
===============================
« Signaler un bug » / « Suggérer une amélioration » (wing_rapport.py, route
POST /api/rapport, fenêtre dans ui/parametres.js). Voir smoke_core.py pour
ok/echec/note/section.

🔒 Ce qui compte : le rapport est ANONYMISÉ, l'URL GitHub tient dans la limite,
la route refuse une entrée fausse, et RIEN ne part tout seul (aucune connexion
sortante du moteur : l'utilisateur envoie lui-même).
"""

import json
import os
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from smoke_core import HERE, ok, echec, note, section

# Faux noms : jamais un vrai nom de personne dans le dépôt.
_NOMS = ("alice", "MacBook-de-alice")

_ECHANTILLON = (
    "Chemin /Users/alice/Library/Application Support/Wing Bridge/profiles/x.json\n"
    "Windows C:\\Users\\alice\\AppData\\Local\\Temp et JSON C:\\\\Users\\\\alice\\\\x\n"
    "Linux /home/alice/.config\n"
    "X-Wing-Jeton: Zm9vYmFyYmF6cXV4MTIzNDU2\n"
    '"jeton": "abcDEF123456xyz_-"\n'
    "mail alice@example.org\n"
    "wifi 192.168.1.20 et 10.0.0.5 et 172.20.3.4 ; MA3 127.0.0.1 ; version 2.4.1.3\n"
    "carte aa:bb:cc:dd:ee:ff\n"
    "machine MacBook-de-alice, session alice, aliceberg\n"
)


def _anonymisation():
    import wing_rapport as wr
    sortie = wr.anonymiser(_ECHANTILLON, noms=_NOMS)
    pb = []
    interdits = {
        "chemin macOS": "/Users/alice", "chemin Windows": "Users\\alice",
        "chemin Windows (JSON)": "Users\\\\alice", "chemin Linux": "/home/alice",
        "jeton (en-tête)": "Zm9vYmFy", "jeton (JSON)": "abcDEF123456",
        "e-mail": "alice@example.org", "IP privée 192.168": "192.168.1.20",
        "IP privée 10.": "10.0.0.5", "IP privée 172.16/12": "172.20.3.4",
        "adresse MAC": "aa:bb:cc:dd:ee:ff", "nom de machine": "MacBook-de-alice",
        "nom de session": " alice,"}
    for nom, motif in interdits.items():
        if motif in sortie:
            pb.append(f"{nom} reste dans le rapport")
    for nom, motif in {"127.0.0.1 gardée": "127.0.0.1",
                       "numéro de version gardé": "2.4.1.3",
                       "chemin remplacé par ~": "~/Library/Application Support",
                       "mot voisin intact (aliceberg)": "aliceberg"}.items():
        if motif not in sortie:
            pb.append(f"{nom} : disparu")
    if wr.anonymiser("", noms=_NOMS) != "" or wr.anonymiser(None, noms=_NOMS) != "":
        pb.append("texte vide mal géré")
    return pb


def _url_et_titre():
    import wing_rapport as wr
    pb = []
    diag = "section\n" * 50
    long_texte = ("Ça plante à l'ouverture de l'écran réglé « é à ü » 😀\n" * 60)[:2000]
    for type_, label, prefixe in (("bug", "bug", "[Bug] "), ("idee", "enhancement", "[Idea] ")):
        for texte in ("Le fader 3 saute\nsuite", long_texte, "é" * 2000, "😀" * 2000, ""):
            r = wr.construire(type_, texte, diag, infos="- Wing Bridge: test", noms=_NOMS)
            u = r["url_github"]
            if not u.startswith("https://github.com/LaCorneilleDeBerni/Wing-Bridge/issues/new?"):
                pb.append(f"{type_}: l'URL ne vise pas la page « nouvelle issue » du dépôt : {u[:80]}")
            if len(u) > wr.URL_MAX:
                pb.append(f"{type_}: URL de {len(u)} caractères (> {wr.URL_MAX})")
            if re.search(r"[\s\"<>]", u):
                pb.append(f"{type_}: URL non encodée (espace, saut de ligne ou guillemet)")
            q = parse_qs(urlparse(u).query)
            if q.get("title", [""])[0] != r["titre"]:
                pb.append(f"{type_}: le titre de l'URL n'est pas celui du rapport")
            if q.get("labels", [""])[0] != label:
                pb.append(f"{type_}: libellé attendu {label!r}, obtenu {q.get('labels')}")
            if not r["titre"].startswith(prefixe):
                pb.append(f"{type_}: titre sans le préfixe {prefixe!r} : {r['titre']!r}")
            corps = q.get("body", [""])[0]
            if "## Environment" not in corps or "## Full report" not in corps:
                pb.append(f"{type_}: le corps de l'issue a perdu une section")
            if len(r["titre"]) > wr.TITRE_MAX + len(prefixe):
                pb.append(f"{type_}: titre trop long ({len(r['titre'])})")
    r = wr.construire("bug", "Le fader 3 saute\nsuite", diag, infos="x", noms=_NOMS)
    if r["titre"] != "[Bug] Le fader 3 saute":
        pb.append(f"le titre ne dérive pas de la 1re ligne : {r['titre']!r}")
    if wr.construire("bug", "", diag, infos="x", noms=_NOMS)["titre"] != "[Bug] Bug report":
        pb.append("titre par défaut absent quand le texte est vide")
    try:
        wr.construire("autre", "x", diag, infos="x")
        pb.append("un type inconnu est accepté par construire()")
    except ValueError:
        pass
    # Le rapport COMPLET est anonymisé aussi (texte, infos et diagnostic).
    r = wr.construire("bug", "dans /Users/alice/x", "log /Users/alice/y jeton: AAAAAAAAAAAA1234",
                      infos="- host MacBook-de-alice", noms=_NOMS)
    if "alice" in r["rapport_complet"] or "alice" in r["url_github"].lower() \
            or "AAAAAAAAAAAA" in r["rapport_complet"]:
        pb.append("le rapport complet ou l'URL contient encore une donnée personnelle")
    return pb


def _adresse_mail():
    import wing_rapport as wr
    pb = []
    sauve = wr.ADRESSE_RAPPORT
    try:
        wr.ADRESSE_RAPPORT = ""
        if wr.lien_mail("bug", "t") != "" or wr.construire("bug", "x", "d", infos="i")["mailto"] != "":
            pb.append("adresse vide : un lien mailto est quand même produit")
        wr.ADRESSE_RAPPORT = "rapports@example.org"
        m = wr.construire("bug", "x", "d", infos="i")["mailto"]
        if not m.startswith("mailto:rapports@example.org?subject="):
            pb.append(f"adresse renseignée : mailto inattendu {m!r}")
    finally:
        wr.ADRESSE_RAPPORT = sauve
    # Jamais d'adresse inventée : si la constante est renseignée, elle est neutre.
    if sauve and re.search(r"(?i)gmail|hotmail|outlook|yahoo", sauve):
        pb.append("ADRESSE_RAPPORT ressemble à une boîte personnelle (une boîte NEUTRE est exigée)")
    return pb


def _cache():
    import wing_rapport as wr
    pb = []
    appels = []
    wr._CACHE.update(quand=0.0, texte=None)
    fab = lambda: appels.append(1) or "diag"
    wr.diagnostic_recent(fab, 1000.0)
    wr.diagnostic_recent(fab, 1010.0)                       # dans la durée : réutilisé
    wr.diagnostic_recent(fab, 1020.0, frais=True)           # ouverture du dialogue : neuf
    wr.diagnostic_recent(fab, 1020.0 + wr.DUREE_CACHE_S + 1)  # périmé : neuf
    if len(appels) != 3:
        pb.append(f"cache du diagnostic : {len(appels)} calcul(s) au lieu de 3")
    wr._CACHE.update(quand=0.0, texte=None)
    return pb


def _route(ui):
    from smoke_core import _poster
    import etat
    import wing_rapport as wr
    pb = []
    ouvertures, ecrits = [], []
    sauv = (ui.texte_diagnostic, ui.ecrire_fichier, ui.run_in_user_session, ui.log)
    import webbrowser
    wb0 = webbrowser.open
    try:
        ui.texte_diagnostic = lambda: "log /Users/alice/x\njeton: AAAAAAAAAAAA1234\n"
        ui.run_in_user_session = lambda cmd, **k: ouvertures.append(cmd)
        webbrowser.open = lambda u, *a, **k: ouvertures.append(["webbrowser", u])
        ui.log = lambda *a, **k: None
        tmp = Path(tempfile.mkdtemp(prefix="wing-smoke-rapport-"))

        def faux_ecrire(texte, prefixe="x"):
            ecrits.append(texte)
            return tmp / "wing-bridge-report-test.txt"
        ui.ecrire_fichier = faux_ecrire
        with etat.injecter():
            wr._CACHE.update(quand=0.0, texte=None)
            for nom, corps in (("type inconnu", {"type": "autre", "texte": "x"}),
                               ("type absent", {"texte": "x"}),
                               ("texte trop long", {"type": "bug", "texte": "x" * (wr.LONGUEUR_TEXTE_MAX + 1)}),
                               ("texte non chaîne", {"type": "bug", "texte": 12}),
                               ("ouvrir non booléen", {"type": "bug", "ouvrir": "oui"})):
                r = _poster(ui, "/api/rapport", corps)
                if r.get("ok") is True or "url_github" in r:
                    pb.append(f"{nom} : accepté (réponse {str(r)[:80]})")
            if ouvertures or ecrits:
                pb.append("une entrée refusée a quand même ouvert une page ou écrit un fichier")
            r = _poster(ui, "/api/rapport", {"type": "idee", "texte": "Une idée", "frais": True})
            if not (r.get("ok") is True and r.get("titre") == "[Idea] Une idée"
                    and r.get("url_github", "").startswith("https://github.com/")
                    and "rapport_complet" in r and "corps_court" in r):
                pb.append(f"requête valide : réponse inattendue {str(r)[:120]}")
            if "alice" in r.get("rapport_complet", "alice") or "AAAAAAAAAAAA" in r.get("rapport_complet", ""):
                pb.append("la route renvoie un rapport NON anonymisé")
            if ouvertures or ecrits:
                pb.append("sans « ouvrir »/« enregistrer », la route a ouvert une page ou écrit un fichier")
            r = _poster(ui, "/api/rapport", {"type": "bug", "texte": "t", "ouvrir": True})
            hits = [o for o in ouvertures if any(str(x).startswith("https://github.com/") for x in o)]
            if r.get("ok") is not True or len(hits) != 1:
                pb.append(f"« ouvrir » : {len(hits)} ouverture(s) de la page GitHub (attendu 1)")
            r = _poster(ui, "/api/rapport", {"type": "bug", "texte": "t", "enregistrer": True})
            if r.get("ok") is not True or len(ecrits) != 1 or "alice" in ecrits[0] \
                    or "AAAAAAAAAAAA" in ecrits[0]:
                pb.append("« enregistrer » : fichier absent ou non anonymisé")
    finally:
        ui.texte_diagnostic, ui.ecrire_fichier, ui.run_in_user_session, ui.log = sauv
        webbrowser.open = wb0
        wr._CACHE.update(quand=0.0, texte=None)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return pb


def _catalogues():
    pb = []
    cats = {lg: json.loads((HERE / "locales" / f"{lg}.json").read_text(encoding="utf-8"))
            for lg in ("fr", "en")}
    cles = {lg: {k for k in c if k.startswith(("ui.param.rapport.", "ui.modale.rapport.",
                                                "journal.rapport."))}
            for lg, c in cats.items()}
    if not cles["fr"] or cles["fr"] != cles["en"]:
        pb.append(f"jeux de clés différents fr/en : {sorted(cles['fr'] ^ cles['en'])[:6]}")
    for k in sorted(cles["fr"] & cles["en"]):
        p_fr = set(re.findall(r"\{(\w+)\}", cats["fr"][k]))
        p_en = set(re.findall(r"\{(\w+)\}", cats["en"][k]))
        if p_fr != p_en:
            pb.append(f"{k} : paramètres {p_fr} (fr) ≠ {p_en} (en)")
        if not cats["fr"][k].strip() or not cats["en"][k].strip():
            pb.append(f"{k} : texte vide")
    # chaque clé utilisée par le JS / le balisage existe
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    html = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    utilisees = set(re.findall(r'"((?:ui\.modale|ui\.param|journal)\.rapport\.[\w.]+)"', js))
    utilisees |= set(re.findall(r'data-i18n(?:-title|-html)?="((?:ui\.modale|ui\.param)\.rapport\.[\w.]+)"', html))
    for k in sorted(utilisees - cles["fr"]):
        pb.append(f"clé utilisée mais absente du catalogue : {k}")
    return pb


def _noms_auteur():
    """Aucun nom de l'auteur dans les fichiers de cette fonction (motifs : variable
    d'environnement WING_NOMS_PRIVES, jamais écrits ici)."""
    motifs = os.environ.get("WING_NOMS_PRIVES", "")
    fichiers = [HERE / "wing_rapport.py", HERE / "smoke_rapport.py",
                HERE / "locales" / "fr.json", HERE / "locales" / "en.json",
                HERE / "ui" / "parametres.js", HERE / "wing_ui.html",
                HERE.parent / ".github" / "ISSUE_TEMPLATE" / "bug.md",
                HERE.parent / ".github" / "ISSUE_TEMPLATE" / "idee.md",
                HERE.parent / ".github" / "ISSUE_TEMPLATE" / "config.yml"]
    pb = []
    manquants = [f.name for f in fichiers if not f.exists()]
    if manquants:
        pb.append(f"fichier(s) attendu(s) absent(s) : {manquants}")
    if not motifs:
        return pb, False
    rx = re.compile(motifs, re.I)
    for f in fichiers:
        if f.exists():
            for i, l in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if rx.search(l):
                    pb.append(f"{f.name}:{i} contient un nom privé")
    return pb, True


def _cablage_et_pas_d_envoi():
    import wing_rapport
    pb = []
    html = (HERE / "wing_ui.html").read_text(encoding="utf-8")
    js = (HERE / "ui" / "parametres.js").read_text(encoding="utf-8")
    hand = (HERE / "wing_handler.py").read_text(encoding="utf-8")
    for ident in ('id="carteRapport"', 'id="voileRapport"', 'id="rapportTexte"',
                  'id="rapportApercu"', 'id="rapportBtnGithub"', 'id="rapportBtnCopier"',
                  'id="rapportBtnFichier"', 'id="rapportBtnMail"', 'id="rapportMsg"',
                  "onclick=\"rapportOuvrir('bug')\"", "onclick=\"rapportOuvrir('idee')\"",
                  'onclick="rapportGithub()"', 'onclick="rapportCopier()"',
                  'onclick="rapportFichier()"', 'oninput="rapportSaisie()"'):
        if ident not in html:
            pb.append(f"balisage : {ident} absent")
    if not re.search(r'id="rapportApercu"[^>]*\breadonly\b', html):
        pb.append("l'aperçu du rapport n'est plus en lecture seule")
    if not re.search(r'id="rapportBtnMail"[^>]*\bhidden\b', html):
        pb.append("le bouton e-mail n'est plus masqué par défaut (adresse vide)")
    for f in ("rapportOuvrir", "rapportFermer", "rapportSaisie", "rapportGithub",
              "rapportCopier", "rapportFichier", "rapportCharger", "copierTexte"):
        if not re.search(rf"(?m)^(async )?function {f}\(", js):
            pb.append(f"ui/parametres.js : fonction {f}() absente")
    if "execCommand" not in js:
        pb.append("pas de repli de copie (execCommand) quand l'API presse-papiers manque")
    if '("/api/rapport", "_post_rapport")' not in hand:
        pb.append("route /api/rapport non déclarée dans wing_handler.py")
    # Rien ne part tout seul : ni le JS (fetch/window.open vers GitHub, mailto auto),
    # ni le module, ni la route n'établissent de connexion sortante.
    bloc_js = js[js.index("// ── Signaler un bug"):]
    if re.search(r"window\.open|location\.href\s*=|github\.com|XMLHttpRequest|sendBeacon", bloc_js):
        pb.append("le JS du rapport ouvre ou contacte lui-même une adresse externe")
    if len(re.findall(r"\bfetch\(", bloc_js)):
        pb.append("le JS du rapport appelle fetch() directement (seul api() vers le moteur est permis)")
    src = Path(wing_rapport.__file__).read_text(encoding="utf-8")
    m = re.search(r"def _post_rapport\(self, body\):.*?(?=\n    def )", hand, re.S)
    for nom, texte in (("wing_rapport.py", src), ("_post_rapport", m.group(0) if m else "")):
        if not texte:
            pb.append(f"{nom} introuvable — contrôle aveugle")
        for interdit in ("urlopen", "http.client", "smtplib", "requests.", "create_connection",
                         ".connect(", "ftplib"):
            if interdit in texte:
                pb.append(f"{nom} contient « {interdit} » : le rapport ne doit rien envoyer lui-même")
    return pb


def test_rapport(ui):
    """Signaler un bug / suggérer une amélioration : anonymisé, borné, rien d'envoyé.

    Réinjections vues rouges : anonymisation d'un chemin / d'un jeton / d'une IP
    privée retirée ; URL non bornée ; type refusé accepté ; aperçu modifiable ;
    appel sortant dans le module ; clé absente d'un catalogue ; bouton non câblé.
    """
    section("86. Signaler un bug / suggérer une idée : anonymisé, borné, rien d'envoyé par l'app")
    for libelle, fonction, args in (
            ("anonymisation : chemins, jetons, e-mail, MAC, IP privées retirés ; 127.x et versions gardés",
             _anonymisation, ()),
            ("URL GitHub : https, encodée, ≤ 6000 caractères, titre dérivé du texte, libellé selon le type, "
             "rapport complet et URL anonymisés", _url_et_titre, ()),
            ("e-mail : aucun lien tant que ADRESSE_RAPPORT est vide ; boîte neutre exigée", _adresse_mail, ()),
            ("cache du diagnostic : réutilisé 2 min, neuf à l'ouverture du dialogue", _cache, ()),
            ("route /api/rapport : type inconnu / texte trop long / mauvais types refusés ; "
             "« ouvrir » = 1 ouverture ; « enregistrer » = fichier anonymisé ; sinon rien d'ouvert ni d'écrit",
             _route, (ui,)),
            ("catalogues fr/en : mêmes clés, mêmes paramètres, aucune clé utilisée absente",
             _catalogues, ()),
            ("câblage de la fenêtre et de la carte ; aperçu en lecture seule ; aucun appel sortant "
             "dans le JS, le module ni la route", _cablage_et_pas_d_envoi, ())):
        try:
            pb = fonction(*args)
        except Exception as e:
            pb = [f"le contrôle a levé {type(e).__name__}: {e} — aveugle"]
        if pb:
            echec(f"rapport : {libelle.split(':')[0]} incorrect", " ; ".join(pb))
        else:
            ok(libelle)
    pb, scanne = _noms_auteur()
    if pb:
        echec("rapport : nom privé ou fichier manquant", " ; ".join(pb))
    elif scanne:
        ok("aucun nom privé dans les fichiers du rapport ; les trois gabarits d'issue existent")
    else:
        note("WING_NOMS_PRIVES absente : scan de noms du rapport sauté (les fichiers existent)")
