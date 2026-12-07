param(
    [Parameter(Mandatory)][string]$Output,
    [string]$LauncherRoot = (Join-Path $PSScriptRoot "Vehicle Mod Loader"),
    [string[]]$Package = @()
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$app = Join-Path $LauncherRoot "Groundwork Mod Launcher.exe"
$builder = Join-Path $LauncherRoot "NativeLauncher/dist/Vehicle Runtime Builder.exe"
$files = [ordered]@{
    "Groundwork Mod Launcher.exe" = $app
    "Launcher licence.txt" = Join-Path $PSScriptRoot "LICENSE"
    "CREDITS.md" = Join-Path $PSScriptRoot "CREDITS.md"
}
foreach ($path in $files.Values) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Run build.ps1 first. Missing $path." }
}
if (-not [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($app)).GetManifestResourceInfo("VehicleRuntimeBuilder")) {
    throw "Run build.ps1 to produce the standalone launcher."
}
if ($Package.Count -and -not (Test-Path -LiteralPath $builder -PathType Leaf)) {
    throw "Run build.ps1 first. Missing the package validation tool $builder."
}
foreach ($path in $Package) {
    $file = Get-Item -LiteralPath $path
    if ($file.PSIsContainer -or $file.Extension -notin @(".gwsvehicle", ".gwsmod", ".groundwork-simulator-map")) {
        throw "Choose a Groundwork vehicle, placement, runtime package or map archive."
    }
    $entry = "Packages/" + $file.Name
    if ($files.Contains($entry)) { throw "Duplicate package filename $($file.Name)." }
    & $builder --author check $file.FullName
    if ($LASTEXITCODE -ne 0) { throw "Package validation failed for $($file.Name)." }
    $files[$entry] = $file.FullName
}

$readme = @'
Groundwork Mod Launcher for Windows x64

Extract and open Groundwork Mod Launcher.exe. The runtime builder is built into the launcher. No Python installation is required.

If the archive includes a Packages folder, add the packages you want through Mods. Select your worksite and enabled mods in Play. Vehicles with dealer entries can be bought in the game.

To add vehicle mods to an existing worksite, use Your saves > Use existing save and follow the prompts to create a copy. Keep the original worksite and select the packages the copy requires. For the latest instructions, see https://github.com/DA-AshleyJ/groundwork-mod-launcher.

Check the mod's release notes for its required game version.
'@

$target = [IO.Path]::GetFullPath($Output)
$pending = $target + "." + [Guid]::NewGuid().ToString("N") + ".tmp"
$stream = [IO.File]::Open($pending, [IO.FileMode]::CreateNew)
try {
    $archive = [IO.Compression.ZipArchive]::new($stream, [IO.Compression.ZipArchiveMode]::Create, $true)
    try {
        foreach ($entry in $files.Keys) {
            $compressed = $entry.StartsWith("Packages/")
            $level = if ($compressed) { [IO.Compression.CompressionLevel]::NoCompression } else { [IO.Compression.CompressionLevel]::Optimal }
            [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, $files[$entry], $entry, $level) | Out-Null
        }
        $writer = [IO.StreamWriter]::new($archive.CreateEntry("Start here.txt").Open(), [Text.UTF8Encoding]::new($false))
        try { $writer.WriteLine($readme) } finally { $writer.Dispose() }
    } finally { $archive.Dispose() }
    $stream.Dispose()
    [IO.File]::Move($pending, $target)
} finally {
    $stream.Dispose()
    if ([IO.File]::Exists($pending)) { [IO.File]::Delete($pending) }
}

$hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
[IO.File]::WriteAllText($target + ".sha256", "$hash  $([IO.Path]::GetFileName($target))`n", [Text.Encoding]::ASCII)
Get-Item -LiteralPath $target
