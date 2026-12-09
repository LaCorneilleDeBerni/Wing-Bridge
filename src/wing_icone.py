#!/usr/bin/env python3
"""
wing_icone.py — Wing Bridge
============================
Icône « l'app tourne » : icône du Dock avec son point (macOS) ou zone de
notification (Windows). Ouvrir la page et quitter proprement en partent.

🔑 POURQUOI (décision de l'auteur, v1.1.1) : fermer l'onglet ne coupe plus l'app
(seul « ⏻ Quitter » l'éteint). Il faut donc un endroit où VOIR que l'app tourne
encore, et d'où la rouvrir ou l'arrêter sans retrouver l'onglet.

Deux contraintes de plateforme, d'où deux formes :
  • macOS   — une icône du Dock doit vivre sur le FIL PRINCIPAL (boucle
              NSApplication). `preparer()` renvoie donc une fonction `boucle()`
              que `main()` exécute sur le fil principal, le serveur HTTP passant
              sur un autre fil. (`launcher` rend la main
              aussitôt : c'est le MOTEUR lui-même qui porte l'icône et son point.)
  • Windows — l'icône vit dans un fil à elle (fenêtre cachée + boucle de messages,
              `Shell_NotifyIconW` via ctypes, aucune dépendance en plus).

🔒 FAIL-SAFE : toute erreur ici ne doit JAMAIS empêcher l'app de démarrer. Sans
icône possible (pas de session graphique, repli administrateur, bibliothèque
absente…), `preparer()` renvoie None et `main()` sert comme avant. Variable
d'environnement `WING_SANS_ICONE=1` : désactive l'icône (secours / diagnostic).
"""

import os
import sys
import threading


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

    class _Delegue(NSObject):
        # Clic sur l'icône du Dock (app déjà lancée) → rouvre / ramène la page.
        def applicationShouldHandleReopen_hasVisibleWindows_(self, _app, _vis):
            threading.Thread(target=ouvrir, daemon=True).start()
            return True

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
        if log:
            log("journal.icone.ok")
        # Référence gardée vivante : NSApplication ne retient pas son délégué.
        boucle._refs = (app, delegue)
        app.run()

    return boucle


# ── Windows : zone de notification ────────────────────────────────────────────

def _preparer_windows(ouvrir, quitter, log):
    threading.Thread(target=_fil_windows, args=(ouvrir, quitter, log),
                     daemon=True, name="icone_zone_notif").start()


def _fil_windows(ouvrir, quitter, log):   # pragma: no cover — Windows seulement
    import ctypes
    from ctypes import wintypes

    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    s32 = ctypes.WinDLL("shell32", use_last_error=True)

    WM_USER, WM_COMMAND, WM_DESTROY = 0x0400, 0x0111, 0x0002
    WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0203, 0x0205
    NIM_ADD, NIM_DELETE = 0, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
    MF_STRING, MF_SEPARATOR, MF_GRAYED = 0, 0x800, 1
    TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_BOTTOMALIGN = 2, 0x100, 0x20
    MSG_ICONE = WM_USER + 20
    ID_OUVRIR, ID_QUITTER = 1001, 1002
    LRESULT = ctypes.c_ssize_t

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                    ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                    ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD),
                    ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                    ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                    ("dwInfoFlags", wintypes.DWORD), ("guidItem", ctypes.c_byte * 16),
                    ("hBalloonIcon", wintypes.HICON)]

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
    u32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                                wintypes.LPCWSTR]
    u32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                   wintypes.LPVOID]
    u32.CreatePopupMenu.restype = wintypes.HMENU
    s32.ExtractIconW.restype = wintypes.HICON
    s32.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]
    u32.LoadIconW.restype = wintypes.HICON
    u32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
    k32.GetModuleHandleW.restype = wintypes.HINSTANCE

    info = _lire("ui.icone.info", "Wing Bridge est en marche")
    t_ouvrir = _lire("ui.icone.ouvrir", "Ouvrir Wing Bridge")
    t_quitter = _lire("ui.icone.quitter", "Quitter")
    tache_creee = u32.RegisterWindowMessageW("TaskbarCreated")
    etat = {"hwnd": None, "nid": None}

    def _ajouter():
        s32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(etat["nid"]))

    def _menu(hwnd):
        m = u32.CreatePopupMenu()
        u32.AppendMenuW(m, MF_STRING | MF_GRAYED, 0, info)
        u32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        u32.AppendMenuW(m, MF_STRING, ID_OUVRIR, t_ouvrir)
        u32.AppendMenuW(m, MF_STRING, ID_QUITTER, t_quitter)
        pt = wintypes.POINT()
        u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(hwnd)          # sinon le menu ne se ferme pas au clic ailleurs
        cmd = u32.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_BOTTOMALIGN,
                                 pt.x, pt.y, 0, hwnd, None)
        u32.DestroyMenu(m)
        return cmd

    def _proc(hwnd, msg, wparam, lparam):
        try:
            if msg == MSG_ICONE:
                if lparam == WM_LBUTTONDBLCLK:
                    threading.Thread(target=ouvrir, daemon=True).start()
                elif lparam == WM_RBUTTONUP:
                    cmd = _menu(hwnd)
                    if cmd == ID_OUVRIR:
                        threading.Thread(target=ouvrir, daemon=True).start()
                    elif cmd == ID_QUITTER:
                        threading.Thread(target=quitter, daemon=True).start()
                return 0
            if msg == tache_creee and etat["nid"] is not None:
                _ajouter()                     # l'Explorateur a redémarré : on se remet
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(_proc)                      # gardé vivant : sinon plantage au 1er message
    hinst = k32.GetModuleHandleW(None)
    classe = WNDCLASSW()
    classe.lpfnWndProc = proc
    classe.hInstance = hinst
    classe.lpszClassName = "WingBridgeIcone"
    if not u32.RegisterClassW(ctypes.byref(classe)):
        raise OSError(ctypes.get_last_error(), "RegisterClassW")
    hwnd = u32.CreateWindowExW(0, "WingBridgeIcone", "Wing Bridge", 0,
                               0, 0, 0, 0, None, None, hinst, None)
    if not hwnd:
        raise OSError(ctypes.get_last_error(), "CreateWindowExW")

    # Icône de l'exécutable (celle de l'app) ; icône système par défaut sinon.
    hicon = None
    try:
        hicon = s32.ExtractIconW(hinst, sys.executable, 0)
    except Exception:
        hicon = None
    if not hicon or hicon == 1:
        hicon = u32.LoadIconW(None, ctypes.c_void_p(32512))    # IDI_APPLICATION

    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = MSG_ICONE
    nid.hIcon = hicon
    nid.szTip = info[:127]
    etat["hwnd"], etat["nid"] = hwnd, nid
    _ajouter()
    if log:
        log("journal.icone.ok")

    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))
    s32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
