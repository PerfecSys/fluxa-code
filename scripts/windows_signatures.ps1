# The Windows build's signatures, as PerfecSys LLC, with Azure Artifact Signing: the release
# workflow's (.github/workflows/release.yml). Only its "signing" job may ask Azure for one.
#
#   windows_signatures.ps1 tools -Dir <folder>
#       Microsoft's signtool and Azure's plug-in for it, and <folder>\sign.cmd, which signs the files it
#       is given: windows_installer.nsi calls it for the uninstaller and the installer. No password
#       anywhere: the plug-in uses the workflow's sign-in to Azure (azure/login).
#   windows_signatures.ps1 sign -Dir <folder> -App <the app> -List <file>
#       Signs the .exe, .dll and .pyd that PyInstaller left with no signature and writes which ones
#       those were. The others keep their makers' (Microsoft's, Python's).
#   windows_signatures.ps1 check -Setup <setup.exe> -App <the installed folder> -List <that file>
#       Before anything is published. The installer, the uninstaller and every file of the list: valid,
#       the publisher's and with a timestamp (without one a signature ends with its certificate, which
#       lasts three days). Every other .exe, .dll and .pyd: valid, whoever signed it.
param(
  [Parameter(Mandatory, Position = 0)][ValidateSet('tools', 'sign', 'check')][string] $Step,
  [string] $Dir,
  [string] $App,
  [string] $List,
  [string] $Setup,
  [string] $Publisher = 'PerfecSys LLC'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # Invoke-WebRequest's bar makes it many times slower
$wants = @{ tools = @('Dir'); sign = @('Dir', 'App', 'List'); check = @('Setup', 'App', 'List') }[$Step]
foreach ($name in $wants) { if (-not (Get-Variable $name -ValueOnly)) { throw "$Step needs -$name" } }

# Whether the file itself carries a signature (its PE header's certificate table). Windows also answers
# "Valid" for a file its own catalogues know, signed or not, and shows the catalogue's signature first.
function Test-Carried([string] $path) {
  $file = [IO.File]::OpenRead($path)
  try {
    $read = [IO.BinaryReader]::new($file)
    $file.Position = 0x3C; $optional = $read.ReadInt32() + 24
    $file.Position = $optional; $directories = if ($read.ReadUInt16() -eq 0x20B) { 112 } else { 96 }  # 64 or 32 bits
    $file.Position = $optional + $directories + 4 * 8 + 4
    return $read.ReadUInt32() -gt 0
  } finally { $file.Dispose() }
}
function Get-Programs([string] $folder) {
  Get-ChildItem -LiteralPath $folder -Recurse -File | Where-Object { $_.Extension -in '.exe', '.dll', '.pyd' }
}

if ($Step -eq 'tools') {
  # refused unless they are exactly the packages checked when this was written (FluxaNow's too)
  $packages = @(
    @{ id = 'microsoft.windows.sdk.buildtools'; version = '10.0.26100.4188'; sha256 = '180deb372659029864c10a0c04787833234d64aacd1d2c0661d2c00295d8e022' },
    @{ id = 'microsoft.artifactsigning.client'; version = '1.0.151'; sha256 = '35375a4bc4e1102da729fc3d8d9925f774c3baae6b8b7ff6398d948ca9ab0d8a' }
  )
  New-Item -ItemType Directory -Force $Dir | Out-Null
  $Dir = (Resolve-Path $Dir).Path
  foreach ($p in $packages) {
    $zip = Join-Path $Dir "$($p.id).zip"
    Invoke-WebRequest -UseBasicParsing -OutFile $zip `
      -Uri "https://api.nuget.org/v3-flatcontainer/$($p.id)/$($p.version)/$($p.id).$($p.version).nupkg"
    $hash = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLowerInvariant()
    if ($hash -ne $p.sha256) { throw "$($p.id) $($p.version) is not the package that was checked (SHA-256 $hash)" }
    Expand-Archive -Path $zip -DestinationPath (Join-Path $Dir $p.id) -Force
  }
  $signtool = Join-Path $Dir 'microsoft.windows.sdk.buildtools\bin\10.0.26100.0\x64\signtool.exe'
  $plugin = Join-Path $Dir 'microsoft.artifactsigning.client\bin\x64\Azure.CodeSigning.Dlib.dll'
  foreach ($f in $signtool, $plugin) { if (-not (Test-Path $f)) { throw "missing $f" } }
  $metadata = Join-Path $Dir 'metadata.json'
  # only the Azure CLI's sign-in is used: trying the others is slow on a build server
  $json = @{
    Endpoint = 'https://eus.codesigning.azure.net'
    CodeSigningAccountName = 'PerfecSys'
    CertificateProfileName = 'PerfecSys-Public'
    ExcludeCredentials = @('EnvironmentCredential', 'ManagedIdentityCredential', 'WorkloadIdentityCredential',
      'SharedTokenCacheCredential', 'VisualStudioCredential', 'VisualStudioCodeCredential',
      'AzurePowerShellCredential', 'AzureDeveloperCliCredential', 'InteractiveBrowserCredential')
  } | ConvertTo-Json
  [IO.File]::WriteAllText($metadata, $json)  # with no BOM
  # three tries: the timestamp comes from a server that at times doesn't answer
  [IO.File]::WriteAllText((Join-Path $Dir 'sign.cmd'), (@(
    '@echo off',
    'for /l %%i in (1,1,3) do (',
    "  `"$signtool`" sign /v /fd SHA256 /tr http://timestamp.acs.microsoft.com /td SHA256 /d `"Fluxa Code`" /dlib `"$plugin`" /dmdf `"$metadata`" %* && exit /b 0",
    '  echo signing failed, try %%i of 3',
    ')',
    'exit /b 1',
    '') -join "`r`n"))
  exit 0
}

$App = (Resolve-Path $App).Path
$List = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($List)  # .NET has a current folder of its own

if ($Step -eq 'sign') {
  $unsigned = @()
  foreach ($f in Get-Programs $App) {
    if (-not (Test-Carried $f.FullName)) { $unsigned += $f.FullName; continue }
    # Never over a signature that doesn't hold: that file isn't the one its maker shipped.
    $s = Get-AuthenticodeSignature -LiteralPath $f.FullName
    if ($s.Status -ne 'Valid') { throw "$($f.FullName): $($s.Status), signed by $($s.SignerCertificate.Subject)" }
  }
  if ($unsigned -notcontains (Join-Path $App 'FluxaCode.exe')) { throw "no unsigned FluxaCode.exe in $App" }
  Write-Host "$($unsigned.Count) files to sign"
  & (Join-Path $Dir 'sign.cmd') @unsigned
  if ($LASTEXITCODE) { throw "signing failed ($LASTEXITCODE)" }
  [IO.File]::WriteAllLines($List, [string[]]($unsigned | ForEach-Object { $_.Substring($App.Length + 1) }))
  exit 0
}

$script:problems = 0
function Problem([string] $what) { Write-Host "::error::$what"; $script:problems++ }

function Test-Signature([string] $path, [bool] $ours) {
  $s = Get-AuthenticodeSignature -LiteralPath $path
  $who = if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { 'nobody' }
  if ($s.Status -ne 'Valid') { Problem "${path}: $($s.Status), signed by $who"; return }
  if (-not (Test-Carried $path)) { Problem "${path}: no signature of its own, only in this Windows' catalogues"; return }
  if ($ours) {
    if ($who -notmatch "(^|, )O=`"?$([regex]::Escape($Publisher))`"?(,|$)") { Problem "${path}: signed by $who, not by $Publisher"; return }
    if (-not $s.TimeStamperCertificate) { Problem "${path}: no timestamp"; return }
  }
  Write-Host "ok  $path  ($who)"
}

$ours = @(Get-Content -LiteralPath $List | Where-Object { $_ })
if ($ours -notcontains 'FluxaCode.exe') { Problem "FluxaCode.exe isn't in $List" }
$ours += 'Uninstall.exe'
foreach ($name in $ours) { if (-not (Test-Path -LiteralPath (Join-Path $App $name))) { Problem "$name was not installed" } }

Test-Signature (Resolve-Path $Setup).Path $true
$files = @(Get-Programs $App)
foreach ($f in $files) { Test-Signature $f.FullName ($ours -contains $f.FullName.Substring($App.Length + 1)) }

if ($script:problems) { Write-Host "$($script:problems) problem(s) in $($files.Count + 1) files"; exit 1 }
Write-Host "OK: $($files.Count + 1) files signed, $($ours.Count + 1) of them by $Publisher"
exit 0
