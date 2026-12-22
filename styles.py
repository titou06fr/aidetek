"""
Feuille de style (QSS) de l'application.

Palette reprise du site korben.info. Le site applique par défaut son thème
sombre (classe "force-dark" ajoutée au chargement selon la préférence système/
locale) : fond bleu marine très foncé, texte clair, accent orange, bloc "info"
bleu — valeurs extraites de son CSS. Les couleurs qui viennent d'images du site
ne sont pas concernées (l'appli n'affiche aucune image). Les points de fenêtre
façon macOS (fermer/réduire/agrandir) et le rouge/bleu du correcteur
orthographique/grammatical restent des conventions universelles, volontairement
non recolorées.
"""

PALETTE = {
    # Fond de la carte principale : bleu marine très foncé -> légèrement plus
    # clair, comme le fond de page et le fond de carte du site en thème sombre
    # (la carte est la fenêtre elle-même).
    "degrade_carte": (
        "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0F172A, stop:1 #1E293B)"
    ),
    "verre": "#1E293B",
    "verre_bordure": "#334155",
    "verre_clair": "#243447",
    "verre_champ": "#0F172A",
    "accent_degrade": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #C75100, stop:1 #FF7B10)",
    "accent_degrade_survol": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #E66700, stop:1 #FF9142)",
    "accent_degrade_presse": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #9A3412, stop:1 #C75100)",
    "accent_uni": "#FF7B10",
    # Texte sombre utilisé sur les fonds orange (boutons, onglets actifs...) :
    # le site utilise lui aussi un texte foncé (pas blanc) sur son orange en thème sombre.
    "accent_texte": "#111827",
    "titre": "#F1F5F9",
    "texte": "#CBD5E1",
    "texte_att": "#A0AEC0",
    "texte_discret": "#8B949E",
    "erreur": "#F87171",
    "point_fermer": "#FF5F57",
    "point_reduire": "#FEBC2E",
    "point_agrandir": "#28C840",
}

FEUILLE_DE_STYLE = f"""
QWidget {{
    background: transparent;
    color: {PALETTE['texte']};
    font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif;
    font-size: 13px;
}}

#fondApp {{
    background: transparent;
}}

QFrame#cartePrincipale {{
    background: {PALETTE['degrade_carte']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 26px;
}}

QPushButton#pointFermer, QPushButton#pointReduire, QPushButton#pointAgrandir {{
    border-radius: 7px;
    border: none;
    font-weight: 800;
    font-size: 11px;
    padding: 0px;
    color: transparent;
}}

QPushButton#pointFermer {{
    background-color: {PALETTE['point_fermer']};
}}

QPushButton#pointReduire {{
    background-color: {PALETTE['point_reduire']};
}}

QPushButton#pointAgrandir {{
    background-color: {PALETTE['point_agrandir']};
}}

QPushButton#pointFermer:hover, QPushButton#pointReduire:hover, QPushButton#pointAgrandir:hover {{
    color: rgba(0, 0, 0, 150);
}}

QPushButton#boutonEpingle {{
    background: transparent;
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 10px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
    color: {PALETTE['texte_att']};
}}

QPushButton#boutonEpingle:hover {{
    background-color: rgba(255, 255, 255, 20);
}}

QPushButton#boutonEpingle:checked {{
    background: {PALETTE['accent_degrade']};
    border: none;
    color: {PALETTE['accent_texte']};
}}

QPushButton#boutonEpingle:checked:hover {{
    background: {PALETTE['accent_degrade_survol']};
}}

QSizeGrip {{
    background: transparent;
    width: 16px;
    height: 16px;
}}

QLabel#enteteApp {{
    font-size: 23px;
    font-weight: 800;
    color: {PALETTE['titre']};
    padding-bottom: 2px;
}}

QLabel#sousTitreApp {{
    font-size: 12px;
    font-weight: 500;
    color: {PALETTE['texte_att']};
    padding-bottom: 6px;
}}

QPushButton#segment {{
    background: transparent;
    border: none;
    border-radius: 13px;
    padding: 6px 10px;
    font-size: 12px;
    color: {PALETTE['texte']};
    font-weight: 600;
}}

QPushButton#segment:hover {{
    background-color: rgba(255, 255, 255, 20);
}}

QPushButton#segment:checked {{
    background: {PALETTE['accent_degrade']};
    color: {PALETTE['accent_texte']};
}}

QPushButton#segment:checked:hover {{
    background: {PALETTE['accent_degrade_survol']};
}}

/* Place d'arrivée d'un bouton du menu pendant qu'on le fait glisser */
QPushButton#segment[deplace="true"],
QPushButton#segment[deplace="true"]:hover,
QPushButton#segment[deplace="true"]:checked,
QPushButton#segment[deplace="true"]:checked:hover {{
    background: transparent;
    border: 1px dashed {PALETTE['accent_uni']};
    padding: 5px 9px;  /* compense la bordure : le menu ne change pas de taille */
    color: transparent;
}}

/* Image du bouton qui suit la souris pendant le déplacement */
QLabel#segmentFantome {{
    background-color: {PALETTE['verre_clair']};
    border: 1px solid {PALETTE['accent_uni']};
    border-radius: 13px;
}}

QPushButton#ongletNote {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 6px 14px;
    color: {PALETTE['texte_att']};
    font-weight: 600;
}}

QPushButton#ongletNote:hover {{
    background-color: rgba(255, 255, 255, 20);
}}

QPushButton#ongletNote[actif="true"] {{
    background: {PALETTE['accent_degrade']};
    color: {PALETTE['accent_texte']};
}}

QPushButton#ongletNote[actif="true"]:hover {{
    background: {PALETTE['accent_degrade_survol']};
}}

QPushButton#boutonAjouterNote {{
    background-color: {PALETTE['verre']};
    border: 1px solid {PALETTE['verre_bordure']};
    color: {PALETTE['accent_uni']};
    border-radius: 15px;
    font-weight: 800;
    font-size: 16px;
    padding: 0px;
}}

QPushButton#boutonAjouterNote:hover {{
    background-color: {PALETTE['verre_clair']};
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QScrollBar:vertical {{
    background-color: transparent;
    width: 12px;
    border-radius: 6px;
    margin: 0px;
}}

QScrollBar::handle:vertical {{
    background-color: rgba(255, 123, 16, 130);
    border-radius: 6px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: rgba(255, 123, 16, 190);
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background-color: transparent;
    height: 10px;
    margin: 0px;
}}

QScrollBar::handle:horizontal {{
    background-color: rgba(255, 123, 16, 130);
    border-radius: 3px;
    min-width: 24px;
    margin: 2px 0px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: rgba(255, 123, 16, 190);
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

/* Sans cette règle, Qt dessine une trame de points gris dans le rail */
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}

QLabel#titre {{
    font-size: 19px;
    font-weight: 700;
    color: {PALETTE['titre']};
    padding-bottom: 4px;
    background: transparent;
}}

QLabel#erreur {{
    color: {PALETTE['erreur']};
    font-weight: 600;
    background: transparent;
}}

QLineEdit, QDateEdit, QSpinBox {{
    background-color: {PALETTE['verre_champ']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 12px;
    padding: 7px 12px;
    min-height: 22px;
    selection-background-color: {PALETTE['accent_uni']};
    selection-color: {PALETTE['accent_texte']};
}}

QLineEdit:focus, QDateEdit:focus, QSpinBox:focus {{
    border: 2px solid {PALETTE['accent_uni']};
    padding: 6px 11px;
}}

/* Champ de texte interne de ces deux widgets : ne pas lui appliquer une seconde fois le
   cadre et les marges de QLineEdit (champs plus hauts et texte décalé) */
QDateEdit QLineEdit, QSpinBox QLineEdit, QDateEdit QLineEdit:focus, QSpinBox QLineEdit:focus {{
    background: transparent;
    border: none;
    border-radius: 0px;
    padding: 0px;
    min-height: 0px;
}}

/* Ces widgets ajoutent leurs propres marges internes : moins de marge ici pour la même
   taille et le même alignement qu'un QLineEdit */
QDateEdit, QSpinBox {{
    padding: 5px 8px;
}}

QDateEdit:focus, QSpinBox:focus {{
    padding: 4px 7px;
}}

QDateEdit::drop-down, QSpinBox::up-button, QSpinBox::down-button {{
    border: none;
    width: 18px;
}}

QCalendarWidget {{
    background-color: {PALETTE['verre']};
    color: {PALETTE['texte']};
}}

QCalendarWidget QWidget {{
    background-color: {PALETTE['verre']};
    color: {PALETTE['texte']};
}}

QCalendarWidget QToolButton {{
    background-color: transparent;
    color: {PALETTE['texte']};
}}

QCalendarWidget QToolButton::menu-indicator {{
    image: none;  /* la flèche recouvrait le nom du mois */
}}

QCalendarWidget QMenu {{
    background-color: {PALETTE['verre']};
    color: {PALETTE['texte']};
}}

QCalendarWidget QSpinBox {{
    background-color: {PALETTE['verre_champ']};
    color: {PALETTE['texte']};
}}

QCalendarWidget QAbstractItemView:enabled {{
    background-color: {PALETTE['verre']};
    color: {PALETTE['texte']};
    selection-background-color: {PALETTE['accent_uni']};
    selection-color: {PALETTE['accent_texte']};
}}

QCalendarWidget QAbstractItemView::item:selected {{
    background-color: {PALETTE['accent_uni']};
    color: {PALETTE['accent_texte']};
    border-radius: 6px;
}}

QCalendarWidget QAbstractItemView:disabled {{
    color: {PALETTE['texte_discret']};
}}

QPushButton {{
    background-color: {PALETTE['verre']};
    border: 1px solid {PALETTE['verre_bordure']};
    color: {PALETTE['texte']};
    border-radius: 14px;
    padding: 9px 22px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {PALETTE['verre_clair']};
}}

QPushButton:pressed {{
    background-color: {PALETTE['verre_bordure']};
}}

QPushButton#boutonPrincipal {{
    background: {PALETTE['accent_degrade']};
    color: {PALETTE['accent_texte']};
    border: none;
    padding: 10px 26px;
}}

QPushButton#boutonPrincipal:hover {{
    background: {PALETTE['accent_degrade_survol']};
}}

QPushButton#boutonPrincipal:pressed {{
    background: {PALETTE['accent_degrade_presse']};
}}

QFrame#cadreResultat {{
    background-color: {PALETTE['verre_clair']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 18px;
    padding: 14px;
}}

QFrame#cadreResultat[categorie="info"] {{
    background-color: #1E3A8A;
    border: 1px solid #3B82F6;
}}

QFrame#cadreResultat[categorie="succes"] {{
    background-color: rgba(34, 197, 94, 45);
    border: 1px solid rgba(74, 222, 128, 200);
}}

QFrame#cadreResultat[categorie="attention"] {{
    background-color: rgba(251, 191, 36, 40);
    border: 1px solid rgba(251, 191, 36, 190);
}}

QFrame#cadreResultat[categorie="alerte"] {{
    background-color: rgba(249, 115, 22, 45);
    border: 1px solid rgba(251, 146, 60, 200);
}}

QFrame#cadreResultat[categorie="danger"] {{
    background-color: rgba(248, 113, 113, 40);
    border: 1px solid rgba(248, 113, 113, 200);
}}

QMenu {{
    background-color: {PALETTE['verre']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 12px;
    padding: 6px;
}}

QMenu::item {{
    background: transparent;
    color: {PALETTE['texte']};
    padding: 6px 22px 6px 12px;
    border-radius: 8px;
}}

QMenu::item:selected {{
    background: {PALETTE['accent_degrade']};
    color: {PALETTE['accent_texte']};
}}

QMenu::item:disabled {{
    color: {PALETTE['texte_att']};
}}

QMenu::separator {{
    height: 1px;
    background-color: {PALETTE['verre_bordure']};
    margin: 6px 10px;
}}

QMenu::icon {{
    padding-left: 6px;
}}

QPlainTextEdit#zoneNotes {{
    background-color: {PALETTE['verre_champ']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 14px;
    padding: 12px;
    selection-background-color: {PALETTE['accent_uni']};
    selection-color: {PALETTE['accent_texte']};
}}

QPlainTextEdit#zoneNotes:focus {{
    border: 2px solid {PALETTE['accent_uni']};
    padding: 11px;
}}

QLabel#labelVersion {{
    color: {PALETTE['texte_discret']};
    font-size: 10px;
    background: transparent;
}}

QLabel#statutSauvegarde {{
    color: {PALETTE['texte_att']};
    font-size: 11px;
    font-style: italic;
    background: transparent;
}}

QLineEdit#champRecherche {{
    background-color: {PALETTE['verre_champ']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 12px;
    padding: 7px 12px;
}}

QLineEdit#champRecherche:focus {{
    border: 2px solid {PALETTE['accent_uni']};
    padding: 6px 11px;
}}

QFrame#banniereAnnulation {{
    background-color: rgba(255, 123, 16, 45);
    border: 1px solid rgba(255, 123, 16, 200);
    border-radius: 12px;
}}

QPushButton#boutonAnnulerSuppression {{
    background-color: {PALETTE['verre']};
    border: 1px solid rgba(255, 123, 16, 200);
    color: {PALETTE['texte']};
    border-radius: 10px;
    padding: 4px 14px;
    font-weight: 700;
}}

QPushButton#boutonAnnulerSuppression:hover {{
    background-color: {PALETTE['verre_clair']};
}}

QFrame#cadrePhrase {{
    background-color: {PALETTE['verre_clair']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 16px;
}}

QPlainTextEdit#zonePhrase {{
    background-color: {PALETTE['verre_champ']};
    border: 1px solid {PALETTE['verre_bordure']};
    border-radius: 12px;
    padding: 8px 10px;
    selection-background-color: {PALETTE['accent_uni']};
    selection-color: {PALETTE['accent_texte']};
}}

QPlainTextEdit#zonePhrase:focus {{
    border: 2px solid {PALETTE['accent_uni']};
    padding: 7px 9px;
}}

QPushButton#boutonCopierPhrase {{
    background: {PALETTE['accent_degrade']};
    color: {PALETTE['accent_texte']};
    border: none;
    border-radius: 10px;
    padding: 6px 14px;
    font-size: 12px;
}}

QPushButton#boutonCopierPhrase:hover {{
    background: {PALETTE['accent_degrade_survol']};
}}

QPushButton#boutonCopierPhrase:pressed {{
    background: {PALETTE['accent_degrade_presse']};
}}

QPushButton#boutonSupprimerPhrase {{
    background: transparent;
    border: 1px solid {PALETTE['verre_bordure']};
    color: {PALETTE['texte_att']};
    border-radius: 10px;
    padding: 6px 14px;
    font-size: 12px;
}}

QPushButton#boutonSupprimerPhrase:hover {{
    background-color: rgba(248, 113, 113, 40);
    border: 1px solid {PALETTE['erreur']};
    color: {PALETTE['erreur']};
}}

QCheckBox {{
    spacing: 8px;
    background: transparent;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid {PALETTE['verre_bordure']};
    background-color: {PALETTE['verre_champ']};
}}

QCheckBox::indicator:hover {{
    border: 1px solid {PALETTE['accent_uni']};
}}

QCheckBox::indicator:checked {{
    background: {PALETTE['accent_degrade']};
    border: 1px solid {PALETTE['accent_uni']};
}}

QFrame#cadreComposeur {{
    background-color: {PALETTE['verre_clair']};
    border: 1px solid {PALETTE['accent_uni']};
    border-radius: 18px;
}}

QLabel#titreCategoriePhrase {{
    font-size: 15px;
    font-weight: 700;
    color: {PALETTE['titre']};
    background: transparent;
    padding-top: 6px;
}}

QLabel#valeurImc {{
    font-size: 30px;
    font-weight: 800;
    color: {PALETTE['titre']};
    background: transparent;
}}

QLabel#categorieImc {{
    font-size: 14px;
    font-weight: 700;
    padding-top: 4px;
    background: transparent;
}}
"""
