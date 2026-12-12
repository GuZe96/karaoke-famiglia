# Costruisce la versione portable in "karaoke final\". Eseguire dalla cartella del progetto.
# La cartella "dati" (impostazioni e brani) della portable non viene toccata ne' messa nello zip.
$ErrorActionPreference = "Stop"
.\.venv\Scripts\python -m PyInstaller installer\karaoke.spec --noconfirm --distpath build\dist --workpath build\work
if ($LASTEXITCODE) { throw "PyInstaller non riuscito" }
$out = "karaoke final"
$app = "$out\KaraokeFamiglia"
New-Item -ItemType Directory -Force $app | Out-Null
foreach ($old in "$app\_internal", "$app\KaraokeFamiglia.exe") { if (Test-Path $old) { Remove-Item -Recurse -Force $old } }
Copy-Item -Recurse -Force build\dist\KaraokeFamiglia\* $app
Set-Content "$app\portable.txt" "Con questo file impostazioni e libreria stanno nella cartella dati, accanto al programma."
if (Test-Path "$out\Karaoke-in-famiglia-portable.zip") { Remove-Item -Force "$out\Karaoke-in-famiglia-portable.zip" }
& "$env:SystemRoot\System32\tar.exe" -a -cf "$out\Karaoke-in-famiglia-portable.zip" --exclude dati -C $out KaraokeFamiglia
if ($LASTEXITCODE) { throw "Zip non riuscito" }
