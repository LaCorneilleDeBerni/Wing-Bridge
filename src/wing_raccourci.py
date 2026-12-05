"""Raccourci « Wing Bridge » sur le Bureau — Windows seulement.

Sur Mac, l'app est déjà `Wing Bridge.app` : on la glisse où l'on veut (Dock,
Applications), rien à créer. Sous Windows, l'app est un dossier à dézipper
avec `wing_server.exe` dedans : ce module en fait un `.lnk` sur le Bureau.

🔒 Sécurité : aucun chemin n'est collé DANS le texte du script PowerShell. Les
deux chemins (raccourci, programme) passent par des VARIABLES D'ENVIRONNEMENT
du processus enfant : un nom de dossier contenant `'`, `$`, `;` ou une
backquote ne peut donc pas devenir du code. Le script est constant.

⚠️ Le Bureau n'est pas toujours `~\\Desktop` (OneDrive le déplace) : on
demande à Windows (SHGetKnownFolderPath), avec `~\\Desktop` en dernier recours.
"""

import os
import subprocess
import sys
from pathlib import Path

NOM = "Wing Bridge.lnk"

# Script CONSTANT : rien de variable n'y est interpolé (voir l'en-tête).
SCRIPT_PS = (
    "$ErrorActionPreference='Stop';"
    "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:WB_RACCOURCI);"
    "$s.TargetPath=$env:WB_CIBLE;"
    "$s.WorkingDirectory=Split-Path -Parent $env:WB_CIBLE;"
    "$s.IconLocation=$env:WB_CIBLE+',0';"
    "$s.Description='Wing Bridge';"
    "$s.Save()"
)


def _L(cle, **params):
    import wing_i18n
    return wing_i18n.L(cle, **params)


def _windows():
    return sys.platform.startswith("win")


def propose():
    """Vrai si la carte « raccourci » a un sens : app Windows distribuée.

    Lancé depuis les sources, `sys.executable` est Python, pas Wing Bridge :
    un raccourci vers lui serait faux.
    """
    return _windows() and bool(getattr(sys, "frozen", False))


def dossier_bureau():
    """Le Bureau de l'utilisateur (suit OneDrive), `None` hors Windows."""
    if not _windows():
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD),
                        ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        # FOLDERID_Desktop = {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
        guid = _GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                     (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9,
                                          0x9A, 0x87, 0xC6, 0x41))
        ptr = ctypes.c_void_p()
        res = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(guid), 0, None, ctypes.byref(ptr))
        try:
            if res == 0 and ptr.value:
                return Path(ctypes.wstring_at(ptr.value))
        finally:
            if ptr.value:
                ctypes.windll.ole32.CoTaskMemFree(ptr)
    except Exception:
        pass
    return Path(os.path.expanduser("~")) / "Desktop"


def chemin_raccourci():
    """Où le raccourci est (ou serait) posé, `None` hors Windows."""
    bureau = dossier_bureau()
    return None if bureau is None else bureau / NOM


def existe():
    p = chemin_raccourci()
    try:
        return bool(p and p.is_file())
    except OSError:
        return False


def cible():
    """Le programme que le raccourci lance : cette app (`wing_server.exe`)."""
    return Path(sys.executable)


def _powershell():
    """Chemin ABSOLU de powershell.exe (un nom nu serait cherché dans le PATH)."""
    racine = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return os.path.join(racine, "System32", "WindowsPowerShell", "v1.0",
                        "powershell.exe")


def commande(lnk, exe):
    """`(argv, env)` du processus enfant. Pure : testable sans Windows."""
    env = dict(os.environ)
    env["WB_RACCOURCI"] = str(lnk)
    env["WB_CIBLE"] = str(exe)
    argv = [_powershell(), "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-Command", SCRIPT_PS]
    return argv, env


def _lancer(argv, env):
    """Exécute la commande. Séparé pour que le test de fumée le remplace."""
    return subprocess.run(
        argv, env=env, capture_output=True, text=True, errors="replace",
        timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def creer():
    """Crée (ou recrée) le raccourci. `{"ok": bool, "raison": str, "existe": bool}`.

    Idempotent : un second appel remplace le fichier, il n'en crée pas un autre.
    """
    if not propose():
        return {"ok": False, "raison": _L("err.raccourci.indisponible"),
                "existe": False}
    lnk, exe = chemin_raccourci(), cible()
    if not exe.is_file():
        return {"ok": False, "raison": _L("err.raccourci.programme_introuvable"),
                "existe": existe()}
    try:
        argv, env = commande(lnk, exe)
        r = _lancer(argv, env)
    except Exception as e:
        return {"ok": False, "raison": _L("err.raccourci.echec", err=e),
                "existe": existe()}
    if r.returncode != 0 or not existe():
        detail = ((r.stderr or r.stdout or "").strip().splitlines() or ["?"])[0][:160]
        return {"ok": False, "raison": _L("err.raccourci.echec", err=detail),
                "existe": existe()}
    return {"ok": True, "raison": "", "existe": True}
