# Run only with a private fleet fixture and an empty launcher home.
param([string]$Launcher,[string]$Folder,[string]$Steam,[string]$HomePath)
$ErrorActionPreference='Stop'
if (!$HomePath -or (Test-Path -LiteralPath "$HomePath\launcher.json")) {throw "Use an empty test home"}
if (!(Test-Path -LiteralPath "$Folder\shared.json")) {throw "Expected a fleet fixture"}
$assembly=[Reflection.Assembly]::LoadFile($Launcher)
$t=$assembly.GetType('GroundworkLauncher.Store',$true)
$s=[Activator]::CreateInstance($t,@($HomePath,$HomePath,$HomePath))
$method=$t.GetMethod('PrepareRake',[Reflection.BindingFlags]'Instance,NonPublic')
$base="$Folder\Groundwork Shared Vehicle Mods.exe"
$old=(Get-FileHash -LiteralPath $base).Hash
$path=$method.Invoke($s,@($base,$Steam))
$stamp=(Get-Item -LiteralPath $path).LastWriteTimeUtc
if ($path -ne $method.Invoke($s,@($base,$Steam)) -or (Get-Item -LiteralPath $path).LastWriteTimeUtc -ne $stamp) {throw "Cache miss"}
if ((Get-FileHash -LiteralPath $base).Hash -ne $old) {throw 'Changed base'}
$flags=[Reflection.BindingFlags]'Static,NonPublic'
$code=$t.GetMethod('OnlineSetupCode',$flags)
$matchesMethod=$t.GetMethod('OnlineCodesMatch',$flags)
$mods=[Array]::CreateInstance($assembly.GetType('GroundworkLauncher.Mod'),0)
$normal=$code.Invoke($null,@($base,$mods))
$rake=$code.Invoke($null,@($path,$mods))
if ($normal -eq $rake -or $matchesMethod.Invoke($null,@($normal,$rake)) -or !$matchesMethod.Invoke($null,@($rake,$rake))) {throw "Co-op mismatch"}
$settings=[Activator]::CreateInstance($assembly.GetType('GroundworkLauncher.Settings'))
$settings.RakeEnabled=$true
$s.Save($settings)
if (!(Get-Content -LiteralPath "$HomePath\launcher.json" -Raw | ConvertFrom-Json).RakeEnabled){throw 'Rake settings'}
"PASS on/off setup codes $normal / $rake, saved toggle, cache reuse, original unchanged. Game SHA256 $((Get-FileHash -LiteralPath $path).Hash)"
