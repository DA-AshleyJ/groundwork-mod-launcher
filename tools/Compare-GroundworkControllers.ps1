param(
    [Parameter(Mandatory)][string]$SteamLog,
    [Parameter(Mandatory)][string]$LauncherLog
)

$ErrorActionPreference = 'Stop'

function Read-InputSamples([string]$Log, [string]$Session) {
    if (!(Test-Path -LiteralPath $Log -PathType Leaf)) {
        throw "Missing $Session runtime log."
    }

    $samples = foreach ($line in Get-Content -LiteralPath $Log) {
        try {
            $entry = ConvertFrom-Json -InputObject $line -ErrorAction Stop
        } catch {
            # A running game can leave a partial JSON record at the end of the log.
            continue
        }

        $details = $entry.details
        $usb = $details.joysticks
        if ($null -eq $usb -or $null -eq $usb.detected -or $details.main_menu -eq $true) { continue }

        $assigned = @($usb.roles | Where-Object { $_.assigned -eq $true }).Count
        [pscustomobject]@{
            Session = $Session
            Gamepads = $details.gamepads
            USBDetected = $usb.detected
            USBEnabled = $usb.enabled
            AssignedRoles = $assigned
            PlatformMatches = $usb.platform_matches
            Armed = $usb.armed
            SetupOpen = $usb.setup
            Blocked = $usb.blocked
            Active = $usb.active
        }
    }

    if (@($samples).Count -eq 0) {
        throw "No gameplay input samples in the $Session log. Enter a cab and move the controls before saving the log."
    }
    $samples | Select-Object -Unique -Property Session, Gamepads, USBDetected, USBEnabled, AssignedRoles,
        PlatformMatches, Armed, SetupOpen, Blocked, Active
}

Read-InputSamples $SteamLog 'Steam'
Read-InputSamples $LauncherLog 'Launcher'
