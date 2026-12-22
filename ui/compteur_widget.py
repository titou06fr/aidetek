"""
Widget du calculateur de compteur d'observance.

Après un calcul réussi, le bouton « Envoyer vers Phrases types » transmet les
résultats à l'onglet Phrases types (voir `valeurs_pour_phrases`) : ils remplissent
automatiquement les espaces réservés du même nom ({heures_jour}, {jours}...) dans le
composeur. Rien n'est écrit sur le disque (valeurs liées à un patient précis).
"""
from datetime import date

from PyQt6.QtCore import QDate, Qt, pyqtSignal
from PyQt6.QtGui import QDoubleValidator
from PyQt6.QtWidgets import (
    QDateEdit,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ui.utilitaires_style import habiller_calendrier, libelle_champ


class ErreurValidation(Exception):
    """Levée quand les valeurs saisies pour le calcul d'observance sont incohérentes."""


def valider_et_calculer_observance(
    compteur1: float,
    compteur2: float,
    jours_calendaires: int,
    jours_hospitalisation: int,
) -> dict:
    """Valide les valeurs saisies puis calcule les indicateurs d'observance. Fonction pure
    (pas de dépendance à Qt) pour être testable indépendamment de l'interface. Lève
    ErreurValidation avec un message explicite si une valeur est incohérente."""
    if compteur1 < 0 or compteur2 < 0:
        raise ErreurValidation("Les valeurs saisies ne peuvent pas être négatives.")
    if compteur2 <= compteur1:
        raise ErreurValidation("La valeur du compteur à la date 2 doit être supérieure à celle de la date 1.")
    if jours_calendaires <= 0:
        raise ErreurValidation("La date 2 doit être postérieure à la date 1.")
    if jours_hospitalisation > jours_calendaires:
        raise ErreurValidation(
            "Le nombre de jours d'hospitalisation ne peut pas dépasser le nombre de jours calendaires."
        )

    heures_totales = compteur2 - compteur1
    jours_effectifs = jours_calendaires - jours_hospitalisation
    heures_par_jour_reelles = heures_totales / jours_effectifs if jours_effectifs > 0 else 0.0

    return {
        "heures_totales": heures_totales,
        "jours_effectifs": jours_effectifs,
        "heures_par_jour_reelles": heures_par_jour_reelles,
    }


def _format_decimal(valeur: float) -> str:
    """Nombre à une décimale, avec une virgule (format français pour un courrier)."""
    return f"{valeur:.1f}".replace(".", ",")


def valeurs_pour_phrases(resultats: dict, jours_calendaires: int, date1: date, date2: date) -> dict:
    """Valeurs transmises à l'onglet Phrases types, par nom d'espace réservé. Fonction
    pure, testable sans Qt. Les noms sont ceux à écrire entre accolades dans une phrase
    (ex : « {heures_jour} h/jour sur {jours} jours »)."""
    return {
        "heures_jour": _format_decimal(resultats["heures_par_jour_reelles"]),
        "heures_totales": _format_decimal(resultats["heures_totales"]),
        "jours": str(resultats["jours_effectifs"]),
        "jours_calendaires": str(jours_calendaires),
        "date1": date1.strftime("%d/%m/%Y"),
        "date2": date2.strftime("%d/%m/%Y"),
    }


class CompteurWidget(QWidget):
    """Onglet permettant de calculer l'observance à partir de deux relevés de compteur."""

    # Émis au clic sur « Envoyer vers Phrases types », avec le dictionnaire de
    # `valeurs_pour_phrases` ; la fenêtre principale le relaie à PhrasesWidget.
    envoyerVersPhrases = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dernieres_valeurs = None  # valeurs du dernier calcul réussi (mémoire seulement)
        self._construire_interface()

    def _construire_interface(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(30, 30, 30, 30)
        layout_principal.setSpacing(16)

        titre = QLabel("Calculateur de compteur d'observance")
        titre.setObjectName("titre")
        layout_principal.addWidget(titre)

        formulaire = QFormLayout()
        formulaire.setSpacing(12)

        self.champ_compteur1 = QLineEdit()
        self.champ_compteur1.setPlaceholderText("Ex : 1200.5")
        self.champ_compteur1.setValidator(QDoubleValidator(0.0, 1_000_000.0, 2))

        self.champ_date1 = QDateEdit()
        self.champ_date1.setCalendarPopup(True)
        self.champ_date1.setDisplayFormat("dd/MM/yyyy")
        self.champ_date1.setDate(QDate.currentDate().addMonths(-1))

        self.champ_compteur2 = QLineEdit()
        self.champ_compteur2.setPlaceholderText("Ex : 1450.0")
        self.champ_compteur2.setValidator(QDoubleValidator(0.0, 1_000_000.0, 2))

        self.champ_date2 = QDateEdit()
        self.champ_date2.setCalendarPopup(True)
        self.champ_date2.setDisplayFormat("dd/MM/yyyy")
        self.champ_date2.setDate(QDate.currentDate())

        self.champ_jours_hospitalisation = QSpinBox()
        self.champ_jours_hospitalisation.setRange(0, 3650)
        self.champ_jours_hospitalisation.setValue(0)
        self.champ_jours_hospitalisation.setSuffix(" jour(s)")

        for champ_date in (self.champ_date1, self.champ_date2):
            habiller_calendrier(champ_date)

        def _ajouter_ligne(texte_libelle: str, champ):
            formulaire.addRow(libelle_champ(texte_libelle), champ)

        _ajouter_ligne("Valeur compteur - Date 1 :", self.champ_compteur1)
        _ajouter_ligne("Date 1 :", self.champ_date1)
        _ajouter_ligne("Valeur compteur - Date 2 :", self.champ_compteur2)
        _ajouter_ligne("Date 2 :", self.champ_date2)
        _ajouter_ligne("Jours d'hospitalisation à déduire (optionnel) :", self.champ_jours_hospitalisation)

        layout_principal.addLayout(formulaire)

        # Bouton de calcul
        bouton_calculer_layout = QHBoxLayout()
        self.bouton_calculer = QPushButton("Calculer")
        self.bouton_calculer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_calculer.setObjectName("boutonPrincipal")
        self.bouton_calculer.clicked.connect(self._calculer)
        bouton_calculer_layout.addStretch()
        bouton_calculer_layout.addWidget(self.bouton_calculer)
        bouton_calculer_layout.addStretch()
        layout_principal.addLayout(bouton_calculer_layout)

        # Message d'erreur
        self.label_erreur = QLabel("")
        self.label_erreur.setObjectName("erreur")
        self.label_erreur.setWordWrap(True)
        layout_principal.addWidget(self.label_erreur)

        # Zone de résultats
        self.cadre_resultat = QFrame()
        self.cadre_resultat.setObjectName("cadreResultat")
        grille_resultats = QGridLayout(self.cadre_resultat)
        grille_resultats.setSpacing(10)

        self.label_heures_totales = QLabel("--")
        self.label_jours_calendaires = QLabel("--")
        self.label_jours_effectifs = QLabel("--")
        self.label_heures_par_jour_reelles = QLabel("--")

        def _libelle_resultat(texte: str) -> QLabel:
            libelle = QLabel(texte)
            libelle.setWordWrap(True)
            return libelle

        grille_resultats.addWidget(_libelle_resultat("Heures totales d'utilisation :"), 0, 0)
        grille_resultats.addWidget(self.label_heures_totales, 0, 1)
        grille_resultats.addWidget(_libelle_resultat("Jours calendaires entre les relevés :"), 1, 0)
        grille_resultats.addWidget(self.label_jours_calendaires, 1, 1)
        grille_resultats.addWidget(_libelle_resultat("Jours effectifs (hospitalisation déduite) :"), 2, 0)
        grille_resultats.addWidget(self.label_jours_effectifs, 2, 1)
        grille_resultats.addWidget(_libelle_resultat("Heures d'utilisation réelles / jour :"), 3, 0)
        grille_resultats.addWidget(self.label_heures_par_jour_reelles, 3, 1)
        grille_resultats.setColumnStretch(0, 3)
        grille_resultats.setColumnStretch(1, 2)

        layout_principal.addWidget(self.cadre_resultat)

        # Envoi des résultats vers le composeur de Phrases types (actif après un calcul)
        ligne_envoi = QHBoxLayout()
        ligne_envoi.addStretch()
        self.bouton_envoyer = QPushButton("Envoyer vers Phrases types")
        self.bouton_envoyer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_envoyer.setObjectName("boutonPrincipal")
        self.bouton_envoyer.setToolTip(
            "Remplit les espaces réservés {heures_jour}, {heures_totales}, {jours}, "
            "{jours_calendaires}, {date1} et {date2} dans le composeur de Phrases types."
        )
        self.bouton_envoyer.setEnabled(False)
        self.bouton_envoyer.clicked.connect(self._envoyer)
        ligne_envoi.addWidget(self.bouton_envoyer)
        ligne_envoi.addStretch()
        layout_principal.addLayout(ligne_envoi)

        layout_principal.addStretch()

        # Bouton de réinitialisation
        bouton_reset_layout = QHBoxLayout()
        bouton_reset_layout.addStretch()
        self.bouton_reset = QPushButton("Réinitialiser")
        self.bouton_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_reset.clicked.connect(self._reinitialiser)
        bouton_reset_layout.addWidget(self.bouton_reset)
        layout_principal.addLayout(bouton_reset_layout)

    def _calculer(self):
        """Valide les champs puis calcule les indicateurs d'observance."""
        self.label_erreur.setText("")

        texte_compteur1 = self.champ_compteur1.text().replace(",", ".").strip()
        texte_compteur2 = self.champ_compteur2.text().replace(",", ".").strip()

        if not texte_compteur1 or not texte_compteur2:
            self._afficher_erreur("Veuillez remplir tous les champs obligatoires.")
            return

        try:
            compteur1 = float(texte_compteur1)
            compteur2 = float(texte_compteur2)
        except ValueError:
            self._afficher_erreur("Les valeurs de compteur doivent être numériques.")
            return

        date1 = self.champ_date1.date()
        date2 = self.champ_date2.date()
        jours_calendaires = date1.daysTo(date2)
        jours_hospitalisation = self.champ_jours_hospitalisation.value()

        try:
            resultats = valider_et_calculer_observance(
                compteur1, compteur2, jours_calendaires, jours_hospitalisation
            )
        except ErreurValidation as erreur:
            self._afficher_erreur(str(erreur))
            return

        self.label_heures_totales.setText(f"{resultats['heures_totales']:.1f} h")
        self.label_jours_calendaires.setText(f"{jours_calendaires} jour(s)")
        self.label_jours_effectifs.setText(f"{resultats['jours_effectifs']} jour(s)")
        self.label_heures_par_jour_reelles.setText(f"{resultats['heures_par_jour_reelles']:.1f} h/jour")

        self._dernieres_valeurs = valeurs_pour_phrases(
            resultats, jours_calendaires, date1.toPyDate(), date2.toPyDate()
        )
        self.bouton_envoyer.setEnabled(True)

    def _envoyer(self):
        if self._dernieres_valeurs:
            self.envoyerVersPhrases.emit(dict(self._dernieres_valeurs))

    def _vider_resultats(self):
        """Remet tous les libellés de résultat à « -- » et désactive l'envoi."""
        self._dernieres_valeurs = None
        self.bouton_envoyer.setEnabled(False)
        self.label_heures_totales.setText("--")
        self.label_jours_calendaires.setText("--")
        self.label_jours_effectifs.setText("--")
        self.label_heures_par_jour_reelles.setText("--")

    def _afficher_erreur(self, message: str):
        """Affiche un message d'erreur et réinitialise la zone de résultats."""
        self.label_erreur.setText(message)
        self._vider_resultats()

    def _reinitialiser(self):
        """Réinitialise tous les champs et résultats du module compteur."""
        self.champ_compteur1.clear()
        self.champ_compteur2.clear()
        self.champ_date1.setDate(QDate.currentDate().addMonths(-1))
        self.champ_date2.setDate(QDate.currentDate())
        self.champ_jours_hospitalisation.setValue(0)
        self.label_erreur.setText("")
        self._vider_resultats()
