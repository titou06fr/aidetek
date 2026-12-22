"""
Widget "Phrases types" : bibliothèque de phrases-modèles pour les comptes-rendus
d'observance PPC, organisée en 6 catégories (Intro, Déroulement du traitement,
Changement réglages, Changement/ajout matériel, Actions, Divers).
Chaque catégorie reste entièrement personnalisable : ajout/modification/suppression
de phrases sans limite. Une phrase peut contenir un ou plusieurs espaces réservés du
type {pression} : ils deviennent des petits champs à remplir dans le composeur.

En plus de la bibliothèque, un panneau "Composer un commentaire" permet de cocher
plusieurs phrases (dans n'importe quelle catégorie) pour les assembler en un seul
texte, prêt à copier. Contrairement à la bibliothèque elle-même (qui ne contient que
des modèles de texte génériques), les cases cochées et les valeurs saisies dans les
espaces réservés ne sont JAMAIS sauvegardées sur le disque : ces valeurs peuvent
être liées à un patient précis et ne vivent
qu'en mémoire le temps de la session.

Bibliothèque sauvegardée automatiquement sur disque (phrases.json, écriture atomique,
dans %APPDATA%\\CalculateursMedicaux, même principe que les Notes) et rechargée à
l'ouverture de l'application.
"""
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.dialogues import demander_confirmation
from ui.utilitaires_style import libelle_champ

DELAI_SAUVEGARDE_MS = 500

# Un espace réservé s'écrit {nom} dans le texte d'une phrase (ex: "Nous réglons la
# pression à {pression} cmH2O.") ; il devient un petit champ à remplir dans le
# composeur, substitué dans le texte final au moment de la composition.
MOTIF_ESPACE_RESERVE = re.compile(r"\{([^{}]+)\}")

# Les 6 catégories, dans l'ordre d'affichage ET d'assemblage du commentaire composé.
CATEGORIES = [
    ("intro", "Intro"),
    ("deroulement", "Déroulement du traitement"),
    ("reglages", "Changement réglages"),
    ("materiel", "Changement/ajout matériel"),
    ("actions", "Actions"),
    ("divers", "Divers"),
]

# Quelques phrases de départ, purement indicatives : librement modifiables ou
# supprimables. Utilisées uniquement si aucun phrases.json n'existe encore. La catégorie "intro" illustre la syntaxe des
# espaces réservés utilisée par le composeur.
PHRASES_PAR_DEFAUT_CATEGORIES = {
    "intro": ["Visite de suivi, appareil réglé à {pression} cmH2O."],
    "deroulement": ["L'appareil est utilisé toutes les nuits.", "Le sommeil est meilleur."],
    "reglages": ["Pression ajustée à {pression} cmH2O."],
    "materiel": ["Masque remplacé, taille {taille}."],
    "actions": ["Prochain passage prévu dans {delai}."],
    "divers": ["Aucune remarque particulière."],
}

# Phrase ajoutée automatiquement dans "Déroulement du traitement" au premier envoi
# depuis le Compteur d'observance, si aucune phrase de la bibliothèque n'utilise encore
# ses espaces réservés (voir `PhrasesWidget.recevoir_valeurs_compteur`). Librement
# modifiable ensuite, comme toute autre phrase.
CATEGORIE_PHRASE_COMPTEUR = "deroulement"
PHRASE_COMPTEUR_PAR_DEFAUT = (
    "Utilisation moyenne de {heures_jour} h/jour sur {jours} jours, du {date1} au {date2}."
)


def espaces_reserves(texte: str) -> list:
    """Noms des espaces réservés {xxx} d'une phrase, sans doublon, dans l'ordre."""
    return list(dict.fromkeys(MOTIF_ESPACE_RESERVE.findall(texte)))


def phrase_utilise_valeurs(texte: str, noms) -> bool:
    """Vrai si la phrase contient au moins un espace réservé parmi `noms`."""
    return bool(set(espaces_reserves(texte)) & set(noms))


# Anciennes phrases par défaut (avant l'introduction des catégories) : reprises dans
# "Divers" lors d'une toute première installation, pour ne pas perdre cette continuité.
PHRASES_PAR_DEFAUT = [
    "Le patient suit son traitement de manière régulière.",
    "L'observance thérapeutique est bonne, avec une utilisation supérieure à 4 heures par nuit.",
    "Une baisse de l'observance est constatée sur la période récente, à surveiller lors du prochain contrôle.",
]


def _repertoire_donnees() -> Path:
    """Dossier de données utilisateur (%APPDATA%\\CalculateursMedicaux), indépendant de
    l'emplacement de l'exécutable : une nouvelle version de l'application (nouveau .exe,
    déplacé dans un autre dossier, ou copié seul sur un autre poste) retrouve toujours
    les mêmes phrases, puisqu'elles ne sont plus stockées "à côté" de l'exe mais dans le
    profil Windows de l'utilisateur. Même dossier que celui utilisé par les Notes."""
    base = os.environ.get("APPDATA") or str(Path.home())
    repertoire = Path(base) / "CalculateursMedicaux"
    repertoire.mkdir(parents=True, exist_ok=True)
    return repertoire


def _repertoire_application() -> Path:
    """Ancien emplacement de stockage (à côté de l'exécutable en mode PyInstaller, ou à
    côté du code source en développement), conservé uniquement comme source de
    migration pour les installations mises à jour depuis une version antérieure à
    l'introduction du dossier %APPDATA% (voir `_repertoire_donnees`)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _fichier_phrases() -> Path:
    return _repertoire_donnees() / "phrases.json"


def _fichier_phrases_ancien_emplacement() -> Path:
    """phrases.json à l'ancien emplacement (à côté de l'exe/du code) : source de
    migration pour les installations mises à jour depuis une version antérieure à %APPDATA%."""
    return _repertoire_application() / "phrases.json"


def _sauvegarder_copie_corrompue(fichier: Path):
    """Renomme un fichier de phrases illisible/corrompu détecté au chargement, pour ne
    pas perdre une éventuelle possibilité de récupération manuelle avant qu'il soit
    remplacé par un fichier neuf (sinon la prochaine sauvegarde l'écraserait en silence)."""
    try:
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
        fichier.replace(fichier.with_name(f"{fichier.stem}_corrompu_{horodatage}{fichier.suffix}"))
    except OSError:
        pass


def _phrases_avec_id(textes: list) -> list:
    return [{"id": str(uuid.uuid4()), "texte": texte} for texte in textes]


def _categories_par_defaut() -> list:
    """Bibliothèque de départ (aucun phrases.json, ni nouveau ni ancien emplacement) :
    les phrases d'exemple, catégorie par catégorie, avec les 3 phrases
    d'origine de l'application conservées dans "Divers" pour ne rien perdre."""
    categories = []
    for cle, nom in CATEGORIES:
        textes = list(PHRASES_PAR_DEFAUT_CATEGORIES.get(cle, []))
        if cle == "divers":
            textes = textes + PHRASES_PAR_DEFAUT
        categories.append({"cle": cle, "nom": nom, "phrases": _phrases_avec_id(textes)})
    return categories


def _categories_depuis_ancien_format(anciennes_phrases: list) -> list:
    """Migre un ancien phrases.json (liste plate de {id, texte}, sans catégorie) vers
    la nouvelle structure : les phrases existantes sont conservées telles quelles (même
    id) dans "Divers" ; les 5 autres catégories, qui n'ont jamais existé pour cette
    installation, démarrent avec les phrases d'exemple."""
    categories = []
    for cle, nom in CATEGORIES:
        if cle == "divers":
            phrases = anciennes_phrases
        else:
            phrases = _phrases_avec_id(PHRASES_PAR_DEFAUT_CATEGORIES.get(cle, []))
        categories.append({"cle": cle, "nom": nom, "phrases": phrases})
    return categories


def _est_forme_categories(donnees) -> bool:
    """Forme attendue depuis l'introduction des catégories : liste non vide de
    dictionnaires {cle, phrases: [...]}. Une liste vide n'a jamais pu être écrite dans
    cette forme (l'app écrit toujours les 6 catégories) : elle est donc considérée
    comme relevant de l'ancien format (voir `_est_forme_phrases_a_plat`)."""
    return bool(donnees) and isinstance(donnees, list) and all(
        isinstance(item, dict) and "cle" in item and isinstance(item.get("phrases"), list)
        for item in donnees
    )


def _est_forme_phrases_a_plat(donnees) -> bool:
    """Ancienne forme (avant les catégories) : liste plate de {id, texte}, y compris
    la liste vide (résultat d'une suppression complète des phrases dans l'ancienne
    version, un état valide à l'époque)."""
    return isinstance(donnees, list) and all(
        isinstance(item, dict) and "texte" in item and "phrases" not in item
        for item in donnees
    )


def _reconcilier_categories(donnees: list) -> list:
    """Reconstruit les 6 catégories canoniques, dans le bon ordre, à partir d'un
    phrases.json valide : une catégorie absente du fichier (édition manuelle, par
    exemple) démarre simplement vide plutôt que de faire échouer le chargement."""
    par_cle = {item.get("cle"): item for item in donnees if isinstance(item, dict)}
    resultat = []
    for cle, nom in CATEGORIES:
        trouvee = par_cle.get(cle)
        phrases = trouvee.get("phrases", []) if trouvee else []
        resultat.append({"cle": cle, "nom": nom, "phrases": phrases})
    return resultat


def _charger_toutes_les_categories() -> list:
    """Charge la bibliothèque de phrases (par catégories) depuis phrases.json (dossier
    %APPDATA%). Si ce fichier est dans l'ancien format à plat (avant les catégories),
    ou si le nouveau fichier n'existe pas encore mais qu'un phrases.json à l'ancien
    emplacement (à côté de l'exe/du code) existe, ses données sont migrées : reprises
    dans "Divers", puis immédiatement réécrites dans la nouvelle structure au nouvel
    emplacement, pour que la migration soit effective dès ce premier chargement même si
    l'utilisateur ne modifie rien. À défaut, propose la bibliothèque de départ (voir
    `_categories_par_defaut`). Si phrases.json (nouvel emplacement) existe mais est
    illisible/corrompu ou de forme inattendue, il est renommé (voir
    `_sauvegarder_copie_corrompue`) plutôt qu'écrasé en silence."""
    fichier = _fichier_phrases()
    if fichier.exists():
        try:
            donnees = json.loads(fichier.read_text(encoding="utf-8"))
            if _est_forme_categories(donnees):
                return _reconcilier_categories(donnees)
            if _est_forme_phrases_a_plat(donnees):
                categories = _categories_depuis_ancien_format(donnees)
                _sauvegarder_toutes_les_categories(categories)
                return categories
            raise ValueError("phrases.json dans un format inattendu.")
        except (OSError, ValueError):
            _sauvegarder_copie_corrompue(fichier)

    ancien_fichier = _fichier_phrases_ancien_emplacement()
    if ancien_fichier.exists():
        try:
            donnees = json.loads(ancien_fichier.read_text(encoding="utf-8"))
            if _est_forme_phrases_a_plat(donnees):
                categories = _categories_depuis_ancien_format(donnees)
                _sauvegarder_toutes_les_categories(categories)
                return categories
        except (OSError, ValueError):
            pass  # ancien fichier illisible : on ignore, pas de renommage (emplacement abandonné)

    return _categories_par_defaut()


def _sauvegarder_toutes_les_categories(categories: list):
    """Écrit l'état de la bibliothèque sur le disque de façon atomique (fichier
    temporaire puis remplacement), même principe que pour les notes : un
    plantage/coupure en cours d'écriture ne peut pas tronquer/corrompre le fichier
    existant. Ne contient que des modèles de texte (jamais les cases cochées ni les
    valeurs saisies dans le composeur, qui restent en mémoire uniquement)."""
    fichier = _fichier_phrases()
    fichier_temporaire = fichier.with_suffix(fichier.suffix + ".tmp")
    try:
        fichier_temporaire.write_text(json.dumps(categories, ensure_ascii=False, indent=2), encoding="utf-8")
        fichier_temporaire.replace(fichier)
    except OSError:
        pass


class ZonePhraseTexte(QPlainTextEdit):
    """Zone de texte qui ajuste automatiquement sa hauteur à son contenu (pas de
    barre de défilement interne), pour qu'une phrase longue reste toujours entièrement
    visible sans avoir à agrandir la fenêtre."""

    def __init__(self, texte: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("zonePhrase")
        self.setPlainText(texte)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.document().documentLayout().documentSizeChanged.connect(self._ajuster_hauteur)
        self._ajuster_hauteur()

    def _ajuster_hauteur(self):
        # Note : QPlainTextDocumentLayout.documentSize() ne renvoie PAS une hauteur en
        # pixels (contrairement à QTextDocument classique) mais un nombre d'unités de
        # ligne ; on compte donc soi-même les lignes visuelles réellement affichées
        # (après enveloppement du texte) et on les multiplie par la hauteur d'une ligne.
        nb_lignes = 0
        bloc = self.document().begin()
        while bloc.isValid():
            agencement = bloc.layout()
            nb_lignes += agencement.lineCount() if agencement is not None else 1
            bloc = bloc.next()
        nb_lignes = max(nb_lignes, 1)

        marges = self.contentsMargins()
        hauteur = (
            nb_lignes * self.fontMetrics().lineSpacing()
            + int(self.document().documentMargin()) * 2
            + marges.top() + marges.bottom()
            + 10
        )
        self.setFixedHeight(int(hauteur))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # La largeur disponible change (redimensionnement de la fenêtre) -> le texte
        # se ré-enveloppe -> la hauteur nécessaire doit être recalculée.
        self.document().setTextWidth(self.viewport().width())
        self._ajuster_hauteur()


class LignePhrase(QFrame):
    """Une phrase-modèle : sa zone de texte éditable, une case pour l'inclure dans le
    commentaire composé (avec un champ par espace réservé {xxx} qu'elle contient), un
    bouton pour la copier isolément dans le presse-papiers et un bouton pour la
    supprimer."""

    DELAI_STATUT_COPIE_MS = 1500

    # Émis à chaque changement pouvant affecter le commentaire composé : case cochée/
    # décochée, texte de la phrase modifié, ou valeur d'un espace réservé modifiée.
    composerChanged = pyqtSignal()

    def __init__(self, id_phrase: str, texte: str, parent=None):
        super().__init__(parent)
        self.id_phrase = id_phrase
        self.setObjectName("cadrePhrase")
        self._champs_valeurs = {}  # nom d'espace réservé -> QLineEdit

        layout_externe = QVBoxLayout(self)
        layout_externe.setContentsMargins(12, 10, 12, 10)
        layout_externe.setSpacing(8)

        ligne_haut = QHBoxLayout()
        ligne_haut.setSpacing(10)

        colonne_case = QVBoxLayout()
        self.case_inclure = QCheckBox("Inclure")
        self.case_inclure.setObjectName("caseInclurePhrase")
        self.case_inclure.setCursor(Qt.CursorShape.PointingHandCursor)
        self.case_inclure.setToolTip("Inclure cette phrase dans le commentaire composé ci-dessus.")
        self.case_inclure.toggled.connect(self._sur_inclusion_basculee)
        colonne_case.addWidget(self.case_inclure)
        colonne_case.addStretch()
        ligne_haut.addLayout(colonne_case)

        self.zone_texte = ZonePhraseTexte(texte)
        ligne_haut.addWidget(self.zone_texte, stretch=1)

        layout_boutons = QVBoxLayout()
        layout_boutons.setSpacing(6)

        self.bouton_copier = QPushButton("Copier")
        self.bouton_copier.setObjectName("boutonCopierPhrase")
        self.bouton_copier.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_copier.clicked.connect(self._copier)
        layout_boutons.addWidget(self.bouton_copier)

        self.bouton_supprimer = QPushButton("Supprimer")
        self.bouton_supprimer.setObjectName("boutonSupprimerPhrase")
        self.bouton_supprimer.setCursor(Qt.CursorShape.PointingHandCursor)
        layout_boutons.addWidget(self.bouton_supprimer)

        self.label_statut = QLabel("")
        self.label_statut.setObjectName("statutSauvegarde")
        self.label_statut.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_boutons.addWidget(self.label_statut)
        layout_boutons.addStretch()

        ligne_haut.addLayout(layout_boutons)
        layout_externe.addLayout(ligne_haut)

        # Champs des espaces réservés (ex: {pression}) : masqués tant que la phrase
        # n'est ni cochée ni porteuse d'espace réservé, reconstruits à chaque
        # changement de texte.
        self.widget_valeurs = QWidget()
        self.widget_valeurs.setObjectName("blocValeursPlaceholder")
        self._layout_valeurs = QFormLayout(self.widget_valeurs)
        self._layout_valeurs.setContentsMargins(34, 0, 0, 0)
        self._layout_valeurs.setSpacing(6)
        self.widget_valeurs.setVisible(False)
        layout_externe.addWidget(self.widget_valeurs)

        # Le minuteur est un enfant du label : s'il est détruit (ligne supprimée avant
        # l'échéance), le minuteur est détruit avec lui et son timeout ne se déclenche
        # jamais, évitant d'écrire dans un label déjà détruit.
        self._minuteur_statut = QTimer(self.label_statut)
        self._minuteur_statut.setSingleShot(True)
        self._minuteur_statut.timeout.connect(lambda: self.label_statut.setText(""))

        self.zone_texte.textChanged.connect(self._reconstruire_champs_valeurs)
        self._reconstruire_champs_valeurs()

    def _reconstruire_champs_valeurs(self):
        noms = espaces_reserves(self.zone_texte.toPlainText())
        anciennes_valeurs = {nom: champ.text() for nom, champ in self._champs_valeurs.items()}

        while self._layout_valeurs.rowCount():
            self._layout_valeurs.removeRow(0)
        self._champs_valeurs = {}

        for nom in noms:
            champ = QLineEdit(anciennes_valeurs.get(nom, ""))
            champ.setPlaceholderText(f"Valeur pour {{{nom}}}")
            champ.textChanged.connect(self.composerChanged.emit)
            self._champs_valeurs[nom] = champ
            self._layout_valeurs.addRow(libelle_champ(f"{nom} :"), champ)

        self.widget_valeurs.setVisible(self.case_inclure.isChecked() and bool(noms))
        self.composerChanged.emit()

    def _sur_inclusion_basculee(self, coche: bool):
        self.widget_valeurs.setVisible(coche and bool(self._champs_valeurs))
        self.composerChanged.emit()

    def _copier(self):
        texte = self.zone_texte.toPlainText().strip()
        if not texte:
            return
        QApplication.clipboard().setText(texte)
        self.label_statut.setText("Copié !")
        self._minuteur_statut.start(self.DELAI_STATUT_COPIE_MS)

    def texte(self) -> str:
        return self.zone_texte.toPlainText()

    def est_incluse(self) -> bool:
        return self.case_inclure.isChecked()

    def texte_compose(self) -> str:
        """Texte de la phrase avec ses espaces réservés remplacés par les valeurs
        saisies (vide si non renseignée)."""
        texte = self.zone_texte.toPlainText().strip()
        for nom, champ in self._champs_valeurs.items():
            texte = texte.replace("{" + nom + "}", champ.text().strip())
        return texte

    def remplir_valeurs(self, valeurs: dict) -> bool:
        """Remplit les espaces réservés de cette phrase qui portent un nom présent dans
        `valeurs`, puis la coche. Renvoie False (sans rien toucher) si aucun ne correspond."""
        noms_communs = [nom for nom in self._champs_valeurs if nom in valeurs]
        if not noms_communs:
            return False
        for nom in noms_communs:
            self._champs_valeurs[nom].setText(valeurs[nom])
        self.case_inclure.setChecked(True)
        return True

    def reinitialiser_selection(self):
        """Décoche la phrase et vide ses champs de valeurs, sans toucher au texte de
        la phrase elle-même (qui reste dans la bibliothèque)."""
        self.case_inclure.setChecked(False)
        for champ in self._champs_valeurs.values():
            champ.clear()


class PhrasesWidget(QWidget):
    """Onglet "Phrases types" : bibliothèque de phrases-modèles organisée en 6
    catégories (ajout à volonté, texte librement modifiable, suppression individuelle
    dans chaque catégorie), avec un panneau permettant de composer un commentaire en
    cochant plusieurs phrases. Bibliothèque sauvegardée automatiquement sur disque
    (phrases.json) et rechargée à l'ouverture de l'application ; le commentaire composé
    (cases cochées, valeurs saisies) ne l'est jamais."""

    # Émis à chaque changement d'état de sauvegarde (True = modification en attente
    # d'écriture, False = tout est écrit sur le disque) ; utilisé par la fenêtre
    # principale pour l'indicateur global affiché près du bouton "Épingler".
    etatModifie = pyqtSignal(bool)

    DELAI_STATUT_COPIE_MS = 1500

    def __init__(self, parent=None):
        super().__init__(parent)
        self._categories = {}  # cle -> {"layout":, "lignes": [], "label_vide":}
        self._construire_interface()
        for categorie in _charger_toutes_les_categories():
            for phrase in categorie["phrases"]:
                self._ajouter_ligne(categorie["cle"], phrase["id"], phrase["texte"])
            self._rafraichir_etat_vide(categorie["cle"])
        self._rafraichir_composition()

    def _construire_interface(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(30, 30, 30, 30)
        layout_principal.setSpacing(14)

        titre = QLabel("Phrases types")
        titre.setObjectName("titre")
        layout_principal.addWidget(titre)

        sous_titre = QLabel(
            "Bibliothèque de phrases-modèles pour vos comptes-rendus d'observance, "
            "organisée par catégorie. Ajoutez, modifiez ou supprimez-en autant que "
            "nécessaire dans chaque catégorie ; le bouton « Copier » place une phrase "
            "seule dans le presse-papiers. Sauvegardée automatiquement sur cet ordinateur."
        )
        sous_titre.setObjectName("sousTitreApp")
        sous_titre.setWordWrap(True)
        layout_principal.addWidget(sous_titre)

        layout_principal.addWidget(self._construire_composeur())

        for cle, nom in CATEGORIES:
            layout_principal.addWidget(self._construire_section_categorie(cle, nom))

        layout_principal.addStretch()

        # Sauvegarde différée : on attend une courte pause dans la frappe avant
        # d'écrire sur le disque, même principe que pour les Notes.
        self._minuteur_sauvegarde = QTimer(self)
        self._minuteur_sauvegarde.setSingleShot(True)
        self._minuteur_sauvegarde.setInterval(DELAI_SAUVEGARDE_MS)
        self._minuteur_sauvegarde.timeout.connect(self._ecrire_sur_disque)

    def _construire_composeur(self) -> QFrame:
        cadre = QFrame()
        cadre.setObjectName("cadreComposeur")
        layout_composeur = QVBoxLayout(cadre)
        layout_composeur.setContentsMargins(16, 14, 16, 14)
        layout_composeur.setSpacing(10)

        titre_composeur = QLabel("Composer un commentaire")
        titre_composeur.setObjectName("titreCategoriePhrase")
        layout_composeur.addWidget(titre_composeur)

        sous_titre_composeur = QLabel(
            "Cochez « Inclure » sur les phrases voulues ci-dessous : elles s'assemblent "
            "ici, dans l'ordre des catégories. Les cases cochées et les valeurs saisies "
            "ne sont jamais sauvegardées sur le disque, contrairement à la bibliothèque."
        )
        sous_titre_composeur.setObjectName("sousTitreApp")
        sous_titre_composeur.setWordWrap(True)
        layout_composeur.addWidget(sous_titre_composeur)

        self.zone_composition = QPlainTextEdit()
        self.zone_composition.setObjectName("zoneNotes")
        self.zone_composition.setReadOnly(True)
        self.zone_composition.setPlaceholderText("Aucune phrase cochée pour l'instant.")
        self.zone_composition.setMinimumHeight(90)
        layout_composeur.addWidget(self.zone_composition)

        ligne_actions = QHBoxLayout()
        self.bouton_copier_composition = QPushButton("Copier le commentaire")
        self.bouton_copier_composition.setObjectName("boutonPrincipal")
        self.bouton_copier_composition.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_copier_composition.clicked.connect(self._copier_composition)
        ligne_actions.addWidget(self.bouton_copier_composition)

        self.label_statut_composition = QLabel("")
        self.label_statut_composition.setObjectName("statutSauvegarde")
        self.label_statut_composition.setWordWrap(True)
        ligne_actions.addWidget(self.label_statut_composition)
        ligne_actions.addStretch()

        self.bouton_reinitialiser_composition = QPushButton("Réinitialiser")
        self.bouton_reinitialiser_composition.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_reinitialiser_composition.clicked.connect(self._reinitialiser_composition)
        ligne_actions.addWidget(self.bouton_reinitialiser_composition)

        layout_composeur.addLayout(ligne_actions)

        self._minuteur_statut_composition = QTimer(self)
        self._minuteur_statut_composition.setSingleShot(True)
        self._minuteur_statut_composition.timeout.connect(lambda: self.label_statut_composition.setText(""))

        return cadre

    def _construire_section_categorie(self, cle: str, nom: str) -> QFrame:
        cadre = QFrame()
        layout_section = QVBoxLayout(cadre)
        layout_section.setContentsMargins(0, 0, 0, 0)
        layout_section.setSpacing(10)

        titre_section = QLabel(nom)
        titre_section.setObjectName("titreCategoriePhrase")
        layout_section.addWidget(titre_section)

        label_vide = QLabel("Aucune phrase dans cette catégorie pour l'instant.")
        label_vide.setObjectName("sousTitreApp")
        label_vide.setWordWrap(True)
        layout_section.addWidget(label_vide)

        layout_lignes = QVBoxLayout()
        layout_lignes.setSpacing(10)
        layout_section.addLayout(layout_lignes)

        bouton_ajouter = QPushButton(f"+ Ajouter dans « {nom} »")
        bouton_ajouter.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_ajouter.clicked.connect(lambda: self._ajouter_phrase(cle))
        layout_section.addWidget(bouton_ajouter)

        self._categories[cle] = {"layout": layout_lignes, "lignes": [], "label_vide": label_vide}
        return cadre

    def _ajouter_ligne(self, cle: str, id_phrase: str, texte: str):
        ligne = LignePhrase(id_phrase, texte)
        ligne.zone_texte.textChanged.connect(self._sur_texte_modifie)
        ligne.bouton_supprimer.clicked.connect(lambda: self._supprimer_phrase(cle, id_phrase))
        ligne.composerChanged.connect(self._rafraichir_composition)
        self._categories[cle]["lignes"].append(ligne)
        self._categories[cle]["layout"].addWidget(ligne)

    def _rafraichir_etat_vide(self, cle: str):
        info = self._categories[cle]
        info["label_vide"].setVisible(not info["lignes"])

    def _ajouter_phrase(self, cle: str):
        nouvel_id = str(uuid.uuid4())
        self._ajouter_ligne(cle, nouvel_id, "")
        self._rafraichir_etat_vide(cle)
        self._ecrire_sur_disque()
        self._categories[cle]["lignes"][-1].zone_texte.setFocus()

    def _supprimer_phrase(self, cle: str, id_phrase: str):
        lignes = self._categories[cle]["lignes"]
        ligne = next((l for l in lignes if l.id_phrase == id_phrase), None)
        if ligne is None:
            return
        if not demander_confirmation(self, "Supprimer la phrase",
                                     "Supprimer définitivement cette phrase-modèle ?"):
            return

        lignes.remove(ligne)
        self._categories[cle]["layout"].removeWidget(ligne)
        # hide() est immédiat, contrairement à deleteLater() dont la destruction réelle
        # est différée au prochain passage de la boucle d'événements (même piège que
        # pour la suppression d'un onglet de note).
        ligne.hide()
        ligne.deleteLater()
        self._rafraichir_etat_vide(cle)
        self._ecrire_sur_disque()
        self._rafraichir_composition()

    def _sur_texte_modifie(self):
        self.etatModifie.emit(True)
        self._minuteur_sauvegarde.start()

    def enregistrer_maintenant(self):
        """Écrit tout de suite une modification encore en attente (délai de 500ms),
        utilisé avant un export ou un import des données (voir main.py)."""
        self._minuteur_sauvegarde.stop()
        self._ecrire_sur_disque()

    def _ecrire_sur_disque(self):
        categories = []
        for cle, nom in CATEGORIES:
            phrases = [{"id": l.id_phrase, "texte": l.texte()} for l in self._categories[cle]["lignes"]]
            categories.append({"cle": cle, "nom": nom, "phrases": phrases})
        _sauvegarder_toutes_les_categories(categories)
        self.etatModifie.emit(False)

    def _rafraichir_composition(self):
        lignes_composees = []
        for cle, _nom in CATEGORIES:
            for ligne in self._categories[cle]["lignes"]:
                if ligne.est_incluse():
                    texte = ligne.texte_compose()
                    if texte:
                        lignes_composees.append(texte)
        self.zone_composition.setPlainText("\n".join(lignes_composees))

    def _copier_composition(self):
        texte = self.zone_composition.toPlainText()
        if not texte:
            return
        QApplication.clipboard().setText(texte)
        self.label_statut_composition.setText("Copié !")
        self._minuteur_statut_composition.start(self.DELAI_STATUT_COPIE_MS)

    def recevoir_valeurs_compteur(self, valeurs: dict) -> int:
        """Reçoit les résultats du Compteur d'observance : chaque phrase qui utilise un
        de leurs espaces réservés est remplie et cochée dans le composeur. Si aucune
        phrase de la bibliothèque ne les utilise, une phrase par défaut
        (`PHRASE_COMPTEUR_PAR_DEFAUT`) est d'abord ajoutée dans « Déroulement du
        traitement ». Les valeurs restent en mémoire uniquement. Renvoie le nombre de
        phrases remplies."""
        toutes_les_lignes = [l for cle, _nom in CATEGORIES for l in self._categories[cle]["lignes"]]
        if not any(phrase_utilise_valeurs(l.texte(), valeurs) for l in toutes_les_lignes):
            self._ajouter_ligne(CATEGORIE_PHRASE_COMPTEUR, str(uuid.uuid4()), PHRASE_COMPTEUR_PAR_DEFAUT)
            self._rafraichir_etat_vide(CATEGORIE_PHRASE_COMPTEUR)
            self._ecrire_sur_disque()
            toutes_les_lignes = [l for cle, _nom in CATEGORIES for l in self._categories[cle]["lignes"]]

        nb_remplies = sum(1 for l in toutes_les_lignes if l.remplir_valeurs(valeurs))
        self._rafraichir_composition()
        # Texte court : il partage sa ligne avec deux boutons, et un libellé long
        # forcerait un défilement horizontal à la largeur minimale de la fenêtre.
        # (« ✓ Compteur reçu » débordait déjà de 11 px à 560 px de large : mesuré.)
        self.label_statut_composition.setText("✓ Reçu")
        self._minuteur_statut_composition.start(4000)
        return nb_remplies

    def _reinitialiser_composition(self):
        for cle, _nom in CATEGORIES:
            for ligne in self._categories[cle]["lignes"]:
                ligne.reinitialiser_selection()
        self._rafraichir_composition()
