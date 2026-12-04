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
& $Python -m PyInstaller --noconfirm --onefile --name "Vehicle Runtime Builder" --paths $root --paths $launcher --paths (Join-Path $root "tools") --collect-binaries keystone --distpath $dist --workpath $build --specpath $build (Join-Path $native "runtime_entry.py")
if ($LASTEXITCODE -ne 0) { throw "The bundled vehicle builder did not compile." }
