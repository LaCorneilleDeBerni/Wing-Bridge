"""wing_rapport.py — « Signaler un bug » / « Suggérer une amélioration ».

CE QUE ÇA FAIT. Prépare, à la demande de l'utilisateur, un rapport qu'IL envoie
lui-même : (1) ouvrir une issue GitHub pré-remplie dans son navigateur, (2)
copier le rapport complet pour l'envoyer par e-mail (pas de compte GitHub
exigé), (3) l'enregistrer dans un fichier.

🔒 CE QUE ÇA NE FAIT PAS, volontairement :
  • aucun envoi automatique, aucune connexion sortante faite par l'app (ouvrir
    le navigateur est le geste de l'utilisateur) ;
  • aucun jeton ni secret embarqué (un jeton GitHub dans une app publique
    serait lisible par tous et permettrait d'écrire sur le dépôt) ;
  • aucune donnée personnelle dans le rapport : `anonymiser()` retire les
    chemins de dossier utilisateur, le nom de session et de machine, les
    jetons d'API, les adresses e-mail, MAC et IP privées (127.x est gardée).

Le rapport est TOUJOURS EN ANGLAIS (il part chez un mainteneur), comme
wing_diagnostic.py : les textes ci-dessous sont donc des constantes anglaises,
pas des clés du catalogue de l'interface.

⚠️ ADRESSE_RAPPORT est la boîte NEUTRE créée pour ça (même pseudo que le dépôt, jamais
le nom de l'auteur). Boîte gratuite : elle peut être supprimée après un an d'inactivité
(rappel : s'y connecter tous les 6 mois). Vide → l'interface ne propose aucun lien mail.

Contrôle test_rapport (smoke_rapport.py).
"""

import re
import socket
import sys
from urllib.parse import quote

# Boîte de réception des rapports envoyés par e-mail. Ne JAMAIS y mettre l'adresse
# personnelle de l'auteur.
ADRESSE_RAPPORT = "lacorneilledeberni@proton.me"

DEPOT_ISSUES = "https://github.com/LaCorneilleDeBerni/Wing-Bridge/issues/new"
TYPES = ("bug", "idee")
LONGUEUR_TEXTE_MAX = 2000      # ce que l'utilisateur peut écrire
URL_MAX = 6000                 # au-delà, GitHub/navigateurs refusent de longues URL
TITRE_MAX = 70

_LABELS = {"bug": "bug", "idee": "enhancement"}
_PREFIXES = {"bug": "[Bug] ", "idee": "[Idea] "}
_TITRES_VIDES = {"bug": "Bug report", "idee": "Suggestion"}
_SECTIONS = {"bug": "Description of the problem", "idee": "Description of the idea"}


# ─── Anonymisation ───────────────────────────────────────────────────────────
_RE_MAC = re.compile(r"/Users/[^/\s\"'\\]+")
_RE_LINUX = re.compile(r"/home/[^/\s\"'\\]+")
# C:\Users\nom, C:/Users/nom, et la forme doublée d'un JSON (C:\\Users\\nom)
_RE_WIN = re.compile(r"([A-Za-z]:)(\\{1,2}|/)Users(\\{1,2}|/)[^\\/\s\"']+")
_RE_JETON = re.compile(
    r"(?i)((?:jeton|token)[\w-]*[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9_\-\.]{8,}")
_RE_ENTETE_JETON = re.compile(r"(?i)(X-Wing-Jeton\s*:\s*)\S+")
_RE_LONG_SECRET = re.compile(r"\b[A-Za-z0-9_\-]{40,}\b")
_RE_MAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_RE_MAC_ADDR = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
_RE_IPV4 = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b")


def _ip_privee(a, b):
    return (a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)
            or (a == 169 and b == 254))


def _noms_locaux():
    """Nom de session et nom(s) de la machine : à retirer du rapport. Jamais
    d'exception ; les noms trop courts (< 3) sont ignorés (trop de faux positifs)."""
    noms = set()
    try:
        import getpass
        noms.add(getpass.getuser())
    except Exception:
        pass
    try:
        h = socket.gethostname()
        noms.add(h)
        noms.add(h.split(".")[0])
    except Exception:
        pass
    return tuple(sorted((n for n in noms if n and len(n) >= 3), key=len, reverse=True))


def anonymiser(texte, noms=None):
    """Texte sans donnée personnelle. Pure : `noms` = noms de session/machine à
    masquer (par défaut, ceux de cette machine).

    /Users/x → ~ ; C:\\Users\\x → C:\\Users\\<user> ; jeton/secret → <token> ;
    e-mail → <email> ; adresse MAC → xx:xx:xx:xx:xx:xx ; IP privée → x.x.x.x
    (127.x et les numéros de version sont gardés) ; nom de session/machine →
    <user>/<host> partout où il reste.
    """
    if not texte:
        return texte or ""
    t = str(texte)
    t = _RE_MAC.sub("~", t)
    t = _RE_LINUX.sub("~", t)
    t = _RE_WIN.sub(lambda m: f"{m.group(1)}{m.group(2)}Users{m.group(3)}<user>", t)
    t = _RE_ENTETE_JETON.sub(r"\1<token>", t)
    t = _RE_JETON.sub(r"\1<token>", t)
    t = _RE_LONG_SECRET.sub("<token>", t)
    t = _RE_MAIL.sub("<email>", t)
    t = _RE_MAC_ADDR.sub("xx:xx:xx:xx:xx:xx", t)

    def _ip(m):
        a, b = int(m.group(1)), int(m.group(2))
        if max(a, b, int(m.group(3)), int(m.group(4))) > 255:
            return m.group(0)                      # pas une adresse
        return "x.x.x.x" if _ip_privee(a, b) else m.group(0)
    t = _RE_IPV4.sub(_ip, t)
    for n in (_noms_locaux() if noms is None else tuple(noms)):
        if n and len(n) >= 3:
            t = re.sub(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])",
                       "<host>" if "." in n or "-" in n else "<user>", t)
    return t


# ─── Titre, corps court, URL ─────────────────────────────────────────────────
def titre_depuis(type_, texte):
    """Titre de l'issue : préfixe + première ligne du texte (≤ TITRE_MAX)."""
    premiere = ""
    for l in (texte or "").splitlines():
        if l.strip():
            premiere = " ".join(l.split())
            break
    if not premiere:
        premiere = _TITRES_VIDES[type_]
    if len(premiere) > TITRE_MAX:
        premiere = premiere[:TITRE_MAX - 1].rstrip() + "…"
    return _PREFIXES[type_] + premiere


def _corps(type_, texte, infos, note_rapport, limite_texte):
    desc = (texte or "").strip()
    if len(desc) > limite_texte:
        desc = desc[:max(0, limite_texte - 1)].rstrip() + "…"
    return (f"## {_SECTIONS[type_]}\n\n{desc or '(please describe here)'}\n\n"
            f"## Environment\n\n{infos}\n\n"
            f"## Full report\n\n{note_rapport}\n")


NOTE_RAPPORT = ("The full diagnostic report (log included) is too long for this form. "
                "Paste it below, or drag the saved file here, before sending.")


def url_github(type_, titre, texte, infos):
    """(url, corps_court) : issue pré-remplie, URL encodée ≤ URL_MAX caractères.
    Le texte de l'utilisateur est raccourci d'abord si la limite est dépassée."""
    limite = LONGUEUR_TEXTE_MAX
    while True:
        corps = _corps(type_, texte, infos, NOTE_RAPPORT, limite)
        url = (f"{DEPOT_ISSUES}?title={quote(titre, safe='')}"
               f"&body={quote(corps, safe='')}&labels={quote(_LABELS[type_], safe='')}")
        if len(url) <= URL_MAX or limite <= 0:
            return url, corps
        limite = max(0, limite - max(50, (len(url) - URL_MAX) // 3 + 1))


def lien_mail(type_, titre):
    """Lien mailto: vers la boîte de rapports ; "" tant qu'elle n'existe pas."""
    if not ADRESSE_RAPPORT:
        return ""
    return f"mailto:{ADRESSE_RAPPORT}?subject={quote(titre, safe='')}"


# ─── Infos courtes (pour le corps de l'issue) ────────────────────────────────
def infos_courtes():
    """Quelques lignes d'environnement, en anglais, sans donnée personnelle."""
    import platform
    lignes = []
    try:
        import wing_release
        import wing_ui as core
        lignes.append(f"- Wing Bridge: {wing_release.VERSION} (build {core.BUILD})")
        lignes.append(f"- Running from: "
                      f"{'packaged app' if getattr(sys, 'frozen', False) else 'sources'}")
    except Exception:
        lignes.append("- Wing Bridge: unknown version")
    try:
        if sys.platform == "darwin":
            lignes.append(f"- OS: macOS {platform.mac_ver()[0]} ({platform.machine()})")
        else:
            lignes.append(f"- OS: {platform.system()} {platform.release()} "
                          f"({platform.machine()})")
    except Exception:
        pass
    try:
        import etat
        with etat.E.LOCK:
            wing = "connected" if etat.E.STATE["wing"] else "not connected"
            lignes.append(f"- Wing: {wing}; bridge mode: {etat.E.STATE['mode']}")
    except Exception:
        pass
    try:
        import wing_ui as core
        lignes.append(f"- grandMA3 link: {core.ma3_reachable()}")
    except Exception:
        pass
    return "\n".join(lignes)


# ─── Cache du diagnostic ─────────────────────────────────────────────────────
# Le dialogue recalcule le rapport à chaque modification du texte ; le diagnostic,
# lui, interroge le matériel (scan USB) : on le garde quelques instants.
_CACHE = {"quand": 0.0, "texte": None}
DUREE_CACHE_S = 120.0


def diagnostic_recent(fabrique, maintenant, frais=False):
    """Texte de diagnostic de moins de DUREE_CACHE_S secondes, sinon `fabrique()`.
    `frais=True` force un nouveau calcul (ouverture du dialogue)."""
    if (frais or _CACHE["texte"] is None
            or maintenant - _CACHE["quand"] > DUREE_CACHE_S):
        _CACHE["texte"], _CACHE["quand"] = fabrique(), maintenant
    return _CACHE["texte"]


# ─── Assemblage ──────────────────────────────────────────────────────────────
def construire(type_, texte, diagnostic, infos=None, noms=None):
    """Tout ce que l'interface affiche et envoie.

    Renvoie {titre, corps_court, rapport_complet, url_github, mailto}.
    `rapport_complet` = en-tête + texte de l'utilisateur + diagnostic, le tout
    ANONYMISÉ (c'est exactement ce qu'il copie ou enregistre).
    """
    if type_ not in TYPES:
        raise ValueError(f"type inconnu : {type_!r}")
    texte = anonymiser((texte or "").strip(), noms)
    titre = titre_depuis(type_, texte)
    infos = anonymiser(infos if infos is not None else infos_courtes(), noms)
    url, corps = url_github(type_, titre, texte, infos)
    en_tete = (f"{titre}\n{'=' * min(len(titre), 70)}\n\n"
               f"{texte or '(no description)'}\n\n{infos}\n")
    complet = en_tete + "\n" + anonymiser(diagnostic or "", noms)
    return {"titre": titre, "corps_court": corps, "rapport_complet": complet,
            "url_github": url, "mailto": lien_mail(type_, titre),
            "adresse": ADRESSE_RAPPORT}
