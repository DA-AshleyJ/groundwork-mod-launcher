param(
    [string]$Python = "python",
    [string]$OutputRoot = $PSScriptRoot,
    [string]$ReleaseKeyFile,
    [string]$FleetPackagesDirectory,
    [switch]$CranePreview
)
$ErrorActionPreference = "Stop"
$launcherDefines = @()
if ($CranePreview) {
    if (!$FleetPackagesDirectory -or !(Test-Path -LiteralPath (Join-Path $FleetPackagesDirectory "liebherr-ltm1050.gwsvehicle") -PathType Leaf)) {
        throw "The private crane launcher requires the Liebherr LTM 1050 vehicle package."
    }
    $launcherDefines = @("/define:GROUNDWORK_CRANE_PREVIEW")
}
function Invoke-BuildBatch([string]$File, [string[]]$Arguments) {
    $command = 'call "' + $File + '" ' + (($Arguments | ForEach-Object { '"' + $_ + '"' }) -join ' ')
    & $env:ComSpec /d /c $command
}
$releaseKeyArgs = @()
if ($ReleaseKeyFile) {
    $key = Get-Item -LiteralPath $ReleaseKeyFile
    if ($key.PSIsContainer -or $key.Length -ne 32) {
        throw "The release package key must contain exactly 32 bytes."
    }
    $keyId = (Get-FileHash -LiteralPath $key.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($key.Name -cne "$keyId.key") {
        throw "Name the release package key after its lowercase SHA-256 digest."
    }
    $releaseKeyArgs = @("--add-data", ($key.FullName + ";Release Package Keys"))
}
$root = $PSScriptRoot
$launcher = Join-Path $root "Vehicle Mod Loader"
$native = Join-Path $launcher "NativeLauncher"
$csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) { throw "Install the Windows .NET Framework 4.x compiler." }
$application = Join-Path $OutputRoot "Vehicle Mod Loader"
$build = Join-Path $application "NativeLauncher/build"
$dist = Join-Path $application "NativeLauncher/dist"
New-Item -ItemType Directory -Path $build,$dist -Force | Out-Null
$ptoBuild = Join-Path $build "PTO"
New-Item -ItemType Directory -Path $ptoBuild -Force | Out-Null
$vcvars = ""
if (-not $env:VCToolsInstallDir) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} "Microsoft Visual Studio/Installer/vswhere.exe"
    if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) { throw "Install the Visual Studio C++ x64 build tools." }
    $installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | Select-Object -First 1
    if (-not $installation) { throw "Install the Visual Studio C++ x64 build tools." }
    $vcvars = Join-Path $installation "VC/Auxiliary/Build/vcvars64.bat"
}
$buildPto = Join-Path $launcher "NativePTO/build_groundwork_pto.cmd"
Invoke-BuildBatch $buildPto @($ptoBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "Groundwork PTO did not compile." }
$pto = Join-Path $ptoBuild "GroundworkPTO.dll"
$steamBuild = Join-Path $build "Steam01410"
New-Item -ItemType Directory -Path $steamBuild -Force | Out-Null
Invoke-BuildBatch $buildPto @($steamBuild, $vcvars, "0.1.4.10")
if ($LASTEXITCODE -ne 0) { throw "Groundwork Steam 0.1.4.10 PTO did not compile." }
Invoke-BuildBatch (Join-Path $launcher "Steam01410/build_cargo.cmd") @($steamBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "Groundwork Steam 0.1.4.10 cargo did not compile." }
Invoke-BuildBatch (Join-Path $launcher "Steam01410/EC530EL/build.cmd") @($steamBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "The Volvo EC530EL controller did not compile." }
Invoke-BuildBatch (Join-Path $launcher "Steam01410/build_crane_panel.cmd") @($steamBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "The Liebherr crane panel did not compile." }
Invoke-BuildBatch (Join-Path $launcher "Steam01410/build_ewr.cmd") @($steamBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "The EWR130E wheel controller did not compile." }
Invoke-BuildBatch (Join-Path $launcher "Steam01410/build_cab_camera.cmd") @($steamBuild, $vcvars)
if ($LASTEXITCODE -ne 0) { throw "The cab camera did not compile." }
$fwBuild = Join-Path $steamBuild "FW30X"
$fwSource = Join-Path $launcher "Steam01410/FW30X"
$fwAssets = if ($FleetPackagesDirectory) { $FleetPackagesDirectory } else { Join-Path $root "downloads" }
New-Item -ItemType Directory -Path $fwBuild -Force | Out-Null
& $Python (Join-Path $fwSource "recordings.py") (Join-Path $fwAssets "fellward-f30x.gwsvehicle") $fwBuild
if ($LASTEXITCODE) { throw "Supply fellward-f30x.gwsvehicle as described in docs/FW30X.md." }
Invoke-BuildBatch (Join-Path $fwSource "build.cmd") @($fwBuild, $vcvars)
if ($LASTEXITCODE) { throw "FW30X native build failed." }
$fwBinaries = foreach ($name in @("ec530_levelling.dll", "GroundworkCabCamera.dll")) {
    "--add-binary"
    (Join-Path $fwBuild $name) + ";Steam01410/FW30X"
}
$largeBuild = Join-Path $steamBuild "FW46X"
$largeSource = Join-Path $launcher "Steam01410/FW46X"
$largeAssets = if ($FleetPackagesDirectory) { $FleetPackagesDirectory } else { Join-Path $root "downloads" }
New-Item -ItemType Directory -Path $largeBuild -Force | Out-Null
& $Python (Join-Path $largeSource "recordings.py") (Join-Path $largeAssets "fellward-f46x.gwsvehicle") $largeBuild
if ($LASTEXITCODE) { throw "Supply fellward-f46x.gwsvehicle as described in docs/FW46X.md." }
Invoke-BuildBatch (Join-Path $largeSource "build.cmd") @($largeBuild, $vcvars)
if ($LASTEXITCODE) { throw "FW46X native build failed." }
$largeBinaries = foreach ($name in @("ec530_levelling.dll", "GroundworkCabCamera.dll")) {
    "--add-binary"
    (Join-Path $largeBuild $name) + ";Steam01410/FW46X"
}
$steamBinaries = foreach ($name in @("GroundworkPTO.dll", "tipper_bed.dll", "tipper_visual.dll",
        "tipper_walk.dll", "dada.dll", "man_tipper_visual.dll", "man_drag_actuator.dll", "ec530_levelling.dll",
        "GroundworkCranePanel.dll", "EwrWheels.dll", "GroundworkCabCamera.dll")) {
    "--add-binary"
    (Join-Path $steamBuild $name) + ";Steam01410"
}
$artwork = Join-Path $root "docs/mod-screenshots"
$manArtwork = Join-Path $artwork "man-hooklift-dealer.png"
$tipperArtwork = Join-Path $artwork "man-tipper-dealer.png"
$flatbedArtwork = Join-Path $artwork "man-flatbed-dealer.png"
$cargoArtwork = foreach ($name in @("dropside","cage","bolster")) {
    "--add-data"
    (Join-Path $artwork "man-$name-dealer.png") + ";."
}
$volvoArtwork = Join-Path $artwork "volvo-l120h-dealer.png"
$aggregateArtwork = Join-Path $artwork "uk-aggregate-tipper-dealer.png"
$lightLayout = Join-Path $launcher "Steam01410/man-vehicle-lights.ron"
$hookMotion = Join-Path $launcher "Steam01410/truck-hook-motion.bin"
$volvoDash = Join-Path $launcher "Steam01410/volvo-dash-art.zip"
$excavatorArt = Join-Path $launcher "Steam01410/EC530EL/ec530_instrument.zip"
$excavatorLights = Join-Path $launcher "Steam01410/EC530EL/ec530_lights.ron"
& $Python -m PyInstaller --noconfirm --onefile --name "Vehicle Runtime Builder" --paths $root --paths $launcher --paths (Join-Path $root "tools") --paths (Join-Path $root "runtime") --paths (Join-Path $launcher "Steam01410") --collect-binaries keystone --collect-binaries capstone --add-binary "$pto;." @steamBinaries @fwBinaries @largeBinaries @releaseKeyArgs --add-data "$manArtwork;." --add-data "$tipperArtwork;." --add-data "$flatbedArtwork;." @cargoArtwork --add-data "$volvoArtwork;." --add-data "$aggregateArtwork;." --add-data "$lightLayout;Steam01410" --add-data "$hookMotion;Steam01410" --add-data "$volvoDash;." --add-data "$excavatorArt;EC530EL" --add-data "$excavatorLights;EC530EL" --distpath $dist --workpath $build --specpath $build (Join-Path $native "runtime_entry.py")
if ($LASTEXITCODE -ne 0) { throw "The bundled vehicle builder did not compile." }

$rake = Join-Path $launcher "Rake"
& $Python (Join-Path $rake "build_plugin.py") $dist
if ($LASTEXITCODE) { throw "Rake plugin compilation failed." }
& $Python -m PyInstaller --noconfirm --onefile --name "RakeBuilder" --distpath $dist --workpath $build --specpath $build (Join-Path $rake "prepare_rake.py")
if ($LASTEXITCODE) { throw "Rake session builder compilation failed." }

$rail = Join-Path $launcher 'BeckdaleRail'
& (Join-Path $rail 'driver/build.cmd')
if ($LASTEXITCODE) {throw 'Rail DLL build failed'}
Copy-Item -LiteralPath "$rail/driver/RailDriver.dll" -Destination "$rail/assets/RailDriver.dll" -Force
& $Python -m PyInstaller --noconfirm --onefile --name RailBuilder --paths $root --paths $launcher --paths "$launcher/Steam01410" --paths "$root/runtime" --paths "$root/tools" --collect-binaries keystone --collect-binaries capstone --exclude-module numpy --exclude-module tkinter --add-data "$rail/assets/RailDriver.dll;assets" --add-data "$rail/assets/Quiet66.wav;assets" --add-data "$rail/assets/Line guide.svg;assets" --add-data "$rail/assets/Class 66 audio.txt;assets" --add-data "$rail/assets/README.txt;assets" --distpath $build --workpath $build --specpath $build "$rail/entry.py"
if ($LASTEXITCODE) {throw 'Rail builder failed'}
$rsp = Join-Path $build "launcher.rsp"
$builder = Join-Path $dist "Vehicle Runtime Builder.exe"
$previews = @{
    "fellward-f46x" = "fellward-f46x.png"
    "fellward-f30x" = "fellward-f30x.png"
    "fell-woodland" = "fell-woodland.jpg"
    "fell-grass" = "fell-scenery.jpg"
    "fell-stone" = "fell-scenery.jpg"
    "dunfell-q52" = "dunfell-q52.png"
    "volvo-l120h" = "volvo-l120h.jpg"
    "man-hooklift" = "man-hooklift-loaded.png"
    "johndeere50g" = "johndeere50g-digging.png"
    "liebherr-ltm1050" = "liebherr-ltm1050-boom.png"
    "volvo-ec530el" = "volvo-ec530el-cab.jpg"
    "volvo-ec950el" = "volvo-ec950el-loading.png"
    "volvo-ewr130e" = "volvo-ewr130e-grading.png"
    "dada-low-loader" = "dada-low-loader-side.png"
    "scania-xt-6x4" = "scania-xt-6x4-hitch-prompt.png"
    "groundwork-control-dial" = "groundwork-control-dial.png"
    "uk-aggregate-tipper" = "uk-aggregate-tipper.jpg"
    "groundwork-pto" = "groundwork-pto-full.png"
    "blackridge-quarry" = "blackridge-quarry.jpg"
    "high-fell-quarries-v7" = "high-fell-quarries-v7.jpg"
}
$dealer = @("volvo-l120h", "uk-aggregate-tipper", "man-hooklift")
$resources = @(foreach ($entry in $previews.GetEnumerator()) {
    '/resource:"' + (Join-Path $artwork $entry.Value) + '",ModPreview.' + $entry.Key
})
$resources += foreach ($id in $dealer) {
    '/resource:"' + (Join-Path $artwork ($id + "-dealer.png")) + '",DealerPreview.' + $id
}
$resources += '/resource:"' + (Join-Path $root "downloads/mod-catalogue.json") + '",FleetCatalogue'
$launcherName = "Groundwork Mod Launcher.exe"
if ($FleetPackagesDirectory) {
    $fleet = Get-ChildItem -LiteralPath $FleetPackagesDirectory -File |
        Where-Object { $_.Name -ne 'beckdale-stations.groundwork-simulator-map' } |
        Where-Object { $_.Extension -in ".gwsvehicle", ".gwsmod", ".groundwork-simulator-map" }
    if (!$fleet) { throw "No Groundwork packages were found for the installer." }
    $launcherName = if ($CranePreview) { "Groundwork-Crane-Mod-Launcher-Setup.exe" } else { "Groundwork-Mod-Launcher-Fleet-Setup.exe" }
    $uninstaller = Join-Path $application "Groundwork-Mod-Launcher-Uninstall.exe"
    $uninstallResponse = Join-Path $build "uninstaller.rsp"
    ($launcherDefines + @(
        "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+",
        "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll", "/reference:System.Web.Extensions.dll",
        ('/out:"' + $uninstaller + '"'),
        ('"' + (Join-Path $native "Localisation.cs") + '"'),
        ('/resource:"' + (Join-Path $native "Languages.json") + '",LauncherLanguages'),
        ('"' + (Join-Path $native "Installation.cs") + '"'),
        ('"' + (Join-Path $native "LauncherUninstall.cs") + '"')
    )) | Set-Content -LiteralPath $uninstallResponse -Encoding utf8
    & $csc "@$uninstallResponse"
    if ($LASTEXITCODE -ne 0) { throw "The native uninstaller did not compile." }
    $resources += '/resource:"' + $uninstaller + '",FleetUninstaller'
    $resources += foreach ($package in $fleet) {
        if ($package.Name -cnotmatch '^[a-z0-9][a-z0-9-]*\.(gwsvehicle|gwsmod|groundwork-simulator-map)$') {
            throw "Use the mod ID as the installer package filename: $($package.Name)"
        }
        if ($package.Extension -eq ".groundwork-simulator-map") {
            & $builder --author check $package.FullName | Out-Host
        } else {
            & $builder --project $application --validate $package.FullName | Out-Host
        }
        if ($LASTEXITCODE -ne 0) { throw "Installer package validation failed for $($package.Name)." }
        '/resource:"' + $package.FullName + '",FleetPackage.' + $package.Name
    }
}
($launcherDefines + @(
    "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64", "/optimize+",
    "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
    "/reference:System.Web.Extensions.dll", "/reference:System.IO.Compression.dll",
    "/reference:System.IO.Compression.FileSystem.dll", "/reference:System.Xaml.dll",
    "/reference:$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\WPF\PresentationCore.dll",
    "/reference:$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\WPF\WindowsBase.dll",
    ('/win32icon:"' + (Join-Path $native "Groundwork.ico") + '"'),
    ('/resource:"' + (Join-Path $dist "RakeBuilder.exe") + '",RakeBuilder'),
    ('/resource:"' + (Join-Path $dist "GroundworkRake.dll") + '",RakePlugin'),
    ('/resource:"' + (Join-Path $rake "LICENSE.txt") + '",RakeLicence'),
    ('/resource:"' + (Join-Path $rake "Apache-2.0.txt") + '",LiefLicence'),
    ('/resource:"' + (Join-Path $build "RailBuilder.exe") + '",RailBuilder'),
    ('/resource:"' + $builder + '",VehicleRuntimeBuilder'),
    ('/resource:"' + (Join-Path $root "examples/starters/starter-worksite.groundwork-simulator-map") + '",Studio.StarterMap'),
    ('/out:"' + (Join-Path $application $launcherName) + '"'),
    ('"' + (Join-Path $native "Launcher.cs") + '"'),
    ('"' + (Join-Path $native "Rake.cs") + '"'),
    ('"' + (Join-Path $native "Launcher.Layout.cs") + '"'),
    ('"' + (Join-Path $native "VehicleRuntimeCache.cs") + '"'),
    ('"' + (Join-Path $native "SpaceManagement.cs") + '"'),
    ('"' + (Join-Path $native "ShaderCache.cs") + '"'),
    ('"' + (Join-Path $native "Launcher.Space.cs") + '"'),
    ('"' + (Join-Path $native "OnlineGuide.cs") + '"'),
    ('"' + (Join-Path $native "SaveBrowser.cs") + '"'),
    ('"' + (Join-Path $native "Authoring.cs") + '"'),
    ('"' + (Join-Path $native "VehicleStudio.cs") + '"'),
    ('"' + (Join-Path $native "MapCanvas.cs") + '"'),
    ('"' + (Join-Path $native "Map3D.cs") + '"'),
    ('"' + (Join-Path $native "MapStudio.cs") + '"'),
    ('"' + (Join-Path $native "StudioViewport.cs") + '"'),
    ('"' + (Join-Path $native "PlacementMatcher.cs") + '"'),
    ('"' + (Join-Path $native "StudioMatching.cs") + '"'),
    ('"' + (Join-Path $native "VehicleNodeReview.cs") + '"'),
    ('"' + (Join-Path $native "VehicleExplorer.cs") + '"'),
    ('"' + (Join-Path $native "MapPlacements.cs") + '"'),
    ('"' + (Join-Path $native "FleetSetup.cs") + '"'),
    ('"' + (Join-Path $native "Localisation.cs") + '"'),
    ('/resource:"' + (Join-Path $native "Languages.json") + '",LauncherLanguages'),
    ('"' + (Join-Path $native "Installation.cs") + '"'),
    ('"' + (Join-Path $native "GitHubCatalogue.cs") + '"'),
    ('"' + (Join-Path $native "GitHubMods.cs") + '"')
)) + $resources | Set-Content -LiteralPath $rsp -Encoding utf8
& $csc "@$rsp"
if ($LASTEXITCODE -ne 0) { throw "The native launcher did not compile." }
