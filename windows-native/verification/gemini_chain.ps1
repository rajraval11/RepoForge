# Run gemini_live.py steps sequentially; stop at the first non-zero exit (quota, LLM error, plan refusal, harness error).
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Steps)
Set-Location (Split-Path $PSScriptRoot -Parent)
$data = if (Test-Path -LiteralPath '.local-home') { (Get-Content -LiteralPath '.local-home' -Raw).Trim() } else { $PWD.Path }
$folder = Join-Path $data 'verification\gemini-evidence'
[System.IO.Directory]::CreateDirectory($folder) | Out-Null
$log = Join-Path $folder 'chain.txt'
foreach ($s in $Steps) {
    $parts = $s -split ":"
    "=== $(Get-Date -Format o) START $s" | Add-Content $log
    & py -3.13 -I -S -B verification\gemini_live.py @parts *>> $log
    $rc = $LASTEXITCODE
    "=== $(Get-Date -Format o) END $s EXIT=$rc" | Add-Content $log
    # stop at ANY failure: 3 quota, 4 LLM error, 5 refused by the budgeted plan, 1 harness error
    if ($rc -ne 0) { "=== STOPPED: exit $rc (3 quota, 4 LLM error, 5 refused by plan, 1 harness error)" | Add-Content $log; break }
}
"=== CHAIN DONE" | Add-Content $log
