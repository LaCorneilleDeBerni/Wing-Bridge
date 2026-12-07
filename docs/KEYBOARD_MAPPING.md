# KEYBOARD MAPPING — touches physiques → MA3

> 🇫🇷 This reference document is in French. Translation contributions are
> welcome — see `CONTRIBUTING.md`.

**Ce fichier = les entrées DISCRÈTES** : les touches de la wing, ce qu'elles
envoient à MA3, et le mode console (frappes clavier injectées dans la vraie
ligne de commande).

Les entrées **continues** — faders et roues — sont dans `FADERS_ENCODERS.md` :
ce sont deux mécaniques différentes, qu'on fait évoluer séparément.

⚠️ **La règle qui coûte le plus cher ici** : la ligne de commande de MA3
n'est **pas** un champ de texte. Chaque lettre y insère un MOT-CLÉ (E=Edit,
c=Channel, u=Update…). Une commande composée passe par **OSC**, jamais par le
clavier.

> 🧭 **Index de toute la doc technique** : [`README.md`](README.md) (quelle
> question → quel fichier). Avant de toucher au code : [`CONTRIBUTING.md`](../CONTRIBUTING.md)
> à la racine (méthode, règles de modification, pièges).
>
> ⚠️ **Deux protocoles à ne pas mélanger** : l'USB de la wing (`HARDWARE.md`) et
> l'OSC vers MA3 (`GRANDMA3_SYNC.md`). Quand l'un casse, on doit pouvoir lire
> l'autre sans le traverser.

---

## ⌨️ Appui court / appui long — automatique, pour TOUTES les touches

**Il n'y a rien à régler.** Chaque touche de la wing enfonce sa touche clavier à
l'appui et la relâche au relâchement : **la vraie durée est relayée**, et
grandMA3 décide seul de ce qu'il en fait.

Décision : appui court / appui long relayés **par défaut**, pour toutes les
touches, sans case à cocher — le comportement doit être transparent. (Une
première version enfermait ça dans une case « long » par touche.)

⚠️ Windows : jusqu'au 03/12/2026, une lettre seule, un chiffre seul ou « + » était
tapée même en appui long (Store maintenu sans effet, mesuré) ; elle est désormais
maintenue comme le reste — voir `docs/WINDOWS.md`, « Limites connues » (maintien de
Store dans grandMA3 non encore mesuré).

### Pourquoi c'est la bonne conception

Le comportement de maintien est **natif côté MA3**, pas côté wing :

| Touche MA3 | Appui court | Appui maintenu |
|---|---|---|
| `Clear` | efface la sélection | **ClearAll** |
| `Oops` | annule un pas | ouvre **l'historique** |

*(Pages officielles Clear Key / Oops Key du manuel installé.)*

On ne choisit donc pas une commande différente : on relaie fidèlement, MA3
tranche. **Conséquence** : si MA Lighting ajoute demain un comportement de
maintien sur une autre touche, **c'est déjà implémenté** — rien à cocher, rien
à mettre à jour.

### Comment c'est câblé

| Moment | Ce qui part |
|---|---|
| Appui sur le bouton wing | `hold_down` → la touche est **enfoncée** dans MA3 |
| Relâchement du bouton | `hold_up` → la touche est **relâchée** |

⚠️ **L'appariement se fait par BOUTON PHYSIQUE** (`MAINTIENS[btn_id] = spec`),
jamais en relisant le profil au relâchement. Le profil peut changer entre les
deux (mode apprentissage, chargement d'un autre profil) : relire donnerait un
autre raccourci, et **la touche d'origine resterait enfoncée dans MA3** — bien
pire qu'une frappe manquée. Le contrôle `test_appui_long_universel` rejoue précisément ce scénario.

🛟 **Filet** : l'assistant clavier relâche automatiquement toute touche tenue
plus de `HOLD_MAX_S`, au cas où un relâchement se perdrait (app redémarrée en
plein maintien, événement manqué).

### ❌ Ce qui a disparu avec ce choix

- la case **« long »** dans la carte Mode console ;
- l'endpoint `/api/console/hold` ;
- le champ de profil `console_hold` — **retiré automatiquement des profils
  existants** à la migration, pour ne pas laisser un réglage mort qui ferait
  croire qu'il agit encore.

## Mode console — écrire dans la vraie ligne de commande MA3

Objectif : Store / chiffres / Please s'affichent dans la ligne de commande MA3
(session Admin) et **Store + clic écran** fonctionne comme sur une console.

### Ce qui NE marche pas (impasses vérifiées)
- **OSC `/cmd`** : exécute les commandes mais ne les écrit jamais dans la ligne
  de commande interactive (conception MA3).
- **Web remote (port 8080, WebSocket keyboardEvent)** : c'est une session
  utilisateur SÉPARÉE (`Remote[Fixture]`, pas `Admin`), et les frappes n'y
  atteignent même pas la ligne de commande. Plus : limite de connexions basse
  qui entre en conflit avec l'accès navigateur de l'utilisateur. Abandonné.

### Ce qui marche : injection clavier système

Un événement clavier système posté directement au process MA3
(`CGEventPostToPid` sur macOS, `SendInput` sur Windows). Deux process :

> 🔒 **Depuis le 25/09/2026, l'assistant présente un jeton d'API** à chaque
> requête (`wing_jeton.ouvrir`), lu dans le fichier `api_jeton` que le serveur
> écrit en 0600 au démarrage, et relu sur un refus 403 (app relancée). Un
> assistant **ancien**, sans jeton, est refusé : **plus aucune frappe ne part**.
> Toute modification du serveur qui touche au jeton impose donc de
> reconstruire l'assistant (`build_app.sh`). Voir `ARCHITECTURE.md`, « Le
> serveur HTTP : deux garde-fous ».

```
wing_server (utilisateur)        assistant clavier (utilisateur)
  ├ USB / OSC / DMX / LED           ├ poll GET /api/keystrokes
  └ file de frappes  ──HTTP──▶      └ frappe posée au PID de MA3
```

- l'assistant clavier est un **bundle séparé** : c'est lui qui détient
  l'autorisation Accessibilité, liée à sa signature (voir `ARCHITECTURE.md`).
- frappes : chiffres / lettres, Please → Enter, Oops → Backspace… ; caractères
  consécutifs regroupés en une frappe.
- table token → touche dans le profil (`console_keys`, Store = « s » par défaut).
- **Prérequis macOS** : l'assistant clavier autorisé dans Réglages Système →
  Confidentialité et sécurité → Accessibilité. Sinon l'injection est bloquée.
- **Prérequis MA3** : ShCuts actif, et la frappe attendue assignée au mot-clé
  côté MA3 (« s » → Store, par exemple).
- ⚠️ **macOS n'exige pas que MA3 soit au premier plan** (`CGEventPostToPid`) ;
  **Windows si** — voir `WINDOWS.md`, « Assistant clavier Windows ».

---


## Reprise du bridge après un apprentissage / une configuration guidée

Quand le bridge est actif et qu'on lance l'apprentissage (mode `learn`, dont la
configuration guidée de l'onglet Touches), le bridge est suspendu pendant la
capture. Avant, il restait inactif à la fin. Désormais `_post_mode`
(`wing_handler.py`) arme `STATE["resume_mode"] = "bridge"` quand on passe de
`bridge` à `learn`, et la sortie de `learn` vers `idle` rebascule en `bridge`
(même mécanisme que la reprise après un arrachage de câble). Fin normale et
annulation (« Arrêter ») passent par le même appel, donc la reprise couvre les
deux. La configuration guidée (`assistantArreter`, `ui/touches.js`) ne quittait
jamais `learn` toute seule : elle envoie maintenant `idle`, mais seulement si
c'est elle qui a lancé `learn` et que la reprise est armée (`reprise_armee` dans
`/api/status`), pour ne rien changer quand l'option est décochée. Garde-fous :
pas de reprise si la wing est absente à la fin, et `usb_loop` efface
`resume_mode` si la wing est arrachée pendant `learn` (pas de reprise fantôme au
rebranchement). L'option est un réglage machine, `reprise_bridge_apres_guide`
(`settings.json`, cochée par défaut), case « Configuration guidée » de l'onglet
Paramètres, route `/api/reprise_bridge`. Contrôle : `_reprise_apres_guide`
dans `smoke_hardware.py` (section 23). Non éprouvé sur une vraie wing : voir
`docs/ETAT_PROJET.md`.

Exclusion mutuelle des deux modes : un seul à la fois. Le bouton du mode en cours devient son propre bouton d'arrêt (« ⏹ Arrêter l'apprentissage » / « ⏹ Arrêter la configuration guidée ») et l'autre est grisé ; l'état des deux boutons vient d'une seule fonction pure, `etatBoutonsApprentissage` (`ui/touches.js`), appelée par `poll()` et par les gestionnaires (après un F5 pendant un apprentissage, l'assistant est perdu : apprentissage simple). Contrôle : (h) dans la section 23.

## Changement de page + migration des raccourcis

### Les deux chemins, par un seul token

Relevé sur la Command Section de MA3 : **`Page +` = `PageUp`**, **`Page -` =
`PageDown`**. Ajoutés aux défauts :

```python
"Next Page":     "pageup",
"Previous Page": "pagedown",
```

**Astuce de nommage, à ne pas défaire** : le TOKEN est la commande MA3 valide
(`Next Page`, doc officielle), et la table le traduit en frappe. Le même
bouton marche donc par les deux chemins, sans configuration :

| Mode | Chemin |
|---|---|
| console | frappe `PageUp` / `PageDown` |
| OSC pur | commande `Next Page` telle quelle |

Nommer le token `Page+` aurait cassé le second cas : c'est un **libellé de
touche**, pas une commande de ligne de commande. ⚠️ `Previous Page` comme
commande OSC reste **non vérifiée** (la frappe, elle, est confirmée).

### Piège : `migrate_profile` n'ajoutait pas les nouveaux raccourcis

Un profil déjà enregistré restait éternellement privé de tout ajout à la table
par défaut : la nouveauté ne profitait qu'aux profils NEUFS.

**Règle** : `migrate_profile()` complète les raccourcis manquants depuis
`CONSOLE_KEY_DEFAULTS`, en `setdefault` — **jamais d'écrasement** (une
personnalisation `Store=F5` est conservée, un désassignement volontaire `""` est
respecté, la migration est idempotente).

➡️ Conséquence : **tout ajout à `CONSOLE_KEY_DEFAULTS` se propage
automatiquement** aux profils existants au prochain chargement.


## Commandes complètes en mode console

**Question de départ** : « pour mapper Page+/Page−, il suffit de le mapper comme
n'importe quel hardkey, non ? » — **oui pour l'OSC, non pour le mode console**,
et la vérification a révélé un piège plus large.

Le formulaire d'assignation a **déjà un champ libre** (`assignVal`, type
« Commande MA3 ») : n'importe quel texte peut être assigné à n'importe quel
bouton. Rien à ajouter de ce côté. Mot-clé officiel pour la page suivante :
**`Next Page`** ([doc MA](https://help.malighting.com/grandMA3/2.2/HTML/keyword_page.html)),
`Page 2` pour une page précise. ⚠️ `Previous Page` est une **déduction par
symétrie, NON vérifiée** — à tester dans la ligne de commande MA3.

**Le piège** : en mode console, un token sans raccourci clavier était
**ignoré en silence**. Toute commande assignée hors de la liste figée de la
carte Mode console devenait donc muette dès le mode console activé, avec pour
seule trace une ligne de journal.

**Règle adoptée, calquée sur une vraie console** :

| Valeur assignée | Mode console | OSC pur |
|---|---|---|
| **un seul mot** connu (`Store`) | frappe clavier | mise en buffer |
| **un seul mot** sans raccourci (`Inconnu`) | ignoré *(inchangé)* | OSC |
| **plusieurs mots** (`Next Page`, `Go+ Exec 5`) | **OSC direct** | OSC |

Un mot = une TOUCHE de la ligne de commande. Plusieurs mots = une COMMANDE
complète, qui s'exécute. Testé en isolation sur les deux modes et les cinq cas.

⚠️ C'est le même chemin de code que le bug du `Go+` tapé en toutes lettres : le
contrôle OSC-direct des executors reste **avant** la recherche de raccourci, et
cette nouvelle règle vient **après**, en dernier recours. Ne pas réordonner.

⚠️ **Ce contrôle OSC-direct lui-même reconnaissait trop peu de commandes**
(corrigé le 13/09/2026) : `handle_button_bridge` le décidait par une liste
figée de préfixes (`"Go+"`, `"Go-"`, `"Pause"`, `"Top"`) au lieu de
`core._RE_EXEC_CMD`, la regex générale (`<Verbe> [On|Off] Executor <n>`) déjà
utilisée par `handle_button_release` et par la branche bridge. Une commande
libre comme `Flash Executor 105` échappait donc à `token_selon_ma3` en mode
console — elle partait en OSC BRUTE, sans le suffixe `On` que MA3 exige pour
une fonction maintenue — alors qu'elle y serait passée normalement partout
ailleurs. Corrigé : même regex aux trois endroits. Contrôle
`test_verbe_executor` (smoke_ma3_sync.py, §14).

💡 Piège de TEST : l'anti-rebond (60 ms) filtre deux appuis successifs sur la
même touche. Dans un test automatisé, vider `_btn_last_event` entre les passes,
sinon la seconde série semble ne rien faire.


### Autres pièges du mode console

- **AZERTY** : lettres seules = disposition réelle du clavier (UCKeyTranslate) ;
  raccourcis à modificateur (Ctrl+Z…) = **position US/QWERTY** (MA3 range ses
  défauts comme ça). Touches F = flag **Fn** forcé (sinon macOS = volume).
- **Règle d'or** : dans la table console, écrire exactement ce que MA3 affiche.
- Table MA3 lue depuis
  `<install MA3>/gma3_library/userprofiles/keyboardshortcuts/KeyboardShortCuts.xml`.
- **Prérequis, vécu en test réel Windows (19/09/2026)** : sur un profil
  utilisateur MA3 tout neuf (jamais touché aux raccourcis clavier), ce dossier
  est **vide** — `KeyboardShortCuts.xml` n'existe que si la console l'a
  **déjà exporté au moins une fois elle-même**. Sans ce fichier,
  `shcuts_envoyer()` (`wing_raccourcis.py`, `_shcuts_gabarit()`) répond
  `possible: false` et n'écrit rien — le carton « Raccourcis clavier » de la Mise en route l'affiche
  maintenant en clair. Ce n'est pas contournable côté app : sans gabarit
  MA3, impossible de connaître la numérotation des 82 raccourcis ni de
  préserver intacts les 33 que Wing Bridge ne gère pas (règle 3, en tête de
  `wing_raccourcis.py`) — écrire un fichier de zéro écraserait ces 33-là.
- `Ctrl+M` = piège Enter (irréparable). `Alt+A` = conflit Camera Pivot → Assign
  remis sur `Ctrl+Alt+V`. Backup (`0x05`) → `Menu` (F12).
- **Piège : ordre du check OSC-direct.** `handle_button_bridge()` vérifiait le
  raccourci clavier AVANT le cas exécutor OSC-direct. Un mapping clavier laissé
  sur le token exact `Go+` court-circuitait l'exécution réelle et **tapait
  littéralement** « Go+ » au lieu de l'exécuter. Règle : le check OSC-direct
  passe en premier ; `Go+` / `Go-` / `Pause` sont aussi retirés de la liste
  mappable de `renderConsoleKeys()` — les y laisser n'invite qu'à recréer le bug.
- **Piège : anti-rebond bouton.** Un seul appui physique sur Go+ déclenchait
  plusieurs Go+ (plusieurs cues sautées d'un coup) : le poll USB (~60 Hz)
  produit parfois plusieurs événements `pressed` pour un appui réel (rebond
  mécanique, duplication protocole). Règle : `_debounced(btn_id,
  "press"|"release")` ignore tout nouvel événement du MÊME type sur le MÊME
  bouton à moins de `BTN_DEBOUNCE_S` (0,06 s) du précédent — appui et
  relâchement suivis **séparément**, sinon le relâchement légitime d'un clic
  bref se fait avaler par le minuteur de son propre appui.

### Touches → executor : fonction configurable

Syntaxe MA3 : `Go+ Executor 101` (**pas** `Go+ Exec 1.101`). Boutons 101-106 →
Executor 101-106 ; boutons 1-6 → Executor **201-206**.

MA3 permet d'assigner à CHAQUE executor sa propre fonction de déclenchement —
`Go+` n'est qu'une option. L'onglet Touches, type « Executor 2-rôles », propose
un menu **Fonction** (`EXEC_FUNCS`) :

- **Coup unique** → `<Fonction> Executor N` : `Go+`, `Go-`, `Toggle`, `Off`,
  `Pause`.
- **Maintenu** (`MOMENTARY_FUNCS`) → `<Fonction> On Executor N` à l'appui,
  `<Fonction> Off Executor N` au relâchement (sinon l'executor **reste bloqué
  actif**) : `Flash`, `Temp`, `Swap`. Géré par `handle_button_release()`,
  détection par motif regex `_MOMENTARY_RE` sur la commande stockée.

  ⚠️ **Avec la sonde MA3 active, le Off est décidé À L'APPUI**, pas au
  relâchement : `_memoriser_off()` (`wing_boutons.py`) calcule
  `token_selon_ma3(token, "relachement")` au moment du On et le range dans
  `etat.E.OFF_EN_ATTENTE[btn_id]` ; le relâchement le rejoue tel quel. Même
  principe que `MAINTIENS` pour le clavier. Avant (jusqu'au 10/11/2026), le
  relâchement **redemandait à MA3** : une page tournée de l'autre main pendant
  un Flash maintenu, ou une sonde périmée (`MA3_ETAT_PEREMPTION_S`), rendait
  `None` → aucun Off → executor bloqué allumé. Contrôle §12 du test de fumée,
  cas « page tournée pendant le maintien », vu rouge par réinjection.

⚠️ **`Swap`, pas `Swop`** : `Swap` agit au niveau executor/master (le bon) ;
`Swop` au niveau gradateur de fixture — deux mots-clés MA3 distincts, faux sens.
Syntaxes confirmées au manuel : `Flash On/Off Executor N`, `Temp On/Off
Executor N`, `Swap On/Off Executor N`, `Toggle Executor N` (un seul mot bascule
l'état). Migration : l'abréviation fautive `Go+ Exec 101` (sans « utor ») est
normalisée par `migrate_profile()`, comme le cas avec préfixe de page.

### Filet anti-touche-bloquée (assistant clavier)

Le maintien réel d'une frappe (`key_down` / `key_up`) passe par l'état `_held`
de l'assistant clavier. `release_stuck_holds()`, appelé à chaque tour de boucle,
relâche automatiquement toute touche maintenue plus de `HOLD_MAX_S` sans
relâchement reçu (release perdu, app redémarrée en plein maintien). Double appui
sur une touche déjà maintenue → ignoré. `key_down` sur un spec sans vrai keycode
(repli unicode) → repli sur un tap normal + avertissement journalisé, jamais
d'échec silencieux.

⚠️ Le minutage `press` / `release` doit rester **identique** au tap historique :
un refactor a déjà fusionné par erreur les délais `0,03 s` / `0,02 s`.

---

# 📒 La table des raccourcis — pourquoi chaque valeur est ce qu'elle est

> Ces sections accueillent ce qui vivait en commentaires dans
> `src/wing_mapper.py`. Le code n'en garde que la RÈGLE, en deux lignes, et un
> renvoi vers ici. **Le contrôle `test_renvois_doc` du test de fumée refuse tout
> renvoi qui ne résout pas** : ces titres ne peuvent donc plus être renommés en
> silence.

## Liste blanche des frappes (25/09/2026)

Une frappe de `console_keys` part dans le **XML des raccourcis de MA3** et dans
une commande **OSC** `Set KeyboardShortcut n Property "Shortcut" "<frappe>"`.
Avant l'audit du 25/09/2026, aucun filtre : un `<` corrompait le XML, un `"`
sortait de la chaîne OSC (la commande piégée d'un profil importé serait partie
telle quelle vers MA3 — reproduit dans le contrôle `test_raccourcis_filtres`).

`wing_mapper.raccourci_valide()` n'accepte plus que ce que l'assistant sait
taper : des modificateurs connus (`MODIFICATEURS_RACCOURCI`), puis une touche
nommée connue (`TOUCHES_NOMMEES`) ou **un** caractère seul — `é`, `ç`… d'une
disposition AZERTY restent permis, `< > " & \` jamais. Les deux ensembles
recopient les tables des deux assistants ; le contrôle vérifie qu'ils restent
identiques. Trois portes :

| Porte | Frappe refusée → |
|---|---|
| chargement / import d'un profil (`valider_types`) | remplacée par le défaut de l'app pour ce token, journalisée |
| route `/api/console/key` | refusée, avec une raison affichable |
| écriture vers MA3 (`wing_raccourcis`) | non écrite, journalisée (défense en profondeur) ; `<`/`>` échappés dans le XML |

⚠️ La table **`double_clic`** n'est pas concernée : elle contient des
**commandes** MA3, par conception — un profil importé reste l'équivalent d'une
macro, à ne charger que de source sûre.

## Un raccourci ne se corrige jamais sur la seule foi du fichier de MA3

`KeyboardShortCuts.xml` liste **une** liaison, pas la seule : MA3 en reconnaît
d'autres qui n'y figurent pas. Un écart avec ce fichier est une **information**,
jamais une preuve de faute — c'est pourquoi le contrôle `test_raccourcis_uniques` les signale en note
et n'échoue jamais dessus.

⚠️ **Payé une fois.** « Clear » a été « corrigé » de `Delete` en `Backspace` au
motif que les deux profils installés disaient Backspace pour le KeyCode OOPS.
**Régression immédiate** : `Ctrl+Z` fonctionnait parfaitement sur la console
(appui court = pas en arrière, appui long = menu). Le comportement observé sur la
console prime sur le fichier.

## Go+, Go-, Pause : grandes touches

(Établi le 07/12/2026.) grandMA3 a DEUX familles de touches Go. Le défaut de l'app visait la mauvaise.

| Touche MA3 | KeyCode | Effet (manuel 2.5 installé, `virtual_keys.xml`) | Raccourci par défaut MA3 |
|---|---|---|---|
| petite « Go+ \| Temp » | `GO` | ENTRE le mot-clé « Go+ » dans la ligne de commande (il faut ensuite valider) | `Ctrl+G` |
| **grande « Go+ [large] »** | **`DEF_GO`** | **exécute `Go+` IMMÉDIATEMENT sur l'executor sélectionné** | `Space` |
| petite Go- / Pause | `GOBACK` / `PAUSE` | entrent le mot-clé | `Ctrl+Alt+G` / `Ctrl+P` |
| **grandes Go- / Pause** | **`DEF_GOBACK` / `DEF_PAUSE`** | exécution immédiate | `Ctrl+Space` / `Alt+Space` |

Le bouton Go+ de la wing est la GRANDE touche. L'app envoyait `Ctrl+G` (la petite) :
« Go+ » s'affichait dans la barre, rien ne partait (constaté sur un Mac réel, le
07/12/2026). Défauts désormais : **Go+ = `space`**, **Pause = `Alt+space`**,
**Go- = `Alt+b`**, et `TOKEN_VERS_KEYCODE` : `Go+ → DEF_GO`,
`Go- → DEF_GOBACK`, `Pause → DEF_PAUSE`.

🔬 **Mesuré sur un Mac (macOS 27, grandMA3, clavier physique)** : `Espace` fait un
Go+ direct, `Alt+Espace` une Pause directe ; `Cmd+Espace` ouvre Spotlight ;
**`Ctrl+Espace` ne fait RIEN** (raccourci système de macOS, changement de source
de saisie) — d'où un autre raccourci pour Go-. `Shift+Space` marche mais
**Shift fait apparaître les options de Shift** dans MA3 (mesuré, déroutant) ;
retenu : **`Alt+B`** (B comme Back), libre dans MA3 et de la même famille que
`Alt+G` (Goto) et `Alt+T` (Stomp). Le défaut de MA3 pour `DEF_GOBACK` reste
`Ctrl+Space` : l'app écrit donc `Alt+B` dans `WingBridge.xml`, ce qui apparaît
comme un écart INFORMATIF au contrôle 17.

⚠️ **Non vérifié** : `Alt+Space` sous **Windows** (ouvre le menu système d'une
fenêtre : à mesurer avec l'assistant clavier), `Alt+B` (Go-) et Go+/Pause via l'assistant avec la wing
sous Windows (sur Mac : Go+ et Pause mesurés avec la wing).

🐛 **MA3 a VIDÉ le raccourci de Go+** (07/12/2026, Mac) : après l'envoi de
`Shift+Space` pour Go-, la ligne `DEF_GO` n'avait plus AUCUNE frappe dans MA3
(cause probable, non prouvée : MA3 retire `Space` de Go+ quand une frappe voisine
est attribuée ailleurs). L'app répondait « à jour » et ne le restaurait pas : la
jointure avec la sonde (`_shcuts_ma3_reel`) IGNORAIT les entrées sans frappe, donc
`non_applique` ne les voyait jamais. Corrigé : une entrée vide est enregistrée
VIDE, démentie, et ré-émise par l'envoi (contrôle `test_shcuts_sonde`, cas b-ter).

Migration : `RACCOURCIS_CORRIGES` remplace les anciens défauts (`Ctrl+G`,
`Ctrl+Alt+G`, `Ctrl+P`) seulement s'ils sont restés EXACTEMENT tels quels ; un
raccourci choisi par l'utilisateur n'est pas touché.

## Set valait « o », le raccourci de Off — le pire des deux

`Set` a été réglé un temps sur `o`, c'est-à-dire **exactement** le raccourci de
`Off` quinze lignes plus bas dans la même table. Un bouton réglé
sur Set **coupait donc l'executor** au lieu d'ouvrir la saisie de valeur : il ne
faisait pas *rien*, il faisait *autre chose* — le mode de panne le plus coûteux.

Trouvé en comptant les doublons de la table (un seul : « o » ×2), puis tranché
par le profil de raccourcis ACTIF de MA3 : `SET=Q`, `OFF=O`. C'est « Off » qui
avait raison. Le contrôle `test_raccourcis_uniques` interdit désormais tout doublon.

## Conflits de disposition clavier : Align et Assign

Deux valeurs ne sont pas celles qu'on attendrait, et c'est délibéré :

| Token | Valeur | Pourquoi pas l'évidente |
|---|---|---|
| `Align` | `Ctrl+B` | `Ctrl+A` pose problème dans MA3 selon la disposition (AZERTY/QWERTY) ; remappé ainsi dans le profil MA3 |
| `Assign` | `Ctrl+Alt+V` | `Alt+A` entrait en conflit avec « Camera Set Pivot » en vue 3D |

## « Next Page » : le token est la COMMANDE, pas le libellé de touche

Le token est `Next Page` — la commande MA3 valide de la doc officielle — et la
table le traduit en frappe `pageup`. Résultat : **le même bouton marche par les
deux chemins sans configuration.**

- mode console → frappe `PageUp` / `PageDown` (relevés sur la Command Section)
- OSC pur → la commande « Next Page » part telle quelle

⚠️ Le nommer « Page+ » aurait cassé le second cas : ce n'est pas une commande
valide en ligne de commande, seulement un libellé de touche. 🔎 `Previous Page`
en OSC reste **non vérifié** ; la frappe, elle, l'est.

## Les touches laissées VIDES exprès

`Fix`, `Temp`, `Top`, `View`, `Effect`, `Macro`, `Executor` n'ont **aucun**
raccourci clavier dans MA3 (vérifié dans sa table). Elles sont laissées vides,
pas retirées :

- elles apparaissent dans la carte Mode console, donc l'utilisateur voit
  qu'elles existent et peut y mettre son propre raccourci s'il en définit un ;
- en OSC pur elles fonctionnent déjà (le token part comme commande) ;
- en mode console sans raccourci, elles restent sans effet — **limite de MA3,
  pas de l'app**.

## Ponctuation seule : toujours le NOM de la touche (« - » → « minus »)

🐛 Vu sur Windows AZERTY, grandMA3 2.5.1.0 : les boutons « - » (et « . ») ne
faisaient rien, et MA3 affichait « Command Line — Illegal value : Set
KeyboardShortcut 136 Property "Shortcut" "…" ». Cause (lue dans le code, puis
reproduite) : une frappe saisie à la main comme caractère seul (« - ») partait
telle quelle dans `Set KeyboardShortcut <n> Property "Shortcut" "-"`, que MA3
refuse ; il attend le NOM de touche de sa table (`Minus`). La table par défaut,
elle, écrit déjà `minus`, `period`, `slash`.

| Où | Ce qui change |
|---|---|
| Saisie (`/api/console/key`, `wm.nommer_ponctuation`) | `- . / , ; = ' [ ] \`` sont enregistrés sous `minus period slash comma semicolon equal apostrophe leftbracket rightbracket grave` ; la route renvoie `key` et l'interface remet cette valeur dans le champ |
| Envoi (`_shcut_style_ma3`) | un caractère seul part sous le nom MA3 : `Minus Period Slash Comma Equal LeftBracket RightBracket` — **uniquement les noms vus dans `KeyboardShortCuts.xml`**. `;` `'` `` ` `` : aucun nom vu dans ce fichier, donc pas de traduction (comportement inchangé) |
| Conflit (`normaliser_frappe`) | « - » et « minus » sont la même frappe |

**Ce que l'assistant clavier tape (lecture du code, rien d'exécuté sur Windows) :**
« minus » est dans `NAMED_VK` (VK 0xBD, position physique, indépendante de la
disposition) ; un « - » seul n'y est pas et passe par `type_char` →
`VkKeyScanW`, donc par la touche que la DISPOSITION active associe au
caractère. Les deux ne sont donc pas garantis identiques. Que la touche
physique « - » d'AZERTY soit la touche « 6 » (VK 0x36) est une connaissance du
clavier, **non vérifiée sur la machine**. Enregistrer « minus » aligne ce qui
est tapé sur ce que MA3 lit (sa table nomme des positions US).

**Mise à jour (17/11/2026, corrigée le 03/12/2026) — Windows : scancode de
position US pour la PONCTUATION seulement.** Le paragraphe ci-dessus
(« VK 0xBD, position physique ») est **faux** : mesuré sur Windows 11 AZERTY,
« minus » (VK 0xBD) a le scancode 0x00 et « semicolon » (0xBA) le 0x1B ; MA3 ne
réagissait pas. L'assistant clavier Windows injecte donc la ponctuation nommée
par SCANCODE de position US (`KEYEVENTF_SCANCODE`, table `NAMED_SCAN_US`) :
mesuré le 03/12/2026, « minus » → « - » apparaît. Le passage des lettres et
chiffres par scancode (17/11) était une **erreur pour les lettres** : sur AZERTY,
« a » par scancode US 0x1E ne donnait rien d'utile et le scancode US 0x10
(touche étiquetée A) donnait « At » — grandMA3 lit la lettre produite par la
disposition, pas la position physique. Lettres et chiffres SEULS repartent donc
par VK de la disposition (chiffres : rangée du haut sans Maj) ; les modificateurs
restent en VK. **Mais la base d'un COMBO** (au moins un modificateur) **est lue en
position US** : mesuré le 03/12/2026, « Ctrl+M » (Move) ne faisait rien avec la
base par VK (MA3 recevait « Ctrl+Semicolon ») et marchait avec le scancode US
0x32. Règle mesurée : ponctuation et base de combo = position US ; lettres et
chiffres seuls = disposition. Détail et mesures : `WINDOWS.md`, sections
« Ponctuation : scancode de position US ; lettres et chiffres : disposition » et
« Base d'un combo ». **Non vérifié** : chiffres, « + », autres signes de
ponctuation que « minus », combos autres que Ctrl+M (Ctrl+Z, Alt+S…),
majuscules, claviers QWERTZ/autres. macOS : voir la mesure du 03-04/12/2026 plus bas.
⚠️ **Limite connue (audit 03/12/2026, lecture seule, non observée sur Mac)** : la
normalisation côté serveur (`nommer_ponctuation`) vaut pour les deux
plateformes. Un « - » saisi à la main est stocké « minus » ; sur macOS, il part
donc par key code de position US et non plus par la disposition (`LAYOUT`).
Effet réel sur un Mac AZERTY : voir la mesure plus bas (`minus` = « - », OK). Même limite pour le bouton « Retirer
le composant de capture » (Windows) : jamais exécuté, voir `docs/WINDOWS.md`.

**« + » : pas la cause, traitement inchangé.** Le token « + » n'est pas dans
`TOKEN_VERS_KEYCODE` ; son KeyCode serait « + », absent de la table de MA3 : il
n'est jamais envoyé (voir la section suivante). `_shcut_style_ma3("+")`
renvoyait bien une chaîne vide (« + » coupé sur « + »), mais ce chemin n'est pas
atteint ; la fonction renvoie désormais « + » (jamais vide), et l'envoi refuse
toute frappe vide. Traduction de « + » en `Equal` ou `kpAdd` : non vérifié sur
la console, non faite.

## Le nom vient de l'ÉTIQUETTE, pas du mot-clé — Exec, SelFix, Highlt

Piège de la même famille que « Focus » → « Focus1 ». Vérifié dans le manuel
installé :

| Écrit | Réel | Ce qui se passait |
|---|---|---|
| `Exec` | **`Executor`** | La TOUCHE de MA3 s'appelle bien « Exec » (manuel : « Press MA + X16 \| Exec »), mais le mot-clé de commande est `Executor`. Un bouton réglé sur « Exec » était **mort** : ni mot-clé valide, ni raccourci clavier |
| `SelFix` | **`SelectFixtures`** | idem, le mot-clé complet |
| `Highlt` | *(retiré)* | DOUBLON de `Highlight`, même frappe « h », et inexistant comme mot-clé |

Les profils existants sont migrés automatiquement (`TOKENS_RENOMMES`).

## Pourquoi « + » n'est pas dans TOKEN_VERS_KEYCODE

L'app note cette touche « + » (le pavé numérique, identique sur toutes les
dispositions) ; MA3 nomme la même touche `kpAdd`, et réserve `Equal` au clavier
principal. Les deux disent la même chose sous deux noms, **mais l'app ne sait
pas le prouver** — et l'ajouter faisait écrire « + » PAR-DESSUS « Equal », donc
perdre le « + » du clavier principal. Vu au banc d'essai, avant d'atteindre la
vraie console.

⚠️ Tant qu'on n'a pas la table d'équivalence des noms de touches de MA3, on n'y
touche pas : **ça fonctionne déjà.**

⚠️ Au passage : `GO_PLUS` et `GO_MINUS` **n'existent pas** dans MA3 — inventés
par symétrie avec les noms de l'app. Le fichier réel dit `GO` et `GOBACK`. Ces
deux touches passaient donc pour inconnues de MA3, donc n'étaient jamais
comparées ni envoyées.

## Les écarts assumés : un mécanisme vide, et c'est un résultat

`ECARTS_ASSUMES` permet de ne PAS pousser une touche vers MA3 quand l'app tape
volontairement autre chose et que ça marche. **Il est vide aujourd'hui.**

« Oops » y a figuré une demi-journée, au motif que l'app tapait `Ctrl+Z` quand
MA3 déclarait `Backspace`. En lisant le fichier COMPLET, la vérité est apparue :
**MA3 accepte plusieurs raccourcis pour un même KeyCode**, et OOPS en a bien
deux — `Ctrl+Z` ET `Backspace`. Il n'y avait jamais eu d'écart ; c'est le
parseur qui n'en gardait qu'un.

⚠️ **L'exclusion suit la VALEUR, pas le token.** La version précédente excluait
le token quoi qu'il arrive : « Assign » remplacé par Ctrl+Alt+B, clic « Envoyer
les raccourcis »… et rien ne partait, pendant que le bouton affichait « MA3 est
déjà d'accord ». Un réglage avalé en silence, doublé d'un message faux. Une
entrée de trop ici **supprime la possibilité de modifier la touche**.

## RACCOURCIS_CORRIGES : ne corriger que ce qui est DÉMONTRÉ faux

Cette table remet droit un défaut faux **déjà enregistré dans un profil**, et
seulement s'il est resté à sa valeur d'origine — si l'utilisateur a mis autre
chose, c'est son choix et on n'y touche pas.

Un simple `setdefault` ne suffisait pas : la clé EXISTE déjà dans les profils
enregistrés, avec la mauvaise valeur. Sans cette table, corriger un défaut
n'aurait profité qu'aux profils NEUFS — le piège rencontré avec « Next Page ».

⚠️ **N'y inscrire QUE des défauts démontrés faux.** « Oops : Ctrl+Z → Backspace »
y a figuré une heure, et c'était une régression (voir plus haut). Un écart avec
`KeyboardShortCuts.xml` ne suffit PAS : il faut que la touche soit constatée
cassée, ou qu'elle fasse le travail d'une autre.

## Double-appui → commande MA3 (table `double_clic`)

**Deux appuis rapprochés (≤ 0,45 s, `DOUBLE_APPUI_S`) sur la MÊME touche
envoient une commande MA3 dédiée en OSC** — indépendamment de ce que fait
l'appui simple sur cette touche. Défaut : **Menu ×2 → `SaveShow`**, comme sur
une command wing physique.

⚠️ **Ce que ce mécanisme n'est PAS.** La commande de double-appui part en OSC
(`/cmd`, comme n'importe quelle commande composée), **jamais par une frappe
clavier relayée** — contrairement à la colonne « Raccourci clavier » du même
tableau. Elle attend donc un **mot-clé MA3 complet** (`SaveShow`, `Highlight`,
son abréviation `Hi`…), pas une touche (`H`, `F5`…). Confusion déjà vécue : `H`
mis en pensant activer Highlight — MA3 a reçu la commande `H`, qui est
l'**abréviation du mot-clé `Help`** (manuel MA3,
`keyword_help.html` : *« Type the shortcut H »*), pas de Highlight (dont
l'abréviation est `Hi`, pas `H` — `keyword_highlight.html`). Le champ de
l'interface (onglet Touches) porte un placeholder et une info-bulle pour éviter
ce piège, en plus de cette section.

**Indexé par TOKEN** (`"Menu"`), **pas par code bouton brut** (`"0x05"`). Une
première version indexait par le code : un défaut réel, puisque **ce code est
propre à chaque wing** (`CONTRIBUTING.md` : « Every wing is different ») —
une autre wing peut avoir un code différent pour Menu, ou 0x05 sur un tout autre
bouton. Indexer par token
fait suivre le double-appui au BOUTON tel qu'assigné, jamais à sa position
physique. `wing_mapper.migrate_profile()` convertit les profils à l'ancienne
forme (`{"0x05": "SaveShow"}` → `{"Menu": "SaveShow"}`) via le mapping
`buttons` de CE MÊME profil — donc vers le token qu'IL a réellement à ce code,
pas une valeur supposée.

**Détection** (`wing_boutons.py::handle_button_bridge`) : le token du bouton
est résolu AVANT de décider quoi faire du double-clic (il faut le connaître
pour distinguer un `__ENCn_PUSH__`, qui a son propre mécanisme de bascule de
groupe 5-8, des autres boutons). Au premier appui, le flux normal s'exécute
sans savoir qu'un second va suivre — retarder chaque appui simple pour
« attendre de voir » introduirait une latence perceptible sur TOUS les appuis,
pas seulement les doubles. Au second appui dans la fenêtre, la fonction
retourne AVANT le traitement normal (mode console compris) et envoie la
commande de double-appui à la place.

⚠️ **Effet de bord du premier appui + correctif Escape.** Sur Menu
spécifiquement : le premier appui du double-clic tape quand même son F12 normal,
qui OUVRE l'écran Menu de MA3, avant que le second appui n'envoie `SaveShow`.
`SaveShow` sauvegarde mais ne referme pas cet écran déjà ouvert (« le menu reste
ouvert »). Corrigé en envoyant un `Escape` (tap, `enqueue_key`) juste après la
commande de double-appui. Escape est un « coup sec » sans effet de bord s'il n'y
a rien à fermer — envoyé pour TOUTE commande de double-appui, pas seulement
`SaveShow`. Non-régression vérifiée : un appui SIMPLE sur Menu ouvre toujours
l'écran normalement (le code qui envoie Escape est dans la branche `double`
uniquement) ; un appui simple sur une touche verbe du mode console (`Store`)
tape toujours sa frappe normalement, sans interférence.

**UI** (onglet Touches, colonne « Double-appui → commande MA3 ») : texte libre
par bouton, persistant dans le profil (`POST /api/double_clic`), vide =
désactivé (comme `console_keys`). Absent pour `__ENCn_PUSH__` (roues) : leur
double-clic est câblé en dur sur les groupes 5-8, pas configurable ici — voir
`FADERS_ENCODERS.md`.

⚠️ **Ne pas re-supprimer ce mécanisme en le croyant redondant.** Il l'a été
une fois, au motif que « Menu ×2 suffit désormais nativement dans MA3 » — écrit
comme un fait, sans preuve. Vérification faite ensuite : MA3 a **bien** un Quick
Save natif sur double-appui Menu (`sfh_save.html` : *« Pressing Menu 2x quickly
also creates a Quick Save »*), **mais il ne se déclenche QUE par le bouton Menu
à l'écran (souris)** — jamais par la frappe `F12`. Vérifié sur le clavier
physique du Mac, MA3 au premier plan, sans aucun relais : double-`F12` produit
deux entrées `Menu "MenuSelector"` dans l'historique de commande MA3, jamais un
`SaveShow`. Le relais maison (commande OSC `SaveShow` au double-appui) reste
donc **nécessaire**.

⚠️ **La casse n'était PAS corrigée à l'enregistrement** (corrigé le
13/09/2026) : `POST /api/double_clic` stockait la commande telle quelle,
contrairement à `POST /api/assign` qui applique `core.corriger_casse()`
depuis longtemps. Un mot-clé mal capitalisé (`saveshow` au lieu de
`SaveShow`) échoue en SILENCE — la commande de double-appui part justement en
OSC direct, jamais par une frappe relayée, donc exactement aussi exposée à ce
piège qu'une assignation normale. Corrigé : même correction de casse, même
convention de journal que `_post_assign` (`journal.console.double_appui_casse`
si une correction a eu lieu). Contrôle `test_double_clic_casse`
(smoke_raccourcis.py, §59).

### `cmd_buf` : lecture et écriture doivent rester cohérentes (13/09/2026)

Le buffer de commande du mode bridge (`STATE["cmd_buf"]`, Store/chiffres/
Please, voir `wing_boutons.handle_button_bridge`) est lu ET écrit depuis
**deux endroits distincts qui ne se coordonnaient pas** : `handle_button_bridge`
elle-même (une frappe en cours) et `POST /api/mode` (`_post_mode`, qui remet
`cmd_buf` à `""` au passage en mode bridge). `handle_button_bridge` lisait
`cmd_buf` une seule fois, tout en haut de la fonction, sous verrou — puis
écrivait dessus bien plus loin, HORS verrou, sur cette valeur potentiellement
périmée ; `_post_mode`, lui, n'écrivait jamais sous verrou du tout. Une frappe
en cours pendant un changement de mode pouvait donc faire réapparaître une
commande périmée juste après la remise à zéro voulue par `_post_mode`.

**Corrigé** : chaque écriture de `cmd_buf` dans `handle_button_bridge` relit
`STATE["cmd_buf"]` fraîchement et écrit dans le MÊME bloc `with etat.E.LOCK:` —
jamais sur une valeur lue plus tôt dans la fonction. `_post_mode` entoure de
même toutes ses écritures de `STATE` (`mode`, `resume_mode`, `last_event`,
`cmd_buf`) de `etat.E.LOCK`. Vérifié par AUDIT DE SOURCE, pas par un contrôle
comportemental : la fenêtre de course tient en quelques instructions, trop
étroite pour qu'un test à quelques threads l'expose de façon fiable via le
seul GIL (même limite déjà rencontrée pour le verrou de `connect_wing()` —
voir `docs/ARCHITECTURE.md`). Contrôle `test_cmd_buf_verrouille`
(smoke_raccourcis.py, §58).

## Horodatage du dernier envoi réussi des raccourcis

**Rien ne disait si le bouton « ⌨ Envoyer les raccourcis vers MA3 » (onglet
Touches) avait déjà été cliqué.** Un utilisateur qui installe le plugin puis
oublie cette étape voit une wing qui semble fonctionner (l'OSC pur marche
déjà) mais dont les touches « mode console » (Store, chiffres, Please…)
restent muettes dans MA3 — sans le moindre signal.

`SETTINGS["shcuts_horodate"]` (epoch, `time.time()`, `None` = jamais) est posé
par `_marquer_shcuts_envoyes()` (wing_raccourcis.py) aux DEUX points de succès
de `shcuts_envoyer()` — « déjà d'accord » (`inchange: true`) ET « vraiment
envoyé ». **Réglage MACHINE (`etat.E.SETTINGS`), jamais le profil** : c'est
CE grandMA3, sur CETTE machine, qui a reçu la table à cet instant précis — un
profil qui l'embarquerait mentirait dès qu'on l'importe sur une autre
installation. Persisté par `save_settings()`, exposé dans `/api/status`
(coût nul : c'est un champ de plus dans une réponse déjà polluée, pas un
appel réseau de plus — contrairement à `/api/shcuts`, qui compare à la sonde
et n'est donc PAS appelé à chaque poll).

Affiché à deux endroits, un seul calcul (`formatHorodateRelatif()`,
`ui/touches.js`) :
- **Onglet Touches**, `#shcutsHorodate` — sous `#shcutsEtat`, mis à jour à
  CHAQUE poll (400 ms) pour que « il y a 2 min » devienne vraiment « il y a
  3 min » sans action de l'utilisateur. Volontairement séparé de
  `#shcutsEtat` : celui-ci n'est repeint que par `shcutsRafraichir()` (au
  chargement ou après un clic), sa comparaison à la sonde étant plus coûteuse.
- **Assistant de mise en route** (Paramètres → carte Firmware), étape
  « Envoie les raccourcis clavier vers grandMA3 » → voir
  `docs/GRANDMA3_SYNC.md`, section sur l'assistant.

⚠️ « Jamais envoyés » est mis EN ÉVIDENCE (couleur d'alerte), pas juste
affiché neutre — c'est le cas qui doit sauter aux yeux, exactement le
problème qui a motivé cet ajout.

Contrôle `test_shcuts` (smoke_raccourcis.py, §19-e) : vérifie que l'horodate
avance sur un envoi réel ET sur un « déjà à jour », qu'elle est bien écrite
sur disque (settings.json, dans un bac de test — jamais le vrai fichier de la
machine qui lance le test), et se RÉINJECTE : `_marquer_shcuts_envoyes()`
neutralisée → l'horodate doit rester figée, sinon le contrôle ne prouverait
rien.

### Capture d'écran réelle dans l'assistant

L'étape « Envoie les raccourcis » embarque une capture d'écran RÉELLE du
bouton `#btnShcuts` (pas une image inventée) — prise avec l'app en marche,
encadrée en rouge pour le désigner sans ambiguïté, en data URI directement
dans `wing_ui.html` (pas de nouvelle route serveur ni de fichier statique
séparé pour une seule image d'onboarding).

## Une frappe ne porte qu'une fonction : confirmation avant remplacement (17/11/2026)

Deux tokens sur la même frappe : MA3 ne saurait pas lequel déclencher (l'envoi
des raccourcis s'arrêtait déjà dans ce cas, mais tard et sans dire quoi
changer). La saisie le refuse maintenant **à la source** et demande à
l'utilisateur, au lieu de lui faire chercher les touches libres.

- **Comparaison** : `wing_mapper.normaliser_frappe()` — minuscules, espaces
  retirés, alias unifiés (`ctrl`/`control`/`ctl`, `cmd`/`command`,
  `alt`/`option`/`opt`), ordre des modificateurs sans importance. Chaîne vide :
  jamais en conflit. `conflit_raccourci(console_keys, token, cle)` rend le
  token qui porte déjà la frappe (autre que `token`) ou `None`. La forme
  normalisée ne sert qu'à comparer : ce qui est stocké et envoyé reste la
  frappe saisie.
- **Route** `POST /api/console/key` (`_post_console_key`) : conflit **sans**
  `"remplacer": true` → rien n'est modifié, réponse
  `{"ok": false, "conflit": "<autre token>", "raison": …}`. **Avec**
  `"remplacer": true` → l'autre token passe à `""` et le courant reçoit la
  frappe, sous le même `etat.E.LOCK`, un seul `mark_dirty`, une ligne de
  journal `journal.console.raccourci_remplace`. Même token + même frappe : pas
  de conflit.
- **Interface** : `poserRaccourciConsole(tok, valeur)` (`ui/core.js`) est la
  SEULE porte d'envoi ; les deux champs de saisie (colonne « Raccourci clavier »
  des touches, `ui/profils.js`, et grille « Autres raccourcis »,
  `ui/touches.js`) l'appellent. Sur conflit, un `confirm()` (clé
  `ui.touches.rac.confirm_remplacer`) ; « Non » remet l'ancienne valeur dans le
  champ, « Oui » renvoie avec `remplacer` puis redessine le profil. ⚠️ Ne
  jamais rappeler `/api/console/key` directement : le contrôle de la section 17
  le refuse.
- **Ce qui peut encore créer un doublon** (non vérifié en usage réel) : l'import
  d'un profil et le chargement (`valider_types` filtre les frappes invalides,
  pas les doublons) ; `migrate_profile`, qui ajoute les raccourcis par défaut
  manquants sans regarder si l'utilisateur a pris la frappe ; un profil déjà
  enregistré avec un doublon (la détection ne signale alors que le premier
  porteur trouvé). La réinitialisation (`/api/console/reset`) restaure la table
  par défaut, sans doublon (contrôle section 17).

## Affecter une touche : validation et renumérotation (25/09/2026)

`POST /api/assign` passe par `wing_boutons.affectation(body)`, qui décide de
l'action à mener (`poser`, `effacer` ou `rien` quand le champ a été vidé).
`type` doit être `cmd`, `exec`, `push` ou `clear`, et `key` doit être un code de
touche valide. Une entrée invalide donne une réponse **400** traduite, sans
rien modifier dans le profil. La renumérotation d'une rangée d'executors
(`/api/bouton/rangee`) est faite par
`wing_boutons.renumeroter_rangee` : l'ordre physique est conservé et l'appelant
tient `etat.E.LOCK`. Ces deux fonctions sont sorties de `wing_handler.py`
(audit du 25/09/2026, D3). Contrôle `test_validation_entrees`.

## Assistant de mise en route unique : carton « Raccourcis clavier » (16/11/2026, passage 2a)

Le carton 5 de l'assistant unique (`cartonsMiseEnRoute`, `ui/parametres.js`)
reprend l'ancienne étape D de l'ancien fil A-E (retiré le 17/11/2026), **sans changer le comportement** :

- **Détection** (pure, exécutée dans node par le contrôle 6a/6g) : vert
  seulement si `s.shcuts_horodate` (dernier envoi réussi, persisté sur disque)
  ET l'Accessibilité de Wing Keyboard est accordée (`console.trusted`, ou
  `console.windows` : sous Windows rien à autoriser). Rouge sinon, avec trois
  textes distincts : jamais envoyés, assistant clavier introuvable,
  Accessibilité non accordée.
- **Action** : « Envoyer les raccourcis vers grandMA3 » appelle
  `shcutsEnvoyer()` (`ui/touches.js`), le même envoi que l'onglet Touches et
  que l'ancienne étape D (attente de la preuve de la sonde, rien d'annoncé sans
  vérification). Le message vit dans `#mrShcutsEtat`, fixe : la liste de cartons
  est reconstruite à chaque poll, un message dans le carton serait effacé.
- **« ? »** : rubrique `raccourcis` (ou `accessibilite` quand c'est
  l'Accessibilité qui manque).
- **Non vérifié, écrit comme tel** : l'activation de ShCuts dans grandMA3
  (bouton clavier au bout de la ligne de commande). L'app ne la détecte pas ;
  la note du carton le dit. `shcuts_horodate` prouve un envoi, pas que ShCuts
  est actif.

Les cartons 6 « Sauvegarde » et 7 « Démarrage » (anciennement une seule étape E)
sont séparés : un geste par carton. « Sauvegarde » réemploie
`saveActiveProfile()` ; la sauvegarde elle-même n'est pas détectable, le
bouton est proposé, jamais exigé. « Démarrage » (vert si `s.mode === "bridge"`)
appelle `_mrDemarrer()` et **reste dans la fenêtre**. Le carton 8 « Bonne
utilisation 🎉 » conclut ; « Terminer » ferme la fenêtre et ouvre l'onglet
Bridge. `allerDemarrerBridge()` n'existe plus (ancien assistant A–E retiré).

Contrôle : `_controle_mise_en_route` (6a, 6d, 6c, 6g), `smoke_firmware.py`.
Réinjections vues rouges : Accessibilité ignorée, bridge toujours « démarré »,
envoi sans `shcutsEnvoyer`, clé anglaise absente.

## Règle de lecture des touches par grandMA3 — mesurée sous Windows, déjà celle de macOS (03/12/2026)

**Mesuré sur un Asus Windows 11, clavier AZERTY, grandMA3 2.5.1.0, ShCuts actif**
(lecture visuelle de l'auteur ; détail et sorties dans `docs/WINDOWS.md`, « Mesure 4 ») :

| Frappe | Ce que grandMA3 lit |
|---|---|
| lettre seule, chiffre seul | la lettre/le chiffre que la **disposition** produit (« q » envoyé par scancode US donnait « At ») |
| ponctuation (`minus`, `equal`, `comma`, `period`, `slash`…) | la **position US** de la touche (la touche étiquetée « ; » d'un AZERTY donne « xkeys ») |
| base d'un combo avec Ctrl/Alt/Maj (`Ctrl+M`, `Ctrl+Z`…) | la **position US** (Ctrl + la touche étiquetée W déclenche Oops sur AZERTY) |

**macOS** (`wing_keyboard_macos.py`, `resolve_spec`) applique **déjà** cette règle :
`NAMED_KEYS` (ponctuation, touches nommées) = key codes de position ANSI ;
`US_KEYCODES` pour la base d'un combo = position US ; `LAYOUT` (disposition
active, UCKeyTranslate) pour une lettre/un chiffre seul ; et `key_down` maintient
les lettres seules. Le code Windows a été aligné dessus le 03/12/2026
(`698591d`, `0ac894d`). Vérifié par calcul sur le Mac de l'auteur (AZERTY, sans rien
envoyer) : `Ctrl+M` → key code 46 (position US de M), `minus` → 27, `equal` → 24,
« + » → 69 (pavé numérique, sans Maj), « a » → 12 (la touche étiquetée A).

**Mesuré à l'écran sur macOS le 03-04/12/2026** (Mac de l'auteur, AZERTY, grandMA3,
ShCuts actif, build #267 `3032d5c` ; frappes envoyées une par une par
`POST /api/console/test`, l'auteur lit la ligne de commande de MA3). La règle de
Windows est **confirmée** :

| Envoyé | Lu dans MA3 |
|---|---|
| `1` à `9`, `0` (via le pavé numérique, key codes 83…) | les chiffres |
| `+` (key code 69, pavé) | « + » |
| `minus` (key code 27) | « - » |
| `a` seul (key code 12) | « At » |
| `s` seul | Store |
| `period`, `comma`, `slash` | « . », « xkeys », « / » |
| `Ctrl+M`, `Ctrl+Z`, `Ctrl+D` | Move, Oops, Delete |
| `delete` (⌦, key code 117) | Clear (vide la ligne ; un « 1 » tapé juste avant disparaît) |
| `semicolon` | rien (pas d'entrée dans la table de MA3, comme sous Windows) |

⚠️ Un « - » **brut** (caractère, pas le nom `minus`) part par la disposition
(key code 24 sur AZERTY) et MA3 le lit « + » : la ponctuation suit la position
physique US. Le chemin réel est sûr : le profil par défaut envoie `minus`,
`period`, `slash`, et la saisie d'un « - » à la main est normalisée en `minus`.
Ne pas conclure d'un test qui passerait « - » brut à un défaut de la wing.
⚠️ `a` ne s'enchaîne pas derrière « + » ou « - » dans la ligne de commande de MA3
(syntaxe) : lire les touches seules, ligne effacée entre deux.
**Non mesuré sur macOS** : Store maintenu (appui long), une touche de la wing
physique pressée à la main, les majuscules, les claviers non AZERTY, `q` seul
(raccourci `SET`, rien de visible).
