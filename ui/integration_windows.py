"""
Intégration de l'application à Windows (ajouté le 2026-12-04) :
- préférences d'affichage (preferences.json, à côté des autres données) ;
- démarrage automatique à l'ouverture de session (clé de registre « Run » de
  l'utilisateur, jamais une clé machine : aucun droit administrateur requis) ;
- raccourci clavier global (Ctrl+Alt+A) via l'API Windows RegisterHotKey ;
- mode « dock » : géométrie de la fenêtre rangée contre le bord gauche de l'écran
  et détection de la souris collée à ce bord (fonctions pures, testables sans Qt).

Tout ce qui touche à Windows (registre, raccourci) échoue sans planter : l'option
concernée est simplement indisponible, le reste de l'application fonctionne.
"""
import json
import os
import sys
from pathlib import Path

# --- Préférences ---------------------------------------------------------------------

PREFERENCES_PAR_DEFAUT = {
    "mode_dock": False,          # fenêtre rangée contre le bord gauche de l'écran
    "ordre_menu": [],            # clés des modules dans l'ordre choisi (vide = ordre d'origine)
}


def _repertoire_donnees() -> Path:
    """Même dossier que Notes/Phrases/Coffre (%APPDATA%\\CalculateursMedicaux)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    repertoire = Path(base) / "CalculateursMedicaux"
    repertoire.mkdir(parents=True, exist_ok=True)
    return repertoire


def fichier_preferences() -> Path:
    return _repertoire_donnees() / "preferences.json"


def charger_preferences(fichier: Path | None = None) -> dict:
    """Préférences enregistrées, complétées par les valeurs par défaut. Un fichier
    absent ou illisible donne simplement les valeurs par défaut (rien d'important
    n'y est stocké, pas besoin de copie de sauvegarde comme pour les notes)."""
    fichier = fichier or fichier_preferences()
    preferences = dict(PREFERENCES_PAR_DEFAUT)
    try:
        donnees = json.loads(fichier.read_text(encoding="utf-8"))
        if isinstance(donnees, dict):
            for cle, valeur_defaut in PREFERENCES_PAR_DEFAUT.items():
                if isinstance(donnees.get(cle), type(valeur_defaut)):
                    preferences[cle] = donnees[cle]
    except (OSError, ValueError):
        pass
    return preferences


def enregistrer_preferences(preferences: dict, fichier: Path | None = None):
    """Écriture atomique (fichier temporaire puis remplacement), comme pour les notes."""
    fichier = fichier or fichier_preferences()
    temporaire = fichier.with_suffix(fichier.suffix + ".tmp")
    try:
        temporaire.write_text(json.dumps(preferences, ensure_ascii=False, indent=2), encoding="utf-8")
        temporaire.replace(fichier)
    except OSError:
        pass


def ordre_valide(ordre: list, cles: list) -> list:
    """Ordre du menu utilisable quoi que contienne le fichier : clés inconnues et doublons
    ignorés, modules manquants (ajoutés par une mise à jour) placés à la fin."""
    resultat = []
    for cle in [*ordre, *cles]:
        if cle in cles and cle not in resultat:
            resultat.append(cle)
    return resultat


# --- Démarrage avec Windows ----------------------------------------------------------

CLE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOM_VALEUR_RUN = "AideTek"
ARGUMENT_DEMARRAGE = "--demarrage"   # distingue un lancement automatique d'un double-clic


def demarrage_auto_disponible() -> bool:
    """Uniquement dans l'exécutable compilé : en développement (python main.py), la
    commande à inscrire dans le registre n'aurait pas de sens pour l'utilisateur final."""
    return sys.platform == "win32" and getattr(sys, "frozen", False)


def commande_demarrage(chemin_exe: str) -> str:
    """Commande inscrite dans le registre : chemin entre guillemets (il peut contenir
    des espaces) + argument indiquant un lancement automatique."""
    return f'"{chemin_exe}" {ARGUMENT_DEMARRAGE}'


def lire_demarrage_auto(cle: str = CLE_RUN, nom: str = NOM_VALEUR_RUN) -> str | None:
    """Commande actuellement inscrite pour AideTek, ou None si l'option est inactive."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle) as registre:
            valeur, _type = winreg.QueryValueEx(registre, nom)
            return valeur
    except (ImportError, OSError):
        return None


def definir_demarrage_auto(actif: bool, chemin_exe: str, cle: str = CLE_RUN,
                           nom: str = NOM_VALEUR_RUN) -> bool:
    """Active (ou désactive) le lancement d'AideTek à l'ouverture de session Windows.
    Renvoie False si le registre n'a pas pu être modifié."""
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, cle) as registre:
            if actif:
                winreg.SetValueEx(registre, nom, 0, winreg.REG_SZ, commande_demarrage(chemin_exe))
            else:
                try:
                    winreg.DeleteValue(registre, nom)
                except FileNotFoundError:
                    pass
        return True
    except (ImportError, OSError):
        return False


def reparer_demarrage_auto(chemin_exe: str, cle: str = CLE_RUN, nom: str = NOM_VALEUR_RUN):
    """Si l'option est active mais pointe vers un ancien emplacement (dossier AideTek
    remplacé ou déplacé lors d'une mise à jour), la remet à jour sur l'exe actuel."""
    actuelle = lire_demarrage_auto(cle, nom)
    if actuelle is not None and actuelle != commande_demarrage(chemin_exe):
        definir_demarrage_auto(True, chemin_exe, cle, nom)


# --- Mode dock (fonctions pures) -----------------------------------------------------

LARGEUR_ZONE_BORD = 2   # pixels du bord gauche qui déclenchent l'apparition


def souris_au_bord_gauche(x: int, y: int, gauche: int, haut: int, hauteur: int) -> bool:
    """Vrai si le curseur (x, y) est collé au bord gauche de l'écran décrit par
    (gauche, haut, hauteur)."""
    return x <= gauche + LARGEUR_ZONE_BORD - 1 and haut <= y < haut + hauteur


def geometrie_dock(gauche: int, haut: int, hauteur: int, largeur_fenetre: int, marge_ombre: int) -> dict:
    """Position de la fenêtre rangée dans le dock. La fenêtre a une marge transparente
    (`marge_ombre`, pour l'ombre portée) : on la décale d'autant vers la gauche pour que
    la carte visible touche exactement le bord de l'écran. `x_cache` place la fenêtre
    entièrement hors de l'écran, point de départ de l'animation d'apparition."""
    return {
        "x_visible": gauche - marge_ombre,
        "x_cache": gauche - largeur_fenetre,
        "y": haut - marge_ombre,
        "hauteur": hauteur + 2 * marge_ombre,
    }


# --- Raccourci clavier global --------------------------------------------------------

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
TOUCHE_A = 0x41
ID_RACCOURCI = 0xA1DE
LIBELLE_RACCOURCI = "Ctrl+Alt+A"


def enregistrer_raccourci_global() -> bool:
    """Réserve Ctrl+Alt+A pour ce processus (message WM_HOTKEY reçu par le thread
    principal, intercepté par `FiltreRaccourciGlobal` dans main.py). Renvoie False si
    une autre application utilise déjà cette combinaison, ou hors Windows."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.RegisterHotKey(
            None, ID_RACCOURCI, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, TOUCHE_A
        ))
    except (OSError, AttributeError):
        return False


def liberer_raccourci_global():
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.user32.UnregisterHotKey(None, ID_RACCOURCI)
    except (OSError, AttributeError):
        pass


def est_message_raccourci(message_ptr: int) -> bool:
    """Vrai si le message Windows natif reçu par Qt est notre WM_HOTKEY."""
    try:
        import ctypes
        from ctypes import wintypes
        message = wintypes.MSG.from_address(int(message_ptr))
        return message.message == WM_HOTKEY and message.wParam == ID_RACCOURCI
    except (ValueError, TypeError, OSError):
        return False


def chemin_ressource(nom: str) -> Path:
    """Fichier embarqué avec l'application (ex : icone.ico) : dans le dossier
    `_internal` de l'exe compilé (sys._MEIPASS), à côté du code en développement."""
    base = getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent
    return Path(base) / nom
