"""
Widget du calculateur d'IMC (Indice de Masse Corporelle).
"""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QDoubleValidator
from PyQt6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.utilitaires_style import appliquer_categorie_style, libelle_champ


class IMCWidget(QWidget):
    """Onglet permettant de calculer l'IMC à partir du poids et de la taille."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._construire_interface()

    def _construire_interface(self):
        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(30, 30, 30, 30)
        layout_principal.setSpacing(20)

        titre = QLabel("Calculateur d'IMC")
        titre.setObjectName("titre")
        layout_principal.addWidget(titre)

        # Formulaire de saisie
        formulaire = QFormLayout()
        formulaire.setSpacing(12)

        self.champ_poids = QLineEdit()
        self.champ_poids.setPlaceholderText("Ex : 70.5")
        self.champ_poids.setValidator(QDoubleValidator(0.01, 500.0, 2))

        self.champ_taille = QLineEdit()
        self.champ_taille.setPlaceholderText("Ex : 175")
        self.champ_taille.setValidator(QDoubleValidator(0.01, 300.0, 2))

        formulaire.addRow(libelle_champ("Poids (kg) :"), self.champ_poids)
        formulaire.addRow(libelle_champ("Taille (cm) :"), self.champ_taille)
        layout_principal.addLayout(formulaire)

        # Calcul automatique à chaque modification d'un champ
        self.champ_poids.textChanged.connect(self._calculer_imc)
        self.champ_taille.textChanged.connect(self._calculer_imc)

        # Zone de résultat
        self.cadre_resultat = QFrame()
        self.cadre_resultat.setObjectName("cadreResultat")
        layout_resultat = QVBoxLayout(self.cadre_resultat)

        self.label_valeur_imc = QLabel("--")
        self.label_valeur_imc.setObjectName("valeurImc")
        self.label_valeur_imc.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.label_categorie = QLabel("Saisissez votre poids et votre taille")
        self.label_categorie.setObjectName("categorieImc")
        self.label_categorie.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_categorie.setWordWrap(True)

        layout_resultat.addWidget(self.label_valeur_imc)
        layout_resultat.addWidget(self.label_categorie)
        layout_principal.addWidget(self.cadre_resultat)

        # Message d'erreur
        self.label_erreur = QLabel("")
        self.label_erreur.setObjectName("erreur")
        self.label_erreur.setWordWrap(True)
        layout_principal.addWidget(self.label_erreur)

        layout_principal.addStretch()

        # Bouton de réinitialisation
        bouton_layout = QHBoxLayout()
        bouton_layout.addStretch()
        self.bouton_reset = QPushButton("Réinitialiser")
        self.bouton_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_reset.clicked.connect(self._reinitialiser)
        bouton_layout.addWidget(self.bouton_reset)
        layout_principal.addLayout(bouton_layout)

    def _calculer_imc(self):
        """Calcule l'IMC automatiquement dès que les deux champs sont valides."""
        texte_poids = self.champ_poids.text().replace(",", ".").strip()
        texte_taille = self.champ_taille.text().replace(",", ".").strip()

        self.label_erreur.setText("")

        if not texte_poids or not texte_taille:
            self.label_valeur_imc.setText("--")
            self.label_categorie.setText("Saisissez votre poids et votre taille")
            self.label_categorie.setStyleSheet("")
            appliquer_categorie_style(self.cadre_resultat, "")
            return

        try:
            poids = float(texte_poids)
            taille_cm = float(texte_taille)

            if poids <= 0 or taille_cm <= 0:
                raise ValueError("Le poids et la taille doivent être des valeurs positives.")

            taille_m = taille_cm / 100
            imc = poids / (taille_m ** 2)

            categorie, couleur, couleur_texte = self._determiner_categorie(imc)

            self.label_valeur_imc.setText(f"IMC : {imc:.1f}")
            self.label_categorie.setText(categorie)
            self.label_categorie.setStyleSheet(f"color: {couleur_texte}; background: transparent;")
            appliquer_categorie_style(self.cadre_resultat, couleur)

        except ValueError:
            self.label_valeur_imc.setText("--")
            self.label_categorie.setText("")
            self.label_categorie.setStyleSheet("")
            self.label_erreur.setText("Veuillez saisir des valeurs numériques positives.")
            appliquer_categorie_style(self.cadre_resultat, "")

    @staticmethod
    def _determiner_categorie(imc: float):
        """Retourne la catégorie de corpulence, le nom de style et la couleur de texte selon l'IMC."""
        if imc < 18.5:
            return "Insuffisance pondérale", "info", "#BFDBFE"
        elif imc < 25:
            return "Poids normal", "succes", "#4ADE80"
        elif imc < 30:
            return "Surpoids", "attention", "#FBBF24"
        elif imc < 35:
            return "Obésité classe I", "alerte", "#FB923C"
        elif imc < 40:
            return "Obésité classe II", "danger", "#F87171"
        else:
            return "Obésité classe III", "danger", "#F87171"

    def _reinitialiser(self):
        """Réinitialise tous les champs et résultats du module IMC."""
        self.champ_poids.clear()
        self.champ_taille.clear()
        self.label_erreur.setText("")
