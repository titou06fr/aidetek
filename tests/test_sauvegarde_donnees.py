"""Tests de l'export / import des données (fonctions pures, dossiers temporaires,
jamais le vrai %APPDATA% de la machine)."""
import json
import zipfile

import pytest

from ui.sauvegarde_donnees import ErreurArchive, exporter, importer, lire_archive

NOTES = [{"id": "1", "titre": "Note 1", "contenu": "bonjour"}]
PHRASES = [{"cle": "intro", "nom": "Intro", "phrases": [{"id": "a", "texte": "Relevé."}]}]
COFFRE = {"sel": "c2Vs", "donnees": "Y2hpZmZyZQ==", "n": 131072, "r": 8, "p": 1}


def _ecrire(dossier, nom, donnees):
    (dossier / nom).write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def dossier_source(tmp_path):
    dossier = tmp_path / "source"
    dossier.mkdir()
    _ecrire(dossier, "notes.json", NOTES)
    _ecrire(dossier, "phrases.json", PHRASES)
    _ecrire(dossier, "coffre.json", COFFRE)
    return dossier


def test_export_puis_import_restaure_les_trois_fichiers(dossier_source, tmp_path):
    archive = tmp_path / "export.zip"
    assert exporter(dossier_source, archive, "1.13.0") == ["notes", "phrases", "coffre"]

    contenus = lire_archive(archive)
    cible = tmp_path / "cible"
    assert importer(contenus, ["notes", "phrases", "coffre"], cible) is None  # rien à mettre de côté
    for nom in ("notes.json", "phrases.json", "coffre.json"):
        assert json.loads((cible / nom).read_text(encoding="utf-8")) == json.loads(
            (dossier_source / nom).read_text(encoding="utf-8")
        )


def test_export_sans_aucune_donnee_ne_cree_pas_d_archive(tmp_path):
    vide = tmp_path / "vide"
    vide.mkdir()
    archive = tmp_path / "export.zip"
    assert exporter(vide, archive) == []
    assert not archive.exists()


def test_import_partiel_ne_touche_que_les_fichiers_choisis(dossier_source, tmp_path):
    archive = tmp_path / "export.zip"
    exporter(dossier_source, archive)
    cible = tmp_path / "cible"
    cible.mkdir()
    _ecrire(cible, "notes.json", [{"id": "x", "titre": "Mes notes", "contenu": "à garder"}])
    _ecrire(cible, "phrases.json", [])

    importer(lire_archive(archive), ["phrases"], cible)

    assert json.loads((cible / "phrases.json").read_text(encoding="utf-8")) == PHRASES
    assert json.loads((cible / "notes.json").read_text(encoding="utf-8"))[0]["contenu"] == "à garder"


def test_import_met_de_cote_les_fichiers_remplaces(dossier_source, tmp_path):
    archive = tmp_path / "export.zip"
    exporter(dossier_source, archive)
    cible = tmp_path / "cible"
    cible.mkdir()
    anciennes_notes = [{"id": "x", "titre": "Ancienne", "contenu": "ancien contenu"}]
    _ecrire(cible, "notes.json", anciennes_notes)

    copie = importer(lire_archive(archive), ["notes"], cible)

    assert copie is not None and copie.parent == cible
    assert json.loads((copie / "notes.json").read_text(encoding="utf-8")) == anciennes_notes
    assert not list(cible.glob("*.tmp"))


def test_fichier_qui_n_est_pas_un_zip_refuse(tmp_path):
    faux = tmp_path / "faux.zip"
    faux.write_text("pas une archive", encoding="utf-8")
    with pytest.raises(ErreurArchive):
        lire_archive(faux)


def test_archive_sans_donnees_aidetek_refusee(tmp_path):
    archive = tmp_path / "autre.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("photo.txt", "rien à voir")
    with pytest.raises(ErreurArchive):
        lire_archive(archive)


def test_contenu_au_mauvais_format_refuse(tmp_path):
    archive = tmp_path / "abime.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("notes.json", json.dumps({"pas": "une liste"}))
    with pytest.raises(ErreurArchive):
        lire_archive(archive)


def test_chemin_piege_dans_l_archive_ignore(tmp_path):
    """Un fichier au chemin piégé (../) n'est jamais lu ni écrit : seuls les noms
    exacts attendus sont pris en compte."""
    archive = tmp_path / "piege.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../../notes.json", json.dumps(NOTES))
        z.writestr("phrases.json", json.dumps(PHRASES))
    assert set(lire_archive(archive)) == {"phrases"}
