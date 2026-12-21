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
        $pipxBin = Join-Path $env:USERPROFILE '.local\bin'
        if (Test-Path -LiteralPath $pipxBin) { $env:Path = "$pipxBin;$env:Path" }
        $pipx = Get-CommandPath -Name 'pipx.exe'
    }
    if (-not $pipx) { throw 'pipx.exe is not available. Restart PowerShell and rerun this script.' }
    if ($PSCmdlet.ShouldProcess('LLM CLI (Apache-2.0)', 'Install with pipx')) {
        & $pipx install llm
        if ($LASTEXITCODE -ne 0) { throw "pipx install llm failed with exit code $LASTEXITCODE." }
    }
    $pipxBin = (& $pipx environment --value PIPX_BIN_DIR 2>$null | Select-Object -Last 1)
    if ($pipxBin -and (Test-Path -LiteralPath $pipxBin)) { $env:Path = "$pipxBin;$env:Path" }
    if (-not (Get-CommandPath -Name 'llm.exe')) { throw 'LLM CLI installation did not produce llm.exe on PATH.' }
    $actions.Add('llm-cli-installed')
}

if ($InstallFerryLlm) {
    if ($PSCmdlet.ShouldProcess('FerryLLM (MIT)', 'Install Rust CLI with cargo')) {
        & cargo install ferryllm --locked
        if ($LASTEXITCODE -ne 0) { throw "cargo install ferryllm failed with exit code $LASTEXITCODE." }
    }
    $cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
    if (Test-Path -LiteralPath $cargoBin) { $env:Path = "$cargoBin;$env:Path" }
    if (-not (Get-CommandPath -Name 'ferryllm.exe')) { throw 'FerryLLM installation did not produce ferryllm.exe on PATH.' }
    $actions.Add('ferryllm-installed')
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
