# Run with 64-bit Windows PowerShell against a built launcher. All data is synthetic.
param([Parameter(Mandatory)][string]$Launcher)
$ErrorActionPreference = 'Stop'
$assembly = [Reflection.Assembly]::LoadFile((Resolve-Path -LiteralPath $Launcher).Path)
$type = $assembly.GetType('GroundworkLauncher.Store', $true)
$fixture = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ('gws-cache-' + [guid]::NewGuid().ToString('N')))).FullName
$library = Join-Path $fixture 'Vehicle Runtimes'
$store = [Activator]::CreateInstance($type, @($fixture, $fixture, "$fixture/profiles"))
$prune = $type.GetMethod('PruneVehicleRuntimes', [Reflection.BindingFlags]'Instance,NonPublic')
$exe = 'Groundwork Shared Vehicle Mods.exe'
function New-TestRuntime([int]$Index) {
    $path = (New-Item -ItemType Directory -Path (Join-Path $library $Index.ToString('x24')) -Force).FullName
    [IO.File]::WriteAllText("$path/$exe", 'fixture')
    $receipt = @{runtime_sha256='a'*64; builder_sha256='b'*64; save_profile='gws-map-aaaaaaaaaaaa'}
    [IO.File]::WriteAllText("$path/shared.json", ($receipt | ConvertTo-Json))
    return $path
}
function Assert-CachePath([string]$Path, [bool]$Expected) {
    if ((Test-Path -LiteralPath $Path) -ne $Expected) { throw "Expected existence $Expected for $Path" }
}

$old = New-TestRuntime 1
$locked = New-TestRuntime 2
$pin = New-TestRuntime 3
$custom = New-TestRuntime 4
$bad = New-TestRuntime 5
$linked = New-TestRuntime 6
$recent = New-TestRuntime 7
$current = New-TestRuntime 8
$saved = New-TestRuntime 9
$unknown = New-TestRuntime 10
$blocked = New-TestRuntime 11
[IO.File]::WriteAllText("$pin/.keep", '')
[IO.File]::WriteAllText("$custom/Tipper PTO.ini", 'custom')
[IO.File]::WriteAllText("$bad/shared.json", '{}')
[IO.File]::WriteAllText("$unknown/notes.txt", 'keep')
[IO.File]::WriteAllText("$blocked/default.ron", 'locked')
[IO.Directory]::CreateDirectory("$saved/assets") | Out-Null
[IO.File]::WriteAllText("$saved/assets/slot-01.groundwork-simulator", 'keep')
[IO.File]::WriteAllText("$fixture/stock.pak", 'stock')
[IO.Directory]::CreateDirectory("$old/assets") | Out-Null
New-Item -ItemType HardLink -Path "$old/assets/assets.pak" -Target "$fixture/stock.pak" | Out-Null
[IO.Directory]::CreateDirectory("$fixture/profiles") | Out-Null
[IO.File]::WriteAllText("$fixture/profiles/save.txt", 'keep')
New-Item -ItemType Junction -Path "$linked/assets" -Target "$fixture/profiles" | Out-Null
[IO.Directory]::CreateDirectory("$library/.staging-test") | Out-Null
[IO.Directory]::SetLastWriteTimeUtc($recent, [DateTime]::UtcNow.AddDays(1))
[IO.Directory]::SetLastWriteTimeUtc($current, [DateTime]::UtcNow.AddDays(-1))
$game = [IO.File]::OpenRead("$locked/$exe")
$asset = [IO.File]::OpenRead("$blocked/default.ron")
try {
    $prune.Invoke($store, [object[]]@($current))
    Assert-CachePath $old $false
    if ([IO.File]::ReadAllText("$fixture/stock.pak") -ne 'stock') { throw 'Stock hard link modified' }
    foreach ($path in @($locked,$recent,$current,$custom,$bad,$pin,$linked,$saved,$unknown)) {
        Assert-CachePath "$path/$exe" $true
    }
    Assert-CachePath "$fixture/profiles/save.txt" $true
    Assert-CachePath "$library/.staging-test" $true
    if ([IO.Directory]::GetLastWriteTimeUtc($current) -lt [DateTime]::UtcNow.AddMinutes(-1)) {
        throw 'Cache hit did not update recency'
    }
} finally {
    $asset.Dispose()
    $game.Dispose()
}
# Exercise the same startup path as the launcher's first library scan.
$settings = New-Object GroundworkLauncher.Settings
$settings.Game = $fixture
[IO.File]::WriteAllText("$fixture/game.exe", 'fixture')
$store.RefreshLibrary($settings, $true) | Out-Null
Assert-CachePath $locked $false
Assert-CachePath $blocked $false
Assert-CachePath "$library/.evicted-$([IO.Path]::GetFileName($blocked))" $false
Assert-CachePath "$current/$exe" $true
Assert-CachePath "$recent/$exe" $true
Assert-CachePath "$linked/assets/save.txt" $true
Write-Output "PASS vehicle cache retention, startup, locks, retry, pins, unknown files, settings, saves, links and staging. Fixture $fixture"
