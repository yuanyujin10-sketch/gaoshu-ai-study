param(
    [string]$MainData = 'C:\dsww\gaoshu-ai-study\data',
    [string]$SeedData = 'C:\dsww\gaoshu-android\android\app\src\main\python\seed\data'
)

$ErrorActionPreference = 'Stop'
foreach ($name in @('kb.json', 'kb_chunks.json', 'question_bank.json')) {
    $src = Join-Path $MainData $name
    if (Test-Path -LiteralPath $src) {
        Copy-Item -LiteralPath $src -Destination (Join-Path $SeedData $name) -Force
        Write-Output "copied $name"
    } else {
        Write-Output "missing $src"
    }
}

$crops = Join-Path $MainData 'question_crops'
if (Test-Path -LiteralPath $crops) {
    $dst = Join-Path $SeedData 'question_crops'
    & robocopy $crops $dst /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy question_crops failed: $LASTEXITCODE" }
    Write-Output "synced question_crops"
} else {
    Write-Output "missing $crops"
}
