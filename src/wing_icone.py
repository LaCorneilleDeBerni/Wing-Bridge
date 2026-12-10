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
