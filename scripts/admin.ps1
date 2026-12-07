param([Parameter(Mandatory)][string]$Path, [string]$Method = "GET", $Body = $null)
$c = Get-Content (Join-Path $PSScriptRoot "dev_credentials.local.json") -Raw | ConvertFrom-Json
$req = @{ Uri = "$($c.base_url)$Path"; Method = $Method
          Headers = @{ Authorization = "Bearer $($c.admin_user_token)" } }
if ($Body) { $req.Body = ($Body | ConvertTo-Json -Depth 10); $req.ContentType = "application/json" }
Invoke-RestMethod @req