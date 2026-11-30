# OpenClaw Collector PowerShell Hook
# Appends allow-listed commands to local spool file.
# Allowlist: npm, pnpm, yarn, pytest, go, cargo, make, dotnet, mvn, gradle

function Invoke-OpenClawPreCommand {
    param(
        [string]$CommandLine,
        [int]$ExitCode = 0,
        [string]$Cwd = ""
    )
    if (-not $CommandLine) { return }

    $trimmed = $CommandLine.Trim()
    if (-not $trimmed) { return }

    # Extract base command token (ignoring leading env vars or paths)
    $tokens = $trimmed -split '\s+'
    if ($tokens.Count -eq 0) { return }

    $rawCmd = $tokens[0]
    $cmdBase = [System.IO.Path]::GetFileNameWithoutExtension($rawCmd).ToLower()

    $allowlist = @("npm", "pnpm", "yarn", "pytest", "go", "cargo", "make", "dotnet", "mvn", "gradle")
    if ($allowlist -notcontains $cmdBase) {
        return
    }

    if (-not $Cwd) {
        $Cwd = (Get-Location).Path
    }

    $spoolPath = $env:OPENCLAW_TERMINAL_SPOOL
    if (-not $spoolPath) {
        $spoolPath = Join-Path $env:USERPROFILE ".openclaw\terminal_spool.jsonl"
    }

    $spoolDir = [System.IO.Path]::GetDirectoryName($spoolPath)
    if ($spoolDir -and -not (Test-Path $spoolDir)) {
        New-Item -ItemType Directory -Path $spoolDir -Force | Out-Null
    }

    $payload = @{
        ts = [DateTime]::UtcNow.ToString("o")
        cmd = $trimmed
        exit_code = $ExitCode
        cwd = $Cwd
    } | ConvertTo-Json -Compress

    Add-Content -Path $spoolPath -Value $payload -Encoding UTF8
}
