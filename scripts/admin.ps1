param(
    [Parameter(Mandatory)][string]$Path,
    [string]$Method = "GET",
    $Body = $null
)

$ErrorActionPreference = "Stop"
$credPath = Join-Path $PSScriptRoot "dev_credentials.local.json"
$cachePath = Join-Path $PSScriptRoot ".admin_token.local.json"
$c = Get-Content $credPath -Raw | ConvertFrom-Json
$baseUrl = $c.base_url.TrimEnd("/")

function Get-AdminToken {
    if (Test-Path $cachePath) {
        try {
            $cached = Get-Content $cachePath -Raw | ConvertFrom-Json
            if ($cached.user_token -and $cached.expires_at) {
                $exp = [DateTimeOffset]::Parse($cached.expires_at)
                if ($exp -gt [DateTimeOffset]::UtcNow.AddMinutes(1)) {
                    return $cached.user_token
                }
            }
        } catch {}
    }
    $loginBody = @{ username = $c.admin.username; password = $c.admin.password } | ConvertTo-Json
    $resp = Invoke-RestMethod -Uri "$baseUrl/v1/auth/login" -Method POST -Body $loginBody -ContentType "application/json"
    @{ user_token = $resp.user_token; expires_at = $resp.expires_at } | ConvertTo-Json | Set-Content $cachePath -Encoding UTF8
    return $resp.user_token
}

function Invoke-AdminRequest([string]$Token) {
    $req = @{
        Uri = "$baseUrl$Path"
        Method = $Method
        Headers = @{ Authorization = "Bearer $Token" }
    }
    if ($Body) {
        $req.Body = ($Body | ConvertTo-Json -Depth 10)
        $req.ContentType = "application/json"
    }
    return Invoke-RestMethod @req
}

$token = Get-AdminToken
try {
    Invoke-AdminRequest -Token $token
} catch {
    if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 401) {
        Remove-Item $cachePath -ErrorAction SilentlyContinue
        $token = Get-AdminToken
        Invoke-AdminRequest -Token $token
    } else {
        throw
    }
}
