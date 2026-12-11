using System;
using System.IO;
using System.Reflection;

namespace GroundworkLauncher {
    internal static class Installation {
        internal const string AppName = "Groundwork Mod Launcher";
        internal const string ReleaseVersion = "2026.12.11";
        internal const string Publisher = "DA-AshleyJ";
        internal const string UninstallerName = "Groundwork-Mod-Launcher-Uninstall.exe";
        internal const string UninstallerResource = "FleetUninstaller";
        internal const string RegistryFolder = @"Software\Microsoft\Windows\CurrentVersion\Uninstall";
        internal const string RegistryName = "GroundworkModLauncher";

        internal static string Home {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "GroundworkLauncher"); }
        }

        internal static string LauncherPath {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", AppName, AppName + ".exe"); }
        }

        internal static string ShortcutPath {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), AppName + ".lnk"); }
        }

        internal static bool SamePath(string left, string right) {
            return String.Equals(left, right, StringComparison.OrdinalIgnoreCase);
        }

        internal static object OpenShortcut(string path) {
            var shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            return shell.GetType().InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { path });
        }

        internal static string ShortcutTarget(object shortcut) {
            return (string)shortcut.GetType().InvokeMember("TargetPath", BindingFlags.GetProperty, null, shortcut, null);
        }

        internal static FileStream Lock(string home) {
            Directory.CreateDirectory(home);
            return new FileStream(Path.Combine(home, ".fleet-setup.lock"), FileMode.OpenOrCreate, FileAccess.ReadWrite,
                FileShare.None, 4096, FileOptions.DeleteOnClose);
        }
    }
}
