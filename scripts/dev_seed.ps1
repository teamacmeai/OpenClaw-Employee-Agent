$ErrorActionPreference = "Stop"

$credPath = Join-Path $PSScriptRoot "dev_credentials.local.json"
if (-not (Test-Path $credPath)) {
    throw "Missing $credPath. Create it (git-ignored) with base_url, admin.{username,password}, manager.{username,password}, employee.{name,email}."
}

$creds = Get-Content $credPath -Raw | ConvertFrom-Json
$baseUrl = $creds.base_url.TrimEnd("/")

if (-not $creds.admin.username -or -not $creds.admin.password) {
    throw "dev_credentials.local.json must include admin.username and admin.password."
}

# 1. Create admin via CLI (skip if already exists)
$env:OC_DEV_ADMIN_PW = $creds.admin.password
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    Push-Location (Join-Path $PSScriptRoot "..\backend")
    python -m app.cli create-admin --username $creds.admin.username --password-env OC_DEV_ADMIN_PW 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Admin '$($creds.admin.username)' already exists (or skipped)."
    } else {
        Write-Host "Created admin '$($creds.admin.username)'."
    }
} finally {
    $ErrorActionPreference = $prevEap
    Pop-Location
    Remove-Item Env:OC_DEV_ADMIN_PW -ErrorAction SilentlyContinue
}

# 2. Sign in as admin
$loginBody = @{ username = $creds.admin.username; password = $creds.admin.password } | ConvertTo-Json
$loginResp = Invoke-RestMethod -Uri "$baseUrl/v1/auth/login" -Method POST -Body $loginBody -ContentType "application/json"
$headers = @{ Authorization = "Bearer $($loginResp.user_token)" }

# 3. Create manager if configured (skip if already exists)
if ($creds.manager) {
    $staffList = Invoke-RestMethod -Uri "$baseUrl/v1/admin/staff" -Method GET -Headers $headers
    $exists = $staffList.staff | Where-Object { $_.username -eq $creds.manager.username.ToLower() }
    if ($exists) {
        Write-Host "Manager '$($creds.manager.username)' already exists."
    } else {
        $mgrBody = @{
            username = $creds.manager.username
            display_name = if ($creds.manager.display_name) { $creds.manager.display_name } else { $creds.manager.username }
            access_role = "manager"
            temp_password = $creds.manager.password
        } | ConvertTo-Json
        Invoke-RestMethod -Uri "$baseUrl/v1/admin/staff" -Method POST -Headers $headers -Body $mgrBody -ContentType "application/json" | Out-Null
        Write-Host "Created manager '$($creds.manager.username)'."
    }
}

# 4. Create test employee and print only the device enrollment code
$empName = if ($creds.employee.name) { $creds.employee.name } else { "Test Employee" }
$empEmail = if ($creds.employee.email) { $creds.employee.email } else { "employee@example.com" }
$empBody = @{ name = $empName; email = $empEmail; access_role = "employee" } | ConvertTo-Json
try {
    $emp = Invoke-RestMethod -Uri "$baseUrl/v1/admin/employees" -Method POST -Headers $headers -Body $empBody -ContentType "application/json"
} catch {
    $emps = Invoke-RestMethod -Uri "$baseUrl/v1/admin/employees" -Method GET -Headers $headers
    $emp = $emps.items | Where-Object { $_.external_ref -eq $empEmail } | Select-Object -First 1
}

$codeBody = @{ employee_id = $emp.id; kind = "device" } | ConvertTo-Json
$codeResp = Invoke-RestMethod -Uri "$baseUrl/v1/admin/enrollment-codes" -Method POST -Headers $headers -Body $codeBody -ContentType "application/json"
Write-Host "Employee device code (for desktop app): $($codeResp.code)"
