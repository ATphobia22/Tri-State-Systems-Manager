#requires -Version 5.1
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$InstallFerryLlm,
    [switch]$InstallLlmCli,
    [switch]$InstallRustToolchain,
    [switch]$InstallPython,
    [string]$ReceiptPath = (Join-Path $env:LOCALAPPDATA 'TriStateSystemsManager\toolchain-receipt.json')
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-CommandPath {
    param([Parameter(Mandatory = $true)][string]$Name)
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($null -eq $command) { return $null }
    return $command.Source
}

function Invoke-WingetInstall {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param(
        [Parameter(Mandatory = $true)][string]$PackageId,
        [Parameter(Mandatory = $true)][string]$DisplayName
    )
    $winget = Get-CommandPath -Name 'winget.exe'
    if (-not $winget) { throw "winget.exe is required to install $DisplayName. Install App Installer from Microsoft Store first." }
    if ($PSCmdlet.ShouldProcess($DisplayName, "Install package $PackageId with winget")) {
        & $winget install --exact --id $PackageId --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
        if ($LASTEXITCODE -ne 0) { throw "winget installation failed for $PackageId with exit code $LASTEXITCODE." }
    }
}

if ($env:OS -ne 'Windows_NT') { throw 'This installer supports Windows only.' }
if ([Environment]::Is64BitOperatingSystem -ne $true) { throw 'The TSM AI toolchain currently supports Windows x64 only.' }
if (-not ($InstallFerryLlm -or $InstallLlmCli -or $InstallRustToolchain -or $InstallPython)) {
    throw 'Select at least one optional tool with -InstallFerryLlm, -InstallLlmCli, -InstallRustToolchain or -InstallPython.'
}

if ($WhatIfPreference) {
    if ($InstallFerryLlm) { Write-Output 'Would install Rustup if needed, then FerryLLM CLI 0.3.2.' }
    if ($InstallLlmCli) { Write-Output 'Would install Python 3.12 if needed, pipx, then llm CLI 0.38.' }
    if ($InstallRustToolchain) { Write-Output 'Would install Rustup if cargo is unavailable.' }
    if ($InstallPython) { Write-Output 'Would install Python 3.12 if py.exe is unavailable.' }
    return
}

$actions = [System.Collections.Generic.List[string]]::new()

if ($InstallFerryLlm -or $InstallRustToolchain) {
    if (-not (Get-CommandPath -Name 'cargo.exe')) {
        Invoke-WingetInstall -PackageId 'Rustlang.Rustup' -DisplayName 'Rustup toolchain'
        $cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
        if (Test-Path -LiteralPath $cargoBin) {
            $env:Path = "$cargoBin;$env:Path"
            $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            if (($userPath -split ';') -notcontains $cargoBin) {
                [Environment]::SetEnvironmentVariable('Path', "$cargoBin;$userPath", 'User')
            }
        }
    }
    if (-not (Get-CommandPath -Name 'cargo.exe')) {
        throw 'Rustup was installed but cargo.exe is not available in this process. Restart PowerShell and rerun this script.'
    }
    $actions.Add('rustup-present')
}

if ($InstallPython -or $InstallLlmCli) {
    if (-not (Get-CommandPath -Name 'py.exe')) {
        Invoke-WingetInstall -PackageId 'Python.Python.3.12' -DisplayName 'Python 3.12'
    }
    $python = Get-CommandPath -Name 'py.exe'
    if (-not $python) { throw 'Python launcher py.exe is not available. Restart PowerShell and rerun this script.' }
    $actions.Add('python-present')
}

if ($InstallLlmCli) {
    $pipx = Get-CommandPath -Name 'pipx.exe'
    if (-not $pipx) {
        & $python -3.12 -m pip install --user --upgrade pipx
        if ($LASTEXITCODE -ne 0) { throw 'pipx installation failed.' }
        $userBase = (& $python -3.12 -m site --user-base | Select-Object -Last 1).Trim()
        $userScripts = Join-Path $userBase 'Scripts'
        if (Test-Path -LiteralPath $userScripts) {
            $env:Path = "$userScripts;$env:Path"
            $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            if (($userPath -split ';') -notcontains $userScripts) {
                [Environment]::SetEnvironmentVariable('Path', "$userScripts;$userPath", 'User')
            }
        }
        $pipx = Get-CommandPath -Name 'pipx.exe'
    }
    if (-not $pipx) { throw 'pipx.exe is not available. Restart PowerShell and rerun this script.' }
    if ($PSCmdlet.ShouldProcess('LLM CLI (Apache-2.0)', 'Install with pipx')) {
        & $pipx install 'llm==0.38'
        if ($LASTEXITCODE -ne 0) { throw "pipx install llm failed with exit code $LASTEXITCODE." }
    }
    $pipxBin = (& $pipx environment --value PIPX_BIN_DIR 2>$null | Select-Object -Last 1)
    if ($pipxBin -and (Test-Path -LiteralPath $pipxBin)) { $env:Path = "$pipxBin;$env:Path" }
    if (-not (Get-CommandPath -Name 'llm.exe')) { throw 'LLM CLI installation did not produce llm.exe on PATH.' }
    $actions.Add('llm-cli-installed')
}

if ($InstallFerryLlm) {
    if ($PSCmdlet.ShouldProcess('FerryLLM (MIT)', 'Install Rust CLI with cargo')) {
        & cargo install ferryllm --version 0.3.2 --locked
        if ($LASTEXITCODE -ne 0) { throw "cargo install ferryllm failed with exit code $LASTEXITCODE." }
    }
    $cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
    if (Test-Path -LiteralPath $cargoBin) { $env:Path = "$cargoBin;$env:Path" }
    $ferryllm = Get-CommandPath -Name 'ferryllm.exe'
    if (-not $ferryllm) { throw 'FerryLLM installation did not produce ferryllm.exe on PATH.' }
    $configPath = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\config\llm\ferryllm.toml'))
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) { throw "FerryLLM configuration not found: $configPath" }
    & $ferryllm check-config --config $configPath
    if ($LASTEXITCODE -ne 0) { throw "FerryLLM rejected the TSM configuration with exit code $LASTEXITCODE." }
    $actions.Add('ferryllm-installed-and-config-validated')
}

$receiptDirectory = Split-Path -Parent $ReceiptPath
New-Item -ItemType Directory -Path $receiptDirectory -Force | Out-Null
$receipt = [ordered]@{
    schemaVersion = '1.0.0'
    product = 'Tri-State Systems Manager optional LLM toolchain'
    installedAtUtc = [DateTime]::UtcNow.ToString('o')
    operatingSystem = [Environment]::OSVersion.VersionString
    architecture = 'x64'
    actions = @($actions)
    executables = [ordered]@{
        cargo = Get-CommandPath -Name 'cargo.exe'
        ferryllm = Get-CommandPath -Name 'ferryllm.exe'
        py = Get-CommandPath -Name 'py.exe'
        pipx = Get-CommandPath -Name 'pipx.exe'
        llm = Get-CommandPath -Name 'llm.exe'
    }
    credentialProvisioning = 'not-performed'
    networkListener = 'not-started'
}
$receipt | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $ReceiptPath -Encoding UTF8
Write-Host "TSM optional LLM toolchain receipt: $ReceiptPath"
Write-Host 'No provider credentials were created or stored. FerryLLM was not started.'
