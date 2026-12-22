"""
Export / import des données de l'utilisateur (Notes, Phrases types, Coffre fort)
dans un seul fichier .zip.

But : ne rien perdre en cas de changement ou de réinstallation du PC, et pouvoir
transmettre sa bibliothèque de phrases à un collègue. Les données vivent sinon
uniquement dans %APPDATA%\\CalculateursMedicaux, propre à chaque poste.

Fonctions pures (aucune dépendance à Qt), testées dans tests/test_sauvegarde_donnees.py :
- `exporter` copie les fichiers JSON existants dans une archive .zip ;
- `lire_archive` relit et valide une archive (formats attendus, tailles raisonnables) ;
- `importer` remplace les fichiers choisis, après avoir copié les fichiers actuels
  dans un sous-dossier « avant_import_<horodatage> » (rien n'est jamais perdu).

Le coffre fort est exporté tel quel, donc toujours chiffré : il s'ouvre après
import avec le mot de passe maître qui était en vigueur au moment de l'export.
Les archives sont lues par nom de fichier exact (jamais extraites en bloc) :
un fichier piégé ne peut pas écrire ailleurs que dans le dossier de données.
"""
import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

# Clé -> (nom du fichier dans le dossier de données et dans l'archive, libellé affiché)
FICHIERS_DONNEES = {
    "notes": ("notes.json", "Notes"),
    "phrases": ("phrases.json", "Phrases types (bibliothèque)"),
    "coffre": ("coffre.json", "Coffre fort (reste chiffré)"),
}

NOM_MANIFESTE = "aidetek.json"
# Garde-fou contre une archive anormale (« bombe zip ») : un fichier de données
# réel pèse quelques dizaines de Ko ; 20 Mo laisse une marge très large.
TAILLE_MAX_FICHIER = 20 * 1024 * 1024


class ErreurArchive(Exception):
    """Archive illisible, ou qui ne contient pas de sauvegarde AideTek valide."""


def _forme_valide(cle: str, donnees) -> bool:
    """Vérifie grossièrement la forme d'un fichier de données avant de l'importer, pour
    ne jamais remplacer un fichier sain par un contenu que l'appli ne saurait pas lire."""
    if cle == "notes":
        return isinstance(donnees, list) and bool(donnees) and all(
            isinstance(n, dict) and "contenu" in n for n in donnees
        )
    if cle == "phrases":
        return isinstance(donnees, list) and all(
            isinstance(item, dict) and ("phrases" in item or "texte" in item) for item in donnees
        )
    if cle == "coffre":
        return (
            isinstance(donnees, dict)
            and isinstance(donnees.get("sel"), str)
            and isinstance(donnees.get("donnees"), str)
        )
    return False


def exporter(dossier_donnees: Path, chemin_zip: Path, version: str = "") -> list:
    """Copie les fichiers de données existants dans `chemin_zip`. Renvoie la liste des
    clés exportées (vide si aucune donnée n'existe encore : aucun fichier n'est créé)."""
    presents = [
        cle for cle, (nom, _libelle) in FICHIERS_DONNEES.items()
        if (dossier_donnees / nom).is_file()
    ]
    if not presents:
        return []
    manifeste = {
        "application": "AideTek",
        "version": version,
        "date_export": datetime.now().isoformat(timespec="seconds"),
        "contenu": presents,
    }
    # Écriture dans un fichier temporaire puis renommage : un export interrompu ne
    # laisse jamais une archive tronquée sous le nom choisi.
    temporaire = chemin_zip.with_name(chemin_zip.name + ".tmp")
    with zipfile.ZipFile(temporaire, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(NOM_MANIFESTE, json.dumps(manifeste, ensure_ascii=False, indent=2))
        for cle in presents:
            nom = FICHIERS_DONNEES[cle][0]
            archive.write(dossier_donnees / nom, arcname=nom)
    temporaire.replace(chemin_zip)
    return presents


def lire_archive(chemin_zip: Path) -> dict:
    """Lit une archive d'export et renvoie {clé: contenu texte} pour chaque fichier de
    données valide qu'elle contient. Lève ErreurArchive si le fichier n'est pas une
    archive AideTek exploitable."""
    try:
        with zipfile.ZipFile(chemin_zip) as archive:
            noms = set(archive.namelist())
            contenus = {}
            for cle, (nom, libelle) in FICHIERS_DONNEES.items():
                if nom not in noms:
                    continue
                if archive.getinfo(nom).file_size > TAILLE_MAX_FICHIER:
                    raise ErreurArchive(f"{libelle} : fichier anormalement volumineux, import refusé.")
                texte = archive.read(nom).decode("utf-8")
                try:
                    donnees = json.loads(texte)
                except ValueError:
                    raise ErreurArchive(f"{libelle} : contenu illisible (fichier abîmé ?).")
                if not _forme_valide(cle, donnees):
                    raise ErreurArchive(f"{libelle} : format inattendu, import refusé.")
                contenus[cle] = texte
    except (zipfile.BadZipFile, OSError, UnicodeDecodeError):
        raise ErreurArchive("Ce fichier n'est pas une sauvegarde AideTek lisible (.zip attendu).")
    if not contenus:
        raise ErreurArchive("Cette archive ne contient aucune donnée AideTek (notes, phrases ou coffre).")
    return contenus


def importer(contenus: dict, cles: list, dossier_donnees: Path) -> Path | None:
    """Remplace les fichiers de données choisis (`cles`) par ceux de l'archive. Les
    fichiers actuels concernés sont d'abord copiés dans un sous-dossier
    « avant_import_<horodatage> », renvoyé (None s'il n'y avait rien à mettre de côté).
    Chaque fichier est écrit de façon atomique (fichier temporaire puis remplacement)."""
    dossier_donnees.mkdir(parents=True, exist_ok=True)
    a_remplacer = [cle for cle in cles if cle in contenus]

    dossier_copie = None
    existants = [cle for cle in a_remplacer if (dossier_donnees / FICHIERS_DONNEES[cle][0]).is_file()]
    if existants:
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
        dossier_copie = dossier_donnees / f"avant_import_{horodatage}"
        dossier_copie.mkdir(parents=True, exist_ok=True)
        for cle in existants:
            nom = FICHIERS_DONNEES[cle][0]
            shutil.copy2(dossier_donnees / nom, dossier_copie / nom)

    for cle in a_remplacer:
        fichier = dossier_donnees / FICHIERS_DONNEES[cle][0]
        temporaire = fichier.with_suffix(fichier.suffix + ".tmp")
        temporaire.write_text(contenus[cle], encoding="utf-8")
        temporaire.replace(fichier)
    return dossier_copie
