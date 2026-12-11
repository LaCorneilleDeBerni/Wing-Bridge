# ARCHITECTURE — comment les pièces s'emboîtent

> 🇫🇷 This reference document is in French. Translation contributions are
> welcome — see `CONTRIBUTING.md`.

**Le fichier à relire en premier après deux semaines de pause**, pour se
rappeler qui parle à qui sans replonger dans 5 000 lignes de Python.

> 🧭 **Index de toute la doc technique** : [`README.md`](README.md) (quelle
> question → quel fichier). Avant de toucher au code : [`CONTRIBUTING.md`](../CONTRIBUTING.md)
> à la racine (méthode, règles de modification, pièges).

---

## Le schéma

```
     ┌───────────────┐
     │  WING (USB)   │  command wing MA2 onPC · VID 0x03EB / PID 0x160B
     └───────┬───────┘
             │ bulk EP 0x02 (out) / 0x81 (in)
             │
    ┌────────▼─────────┐   wing_init.py — CONNEXION seulement
    │   wing_init.py   │   bootloader ? firmware ? poignée de main ?
    └────────┬─────────┘   rend une poignée `dev` utilisable, puis s'efface
             │ dev
    ┌────────▼──────────────────────────────────────────────────┐
    │         wing_ui.py + les modules wing_*.py extraits        │
    │  ⭐ CE FLUX — tout passe par ces fichiers ensemble         │
    │  (usb_loop/cycle_dmx → wing_connexion.py · routes HTTP →   │
    │   wing_handler.py · voir « Qui fait quoi » plus bas pour    │
    │   le détail précis, fichier par fichier)                   │
    │                                                           │
    │   usb_loop() ~30 Hz  ──►  cycle_dmx(dev)                  │
    │        │                    ├─ POLL     → paquet d'état   │
    │        │                    ├─ LED_A/B  ← tampon DMX      │
    │        │                    └─ CMD_264  ← carte des LEDs  │
    │        │                                                  │
    │        ├─► décodage : wing_bridge.parse_state/parse_events │
    │        ├─► mapping  : PROFILE (chargé par wing_mapper)     │
    │        └─► envoi    : OSC /cmd  ─────────────────────────► grandMA3
    │                                                     ▲     │  (UDP 8000)
    │   osc_in_loop()  ◄───────── retour OSC de MA3 ──────┘     │
    │   ma3_etat()     ◄───────── wingbridge_state.json ◄───────┼── sonde Lua
    │   HTTP :8765     ◄───────── /api/keystrokes ──────────────┼── Wing Keyboard.app
    │        │                                                  │   (CGEventPostToPid)
    └────────┼──────────────────────────────────────────────────┘
             │ /api/status (JSON)
    ┌────────▼─────────┐
    │  wing_ui.html    │  interface web, 127.0.0.1:8765
    │  + ui/*.js       │  (balisage / JS par onglet, fichiers séparés)
    └──────────────────┘
```

## ⚠️ Quatre pièges sur ce schéma

Quatre erreurs *plausibles* sur ce schéma — les noms de fichiers invitent à s'y
tromper, et on refera l'erreur sans ce garde-fou.

| Ce qu'on croyait | Ce que fait le code (vérifié) |
|---|---|
| `wing_bridge.py` parle à l'USB | **Non** : c'est une bibliothèque passive — définitions de paquets (`POLL`, `LED_A/B`, `CMD_264`) et décodeurs (`parse_state`, `parse_events`, `enc_delta`). Aucune boucle. C'est `wing_ui.usb_loop()` qui pilote |
| `wing_mapper.py` envoie l'OSC | **Non** : il ne fait que charger/sauver/migrer les **profils**. L'OSC part de `wing_ui.py`, le seul module qui ouvre un client OSC |
| `wing_hw_state.json` = état interne | **Non** : l'état d'anti-martèlement du firmware, rien à voir avec l'état de la wing : `fw_envoye_t` (horodatage d'envoi), `bloque`/`bloque_t` (blocage connu) et `usbpcap_installe_par_nous` (drapeau de la capture Windows, qui survit à l'init réussi) |
| `wing_ui` lit l'état dans un fichier | **Non** : l'état vit **en mémoire**, dans l'objet `etat.E` (`etat.E.STATE`, `etat.E.DEV`). L'interface web l'obtient par HTTP `/api/status` |

## Qui fait quoi, en une ligne chacun

⚠️ **Depuis l'audit du 25/09/2026 (D1), l'état partagé ne vit plus dans
`wing_ui.py`** : il est dans `etat.py` (voir « L'état partagé » plus bas). La
colonne « Ne fait PAS » ne liste donc plus « X reste dans `wing_ui.py` ».
`core.X` (`import wing_ui as core`) ne sert plus qu'aux **fonctions** et
**constantes** que `wing_ui.py` réexporte.

| Module | Rôle | Ne fait PAS |
|---|---|---|
| `etat.py` | **L'état mutable partagé** : un objet `Etat` (28 champs : `STATE`, `SETTINGS`, `PROFILE`, `LOCK`, `DEV`, `OSC`, `BOUCLE`, `DMX`, `LED`…), instance courante `etat.E`, `etat.injecter()` pour les tests | aucune logique, aucune constante |
| `wing_ui.py` | **Chef d'orchestre** : point d'entrée (`main()`), accesseurs `etat_poser`/`reglage_poser`/`mark_dirty`, `save_settings`, réexport des fonctions des modules, page d'accueil et fichiers `ui/*.js` | ne détient plus l'état (ses anciens noms `wing_ui.STATE`… **lèvent**) |
| `wing_init.py` | Connexion USB : détecte bootloader/applicatif, envoie le firmware, poignée de main | ne lit aucune touche, ne parle pas à MA3 ; fichiers firmware et anti-martèlement délégués (ci-dessous) |
| `wing_firmware.py` | Fichiers firmware : chemin du cache, résolution, statut, enregistrement d'un blob importé | n'envoie rien à la wing |
| `wing_etat_materiel.py` | Anti-martèlement du firmware et blocage connu (`wing_hw_state.json`) | ne touche pas à l'USB |
| `wing_bridge.py` | Paquets et décodeurs du protocole USB, `LED_BASE`. Bibliothèque pure | pas de boucle, pas d'USB, pas d'OSC |
| `wing_diagnostic.py` | Rapport de diagnostic complet, capture des exceptions non rattrapées | n'écrit rien dans l'état |
| `wing_profils.py` | Config sûre, sauvegarde auto, import/chargement de profil (confiné au dossier des profils : `chemin_profil`), profil favori | — |
| `wing_ma3.py` | Sonde MA3 (état, attributs, mots-clés, fonctions de fader), machine virtuelle, sockets réseau | ne pilote rien, observation seule |
| `wing_raccourcis.py` | Compare et envoie la table de raccourcis clavier de l'app vers MA3 (fichier XML + `Set KeyboardShortcut`) | `MA3_SHCUTS_DIR` (constante de chemin) reste dans `wing_ui.py`, monkeypatchée par `smoke_test.py` |
| `wing_touches_leds.py` | File de frappes vers l'assistant clavier, retour LED des boutons | — |
| `wing_faders.py` | Envoi des faders vers MA3, suivi de la config réelle, rattrapage (« pickup »), `config_fader` (validation d'une config de fader) | — |
| `wing_boutons.py` | Anti-rebond, appui/relâchement bouton, mode console, `affectation` et `renumeroter_rangee` (sorties du handler) | — |
| `wing_reglages.py` | OSC entrant (observation), cible OSC, réglages machine, **journal serveur** (`log`, écriture disque différée) | — |
| `wing_connexion.py` | Connexion USB (`connect_wing`), redémarrage du moteur, santé du flux, **la boucle USB** (`usb_loop`/`_usb_boucle`, dont le tour sans wing `_tour_sans_wing`, et `cycle_dmx`), écoute DMX réseau (filtre « local uniquement ») | `connect_wing`/`cycle_dmx`/`full_init` monkeypatchés en réassignation complète par `smoke_test.py` |
| `wing_handler.py` | **La classe `Handler`** : toutes les routes `/api/...` et la page d'accueil. Lit le corps, valide, appelle, répond | plus de logique métier : validation, désinstallation, dialogues, statut sont sortis (D3) |
| `wing_validation.py` | Lecture typée d'un corps JSON (`entier`, `hexa`, `reel`, `booleen`, `texte`, `choix`, `groupes_encodeurs`) → `EntreeInvalide` → réponse 400 | ne corrige rien en silence |
| `wing_desinstall.py` | Plan de désinstallation, résidu manuel, exécution (`plan`/`residu`/`executer`) | — |
| `wing_maj.py` · `wing_release.py` | Recherche d'une version plus récente (facultative, réglage machine `verifier_maj`, défaut vrai). `wing_release.VERSION` = version PUBLIÉE (à la main, change au moment de publier, avec l'en-tête du CHANGELOG ; ≠ numéro de build `wing_version.BUILD`, généré). `wing_maj` : un contrôle 45 s après le démarrage puis par 24 h (1 h après un échec) dans un fil `maj` lancé par `main()` seulement ; `GET api.github.com/repos/<dépôt>/releases/latest`, délai 8 s, 256 Ko max, TLS vérifié (certifi si présent) ; tag `x.y.z` strict comparé numériquement ; la page proposée DOIT être `https://github.com/<dépôt>/releases…` sinon repli sur `/releases/latest`. Tout échec = silence (jamais d'erreur affichée, jamais d'effet sur le bridge). Routes `POST /api/maj` (case) et `/api/maj/verifier` ; champ `maj` de `/api/status`. UI : bandeau `#majBar` + carte `#carteMaj` (`majMaj` dans `ui/parametres.js`). On PROPOSE, on n'installe jamais. Le contrôle de fumée n'accède jamais à Internet (`_requete` remplacée) | seul module autorisé à parler à `api.github.com` (contrôlé) |
| `wing_rapport.py` | « Signaler un bug / Suggérer une amélioration » (Paramètres, carte `#carteRapport`, fenêtre `#voileRapport`, JS `rapport*` dans `ui/parametres.js`). Module PUR + `infos_courtes()` : `anonymiser(texte, noms)` (chemins `/Users/x` → `~`, `C:\Users\x` → `<user>`, jetons, e-mails, MAC, IP privées → `x.x.x.x` ; 127.x et versions gardés ; nom de session / machine → `<user>`/`<host>`), `titre_depuis`, `url_github` (issue pré-remplie, URL encodée ≤ 6000 car., texte raccourci si besoin), `lien_mail` (vide tant que `ADRESSE_RAPPORT` est vide — boîte NEUTRE à créer, jamais l'adresse de l'auteur), `construire`, `diagnostic_recent` (cache 120 s : le diagnostic interroge le matériel). Route `POST /api/rapport {type: bug\|idee, texte ≤ 2000, enregistrer, ouvrir, frais}` → `{titre, corps_court, rapport_complet, url_github, mailto, adresse}`. Le rapport = `wing_diagnostic.texte_diagnostic()` (refactor : `build_diagnostic` écrit ce texte) anonymisé. 🔒 L'app N'ENVOIE RIEN : l'utilisateur relit l'aperçu puis ouvre GitHub (le moteur ouvre le navigateur PAR DÉFAUT à son clic, rien d'autre), copie le rapport (e-mail sans compte GitHub) ou crée un fichier. Aucun jeton embarqué. Contrôle de fumée `test_rapport` (86) | pas de connexion sortante (contrôlé) |
| `wing_reseau.py` | Accès au RÉSEAU sous Windows distribué (`propose`/`autorise`/`statut`). `dmx_listener` (ports UDP 6454 Art-Net et 5568 sACN, sur toutes les interfaces → invite du pare-feu Windows) ATTEND `autorise()` avant d'ouvrir ses sockets : l'utilisateur lit d'abord le carton « Accès au réseau » (Mise en route, juste après Firmware) ou la ligne de Paramètres → DMX, clique « Continuer » (`POST /api/reseau/demander` → réglage machine `reseau_demande`), et Windows pose SA question à ce moment-là. Hors Windows distribué : `autorise()` toujours vrai, `statut()` null (carton et ligne masqués). **Migration** : un `settings.json` qui existe sans la clé (version d'avant) vaut « demandé » (son DMX ne s'arrête pas) ; pas de fichier = première installation = faux. `DMX["ecoute"]` : ports ouverts. ⚠️ L'app ne peut PAS lire la réponse donnée à Windows (Autoriser / Annuler). ⚠️ Le filtre « DMX local » reste un filtre de SOURCE (pas un `bind` sur 127.0.0.1 : il couperait le sACN multicast). Contrôle de fumée `test_acces_reseau` | — |
| `wing_raccourci.py` | Raccourci « Wing Bridge » sur le Bureau, Windows + app distribuée seulement (`propose`/`creer`/`existe`). Route `POST /api/raccourci/creer`, champ `raccourci` de `/api/status` (null = carte masquée). 🔒 aucun chemin dans le script PowerShell : il passe par l'environnement. Retiré par `wing_desinstall.plan`. Aussi un carton FACULTATIF « Raccourci Bureau » dans la Mise en route (`cartonsMiseEnRoute`, `ui/parametres.js`), juste après Firmware, seulement si `s.raccourci` est non nul (9 cartons sous Windows distribué, 8 ailleurs). Mac : rien à créer, `Wing Bridge.app` se lance telle quelle | — |
| `wing_dialogues.py` | Sélecteur de fichier natif (`choisir_fichier`, macOS et Windows) | — |
| `wing_statut.py` | Construit la réponse de `/api/status` (`statut`) et de la capture (`capture_statut`) | n'écrit rien |
| `wing_jeton.py` | Jeton d'API : génération, fichier 0600, lecture, requête signée (`ouvrir`) | — |
| `wing_demenagement.py` | `garder()` : fait lever tout accès à un nom déménagé d'un module | — |
| `wing_mapper.py` | Profils : charger, sauver, migrer. Table des raccourcis | pas d'USB, pas d'OSC |
| `wing_detect.py` | Scan USB, identification des wings compatibles | n'initialise rien |
| `wing_keyboard.py` | Sélecteur de plateforme de l'app séparée ; la logique est dans `wing_keyboard_macos.py` (CGEvent, poste au PID de MA3) et `wing_keyboard_windows.py` (SendInput) | ne touche pas à l'USB |
| `wing_ui.html` | Le BALISAGE de l'interface | aucune logique métier, et plus aucun JavaScript |
| `ui/*.js` | Le JavaScript, **un fichier par onglet** : `core` (socle), `i18n`, `aides`, `bridge`, `touches`, `faders_encodeurs`, `profils`, `parametres`, `init` | servis par `/ui/<nom>.js` en `no-store`, **liste blanche** de noms. **Portée globale**, jamais des modules ES. ⚠️ Ordre imposé : `core` en 1er, `init` en dernier |
| `plugin_ma3/wingbridge.lua` | Sonde qui tourne **dans** MA3, publie un JSON | ne reçoit rien de l'app |

## Les quatre frontières, et pourquoi elles comptent

C'est le découpage de cette doc : **chaque frontière est un protocole
différent**, et quand l'un casse on doit pouvoir lire l'autre sans le traverser.

| Frontière | Sens | Transport | Doc |
|---|---|---|---|
| Wing ↔ app | ↔ | **USB bulk**, paquets binaires | `HARDWARE.md` |
| App → MA3 | → | **OSC/UDP 8000**, `/cmd "…"` | `GRANDMA3_SYNC.md` |
| App → MA3 (frappes) | → | HTTP interne → **CGEvent** au PID de MA3 | `KEYBOARD_MAPPING.md` |
| MA3 → app | ← | **fichier JSON** écrit par la sonde Lua, + retour OSC | `GRANDMA3_SYNC.md` |

⚠️ **La dernière est la moins évidente et la plus utile.** MA3 ne sait pas
« répondre » à une app tierce : la sonde Lua écrit
`~/MALightingTechnology/gma3_library/wingbridge_state.json`, que `ma3_etat()`
relit (périmé au-delà de 5 s). C'est ce canal qui a débloqué quatre fonctions
classées impossibles — page courante, état réel des executors, rattrapage de
fader, fonction réelle des touches.

Un échange par fichier est légitime **parce que la cible est MA3 onPC
uniquement** : la console tourne forcément sur la même machine que l'app.

## Où vivent les données

| Quoi | Où (app figée) | Où (lancé depuis les sources) |
|---|---|---|
| Profils de mapping | `~/Library/Application Support/Wing Bridge/profiles/` | `src/profiles/` |
| Journal | `~/Library/…/Wing Bridge/wing_server.log` | `src/wing_server.log` |
| Anti-martèlement firmware | `~/Library/…/Wing Bridge/wing_hw_state.json` | `src/wing_hw_state.json` |
| État publié par MA3 | `~/MALightingTechnology/gma3_library/wingbridge_state.json` | idem |
| Jeton d'API (pour l'assistant clavier, 0600) | `~/Library/…/Wing Bridge/api_jeton` — Windows : `%LOCALAPPDATA%\Wing Bridge\api_jeton` | **idem** (emplacement fixe : l'assistant ne connaît pas le mode du serveur) |

Le basculement se joue dans `wing_mapper._default_profile_dir()`, sur
`sys.frozen`. **Corollaire à retenir** : après un plantage de l'app, le journal
utile est celui de `~/Library`, pas celui de `src/`.

## Désinstallation

`POST /api/uninstall` — corps `{"keep": {"profiles": b, "log": b,
"ma3_plugin": b}, "dry_run": b}`. Même forme que `_post_quit` : la réponse
`{deleted, kept, residue}` part **avant** le ménage, qui se fait dans un
`threading.Timer(0.3, …)` finissant par `os._exit(0)`.

- **`dry_run: true`** — renvoie les listes sans rien toucher ni quitter. C'est
  ce que teste le test de fumée (`test_desinstallation`), et ce que l'UI
  pourrait utiliser pour un aperçu.
- **Ménage réel** (`wing_desinstall.executer`, dans le Timer) : `arreter_usb()` +
  `stop_keyboard_helper()`, puis suppression fichier par fichier, puis
  `shutil.rmtree` du dossier de données s'il ne reste rien d'utile. Réservé à
  l'app **figée** (`sys.frozen`) — lancé depuis les sources,
  `PROFILE_DIR.parent` est `src/`, un garde-fou refuse (`400`). ⚠️ Windows :
  `executer` coupe l'écriture disque du journal (`wing_reglages._arret_en_cours`)
  **avant** de supprimer — sinon un fil de fond qui journalise recrée
  `LOG_FILE.parent` (`mkdir`) juste après le `rmtree` et laisse une coquille
  vide derrière. Le `rmtree` est aussi réessayé quelques fois : un fichier tout
  juste fermé (journal clavier de l'assistant qu'on vient de tuer) peut rester
  « delete-pending » un instant et bloquer le `rmdir` de la coquille.
  `executer` prend le verrou du journal (`_log_file_lock`) après avoir posé
  le drapeau d'arrêt — l'écrivain différé ne peut plus être au milieu d'une
  écriture — et vide la file du journal ; `os._exit(0)` est dans un
  `finally` : une erreur du ménage ne laisse jamais un moteur à moitié arrêté.
- **Toujours supprimé, quel que soit `keep`** : `__reference__.json`,
  `__autosave__.json`, `wing_hw_state.json`, `settings.json`, `.DS_Store`, tout
  fichier interne. Seuls **profils** (`profiles/*.json` hors `__*`), **journal**
  (`*.log*`) et **plugin grandMA3** (`wing{bridge,loader}.{lua,xml}` +
  `wingbridge_state.json` + `.bak`) sont des choix.
- **Windows : deux dossiers de données**, pas un. Le moteur écrit ses profils et
  son journal serveur dans `%APPDATA%\Wing Bridge` (= `PROFILE_DIR.parent`),
  mais l'assistant clavier écrit `wing_keyboard.log` dans
  `%LOCALAPPDATA%\Wing Bridge`, un dossier séparé. `wing_desinstall.dossier_local()` le
  renvoie (et `None` sur macOS, où le journal clavier est déjà sous
  `PROFILE_DIR.parent`) ; `plan` le balaie comme une seconde racine
  et `executer` le retire s'il ne reste rien d'utile. Le journal clavier suit
  donc la case **journal** comme les autres `*.log`.
- **Résidu manuel** (`wing_desinstall.residu`, adapté à `sys.platform`) : macOS →
  autorisation Accessibilité + corbeille de `Wing Bridge Officiel/` ; Windows →
  retrait du pilote WinUSB (Gestionnaire de périphériques) + corbeille de
  `dist-windows\`. Dans les deux cas, retrait du plugin du pool MA3. ⚠️
  `wingbridge_state.json` est réécrit ~4×/s par le plugin **encore chargé dans
  grandMA3** : l'app le supprime, MA3 le recrée dans la seconde — d'où la
  consigne « supprime le plugin du pool » dans le résidu.
- Le décideur unique est `wing_desinstall.plan(keep)` : endpoint réel
  et test de fumée passent par lui, il n'y a pas deux logiques à tenir d'accord.

## Les fils d'exécution de `wing_ui.py`

Sept, tous démons, lancés au démarrage :

| Fil | Rôle | Cadence |
|---|---|---|
| `usb_loop` | le cycle wing (poll, LEDs, DMX) — **le cœur** | ~30 Hz |
| `osc_in_loop` | écoute le retour OSC de MA3 | événementiel |
| `autosave_loop` | sauvegarde de récupération du profil | 5 s |
| `vegas_loop` | chenillard de test des LEDs | à la demande |
| `shcuts_auto` | renvoie tout seul les raccourcis à grandMA3 s'il ne les tient plus (voir `GRANDMA3_SYNC.md`) | 4 s |
| serveur HTTP | interface web + file de frappes | événementiel |
| `journal_disque` | écrit le journal sur disque par lots (voir « Journal différé ») | événementiel |

⚠️ **`usb_loop` ne meurt jamais volontairement** : le moteur redémarre **en
place** (`os.execv`, même PID). Conséquence documentée au prix fort : toute
poignée USB non libérée sur un chemin d'erreur devient un **verrou permanent**
sur le matériel, pas une simple fuite mémoire. Règle : tout chemin qui rend
`None` doit d'abord libérer ce qu'il tient (voir `CONTRIBUTING.md`, « Editing rules »).

⚠️ **Nuance depuis la relecture de sécurité du 13/09/2026** : « ne meurt jamais
volontairement » veut dire tenir en continu, pas qu'un SEUL fil `usb_loop`
existe pour toute la vie du process. `connect_wing()` (`wing_connexion.py`)
peut, lui, l'arrêter puis le relancer — voir juste en dessous.

### `connect_wing()` : verrou atomique et protocole d'arrêt de `usb_loop`

`connect_wing()` peut être appelé en même temps par **trois origines
distinctes** : `usb_loop` lui-même (auto-reconnexion, appel direct dans son
propre fil), un thread lancé par `_flux_muet()` (wing muette-mais-énumérée), et
la route HTTP `_post_wing_connect` (clic « Connecter la wing »). Deux garde-fous
protègent ces appels concurrents contre le même device :

1. **Test-et-pose atomique sous `etat.E.LOCK`** — le test de `STATE["connecting"]`
   et sa pose sont regroupés dans le MÊME bloc `with etat.E.LOCK:`. Avant, c'était
   deux instructions séparées : deux appels concurrents pouvaient tous les deux
   lire `connecting=False` avant que l'un des deux ne le pose, et passaient donc
   tous les deux — deux `full_init()` sur le même device au même instant.
2. **Le device n'est jamais relâché pendant qu'`usb_loop` peut encore le
   toucher.** Si un device est tenu (`DEV[0] is not None`), `connect_wing()`
   suit EXACTEMENT le protocole d'`arreter_usb()` : poser `USB_ARRET`, attendre
   `USB_SORTIE` (jusqu'à 2 s) — PUIS SEULEMENT relâcher. Contrairement à
   `arreter_usb()` (utilisé pour un arrêt définitif du moteur), `connect_wing()`
   **relance** ensuite un `usb_loop` neuf dans son `finally`, une fois la
   (re)connexion terminée (succès ou échec) — sans quoi plus personne ne
   piloterait la wing ni l'auto-reconnexion après un simple clic « Connecter ».
   ⚠️ Cette dérogation ne s'applique QUE si un device est déjà tenu : si
   `DEV[0]` est `None`, c'est `usb_loop` lui-même qui appelle `connect_wing()`
   depuis sa propre branche « dev is None » — attendre sa propre sortie serait
   un blocage mutuel, donc ce chemin saute la pause/relance.

Contrôle `test_connect_wing_verrou_et_boucle` (smoke_hardware.py) — vérifié
comportementalement (concurrence réelle sur `full_init`, ordre relâchement/
sortie de boucle) ET par audit de source pour le verrou (la fenêtre de course
est trop étroite pour qu'un test à 6 threads l'expose de façon fiable via le
seul GIL).

### Génération, filet par tour et superviseur de `usb_loop` (25/09/2026)

Trois défauts de l'audit du 25/09/2026, trois mécanismes :

- **Génération** (`etat.E.USB_GEN`). Si `USB_SORTIE.wait()` expire
  (`USB_SORTIE_ATTENTE_S`, 2 s), l'ancienne boucle est encore dans un tour
  long ; effacer `USB_ARRET` la laissait repartir à côté de la neuve — **2 fils
  mesurés**, chaque geste envoyé deux fois à MA3. `connect_wing()` incrémente
  donc la génération (sous LOCK, **avant** d'effacer `USB_ARRET`) et passe la
  nouvelle à la boucle qu'il lance. Chaque boucle vérifie la sienne en début de
  tour, juste après sa lecture USB, et avant de relâcher la poignée sur
  `WingUnplugged` : une boucle périmée se retire sans rien toucher. ⚠️ Ne règle
  pas la libération de la poignée pendant une lecture en cours si le délai
  expire (voir ETAT_PROJET, 25/09/2026). Contrôle `test_une_seule_boucle_usb`.
- **Filet par tour** (`_erreur_tour`). Le corps de `_usb_boucle` est dans un
  `try` : un tour qui lève est abandonné, compté (`BOUCLE["erreurs_tour"]`),
  journalisé au plus toutes les 10 s, et la boucle repart d'une ligne de base
  neuve (`prev_faders = None`, même règle que les valeurs fantômes).
- **Écritures DMX/LED refusées** (`cycle_dmx`). Un `dev.write()` d'un paquet
  LED/DMX qui lève n'arrête pas la boucle mais est compté
  (`BOUCLE["ecritures_ko"]`, dernière erreur dans `ecriture_err`) et affiché
  dans la pastille Bridge. ⚠️ Ces deux champs sont **remis à zéro à chaque
  connexion réussie** (`connect_wing`, sous `LOCK`, au moment où `DEV[0]` et
  `STATE["wing"]` sont posés) : ils décrivent la poignée courante, pas la vie
  du process — sans ça, l'`Errno 19` de la poignée perdue pendant une capture
  de firmware restait affiché wing rebranchée et saine (Asus, 12/11/2026).
  `erreurs_tour` et `relances`, eux, restent cumulatifs. Contrôle
  `test_ecritures_usb_comptees`.
- **Superviseur** (`usb_loop`, point d'entrée du fil). Relance `_usb_boucle`
  si elle meurt quand même (délai croissant, `BOUCLE["relances"]`) ; au-delà de
  5 morts en 60 s il **abandonne** et laisse l'exception remonter →
  `THREAD_MORT`, affiché. Une sortie volontaire (`USB_ARRET`) ou une génération
  périmée n'est jamais relancée. Contrôle `test_profil_mal_type`.

### 🔒 Règle du projet : `etat.E.LOCK` ne protège JAMAIS un appel lent

Pas une note locale à une fonction — une règle qui s'applique à **tout**
`with etat.E.LOCK:`, dans **tout** fichier `wing_*.py` : ce verrou ne doit
couvrir qu'une **copie rapide** d'état partagé (`STATE`/`SETTINGS`/`PROFILE`),
jamais un appel réseau, disque, socket ou sous-processus. `usb_loop` (~30 Hz)
prend le même verrou à chaque tour ne serait-ce que pour lire faders et
roues : le moindre appel lent tenu sous ce même verrou ailleurs — un
`ma3_sockets()` (`pgrep`/`lsof`), une écriture de profil sur disque, une
réponse HTTP écrite sur le socket — bloque toute la wing pendant sa durée,
en silence.

**Motif systémique, pas un bug isolé.** Une 1ʳᵉ revue de code (Lot B,
14/09/2026) avait corrigé `_get_status` (§57 du test de fumée). Une 2ᵉ revue
(Lot C, même jour) a trouvé le MÊME défaut répété ailleurs, non couvert :
`usb_loop` lui-même (le plus grave — `enc_attr_selon_ma3()` → `ma3_reachable()`
→ `pgrep`, tenu dans SA PROPRE boucle à 30 Hz), `_get_profile` (écriture
socket), `_post_profile_save`/`_post_reference_set` (écriture disque),
`_post_mode` (TOCTOU résiduel : test et écriture dans deux blocs `with
etat.E.LOCK:` séparés, relâché entre les deux).

**Méthode** : copier les champs partagés SOUS le verrou, faire tout le reste
(réseau, fichiers, formatage, appel lent) HORS verrou, sur cette copie figée.

🔒 Contrôle **permanent et automatique** — `test_lock_sans_appel_lent`
(smoke_hardware.py, §60) : un audit de SOURCE (AST) qui balaie CHAQUE
`with etat.E.LOCK:` de CHAQUE fichier `wing_*.py` et échoue si son corps
contient un appel de la liste noire (`subprocess.*`, `self._json(`,
`self.wfile`, `open(`/`.write_text(`/`.read_text(`, `save_profile(`,
`save_reference(`, `save_settings(`, `enc_attr_selon_ma3(`, `ma3_reachable(`,
`ma3_sockets(`, `ma3_etat(`, `dev.read(`/`dev.write(`, `pgrep`,
`time.sleep(`). Contrairement aux contrôles ponctuels ci-dessus, celui-ci
couvre tout le projet d'un coup, régressions futures comprises.

## L'état partagé : `etat.py`, verrou et accesseurs (audit du 25/09/2026, I8 et D1)

**Où il vit.** Tout l'état mutable partagé est un attribut de `etat.E`
(instance courante de `etat.Etat`). Le code l'écrit `etat.E.STATE`,
`etat.E.PROFILE`… — jamais `from etat import E`, qui figerait l'instance.
Les constantes restent dans leur module ; l'état lu par un seul module
(`wing_reglages.OSC_IN`, `wing_connexion.WING_FLUX`…) reste chez lui.

**Pourquoi.** Avant, cet état était un ensemble de variables de module de
`wing_ui.py`, lues par ~165 `import wing_ui as core` paresseux, et
l'emplacement de certains champs était dicté par l'endroit où le test de fumée
les remplaçait. Un test injecte désormais un état neuf et isolé :
`with etat.injecter() as e:` — plus de liste de noms à sauver et restaurer.
⚠️ Seules les fonctions d'aide de `smoke_securite.py` utilisent déjà
l'injection ; les autres tests lisent et écrivent `etat.E` directement. Les
**fonctions** remplacées par les tests (`connect_wing`, `log`…) restent, elles,
monkeypatchées sur `wing_ui` : hors du périmètre de D1.

**Les anciens noms lèvent.** `wing_ui.STATE` (lecture ou écriture) lève
`AttributeError` avec la nouvelle adresse — voir « Déménagements gardés ».
Une variable locale ne s'appelle jamais `etat` : elle masquerait le module
(`UnboundLocalError`). Contrôle `test_etat_injecte`.

**Toute écriture passe sous `LOCK`.** Soit dans un bloc `with etat.E.LOCK:`,
soit par un accesseur de `wing_ui.py` qui prend le verrou et écrit tous ses
champs d'un coup : `etat_poser(**champs)` (STATE), `reglage_poser(**champs)`
(SETTINGS), `mark_dirty()`. L'audit avait relevé 38 écritures hors verrou ;
il n'en reste aucune. `save_settings` sérialise (`json.dumps`) **sous** le
verrou, écrit hors verrou. ⚠️ `LOCK` n'est **pas réentrant** : un accesseur
appelé sous `with LOCK:` bloque tout le moteur. Contrôle
`test_ecritures_etat_sous_verrou` (analyse AST : écriture hors verrou,
accesseur sous verrou, vérification transitive sur 3 niveaux d'appel).

## Journal différé (audit du 25/09/2026, I7)

`log()` ne touche plus le disque : `_log_to_file` dépose la ligne dans une
file bornée (`_FILE_DISQUE`, 10 000 lignes ; au-delà, les pertes sont
comptées) et le fil `journal_disque` écrit par lots. Un disque lent ne bloque
plus l'appelant — `usb_loop` journalise depuis son tour. Mesure : 40 lignes
sur un disque ralenti coûtent 0,2 ms à l'appelant, contre 1,02 s pour 4
lignes en écriture synchrone.

⚠️ **Avant toute sortie brutale, vider la file** : `vider_journal()` est
appelé par `arret_propre`, avant `os.execv` (`restart_self`), par
`_relancer_process_neuf` et par `atexit`. Un nouveau chemin qui termine le
process par `os._exit` ou `os.execv` doit faire de même, sinon les dernières
lignes — souvent celles qui expliquent l'arrêt — sont perdues. Contrôle
`test_journal_hors_boucle`.

## Déménagements gardés (`wing_demenagement.garder`)

Déplacer un nom d'un module vers un autre casse en silence les tests qui le
remplaçaient : `wi.ETAT_FICHIER = dossier_jetable` réussit encore, mais crée
un attribut que plus personne ne lit — le test écrit alors dans le vrai
fichier. `garder(module, {nom: "nouvelle adresse"})` fait **lever** toute
lecture ou écriture d'un nom déplacé. Posée sur `wing_ui` (état → `etat.E`),
`wing_init` (firmware, anti-martèlement) et `wing_handler` (désinstallation,
dialogues, statut, validation). Quand on déplace un nom, on l'ajoute à la
garde du module d'origine. Contrôle `test_handler_mince`.

## Le serveur HTTP : deux garde-fous (Origin/Host, puis jeton d'API)

1. **`_origine_sure`** (`wing_handler.py`) : refuse une requête dont l'en-tête
   `Origin` ou `Host` trahit un autre site (y compris le DNS rebinding).
   Elle laisse passer une requête SANS `Origin` : tout programme local.
2. **Jeton d'API** (25/09/2026, `wing_jeton.py`) : exigé sur **tout POST** et
   sur `GET /api/keystrokes` (en-tête `X-Wing-Jeton` ; le paramètre `?jeton=` reste accepté
   par le serveur mais la page ne l'utilise plus depuis la v1.2.0). Un par lancement de l'app, conservé à travers `os.execv`.
   L'onglet le reçoit dans la page (`<meta name="wing-jeton">`) et `api()`
   (ui/core.js) le joint ; l'assistant clavier le lit dans le fichier 0600
   (tableau ci-dessus) et le relit sur un refus 403.

⚠️ **Limite assumée** : la page contient le jeton — un programme local qui la
lit d'abord l'obtient. Le jeton arrête les requêtes aveugles, pas une attaque
écrite pour cette app ; choix fait pour que taper l'adresse à la main marche
toujours. Contrôle `test_jeton_api`.

Aucune route de débogage n'est exposée (`test_pas_de_route_debug`).

**Une requête reçoit toujours une réponse** (25/09/2026). Chaque route passe
par `Handler._executer` : une entrée refusée donne un **400** JSON, une
exception imprévue un **500** JSON journalisé — plus jamais une connexion
coupée sans réponse. `_read_body` refuse un corps illisible, négatif ou
supérieur à `CORPS_MAX` (5 Mo). Contrôle `test_handler_robuste`.

**Les entrées sont validées, pas corrigées.** Les routes lisent leur corps via
`wing_validation` : un type ou une plage invalide lève `EntreeInvalide` → 400
avec un message traduit, journalisé (`journal.http.entree_refusee`). Défauts
réels trouvés : un index de fader à 10 000 créait 9 993 étiquettes, un index
à -1 écrivait dans la dernière, `bool("false")` valait `True`. Contrôle
`test_validation_entrees`.

## Cycle de vie : instance unique, réutilisation d'onglet, arrêt volontaire seulement (⏻ Quitter)

Trois comportements voulus, **universels** — aucune dépendance à un navigateur
précis ni au mode `--app`, identiques sous Safari/Firefox :

**1. Relancer l'app n'ouvre pas un 2ᵉ onglet.** Au tout début de `main()` (avant
threads, fichiers, USB, serveur), `wing_ui._instance_deja_active()` sonde
`GET /api/instance` sur le port :

| Réponse | Ce que fait le nouveau process |
|---|---|
| `ui_active: true` (un onglet a pingé < 6 s) | log « déjà lancé, onglet actif », `sys.exit(0)` — rien ouvert |
| `ui_active: false` (serveur sans onglet) | `webbrowser.open(url)` puis `sys.exit(0)` — l'onglet se raccroche au serveur en place |
| rien ne répond | démarrage normal |

Sauté quand `WING_ATTENDRE_PID` est présent (on est le successeur d'un
redémarrage moteur : c'est à nous de reprendre le port).

**Battement de cœur** : l'onglet appelle `GET /api/status` toutes les 400 ms
(`ui/init.js`) et **rien d'autre ne l'appelle** — l'assistant clavier ne sonde
que `/api/keystrokes`. `_get_status` horodate donc `UI_VIE["dernier_ping"]` ;
`_ui_active()` n'est vrai que si ce ping est frais. Un assistant clavier seul ne
le rend jamais vrai.

**`launcher.sh` (macOS) ne fait plus aucun `open`** : la décision « ouvrir ou
non le navigateur » vient uniquement du moteur (`_ouvrir_url`, qui détourne par
la session graphique de l'utilisateur en repli admin/root).

**2. Fermer l'onglet ne coupe RIEN (décision de l'auteur, v1.2.0).** Seul
« ⏻ Quitter » éteint l'app. Avant la v1.2.0, la page envoyait un signal à la
fermeture (`pagehide` → `sendBeacon`) et le moteur s'éteignait 5 s plus tard sauf
rechargement. Ce mécanisme a été **retiré** : le signal n'est pas fiable (Safari le
perd — mesuré sur macOS 27 : la requête n'arrive jamais ; bugs WebKit connus), et
il risquait de couper l'app en plein show (F5, onglet ralenti en arrière-plan). Il
reste donc un seul comportement, identique sur tous les navigateurs. Plus de route
`/api/fermeture-onglet`, plus de boucle `vie_loop`, plus d'écouteur
`beforeunload`/`pagehide`, plus de boîte « quitter la page ? ». Un encart permanent
de l'onglet Bridge (`ui.bridge.vie.encart`) l'explique.

Ce qui reste du cycle de vie : le battement de l'onglet (`/api/status` toutes les
400 ms → `UI_VIE["dernier_ping"]`, lu par `_ui_active()` pour décider si un 2ᵉ
lancement doit rouvrir le navigateur) et le verrou d'instance.

⚠️ **Page d'avant un redémarrage.** `/api/status` annonce `instance` (identité du
lancement, ≠ jeton secret). La page qui la voit changer se recharge (jeton neuf,
au plus une fois toutes les 10 s) : sans ça, une page restée ouverte battait
encore (le poll n'exige pas de jeton) mais ses écritures étaient refusées.

`arret_propre()` est **le chemin d'arrêt unique** : rend la wing en vol
(`arreter_usb`), coupe l'assistant clavier, `os._exit(0)`. « ⏻ Quitter »
(`wing_handler._post_quit`) est le seul à l'appeler.

⚠️ **Seul « ⏻ Quitter » éteint l'app** (la veille de l'ordinateur ou une coupure
réseau ne tuent rien non plus).

### Icône « l'app tourne » : Dock (macOS), barre des tâches (Windows) — `wing_icone.py`

**Pourquoi.** Fermer l'onglet ne coupe plus rien (voir ci-dessus) : il faut un endroit où
VOIR que l'app tourne encore, et d'où la rouvrir ou l'arrêter sans retrouver l'onglet.
Décision de l'auteur (v1.2.0, publiée avec les autres correctifs : pas de mise à jour
tous les deux jours).

| | macOS | Windows |
|---|---|---|
| Forme | icône du **Dock**, avec son point blanc tant que le moteur tourne | **bouton de la barre des tâches** avec son trait tant que le moteur tourne : une petite fenêtre TOUJOURS réduite (`WS_EX_APPWINDOW`, `SW_SHOWMINNOACTIVE`), ctypes, aucune dépendance. Aucune icône de zone de notification (écartée à la demande de l'auteur) |
| Fil | **fil principal** : la boucle `NSApplication` l'exige. `main()` déplace donc `server.serve_forever` sur un fil (`http_serveur`) et exécute `boucle_icone()` sur le principal | un fil à elle (`icone_barre_taches`) : fenêtre réduite + boucle de messages ; le serveur reste sur le principal. Un garde journalise `journal.icone.ko` si ce fil lève (il tourne hors du `try` de `preparer()`) |
| Clic | clic sur l'icône (app déjà lancée) → `applicationShouldHandleReopen` rouvre/actualise la page | clic sur le bouton (`SC_RESTORE`) → rouvre la page, la fenêtre **reste réduite** (`return 0`) |
| Menu | clic droit : « Ouvrir Wing Bridge » + « Quitter » (⌘Q compris : `applicationShouldTerminate_` **annule** le terminate de macOS et lance `arret_propre`) | clic droit sur le bouton → « Fermer la fenêtre » = `WM_CLOSE` → `quitter` (`arret_propre`), `return 0` : jamais de destruction directe |

⚠️ **Le point du Dock n'existe que parce que le MOTEUR est une vraie application.** `launcher`
rend la main aussitôt : il ne peut pas le porter. C'est `wing_server` lui-même qui passe en
politique « Regular » (`setActivationPolicy_`), prend l'icône du bundle (`icon.icns`) et
disparaît avec le process (donc le point s'éteint à « Quitter »). Une première forme, une
icône de barre de menus, a été essayée puis remplacée à la demande de l'auteur.

**« Quitter » = `arret_propre()`**, jamais un `terminate`/`exit` brut (la wing doit être
rendue, l'assistant clavier arrêté). Contrôle `test_icone_app` : aucun `terminate_(`,
`sys.exit(`, `os._exit(`, `os.kill(` dans `wing_icone.py`.

**Windows : fenêtre dédiée.** `_ouvrir_url` essaie d'abord `wing_icone.ouvrir_fenetre_dediee()` : le navigateur par défaut en mode application (Chromium sauf Opera) ou en nouvelle fenêtre (Opera, Firefox, qui ignorent ou n'ont pas `--app`), avec un filet de 30 s (`_verifier_fenetre` ; 10 s ajoutait un 2e onglet à un Opera lancé à froid, qui restaure d'abord toute sa session) qui ouvre l'onglet ordinaire si la page ne s'est pas connectée, pour que le bouton de la barre des tâches retrouve toujours la fenêtre par son titre ; sinon `webbrowser.open` comme avant (détails : `docs/WINDOWS.md`). Fermer cette fenêtre n'arrête pas l'app, comme un onglet.

🔒 **Fail-safe : l'icône ne bloque JAMAIS le démarrage.** `wing_icone.preparer()` renvoie
`None` — et `main()` sert comme avant — si : la variable d'environnement
**`WING_SANS_ICONE=1`** est posée (secours / diagnostic) ; le process tourne en **root**
(repli administrateur macOS : pas de session graphique de l'utilisateur) ; la
bibliothèque (pyobjc) est absente ; ou toute exception survient en préparant l'icône
(journal `journal.icone.ko`). Un appel de `🔄` (`os.execv`) remplace le process : l'icône
disparaît avec lui et la nouvelle instance en pose une neuve.

👻 **Pas d'icône fantôme sous Windows** : le bouton est celui d'une fenêtre du process ; `arret_propre()` finit par `os._exit(0)`, Windows détruit la fenêtre et le bouton disparaît avec le process (ce qui n'était PAS vrai d'une icône de zone de notification, retirée seulement à la sortie de la boucle).

🐢 **Piège App Nap (macOS) — NE JAMAIS retirer sa désactivation.** Une app du Dock SANS fenêtre
visible est mise en « App Nap » par macOS, qui retarde ses minuteries : la boucle USB de la wing
tombait à **~7,7 Hz au lieu de ~31 Hz** (pastille Bridge orange, « SLOW USB loop »). Trouvé par
l'auteur avec la wing branchée le 10/12/2026. Mesure A/B, même build #290, mode bridge, même
matériel : **sans icône** (`WING_SANS_ICONE=1`) **31 Hz** ; **avec icône 7,7 Hz** ; **avec icône +
App Nap désactivé** (build #291) **30,7-31,2 Hz**. `boucle()` appelle donc
`NSProcessInfo.processInfo().beginActivityWithOptions_reason_(…)` AVANT `app.run()` (qui ne rend
jamais la main) et garde la référence dans `boucle._activite` (libérée, l'activité s'arrête).
Cause : supposée, non démontrée au sens strict (le correctif la lève). Règle : après TOUTE
modification de l'icône, **vérifier la cadence avec la wing branchée** (bridge démarré, ~31 Hz) ;
l'app tournait sans wing pendant tous les essais de l'icône, c'est pourquoi rien ne l'a montré
plus tôt. Contrôle de fumée n°85 (l) : exécute la vraie `boucle()` avec AppKit factice.
⚠️ Les options de l'activité NE DOIVENT PAS contenir le bit `1<<20` (`IdleSystemSleepDisabled`) :
`0x00FFFFFF` seul l'incluait et l'app empêchait le Mac de s'endormir (`pmset -g assertions` :
`PreventUserIdleSystemSleep`). On garde `(0x00FFFFFF & ~(1<<20)) | (0xFF<<32)` : App Nap
désactivé, veille système permise ; le contrôle (l) vérifie les deux bits.

⚠️ **Piège macOS** : la classe du délégué (`_Delegue`) est enregistrée auprès d'Objective-C
au premier `_preparer_macos()` ; un second appel dans le même process lèverait une erreur
(absorbée par le fail-safe). Le moteur ne l'appelle qu'une fois par process.

🔁 **Cmd+Tab ramène la page (macOS).** L'app n'a aucune fenêtre à montrer : activer l'app ne
faisait rien. Le délégué du Dock implémente `applicationDidBecomeActive_` → `ouvrir`, avec
deux gardes : ignoré pendant **6 s** après le chargement du module (`_T0` : macOS active l'app
à son propre lancement, et le démarrage ouvre déjà le navigateur) et jamais **deux fois en
moins de 2 s** (`_derniere`, que le clic sur le Dock met aussi à jour : il déclenche « rouvrir »
puis « activer » à la suite). Vu par l'auteur sur Mac (Cmd+Tab et clic Dock).

🪟 **Windows : le clic sur le bouton ne doit pas ouvrir un onglet de plus.** Constaté sur
l'Asus : chaque clic ouvrait un nouvel onglet (`webbrowser.open`). `main()` passe donc à
l'icône `_ouvrir_depuis_icone`, qui essaie, dans cet ordre : (1) `wing_icone.activer_fenetre_page()` —
la fenêtre du navigateur dont le titre contient « Wing → grandMA3 » (`EnumWindows`, restaure si
réduite, `SetForegroundWindow`) ; (2) `wing_icone.activer_onglet_page()` — UI Automation, pour
l'onglet CACHÉ derrière d'autres (le titre d'une fenêtre est celui de l'onglet affiché) : voir
`docs/WINDOWS.md` ; (3) en dernier recours, `_ouvrir_url` (jamais pire qu'avant).
⚠️ **Aucune condition sur `_ui_active()` pour (1) et (2)** (build #299) : le navigateur bride
les minuteries d'une page cachée, qui passe « inactive » (battement une fois par minute, mesuré
sur l'Asus) alors que son onglet existe ; garder cette condition ouvrait alors une NOUVELLE
fenêtre. Page vraiment absente : ≈ 1 s perdue avant l'ouverture. Le script UI Automation
**restaure la fenêtre réduite AVANT `Select()`** (l'ordre inverse donnait une page NOIRE, vu sur
#298). Vérifié sur l'Asus (Opera, #299) : onglet caché, fenêtre réduite (3/3), page endormie,
chemin rapide, deux fenêtres, double-clic.

📝 **L'arrêt depuis l'icône est tracé.** `_quitter_depuis_icone` écrit
`journal.moteur.arret_icone` AVANT `arret_propre()` (sans cela, l'arrêt par « Fermer la
fenêtre » ne laissait aucune ligne dans le journal — constaté sur l'Asus).

🪧 **Page : « Wing Bridge est arrêté ».** Fermer l'app laissait l'onglet affiché comme si tout
allait bien jusqu'à un rechargement manuel. `poll()` (`ui/bridge.js`) compte les sondages
ratés d'affilée (`echecsPoll`) : au **3ᵉ** il pose un voile plein écran (`voileMoteurArrete`,
textes `ui.bridge.arrete.*`), retiré au premier sondage réussi ; au redémarrage de l'app, le
changement d'`instance` recharge la page toute seule. Une page ne peut pas fermer son propre
onglet (le navigateur le refuse) : le voile le dit. Contrôle exécuté dans node (DOM factice).

🪧 **Un SEUL message d'arrêt, qui reste (build #289).** `quitApp()` ne réécrit plus la page
(la clé `ui.bridge.arrete_page` est supprimée) : après `/api/quit` il pose `arretDemande` puis le
voile. Tant que `arretDemande` est vrai, un sondage réussi ne retire PAS le voile — le moteur
répond encore une fraction de seconde avant de s'arrêter (constaté : le voile disparaissait puis
revenait). `hardReset()` pose `redemarrageEnCours` : la page « redémarrage » a son propre
message, le voile ne s'y superpose jamais. Contrôles exécutés dans node (3 scénarios : coupure
venue d'ailleurs, ⏻ Quitter, 🔄), tous vus rouges par réinjection.

⏱ **Démarrage : pas de 2ᵉ onglet.** `_ouvrir_navigateur` (`wing_ui.main`) est différé de **3 s**
et ne s'exécute pas si `_ui_active()` : un onglet resté ouvert après un « Quitter » se reconnecte
tout seul au redémarrage (voile → rechargement par changement d'`instance`), l'ouvrir en plus
donnait deux onglets (constaté sur l'Asus). Contrôle : lecture de source ordonnée + exécution de
la vraie fonction avec `_ui_active` / `_ouvrir_url` factices. Coût : ~3 s avant l'ouverture à
froid. Limite connue : un onglet en arrière-plan sonde plus lentement et peut ne pas être revenu
au bout de 3 s (un 2ᵉ onglet s'ouvre alors).

**Windows : vérifié sur l'Asus (Windows 11, Opera, build #299)** : fenêtre réduite et bouton avec
son trait, clic = page devant sans onglet de plus, « Fermer la fenêtre » = arrêt propre et journalisé,
onglet caché / fenêtre réduite / page endormie retrouvés sans nouvelle fenêtre, 🔄 et ⏻ Quitter.
**Non vérifié** : Edge, Chrome, Firefox, Brave, Vivaldi ; le coût processeur de la TOUTE PREMIÈRE
activation de l'accessibilité de Chromium ; Alt+Tab (une fenêtre réduite y figure).

### Démarrage rapide : le manuel de MA3 ne bloque plus l'ouverture du port (v1.2.0)

Lire les ~360 pages `keyword_*.html` du manuel MA3 prend de **12 à 60 s à froid sous Windows**
(analyse de l'antivirus à la 1ʳᵉ lecture) ; `migrate_profile` le faisait pour corriger la casse
des commandes du profil AVANT d'ouvrir le port : l'app semblait morte et l'utilisateur la
relançait. Désormais `main()` pose `wing_ma3.differer_lecture_manuel(True)` : `ma3_motscles()`
rend tout de suite un **repli** (mots que l'app connaît) ; le fil de fond
`terminer_demarrage_motscles` lit le manuel, lève le différé, puis `recorriger_profil_courant()`
repasse la correction de casse sur le profil déjà chargé (ne remplace une valeur que si elle n'a
pas changé entre-temps ; journal `journal.ma3.casse_recorrigee`). Mesuré sur l'Asus : la page
s'ouvre en 1 à 2 s au lieu de 12 à 28. Même chantier : le fichier du jeton s'écrit sous un nom
**unique par appel** (`<nom>.<pid>.<aléa>.part`), car trois instances lancées coup sur coup se
disputaient un nom fixe (`File exists` sous Windows).

### 🔄 « Redémarrer le moteur » : le bridge repart, l'onglet n'est pas doublé (v1.2.0)

`_post_hard_reset` pose deux variables d'environnement, héritées par l'`execv` (macOS) comme par le
process neuf (Windows) : `WING_BRIDGE_REPRISE=1` si le bridge tournait (ou si `resume_mode` valait
« bridge ») — lue et CONSOMMÉE par `reprendre_bridge_apres_redemarrage()`, qui arme `resume_mode`
(même mécanisme que « Démarrer automatiquement ») ; et `WING_ONGLET_OUVERT=1` si un onglet battait
(`_ui_active()`), pour que le successeur n'en ouvre pas un SECOND (l'onglet se recharge seul par
changement d'`instance`). La page n'affiche pas le voile « arrêté » pendant ce redémarrage
(`redemarrageEnCours`). Cas connu, non corrigé : l'ancien moteur peut avoir lancé un assistant
clavier avant de disparaître — deux assistants un court instant.

### Surveillance de démarrage de la page (v1.2.0) — un FILET, la cause n'est pas établie

Constat (Asus/Opera, 11/12/2026, 1 démarrage à froid sur 6) : HTML affiché, pastilles restées à « … »,
`demarrerInterface()` jamais exécutée (donc plus de `poll()`, pas de voile), et rien ne relançait.
Cause inconnue (le jeton périmé et le cache sont exclus par la lecture du code : `/api/status` n'exige pas
de jeton, les routes HTML/JS/locales posent `no-store`). Deux gardes : (1) `wing_ui.html`, script inline en fin
de `<head>` (donc AVANT les scripts `defer`) : si `window.__WING_VIVANT` n'est pas posé 10 s après le chargement,
`location.reload()` une seule fois (clé `sessionStorage` `wingRechargeDemarrage`, au plus 1/min ; stockage
indisponible → rien ; voile `#voileMoteurArrete` affiché → rien) ; `__WING_VIVANT` est posé au tout début de
`demarrerInterface` (`ui/init.js`). (2) `ui/i18n.js` `chargerCatalogues` : chaque catalogue a un délai de 5 s
(`Promise.race` + `AbortController`), pour que `I18N_PRET` se résolve toujours (repli sur le français du
balisage). Contrôle de fumée 85, sous-contrôle (p) (`smoke_icone._controle_demarrage_page`), vu rouge par
8 réinjections ; jamais vu dans un vrai navigateur.

### Pastille « Bridge » sans cadence périmée (v1.2.0)

`/api/status` expose `reprise_bridge` (= `STATE["resume_mode"] == "bridge"`). Wing débranchée, deux
chemins existent (voir `HARDWARE.md`, « Reprise du bridge ») : `WingUnplugged` (mode `bridge`) ou
le filet « flux muet » / `errno 5` sous Windows (mode `idle`, `resume_mode` = `bridge`). `majSanteBridge`
(`ui/bridge.js`) affiche donc, quand `!s.wing && (s.mode === "bridge" || s.reprise_bridge)`, la pastille
orange « en attente de la wing » SANS cadence — avant, elle gardait la dernière valeur (vert « 31,5 Hz »
sur Mac, « arrêté — 14,9 Hz » sur Windows). Contrôle de fumée 85, vu rouge par réinjection.
