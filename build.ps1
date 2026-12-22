# Construit AideTek (PyInstaller, version "dossier", sans console) :
#   dist\AideTek\AideTek.exe  -> l'application (le dossier entier est nécessaire)
#   dist\AideTek.zip          -> le même dossier compressé, à envoyer aux collègues
# Version "dossier" plutôt qu'un seul .exe depuis le 2026-12-04 : démarrage mesuré
# à 1,5-2 s au lieu de 2,6-3,9 s (l'exe unique décompressait 38 Mo à chaque lancement).
# Inclut automatiquement le dictionnaire français du correcteur orthographique
# (piège connu : oublié une fois manuellement, voir CLAUDE.md) et nettoie les
# artefacts de build (build\, *.spec, __pycache__) une fois terminé.

$ErrorActionPreference = "Stop"

# Les fichiers d'un AideTek lancé depuis dist\AideTek\ sont verrouillés par Windows :
# PyInstaller échouerait à les remplacer au milieu du build, autant le dire tout de suite.
$dossierSortie = (Join-Path $PSScriptRoot "dist\AideTek")
$enCours = Get-Process -Name "AideTek" -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -and $_.Path.StartsWith($dossierSortie + "\", [System.StringComparison]::OrdinalIgnoreCase) }
if ($enCours) {
    throw "AideTek est ouvert depuis dist\AideTek - fermez-le avant de recompiler."
}

Write-Host "Recherche du dictionnaire francais du correcteur orthographique..." -ForegroundColor Cyan
$dictionnaire = (python -c "import spellchecker, os; print(os.path.join(os.path.dirname(spellchecker.__file__), 'resources', 'fr.json.gz'))").Trim()

if (-not (Test-Path $dictionnaire)) {
    throw "Dictionnaire francais introuvable ($dictionnaire) - verifier que pyspellchecker est installe (pip install pyspellchecker)."
}
Write-Host "Dictionnaire trouve : $dictionnaire" -ForegroundColor Green

Write-Host "Lancement des tests avant compilation..." -ForegroundColor Cyan
# -p no:cacheprovider : pytest ne crée plus de dossier .pytest_cache dans le projet
# (inutile ici, et il bloquait le nettoyage final dans certains environnements).
python -m pytest tests\ -q -p no:cacheprovider
if ($LASTEXITCODE -ne 0) {
    throw "Des tests echouent - build annule. Corriger les tests avant de recompiler."
}

Write-Host "Compilation avec PyInstaller..." -ForegroundColor Cyan
# --noconfirm : remplace le dossier dist\AideTek de la compilation précédente sans poser de question.
# --add-data "icone.ico;." : l'icône affichée près de l'horloge (et dans la barre des tâches)
# est lue à l'exécution ; --icon ne sert qu'à l'icône du fichier .exe dans l'Explorateur.
pyinstaller --onedir --windowed --noconfirm --name "AideTek" --icon="icone.ico" --add-data "$dictionnaire;spellchecker/resources" --add-data "icone.ico;." main.py
if ($LASTEXITCODE -ne 0) {
    throw "La compilation PyInstaller a echoue."
}

Write-Host "Creation de dist\AideTek.zip (version a distribuer)..." -ForegroundColor Cyan
Compress-Archive -Path $dossierSortie -DestinationPath "dist\AideTek.zip" -Force

Write-Host "Nettoyage des artefacts de build..." -ForegroundColor Cyan
Remove-Item -Recurse -Force "build", "AideTek.spec", ".pytest_cache" -ErrorAction SilentlyContinue
# -ErrorAction SilentlyContinue aussi sur la recherche : un dossier illisible ne doit
# pas faire échouer tout le script (le build est déjà terminé à ce stade).
Get-ChildItem -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
# Anciens exécutables "un seul fichier" (avant le passage à la version dossier), pour ne
# pas laisser traîner une version périmée à côté de la nouvelle.
Remove-Item -Force "dist\CalculateursMedicaux.exe", "dist\AideTek.exe" -ErrorAction SilentlyContinue

Write-Host "Termine : dist\AideTek\AideTek.exe (et dist\AideTek.zip a distribuer)" -ForegroundColor Green
