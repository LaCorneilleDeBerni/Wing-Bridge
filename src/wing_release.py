"""Version PUBLIÉE de Wing Bridge (celle des releases GitHub) — à la main.

⚠️ Ce n'est PAS le numéro de build (`wing_version.py`, généré, +1 à chaque
build, jamais remis à zéro). Un build est un essai interne ; une version est
ce que les gens téléchargent. Les deux ne peuvent pas coïncider : plusieurs
builds précèdent chaque version (la v1.0.3 est le build #270).

À CHANGER AU MOMENT DE PUBLIER, en même temps que l'en-tête du CHANGELOG
(« ## [Unreleased] » devient « ## [x.y.z] — date »). Le contrôle de fumée
`test_recherche_maj` refuse un décalage entre les deux.
"""

VERSION = "1.2.0"
DEPOT = "LaCorneilleDeBerni/Wing-Bridge"
