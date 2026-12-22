"""
Widget "Nom docs" : aide-mémoire pour nommer les photos de documents prises au
domicile des patients. La liste DOCUMENTS ci-dessous est un EXEMPLE : à adapter
aux règles de nommage de chaque structure.

Règle d'assemblage du nom de fichier :
- le préfixe se termine par "_" et se colle au nom, sans espace ("ORD_DUPONT MARIE") ;
- avec une année, elle suit le préfixe, puis un espace ("MUT_2026 DUPONT MARIE") ;
- "NOM PRENOM JJ MM AAAA" ajoute la date choisie.

Le nom et la date saisis ne sont JAMAIS écrits sur le disque : ils vivent
uniquement en mémoire et sont perdus à la fermeture de l'application.
"""
import re
from datetime import date, datetime

from PyQt6.QtCore import QDate, Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QDateEdit,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.utilitaires_style import habiller_calendrier, libelle_champ

# Nom de patient purement fictif utilisé pour illustrer chaque exemple.
NOM_PATIENT_EXEMPLE = "DUPONT MARIE"

DELAI_STATUT_COPIE_MS = 1500

# Liste d'exemple, à adapter.
# "motif" vaut soit "nom" (NOM PRENOM) soit "nom_date" (NOM PRENOM JJ MM AAAA).
DOCUMENTS = [
    {"prefixe": "ORD_", "a_annee": False, "motif": "nom", "type_document": "Ordonnance", "dossier": "Dossier médical"},
    {"prefixe": "MUT_", "a_annee": True, "motif": "nom", "type_document": "Carte de mutuelle", "dossier": "Dossier administratif"},
    {"prefixe": "REL_", "a_annee": False, "motif": "nom_date", "type_document": "Relevé d'utilisation", "dossier": "Suivi"},
    {"prefixe": "CTR_", "a_annee": False, "motif": "nom", "type_document": "Contrat signé", "dossier": "Dossier administratif"},
    {"prefixe": "PHO_", "a_annee": False, "motif": "nom_date", "type_document": "Photo de l'appareil", "dossier": "Matériel"},
]


# Caractères interdits dans un nom de fichier Windows, retirés de la saisie.
CARACTERES_INTERDITS = re.compile(r'[\\/:*?"<>|]')


def normaliser_nom_patient(texte: str) -> str:
    """Met le nom/prénom saisi au propre : majuscules, caractères interdits dans
    un nom de fichier Windows retirés, espaces multiples réduits à un seul."""
    texte = CARACTERES_INTERDITS.sub("", texte)
    return " ".join(texte.split()).upper()


def nom_fichier(doc: dict, nom_patient: str, jour: date) -> str:
    """Nom de fichier final pour ce type de document, ce patient et cette date.
    Fonction pure : même règle d'assemblage que le modèle (voir en tête de fichier)."""
    identification = normaliser_nom_patient(nom_patient)
    if doc["motif"] == "nom_date":
        identification = f"{identification} {jour.day:02d} {jour.month:02d} {jour.year}"
    if doc["a_annee"]:
        return f"{doc['prefixe']}{jour.year} {identification}"
    return f"{doc['prefixe']}{identification}"


def modele_nom_fichier(doc: dict) -> str:
    """Motif générique avec espaces réservés (NOM PRENOM, AAAA, JJ MM)."""
    motif_texte = "NOM PRENOM JJ MM AAAA" if doc["motif"] == "nom_date" else "NOM PRENOM"
    if doc["a_annee"]:
        return f"{doc['prefixe']}AAAA {motif_texte}"
    return f"{doc['prefixe']}{motif_texte}"


def exemple_nom_fichier(doc: dict, aujourdhui: datetime | None = None) -> str:
    """Exemple concret et à jour (année/date du jour), avec un nom de patient fictif."""
    return nom_fichier(doc, NOM_PATIENT_EXEMPLE, aujourdhui or datetime.now())


class CarteDocument(QFrame):
    """Une carte par type de document : affiche le modèle générique tant qu'aucun
    patient n'est saisi, sinon le nom de fichier final, avec un bouton pour le copier."""

    def __init__(self, doc: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("cadrePhrase")
        self._doc = doc
        self._texte_a_copier = modele_nom_fichier(doc)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(2)

        ligne_titre = QHBoxLayout()
        ligne_titre.setSpacing(6)
        titre = QLabel(doc["type_document"])
        titre.setWordWrap(True)
        titre.setStyleSheet("font-size: 13px; font-weight: 700; color: #F1F5F9;")
        ligne_titre.addWidget(titre, stretch=1)
        if doc["dossier"]:
            dossier = QLabel(doc["dossier"])
            dossier.setWordWrap(False)
            dossier.setAlignment(Qt.AlignmentFlag.AlignRight)
            dossier.setStyleSheet("color: #A0AEC0; font-size: 10px;")
            ligne_titre.addWidget(dossier)
        layout.addLayout(ligne_titre)

        ligne_bas = QHBoxLayout()
        ligne_bas.setSpacing(8)

        self.label_nom = QLabel()
        self.label_nom.setWordWrap(True)
        self.label_nom.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ligne_bas.addWidget(self.label_nom, stretch=1)

        self.bouton_copier = QPushButton("Copier")
        self.bouton_copier.setObjectName("boutonCopierPhrase")
        self.bouton_copier.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_copier.clicked.connect(self._copier)
        ligne_bas.addWidget(self.bouton_copier, alignment=Qt.AlignmentFlag.AlignVCenter)

        layout.addLayout(ligne_bas)
        self.mettre_a_jour("", date.today())

    def mettre_a_jour(self, nom_patient: str, jour: date):
        """Affiche le nom final si un patient est saisi, sinon le modèle générique.
        Le nom final passe en orange (couleur d'accent) pour bien le distinguer du modèle."""
        style_base = "font-family: Consolas, monospace; font-size: 15px; font-weight: 700;"
        if normaliser_nom_patient(nom_patient):
            self._texte_a_copier = nom_fichier(self._doc, nom_patient, jour)
            self.label_nom.setText(self._texte_a_copier)
            self.label_nom.setStyleSheet(style_base + " color: #FF7B10;")
        else:
            self._texte_a_copier = modele_nom_fichier(self._doc)
            self.label_nom.setText(f"Modèle : {self._texte_a_copier}")
            self.label_nom.setStyleSheet(style_base)

    def _copier(self):
        QApplication.clipboard().setText(self._texte_a_copier)
        self.bouton_copier.setText("Copié !")
        QTimer.singleShot(DELAI_STATUT_COPIE_MS, lambda: self.bouton_copier.setText("Copier"))


class NomsDocumentsWidget(QWidget):
    """Aide-mémoire figé (non éditable, non sauvegardé) pour le nommage des captures
    de documents patients, à côté de l'onglet Notes."""

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(8)

        titre = QLabel("Nommer les documents récupérés chez le patient")
        titre.setObjectName("titre")
        titre.setWordWrap(True)
        layout.addWidget(titre)

        explication = QLabel(
            "Saisissez le NOM PRÉNOM du patient et la date du document : chaque carte "
            "affiche alors le nom de fichier prêt à copier (majuscules et date ajoutées "
            "automatiquement). Ces informations ne sont jamais enregistrées sur le disque."
        )
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #A0AEC0; font-size: 12px;")
        layout.addWidget(explication)

        # Saisie du patient et de la date (en mémoire seulement, jamais sauvegardée)
        formulaire = QFormLayout()
        formulaire.setSpacing(8)

        self.champ_nom = QLineEdit()
        self.champ_nom.setPlaceholderText("Ex : DUPONT MARIE")
        self.champ_nom.setClearButtonEnabled(True)
        self.champ_nom.textChanged.connect(self._rafraichir_cartes)

        self.champ_date = QDateEdit()
        self.champ_date.setCalendarPopup(True)
        self.champ_date.setDisplayFormat("dd/MM/yyyy")
        habiller_calendrier(self.champ_date)
        self.champ_date.setDate(QDate.currentDate())
        self.champ_date.dateChanged.connect(self._rafraichir_cartes)

        def _ajouter_ligne(texte_libelle: str, champ):
            formulaire.addRow(libelle_champ(texte_libelle), champ)

        _ajouter_ligne("NOM PRÉNOM du patient :", self.champ_nom)
        _ajouter_ligne("Date du document :", self.champ_date)
        layout.addLayout(formulaire)

        ligne_effacer = QHBoxLayout()
        ligne_effacer.addStretch()
        bouton_effacer = QPushButton("Effacer")
        bouton_effacer.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_effacer.clicked.connect(self._effacer)
        ligne_effacer.addWidget(bouton_effacer)
        layout.addLayout(ligne_effacer)

        self._cartes = [CarteDocument(doc) for doc in DOCUMENTS]
        for carte in self._cartes:
            layout.addWidget(carte)

        layout.addStretch()

    def _rafraichir_cartes(self, *_):
        """Recalcule le nom affiché sur chaque carte à chaque frappe ou changement de date."""
        jour = self.champ_date.date().toPyDate()
        for carte in self._cartes:
            carte.mettre_a_jour(self.champ_nom.text(), jour)

    def _effacer(self):
        """Vide le nom du patient et remet la date du jour (patient suivant)."""
        self.champ_nom.clear()
        self.champ_date.setDate(QDate.currentDate())
        self.champ_nom.setFocus()
