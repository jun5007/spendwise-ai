param(
    [Parameter(Mandatory = $true)]
    [string]$JsonPath
)

$ErrorActionPreference = "Stop"
$document = Get-Content -Raw -Encoding UTF8 -LiteralPath $JsonPath | ConvertFrom-Json
$supported = foreach ($environmentPath in $document.envs) {
    $candidates = @(
        (Join-Path $environmentPath "python.exe"),
        (Join-Path $environmentPath "Scripts\python.exe")
    ) | Select-Object -Unique
    foreach ($pythonPath in $candidates) {
        if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) { continue }
        $probe = & $pythonPath -c "import json,platform,struct,sys; print(json.dumps({'implementation':platform.python_implementation(),'bits':struct.calcsize('P')*8,'major':sys.version_info[0],'minor':sys.version_info[1]}))" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $probe) { continue }
        try { $details = $probe | ConvertFrom-Json } catch { continue }
        if (
            $details.implementation -eq "CPython" -and
            $details.bits -eq 64 -and
            $details.major -eq 3 -and
            $details.minor -ge 11 -and
            $details.minor -le 15
        ) {
            [pscustomobject]@{
                Version = [version]("{0}.{1}" -f $details.major, $details.minor)
                Path = $pythonPath
            }
        }
    }
}

$supported | Sort-Object -Property @{ Expression = "Version"; Descending = $true }, "Path" | ForEach-Object { $_.Path }
