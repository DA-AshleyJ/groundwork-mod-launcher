# Run with Windows PowerShell against the compiled fleet installer and its portable build.
param(
    [Parameter(Mandatory=$true)][string]$BuildDirectory,
    [Parameter(Mandatory=$true)][string]$CurrentVehicle,
    [Parameter(Mandatory=$true)][string]$PreviousVehicle
)
$ErrorActionPreference = 'Stop'
foreach ($kind in @('Fleet-Setup','GitHub-Windows-x64')) {
    $path = Join-Path $BuildDirectory "Groundwork-Mod-Launcher-$kind.exe"
    $assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($path))
    $store = $assembly.GetType('GroundworkLauncher.Store', $true)
    $flags = [Reflection.BindingFlags]'Static,NonPublic'
    $needs = $store.GetMethod('NeedsDownload', $flags)
    $matches = $store.GetMethod('MatchesRelease', $flags)
    $version = $assembly.GetType('GroundworkLauncher.GitHubCatalogue').GetField('LauncherPreview',$flags).GetRawConstantValue()
    $mod = [Activator]::CreateInstance($assembly.GetType('GroundworkLauncher.Mod'), $true)
    $pkg = [Activator]::CreateInstance($assembly.GetType('GroundworkLauncher.GitHubPackage'), $true)
    $pkg.File = 'volvo-ec950el.gwsvehicle'
    $mod.Id = $pkg.Id = 'volvo-ec950el'
    $mod.Category = $pkg.Category = 'Vehicles'
    $mod.File = $CurrentVehicle
    $pkg.Content = (Get-FileHash -LiteralPath $PreviousVehicle).Hash.ToLowerInvariant()
    $pkg.Tag = "launcher-preview-$($version-1)"
    $inputs = @($mod,$pkg)
    if ($matches.Invoke($null,$inputs)) { throw 'Mismatched downloaded content passed validation' }
    if ($needs.Invoke($null,$inputs) -ne ($kind -ne 'Fleet-Setup')) { throw 'Older catalogue handling failed' }
    $mod.File = $PreviousVehicle
    if ($needs.Invoke($null,$inputs)) { throw 'Previous package already matches its release' }
    $pkg.Content = (Get-FileHash -LiteralPath $CurrentVehicle).Hash.ToLowerInvariant()
    if (!$needs.Invoke($null,$inputs)) { throw 'Unrelated local copy prevented an update' }
    $mod.File = $CurrentVehicle
    if ($needs.Invoke($null,$inputs)) { throw 'Current vehicle matches' }
    $pkg.Content = (Get-FileHash -LiteralPath $PreviousVehicle).Hash.ToLowerInvariant()
    foreach ($tag in @("launcher-preview-$version","launcher-preview-$($version+1)",'custom')) {
        $pkg.Tag = $tag
        if (!$needs.Invoke($null,$inputs)) { throw "Update unexpectedly blocked for $tag" }
    }
    Write-Output "$kind passed catalogue and download integrity checks"
}
