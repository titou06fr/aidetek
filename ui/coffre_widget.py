"""
Widget "Coffre fort" : stockage chiffré de texte sensible (mots de passe, codes,
notes confidentielles...), protégé par un mot de passe maître unique choisi par
l'utilisateur à la première ouverture.

Chiffrement : AES-256-GCM (authentifié — détecte aussi bien un mauvais mot de
passe qu'un fichier corrompu) via la librairie `cryptography`. Le mot de passe
maître n'est jamais utilisé directement comme clé : il passe par `scrypt`
(fonction de dérivation de clé volontairement lente et coûteuse en mémoire,
paramètres "interactifs" recommandés par la RFC 7914), avec un sel aléatoire
propre à ce coffre, stocké à côté du contenu chiffré (le sel n'est pas secret).

Aucune récupération possible en cas de mot de passe oublié : c'est ce qui rend
le chiffrement réellement résistant en cas de vol du fichier `coffre.json`.
L'utilisateur en est averti explicitement sur l'écran de création.

Le contenu déchiffré (liste des entrées) ne vit qu'en mémoire pendant que le
coffre est déverrouillé ; il est ré-chiffré et écrit sur disque à chaque
modification (même principe de sauvegarde différée + écriture atomique que
Notes et Phrases types), jamais en clair.
"""
import base64
import json
import os
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.dialogues import demander_confirmation

DELAI_SAUVEGARDE_MS = 500
DELAI_VERROUILLAGE_AUTO_MS = 5 * 60_000  # 5 minutes d'inactivité

LONGUEUR_MIN_MOT_DE_PASSE = 8

TAILLE_SEL = 16
TAILLE_CLE = 32  # AES-256
TAILLE_NONCE = 12

# Paramètres scrypt utilisés pour tout nouveau coffre ou tout changement de mot de
# passe (celui-ci recalcule systématiquement une nouvelle clé). Coût mesuré ~350ms /
# 128 Mo de mémoire sur un poste courant : imperceptible pour une opération aussi rare
# qu'un déverrouillage, mais nettement plus coûteux à attaquer hors ligne que le palier
# "interactif" (2^14) initialement choisi.
SCRYPT_N = 2**17
SCRYPT_R = 8
SCRYPT_P = 1

# Paramètres d'origine (avant durcissement du 2026-09-21), conservés uniquement pour
# déchiffrer les coffres créés avant ce changement : la première version de coffre.json
# ne stockait pas encore les paramètres scrypt utilisés (ils étaient codés en dur). Un
# coffre existant reste lisible avec ces valeurs de repli, et bascule automatiquement
# sur les paramètres renforcés ci-dessus au prochain changement de mot de passe.
SCRYPT_N_HERITE = 2**14
SCRYPT_R_HERITE = 8
SCRYPT_P_HERITE = 1


class MotDePasseIncorrect(Exception):
    """Levée quand le déchiffrement échoue (mauvais mot de passe, ou fichier corrompu)."""


def _repertoire_donnees() -> Path:
    """Dossier de données utilisateur (%APPDATA%\\CalculateursMedicaux), même principe
    que pour Notes/Phrases types (voir `ui/notes_widget.py`)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    repertoire = Path(base) / "CalculateursMedicaux"
    repertoire.mkdir(parents=True, exist_ok=True)
    return repertoire


def _fichier_coffre() -> Path:
    return _repertoire_donnees() / "coffre.json"


def deriver_cle(mot_de_passe: str, sel: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    """Dérive une clé AES-256 à partir du mot de passe maître et d'un sel. Les
    paramètres n/r/p sont explicites (pas seulement les constantes globales) pour
    pouvoir déchiffrer un coffre créé avec d'anciens paramètres (voir SCRYPT_N_HERITE)."""
    kdf = Scrypt(salt=sel, length=TAILLE_CLE, n=n, r=r, p=p)
    return kdf.derive(mot_de_passe.encode("utf-8"))


def creer_coffre(mot_de_passe: str) -> tuple[bytes, dict]:
    """Crée un nouveau coffre vide : génère un sel aléatoire, dérive la clé avec les
    paramètres scrypt actuels (les plus forts), et renvoie (clé, contenu à écrire
    dans coffre.json)."""
    sel = os.urandom(TAILLE_SEL)
    cle = deriver_cle(mot_de_passe, sel)
    return cle, chiffrer_entrees(cle, sel, [])


def deverrouiller(mot_de_passe: str, contenu_fichier: dict) -> tuple[bytes, list, int, int, int]:
    """Tente de déverrouiller le coffre à partir du contenu de coffre.json.
    Lève MotDePasseIncorrect si le mot de passe est faux (ou le fichier corrompu).
    Renvoie aussi les paramètres scrypt (n, r, p) effectivement utilisés — ceux du
    fichier s'ils y sont, sinon les anciens paramètres de repli (coffre créé avant
    l'introduction de ces champs) — pour que l'appelant les réutilise à l'identique
    tant que le mot de passe n'est pas changé (voir CoffreFortWidget)."""
    try:
        sel = base64.b64decode(contenu_fichier["sel"])
        blob = base64.b64decode(contenu_fichier["donnees"])
        nonce, texte_chiffre = blob[:TAILLE_NONCE], blob[TAILLE_NONCE:]
        n = contenu_fichier.get("n", SCRYPT_N_HERITE)
        r = contenu_fichier.get("r", SCRYPT_R_HERITE)
        p = contenu_fichier.get("p", SCRYPT_P_HERITE)
    except (KeyError, ValueError) as exc:
        raise MotDePasseIncorrect("Fichier de coffre illisible.") from exc

    cle = deriver_cle(mot_de_passe, sel, n, r, p)
    try:
        clair = AESGCM(cle).decrypt(nonce, texte_chiffre, None)
        entrees = json.loads(clair.decode("utf-8"))
    except (InvalidTag, ValueError) as exc:
        raise MotDePasseIncorrect("Mot de passe incorrect.") from exc
    return cle, entrees, n, r, p


def chiffrer_entrees(
    cle: bytes, sel: bytes, entrees: list, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P
) -> dict:
    """Chiffre la liste d'entrées avec la clé déjà dérivée (pas de nouvelle dérivation
    à chaque sauvegarde) et renvoie le contenu à écrire dans coffre.json — y compris les
    paramètres scrypt (n/r/p) qui ont servi à dériver `cle`, pour que le prochain
    déverrouillage sache comment la retrouver. Par défaut les paramètres actuels (les
    plus forts) ; l'appelant doit passer explicitement ceux d'origine s'il ré-écrit un
    coffre existant sans changer de mot de passe (voir CoffreFortWidget._ecrire_sur_disque)."""
    nonce = os.urandom(TAILLE_NONCE)
    clair = json.dumps(entrees, ensure_ascii=False).encode("utf-8")
    texte_chiffre = AESGCM(cle).encrypt(nonce, clair, None)
    return {
        "sel": base64.b64encode(sel).decode("ascii"),
        "donnees": base64.b64encode(nonce + texte_chiffre).decode("ascii"),
        "n": n,
        "r": r,
        "p": p,
    }


def _sel_depuis_fichier(contenu_fichier: dict) -> bytes:
    return base64.b64decode(contenu_fichier["sel"])


def changer_mot_de_passe(
    ancien_mot_de_passe: str, nouveau_mot_de_passe: str, contenu_fichier: dict
) -> tuple[bytes, bytes, dict]:
    """Vérifie l'ancien mot de passe (via le fichier chiffré lui-même, pas la clé déjà
    en mémoire du widget), puis re-chiffre tout le contenu avec un nouveau sel et une
    nouvelle clé dérivée du nouveau mot de passe — avec les paramètres scrypt ACTUELS
    (les plus forts), quels que soient ceux utilisés jusque-là : changer de mot de passe
    met donc aussi à niveau un coffre créé avant le durcissement des paramètres. Lève
    MotDePasseIncorrect si l'ancien mot de passe est faux. Renvoie (nouvelle_cle,
    nouveau_sel, nouveau_contenu_fichier)."""
    _, entrees, _, _, _ = deverrouiller(ancien_mot_de_passe, contenu_fichier)
    nouveau_sel = os.urandom(TAILLE_SEL)
    nouvelle_cle = deriver_cle(nouveau_mot_de_passe, nouveau_sel)
    nouveau_contenu_fichier = chiffrer_entrees(nouvelle_cle, nouveau_sel, entrees)
    return nouvelle_cle, nouveau_sel, nouveau_contenu_fichier


class CarteEntreeCoffre(QFrame):
    """Une entrée du coffre : un titre (ex : "Wifi box") et un contenu sensible en
    texte libre (mot de passe, code, note...), avec copie et suppression."""

    modifie = pyqtSignal()
    suppression_demandee = pyqtSignal(str)

    def __init__(self, entree: dict, parent=None):
        super().__init__(parent)
        self.setObjectName("cadrePhrase")
        self.id_entree = entree["id"]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.champ_titre = QLineEdit(entree.get("titre", ""))
        self.champ_titre.setPlaceholderText("Titre (ex : Wifi box, Code porte, Portail...)")
        self.champ_titre.textChanged.connect(self.modifie.emit)
        layout.addWidget(self.champ_titre)

        self.champ_contenu = QPlainTextEdit(entree.get("contenu", ""))
        self.champ_contenu.setObjectName("zonePhrase")
        self.champ_contenu.setPlaceholderText("Mot de passe, code, note confidentielle...")
        self.champ_contenu.setMinimumHeight(56)
        self.champ_contenu.textChanged.connect(self.modifie.emit)
        layout.addWidget(self.champ_contenu)

        ligne_boutons = QHBoxLayout()
        ligne_boutons.addStretch()

        self.bouton_supprimer = QPushButton("Supprimer")
        self.bouton_supprimer.setObjectName("boutonSupprimerPhrase")
        self.bouton_supprimer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bouton_supprimer.clicked.connect(self._demander_suppression)
        ligne_boutons.addWidget(self.bouton_supprimer)

        layout.addLayout(ligne_boutons)

    def _demander_suppression(self):
        if demander_confirmation(self, "Supprimer cette entrée",
                                 "Supprimer définitivement cette entrée du coffre-fort ?"):
            self.suppression_demandee.emit(self.id_entree)

    def donnees(self) -> dict:
        return {
            "id": self.id_entree,
            "titre": self.champ_titre.text(),
            "contenu": self.champ_contenu.toPlainText(),
        }


def _champ_mot_de_passe(placeholder: str) -> QLineEdit:
    champ = QLineEdit()
    champ.setPlaceholderText(placeholder)
    champ.setEchoMode(QLineEdit.EchoMode.Password)
    return champ


def _bouton_afficher_mdp(champ: QLineEdit) -> QPushButton:
    """Petit bouton à bascule pour afficher/masquer un champ mot de passe."""
    bouton = QPushButton("Afficher")
    bouton.setCheckable(True)
    bouton.setCursor(Qt.CursorShape.PointingHandCursor)

    def basculer(coche: bool):
        champ.setEchoMode(QLineEdit.EchoMode.Normal if coche else QLineEdit.EchoMode.Password)
        bouton.setText("Masquer" if coche else "Afficher")

    bouton.toggled.connect(basculer)
    return bouton


class CoffreFortWidget(QWidget):
    """Coffre-fort chiffré : écran de création (première utilisation), de
    déverrouillage (mot de passe déjà défini), ou liste des entrées (déverrouillé)."""

    etatModifie = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cle = None
        self._sel = None
        self._n = None
        self._r = None
        self._p = None
        self._entrees = []

        self._minuteur_sauvegarde = QTimer(self)
        self._minuteur_sauvegarde.setSingleShot(True)
        self._minuteur_sauvegarde.timeout.connect(self._ecrire_sur_disque)

        # Verrouillage automatique après inactivité (voir eventFilter ci-dessous) :
        # se réarme sur toute activité souris/clavier ailleurs dans l'application tant
        # que le coffre est déverrouillé, ne fait rien sinon.
        self._minuteur_verrouillage_auto = QTimer(self)
        self._minuteur_verrouillage_auto.setSingleShot(True)
        self._minuteur_verrouillage_auto.timeout.connect(self._verrouiller)
        QApplication.instance().installEventFilter(self)

        layout_racine = QVBoxLayout(self)
        layout_racine.setContentsMargins(4, 4, 4, 4)

        self._pages = QStackedWidget()
        layout_racine.addWidget(self._pages)

        self._page_creation = self._construire_page_creation()
        self._page_deverrouillage = self._construire_page_deverrouillage()
        self._page_coffre = self._construire_page_coffre()
        self._pages.addWidget(self._page_creation)
        self._pages.addWidget(self._page_deverrouillage)
        self._pages.addWidget(self._page_coffre)

        self._rafraichir_etat_initial()

    def eventFilter(self, objet, evenement):
        if self._cle is not None and evenement.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseMove,
            QEvent.Type.KeyPress,
        ):
            self._minuteur_verrouillage_auto.start(DELAI_VERROUILLAGE_AUTO_MS)
        return False

    # --- Construction des 3 écrans -------------------------------------------------

    def _construire_page_creation(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        titre = QLabel("Créer votre coffre-fort")
        titre.setObjectName("titre")
        layout.addWidget(titre)

        explication = QLabel(
            "Choisissez un mot de passe maître unique pour protéger ce coffre. Il "
            "chiffre tout le contenu (AES-256) : personne ne peut le lire sans lui, "
            f"même en récupérant le fichier. Au moins {LONGUEUR_MIN_MOT_DE_PASSE} caractères."
        )
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #A0AEC0; font-size: 12px;")
        layout.addWidget(explication)

        avertissement = QLabel(
            "⚠ Aucune récupération possible en cas d'oubli : notez ce mot de passe "
            "en lieu sûr, en dehors de cet ordinateur."
        )
        avertissement.setObjectName("erreur")
        avertissement.setWordWrap(True)
        layout.addWidget(avertissement)

        self._champ_creation_mdp1 = _champ_mot_de_passe("Mot de passe maître")
        ligne1 = QHBoxLayout()
        ligne1.addWidget(self._champ_creation_mdp1, stretch=1)
        ligne1.addWidget(_bouton_afficher_mdp(self._champ_creation_mdp1))
        layout.addLayout(ligne1)

        self._champ_creation_mdp2 = _champ_mot_de_passe("Confirmez le mot de passe")
        ligne2 = QHBoxLayout()
        ligne2.addWidget(self._champ_creation_mdp2, stretch=1)
        ligne2.addWidget(_bouton_afficher_mdp(self._champ_creation_mdp2))
        layout.addLayout(ligne2)

        self._label_erreur_creation = QLabel("")
        self._label_erreur_creation.setObjectName("erreur")
        self._label_erreur_creation.setWordWrap(True)
        layout.addWidget(self._label_erreur_creation)

        bouton_creer = QPushButton("Créer le coffre-fort")
        bouton_creer.setObjectName("boutonPrincipal")
        bouton_creer.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_creer.clicked.connect(self._creer_coffre)
        self._champ_creation_mdp1.returnPressed.connect(bouton_creer.click)
        self._champ_creation_mdp2.returnPressed.connect(bouton_creer.click)
        layout.addWidget(bouton_creer)

        layout.addStretch()
        return page

    def _construire_page_deverrouillage(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        titre = QLabel("Coffre-fort verrouillé")
        titre.setObjectName("titre")
        layout.addWidget(titre)

        explication = QLabel("Saisissez votre mot de passe maître pour accéder au contenu.")
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #A0AEC0; font-size: 12px;")
        layout.addWidget(explication)

        self._champ_deverrouillage_mdp = _champ_mot_de_passe("Mot de passe maître")
        ligne = QHBoxLayout()
        ligne.addWidget(self._champ_deverrouillage_mdp, stretch=1)
        ligne.addWidget(_bouton_afficher_mdp(self._champ_deverrouillage_mdp))
        layout.addLayout(ligne)

        self._label_erreur_deverrouillage = QLabel("")
        self._label_erreur_deverrouillage.setObjectName("erreur")
        self._label_erreur_deverrouillage.setWordWrap(True)
        layout.addWidget(self._label_erreur_deverrouillage)

        bouton_deverrouiller = QPushButton("Déverrouiller")
        bouton_deverrouiller.setObjectName("boutonPrincipal")
        bouton_deverrouiller.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_deverrouiller.clicked.connect(self._tenter_deverrouillage)
        self._champ_deverrouillage_mdp.returnPressed.connect(bouton_deverrouiller.click)
        layout.addWidget(bouton_deverrouiller)

        layout.addStretch()
        return page

    def _construire_page_coffre(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(10)

        # Titre et boutons sur deux lignes distinctes (plutôt que côte à côte) : à la
        # largeur minimale de la fenêtre, les 3 éléments côte à côte forçaient un
        # débordement horizontal de la page entière (repéré par capture d'écran réelle).
        titre = QLabel("Coffre-fort")
        titre.setObjectName("titre")
        layout.addWidget(titre)

        ligne_boutons_entete = QHBoxLayout()
        ligne_boutons_entete.addStretch()

        bouton_changer_mdp = QPushButton("Changer le mot de passe")
        bouton_changer_mdp.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_changer_mdp.clicked.connect(self._basculer_panneau_changement_mdp)
        ligne_boutons_entete.addWidget(bouton_changer_mdp)

        bouton_verrouiller = QPushButton("🔒 Verrouiller")
        bouton_verrouiller.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_verrouiller.clicked.connect(self._verrouiller)
        ligne_boutons_entete.addWidget(bouton_verrouiller)
        layout.addLayout(ligne_boutons_entete)

        self._panneau_changement_mdp = self._construire_panneau_changement_mdp()
        self._panneau_changement_mdp.setVisible(False)
        layout.addWidget(self._panneau_changement_mdp)

        bouton_ajouter = QPushButton("+ Ajouter une entrée")
        bouton_ajouter.setObjectName("boutonPrincipal")
        bouton_ajouter.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_ajouter.clicked.connect(self._ajouter_entree)
        layout.addWidget(bouton_ajouter)

        self._label_vide = QLabel("Aucune entrée pour l'instant.")
        self._label_vide.setStyleSheet("color: #A0AEC0;")
        layout.addWidget(self._label_vide)

        self._layout_entrees = QVBoxLayout()
        self._layout_entrees.setSpacing(8)
        layout.addLayout(self._layout_entrees)

        layout.addStretch()
        return page

    def _construire_panneau_changement_mdp(self) -> QFrame:
        panneau = QFrame()
        panneau.setObjectName("cadrePhrase")
        layout = QVBoxLayout(panneau)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        explication = QLabel("Saisissez votre mot de passe actuel, puis le nouveau (deux fois).")
        explication.setWordWrap(True)
        explication.setStyleSheet("color: #A0AEC0; font-size: 12px;")
        layout.addWidget(explication)

        self._champ_ancien_mdp = _champ_mot_de_passe("Mot de passe actuel")
        ligne1 = QHBoxLayout()
        ligne1.addWidget(self._champ_ancien_mdp, stretch=1)
        ligne1.addWidget(_bouton_afficher_mdp(self._champ_ancien_mdp))
        layout.addLayout(ligne1)

        self._champ_nouveau_mdp1 = _champ_mot_de_passe("Nouveau mot de passe")
        ligne2 = QHBoxLayout()
        ligne2.addWidget(self._champ_nouveau_mdp1, stretch=1)
        ligne2.addWidget(_bouton_afficher_mdp(self._champ_nouveau_mdp1))
        layout.addLayout(ligne2)

        self._champ_nouveau_mdp2 = _champ_mot_de_passe("Confirmez le nouveau mot de passe")
        ligne3 = QHBoxLayout()
        ligne3.addWidget(self._champ_nouveau_mdp2, stretch=1)
        ligne3.addWidget(_bouton_afficher_mdp(self._champ_nouveau_mdp2))
        layout.addLayout(ligne3)

        self._label_message_changement_mdp = QLabel("")
        self._label_message_changement_mdp.setWordWrap(True)
        layout.addWidget(self._label_message_changement_mdp)

        bouton_valider = QPushButton("Valider le changement")
        bouton_valider.setObjectName("boutonPrincipal")
        bouton_valider.setCursor(Qt.CursorShape.PointingHandCursor)
        bouton_valider.clicked.connect(self._valider_changement_mdp)
        self._champ_nouveau_mdp2.returnPressed.connect(bouton_valider.click)
        layout.addWidget(bouton_valider)

        return panneau

    # --- Logique --------------------------------------------------------------------

    def _rafraichir_etat_initial(self):
        if _fichier_coffre().exists():
            self._pages.setCurrentWidget(self._page_deverrouillage)
        else:
            self._pages.setCurrentWidget(self._page_creation)

    def _creer_coffre(self):
        mdp1 = self._champ_creation_mdp1.text()
        mdp2 = self._champ_creation_mdp2.text()
        if not mdp1:
            self._label_erreur_creation.setText("Le mot de passe ne peut pas être vide.")
            return
        if len(mdp1) < LONGUEUR_MIN_MOT_DE_PASSE:
            self._label_erreur_creation.setText(
                f"Le mot de passe doit contenir au moins {LONGUEUR_MIN_MOT_DE_PASSE} caractères."
            )
            return
        if mdp1 != mdp2:
            self._label_erreur_creation.setText("Les deux mots de passe ne correspondent pas.")
            return

        cle, contenu_fichier = creer_coffre(mdp1)
        if not self._ecrire_fichier(contenu_fichier):
            self._label_erreur_creation.setText(
                "Impossible d'écrire sur le disque (espace disponible ?). Le coffre n'a pas été créé."
            )
            return

        self._label_erreur_creation.setText("")
        self._cle = cle
        self._sel = _sel_depuis_fichier(contenu_fichier)
        self._n = contenu_fichier["n"]
        self._r = contenu_fichier["r"]
        self._p = contenu_fichier["p"]
        self._entrees = []
        self._champ_creation_mdp1.clear()
        self._champ_creation_mdp2.clear()
        self._rafraichir_liste_entrees()
        self._minuteur_verrouillage_auto.start(DELAI_VERROUILLAGE_AUTO_MS)
        self._pages.setCurrentWidget(self._page_coffre)

    def _tenter_deverrouillage(self):
        mdp = self._champ_deverrouillage_mdp.text()
        try:
            contenu_fichier = json.loads(_fichier_coffre().read_text(encoding="utf-8"))
            cle, entrees, n, r, p = deverrouiller(mdp, contenu_fichier)
        except MotDePasseIncorrect as exc:
            self._label_erreur_deverrouillage.setText(str(exc))
            return
        except (OSError, ValueError):
            self._label_erreur_deverrouillage.setText("Fichier de coffre illisible.")
            return

        self._label_erreur_deverrouillage.setText("")
        self._cle = cle
        self._sel = _sel_depuis_fichier(contenu_fichier)
        self._n, self._r, self._p = n, r, p
        self._entrees = entrees
        self._champ_deverrouillage_mdp.clear()
        self._rafraichir_liste_entrees()
        self._minuteur_verrouillage_auto.start(DELAI_VERROUILLAGE_AUTO_MS)
        self._pages.setCurrentWidget(self._page_coffre)

    def _verrouiller(self):
        # Efface la clé et le contenu déchiffré de la mémoire : rien de sensible ne
        # reste accessible tant que le mot de passe maître n'est pas ressaisi. Appelé
        # aussi bien par le bouton "Verrouiller" que par le minuteur d'inactivité.
        # Une frappe encore dans le délai de sauvegarde (500ms) est d'abord écrite :
        # avant le 2026-12-04, verrouiller juste après une frappe la perdait.
        if self._minuteur_sauvegarde.isActive():
            self._ecrire_sur_disque()
        self._minuteur_sauvegarde.stop()
        self._minuteur_verrouillage_auto.stop()
        self._cle = None
        self._sel = None
        self._n = None
        self._r = None
        self._p = None
        self._entrees = []
        self._vider_layout_entrees()
        self._label_erreur_deverrouillage.setText("")
        self._fermer_panneau_changement_mdp()
        self._pages.setCurrentWidget(self._page_deverrouillage)
        self.etatModifie.emit(False)

    def _basculer_panneau_changement_mdp(self):
        if self._panneau_changement_mdp.isVisible():
            self._fermer_panneau_changement_mdp()
        else:
            self._panneau_changement_mdp.setVisible(True)

    def _fermer_panneau_changement_mdp(self):
        self._panneau_changement_mdp.setVisible(False)
        self._champ_ancien_mdp.clear()
        self._champ_nouveau_mdp1.clear()
        self._champ_nouveau_mdp2.clear()
        self._label_message_changement_mdp.setText("")

    def _afficher_message_changement_mdp(self, texte: str, erreur: bool):
        couleur = "#F87171" if erreur else "#4ADE80"
        self._label_message_changement_mdp.setStyleSheet(f"color: {couleur}; font-weight: 600;")
        self._label_message_changement_mdp.setText(texte)

    def _valider_changement_mdp(self):
        ancien = self._champ_ancien_mdp.text()
        nouveau1 = self._champ_nouveau_mdp1.text()
        nouveau2 = self._champ_nouveau_mdp2.text()

        if not nouveau1:
            self._afficher_message_changement_mdp("Le nouveau mot de passe ne peut pas être vide.", erreur=True)
            return
        if len(nouveau1) < LONGUEUR_MIN_MOT_DE_PASSE:
            self._afficher_message_changement_mdp(
                f"Le nouveau mot de passe doit contenir au moins {LONGUEUR_MIN_MOT_DE_PASSE} caractères.",
                erreur=True,
            )
            return
        if nouveau1 != nouveau2:
            self._afficher_message_changement_mdp(
                "Les deux nouveaux mots de passe ne correspondent pas.", erreur=True
            )
            return

        # Force l'écriture des modifications en attente avant de relire le fichier,
        # pour ne pas re-chiffrer une version obsolète du contenu.
        self._minuteur_sauvegarde.stop()
        self._ecrire_sur_disque()

        try:
            contenu_fichier = json.loads(_fichier_coffre().read_text(encoding="utf-8"))
            nouvelle_cle, nouveau_sel, nouveau_contenu_fichier = changer_mot_de_passe(
                ancien, nouveau1, contenu_fichier
            )
        except MotDePasseIncorrect:
            self._afficher_message_changement_mdp("Mot de passe actuel incorrect.", erreur=True)
            return
        except (OSError, ValueError):
            self._afficher_message_changement_mdp("Fichier de coffre illisible.", erreur=True)
            return

        # N'accepte le nouveau mot de passe EN MÉMOIRE que si l'écriture sur disque a
        # réellement réussi — sinon l'appli afficherait un succès alors que le fichier
        # garde encore l'ancien mot de passe (l'ancien resterait heureusement valide,
        # mais le message serait trompeur : voir CLAUDE.md, section Coffre fort).
        if not self._ecrire_fichier(nouveau_contenu_fichier):
            self._afficher_message_changement_mdp(
                "Échec de l'écriture sur le disque : le mot de passe n'a PAS été changé "
                "(l'ancien reste valide).",
                erreur=True,
            )
            return

        self._cle = nouvelle_cle
        self._sel = nouveau_sel
        self._n = nouveau_contenu_fichier["n"]
        self._r = nouveau_contenu_fichier["r"]
        self._p = nouveau_contenu_fichier["p"]
        self._champ_ancien_mdp.clear()
        self._champ_nouveau_mdp1.clear()
        self._champ_nouveau_mdp2.clear()
        self._afficher_message_changement_mdp("Mot de passe changé avec succès.", erreur=False)

    def _ajouter_entree(self):
        self._entrees.append({"id": str(uuid.uuid4()), "titre": "", "contenu": ""})
        self._rafraichir_liste_entrees()
        self._ecrire_sur_disque()

    def _supprimer_entree(self, id_entree: str):
        self._entrees = [entree for entree in self._entrees if entree["id"] != id_entree]
        self._rafraichir_liste_entrees()
        self._ecrire_sur_disque()

    def _sur_modification(self):
        self.etatModifie.emit(True)
        self._minuteur_sauvegarde.start(DELAI_SAUVEGARDE_MS)

    def _vider_layout_entrees(self):
        while self._layout_entrees.count():
            item = self._layout_entrees.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _rafraichir_liste_entrees(self):
        self._vider_layout_entrees()
        self._label_vide.setVisible(not self._entrees)
        for entree in self._entrees:
            carte = CarteEntreeCoffre(entree)
            carte.modifie.connect(self._sur_modification)
            carte.suppression_demandee.connect(self._supprimer_entree)
            self._layout_entrees.addWidget(carte)

    def _entrees_depuis_widgets(self) -> list:
        entrees = []
        for i in range(self._layout_entrees.count()):
            widget = self._layout_entrees.itemAt(i).widget()
            if isinstance(widget, CarteEntreeCoffre):
                entrees.append(widget.donnees())
        return entrees

    def _ecrire_fichier(self, contenu_fichier: dict) -> bool:
        """Écrit atomiquement sur disque. Renvoie False en cas d'échec (au lieu de
        l'avaler silencieusement) pour que l'appelant puisse le signaler à l'utilisateur
        plutôt que de prétendre à tort qu'une modification a été enregistrée."""
        fichier = _fichier_coffre()
        fichier_temporaire = fichier.with_suffix(fichier.suffix + ".tmp")
        try:
            fichier_temporaire.write_text(json.dumps(contenu_fichier), encoding="utf-8")
            fichier_temporaire.replace(fichier)
            return True
        except OSError:
            return False

    def enregistrer_maintenant(self):
        """Écrit tout de suite une modification encore en attente (délai de 500ms),
        utilisé avant un export ou un import des données (voir main.py). Ne fait rien si
        le coffre est verrouillé (le fichier chiffré sur disque est alors déjà à jour)."""
        self._minuteur_sauvegarde.stop()
        self._ecrire_sur_disque()

    def _ecrire_sur_disque(self):
        if self._cle is None or self._sel is None:
            return
        self._entrees = self._entrees_depuis_widgets()
        # Réutilise les MÊMES paramètres scrypt que ceux qui ont servi à dériver
        # self._cle (self._n/_r/_p) : ne surtout pas repasser aux paramètres actuels
        # par défaut ici, sinon le fichier prétendrait à tort avoir été dérivé avec eux
        # et le prochain déverrouillage échouerait. La mise à niveau vers des
        # paramètres plus forts se fait uniquement via un changement de mot de passe
        # (qui dérive une clé neuve avec eux).
        contenu_fichier = chiffrer_entrees(self._cle, self._sel, self._entrees, self._n, self._r, self._p)
        if self._ecrire_fichier(contenu_fichier):
            self.etatModifie.emit(False)
        else:
            # L'écriture a échoué : la modification n'est pas persistée, l'indicateur
            # global doit continuer d'afficher "Enregistrement…" plutôt que le cacher.
            self.etatModifie.emit(True)
