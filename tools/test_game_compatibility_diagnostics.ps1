param(
    [Parameter(Mandatory = $true)][string]$LauncherExe,
    [Parameter(Mandatory = $true)][string]$VerifiedGameFolder
)
$ErrorActionPreference = 'Stop'
$assembly = [Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $LauncherExe).Path)
$storeType = $assembly.GetType('GroundworkLauncher.Store', $true)
$settingsType = $assembly.GetType('GroundworkLauncher.Settings', $true)
$flags = [Reflection.BindingFlags]::Public -bor [Reflection.BindingFlags]::NonPublic -bor [Reflection.BindingFlags]::Instance
$constructor = $storeType.GetConstructor($flags, $null, [Type[]]@([string], [string], [string]), $null)
$method = $storeType.GetMethod('CompatibleGame', $flags)
if ($null -eq $constructor -or $null -eq $method) { throw 'Compatibility API missing from launcher assembly.' }
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('groundwork-build-diagnostic-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $fixture
$store = $constructor.Invoke([object[]]@([string]$fixture, [string]$fixture, [string]$fixture))
function Invoke-Check([string]$folder) {
    $settings = [Activator]::CreateInstance($settingsType)
    $settingsType.GetProperty('Game').SetValue($settings, $folder, $null)
    try { return @{ result = $method.Invoke($store, @($settings, $true)); error = $null } }
    catch {
        $cause = $_.Exception
        while ($cause.InnerException) { $cause = $cause.InnerException }
        return @{ result = $null; error = $cause.Message }
    }
}
function Require([bool]$ok, [string]$detail) { if (-not $ok) { throw $detail } }
$valid = Invoke-Check $VerifiedGameFolder
Require ($valid.result -eq [IO.Path]::GetFullPath($VerifiedGameFolder)) 'Verified 0.1.4.10 game was rejected.'
$missing = Invoke-Check (Join-Path $fixture 'absent')
Require ($missing.error -match 'folder does not exist' -and $missing.error -match 'absent') 'Missing-folder diagnostic failed.'
$empty = Join-Path $fixture 'empty'
$null = New-Item -ItemType Directory -Path $empty
$noExe = Invoke-Check $empty
Require ($noExe.error -match 'no game.exe' -and $noExe.error -match [regex]::Escape($empty)) 'Missing-executable diagnostic failed.'
$unsupported = Join-Path $fixture 'unsupported'
$null = New-Item -ItemType Directory -Path $unsupported
$fakeGame = Join-Path $unsupported 'game.exe'
[IO.File]::WriteAllBytes($fakeGame, [Text.Encoding]::ASCII.GetBytes('unsupported-fixture'))
$fakeSha = (Get-FileHash -LiteralPath $fakeGame -Algorithm SHA256).Hash.ToLowerInvariant()
$bad = Invoke-Check $unsupported
Require ($bad.error -match 'not a verified build' -and $bad.error.Contains($fakeGame) -and $bad.error.Contains($fakeSha) -and $bad.error.Contains('0.1.4.10') -and $bad.error.Contains('Steam build ID: unavailable') -and $bad.error.Contains('verify its installed files')) 'Unsupported-build diagnostic failed.'
$steamapps = Join-Path $fixture 'steamapps'
$common = Join-Path $steamapps 'common'
$manifestGame = Join-Path $common 'Groundwork Simulator'
$null = New-Item -ItemType Directory -Path $manifestGame -Force
[IO.File]::WriteAllBytes((Join-Path $manifestGame 'game.exe'), [Text.Encoding]::ASCII.GetBytes('unsupported-manifest-fixture'))
[IO.File]::WriteAllText((Join-Path $steamapps 'appmanifest_5306540.acf'), '"buildid" "27121279"')
$withBuildId = Invoke-Check $manifestGame
Require ($withBuildId.error.Contains('Steam build ID: 27121279')) 'Steam build ID diagnostic failed.'
Write-Output 'PASS: known Steam build, missing folder, missing game.exe, unsupported SHA, Steam build ID diagnostics'
Write-Output "Fixture retained at $fixture"
