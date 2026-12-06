"""Autorisation d'accès au RÉSEAU (pare-feu Windows) — demandée au bon moment.

Pourquoi : `dmx_listener` ouvre les ports UDP 6454 (Art-Net) et 5568 (sACN) sur
toutes les interfaces, pour recevoir le DMX de grandMA3. Sous Windows, cette
ouverture déclenche l'invite du pare-feu (« Autoriser Wing Bridge à accéder au
réseau ? »). Avant, elle surgissait dès le lancement, sans explication ; une
réponse « Annuler » crée en plus une règle de BLOCAGE durable.

Maintenant : sous Windows (app distribuée), l'écoute reste fermée tant que
l'utilisateur n'a pas lu l'explication (carton « Accès au réseau » de la Mise en
route, ou ligne de Paramètres) et cliqué sur « Continuer ». L'ouverture des
ports — donc l'invite de Windows — vient ALORS, juste après l'explication.

Ailleurs (Mac, sources, tests) : rien ne change, l'écoute démarre comme avant.

⚠️ L'app ne peut PAS savoir ce que l'utilisateur a répondu à Windows. Elle sait
seulement qu'elle a demandé (`demande`) et que les ports sont ouverts
(`ecoute`). Le texte du carton le dit.
"""

import sys

import etat


def propose():
    """Vrai si la demande a un sens : app Windows distribuée (pas les sources)."""
    return sys.platform.startswith("win") and bool(getattr(sys, "frozen", False))


def autorise():
    """`dmx_listener` peut-il ouvrir ses ports ? Toujours oui hors Windows distribué."""
    if not propose():
        return True
    with etat.E.LOCK:
        return bool(etat.E.SETTINGS.get("reseau_demande", False))


def statut():
    """Pour `/api/status` : `None` = carte masquée (Mac, sources)."""
    if not propose():
        return None
    with etat.E.LOCK:
        return {"demande": bool(etat.E.SETTINGS.get("reseau_demande", False)),
                "ecoute": bool(etat.E.DMX.get("ecoute", False))}
