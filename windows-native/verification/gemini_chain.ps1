# Run gemini_live.py steps sequentially; stop at the first quota signal (exit 3) or LLM error (exit 4).
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Steps)
Set-Location (Split-Path $PSScriptRoot -Parent)
$log = "verification\gemini-evidence\chain.txt"
foreach ($s in $Steps) {
    $parts = $s -split ":"
    "=== $(Get-Date -Format o) START $s" | Add-Content $log
    & py -3.13 -I -S -B verification\gemini_live.py @parts *>> $log
    $rc = $LASTEXITCODE
    "=== $(Get-Date -Format o) END $s EXIT=$rc" | Add-Content $log
    if ($rc -eq 3 -or $rc -eq 4) { "=== STOPPED: quota/LLM error" | Add-Content $log; break }
}
"=== CHAIN DONE" | Add-Content $log
