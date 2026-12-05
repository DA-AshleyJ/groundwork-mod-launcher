param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$launcher = Join-Path $root "Vehicle Mod Loader"
$native = Join-Path $launcher "NativeLauncher"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) { throw "Install the Windows .NET Framework 4.x compiler." }
$build = Join-Path $native "build"
$dist = Join-Path $native "dist"
New-Item -ItemType Directory -Path $build,$dist -Force | Out-Null
$rsp = Join-Path $build "launcher.rsp"
$artwork = Join-Path $root "docs/mod-screenshots"
$previews = @{
    "volvo-l120h" = "volvo-l120h.jpg"
    "uk-aggregate-tipper" = "uk-aggregate-tipper.jpg"
    "groundwork-pto" = "groundwork-pto-full.png"
    "blackridge-quarry" = "blackridge-quarry.jpg"
    "high-fell-quarries-v7" = "high-fell-quarries-v7.jpg"
}
$dealer = @("volvo-l120h", "uk-aggregate-tipper")
$resources = @(foreach ($entry in $previews.GetEnumerator()) {
    '/resource:"' + (Join-Path $artwork $entry.Value) + '",ModPreview.' + $entry.Key
})
$resources += foreach ($id in $dealer) {
    '/resource:"' + (Join-Path $artwork ($id + "-dealer.png")) + '",DealerPreview.' + $id
}
@(
    "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
    "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
    "/reference:System.Web.Extensions.dll", "/reference:System.IO.Compression.dll",
    "/reference:System.IO.Compression.FileSystem.dll",
    ('/out:"' + (Join-Path $launcher "Groundwork Mod Launcher.exe") + '"'),
    ('"' + (Join-Path $native "Launcher.cs") + '"'),
    ('"' + (Join-Path $native "Launcher.Layout.cs") + '"'),
    ('"' + (Join-Path $native "SaveBrowser.cs") + '"'),
    ('"' + (Join-Path $native "Authoring.cs") + '"'),
    ('"' + (Join-Path $native "MapPlacements.cs") + '"')
) + $resources | Set-Content -LiteralPath $rsp -Encoding utf8
& $csc "@$rsp"
if ($LASTEXITCODE -ne 0) { throw "The native launcher did not compile." }
$ptoBuild = Join-Path $build "PTO"
New-Item -ItemType Directory -Path $ptoBuild -Force | Out-Null
$ptoArguments = @($ptoBuild)
if (-not $env:VCToolsInstallDir) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio/Installer/vswhere.exe"
    if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) { throw "Install the Visual Studio C++ x64 build tools." }
    $installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1
    if (-not $installation) { throw "Install the Visual Studio C++ x64 build tools." }
    $ptoArguments += Join-Path $installation "VC/Auxiliary/Build/vcvars64.bat"
}
& (Join-Path $launcher "NativePTO/build_groundwork_pto.cmd") @ptoArguments
if ($LASTEXITCODE -ne 0) { throw "Groundwork PTO did not compile." }
$pto = Join-Path $ptoBuild "GroundworkPTO.dll"
$manArtwork = Join-Path $artwork "man-hooklift-dealer.png"
$tipperArtwork = Join-Path $artwork "man-tipper-dealer.png"
$flatbedArtwork = Join-Path $artwork "man-flatbed-dealer.png"
$volvoArtwork = Join-Path $artwork "volvo-l120h-dealer.png"
& $Python -m PyInstaller --noconfirm --onefile --name "Vehicle Runtime Builder" --paths $root --paths $launcher --paths (Join-Path $root "tools") --collect-binaries keystone --collect-binaries capstone --add-binary "$pto;." --add-data "$manArtwork;." --add-data "$tipperArtwork;." --add-data "$flatbedArtwork;." --add-data "$volvoArtwork;." --distpath $dist --workpath $build --specpath $build (Join-Path $native "runtime_entry.py")
if ($LASTEXITCODE -ne 0) { throw "The bundled vehicle builder did not compile." }
