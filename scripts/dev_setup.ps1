param(
    [string]$BaseUrl = "http://127.0.0.1:8000",
    [string]$AdminEmail = "admin@example.com",
    [string]$AdminName = "Admin",
    [string]$EmployeeEmail = "employee@example.com",
    [string]$EmployeeName = "Test Employee"
)

$ErrorActionPreference = "Stop"

Push-Location (Join-Path $PSScriptRoot "..\backend")
try {
    $cliOut = python -m app.cli create-admin --email $AdminEmail --name $AdminName 2>&1 | Out-String
} finally {
    Pop-Location
}

if ($cliOut -match "Enrollment code \(shown once\):\s*([A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4})") {
    $adminEnrollCode = $Matches[1]
} else {
    Write-Error "Could not parse admin enrollment code from CLI output:`n$cliOut"
    exit 1
}

$adminSession = Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/enroll" `
    -ContentType "application/json" `
    -Body (@{ code = $adminEnrollCode } | ConvertTo-Json)

$adminToken = $adminSession.user_token
$headers = @{ Authorization = "Bearer $adminToken" }

$adminWebCode = (Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/me/web-login-code" `
    -Headers $headers).code

try {
    $emp = Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/admin/employees" `
        -Headers $headers -ContentType "application/json" `
        -Body (@{ email = $EmployeeEmail; name = $EmployeeName; access_role = "employee" } | ConvertTo-Json)
    $empId = $emp.id
} catch {
    Push-Location (Join-Path $PSScriptRoot "..\backend")
    try {
        $empId = (python -c "from app.db.pool import connection; conn = connection().__enter__(); row = conn.execute('SELECT id FROM employees WHERE display_name = %s', ('$EmployeeName',)).fetchone(); print(row[0] if row else '')").Trim()
    } finally {
        Pop-Location
    }
    if (-not $empId) { throw }
}

$empDeviceCode = (Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/admin/enrollment-codes" `
    -Headers $headers -ContentType "application/json" `
    -Body (@{ employee_id = $empId; kind = "device" } | ConvertTo-Json)).code

$empWebCode = (Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/admin/enrollment-codes" `
    -Headers $headers -ContentType "application/json" `
    -Body (@{ employee_id = $empId; kind = "user_only" } | ConvertTo-Json)).code

Write-Host ""
Write-Host "=== OpenClaw Dev Credentials ===" -ForegroundColor Cyan
Write-Host "Admin user_token      : $adminToken"
Write-Host "Admin web login code  : $adminWebCode  (valid 120s, or use $BaseUrl/login?code=$adminWebCode)"
Write-Host "Employee device code  : $empDeviceCode (for desktop / collector)"
Write-Host "Employee web code     : $empWebCode    (for web portal)"
Write-Host "================================" -ForegroundColor Cyan

$global:AdminToken = $adminToken
$global:EmpDeviceCode = $empDeviceCode

$creds = [ordered]@{
  base_url = $BaseUrl
  admin_user_token = $adminToken
  employee_device_code = $empDeviceCode
  employee_web_code = $empWebCode
  created_at = (Get-Date).ToString("s")
}
$credPath = Join-Path $PSScriptRoot "dev_credentials.local.json"
$creds | ConvertTo-Json | Set-Content -Path $credPath -Encoding UTF8
Write-Host "Saved to $credPath. Use .\admin.ps1 to call the API."