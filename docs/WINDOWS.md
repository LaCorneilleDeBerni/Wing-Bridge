# WINDOWS — spécificités de l'exécution sous Windows x64

> 🇫🇷 This reference document is in French. Translation contributions are
> welcome — see `CONTRIBUTING.md`.

**Ce fichier = ce qui diffère quand Wing Bridge tourne sous Windows x64.** Le
protocole USB de la wing (paquets, bootloader, LEDs, DMX) est le même sur les
deux OS et reste dans `HARDWARE.md` ; ici, seulement ce qui est propre à
Windows.

🚫 **macOS reste la cible de référence.** Windows x64 est supporté ; Windows ARM
ne l'est pas (voir plus bas).

> 🧭 **Index de toute la doc technique** : [`README.md`](README.md) (quelle
> question → quel fichier). Avant de toucher au code : [`CONTRIBUTING.md`](../CONTRIBUTING.md)
> à la racine (méthode, règles de modification, pièges).

---

## État du portage

| Domaine | Windows x64 |
|---|---|
| Énumération USB de la wing | ✅ `pyusb` + backend `libusb` (voir plus bas) |
| Upload du firmware, boucle `usb_loop`, DMX, LEDs | ✅ code partagé avec macOS, non modifié |
| Démarrage du firmware (bootloader → applicatif) | ✅ fiable **en branchement USB direct** ; échoue à travers un adaptateur USB-C générique (voir « USB : brancher la wing ») |
| Assistant clavier (mode console) | ✅ `wing_keyboard_windows.py` — `SendInput` + vol de focus minimal |
| Détection de grandMA3 | ✅ `wing_ma3.py`, branches Windows |
| Capture du firmware intégrée | ✅ Windows x64 **uniquement** (USBPcap vendoré) |
| Icône « l'app tourne » (bouton de la barre des tâches) | ⚠️ `wing_icone.py` (petite fenêtre toujours réduite, ctypes) — bouton + trait tant que l'app tourne, rien une fois éteinte ; clic = ramène la fenêtre du navigateur (titre, sinon UI Automation, sinon ouvre la page : voir ligne suivante) — constaté : le premier essai ouvrait un onglet de plus à chaque clic ; « Fermer la fenêtre » = arrêt propre, journalisé ; **bouton, trait, « Fermer » et clic qui ramène la fenêtre vus sur l'Asus (builds #285 à #299, Opera)** (v1.1.1) |
| Fenêtre dédiée (v1.1.1) | ⚠️ `wing_icone.ouvrir_fenetre_dediee()` : **toujours le navigateur PAR DÉFAUT** (registre : `UserChoice\ProgId` → `HKCR\<ProgId>\shell\open\command`, guillemets et suffixe `-- "%1"` gérés ; Opera s'installe par utilisateur dans `%LOCALAPPDATA%\Programs\Opera`). Chromium **hors Opera** (msedge, chrome, brave, vivaldi, chromium) → `exe --app=URL --no-first-run` : fenêtre sans onglets, titrée par la page, donc retrouvée par `activer_fenetre_page()` (Brave/Vivaldi non vérifiés sur matériel). **Opera → `exe --new-window URL`** : constaté sur l'Asus (10/12/2026, Opera déjà ouvert), Opera IGNORE `--app` (fenêtre vide « Accès rapide », aucune page) — comme Firefox, fenêtre à part avec barre d'onglets. Firefox → `exe -new-window URL` (pas de mode application). **Filet pour tous** : le succès n'est plus déclaré au lancement ; `_ouvrir_url` arme un `Timer` de 30 s (`_verifier_fenetre` ; 10 s ajoutait un 2e onglet à un Opera lancé À FROID, qui restaure d'abord toute sa session) qui, si aucune page n'a battu le cœur (`_ui_active()` faux), ouvre l'onglet ordinaire (`webbrowser.open`) et journalise `journal.fenetre.repli`. **Tout le reste** (Internet Explorer, enregistré mais non-Chromium ; navigateur inconnu ; registre illisible ; exécutable disparu) → repli `webbrowser.open`, journalisé (`journal.fenetre.repli`) : jamais un AUTRE navigateur que celui de l'utilisateur (Edge peut être désinstallé). Aucun `--user-data-dir` : on garde le profil de l'utilisateur. `--no-first-run` : pas d'écran d'accueil au premier lancement d'un navigateur. **Vérifié sur l'Asus avec Opera par défaut (#297-#299)** : Opera ouvert → nouvelle fenêtre ; Opera fermé → 1 onglet, page connectée en ~3 s, aucun repli ; fermer la page = l'app continue ; relance avec la page ouverte = pas de 2ᵉ fenêtre. **Non vérifié** : Edge, Chrome, Firefox, Brave, Vivaldi, premier lancement d'un navigateur jamais ouvert, filet de 30 s en conditions réelles |
| Onglet caché → UI Automation (v1.1.1) | ⚠️ `wing_icone.activer_onglet_page()` : le titre d'une fenêtre de navigateur est celui de l'onglet AFFICHÉ, donc `activer_fenetre_page()` ne voit pas une page cachée derrière d'autres onglets (Opera lancé à froid restaure toute sa session dans une fenêtre). UI Automation expose chaque onglet : `powershell.exe -EncodedCommand` (UTF-16LE base64, **jamais un .ps1** : PowerShell 5.1 lit l'UTF-8 sans BOM en ANSI et la flèche « → » casse l'analyse) énumère les fenêtres `Chrome_WidgetWin_1` / `MozillaWindowClass`, cherche le `TabItem` dont le nom commence par « Wing → grandMA3 », fait `SelectionItemPattern.Select()` (**jamais `Invoke`** : la spécification du TabItem ne prévoit que la sélection), (1) si la fenêtre est réduite : la **restaure D'ABORD** et attend 300 ms (sélectionné pendant qu'elle est réduite, l'onglet n'est pas redessiné : page NOIRE, vu sur #298), (2) `Select()`, (3) `SetForegroundWindow`, puis imprime un jeton ; le Python ne croit que ce jeton (sinon `False`, délai de 6 s, ne lève jamais). **Coût ≈ 1 s** (démarrage de PowerShell). ⚠️ **Appelé UNIQUEMENT au clic du bouton, jamais au démarrage ni en boucle** : une requête UI Automation active l'accessibilité de Chromium, qui peut alourdir le processeur du navigateur — **non mesuré**. Ordre du clic : titre de fenêtre → UI Automation → ouverture de la page, **sans condition sur `ui_active`** (une page cachée est bridée par le navigateur et paraît inactive). **Vérifié sur l'Asus (Opera, #299)** : onglet caché 1,4 s, fenêtre réduite 3/3, page endormie plus d'une heure, deux fenêtres (la dernière active), double-clic = une recherche ; charge d'Opera mesurée < 1 % de la machine après un clic (la 1ʳᵉ activation de l'accessibilité n'est pas mesurée). **Non vérifié** : Edge, Chrome, Firefox, Brave, Vivaldi. |
| `vm_active()` (détection de VM, purement informatif) | ❌ non porté — renvoie toujours `False`, le champ `vm` du diagnostic est inerte |
| Windows **ARM** | ❌ non supporté : USBPcap n'a pas de pilote ARM64 signé, grandMA2 onPC n'existe qu'en x64 |

Le moteur figé (`build_windows.ps1`) produit un dossier `dist-windows\` (moteur +
assistant clavier) équivalent en fonctions au `.app` macOS. Il est buildé
`--noconsole` : au double-clic, aucune fenêtre de terminal, le navigateur s'ouvre
seul sur `http://127.0.0.1:8765`. La seule sortie propre est **⏻ Quitter** (plus
de `Ctrl+C`).

✅ **Build #250 buildé et testé en conditions réelles le 26/09/2026** (wing +
grandMA3 onPC + navigateur, machine Windows 11 dédiée) — voir le détail dans le
bloc `📍 OÙ ON EN EST` de `ETAT_PROJET.md`. Premier build Windows jamais buildé
ET testé avec du matériel réel.

### Packaging : `build_zip_windows.ps1`

Pendant Windows de `build_zip_macos.sh` — à lancer **après** `build_windows.ps1`.
Ne build rien : empaquette `dist-windows\` en zip (`wing_server\` et
`Wing Keyboard\` directement à la racine de l'archive, pas de dossier parent —
c'est la structure déjà publiée), puis vérifie un **round-trip complet** sur la
copie EXTRAITE (comme côté macOS, pour prouver ce que l'utilisateur final aura
réellement) :

1. `wing_server.exe` présent
2. `Wing Keyboard.exe` présent
3. `wing_firmware.bin` **absent** (propriété MA Lighting, jamais embarqué en
   build OSS)
4. aucune fuite de nom personnel

Le zip est **refusé** (script en échec, zip laissé en place pour inspection) si
un seul de ces contrôles échoue.

```powershell
cd src
.\build_zip_windows.ps1                 # dist-windows\ -> ..\WingBridge-Windows-x64.zip
.\build_zip_windows.ps1 -DistPath ... -ZipPath ...   # chemins explicites
```

🚫 **Pas de contrôle de signature** — contrairement au `.app` macOS (ad-hoc
signé), l'exécutable Windows n'est **pas signé** : SmartScreen avertit
l'utilisateur (« More info → Run anyway »), c'est le comportement attendu et
documenté dans le `README.md` (« First launch »). Rien à vérifier de ce côté,
volontairement omis.

⚠️ **Contrôle anti-fuite de nom personnel — même principe que
`WING_NOMS_PRIVES` côté macOS** (voir `build_zip_macos.sh`) : les motifs à
chercher ne sont **jamais écrits en clair** dans le script (un script suivi par
le dépôt public qui épèle le nom qu'il protège serait lui-même la fuite). Ils
viennent de `$env:WING_NOMS_PRIVES` (une regex, ex. `'Prenom|Nom'`), définie
**localement** sur la machine de build, jamais dans le dépôt. Sans elle, le
contrôle est **sauté proprement** (avertissement affiché), pas un échec
silencieux — il faut la définir pour qu'il s'exécute réellement avant une
publication. Différence assumée avec le script macOS : ce contrôle-ci scanne
**tous** les fichiers du zip, `.exe`/`.dll`/`.pyd` compris (pas de filtre
« fichier binaire » à la `grep -I`) — un chemin de build absolu
(`C:\Users\<compte>\...`) peut se retrouver embarqué dans un binaire figé par
PyInstaller sans passer par une seule ligne de texte source.

⚠️ **Encodage du script** : comme `build_windows.ps1`, ce fichier `.ps1`
contient du texte accentué et doit être enregistré en **UTF-8 AVEC BOM** — sans
BOM, PowerShell 5.1 le relit dans la page de code système (cp1252 en FR) et les
caractères multi-octets (tirets cadratins, points de suspension…) cassent le
tokenizer en plein milieu d'une chaîne (vu une fois en écrivant ce script :
`Le terme «voir» n'est pas reconnu comme nom d'applet de commande…`). Voir
« Pièges de build PowerShell » plus bas — même piège que `wing_version.py` côté
Python, dans l'autre sens (celui-ci veut une BOM, celui-là la refuse).

---

## USB : brancher la wing

### Backend libusb

`pyusb` n'embarque aucune DLL libusb. Le backend est fourni par un fichier
`libusb-1.0.dll` (backend WinUSB, ~166 Ko) **posé dans `src/`** — c'est un
mécanisme déjà prévu par `wing_init._backend()`, qui cherche la DLL à côté des
scripts avant tout repli. Aucune DLL dans `System32`, aucun pilote modifié : le
pilote **WinUSB** déjà associé à la wing par Windows est justement celui avec
lequel libusb-1.0 sait dialoguer.

`build_windows.ps1` refuse de builder si `src\libusb-1.0.dll` est absente.

### 🟢 Brancher la wing DIRECTEMENT, jamais via l'adaptateur USB-C générique

La wing démarre **de façon fiable quand elle est branchée directement** sur un
port USB-A natif (racine → contrôleur xHCI). Elle **ne démarre pas** à travers un
adaptateur / hub USB-C générique à puce `VID_1A86&PID_809D` :

| Chemin | Taux de démarrage du firmware |
|---|---|
| **Direct** sur Root Hub 3.0 (aucun hub intermédiaire) | ~100 % (des dizaines de branchements, 0 échec) |
| **Via l'adaptateur** `VID_1A86&PID_809D` | **0 %** — retour bootloader systématique |

Preuve symétrique (même wing, même câble, même session, back-to-back à froid,
seule différence l'adaptateur dans la chaîne) : **6/6 échecs** via l'adaptateur,
**6/6 succès** en direct. Le `DevicePath` de l'instance USB départage les deux
cas sans ambiguïté (le parent immédiat de la wing est soit le concentrateur
générique, soit directement le Root Hub 3.0).

⚠️ **Ce qui est prouvé, c'est CE hub précis**, pas « les hubs en général ».
D'autres adaptateurs / hubs n'ont pas été testés.

**Rien à corriger côté code** : la séquence de `wing_init.py` marche telle quelle
en branchement direct.

### Comment la cause a été isolée

Avant de trouver l'adaptateur, toutes les explications logicielles ont été
épuisées et écartées, chacune indépendamment :

- **Ce n'est pas libusb.** La séquence firmware + `FW_CFG` réécrite en appelant
  `winusb.dll` directement (ctypes, sans libusb) reproduit l'échec à l'identique.
- **Ce n'est pas une policy de pipe.** Matrice `RAW_IO` / `SHORT_PACKET_TERMINATE`
  / `IGNORE_SHORT_PACKETS` / `PIPE_TRANSFER_TIMEOUT` : aucune ne fait booter en
  applicatif. `SHORT_PACKET_TERMINATE` change seulement le **code d'erreur** de
  `FW_CFG` (write accepté au lieu d'un stall), jamais l'issue — le stall était un
  symptôme, pas la cause.
- **Ce n'est pas un paquet manquant.** Le firmware envoyé est md5-identique à
  celui de grandMA2 onPC ; Hello / `FW_END` / `FW_CFG` identiques ; reboot et
  descripteurs identiques. Renvoyer `FW_CFG` une 2ᵉ fois après ré-énumération est
  **réfuté 3/3** (la wing accepte, reboote, retombe en bootloader — voir
  `HARDWARE.md`).
- **Ce n'est pas la veille sélective USB.** Registre : aucun opt-in
  (`DeviceIdleEnabled`, `SelectiveSuspendEnabled`) sur le chemin de la wing.
  Coupée au niveau système (`powercfg`), 5/5 essais échouent à l'identique.

Toutes ces captures / mesures **passaient par l'adaptateur** : elles ont servi à
éliminer une à une les causes logicielles et à forcer à remonter la chaîne USB
physique. Même schéma que côté macOS, où la cause d'un symptôme identique était
un **câble de données défectueux** (`HARDWARE.md`, section « Chantier 1 —
clos »).

### Signatures d'échec (pour mémoire — cause = l'adaptateur)

Deux signatures observées, deux noms du **même** fait :

- **Mode A** — `FW_CFG` écrit OK, la wing reste ~0,2 ms sur le bus, la lecture
  suivante ne rend que des zéros.
- **Mode B** — le write de `FW_CFG` stalle (`pipe (stall)` / `device parti`), la
  wing quitte le bus avant toute lecture. Dominant.

Vérifié au niveau bus (USBPcap) : **aucun STALL_PID** nulle part ; la complétion
de `FW_CFG` porte `USBD_STATUS_INVALID_PARAMETER` (rejet côté pile hôte), pas un
STALL, pas un « device gone ». Le device ne quitte pas le bus à +0,2 ms — il
ré-énumère ~1,3 s plus tard (le vrai reboot). Les étiquettes du code
(« stall », « device parti », « +0,2 ms ») **ne sont pas fiables** et varient
d'un run à l'autre sur le même échec : **toujours se fier au bus, jamais à
l'étiquette**.

### Piloter une wing déjà démarrée par grandMA2 onPC (« cas 1 »)

Si grandMA2 onPC démarre la wing en applicatif puis est fermé, Wing Bridge sait
reprendre la main — `full_init()` lit la vitesse de lien (speed 2 = applicatif),
exige `repond_au_poll`, et rend le device **sans jamais renvoyer le firmware**.
Deux conditions, toutes deux nécessaires (mesuré 3/3) :

1. **Rattraper la wing dans la fenêtre** après la fermeture de grandMA2 onPC.
2. **Ne jamais lâcher la poignée USB.** ~1 s après le relâchement de la poignée
   (bridge fermé ou planté), la wing reboote en bootloader. Le reset n'est pas dû
   à la fermeture de grandMA2 onPC en soi, mais à l'absence d'un hôte tenant la
   poignée.

⚠️ Tant que `gma2onpc.exe` tourne, son pilote (`OnPCWingDeviceClass`) **tient la
wing** — Wing Bridge (WinUSB) ne peut pas la reprendre (elle apparaît
« opérationnelle 12 Mb/s » mais muette). Fermer grandMA2 onPC → la wing repart.

---

## Auto-démarrage tardif de la wing

Après un upload firmware suivi d'un `FW_CFG` refusé, la wing reboote en
bootloader **mais le firmware est resté en RAM** : elle finit parfois son boot
toute seule et repasse de 480 Mb/s à 12 Mb/s **sans quitter le bus**, à un délai
variable (mesuré ~7 s à ~25 s).

L'ancienne logique ratait toujours ce cas : le verrou `attend_rebranchement` ne
se lève que sur un **départ réel du bus**, jamais sur un simple changement de
vitesse.

**Correctif** (`wing_connexion.py`, boucle `usb_loop`, branche
`attend_rebranchement`) : on surveille aussi la **vitesse USB**. Wing présente ET
applicative → on lève le verrou, la reprise se fait au tour suivant en **cas 1**
(aucun renvoi de firmware). Purement une lecture (`_trouver` + `dev.speed`),
aucune poignée ouverte, non bloquant.

⚠️ **Code partagé avec macOS** — le correctif peut y bénéficier aussi, mais n'y a
pas été revalidé. Depuis les correctifs de branchement direct, la wing boote
systématiquement sous Windows : ce chemin est **dormant** (jamais emprunté en
pratique), donc ni « sain » ni « à vérifier » — code en place, inoffensif.

---

## Reconnexion après un décrochage à chaud

Après un débranchement/rebranchement à chaud **pendant que l'app tourne** — ou
après un décrochage logiciel du Bridge (même exception `WingUnplugged`) — la wing
revient énumérée « opérationnelle » (12 Mb/s) mais **muette** au poll (écritures
acceptées, lectures vides 10/10 sur les deux poignées). `full_init` cas 1 rendait
alors « muette » → `return None`, sans fin : seul un redémarrage de l'app la
retrouvait.

**Solution — reconnexion complète automatique.** Le cas 1 fait déjà un test
exhaustif (10 polls × 2 poignées neuves, jamais de succès partiel) : un seul
verdict « muette » suffit comme preuve.

- Au 1ᵉʳ « muette » dans un épisode `WingUnplugged`, `full_init` arme
  `RECO_MUETTE["force_demande"]`.
- La **boucle USB** (seule propriétaire du device) le consomme au tour suivant et
  appelle `connect_wing(force_operateur=True)` → `full_init(force_operateur=True)`
  saute le cas 1 → cas 2 → `upload_firmware(force_operateur=True)`, qui contourne
  les deux refus « wing speed 2 » et renvoie le firmware.
- On ne touche jamais l'USB depuis le thread HTTP.

**Garde-fou firmware intact** : `force_operateur` vaut `False` par défaut. Le
seul `force_operateur=True` runtime est dans `usb_loop`, gardé par
`force_demande`. Le contrôle smoke « aucun firmware à une wing déjà
opérationnelle » reste vert.

Perte → récupération ≈ 19 s (dont ~7 s de rebranchement physique) ; récupération
logicielle pure ≈ 12 s, sans redémarrage, sans clic.

⚠️ Risque assumé : si l'upload Mode-B cale, la wing peut rester en bootloader (un
vrai débranchement la relance).

---

## Détection de grandMA3

`ma3_reachable()`, `ma3_sockets()` et `_port_ecoute()` reposaient sur des outils
Unix uniquement — leurs échecs étaient **avalés en silence** par un `try/except`
prévu pour les pannes transitoires, ce qui masquait l'incompatibilité de
plateforme (le panneau de santé restait « MA3 absent » alors que grandMA3
tournait).

| Fonction | macOS | Windows |
|---|---|---|
| `ma3_reachable()` — process vivant ? | `pgrep -i gma3` | `wing_keyboard_windows.find_ma3_pid()` — fenêtre GLFW30 de `app_gma3.exe`, **ré-énumérée à chaque appel**, aucun cache de PID (même principe « à chaud » que `pgrep`) |
| `_port_ecoute()` — port UDP écouté ? | `netstat -an -p udp`, format BSD (`127.0.0.1.8000`, séparateur `.`) | `netstat`, format Windows (`0.0.0.0:8000`, séparateur `:` ; `endswith(":8000")` évite qu'un port `48000` matche) |
| `ma3_sockets()` — compte de sockets | `pgrep` + `lsof -i` | PID via `find_ma3_windows()` puis `netstat -ano` compte les lignes du PID |

**`psutil` volontairement écarté** : non installé, et l'ajouter romprait la
contrainte « distribuable sans l'environnement de build ». `netstat` est déjà
présent partout.

⚠️ **Décodage `netstat`** : `subprocess.run(..., text=True)` décode avec la
codepage locale (cp1252 en FR), qui bute sur certains octets → `UnicodeDecodeError`
avalé → port signalé « muet » à tort. Les appels `netstat` passent
`errors="replace"` (on ne matche que de l'ASCII : « UDP », « :8000 », le PID).

⚠️ **`CREATE_NO_WINDOW`** sur les appels `netstat` : sinon une fenêtre console
clignote en boucle dans le build `--noconsole`.

---

## Assistant clavier Windows

`wing_keyboard.py` est un simple sélecteur (`sys.platform`) : `wing_keyboard_macos.py`
(CGEvent, inchangé) ou **`wing_keyboard_windows.py`** (`SendInput` + vol de
focus).

### Pourquoi `PostMessage` ne suffit pas

Le mode réellement utilisé par la wing exige **ShCuts activé** dans MA3. Mesuré :

| Mode MA3 | `PostMessage` (arrière-plan) | `SendInput` + focus |
|---|---|---|
| ShCuts OFF (texte) | ✅ | ✅ |
| **ShCuts ON** (le mode réel) | ❌ **rien**, même sur une touche simple, même avec `AttachThreadInput` | ✅ **seulement si MA3 a le focus** |

En ShCuts ON, MA3 ne consomme que les **vrais événements clavier** et seulement
quand il a le focus. Contrairement à macOS (`CGEventPostToPid` sans premier
plan), Windows n'offre aucune voie « arrière-plan » qui marche.

### Le mécanisme — vol de focus minimal

- Si MA3 est **déjà** au premier plan → on injecte, on ne touche à rien.
- Sinon : mémoriser le HWND courant, `SetForegroundWindow(MA3)` (fiabilisé par
  `AttachThreadInput`), injecter en `SendInput`, **restaurer immédiatement** le
  focus précédent.
- `SetForegroundWindow` refusé (restriction anti focus-stealing) → on
  **journalise** et on n'envoie pas. Jamais d'échec muet.
- Imprimables → **événement TOUCHE VK** (pas `WM_CHAR`, pas `KEYEVENTF_UNICODE`) :
  en ShCuts ON, un événement caractère unicode ne déclenche pas les raccourcis.

**Compromis assumé : fiabilité > confort visuel.** Le vol de focus est visible
(MA3 passe devant ~¼ s) et coûte **≈ 250 ms par frappe** — c'est le seul moyen
mesuré de faire arriver une frappe en ShCuts ON.

### AZERTY — chiffres en position US

Sur AZERTY, `VkKeyScanW('8')` réclame **Shift** ; or en ShCuts, « Shift = touche
MA », donc MA3 lit « MA+8 ». MA3 lit ici la **position** de touche, pas le caractère
produit (pour les chiffres, non revérifié le 03/12/2026) — même règle « position US » que le projet applique déjà aux raccourcis à
modificateur (`KEYBOARD_MAPPING.md`). `type_char` envoie donc les chiffres en
position US nue (`0x30`–`0x39`). Les lettres partagent leur VK AZERTY/QWERTY
(`s` → `0x53`), `VkKeyScan` suffit. Un passage des lettres et chiffres par
scancode US (commit 6cb8e1f) a été **annulé le 03/12/2026** pour les LETTRES
(mesure contraire, voir la section suivante) ; les chiffres sont revenus à ce
VK de la rangée du haut, sans Maj.

### Ponctuation : scancode de position US ; lettres et chiffres : disposition

🐛 Vu sur Windows 11, AZERTY fr-FR, grandMA3 2.5.1.0 (ShCuts actif) : la table
est envoyée et relue par la sonde, le journal note
« ⬇ « minus » maintenue / ✓ 1 frappe(s) → MA3 », mais le bouton « - » (frappe
« minus ») ne fait rien ; « Move » réglé sur « semicolon » non plus. Les lettres
(« s » → Store) marchent.

**Mesure 1** (`MapVirtualKeyW(vk, 0)`, disposition fr-FR AZERTY) : `minus`
VK 0xBD → scancode **0x00** (aucun) ; `semicolon` 0xBA → 0x1B (position US de
« ] ») ; `equal` 0xBB → 0x0D ; `period` 0xBE → 0x33 ; `comma` 0xBC → 0x32. Un VK
OEM suit la disposition active ; l'événement de « minus » partait donc avec
`wVk=0xBD, wScan=0`.

**Correctif pour la ponctuation** (`src/wing_keyboard_windows.py`) : injection par
SCANCODE de la position physique US, avec `KEYEVENTF_SCANCODE` (0x0008) et
`wVk=0` — triplets `(0, scancode, SCANCODE)` à l'appui,
`(0, scancode, SCANCODE | KEYUP)` au relâchement. Table `NAMED_SCAN_US` :
minus 0x0C, equal 0x0D, leftbracket 0x1A, rightbracket 0x1B, semicolon 0x27,
apostrophe/quote 0x28, grave 0x29, backslash 0x2B, comma 0x33, period 0x34,
slash 0x35.

**Mesure 2 (03/12/2026, Windows 11, AZERTY, grandMA3 2.5.1.0, ShCuts actif ;
`POST /api/console/test`, lecture visuelle de la ligne de commande de MA3)** :
- « minus » par scancode US 0x0C → « - » apparaît : **la ponctuation par
  scancode US fonctionne** ;
- pageup / pagedown (touches nommées, par VK) → fonctionnent (changement de page
  lu par la sonde) ;
- « s » → « Store » (même VK et même position sur AZERTY et QWERTY) ;
- « a » envoyé par scancode US 0x1E (VK 'A') → **rien d'utile** ; avant le
  commit 6cb8e1f, le bouton « At » faisait « At » ;
- « q » (VK 'Q', scancode US 0x10) → « At » : sur AZERTY le scancode US 0x10 est
  la touche étiquetée A, et grandMA3 la lit comme la LETTRE A.

**Conclusion tirée de la mesure** : pour les **lettres**, grandMA3 lit la touche
telle que la disposition de l'utilisateur la produit, PAS la position physique.
Le passage des lettres et chiffres par scancode US (commit 6cb8e1f) était donc
une erreur pour les lettres ; il est **annulé le 03/12/2026** (tables
`SCAN_US_LETTRES` / `SCAN_US_CHIFFRES` supprimées). Lettres, chiffres, touches
nommées non OEM (Enter, Esc, F1–F12, flèches, pages…) et modificateurs sont
envoyés par VK avec le scancode de la disposition (`evenement_touche`
renvoie `(vk, scancode de la disposition, 0[|KEYUP])`) :
- lettre : `type_char` → `VkKeyScanW` (Maj si majuscule) ;
- chiffre : VK de la rangée du haut (`0x30`–`0x39`) SANS Maj (envoi « validé par
  l'auteur » avant 6cb8e1f, rétabli) ;
- « + » : touche `equal` (VK 0xBB → scancode US 0x0D) sans Maj, inchangé (e09e4d2) ;
- combo (au moins un modificateur) : voir la section suivante — la base part par
  scancode US, pas par VK.

### Base d'un combo (Ctrl/Alt/Maj + lettre ou chiffre) : position US

**Mesure 3 (03/12/2026, même machine)** : le bouton Move réglé sur « Ctrl+M »
(table MA3 : `KeyCode="MOVE" Shortcut="Ctrl+M"` dans les deux fichiers) ne faisait
**rien** avec le build 775f21d, dont le journal disait « combo « Ctrl+M » → VK
0x4d (position US) » : VK 'M' + scancode de la DISPOSITION (0x27 sur AZERTY, la
position US de « ; »), donc MA3 recevait « Ctrl+Semicolon ». Avec les builds
6cb8e1f/e09e4d2 (base du combo par scancode US 0x32, `KEYEVENTF_SCANCODE`,
modificateurs en VK), Move avec Ctrl+M **marchait**.

**Règle mesurée** : *avec* modificateur, grandMA3 lit la POSITION US de la touche
de base ; *sans* modificateur, la lettre produite par la disposition. En code :
`evenement_base_combo(vk, mods, relache)` (fonction pure) renvoie, pour une base
lettre a–z ou chiffre 0–9 avec au moins un modificateur,
`(0, scancode US, SCANCODE[|KEYUP])` (table `_SCAN_US_LETTRES_CHIFFRES` : Q 0x10…
P 0x19, A 0x1E… L 0x26, Z 0x2C… M 0x32, 1…9 = 0x02…0x0A, 0 = 0x0B) ; sinon elle
rend exactement `evenement_touche`. Les modificateurs restent envoyés par VK.
Un caractère SEUL (`type_char`, majuscule et son Maj comprise) n'y passe jamais.

Chemin d'une frappe : `type_spec` / `key_down` / `key_up` → `resolve_spec` →
modificateurs par `_ev_down` / `_ev_up` → **`evenement_touche`** ; **base** :
`type_spec` → `_tap(..., combo=True)` (appui puis relâchement), `key_down`
(appui long : appui), `key_up` (relâchement avec les modificateurs mémorisés) →
tous par **`evenement_base_combo`**, qui retombe sur `evenement_touche` pour la
ponctuation et les touches nommées (seule fonction à construire un triplet) →
`_send_events` → `SendInput`. Journal : « « minus » → scancode US 0x0c (position
physique) » pour la ponctuation, « combo « Ctrl+M » → scancode US 0x32 (position
physique) » pour une base lettre/chiffre avec modificateur.

**Mesure 4 (03/12/2026, même machine, build 698591d)** — résultats lus par l'auteur
dans grandMA3 (ShCuts actif) :
- *injection par `POST /api/console/test`, une touche à la fois* : « a » → « At »
  (après le retour des lettres à la disposition) ; « s » → « Store » ; « q » →
  « At » (avant ce retour) ; « 1 » → « 1 » (grandMA3 ajoute « Fixture » tout seul) ;
  `equal` → « + » ; `comma` → « xkeys » ; `period` → « . » ; `slash` → « / » ;
  `minus` → « - » ; `semicolon` → rien (aucune entrée « Semicolon » dans
  `KeyboardShortCuts.xml` de MA3, ce n'est pas un défaut) ; pageup/pagedown →
  changement de page lu par la sonde ;
- *vrai clavier AZERTY de l'auteur, même fenêtre* : la touche étiquetée « ; » (position
  US de la virgule) affiche « xkeys » ; la touche « = » affiche « + » ; la touche
  étiquetée W (position US de Z) avec Ctrl déclenche Oops ; la touche M seule ne
  fait rien (aucune fonction simple liée à M). Donc **la ponctuation et la base
  d'un combo sont lues par POSITION US ; les lettres seules, par la lettre que la
  disposition produit** ;
- *boutons de la wing* : « + » → « + » ; Move (Ctrl+M) → fonctionne ; l'auteur
  rapporte ensuite que **toutes les touches de la wing fonctionnent** (sans
  détail touche par touche : seuls Delete et Move apparaissent dans les journaux
  de l'assistant clavier pour la période du test de combos).

**⚠️ Ce qui n'est PAS vérifié**
- les **chiffres** autres que « 1 » (rangée du haut sans Maj), jamais mesurés un à
  un ;
- les autres combos (Ctrl+Z, Ctrl+G, Alt+S, Ctrl+Alt+V, Ctrl+1…) **par la wing**,
  un à un : la règle « base de combo = position US » est confirmée sur le clavier
  de l'auteur (Ctrl+W → Oops, Ctrl+C/D/G/P/S, Ctrl+Alt+V, Alt+S/C) et sur la wing pour
  Move, pas pour chaque bouton ;
- les combos au clavier non AZERTY, les claviers QWERTZ ou autres ;
- les **majuscules** (VK de la lettre avec Maj) : en ShCuts, Maj est la touche
  MA — comportement non vérifié ;
- macOS : non traité (même problème probable via la table `LAYOUT`).

### Limites connues, non résolues

- **Appui long (hold)** : le focus est rendu **entre** `hold_down` et `hold_up`.
  Le maintien natif MA3 (Clear maintenu = ClearAll…) n'est pas fiable par ce
  chemin. **Historique, mesuré le 03/12/2026** : le maintien de **Oops** (Ctrl+Z,
  un combo) fonctionnait, celui de **Store** (la lettre « s ») NON. Cause lue
  dans le code : `key_down` ne maintenait que ce que `resolve_spec` résolvait en
  touche (touches nommées et combos) ; une lettre seule, un chiffre seul ou « + »
  repartaient par `type_char` en un simple tap, et le journal disait « appui long
  impossible pour « s » (pas de vrai VK) — tap normal ».
  **Corrigé (code, non mesuré sur machine)** : `vk_caractere_seul_maintenable`
  rend maintenables la lettre **minuscule** seule (VK de la lettre majuscule, sans
  Maj), le chiffre seul (VK 0x30 + chiffre, sans Maj) et « + » (touche « equal »,
  VK 0xBB, scancode US 0x0D, sans Maj). `resolve_spec` renvoie alors `(vk, [], None)`,
  `key_down` envoie l'appui (`evenement_base_combo` → `evenement_touche`, sans
  modificateur) et `key_up` le relâchement ; le journal dit « ⬇ « s » maintenue » /
  « ⬆ « s » relâchée ». Le **tap** n'a pas changé : `type_spec` passe toujours par
  `type_char` pour ces trois cas. Une majuscule seule garde son Maj et reste un tap.
  **Mesuré le 03/12/2026 sur l'Asus (build 0ac894d), rapport de l'auteur : Store
  maintenu fonctionne sur la wing.** **NON vérifié** : le comportement de la
  répétition automatique de Windows pendant un maintien (non observé) ; les
  claviers non AZERTY ; macOS (non touché). Le VK du maintien est celui de la
  lettre majuscule, alors que le tap d'une lettre passe par `VkKeyScanW` : les deux
  coïncident pour une minuscule sur AZERTY, pas démontré pour d'autres dispositions.
- **Caractères accentués / symboles** au-delà des chiffres : repli
  `KEYEVENTF_UNICODE`, qui ne déclenche pas les raccourcis ShCuts. Rare pour la
  wing (mots-clés en minuscules), assumé.

Piste future notée, non engagée : driver HID virtuel pour injecter sans vol de
focus.

---

## Capture du firmware intégrée (USBPcap)

**Windows x64 uniquement.** La distribution ne contient pas `wing_firmware.bin` :
l'utilisateur en extrait une copie depuis une capture de grandMA2 onPC poussant
le firmware à sa wing. Sur Windows x64, Wing Bridge peut faire toute la capture
lui-même — l'exigence étant que **rien ne reste installé** au-delà de la capture.

### Windows x64 uniquement — pas Windows ARM

Deux briques n'existent qu'en x64 : USBPcap (pilote-filtre noyau, aucun `.sys`
ARM64 signé) et grandMA2 onPC (la source du firmware). `capture_supportee()` lit
l'architecture **réelle** de l'OS (`PROCESSOR_ARCHITEW6432` / `PROCESSOR_ARCHITECTURE`,
pas celle du process qui peut être émulé) ; sur ARM, `_capture_statut()` renvoie
`null` et l'UI masque entièrement la carte. Repli : capturer sur un PC x64,
exporter le `.bin`, l'importer sur la machine ARM.

### Le spike ETW — refusé

Remplacer USBPcap par de l'ETW natif (`logman` / `tracerpt`, admin, zéro pilote)
a été testé et **refusé** : les événements USB de `FullDataBusTrace` ne portent
que la structure de l'URB (adresses, tailles, statuts), **jamais les octets
transportés** — vérifié en Start et Stop, de 3 o à 65 536 o, avec et sans `-lr`.
USBPcap reste la seule voie mesurée pour obtenir la charge utile.

### La forme CLI de USBPcapCMD

`USBPcapCMD.exe` sait parler le protocole *extcap* de Wireshark, mais la forme
CLI simple suffit et a été vérifiée en réel :

```
USBPcapCMD.exe -d \\.\USBPcapN -o sortie.pcap -A --capture-from-new-devices -b 134217728
```

- `-A` capture ce qui est **déjà branché** ; `--capture-from-new-devices` ce qui
  se branche **pendant** — deux drapeaux distincts, **les deux nécessaires** pour
  le cas « débranche puis rebranche ».
- Sortie : un `.pcap` **classique** (pas pcapng), que `wing_firmware_extract.py`
  lit déjà.

⚠️ **`USBPcapCMD.exe` casse la capture de sa sortie sous PowerShell.**
`& USBPcapCMD.exe ...` par variable ou `> fichier` rendent une sortie **vide**,
sans erreur : l'exe fait sa propre gestion de console (`AttachConsole` +
`freopen CONOUT$`) qui ne reconnaît pas la redirection PowerShell. **Seul**
`Start-Process -RedirectStandardOutput <fichier>` fonctionne.

### Capturer sur TOUS les root hubs

`USBPcapCMD.exe --extcap-interface=... --extcap-config` n'imprime **jamais** le
VID/PID par device (seulement `CM_DRP_DEVICEDESC`, une chaîne du Gestionnaire de
périphériques). Filtrer là-dessus serait un mirage. On capture donc en parallèle
sur **chaque** interface `USBPcapN`, chacune vers son propre `.pcap`, et Python
tente l'extraction sur chacun. Coût négligeable (~quelques process).

### Une seule élévation

`ShellExecuteExW(lpVerb="runas")` lance **un seul** `powershell.exe`
(chemin absolu sous `System32`), qui exécute le script
`wing_firmware_capture_eleve.ps1`. Celui-ci enchaîne install → capture → désinstall
lui-même, déjà élevé. `USBPcapCMD.exe` hérite l'élévation. Python (non élevé)
poll un fichier de statut JSON (écriture atomique `.tmp` + `Move-Item`) et fait
l'extraction (pur Python, lit les `.pcap` en cours d'écriture — le parseur tolère
un enregistrement final tronqué).

🔒 **Amorce vérifiée — audit du 25/09/2026 (I3).** Avant, la commande élevée
était `-File <chemin>` : le script et l'installeur USBPcap étaient lus **après**
le clic UAC, depuis des emplacements qu'un programme non élevé pouvait
réécrire entre-temps — il obtenait alors une exécution administrateur. Désormais
Python passe une **amorce** en `-EncodedCommand` (`_AMORCE`,
`_commande_eleve` dans `wing_firmware_capture.py`). Déjà élevée, elle :
1. crée `%ProgramData%\WingBridge-<guid>` **avec son ACL dès la création**
   (`Directory.CreateDirectory(chemin, DirectorySecurity)` : Administrateurs +
   SYSTEM, sans héritage) — aucun instant où le dossier est inscriptible par
   l'utilisateur ;
2. y copie le script et l'installeur, puis calcule `Get-FileHash` **sur la
   copie** et la compare aux empreintes figées dans le code Python
   (`SCRIPT_CAPTURE_SHA256`, `SCRIPT_RETIRER_SHA256`, `USBPCAP_SHA256`) ;
3. n'exécute que la copie vérifiée, et refuse tout le reste.

Le script de retrait (`wing_firmware_retirer_eleve.ps1`) passe par la même
amorce. ⚠️ **Modifier un `.ps1` change son empreinte** : il faut mettre à jour
la constante correspondante, sinon le contrôle `test_amorce_elevee_verifiee`
échoue (et, sous Windows, l'amorce refuserait le script). Piège rencontré en
écrivant l'amorce : PowerShell aplatit `@(@(a, b, c))` quand il n'y a qu'un
élément — la liste des copies est donc construite par `ArrayList.Add`.

✅ **Exécuté pour de vrai sous Windows le 26/09/2026** (harnais direct appelant
`_lancer_eleve` hors de tout le wizard, sur le script de retrait — sans danger,
USBPcap n'étant pas installé sur cette machine) :
- **Chemin normal** : vraie invite UAC, acceptée → statut final
  `uninstall_ok: true`, `termine: true`.
- **Chemin sabotage** : copie du script légitime + une ligne ajoutée, passée
  avec l'empreinte FIGÉE réelle (donc désormais fausse pour ce fichier modifié)
  → l'amorce refuse : `"erreur": "empreinte inattendue pour script.ps1 : …"`,
  `uninstall_ok: false`. La copie sabotée n'a jamais été exécutée.
- **Refus UAC** (clic accidentel sur « Non » pendant le premier essai) :
  `ok_lance=False`, `err="invite d'élévation refusée"` (`ERROR_CANCELLED`,
  1223) — bien distingué d'un échec technique.

🐛 **Deux bugs réels trouvés par cette exécution, corrigés le jour même :**

1. **Fichier de statut illisible par l'appelant (les deux scripts).** Le
   process ÉLEVÉ écrit `$StatusFile` dans un dossier créé par Python NON
   élevé (`tempfile.mkdtemp`) — le fichier hérite d'un ACL qui refuse la
   LECTURE au process non élevé qui doit le relire (`PermissionError`
   systématique, mesuré : `status.json` bien écrit, 78 octets, mais
   « Permission denied » en le relisant). Le script de capture avait déjà un
   correctif icacls, mais ciblant `$WorkDir` — le script de RETRAIT n'en avait
   aucun. **Impact réel** : le bouton de secours « Retirer le composant de
   capture » aurait toujours rapporté un échec/timeout, même en cas de retrait
   réussi. Correctif immédiat : même icacls ajouté dans
   `wing_firmware_retirer_eleve.ps1` (empreinte recalculée,
   `SCRIPT_RETIRER_SHA256` mis à jour).
2. **Le correctif ci-dessus ne suffisait pas : la faille était plus profonde.**
   Rejouer le chemin sabotage (empreinte inattendue) montrait le MÊME trou :
   60 s de timeout, aucun statut lu, alors que l'amorce avait bien tourné et
   refusé. Cause : `Stop-Amorce` (appelée par l'amorce PARTAGÉE, avant même de
   lancer l'un des deux scripts) écrit aussi dans `$statut` — et ni le
   correctif du script de capture ni celui, tout neuf, du script de retrait ne
   s'étaient encore exécutés à ce stade. **Corrigé à la racine** : le
   rehaussement de droits (icacls, lecture accordée au propriétaire du dossier
   de `$statut`) déplacé dans `_AMORCE` elle-même (`wing_firmware_capture.py`),
   en toute première action, avant la création du dossier `%ProgramData%`.
   Couvre désormais les deux scripts ET l'échec de l'amorce elle-même. Rejoué
   après correctif : le message d'erreur devient lisible (voir « chemin
   sabotage » ci-dessus).

Preuve indirecte supplémentaire, sans rapport avec l'amorce : le smoke test a
aussi trouvé et fait corriger, sur cette même machine, une course Windows dans
`os.replace()` — voir plus bas, section « Bug Windows trouvé par le smoke
test ».

⚠️ **Ce qui n'a PAS été rejoué** : le cycle complet
install→capture→désinstallation réelle de USBPcap (I4). Décision du 26/09/2026
: le correctif I4 est une SUPPRESSION pure (le bloc `PendingFileRenameOperations`
n'existe plus, dans aucun des deux scripts) — pas une nouvelle logique à risque
de régression. Confirmé par lecture des deux scripts, et indirectement par les
deux exécutions réelles ci-dessus (chemin retrait, USBPcap absent à chaque
fois) : aucune trace de ce bloc n'est apparue. Juger le gain de certitude d'un
cycle d'installation réelle (avec son ~1-3 s de coupure USB pendant que la wing
et MA3 tournaient) trop marginal pour le risque, sur cette machine en usage
réel.

⚠️ **`$WorkDir` est créé par Python (non élevé)** ; chaque fichier que le script
**élevé** y écrit héritait d'un ACL refusant la lecture au process non élevé. Le
script élevé pose donc, tout au début, un `icacls $WorkDir /grant "*<SID>:(OI)(CI)RX" /T`.
Depuis le 25/09/2026, le SID est celui du **propriétaire de `$WorkDir`**
(`GetOwner`) — l'utilisateur qui a lancé l'app, même si l'élévation s'est faite
avec un AUTRE compte administrateur ; repli sur l'identité courante si le
propriétaire est illisible. Avant, c'était toujours l'identité courante (celle
de l'admin qui a validé l'UAC). Même correctif : la variable `$args` du script,
qui masquait la variable automatique de PowerShell, s'appelle `$argsUsbpcap`.

✅ **Testé pour de vrai le 26/09/2026** — et incomplet : ce correctif ne
couvrait que `$WorkDir` (script de capture), pas `$StatusFile` du script de
RETRAIT (qui n'a pas de `$WorkDir`), ni l'échec de l'amorce elle-même AVANT
qu'aucun des deux scripts n'ait tourné. Les deux trous, trouvés par exécution
réelle, sont corrigés : icacls ajouté dans `wing_firmware_retirer_eleve.ps1`
(ciblant le dossier de `$StatusFile`) ET dans `_AMORCE` elle-même (voir
ci-dessus, « Une seule élévation »). Détail des deux bugs et de leur preuve
dans le paragraphe précédent.

### Un pilote-filtre de root hub ne se décharge pas à chaud

`Uninstall.exe /S` rend le code 0 et vide le dossier, mais :

- le **service** reste `RUNNING` avec `DeleteFlag=1` au registre ;
- `USBPcap.sys` reste **chargé** jusqu'au prochain redémarrage de Windows.

C'est le comportement standard d'un pilote-filtre actif sur un root hub.
⚠️ **Mise à jour 03/12/2026** : ce constat est antérieur au détachement du filtre
de classe (`Remove-UsbpcapClassFilter`) qui précède maintenant `Un_A.exe`. Sur
l'Asus, avec ce détachement, une capture réelle a laissé **aucun service** (`sc
query USBPcap` → 1060), aucun `USBPcap.sys` ni dossier, et `uninstall_ok=True`.
Le service compte donc comme résidu dans le verdict ; **cas non testé** : si le
détachement échouait, le bouton « Retirer le composant » pourrait afficher un
échec alors que seul le service attend un redémarrage. Donc
`usbpcap_present()` ne regarde **que** `USBPcapCMD.exe` (ce qu'on peut
effectivement exécuter ; Program Files, x86 ou dossier de l'entrée Uninstall —
voir la section suivante), jamais `sc query` seul. Et les messages d'échec ne renvoient
**pas** vers « Panneau de configuration → Programmes » (USBPcap n'y apparaît pas,
ce n'est pas un « Programme »).

⚠️ **Réinstaller PENDANT la fenêtre `DeleteFlag=1`** déclenche une **MessageBox
NSIS bloquante** (« Reboot is required before installation »), que `/S` et
`-WindowStyle Hidden` **n'empêchent pas**. Deux défenses :
`Test-DesinstallationEnAttente` lit `DeleteFlag` avant l'installeur et refuse
proprement ; `Start-ProcessAvecTimeout` (30 s) enveloppe tous les
install/désinstall et tue le process si la boîte apparaît.

### Un USBPcap qui n'est pas le nôtre : jamais écrasé, jamais retiré

Règle de l'auteur : l'app ne touche pas à un USBPcap qu'elle n'a pas posé. Avant le
03/12/2026, « déjà présent » = `USBPcapCMD.exe` sous `Program Files\USBPcap` ou
`Program Files (x86)\USBPcap`, et rien d'autre : un USBPcap posé ailleurs
(installeur Wireshark, dossier personnalisé) ou dont l'exe manquait alors que le
service existait passait pour « absent » → l'installeur `/S` repassait par-dessus,
puis NOTRE désinstallation le retirait.

`wing_firmware_capture.calculer_etat_usbpcap()` (fonction pure, sources
injectées — tests dans `smoke_firmware.py`, `_controle_usbpcap_ambigu`) rend :

| État | Critère | Effet |
|---|---|---|
| **présent** | `USBPcapCMD.exe` trouvé : Program Files, x86, ou dossier de l'entrée `HKLM\…\Uninstall\USBPcap` (`InstallLocation`, sinon dossier de `UninstallString`, vue 64 et `Wow6432Node`) | utilisé tel quel, `DejaPresent=1`, jamais désinstallé par nous |
| **ambigu** | aucun exe MAIS un indice : clé de service `Services\USBPcap`, `System32\drivers\USBPcap.sys`, `USBPcap` dans `UpperFilters` de la classe `{36FC9E60-…}`, entrée Uninstall | la capture **refuse** (clé `firmware.echec.usbpcap_ambigu`), sans élévation ni installeur : « USBPcap semble déjà installé ou à moitié retiré… Redémarre Windows ; s'il reste, retire-le toi-même, puis réessaie » |
| **absent** | rien de tout cela | installation normale |

Exception : **service ambigu + `DeleteFlag=1`** = NOTRE désinstallation qui attend
un redémarrage. Python laisse passer, et le script élevé garde son message dédié
(`Test-DesinstallationEnAttente`, testé AVANT le refus « ambigu »).
`usbpcap_present()` reste vrai **seulement** pour « présent ».

Défense en profondeur : `wing_firmware_capture_eleve.ps1` ne fait pas confiance à
`DejaPresent='0'`. Avant l'installeur il refuse si un exe est trouvé malgré tout, ou
si `Get-UsbpcapIndicesAmbigus` rend un indice. `Find-UsbpcapDir` (capture ET retrait)
cherche aussi dans le dossier de l'entrée Uninstall. La logique de désinstallation
de fin (`$installedByUs`) n'a PAS changé.

⚠️ **Limites, honnêtement**
- **Rien de tout cela n'a été exécuté sous Windows ni PowerShell** : la table d'états
  est testée sur des sources factices (macOS), les scripts `.ps1` sont relus et
  contrôlés en texte (ordre des blocs). À valider sur une vraie machine : USBPcap
  Wireshark installé ailleurs ; service seul après retrait raté.
- Le drapeau « installé par nous » (`usbpcap_installe_par_nous`) **ne distingue pas**
  notre USBPcap d'un USBPcap que l'utilisateur a réinstallé au même endroit après un
  retrait raté : dans ce cas le bouton de secours pourrait le retirer.
- Le script de retrait étant élargi à l'entrée Uninstall, un exe hors Program Files,
  si le drapeau est vrai, serait désinstallé par lui — comportement non vu en réel.
- Comportement de l'installeur NSIS lancé **par-dessus** une installation existante :
  **NON établi** (c'est justement pourquoi on refuse au lieu d'essayer).
- Un indice « ambigu » résiduel inattendu (ex. entrée Uninstall orpheline) bloque la
  capture jusqu'à un redémarrage ou un nettoyage manuel : refus voulu, par prudence.

### Attache À CHAUD du filtre — pas de redémarrage au 1ᵉʳ install

`USBPcap.inf` : `DriverPackageType = ClassFilter`, `ClassGuid = {36FC9E60-…}`.
L'installeur NSIS fait **une seule chose côté pilote** : ajouter `USBPcap` à
`HKLM:\SYSTEM\CurrentControlSet\Control\Class\{36FC9E60-…}\UpperFilters` (filtre
de **classe**, pas un `UpperFilters` par-périphérique — c'est là que les
premières enquêtes regardaient au mauvais endroit).

**Un filtre de classe ne s'insère dans la pile d'un périphérique qu'au
(re)montage de cette pile.** Celle des root hubs est montée au **boot** → après
un install frais, `--extcap-interfaces` rend **0** (service tourne, `.sys`
chargé, filtre dans aucune pile) → d'où le reboot historiquement demandé.

**Forcer le remontage** (`pnputil /restart-device` sur chaque `USB\ROOT_HUB*`,
repli `Disable-PnpDevice` / `Enable-PnpDevice` dans un `finally`) **insère le
filtre à chaud, sans redémarrage** — vérifié : retirer `USBPcap` de
`UpperFilters` + restart → 0 interface ; remettre + restart → 2 interfaces + une
capture `.pcap` valide.

`wing_firmware_capture_eleve.ps1` tente donc `Enable-UsbpcapFilter` dès que
`--extcap-interfaces` = 0, avant de renoncer. Le message « redémarre Windows »
n'est plus qu'un **repli non bloquant** (« fais-le quand tu veux, puis reclique »)
appuyé par le nettoyage différé.

⚠️ **Coût** : `pnputil /restart-device` sur un root hub coupe tout l'USB de ce
contrôleur ~1-3 s (atomique, auto-rétabli). Invisible sur un portable à clavier
interne ; blip d'entrée sur un poste à clavier USB, au 1ᵉʳ install seulement.

### Le retrait de USBPcap ne se fait qu'À BUS CALME

Si le `finally` du script élevé retire USBPcap **pendant** que grandMA2 onPC
tourne et que la wing est branchée, `Restart-RootHubs` ne décharge pas
`USBPcap.sys` (root hub occupé) → service bloqué `DeleteFlag=1` jusqu'au reboot,
**et** le filtre reste coincé dans la pile de la wing (qui a énuméré sur un hub
filtré pendant la capture) → **wing muette, boutons éteints** une fois la capture
finie.

**Séquence de retrait** : détacher le filtre de classe (`Remove-UsbpcapClassFilter`
retire `USBPcap` de `UpperFilters` + `Restart-RootHubs`) **AVANT** `Uninstall.exe`.
Le script élevé écrit `capture_finie` puis **attend `cleanup.flag`**, que Python
ne pose qu'après « grandMA2 onPC fermé » ET « wing débranchée ». Bus au calme →
`restart-device` décharge réellement `USBPcap.sys` → `Uninstall.exe` retire tout
le service, **sans reboot**. Balayage final : `Remove-Item` du dossier vide + de
`USBPcap.sys`, en attendant la fin de l'auto-désinstalleur NSIS `Un_A.exe`.

⛔ **`PendingFileRenameOperations` n'est plus touché** (audit du 25/09/2026,
I4 — retiré des DEUX scripts, le script de retrait l'avait aussi). Ce balayage
réécrivait une valeur système lue par Windows au démarrage pour en retirer les
paires USBPcap, qui ne font pourtant que « supprimer un chemin déjà absent » au
prochain boot : gain nul. Le risque ne l'était pas : si PowerShell écartait les
chaînes vides du `REG_MULTI_SZ` (hypothèse jamais vérifiée), les paires
[source, cible] se décalaient, et une suppression différée d'un AUTRE logiciel
devenait un renommage vers un mauvais chemin. Ne pas le remettre sans l'avoir
mesuré sur une vraie machine Windows.

**03/12/2026 : `uninstall_ok=False` à tort, verdict calculé AVANT la fin du
nettoyage.** *Constat* : deux captures réussies sur le même Asus Windows 11
(build adbf106) ont journalisé « elevated script finished (uninstall_ok=False) »
puis, côté Python, « USBPcap not removed » + « USBPcapCMD.exe absent → warning
ignored » (compensation de `_garder_flag_verifie`), alors que l'état final
mesuré sur la machine était propre (aucun pilote, `sc query USBPcap` → 1060,
dossiers et `USBPcap.sys` absents, aucune entrée Uninstall, aucun
`UpperFilters`). *Cause, établie par LECTURE du code (pas par exécution)* : dans
le `finally`, `$uninstallOk = -not (Test-Path $CmdExe)` était évalué 1 s après
`Uninstall.exe /S`, donc avant l'attente de `Un_A.exe` (qui finit de vider le
dossier après le retour de `Uninstall.exe`) et avant le balayage final ; si
`USBPcapCMD.exe` existait encore à cet instant, le verdict était faux alors que
le balayage nettoyait juste après. Le script de secours
(`wing_firmware_retirer_eleve.ps1`) avait exactement le même ordre. Non
mesuré : que `USBPcapCMD.exe` soit réellement encore présent à l'instant du
test sur l'Asus (aucun journal ne l'établit) — l'ordre fautif est prouvé par le
code, son déclenchement effectif reste l'hypothèse la plus cohérente avec les
observations. Autres causes possibles lues dans le code et écartées sans
preuve réelle : code de sortie de `Uninstall.exe` (il n'entrait pas dans le
verdict, seulement dans le message), `$u` nul (donnerait le message « ne s'est
pas terminé en 30 s », pas observé), exception avalée par le `try` interne du
balayage (n'affectait pas `$uninstallOk`). *Correction* : dans les deux scripts,
le verdict est désormais rendu APRÈS l'attente de `Un_A.exe` et le balayage, par
`Get-UsbpcapResidus` qui mesure l'état réel : `USBPcapCMD.exe`, dossier
`Program Files\USBPcap` (et x86), `USBPcap.sys`, service `USBPcap`. Vrai
seulement si rien ne reste ; sinon faux, avec `uninstall_error` qui nomme
précisément ce qui reste. Inchangés : « Uninstall.exe introuvable » et le délai
de 30 s (restent faux), `PendingFileRenameOperations` (intouché),
`installedByUs`, `needsReboot`. Le filet Python est conservé ; quand le script
dit vrai, `_doit_garder_flag_installe` rend faux AVANT le message
« avertissement ignoré », qui n'est donc plus journalisé. Gardé par le contrôle
71 (ordre des offsets, quatre critères, absence de l'ancien calcul, réinjection
des deux défauts). **À VÉRIFIER en réel** (PowerShell non exécutable lors de ce
correctif ; syntaxe du .ps1 non testée sous Windows) : la prochaine capture sur
l'Asus doit journaliser `uninstall_ok=True`, sans ligne « USBPcap not removed ».

### Nettoyage différé

Si le flag persistant `usbpcap_installe_par_nous` était vrai **avant** un run
(USBPcap laissé par une tentative antérieure) et que la capture **réussit** cette
fois, `retirer_composant_capture()` est appelé en fin de fonction — pour ne pas
laisser USBPcap installé indéfiniment simplement parce que le run qui a réussi
n'était pas celui qui l'avait posé.

### L'assistant 7 cartons (semi-automatique)

**Réécrit le 13/11/2026 (branche `correctifs-v1.0.2`), NON testé sur une
vraie machine Windows** — vérifié par le contrôle 49 du test de fumée
(primitives, route, audit de source, JS dans node) et par réinjection de
chaque bug surveillé ; le chemin réel (UAC, USBPcap, grandMA2 onPC) reste à
exécuter sur l'Asus.

**Pourquoi.** Les deux échecs connus (Dell XPS 7590, 09-10/10 ; Asus,
12/11 tentative 1) viennent d'un assistant qui **avançait tout seul** sur une
détection fausse ou trop tôt. Décision de l'auteur (13/11/2026) : **plus rien
d'automatique ne part sans un clic « Suivant », et « Suivant » n'est actif que
quand la détection du carton est verte.** Les délais (`TIMEOUT_*`) ne sont
plus des moteurs d'avancement : ce sont des **filets** derrière le clic.

**Mécanique** (`wing_firmware_capture.py`) : une primitive
`_attendre_suivant(n, detection, abandon=…)` boucle 1×/s, évalue
`detection()` → une liste de **pastilles** `{cle, etat, texte}` (🟢 `vert` =
détecté · 🔴 `rouge` = pas détecté, bloque · 🟠 `orange` = avertissement, ne
bloque pas), publie dans `CAPTURE_STATE` (`pastilles`, `attente_utilisateur`,
`suivant_possible`, `suivant_cle`) et ne rend la main que si l'utilisateur a
cliqué « Suivant » (événement `_SUIVANT`, posé par la route
`POST /api/firmware/capture/suivant` — jeton + origine comme `/cancel`, **409**
si aucune capture active ou si l'assistant n'attend pas de clic) **alors que
la détection est verte à l'instant où le clic est vu** : un clic arrivé au
rouge est **ignoré et journalisé** (`journal.fw.capture_suivant_ignore`).
Annulation respectée partout ; filet `TIMEOUT_CLIC_S = 900 s` (15 min) par
carton → fin propre (USBPcap retiré) avec `firmware.echec.clic_expire`.
L'interface (`ui/parametres.js`, `_fwCaptureCartons`) ne décide rien : elle
rend les 7 cartons depuis `s.capture` (fait / en cours / à venir / sauté),
n'active « Suivant » que sur `suivant_possible` (`fwSuivantActif`, fonction
pure exécutée dans node par le smoke), et déplace l'unique bloc Suivant /
Réessayer / Annuler dans le carton en cours — plus de barre `1/7 … 7/7`.

**Chantier F (16/11/2026, retours du test réel Asus) — NON testé sur Windows,
seulement par le contrôle 49 (5a-5e, node + réinjections).** L'assistant s'ouvre
en **panneau modal « Étape N/7 »** sur fond flou (`.fwFond`, `#fwCaptureProgress.fwModal`,
décision pure `fwAffichageCapture`) ; il se **ferme** après succès/annulation (reste, non modal, après un échec : pastille rouge + « Réessayer »), le bouton « Capturer » est masqué pendant, et l'import manuel (.pcapng/.bin) vit dans UN bloc repliable « Repli manuel » (`<details id="hFirmware">`), fermé par défaut et placé tout à la fin de la carte Firmware, sur tous les systèmes (plus de lien ni de logique d'affichage : le bouton « Capturer » reste, lui, dans `#fwCaptureBloc`).
Règle `button.btn:disabled` générale ; annulation voulue journalisée `journal.fw.capture_annulee_utilisateur` ; messages « firmware non configuré » → « Capturer » sur Windows x64 (`clesFirmwareManquant`, variantes `_capture`). Les journaux d'init (`journal.init.fw_non_configure`, `wing_init.py`) parlent encore d'import : hors périmètre.

| # | Carton | Pastilles (🟢 quand…) | Ce que le clic « Suivant » déclenche |
|---|---|---|---|
| 1 | 🟠 Préparation | **wing débranchée** (absence durable : 6 sondes « absente » d'affilée, `_SondeAbsenceDurable`, le seuil du chantier A) **et** **grandMA2 onPC lancé** (`gma2_onpc_lance`) | ⚙️ carton 2 : élévation (UAC), installation d'USBPcap, enregistrement |
| 2 | ⚙️ Autorisation Windows | **enregistrement en cours** (le statut du script dit « capture en cours » et le script vit) — filet `TIMEOUT_PREPARATION_S = 300 s` avant ce vert ; `abandon` si l'enregistrement s'arrête avant le clic | carton 3 |
| 3 | 🟠 Branche ta wing | **wing vue sur le bus** (`wing_sur_bus`) puis ⚙️ **firmware capturé** (blob valide extrait ; fenêtre `timeout_s` = 150 s pour voir la wing, puis `GRACE_APRES_WING_S` = 60 s, chantier B compris : le verdict vient après la dernière passe d'extraction). Le firmware est **sauvegardé dès ici**. Échec → pastille rouge avec la raison (`_cle_aucun_transfert`, chantier B) et bouton **« Réessayer »** = nettoyage propre puis retour au carton 1 (relance de `/api/firmware/capture`) | carton 4 |
| 4 | 🟠 Ferme grandMA2 onPC | `gma2onpc.exe` **absent** | carton 5 |
| 5 | 🟠 Débranche ta wing | absence durable (même sonde qu'au carton 1) | ⚙️ carton 6 : `stop.flag` + `cleanup.flag` → retrait d'USBPcap |
| 6 | ⚙️ Retrait d'USBPcap | `uninstall_ok` (vert) ; 🟠 orange si le retrait n'est pas confirmé (message de fin + bouton de secours) ; « déjà présent avant : laissé en place » sinon | carton 7 (`usb_exclusif` retombe, nudge `connect_wing(force=True)`) |
| 7 | 🟠 Rebranche ta wing | **wing sur le bus** puis **Wing connectée** (`etat.E.STATE["wing"]`) — le seul carton sans clic : « Wing connectée » **est** la fin | — |

**Après la sauvegarde du firmware** (carton 3), une annulation ou un filet
n'est plus un échec : l'assistant note `interrompu_au`, file au carton 6
(retrait d'USBPcap) et finit en « partiel » (`firmware.residu.assistant_interrompu`
ou `ma2_reste_ouvert`) ; l'interface marque les cartons sautés « sauté », pas
« fait ».

⚠️ **Conséquence sur le script élevé (qui ne bouge pas, empreintes figées) :**
une fois sa capture finie, `wing_firmware_capture_eleve.ps1` n'attend
`cleanup.flag` que **360 s** avant de retirer USBPcap **tout seul**. Avec des
cartons à clic (3 → 4 → 5), ces 360 s pouvaient expirer pendant que grandMA2
onPC tourne encore → retrait à bus occupé, service coincé jusqu'au reboot
(section « À BUS CALME » ci-dessus). L'assistant **n'écrit donc plus
`stop.flag` à l'extraction du blob** : l'enregistrement reste ouvert jusqu'au
feu vert du carton 6 (`_feu_vert_nettoyage` écrit `stop.flag` **puis**
`cleanup.flag` ; coût : quelques Mo de `.pcap` de plus), et `TimeoutS` passé au
script vaut `_fenetre_script_s(timeout_s)` = 4 × `TIMEOUT_CLIC_S` +
`timeout_s` + grâce + 120 s (≈ 65 min) pour que ce soient **toujours les
filets Python qui tombent en premier**. Le contrôle 49 (2) refuse une fenêtre
plus courte (vu rouge par réinjection de l'ancien `int(timeout_s)`).

**`usb_loop`** se retire du bus du carton 2 jusqu'à la fin du retrait d'USBPcap
(drapeau `CAPTURE_STATE["usb_exclusif"]`, **jamais** `actif`, qui couvre aussi
le carton 1 et le carton 7 où `usb_loop` doit au contraire tourner).

**Journal attendu d'une passe complète** (clés `journal.fw.*`) :
`capture_phase 1/7` → `capture_suivant_clic carton 1` → `capture_phase 2/7` →
`capture_iface` → `capture_suivant_clic carton 2` → `capture_phase 3/7` →
`capture_fenetre` → `capture_blob_ok` → `capture_suivant_clic carton 3` →
`capture_phase 4/7` → `…clic carton 4` → `capture_phase 5/7` → `…clic carton 5`
→ `capture_phase 6/7` → `capture_feu_vert` → `capture_script_termine
(uninstall_ok=True)` → `…clic carton 6` → `capture_phase 7/7` → « Wing
connectée ». Un `capture_suivant_ignore` signale un clic arrivé au rouge
(interface en retard d'un poll de 400 ms) : il n'avance pas.

**Ce que le smoke prouve / ne prouve pas.** Section 49, sous-contrôles (1)-(4),
chacun vu ROUGE par réinjection le 13/11/2026 (clic au rouge accepté ;
élévation sans le clic du carton 1 ; « Suivant » toujours actif dans le JS ;
route acceptant un clic sans capture ; `TimeoutS` ramené à 150 s ; carton 5
revenu à un échantillon unique), puis vert. Ça prouve que le code n'avance
plus sans clic ni au rouge ; ça ne prouve **pas** que les détections réelles
(tasklist, libusb, statut du script) se comportent comme prévu sur Windows :
c'est l'objet de la vérification sur l'Asus (liste dans le rapport du chantier
E et dans `ETAT_PROJET.md`).

### 🔴 Échec constaté sur un Dell XPS 7590 — cause NON établie (09-10/10/2026)

Journal `wing_server.log` d'un testeur externe (Windows 11 Pro, build #252),
lu en entier le 19/10/2026 : **11 tentatives de capture, 0 réussie**, sur
4 lancements de l'app en deux jours. Signature identique à chaque fois :

- l'assistant atteint l'étape 3/7 « Preparing the recording », puis **plus
  rien pendant 5 min 30-35 s** — exactement `timeout_s` (150) + 60 s de marge
  + 120 s d'attente du nettoyage (`wing_firmware_capture.py`, boucle de
  `capturer_firmware` et `_attendre_termine`) ;
- fin : `capture — failed: interfaces=?, pcap=aucun, script_error=—`. Or le
  `finally` du script élevé écrit TOUJOURS `iface_count` (même 0) et `erreur`
  dans son statut « terminé ». Python ne l'a jamais reçu → **le script élevé
  ne s'est pas terminé : il était figé avant son premier `Write-Status`
  d'interfaces**, et vivant (sinon la boucle sortait en 1 s sur « process
  mort »).

**Trois attentes sans limite de temps** sont candidates, impossible de
trancher sans les dossiers `capture_debug_*` de la machine (non obtenus) :
`Get-UsbpcapInterfaces` (`Start-Process -Wait` sur `USBPcapCMD
--extcap-interfaces`, appelé deux fois) et `Restart-RootHubs` (`pnputil
/restart-device`, puis `Disable/Enable-PnpDevice`).

La boucle « wing opérationnelle 12 Mb/s mais muette / `Access denied` » qui
suit chaque échec **n'incrimine pas `Restart-RootHubs`** : elle est celle
documentée plus haut (« Piloter une wing déjà démarrée par grandMA2 onPC ») —
l'assistant fait lancer grandMA2 onPC à l'étape 1 et ne demande sa fermeture
qu'à l'étape 5, jamais atteinte ; onPC garde la wing d'une relance à l'autre,
et un redémarrage Windows « répare » aussi parce qu'il le ferme.

⛔ **Hypothèse réfutée (18/10/2026)** : « `Restart-RootHubs` casse durablement
l'USB sur cette machine, il faut abandonner l'attache à chaud ». Un diff
retirant les deux appels a été écrit puis **annulé le 10/11/2026** sans être
buildé : le journal ne désigne pas cette fonction plutôt qu'une autre, et le
retrait touchait aussi le nettoyage (« À BUS CALME » ci-dessous), avec un
risque de régression pour tout le monde. Le diff est conservé en
`src/archives/diff_2026-10-18_usbpcap_attache_a_chaud.patch` (hors dépôt).

**Ce qui est fait à la place** : « bug connu » dans `README.md` et
`CHANGELOG.md` avec le repli manuel ci-dessous ; et, sur la branche
`correctifs-v1.0.1`, une limite de temps + un `Write-Status` avant chacune des
trois attentes, pour que le prochain échec dise OÙ il bloque. Exécuté sur
l'Asus le 12/11/2026 : voir la section suivante.

### Attentes bornées : exécutées sur l'Asus le 12/11/2026 — et un défaut de l'étape 2

Le commit `92c0ac0` (limite de temps + `Write-Status` avant chaque attente du
script élevé, dernière étape du script dans la ligne d'échec) a tourné sur
l'Asus (build #253) : la ligne d'échec porte bien
`last_script_step=“terminé”`. **Ça prouve que le code s'exécute, pas qu'il
aurait sauvé le Dell** : sur l'Asus le script ne s'est jamais figé.

**Défaut constaté le même jour (tentative 1, échouée)** : l'étape 2
« Débranche ta wing » a avancé **sans aucun débranchement** — grandMA2 onPC
lancé à 03:16:02, étape 2 à 03:16:03, étape 3 dix secondes plus tard, puis
« wing revue sur le bus » alors qu'elle n'était jamais partie. L'enregistrement
a donc commencé après le transfert.

- Dans le code : `_attendre(lambda: not wing_sur_bus(), TIMEOUT_DEBRANCHEMENT)`
  sonde une fois par seconde et **un seul échantillon « absente » suffit**.
  Or la boucle USB (`wing_connexion.py`, commentaire près de
  `autodemarrage_tardif`) sait qu'« une wing coincée en bootloader décroche
  seule du bus ~10 s pendant ses reboots » et exige, elle, une absence
  **durable**.
- **Hypothèse** (cohérente avec la chronologie, **non prouvée** — pas de
  trace USB de cette tentative) : la wing était branchée en bootloader quand
  onPC a démarré ; onPC lui a poussé le firmware aussitôt ; la
  ré-énumération qui suit a été prise pour un débranchement.
- Correctif candidat (branche suivante) : exiger n échantillons consécutifs
  d'absence (2-3 s) avant de valider l'étape 2, et faire **débrancher la
  wing avant** de lancer grandMA2 onPC dans la consigne de l'étape 1.
- Deux messages à corriger en même temps : l'échec dit « vérifie que grandMA2
  onPC tourne » (hors sujet ici) ; en cas de **succès**, le journal écrit
  « sans transfert exploitable — arrêt de la capture » (fenêtre de grâce)
  juste avant « blob valide extrait » (dernière passe d'extraction), puis à
  l'étape 7 « ✗ Wing en bootloader… débranche » suivi la même seconde de
  « ↻ auto-démarrage tardif… reprise ».

**Corrigé sur la branche `correctifs-v1.0.2` (13/11/2026), NON testé sur une
vraie machine Windows** : l'étape 2 exige désormais une absence **durable** —
`ABSENCE_DURABLE_ECHANTILLONS = 6` sondes consécutives « absente » à 1 s
d'intervalle (5 s : le **même seuil** que la boucle USB, `ABSENCE_REELLE_S =
5.0` dans `wing_ui.py`, pour la même question « la wing est-elle vraiment
partie ? » — et bien plus que la ré-énumération de ~1,3 s mesurée dans
`HARDWARE.md`), via `wing_absente_durablement()` (`_attendre()` a gagné un
paramètre générique `consecutifs`, les autres appels sont inchangés ; depuis
le 13/11 la règle vit dans `_SondeAbsenceDurable`, partagée avec les cartons
1 et 5 de l'assistant semi-automatique — voir plus bas). La valeur
est recopiée, pas importée (pas de `wing_ui` au niveau module) : le contrôle 49
refuse qu'elle passe sous `ABSENCE_REELLE_S`. L'attente
est faite **même si la wing paraît déjà absente** au premier coup d'œil, et
remplace l'ancien `sleep(1.0)` de stabilisation. La consigne de l'étape 1 fait
maintenant **débrancher la wing avant** de lancer grandMA2 onPC
(`firmware.phase.1.titre`, `firmware.etape.ma2_absent` — cette dernière
remplacée le 13/11 par les pastilles du carton 1, fr + en). Le contrôle
49 du test de fumée simule `wing_sur_bus()` rendant T, F, T, T puis F×6 et
vérifie que le F isolé n'avance pas, que la série avance, que les
clignements perpétuels expirent et que l'annulation coupe net — vu ROUGE par
réinjection (`consecutifs=1`, puis appel `_attendre()` nu), puis vert. Ce que
ça prouve : le code ne valide plus un échantillon isolé. Ce que ça ne prouve
PAS : que c'était bien la cause sur l'Asus (hypothèse ci-dessus, toujours sans
trace USB) — à confirmer à la prochaine capture réelle. Les deux messages
listés juste au-dessus ne sont pas touchés.

La **2ᵉ tentative a réussi** : 2 interfaces enregistrées, firmware 34 624 o
(sha256 confirmé) mis en cache, USBPcap retiré (`uninstall_ok=True`), wing
reconnectée à 31,3 Hz.

**Les trois messages, corrigés le 13/11/2026 (branche `correctifs-v1.0.2`,
non testé sur Windows — vérifié par le contrôle `test_firmware_capture`,
sous-contrôle « messages de la capture », vu rouge par réinjection de chacun
des anciens textes/ordres puis vert) :**

- **Fenêtre de grâce** (`wing_firmware_capture.py`, boucle de
  `capturer_firmware`) : le bloc vient maintenant **après** la passe
  d'extraction du tour, s'écrit **une seule fois** (drapeau
  `grace_signalee` — avant, la ligne repartait à chaque tour de 1 s jusqu'à
  la confirmation d'arrêt du script élevé : établi par lecture du code, nombre
  réel non mesuré), et la clé `journal.fw.capture_fenetre_ecoulee` dit ce qui
  se passe : « arrêt de l'enregistrement demandé — l'extraction continue
  jusqu'à la fin de l'enregistrement, le verdict vient après ». `stop.flag`
  et délais **inchangés**.
- **Échec « aucun transfert »** : la raison est choisie par
  `_cle_aucun_transfert()` (fonction pure) d'après ce que l'étape 4 a **vu** —
  un échantillon `wing_sur_bus()` pris à l'ouverture de l'étape 4
  (`wing_deja_la`), la wing vue ou non pendant l'enregistrement, et
  `gma2_onpc_lance()` au moment du verdict. Quatre textes fr/en :
  `…_wing_deja_la` (le cas Asus : « débranche la wing AVANT de lancer
  grandMA2 onPC »), `…_wing_jamais_vue`, `…_ma2_ferme`, et le générique
  réécrit (wing pas vraiment débranchée / rebranchée trop tôt **d'abord**,
  onPC **ensuite**). Deux lignes de journal en plus :
  `journal.fw.capture_wing_deja_la` (dès l'ouverture de l'étape 4) et
  `journal.fw.capture_echec_contexte` (au verdict). La logique de l'étape 2
  (`_attendre`, lignes « Débranche ta wing ») n'est **pas** touchée ici.
- **Étape 7, « bootloader, débranche »** : **texte seul**, aucune logique USB
  modifiée. `journal.init.bootloader_fw_pas_demarre` dit désormais que la wing
  « peut encore finir de démarrer toute seule (vu de ~7 s à plus de 25 s —
  surveillance en cours) » et ne fait débrancher que « si rien ne bouge d'ici
  ~30 s » ; `journal.wing.suspendu` ajoute « ou dès que la wing finit de
  démarrer seule ». La surveillance existe bien (branche
  `attend_rebranchement` d'`usb_loop`, section « Auto-démarrage tardif »
  ci-dessus) ; différer réellement la consigne imposerait un horodatage dans
  cette branche — **pas fait**, volontairement (voir le rapport du chantier).

### Repli manuel (Wireshark)

Toujours conservé : installer Wireshark (qui propose USBPcap), capturer
l'interface `USBPcapN` du hub où l'on branche la wing pendant que grandMA2 onPC
pousse le firmware, enregistrer en `.pcapng`, puis **Paramètres → Configurer le
firmware → Importer une capture**.

### Licences

USBPcapDriver = **GPLv2**, USBPcapCMD = **BSD 2-Clause** (deux licences
distinctes, ni l'une ni l'autre GPLv3). Détail dans `THIRD_PARTY.md` et
`src/vendor/usbpcap/README.md`.

---

## Port 8765 saturé : `TIME_WAIT` figés et démarrage rapide (Asus, 12/11/2026)

**Symptôme** : toutes les pastilles sur « … », journal vide, **y compris avec
la v1.0.0 téléchargée de GitHub** ; une instance relancée se fige après
« OSC → » et rien n'écoute sur 8765. Ce n'était pas l'app : c'était le PC.

**Mesuré** (PowerShell, session Claude Code sur l'Asus) :

- **16 058 connexions `TIME_WAIT` sur 127.0.0.1:8765**, soit toute la plage
  de ports dynamiques 49152-65534 ; le compte **ne baissait plus** (stable
  plus de 5 min après l'arrêt de tous les processus) ;
- uptime réel : **73 jours** (dernier démarrage le 31/08), aucun réglage TCP
  surchargé dans le registre ;
- un premier « redémarrage » n'a rien changé : `LastBootUpTime` toujours au
  31/08. L'auteur avait fait **Arrêter** : avec le **démarrage rapide** (Fast
  Startup, activé par défaut), Windows met le noyau en veille prolongée et
  **restaure l'état TCP** au rallumage. D'où « éteint plusieurs fois » et
  « 73 jours sans redémarrage » vrais en même temps ;
- après un vrai **Redémarrer** (boot 12/11 02:04:56) : port vide ; avec la
  v1.0.0 seule, `TIME_WAIT` 0 → 609 → 1 177 → 1 649 → 2 104 puis **plateau
  ~2 000** de t+180 s à t+820 s (le recyclage fonctionne) ; toutes les
  pastilles vertes.

**Pourquoi autant de connexions** : le serveur est un `ThreadingHTTPServer`
sans `protocol_version` (`wing_ui.py:1495`) ⇒ **HTTP/1.0, une connexion TCP
par requête**, et l'interface interroge `/api/status` toutes les 400 ms
(`ui/init.js:102`) — plus `/api/dmx` toutes les 300 ms dans l'onglet
Paramètres seulement. Le plateau mesuré (~2 000) suggère pourtant ~17
connexions/s si le délai `TIME_WAIT` est bien de 120 s (valeur **non
vérifiée** sur cette machine), contre 2,5-6/s attendues ; la session de
mesure interrogeait elle-même l'API. **Écart non expliqué, non bloquant.**
Candidat pour une branche future : `protocol_version = "HTTP/1.1"` (keep-alive
— impose un `Content-Length` exact sur TOUTES les réponses, à auditer avant).

**Diagnostic en 2 commandes** (PowerShell, sans élévation) :

```powershell
(Get-CimInstance Win32_OperatingSystem).LastBootUpTime        # date du VRAI dernier démarrage
(netstat -ano | findstr ":8765" | findstr "TIME_WAIT" | Measure-Object).Count
```

Date de boot vieille de semaines + compte proche de 16 000 ⇒ ports épuisés.

**Remède** : un **vrai redémarrage** — Démarrer → Marche/Arrêt → **Redémarrer**,
ou `shutdown /r /t 0`. « Arrêter » ne suffit **pas** tant que le démarrage
rapide est actif. Sur une machine de régie, le désactiver (Panneau de
configuration → Options d'alimentation → « Choisir l'action des boutons
d'alimentation » → décocher « Activer le démarrage rapide » ; non testé ici,
recommandation).

⛔ Pour qui diagnostique à distance : **ne jamais croire « j'ai redémarré »
sans la date de boot**. Une session Claude Code qui survit au « redémarrage »
est à elle seule la preuve qu'il n'a pas eu lieu.

**Où est le dépôt sur l'Asus** : `<dossier du dépôt cloné sur le PC de test Windows>`
(sous-dossier `Wing-Bridge\`), remote **`origin`** = dépôt public GitHub (sur
le Mac le même remote s'appelle `public`).

## Bug Windows trouvé par le smoke test : `os.replace()` n'est pas `rename(2)`

🐛 **Trouvé le 26/09/2026**, contrôle 77 (`test_part_unique`, sauvegardes
concurrentes d'un même profil) : 3 fils × 150 sauvegardes du MÊME profil
(motif temp-file unique par fil + `os.replace()` vers la destination commune,
voulu pour supporter bouton + sauvegarde auto + plusieurs onglets en même
temps) → `PermissionError: [WinError 5] Accès refusé` sur ~78/450 tentatives,
jamais vu sur macOS.

**Cause** : `rename(2)` POSIX garantit l'atomicité même sous deux renommages
concurrents vers la MÊME destination — aucune erreur, le dernier gagne.
`os.replace()` sous Windows (`MoveFileEx`) n'offre pas cette garantie : deux
remplacements concurrents de la même destination peuvent se faire concurrence
et lever un accès refusé intermittent. Le nom du fichier temporaire était déjà
unique par fil (ça, ce n'était pas la faille) — c'est le remplacement FINAL,
vers la destination partagée, qui se marchait dessus.

**Correctif** : un verrou (`threading.Lock`) qui sérialise uniquement l'appel
`os.replace()` — l'écriture du temporaire reste hors verrou, en parallèle.
Ajouté dans les deux endroits qui partagent exactement ce motif
(temp-file-unique-par-fil + destination commune) :
- `wing_mapper.save_profile()` → `_SAVE_PROFILE_LOCK`
- `wing_reglages.save_settings()` → `_SAVE_SETTINGS_LOCK`

Les autres écritures atomiques du projet (`wing_profils.py`,
`wing_etat_materiel.py`, `wing_firmware.py`, `wing_jeton.py`,
`wing_raccourcis.py`) utilisent un nom de temporaire FIXE (pas pid+fil) : elles
n'ont qu'un seul écrivain possible, donc pas concernées par cette course.

**Preuve** : smoke test §77 rouge avant correctif (mesuré sur cette machine),
82/82 vert après.

---

## Pièges de build PowerShell

Tous vécus, tous corrigés. À connaître avant de toucher aux `.ps1`.

| Piège | Remède |
|---|---|
| **`Set-Content -Encoding UTF8` pose TOUJOURS un BOM** (PowerShell 5.1) ; Python décode en `utf-8` strict → `JSONDecodeError: Unexpected UTF-8 BOM` / `ast.parse` échoue sur `U+FEFF`. **Piège récurrent** — vu au moins deux fois (`wing_version.py`, puis le statut de capture) | `[System.IO.File]::WriteAllText($path, $txt, [System.Text.UTF8Encoding]::new($false))` partout où le fichier est relu par Python |
| **Toute ligne sur stderr = erreur TERMINANTE** avec `$ErrorActionPreference = 'Stop'` (PS 5.1 ; pas pwsh 7) : les logs INFO de PyInstaller avortent le build avant le contrôle de `$LASTEXITCODE` | helper `Invoke-Native` : exécute smoke + PyInstaller avec la préférence relâchée, verdict = `$LASTEXITCODE` |
| **Crash au 1ᵉʳ `print()` sur console cp1252** : `UnicodeEncodeError` sur « → » et les nombreux caractères non-ASCII des messages. Masqué depuis les sources par `PYTHONIOENCODING=utf-8`, découvert au lancement du build figé | `main()` (`wing_ui.py`) bascule `stdout`/`stderr` en `reconfigure(errors="replace")` avant tout affichage |
| **`USBPcapCMD.exe` : sortie vide** sous `& ... > fichier` ou par variable | `Start-Process -RedirectStandardOutput` uniquement (voir « Capture du firmware ») |
| **L'assistant clavier figé verrouille ses DLL** (`libcrypto-3.dll`) : un rebuild échoue au nettoyage de `dist-windows\` tant qu'il tourne | le tuer (avec le serveur) avant de rebuilder |
| **Shell ÉLEVÉ ≠ comportement réel** : lancer le moteur depuis un shell déjà administrateur fait que `ShellExecuteExW(verb=runas)` élève **silencieusement**, sans invite UAC | toujours tester depuis une session utilisateur **normale** (double-clic dans l'Explorateur) |
| **Plusieurs serveurs Wing partagent le port 8765** (`SO_REUSEADDR`) : `curl` tombe sur un ancien serveur de façon non déterministe | tuer tous les serveurs et vérifier l'unique détenteur de 8765 (`netstat -ano | findstr :8765`) avant de conclure d'un `/api/status` |
| **Un `.ps1` accentué SANS BOM casse le tokenizer PowerShell 5.1** (piège inverse du premier : ici c'est le script LUI-MÊME, pas un fichier qu'il écrit) — lu en cp1252 (FR), un tiret cadratin ou des points de suspension UTF-8 se changent en octets qui terminent une chaîne en plein milieu, ex. `Le terme «voir» n'est pas reconnu…` (vu en écrivant `build_zip_windows.ps1`) | enregistrer le `.ps1` en **UTF-8 AVEC BOM** (`[System.IO.File]::WriteAllText($path, $txt, [System.Text.UTF8Encoding]::new($true))`) — tous les `.ps1` du projet (`build_windows.ps1` compris) le sont déjà |

---

## Pare-feu Windows : l'invite « accéder au réseau » (constat du 06/12/2026)

**Constat** (Asus de test, build #271) : au premier lancement d'une copie extraite
de l'app, Windows Defender Firewall demande « Autoriser Wing Bridge à accéder au
réseau (public) ? ». Cause **établie par lecture de code, pas par capture** :
`dmx_listener` (`wing_connexion.py`) ouvre `bind(("", 6454))` (Art-Net) et
`bind(("", 5568))` (sACN), c'est-à-dire sur **toutes** les interfaces. Le serveur
HTTP de l'interface, lui, n'écoute que sur `127.0.0.1` (aucune invite), et l'OSC
entrant n'est ouvert que si un port est réglé.

**Ce que Windows retient** : une règle *par chemin d'exécutable* (TCP + UDP,
profil Public ou Privé). Un nouveau dossier = une nouvelle invite. Répondre
« Annuler » crée une règle **Block** durable. Les règles **restent après la
désinstallation** (les retirer demande les droits admin, ex.
`Remove-NetFirewallRule`) ; sur l'Asus : 2 règles Allow pour l'exe d'essai, 1 Block
pour `dist-windows\wing_server`, 2 Allow plus anciennes.

**Ce qu'on a décidé** (l'auteur, 06/12/2026) : ne pas subir l'invite, la **placer**.
Sous Windows distribué, `wing_reseau.autorise()` garde l'écoute fermée tant que
l'utilisateur n'a pas cliqué « Continuer » sur le carton « Accès au réseau » de la
Mise en route (juste après Firmware ; texte : sACN et Art-Net ; la recherche de mises à jour n'en dépend pas et
s'arrête dans Paramètres → Mises à jour) ou sur la ligne de Paramètres → DMX.
L'invite de Windows vient donc juste après l'explication. Détails et migration :
`docs/ARCHITECTURE.md`, ligne `wing_reseau.py`.

⚠️ **Pièges** : (1) « DMX local uniquement » filtre sur l'adresse SOURCE
(127.0.0.0/8) — un MA3 qui émet depuis une adresse dédiée (192.168.x.x…) est
REFUSÉ dans ce mode ; il n'a de sens que si MA3 émet sur 127.0.0.1. (2) Un `bind`
sur 127.0.0.1 casserait le sACN (multicast) : à ne pas « simplifier » ainsi.
(3) L'app ne peut pas lire la réponse donnée à Windows. (4) **Mesuré le 06/12/2026**
(Windows 11, grandMA3 2.5.1 et l'app sur le même PC, sACN multicast via
`127.0.0.1`) : une règle **Block** entrante sur l'exe ne coupe PAS le DMX, y compris
avec l'écoute rouverte sous la règle. Un « Annuler » ne casse donc pas ce cas.
**Non testé** : un DMX venant d'un AUTRE ordinateur, qui traverse, lui, le pare-feu.

## Désinstallation — deux dossiers de données

Sous Windows, l'assistant clavier écrit `wing_keyboard.log` dans
`%LOCALAPPDATA%\Wing Bridge`, **hors** de `%APPDATA%\Wing Bridge` où le moteur
écrit ses profils et son journal. `_desinstall_dir_local()` renvoie ce second
dossier (et `None` sur macOS) ; `_desinstall_plan` le balaie comme une seconde
racine, `_menage` le retire s'il ne reste rien d'utile. Le journal clavier suit
donc la case « journal » comme les autres `*.log`.

`_menage` coupe l'écriture disque du journal (`wing_reglages._arret_en_cours`)
**avant** le `rmtree` et le réessaie quelques fois — sinon un fil de fond
recrée `LOG_FILE.parent` par `mkdir` juste après et laisse une coquille vide.

**Résidu manuel** (`_desinstall_residu`) : retrait du pilote WinUSB via le
Gestionnaire de périphériques + corbeille de `dist-windows\`, plus le retrait du
plugin du pool grandMA3.

## Retours du 03/12/2026 : carte Firmware, assistant de capture, journal

### Carte « Firmware de la wing » (groupe 1)

- **Bouton « Capturer »** : `fwAffichageCapture(cap, configure)` renvoie en plus
  `principal` (vrai seulement si la capture est possible ET que le firmware est
  absent). `majFirmware()` pose `_fwConfigure`, `majCapture()` le lit et bascule
  la classe `primary` de `#fwCaptureBtn`. Firmware en place : le bouton reste
  visible mais secondaire, « Mise en route » est le seul bouton principal.
  Firmware absent : inchangé (« Capturer » principal sous Windows x64).
  Contrôle : (5c) de `smoke_firmware.py`, exécuté dans node sur 4 cas
  (firmware présent/absent, capture active, `s.capture` nul).
- **Paragraphe d'en-tête** (`ui.param.fw.txt`) ramené à deux phrases ; le détail
  (pourquoi, capture directe Windows x64, import sur Mac, cache) est dans la
  rubrique d'aide `firmware` (`aide.firmware.titre/.court/.html`, classée sous
  `ui.nav.parametres` dans `ui/aides.js`) derrière un « ? ». Le texte d'état
  « ✓ Firmware en place (…) » (`#firmwareEtat`) reste visible à côté.

### Assistant « Mise en route » : texte d'aide du dernier carton (groupe 2)

Sous les boutons, `#mrAideSuivant` (« Suivant s'active quand l'étape est en
place. ») est masqué sur le DERNIER carton, où le bouton s'appelle
« Terminer ». `assistantMiseEnRouteRendre()` le pilote avec la fonction pure
`mrAideSuivantVisible(i, total)` (visible sauf sur le dernier). Contrôle (6h),
dans `_controle_mise_en_route` de `smoke_firmware.py`, exécuté dans node.

### Assistant de capture : icône d'attente (groupe 3)

`fwSpinnerCarton(i, cap)` (pure, `ui/parametres.js`) est vraie pour le carton
EN COURS quand la capture est active (`cap.actif`) et qu'aucun clic n'est
attendu (`!cap.attente_utilisateur`), c'est-à-dire pendant une partie
automatique : installation ou retrait d'USBPcap, attente. `_fwCaptureCartons()`
pose alors un `<span class="fwSpinner">` devant le texte d'état du carton ; il
est reconstruit à chaque poll, donc il disparaît tout seul au vert (attente du
clic), au rouge (`actif` faux) et à la fin. Le CSS (`.fwSpinner`, `wing_ui.html`)
n'utilise que les variables du thème et coupe l'animation sous
`prefers-reduced-motion: reduce`. Contrôle : (4) de `smoke_firmware.py`
(décision exécutée dans node + audit de source du CSS).

**Constat sur la numérotation** : la demande parlait du « carton 3 » pour
l'autorisation Windows et l'installation d'USBPcap ; dans l'assistant ce titre
est le carton **2** (le 3 est « Branche ta wing »). La roue suit la phase, pas un
numéro : elle s'applique aux cartons 2 et 6 quand ils travaillent seuls.

**Note sur l'invite de grandMA2 onPC (non ajoutée)** : on a envisagé une note
« tu peux refuser la confirmation de grandMA2 onPC si elle apparaît ». Ni
`docs/WINDOWS.md`, ni `docs/HARDWARE.md`, ni le code, ni les textes du
catalogue n'établissent que grandMA2 onPC affiche une confirmation pendant la
capture, encore moins qu'on puisse la refuser sans conséquence. Rien n'a donc
été ajouté. À reprendre quand un constat sur machine Windows l'établira.

#### 03/12/2026 : capture réelle sur l'Asus, build adbf106 : RÉUSSIE

Première vraie capture du firmware avec l'assistant 7 cartons, sur un Asus
Windows. **Côté serveur, elle a réussi** : durée d'environ 5 minutes (de 14:16:43
à 14:21:22 d'après le journal), les 7 cartons passés, firmware capturé et
enregistré (empreinte `86a19dfc…4454` et taille identiques à la référence),
USBPcap retiré (plus aucun pilote ni dossier), wing reconnectée. `/api/status`
final : `capture.actif=False, ok=True, phase=7, phase_total=7,
phase_titre="Wing connectée", attente_utilisateur=False, suivant_possible=False`.
Le relevé du serveur toutes les 3 s n'a enregistré aucun retour à la phase 1.
Le script élevé a rapporté `uninstall_ok=False`, mais `USBPcapCMD.exe` était
absent : le code ignore cet avertissement et USBPcap était bien parti. La wing a
repassé par le bootloader puis démarré seule au carton 7 (« Late auto-start »),
comme à chaque connexion sur cette machine.

Trois défauts **d'affichage** ont été constatés dans l'interface :

1. **Carton vert, libellé « en cours ».** Un carton dont la détection est verte
   et qui attend seulement le clic « Suivant » disait encore « en cours ».
   Corrigé : `fwEtatCartonAffiche` (pure) donne « fait ✓ » (libellé, bordure et
   couleur vertes) dès que `actif`, `attente_utilisateur` et `suivant_possible`
   sont vrais ; « en cours » seulement tant que la détection n'est pas verte ou
   que l'app travaille seule. Le carton suivant ne passe « en cours » qu'après le
   clic (le serveur change alors `phase`). `fwEtatCarton` reste inchangée pour
   le placement des pastilles et des boutons.
2. **Consigne périmée sur un carton vert.** `cap.etape` garde les interdictions
   du moment (carton 3 « LAISSE-LA BRANCHÉE, ne touche à rien », carton 5 « NE
   REBRANCHE PAS encore », carton 2 « ne branche rien pendant ce temps »).
   Corrigé : sur un carton vert qui attend le clic (`fwConsigneNeutre`), le
   carton affiche la clé `ui.param.fw.carton.consigne_prete` (« ✓ Étape faite —
   clique « Suivant » pour continuer. », fr + en) ; la consigne détaillée du
   serveur n'est montrée que tant que le carton n'est pas vert. Le serveur
   (`wing_firmware_capture.py`) n'est pas modifié. **Non établi** : laquelle de
   ces consignes l'auteur a lue comme « NE DÉBRANCHE PAS ». La bannière fixe en haut
   de la fenêtre (`ui.param.fw.progress.avertissement`, « Ne branche / débranche
   la wing QUE quand le carton en cours te le demande ») reste toujours visible ;
   elle est volontairement conservée, elle n'interdit que hors demande.
3. **Retour apparent au « carton 1 » à la fin.** Cause **établie par l'auteur** et
   confirmée par la lecture du code : à la fin d'une capture réussie,
   `majCapture` appelait `assistantMiseEnRouteOuvrir()` sans argument, donc
   l'assistant « Mise en route » (8 cartons) s'ouvrait sur son carton 1
   (Firmware, vert « déjà en place »). Ce n'était pas un retour de la capture
   mais une autre étape, mal présentée. L'ouverture est voulue et conservée ;
   corrigé : ouverte juste après une capture réussie, la fenêtre affiche un
   bandeau de transition (`ui.mr.bandeau_apres_capture`, « ✓ Firmware capturé et
   en place. Maintenant, on paramètre la wing dans grandMA3 : OSC, plugin,
   raccourcis. ») et démarre au premier carton non vert (`mrIndexDepart`, pure ;
   le dernier si tout est vert). Ouverte par le bouton « Mise en route », elle
   démarre toujours au carton 1. Le bandeau disparaît à la fermeture.
   Défaut annexe corrigé : `fwEtatCarton` renvoyait « en cours » pour le carton 7
   une fois la capture terminée avec succès (`actif` faux, `ok` vrai, `phase` 7) ;
   elle renvoie désormais « fait » pour tous les cartons.
   **Non vérifié** : si `s.firmware.configure` est déjà vrai dans le même tick
   que la fin de capture. Sinon le carton Firmware serait encore rouge et la
   fenêtre s'ouvrirait dessus (cas sans gravité : il passe au vert au tick suivant).

Contrôles : (4) (cas carton vert, carton non vert, capture réussie, échec) et
(6i) (carton de départ, bandeau, clés) de `smoke_firmware.py`, chacun vu rouge
par réinjection puis vert.

### Journal : « firmware non configuré » (groupe 4)

`journal.init.fw_non_configure` (émise par `wing_init.full_init` quand
`wing_firmware.resoudre_firmware()` ne trouve rien) renvoie désormais vers
« Paramètres → Mise en route », le chemin principal ; la capture depuis
grandMA2 onPC (Windows) et l'import d'une capture .pcapng ou d'un .bin n'y
figurent que comme repli. Le libellé cité est celui du bouton réel
(`ui.mr.ouvrir`). Aucun placeholder ; seul usage : `wing_init.py`. Contrôle :
(5e) de `smoke_firmware.py` (cite « Mise en route », import après, plus
l'ancien libellé « Configurer le firmware »).

**Restes du même vocabulaire, volontairement non touchés** (hors de la demande) :
`journal.init.bootloader_fw_absent` (fr + en) renvoie encore vers « Configurer
le firmware », comme le bouton du bandeau `ui.bridge.fw_banniere.bouton`, des
commentaires de `wing_firmware.py` / `wing_init.py` et `docs/HARDWARE.md`
(l. 274, 316).
