# Windows PowerShell 5.1 x64. No game or launcher process is started.
param([Parameter(Mandatory=$true)][string]$Launcher)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
if (-not [Environment]::Is64BitProcess) { throw 'Use 64-bit Windows PowerShell.' }
$assembly = [Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Launcher).Path)
$storeType = $assembly.GetType('GroundworkLauncher.Store', $true)
$flags = [Reflection.BindingFlags]'Instance,NonPublic'
$scan = $storeType.GetMethod('ScanSpace', $flags)
$remove = $storeType.GetMethod('RemoveSpace', $flags)
if (!$scan -or !$remove) { throw 'Missing space management API' }
$fixture = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ('gs-' + [guid]::NewGuid().ToString('N').Substring(0,12)))).FullName
$cacheHome = Join-Path $fixture 'Home'
$app = Join-Path $fixture 'App'
$checkDir = $storeType.GetMethod('LauncherFolder',[Reflection.BindingFlags]'Static,NonPublic')
$installedFile = Join-Path $app 'Groundwork Mod Launcher.exe'
foreach ($folder in @("$app","$app\")) {
    if (!$checkDir.Invoke($null,[object[]]@("$folder","$installedFile"))) { throw "Installation path rejected $folder" }
}
if ($checkDir.Invoke($null,[object[]]@("$app\Downloads","$installedFile"))) { throw 'Portable folder mismatch' }
$saves = Join-Path $fixture 'S'
$game = Join-Path $fixture 'Game'
$mods = Join-Path $game 'Mods'
$builderName = 'Vehicle Runtime Builder.exe'
$vehicleName = 'Groundwork Shared Vehicle Mods.exe'
$setupName = 'Groundwork-Mod-Launcher-Fleet-Setup.exe'
$then = [DateTime]::UtcNow.AddDays(-180)

function Write-SpaceFixture([string]$Path, [string]$Value) {
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Path))
    [IO.File]::WriteAllText($Path, $Value)
    [IO.File]::SetLastWriteTimeUtc($Path, $then)
}
function Get-SpaceDigest([string]$Value) {
    $hash = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($Value))).Replace('-','').ToLowerInvariant() }
    finally { $hash.Dispose() }
}
function New-SpaceCache([string]$Area, [string]$Name, [string]$Value) {
    $path = Join-Path (Join-Path (Join-Path $cacheHome $Area) (Get-SpaceDigest $Value)) $Name
    Write-SpaceFixture $path $Value
    return $path
}
function New-SpaceVehicle([int]$Number) {
    $folder = Join-Path "$cacheHome\Vehicle Runtimes" $Number.ToString('x24')
    $data = "vehicle-$Number"
    Write-SpaceFixture "$folder\$vehicleName" $data
    $record = @{runtime_sha256=(Get-SpaceDigest $data); builder_sha256=('b'*64); save_profile="gws-map-$($Number.ToString('x12'))"}
    Write-SpaceFixture "$folder\shared.json" ($record | ConvertTo-Json)
    [IO.Directory]::SetLastWriteTimeUtc($folder, $then.AddDays($Number))
    return $folder
}
function New-SpaceShader([int]$Number) {
    $id = 'gws-map-' + $Number.ToString('x12')
    $root = "$saves\$id\$id\data\cache\dx12"
    $version = Join-Path $root ('v1-' + ('a'*64))
    foreach ($ext in @('pso','dxil')) {
        $file = Join-Path $version (('c'*64) + '.' + $ext)
        Write-SpaceFixture $file ('s'*8192)
        [IO.File]::SetLastWriteTimeUtc($file, $then.AddDays($Number))
    }
    [IO.Directory]::SetLastWriteTimeUtc($version, $then.AddDays($Number))
    [IO.Directory]::SetLastWriteTimeUtc($root, $then.AddDays($Number))
    Write-SpaceFixture "$saves\$id\$id\data\slot-01.groundwork-simulator" 'keep'
    return $root
}
function New-SpaceRegistration([string]$Path) {
    $mod = [Activator]::CreateInstance($assembly.GetType('GroundworkLauncher.Mod', $true))
    $mod.Id = [IO.Path]::GetFileNameWithoutExtension($Path)
    $mod.File = $Path
    $mod.Name = $mod.Id
    $mod.Category = 'Vehicles'
    $mod.Enabled = $false
    return $mod
}
function New-SpaceBackup([int]$Number) {
    # Tiny managed examples with the installer identity. Never link or copy the real launcher.
    $folder = Join-Path $fixture "Compile$Number"
    $sample = Join-Path $folder $setupName
    Write-SpaceFixture "$folder\sample.cs" "class Sample { static int Main() { return $Number; } }"
    Write-SpaceFixture "$folder\resource.bin" "synthetic-builder-$Number"
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    $output = & $compiler /nologo /target:winexe /platform:x64 "/out:$sample" "/resource:$folder\resource.bin,VehicleRuntimeBuilder" "$folder\sample.cs"
    if ($LASTEXITCODE -ne 0) { throw "Fixture compilation failed $output" }
    $path = Join-Path $app ('Groundwork Mod Launcher.exe.previous-' + $Number.ToString('x32'))
    [IO.File]::Move($sample, $path)
    [IO.File]::SetLastWriteTimeUtc($path, $then.AddDays($Number))
    return $path
}
function Assert-SpaceExists([string]$Path, [bool]$Expected) {
    if ((Test-Path -LiteralPath $Path) -ne $Expected) { throw "Expected existence $Expected for $Path" }
}
function Get-SpaceSelection([string]$Kind, [string]$Path) {
    $found = @($items | Where-Object { $_.Kind -ceq $Kind -and $_.Path -eq $Path })
    if ($found.Count -ne 1) { throw "Expected one $Kind entry for $Path, found $($found.Count)" }
    $item = $found[0]
    if (!$item.Fingerprint -or $item.Bytes -le 0 -or !$item.Detail -or $item.DateUtc -eq [DateTime]::MinValue) {
        throw "Incomplete metadata for $Path"
    }
    return $item
}
function Invoke-SpaceRemoval([object[]]$Selection, [int]$Removed, [long]$Bytes) {
    $list = [Activator]::CreateInstance($scan.ReturnType)
    foreach ($item in $Selection) { $list.Add($item) }
    $call = New-Object 'object[]' 1
    $call[0] = $list
    $result = $remove.Invoke($store, $call)
    if ($result.Removed -ne $Removed -or $result.Skipped -ne ($Selection.Count - $Removed) -or $result.Bytes -ne $Bytes) {
        throw "Unexpected removal totals. Removed $($result.Removed), skipped $($result.Skipped), bytes $($result.Bytes), expected $Removed of $($Selection.Count), $Bytes bytes"
    }
}

Write-Output "Synthetic space fixture $fixture"
[void][IO.Directory]::CreateDirectory($app)
[void][IO.Directory]::CreateDirectory($mods)
Write-SpaceFixture "$game\game.exe" 'fixture'
Write-SpaceFixture "$app\Groundwork Mod Launcher.exe" 'keep'
$store = [Activator]::CreateInstance($storeType, [object[]]@([string]$cacheHome, [string]$app, [string]$saves))
$settings = [Activator]::CreateInstance($assembly.GetType('GroundworkLauncher.Settings', $true))
$settings.Game = $game

$eligible = New-SpaceVehicle 1
$pin = New-SpaceVehicle 2
$unknown = New-SpaceVehicle 3
$junction = New-SpaceVehicle 4
$locked = New-SpaceVehicle 5
$latePin = New-SpaceVehicle 6
$corrupt = New-SpaceVehicle 7
$recent = New-SpaceVehicle 8
$newest = New-SpaceVehicle 9
Write-SpaceFixture "$pin\.keep" ''
Write-SpaceFixture "$unknown\notes.txt" 'keep'
Write-SpaceFixture "$corrupt\shared.json" '{"save_profile":"gws-map-000000000007"}'
Write-SpaceFixture "$fixture\Elsewhere\personal.txt" 'keep'
New-Item -ItemType Junction -Path "$junction\assets" -Target "$fixture\Elsewhere" | Out-Null
[IO.Directory]::SetLastWriteTimeUtc($recent, [DateTime]::UtcNow.AddDays(1))
[IO.Directory]::SetLastWriteTimeUtc($newest, [DateTime]::UtcNow.AddDays(2))

$oldBackup = New-SpaceBackup 1
$newBackup = New-SpaceBackup 2
$fakeBackup = Join-Path $app ('Groundwork Mod Launcher.exe.previous-' + ('f'*32))
Write-SpaceFixture $fakeBackup 'not an assembly'
$builder = New-SpaceCache 'Runtime Builder' $builderName 'old builder'
$builderMismatch = New-SpaceCache 'Runtime Builder' $builderName 'mismatch'
Write-SpaceFixture $builderMismatch 'wrong bytes'
$builderOther = New-SpaceCache 'Runtime Builder' 'other.exe' 'non-builder'
$resource = $assembly.GetManifestResourceStream('VehicleRuntimeBuilder')
if (!$resource) { throw 'Launcher has no embedded builder' }
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $digest = [BitConverter]::ToString($sha.ComputeHash($resource)).Replace('-','').ToLowerInvariant()
    $activeBuilder = "$cacheHome\Runtime Builder\$digest\$builderName"
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($activeBuilder))
    $resource.Position = 0
    $stream = [IO.File]::Open($activeBuilder, 'CreateNew', 'Write')
    try { $resource.CopyTo($stream) } finally { $stream.Dispose() }
} finally { $sha.Dispose(); $resource.Dispose() }

$download = New-SpaceCache 'GitHub Downloads' 'free.gwsmod' 'free'
$registered = New-SpaceCache 'GitHub Downloads' 'registered.gwsmod' 'registered'
$changed = New-SpaceCache 'GitHub Downloads' 'changed.gwsmod' 'change'
$lateMod = New-SpaceCache 'GitHub Downloads' 'later.gwsmod' 'later'
$unselected = New-SpaceCache 'GitHub Downloads' 'other.gwsmod' 'other'
$lateLock = New-SpaceCache 'GitHub Downloads' 'locked.gwsmod' 'locked'
$update = New-SpaceCache 'Launcher Updates' $setupName 'old update'
$pending = New-SpaceCache 'Fleet Packages' 'pending.gwsvehicle' 'pending'
$fleet = New-SpaceCache 'Fleet Packages' 'fleet.gwsvehicle' 'installed'
$mismatch = New-SpaceCache 'Fleet Packages' 'different.gwsvehicle' 'different'
$orphan = New-SpaceCache 'Fleet Packages' 'only.gwsvehicle' 'only'
Write-SpaceFixture "$mods\fleet.gwsvehicle" 'installed'
Write-SpaceFixture "$mods\pending.gwsvehicle" 'pending'
Write-SpaceFixture "$mods\different.gwsvehicle" 'newer'
$settings.Mods.Add((New-SpaceRegistration $registered))
$settings.Mods.Add((New-SpaceRegistration "$mods\fleet.gwsvehicle"))
$settings.PendingImports.Add((New-SpaceRegistration $pending))
$store.Save($settings)
$shader = New-SpaceShader 101
$protectedShader = New-SpaceShader 9
$pinnedShader = New-SpaceShader 102
Write-SpaceFixture "$pinnedShader\.keep" ''
$changedShader = New-SpaceShader 97
$lockedShader = New-SpaceShader 98
$newestShader = New-SpaceShader 103
[IO.Directory]::SetLastWriteTimeUtc($newestShader, [DateTime]::UtcNow)
$vehicleLock = [IO.File]::Open("$locked\$vehicleName", 'Open', 'Read', 'None')
try {
    $items = @($scan.Invoke($store, $null))
    $expected = [ordered]@{
        vehicle=$eligible; launcher=$oldBackup; builder=$builder; download=$download
        update=$update; fleet=$fleet; shader=$shader
    }
    $selected = @()
    [long]$bytes = 0
    foreach ($key in $expected.Keys) {
        $item = Get-SpaceSelection $key $expected[$key]
        $selected += $item
        $bytes += $item.Bytes
    }
    $protected = @($pin,$unknown,$junction,$locked,$newest,$corrupt,$newBackup,$fakeBackup,$builderMismatch,
                   $builderOther,$activeBuilder,$registered,$pending,$mismatch,$orphan,$protectedShader,
                   $pinnedShader,$newestShader,"$app\Groundwork Mod Launcher.exe","$game\game.exe",
                   "$mods\fleet.gwsvehicle","$cacheHome\launcher.json","$fixture\Elsewhere\personal.txt")
    foreach ($item in $items) {
        if (!$item.Path.StartsWith($fixture + '\', [StringComparison]::OrdinalIgnoreCase) -or $item.Path -in $protected) {
            throw "Unsafe candidate $($item.Path)"
        }
    }
    $stale = @(
        Get-SpaceSelection 'download' $changed
        Get-SpaceSelection 'download' $lateMod
        Get-SpaceSelection 'download' $lateLock
        Get-SpaceSelection 'vehicle' $latePin
        Get-SpaceSelection 'shader' $changedShader
        Get-SpaceSelection 'shader' $lockedShader
    )
    $null = Get-SpaceSelection 'download' $unselected
    $stamp = [IO.File]::GetLastWriteTimeUtc($changed)
    Write-SpaceFixture $changed 'edited'
    [IO.File]::SetLastWriteTimeUtc($changed, $stamp)
    Write-SpaceFixture "$latePin\.keep" ''
    $settings.PendingImports.Add((New-SpaceRegistration $lateMod))
    $store.Save($settings)
    $downloadLock = [IO.File]::Open($lateLock, 'Open', 'Read', 'None')
    $shaderName = 'v1-' + ('a'*64) + '\' + ('c'*64) + '.pso'
    Write-SpaceFixture (Join-Path $changedShader $shaderName) ('x'*8193)
    $shaderLock = [IO.File]::Open((Join-Path $lockedShader $shaderName), 'Open', 'Read', 'None')
    try { Invoke-SpaceRemoval $stale 0 0 }
    finally { $downloadLock.Dispose(); $shaderLock.Dispose() }
    Invoke-SpaceRemoval $selected $selected.Count $bytes
    foreach ($item in $selected) {
        if ($item.Kind -eq 'shader') {
            Assert-SpaceExists $item.Path $true
            $version = Join-Path $item.Path ('v1-' + ('a'*64))
            Assert-SpaceExists $version $true
            if ([IO.Directory]::GetFiles($version).Length -ne 0) { throw 'Shader files still present' }
        } else { Assert-SpaceExists $item.Path $false }
    }
    foreach ($path in @($pinnedShader, $protectedShader, $newestShader, $changedShader, $lockedShader)) {
        if ([IO.Directory]::GetFiles((Join-Path $path ('v1-' + ('a'*64)))).Length -ne 2) {
            throw "Protected shader files lost in $path"
        }
    }
    foreach ($path in ($protected + @($changed,$lateMod,$lateLock,$unselected,"$latePin\.keep",
                                      "$junction\assets\personal.txt","$saves\gws-map-000000000065\gws-map-000000000065\data\slot-01.groundwork-simulator"))) {
        Assert-SpaceExists $path $true
    }
    if ([IO.File]::ReadAllText($changed) -ne 'edited' -or [IO.File]::ReadAllText("$mods\fleet.gwsvehicle") -ne 'installed') {
        throw 'A protected file was modified'
    }
    $trim = $storeType.GetMethod('TrimBuilds',$flags)
    $older = New-SpaceCache 'Runtime Builder' $builderName 'second old builder'
    $spare = New-SpaceCache 'Runtime Builder' $builderName 'most recent spare'
    [IO.File]::SetLastWriteTimeUtc($older,$then)
    [IO.File]::SetLastWriteTimeUtc($spare,[DateTime]::UtcNow.AddDays(4))
    $newestBackup = New-SpaceBackup 3
    $null = $trim.Invoke($store,$null)
    Assert-SpaceExists $older $true
    Assert-SpaceExists $newBackup $true
    $settings.TrimBuildCache = $true
    $store.Save($settings)
    $null = $trim.Invoke($store,$null)
    Assert-SpaceExists $older $false
    Assert-SpaceExists $spare $true
    Assert-SpaceExists $activeBuilder $true
    Assert-SpaceExists $newBackup $false
    Assert-SpaceExists $newestBackup $true
    Assert-SpaceExists $unselected $true
    $remaining = @($scan.Invoke($store, $null))
    foreach ($item in $remaining) {
        if ($item.Path -in $selected.Path -or $item.Path -in $protected) { throw "Unexpected rescan candidate $($item.Path)" }
    }
} finally {
    $vehicleLock.Dispose()
    # Remove just the large synthetic builder copy created by this test.
    [IO.File]::Delete($activeBuilder)
}
Write-Output "PASS seven cache categories, byte totals, settings, changed data, locks, pins, junctions, unknown files and protected saves"
