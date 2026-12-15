# Costruisce la versione portable in "release\". Eseguire dalla cartella del progetto.
# La cartella "dati" (impostazioni e brani) della portable non viene toccata ne' messa nello zip.
$ErrorActionPreference = "Stop"
.\.venv\Scripts\python -m PyInstaller installer\karaoke.spec --noconfirm --distpath build\dist --workpath build\work
if ($LASTEXITCODE) { throw "PyInstaller non riuscito" }
$out = "release"
$app = "$out\Soprano"
New-Item -ItemType Directory -Force $app | Out-Null
foreach ($old in "$app\_internal", "$app\Soprano.exe") { if (Test-Path $old) { Remove-Item -Recurse -Force $old } }
Copy-Item -Recurse -Force build\dist\Soprano\* $app
Set-Content "$app\portable.txt" "Con questo file impostazioni e libreria stanno nella cartella dati, accanto al programma."
if (Test-Path "$out\Soprano-portable.zip") { Remove-Item -Force "$out\Soprano-portable.zip" }
& "$env:SystemRoot\System32\tar.exe" -a -cf "$out\Soprano-portable.zip" --exclude dati -C $out Soprano
if ($LASTEXITCODE) { throw "Zip non riuscito" }
