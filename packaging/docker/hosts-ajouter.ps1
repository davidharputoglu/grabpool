# Ajoute un nom de domaine local (ex. popo.com) au fichier hosts de Windows.
# À lancer dans un terminal PowerShell en administrateur :
#   powershell -ExecutionPolicy Bypass -File packaging\docker\hosts-ajouter.ps1 -Domaine popo.com
# Pour retirer l'entrée : ajoutez -Retirer
param(
    [Parameter(Mandatory = $true)][string]$Domaine,
    [switch]$Retirer
)

$ErrorActionPreference = "Stop"
$Hosts = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$Ligne = "127.0.0.1 $Domaine"
$Contenu = Get-Content -Path $Hosts -Encoding UTF8
$Present = $Contenu | Where-Object { $_ -match "^\s*127\.0\.0\.1\s+$([regex]::Escape($Domaine))\s*$" }

if ($Retirer) {
    if (-not $Present) {
        Write-Host "Aucune entrée pour $Domaine dans $Hosts."
        exit 0
    }
    $Nouveau = $Contenu | Where-Object { $_ -notmatch "^\s*127\.0\.0\.1\s+$([regex]::Escape($Domaine))\s*$" }
    Set-Content -Path $Hosts -Value $Nouveau -Encoding ASCII
    Write-Host "Entrée retirée : $Ligne"
    exit 0
}

if ($Present) {
    Write-Host "L'entrée existe déjà : $Ligne"
    exit 0
}

Add-Content -Path $Hosts -Value "`r`n$Ligne" -Encoding ASCII
Write-Host "Entrée ajoutée : $Ligne"
Write-Host "Ouvrez maintenant http://$Domaine/ (le conteneur doit publier le port 80)."
