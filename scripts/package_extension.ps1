$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ExtDir = Join-Path $RepoRoot "extension"
$ManifestPath = Join-Path $ExtDir "manifest.json"
$Manifest = Get-Content -Raw -Path $ManifestPath | ConvertFrom-Json
$Version = $Manifest.version

$DistDir = Join-Path $RepoRoot "dist"
if (-not (Test-Path $DistDir)) {
    New-Item -ItemType Directory -Path $DistDir | Out-Null
}

$ZipPath = Join-Path $DistDir "activity-extension-$Version.zip"
$ShaPath = "$ZipPath.sha256"

if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
if (Test-Path $ShaPath) { Remove-Item -Force $ShaPath }

$StageDir = Join-Path $DistDir "_stage_extension"
if (Test-Path $StageDir) { Remove-Item -Recurse -Force $StageDir }
New-Item -ItemType Directory -Path $StageDir | Out-Null

Copy-Item -Path (Join-Path $ExtDir "manifest.json") -Destination $StageDir
Copy-Item -Path (Join-Path $ExtDir "background.js") -Destination $StageDir
Copy-Item -Path (Join-Path $ExtDir "popup.html") -Destination $StageDir
Copy-Item -Path (Join-Path $ExtDir "popup.js") -Destination $StageDir
Copy-Item -Path (Join-Path $ExtDir "lib") -Destination (Join-Path $StageDir "lib") -Recurse

Compress-Archive -Path (Join-Path $StageDir "*") -DestinationPath $ZipPath -Force
Remove-Item -Recurse -Force $StageDir

$Hash = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash.ToLowerInvariant()
"$Hash  $(Split-Path -Leaf $ZipPath)" | Set-Content -Path $ShaPath -Encoding ASCII

Write-Output "Created $ZipPath"
Write-Output "Created $ShaPath"
