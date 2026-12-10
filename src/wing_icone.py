#!/usr/bin/env python3
"""
wing_icone.py — Wing Bridge
============================
Icône « l'app tourne » : icône du Dock avec son point (macOS) ou bouton dans la
barre des tâches avec son trait (Windows). Ouvrir la page et quitter proprement en partent.

🔑 POURQUOI (décision de l'auteur, v1.1.1) : fermer l'onglet ne coupe plus l'app
(seul « ⏻ Quitter » l'éteint). Il faut donc un endroit où VOIR que l'app tourne
encore, et d'où la rouvrir ou l'arrêter sans retrouver l'onglet.

Deux contraintes de plateforme, d'où deux formes :
  • macOS   — une icône du Dock doit vivre sur le FIL PRINCIPAL (boucle
              NSApplication). `preparer()` renvoie donc une fonction `boucle()`
              que `main()` exécute sur le fil principal, le serveur HTTP passant
              sur un autre fil. (`launcher` rend la main
              aussitôt : c'est le MOTEUR lui-même qui porte l'icône et son point.)
  • Windows — une petite fenêtre toujours réduite, dans un fil à elle (boucle de
              messages, ctypes, aucune dépendance en plus) : Windows lui donne un
              bouton dans la barre des tâches, avec son trait, qui disparaît à
              l'arrêt. Pas d'icône de zone de notification (décision de l'auteur :
              une vraie icône en bas, rien quand c'est éteint).

🔒 FAIL-SAFE : toute erreur ici ne doit JAMAIS empêcher l'app de démarrer. Sans
icône possible (pas de session graphique, repli administrateur, bibliothèque
absente…), `preparer()` renvoie None et `main()` sert comme avant. Variable
d'environnement `WING_SANS_ICONE=1` : désactive l'icône (secours / diagnostic).
"""

import os
import subprocess
import sys
import threading
import time

_T0 = time.monotonic()      # heure de chargement du module ≈ démarrage de l'app


def _lire(cle, defaut):
    """Libellé traduit ; le texte par défaut sert si le catalogue est illisible."""
    try:
        import wing_i18n
        v = wing_i18n.L(cle)
        return v if v and v != cle else defaut
    except Exception:
        return defaut


def disponible() -> bool:
    """Une icône peut-elle être proposée ici ? (ne crée rien)"""
    if os.environ.get("WING_SANS_ICONE") == "1":
        return False
    if sys.platform == "darwin":
        # Lancé en root (repli admin) : pas de session graphique de l'utilisateur.
        try:
            return os.geteuid() != 0
        except Exception:
            return False
    return sys.platform.startswith("win")


def preparer(ouvrir, quitter, log=None):
    """Prépare l'icône. Renvoie :
      • sur macOS : une fonction `boucle()` à exécuter sur le fil PRINCIPAL
        (elle ne rend la main qu'à l'arrêt du process) ;
      • sur Windows : lance son fil et renvoie None (rien à faire sur le principal) ;
      • None (et `False` dans `etat_icone["active"]`) si l'icône est impossible.
    `ouvrir()` et `quitter()` sont appelées SANS bloquer l'icône (autre fil).
    """
    if not disponible():
        return None
    try:
        if sys.platform == "darwin":
            return _preparer_macos(ouvrir, quitter, log)
        _preparer_windows(ouvrir, quitter, log)
    except Exception as e:                       # jamais bloquant
        if log:
            log("journal.icone.ko", err=e)
    return None


def doit_servir_sur_fil_secondaire(boucle) -> bool:
    """Vrai si `main()` doit déplacer le serveur HTTP hors du fil principal."""
    return boucle is not None


# ── macOS : icône du Dock (point blanc sous l'icône = l'app tourne) ───────────

def _icone_app_macos():
    """Chemin de l'icône de l'app : celle du bundle (build figé), sinon celle des sources."""
    from pathlib import Path
    for c in (Path(sys.executable).resolve().parents[1] / "icon.icns",
              Path(__file__).resolve().parent / "wing_icon.icns"):
        try:
            if c.is_file():
                return str(c)
        except Exception:
            pass
    return None


def _preparer_macos(ouvrir, quitter, log):
    import objc
    from AppKit import (NSApplication, NSApplicationActivationPolicyRegular,
                        NSImage, NSMenu, NSMenuItem)
    from Foundation import NSObject

    _derniere = [0.0]          # dernier « ouvrir » demandé par l'icône (anti-doublon)

    class _Delegue(NSObject):
        # Clic sur l'icône du Dock (app déjà lancée) → rouvre / ramène la page.
        def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, _vis):
            _derniere[0] = time.monotonic()
            threading.Thread(target=ouvrir, daemon=True).start()
            return True

        # Cmd+Tab (ou toute activation de l'app) : l'app n'a AUCUNE fenêtre à
        # montrer, donc rien ne se passait. On ramène la page. Gardes : pas dans les
        # premières secondes (macOS active l'app à son propre lancement, le
        # démarrage ouvre déjà le navigateur) et pas deux fois de suite (un clic sur
        # le Dock déclenche aussi « rouvrir » juste avant).
        def applicationDidBecomeActive_(self, _notif):
            maintenant = time.monotonic()
            if maintenant - _T0 < 6.0 or maintenant - _derniere[0] < 2.0:
                return
            _derniere[0] = maintenant
            threading.Thread(target=ouvrir, daemon=True).start()

        # « Quitter » du menu du Dock (ou ⌘Q) : le chemin d'arrêt PROPRE, jamais un
        # terminate brut (la wing doit être rendue, l'assistant clavier arrêté).
        def applicationShouldTerminate_(self, _app):
            threading.Thread(target=quitter, daemon=True).start()
            return 0                           # NSTerminateCancel : on s'arrête nous-mêmes

        def applicationDockMenu_(self, _app):
            menu = NSMenu.alloc().init()
            m = menu.addItemWithTitle_action_keyEquivalent_(
                _lire("ui.icone.ouvrir", "Ouvrir Wing Bridge"), "ouvrir:", "")
            m.setTarget_(self)
            return menu

        def ouvrir_(self, _sender):
            threading.Thread(target=ouvrir, daemon=True).start()

    def boucle():
        app = NSApplication.sharedApplication()
        # « Regular » = icône dans le Dock, avec son point tant que le process vit.
        app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
        chemin = _icone_app_macos()
        if chemin:
            img = NSImage.alloc().initWithContentsOfFile_(chemin)
            if img is not None:
                app.setApplicationIconImage_(img)
        delegue = _Delegue.alloc().init()
        app.setDelegate_(delegue)
        # 🐛 MESURÉ (wing branchée, même build, mode bridge) : avec l'icône du Dock la
        # boucle USB tombait à ~7,7 Hz au lieu de ~31 Hz — macOS met une app du Dock
        # SANS fenêtre visible en « App Nap » et retarde ses minuteries. On le
        # désactive pour toute la vie du process (sans empêcher la veille du Mac).
        # Référence gardée : l'activité s'arrête si l'objet est libéré.
        try:
            from Foundation import NSProcessInfo
            # ⚠️ 0x00FFFFFF contient le bit 1<<20 (NSActivityIdleSystemSleepDisabled) :
            # l'app empêchait alors le Mac de s'endormir (assertion PreventUserIdleSystemSleep,
            # vue dans `pmset -g assertions`). On le masque : App Nap reste désactivé, mais la
            # veille du système reste permise.
            options = (0x00FFFFFF & ~(1 << 20)) | (0xFF << 32)   # UserInitiatedAllowingIdleSystemSleep | LatencyCritical
            boucle._activite = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
                options, "Wing Bridge: real-time USB link to the wing")
        except Exception as e:
            if log:
                log("journal.icone.ko", err=e)
        if log:
            log("journal.icone.ok")
        # Référence gardée vivante : NSApplication ne retient pas son délégué.
        boucle._refs = (app, delegue)
        app.run()

    return boucle


# ── Windows : bouton dans la barre des tâches (trait sous l'icône = l'app tourne) ─

def _preparer_windows(ouvrir, quitter, log):
    def _garde():
        # Le fil tourne HORS du try de preparer() : sans ce garde, une erreur de
        # création de la fenêtre ne serait jamais journalisée (excepthook seulement).
        try:
            _fil_windows(ouvrir, quitter, log)
        except Exception as e:
            if log:
                log("journal.icone.ko", err=e)
    threading.Thread(target=_garde, daemon=True, name="icone_barre_taches").start()


def _fil_windows(ouvrir, quitter, log):   # pragma: no cover — Windows seulement
    """Une petite fenêtre, TOUJOURS réduite : Windows lui donne un bouton dans la
    barre des tâches (icône de l'app + trait tant qu'elle existe), qui disparaît à
    l'arrêt du process. Aucune icône cachée sous la flèche « ^ » (volontaire).
      • clic sur le bouton (« restaurer ») → ouvre/actualise la page, la fenêtre
        reste réduite ;
      • « Fermer la fenêtre » (clic droit sur le bouton) → arrêt PROPRE
        (`quitter`), jamais une fermeture brute.
    """
    import ctypes
    from ctypes import wintypes

    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    s32 = ctypes.WinDLL("shell32", use_last_error=True)

    WM_CLOSE, WM_DESTROY, WM_SYSCOMMAND, WM_SETICON = 0x0010, 0x0002, 0x0112, 0x0080
    SC_RESTORE, SC_MAXIMIZE = 0xF120, 0xF030
    WS_CAPTION, WS_SYSMENU, WS_MINIMIZEBOX = 0x00C00000, 0x00080000, 0x00020000
    WS_EX_APPWINDOW = 0x00040000
    SW_SHOWMINNOACTIVE = 7
    LRESULT = ctypes.c_ssize_t

    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT,
                                 wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR)]

    u32.DefWindowProcW.restype = LRESULT
    u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM]
    u32.CreateWindowExW.restype = wintypes.HWND
    u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                    wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                    wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                 wintypes.LPARAM]
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    s32.ExtractIconW.restype = wintypes.HICON
    s32.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]
    u32.LoadIconW.restype = wintypes.HICON
    u32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    k32.GetModuleHandleW.restype = wintypes.HINSTANCE

    titre = _lire("ui.icone.titre", "Wing Bridge")

    def _ouvrir():
        threading.Thread(target=ouvrir, daemon=True).start()

    def _proc(hwnd, msg, wparam, lparam):
        try:
            if msg == WM_SYSCOMMAND and (wparam & 0xFFF0) in (SC_RESTORE, SC_MAXIMIZE):
                _ouvrir()                      # le clic sur le bouton ouvre la page…
                return 0                       # …et la fenêtre RESTE réduite
            if msg == WM_CLOSE:
                threading.Thread(target=quitter, daemon=True).start()
                return 0                       # c'est l'arrêt propre qui met fin au process
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(_proc)                      # gardé vivant : sinon plantage au 1er message

    # Identité d'application explicite : le bouton porte SON icône et se range seul,
    # au lieu de se fondre dans le groupe générique de l'exécutable.
    try:
        s32.SetCurrentProcessExplicitAppUserModelID("LaCorneilleDeBerni.WingBridge")
    except Exception:
        pass

    hinst = k32.GetModuleHandleW(None)
    hicon = None
    try:
        hicon = s32.ExtractIconW(hinst, sys.executable, 0)   # icône de l'exécutable
    except Exception:
        hicon = None
    if not hicon or hicon == 1:
        hicon = u32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION

    classe = WNDCLASSW()
    classe.lpfnWndProc = proc
    classe.hInstance = hinst
    classe.hIcon = hicon
    classe.lpszClassName = "WingBridgeBouton"
    if not u32.RegisterClassW(ctypes.byref(classe)):
        raise OSError(ctypes.get_last_error(), "RegisterClassW")
    hwnd = u32.CreateWindowExW(WS_EX_APPWINDOW, "WingBridgeBouton", titre,
                               WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                               0, 0, 320, 120, None, None, hinst, None)
    if not hwnd:
        raise OSError(ctypes.get_last_error(), "CreateWindowExW")
    for taille in (0, 1):                      # ICON_SMALL, ICON_BIG
        u32.SendMessageW(hwnd, WM_SETICON, taille, hicon)
    u32.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)   # réduite, sans prendre le focus
    if log:
        log("journal.icone.ok")

    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))


def activer_fenetre_page(fragment_titre="Wing \u2192 grandMA3") -> bool:
    """Windows : ramène au premier plan la fenêtre du navigateur dont le titre
    contient `fragment_titre` (le titre de la page de l'app). Renvoie True si elle
    a été trouvée et activée — l'appelant n'ouvre alors PAS un nouvel onglet.
    False si introuvable (onglet en arrière-plan, autre plateforme, erreur) : il
    ouvre alors la page normalement. Ne lève jamais.
    """
    if not sys.platform.startswith("win"):
        return False
    try:   # pragma: no cover — Windows seulement
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.WinDLL("user32", use_last_error=True)
        trouvee = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _l):
            if u32.IsWindowVisible(hwnd):
                n = u32.GetWindowTextLengthW(hwnd)
                if n:
                    tampon = ctypes.create_unicode_buffer(n + 1)
                    u32.GetWindowTextW(hwnd, tampon, n + 1)
                    if fragment_titre in tampon.value:
                        trouvee.append(hwnd)
                        return False
            return True

        u32.EnumWindows(proto(_cb), 0)
        if not trouvee:
            return False
        hwnd = trouvee[0]
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)            # SW_RESTORE
        return bool(u32.SetForegroundWindow(hwnd))
    except Exception:
        return False


# ─── Onglet caché (Windows) ──────────────────────────────────────────────────
# Le titre d'une fenêtre de navigateur est celui de l'onglet AFFICHÉ : si la page de
# l'app est dans un onglet d'arrière-plan, `activer_fenetre_page()` ne la voit pas.
# UI Automation, elle, expose chaque onglet (TabItem). Vérifié à la main sur Opera
# (Asus, 10/12/2026) : l'onglet est trouvé même caché, `SelectionItemPattern.Select()`
# le sélectionne, puis la fenêtre est ramenée devant. `Select()`, JAMAIS `Invoke`
# (la spécification Microsoft du TabItem ne prévoit que la sélection).
# ⚠️ Passé par `-EncodedCommand` (UTF-16LE en base64), jamais par un fichier .ps1 :
# PowerShell 5.1 lit un script UTF-8 SANS BOM en ANSI, et la flèche « → » du titre
# casse l'analyse. ⚠️ La requête UIA active l'accessibilité de Chromium : on ne
# l'appelle QUE sur le clic du bouton (jamais au démarrage ni en boucle).
_JETON_UIA = "WING_UIA_OK"

_SCRIPT_UIA = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -Namespace WB -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h); [DllImport("user32.dll")] public static extern bool IsIconic(System.IntPtr h); [DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int n);'
$ae = [System.Windows.Automation.AutomationElement]
$pc = [System.Windows.Automation.PropertyCondition]
$classes = New-Object 'System.Collections.Generic.List[System.Windows.Automation.Condition]'
foreach ($c in 'Chrome_WidgetWin_1', 'MozillaWindowClass') {
    $classes.Add((New-Object $pc($ae::ClassNameProperty, $c)))
}
$cond = New-Object System.Windows.Automation.OrCondition($classes.ToArray())
$tab = New-Object $pc($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem)
$fenetres = $ae::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children, $cond)
foreach ($f in $fenetres) {
    $onglets = $f.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tab)
    foreach ($o in $onglets) {
        if ($o.Current.Name.StartsWith('__TITRE__')) {
            $h = [System.IntPtr]$f.Current.NativeWindowHandle
            # Restaurer AVANT de sélectionner : sélectionné pendant que la fenêtre est
            # réduite, l'onglet n'est pas redessiné à la restauration (page NOIRE, Opera,
            # Asus 10/12/2026). Pause : laisser la fenêtre se redessiner.
            if ([WB.U]::IsIconic($h)) { [void][WB.U]::ShowWindow($h, 9); Start-Sleep -Milliseconds 300 }
            $sel = $o.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
            $sel.Select()
            Start-Sleep -Milliseconds 300
            if ([WB.U]::SetForegroundWindow($h)) { Write-Output '__JETON__' }
            exit 0
        }
    }
}
"""


def _commande_uia(fragment_titre):
    """(argv, script) de la commande PowerShell qui sélectionne l'onglet. Pur : testable
    sur toutes les plateformes."""
    import base64
    titre = str(fragment_titre).replace("'", "''")
    script = _SCRIPT_UIA.replace("__TITRE__", titre).replace("__JETON__", _JETON_UIA)
    b64 = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-EncodedCommand", b64]
    return argv, script


def activer_onglet_page(fragment_titre="Wing \u2192 grandMA3", log=None) -> bool:
    """Windows : sélectionne, par UI Automation, l'onglet de la page de l'app même
    s'il est caché derrière d'autres onglets, puis ramène sa fenêtre devant
    (restaurée si réduite). True si c'est fait ; False sinon (autre plateforme,
    onglet introuvable, délai dépassé, erreur) — l'appelant ouvre alors la page.
    Coût ≈ 1 s (démarrage de PowerShell). Ne lève jamais.
    """
    if not sys.platform.startswith("win"):
        return False
    try:
        argv, _ = _commande_uia(fragment_titre)
        r = subprocess.run(argv, capture_output=True, text=True, timeout=6,
                           creationflags=_CREATE_NO_WINDOW, shell=False)
        lignes = (r.stdout or "").strip().splitlines()
        if lignes and lignes[-1].strip() == _JETON_UIA:
            if log:
                log("journal.icone.onglet_active")
            return True
        return False
    except Exception:
        return False


# ─── Fenêtre dédiée (Windows) ────────────────────────────────────────────────
# Toujours le navigateur PAR DÉFAUT de l'utilisateur. S'il est Chromium, `--app=<url>`
# ouvre une fenêtre propre sans onglets, titrée par la page — `activer_fenetre_page()` la retrouve toujours (un
# onglet d'arrière-plan, lui, est invisible : le titre d'une fenêtre est celui de
# l'onglet AFFICHÉ). Aucun profil dédié (`--user-data-dir`) : on garde celui de
# l'utilisateur. `--no-first-run` : pas d'écran d'accueil au tout premier lancement.
# Firefox n'a pas de mode application : `-new-window` (fenêtre à part, un seul onglet).
# Opera non plus (il ignore `--app` s'il tourne déjà) : `--new-window`.
_CHROMIUM = ("msedge", "chrome", "opera", "brave", "vivaldi", "chromium")
_CREATE_NO_WINDOW = 0x08000000
_CREATE_NEW_PROCESS_GROUP = 0x00000200


def _lire_registre(racine, chemin, valeur=""):   # pragma: no cover — Windows seulement
    """Valeur de registre (chaîne) ou None. Ne lève jamais."""
    try:
        import winreg
        h = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE,
             "HKCR": winreg.HKEY_CLASSES_ROOT}[racine]
        with winreg.OpenKey(h, chemin) as cle:
            v, _t = winreg.QueryValueEx(cle, valeur)
        return v if isinstance(v, str) and v else None
    except Exception:
        return None


def _existe(chemin) -> bool:
    try:
        return os.path.isfile(chemin)
    except Exception:
        return False


def _nom_chromium(exe):
    """Nom court du navigateur Chromium (« msedge », « chrome »…) ou None."""
    base = os.path.basename(str(exe).replace("\\", "/")).lower()
    if base.endswith(".exe"):
        base = base[:-4]
    if base in _CHROMIUM:
        return base
    # Opera lance parfois via « launcher.exe » dans son propre dossier
    if base == "launcher" and "opera" in str(exe).lower():
        return "opera"
    return None


def _exe_de_commande(cmd):
    """Exécutable d'une ligne de commande de registre (`"C:\\x\\a.exe" -- "%1"`)."""
    cmd = (cmd or "").strip()
    if not cmd:
        return None
    if cmd[0] == '"':
        fin = cmd.find('"', 1)
        return cmd[1:fin] if fin > 1 else None
    bas = cmd.lower()
    i = bas.find(".exe")
    return cmd[:i + 4] if i >= 0 else cmd.split(" ")[0]


def _navigateur_par_defaut():
    """(nom, chemin) du navigateur PAR DÉFAUT de l'utilisateur s'il sait ouvrir une
    fenêtre à part, ou None. Toujours le navigateur par défaut, jamais un autre :
    Chromium (Edge, Chrome, Opera, Brave, Vivaldi) → mode application ; Firefox →
    nouvelle fenêtre. Tout le reste (Internet Explorer enregistré mais non-Chromium,
    navigateur inconnu, registre illisible, exécutable disparu) : None → l'appelant
    ouvre l'onglet par défaut comme avant.
    """
    prog_id = _lire_registre(
        "HKCU", r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations"
                r"\http\UserChoice", "ProgId")
    if not prog_id:
        return None
    exe = _exe_de_commande(_lire_registre("HKCR", prog_id + r"\shell\open\command"))
    if not exe or not _existe(exe):
        return None
    nom = _nom_chromium(exe)
    if nom:
        return nom, exe
    if os.path.basename(exe.replace("\\", "/")).lower() == "firefox.exe":
        return "firefox", exe
    return None


def ouvrir_fenetre_dediee(url, log=None) -> bool:
    """Windows : ouvre `url` dans une fenêtre à part du navigateur PAR DÉFAUT
    (Chromium : mode `--app`, sans onglets ; Firefox : `-new-window`). True si
    lancée ; False sinon (autre plateforme, autre navigateur, erreur) — l'appelant
    ouvre alors l'onglet par défaut comme avant.
    Ne lève jamais.
    """
    if not sys.platform.startswith("win"):
        return False
    try:
        trouve = _navigateur_par_defaut()
        if not trouve:
            return False
        nom, exe = trouve
        # Firefox n'a pas de mode application : une fenêtre à part, un seul onglet
        # Opera IGNORE `--app` quand il tourne déjà (constaté sur l'Asus : fenêtre
        # vide « Accès rapide », aucune page) : `--new-window` comme Firefox.
        args = ([exe, "-new-window", url] if nom == "firefox"
                else [exe, "--new-window", url] if nom == "opera"
                else [exe, f"--app={url}", "--no-first-run"])
        subprocess.Popen(args,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True,
                         creationflags=_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP)
        if log:
            log("journal.fenetre.dediee", nav=nom)
        return True
    except Exception:
        return False
