"""Recherche d'une version plus récente de Wing Bridge (facultative).

Un seul appel sortant de toute l'app : `GET api.github.com/.../releases/latest`.
Rien n'est envoyé hormis ce que HTTPS envoie toujours (l'adresse IP vue de
GitHub) — ni nom, ni identifiant, ni version, ni réglage.

On PROPOSE, on n'installe jamais : l'app Mac n'est pas notarisée et le zip
Windows se dézippe à la main. Le bandeau ouvre la page de la release.

🔒 Règles :
- jamais d'erreur affichée, jamais d'effet sur le bridge ni sur la wing : le
  contrôle tourne dans un fil à part, délai court, tout échec = silence ;
- la page ouverte doit être DANS ce dépôt (`https://github.com/<dépôt>/releases`) :
  une réponse piégée ne peut pas envoyer l'utilisateur ailleurs ;
- vérification TLS jamais désactivée (certifi si présent, sinon le défaut).
"""

import json
import re
import threading
import time

import etat
import wing_release

DELAI_REQUETE_S = 8
TAILLE_MAX = 256 * 1024
INTERVALLE_S = 24 * 3600          # un contrôle par jour au plus
REESSAI_S = 3600                  # après un échec : une heure
DEPART_S = 45                     # laisser démarrer l'USB avant de sortir sur Internet

_RE_VERSION = re.compile(r"^v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")


def analyser_version(texte):
    """`"v1.0.4"` → `(1, 0, 4)` ; tout le reste (préversion, vide, objet…) → None."""
    if not isinstance(texte, str):
        return None
    m = _RE_VERSION.fullmatch(texte.strip())
    return tuple(int(x) for x in m.groups()) if m else None


def url_valide(url):
    """Seules les pages de release de CE dépôt sont ouvrables depuis le bandeau."""
    return (isinstance(url, str) and len(url) < 300 and " " not in url
            and url.startswith(f"https://github.com/{wing_release.DEPOT}/releases"))


def lire_reponse(corps, courante=None):
    """Octets JSON de `releases/latest` → `{"version","url"}` si PLUS RÉCENTE, sinon None.

    Pure (aucun réseau) : c'est ce que le test de fumée alimente en réponses
    piégées. Lève `ValueError` si la réponse n'a pas la forme attendue.
    """
    d = json.loads(corps)
    if not isinstance(d, dict):
        raise ValueError("unexpected response")
    dist = analyser_version(d.get("tag_name"))
    if dist is None:
        raise ValueError("unreadable tag")
    loc = analyser_version(courante or wing_release.VERSION)
    if loc is None:
        raise ValueError("unreadable local version")
    if dist <= loc:
        return None
    url = d.get("html_url")
    if not url_valide(url):
        url = f"https://github.com/{wing_release.DEPOT}/releases/latest"
    return {"version": ".".join(str(x) for x in dist), "url": url}


def _contexte_tls():
    """Contexte TLS avec vérification COMPLÈTE (jamais désactivée).

    Convention : les certificats de `certifi` (embarqués par les scripts de
    build, `--collect-data certifi`, et exigés du bundle). Une app figée n'a
    pas les certificats du système sur Mac ; sous Windows, Python lit le
    magasin du système, qui sert de repli si certifi manquait.
    """
    import ssl
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def _requete():
    """L'appel réseau, SEUL. Remplacé par le test de fumée (jamais d'Internet en test)."""
    import urllib.request
    req = urllib.request.Request(
        f"https://api.github.com/repos/{wing_release.DEPOT}/releases/latest",
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "Wing-Bridge-update-check"})
    with urllib.request.urlopen(req, timeout=DELAI_REQUETE_S,
                                context=_contexte_tls()) as r:
        return r.read(TAILLE_MAX + 1)[:TAILLE_MAX]


def verifier():
    """Un contrôle, MAINTENANT, dans le fil appelant. Ne lève jamais.

    Renvoie True si la recherche a abouti (à jour ou nouvelle version), False
    sinon. Le résultat est posé dans `etat.E.MAJ`.
    """
    with etat.E.LOCK:
        if etat.E.MAJ["en_cours"]:
            return False
        etat.E.MAJ["en_cours"] = True
    dispo, abouti, cause = None, False, None
    try:
        dispo = lire_reponse(_requete())
        abouti = True
    except Exception as e:
        cause = f"{type(e).__name__}: {str(e)[:160]}"
    finally:
        with etat.E.LOCK:
            etat.E.MAJ["en_cours"] = False
            etat.E.MAJ["essai"] = time.time()
            etat.E.MAJ["echec"] = not abouti
            if abouti:
                etat.E.MAJ["verifie"] = time.time()
                etat.E.MAJ["disponible"] = dispo
    _journaliser(abouti, cause, dispo)
    return abouti


def _journaliser(abouti, cause, dispo):
    """Une ligne dans le JOURNAL TECHNIQUE (jamais à l'écran) : sans elle, un
    échec de certificat ou de réseau serait invisible et indiagnosticable."""
    try:
        import wing_ui as core
        if not abouti:
            core.log("journal.maj.echec", err=cause)
        elif dispo:
            core.log("journal.maj.disponible", v=dispo["version"])
    except Exception:
        pass


def actif():
    with etat.E.LOCK:
        return bool(etat.E.SETTINGS.get("verifier_maj", True))


def verifier_en_fil():
    """Lance un contrôle en arrière-plan (bouton « Vérifier maintenant », case cochée)."""
    threading.Thread(target=verifier, daemon=True, name="maj_ponctuelle").start()


def _du(maintenant=None):
    """Faut-il un contrôle ? Jamais si la case est décochée."""
    if not actif():
        return False
    t = time.time() if maintenant is None else maintenant
    with etat.E.LOCK:
        m = etat.E.MAJ
        if m["en_cours"]:
            return False
        if m["essai"] is None:
            return True
        return t - m["essai"] >= (REESSAI_S if m["echec"] else INTERVALLE_S)


def _boucle():
    time.sleep(DEPART_S)
    while True:
        try:
            if _du():
                verifier()
        except Exception:
            pass
        time.sleep(600)


def demarrer():
    """Fil de fond du moteur (appelé par `main()` seulement — jamais par les tests)."""
    threading.Thread(target=_boucle, daemon=True, name="maj").start()


def statut():
    """Pour `/api/status`."""
    with etat.E.LOCK:
        m = dict(etat.E.MAJ)
        on = bool(etat.E.SETTINGS.get("verifier_maj", True))
    return {"actif": on, "courante": wing_release.VERSION,
            "disponible": m["disponible"] if on else None,
            "verifie": m["verifie"], "echec": m["echec"],
            "en_cours": m["en_cours"]}
