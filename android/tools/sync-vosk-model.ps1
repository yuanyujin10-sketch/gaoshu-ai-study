param(
    [string]$Url = 'https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip',
    [string]$AssetDir = 'C:\dsww\gaoshu-android\android\app\src\main\assets\model-cn'
)

$ErrorActionPreference = 'Stop'
$tools = Join-Path (Split-Path $AssetDir -Parent) '..\..\..\..\..\.tools'
$zip = Join-Path $tools 'vosk-model-small-cn-0.22.zip'
New-Item -ItemType Directory -Force -Path $tools | Out-Null

if (-not (Test-Path -LiteralPath (Join-Path $AssetDir 'am\final.mdl'))) {
    if (-not (Test-Path -LiteralPath $zip)) {
        $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
        if ($curl) {
            & $curl.Source -L --retry 8 --retry-delay 2 --retry-all-errors --connect-timeout 30 -C - -o $zip $Url
        } else {
            Invoke-WebRequest -Uri $Url -OutFile $zip -TimeoutSec 900 -UseBasicParsing
        }
    }
    $tmp = Join-Path $tools 'vosk-model-unzip'
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force
    $model = Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1
    if (-not $model) { throw 'Vosk zip did not contain a model directory' }
    $parent = Split-Path $AssetDir -Parent
    New-Item -ItemType Directory -Force -Path $parent | Out-Null
    if (Test-Path -LiteralPath $AssetDir) { Remove-Item -LiteralPath $AssetDir -Recurse -Force }
    Copy-Item -LiteralPath $model.FullName -Destination $AssetDir -Recurse -Force
    Write-Output "installed Vosk model to $AssetDir"
} else {
    Write-Output "Vosk model already present at $AssetDir"
}

# Vosk Android's StorageService.sync() expects a UUID marker at the model root.
# The upstream vosk-model-small-cn-0.22 zip does not ship one.
$uuidPath = Join-Path $AssetDir 'uuid'
if (-not (Test-Path -LiteralPath $uuidPath)) {
    Set-Content -LiteralPath $uuidPath -Value 'b6e8d4d2-4e4a-4d5f-9f7a-0a3d8f2c1b6e' -Encoding Ascii
    Write-Output "added Vosk uuid marker"
}
