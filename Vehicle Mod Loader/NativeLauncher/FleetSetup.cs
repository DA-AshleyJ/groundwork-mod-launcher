using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

namespace GroundworkLauncher {
    internal static class FleetSetup {
        internal const string ResourcePrefix = "FleetPackage.";
        internal static bool ApplyLauncherUpdate(string[] args) {
            if (args.Length != 3 || args[0] != "--apply-launcher-update") return false;
            try {
                int pid;
                if (!Int32.TryParse(args[1], out pid)) throw new InvalidDataException(L.T("Invalid launcher process."));
                string target = args[2];
                // The old launcher remains alive until the updater signals that it has opened its process handle.
                using (var ready = System.Threading.EventWaitHandle.OpenExisting("Local\\GroundworkUpdate-" + pid))
                using (var previous = Process.GetProcessById(pid)) {
                    if (!String.Equals(previous.MainModule.FileName, target, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException(L.T("The update target is not the running launcher."));
                    var handle = previous.Handle;
                    ready.Set();
                    if (!previous.WaitForExit(15000)) throw new IOException(L.T("The running launcher did not close."));
                }
                using (Installation.Lock(Installation.Home))
                    InstallLauncher(Application.ExecutablePath, target);
                Process.Start(new ProcessStartInfo(target) { WorkingDirectory = Path.GetDirectoryName(target), UseShellExecute = false });
            } catch (Exception error) { FaultLog.Record("FleetSetup.cs", error);
                Application.Run(new Launcher(null, L.T("Launcher update could not finish. ") + error.Message));
            }
            return true;
        }
        internal static bool Start(string[] args) {
            if (args.Length != 0) return false;
            var assembly = typeof(FleetSetup).Assembly;
            var packages = assembly.GetManifestResourceNames()
                .Where(name => name.StartsWith(ResourcePrefix, StringComparison.Ordinal)).ToArray();
            if (packages.Length == 0) return false;

            string install = Installation.LauncherPath;
            string running = Application.ExecutablePath;
            if (String.Equals(running, install, StringComparison.OrdinalIgnoreCase)) return false;

            try {
                var store = new Store();
                using (var registry = Registry.CurrentUser.CreateSubKey(Installation.RegistryFolder))
                    Install(store, running, install, Installation.ShortcutPath, assembly, packages, registry);
                Process.Start(new ProcessStartInfo(install) {
                    UseShellExecute = true,
                    WorkingDirectory = Path.GetDirectoryName(install)
                });
            } catch (Exception error) { FaultLog.Record("FleetSetup.cs", error);
                Application.Run(new Launcher(null, L.T("Fleet setup could not finish. ") + error.Message));
            }
            return true;
        }

        internal static void Install(Store store, string source, string launcher, string shortcut,
            Assembly assembly, string[] resources, RegistryKey registry) {
            using (Installation.Lock(store.Home)) {
                var settings = store.Load();
                var installed = settings.Mods ?? new List<Mod>();
                var pending = settings.PendingImports ?? new List<Mod>();
                string packageFolder = Path.Combine(store.Home, "Fleet Packages", Store.Hash(source));
                Directory.CreateDirectory(packageFolder);

                foreach (string resource in resources) {
                    string filename = resource.Substring(ResourcePrefix.Length);
                    if (Path.GetFileName(filename) != filename ||
                        !Regex.IsMatch(filename, @"\A[a-z0-9][a-z0-9-]*\.(gwsvehicle|gwsmod|groundwork-simulator-map)\z"))
                        throw new InvalidDataException(L.T("The fleet has an invalid package name."));
                    string id = Path.GetFileNameWithoutExtension(filename);
                    using (var input = assembly.GetManifestResourceStream(resource)) {
                        if (input == null) throw new InvalidDataException(L.T("The setup is missing ") + filename + ".");
                        QueuePackageUpgrade(id, filename, input, packageFolder, installed, pending);
                    }
                }

                if (!HasGame(settings.Game)) {
                    string steam = FindSteamGame();
                    if (steam != null) settings.Game = steam;
                }
                settings.Mods = installed;
                settings.PendingImports = pending;

                Directory.CreateDirectory(Path.GetDirectoryName(launcher));
                if (!File.Exists(launcher) || Store.Hash(source) != Store.Hash(launcher))
                    InstallLauncher(source, launcher);
                if (shortcut != null) SetShortcut(shortcut, launcher);
                RegisterUninstaller(launcher, assembly, registry);
                store.Save(settings);
            }
        }

        internal static bool QueuePackageUpgrade(string id, string filename, Stream source,
            string packageFolder, List<Mod> installed, List<Mod> pending) {
            var previous = installed.Where(mod => String.Equals(mod.Id, id, StringComparison.OrdinalIgnoreCase)).ToList();
            if (previous.Any(mod => File.Exists(mod.File) && SamePackageBytes(source, mod.File))) {
                pending.RemoveAll(mod => String.Equals(mod.Id, id, StringComparison.OrdinalIgnoreCase));
                return false;
            }
            string path = Path.Combine(packageFolder, filename);
            StagePackage(source, path);
            bool enabled = previous.Count == 0 ? id != "fellward-f30x" && id != "fellward-f46x" : previous[0].Enabled;
            // Existing archives remain on disk so older saves and manual rollback retain them.
            pending.RemoveAll(mod => String.Equals(mod.Id, id, StringComparison.OrdinalIgnoreCase));
            pending.Add(new Mod { Id = id, Name = filename, Category = "All mods",
                File = path, Enabled = enabled });
            installed.RemoveAll(mod => String.Equals(mod.Id, id, StringComparison.OrdinalIgnoreCase));
            return true;
        }

        internal static bool SamePackageBytes(Stream source, string path) {
            if (!source.CanSeek) throw new InvalidDataException(L.T("Fleet package stream must be seekable."));
            if (new FileInfo(path).Length != source.Length) return false;
            long start = source.Position;
            try {
                using (var sha = System.Security.Cryptography.SHA256.Create())
                using (var installed = File.OpenRead(path)) {
                    var current = sha.ComputeHash(installed);
                    var incoming = sha.ComputeHash(source);
                    return current.SequenceEqual(incoming);
                }
            } finally { source.Position = start; }
        }

        static void RegisterUninstaller(string launcher, Assembly assembly, RegistryKey registry) {
            string directory = Path.GetDirectoryName(launcher);
            string uninstaller = Path.Combine(directory, Installation.UninstallerName);
            using (var payload = assembly.GetManifestResourceStream(Installation.UninstallerResource)) {
                if (payload == null) throw new InvalidDataException(L.T("Fleet setup is missing its Windows uninstaller."));
                StagePackage(payload, uninstaller);
            }
            using (var key = registry.CreateSubKey(Installation.RegistryName)) {
                key.SetValue("DisplayName", Installation.AppName);
                key.SetValue("DisplayVersion", Installation.ReleaseVersion);
                key.SetValue("Publisher", Installation.Publisher);
                key.SetValue("DisplayIcon", "\"" + launcher + "\"");
                key.SetValue("InstallLocation", directory);
                key.SetValue("UninstallString", "\"" + uninstaller + "\"");
                key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }

        static void StagePackage(Stream source, string destination) {
            if (File.Exists(destination) && new FileInfo(destination).Length == source.Length) {
                using (var existing = File.OpenRead(destination))
                using (var sha = System.Security.Cryptography.SHA256.Create()) {
                    if (sha.ComputeHash(existing).SequenceEqual(sha.ComputeHash(source))) return;
                    source.Position = 0;
                }
            }
            string staged = Path.Combine(Path.GetDirectoryName(destination), Guid.NewGuid().ToString("N") + ".tmp");
            try {
                using (var output = new FileStream(staged, FileMode.CreateNew)) source.CopyTo(output);
                if (File.Exists(destination)) File.Replace(staged, destination, null);
                else File.Move(staged, destination);
            } finally {
                if (File.Exists(staged)) File.Delete(staged);
            }
        }

        static void InstallLauncher(string source, string launcher) {
            string staged = launcher + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try {
                File.Copy(source, staged);
                if (File.Exists(launcher)) {
                    string backup = launcher + ".previous-" + Guid.NewGuid().ToString("N");
                    File.Replace(staged, launcher, backup);
                } else File.Move(staged, launcher);
            } finally {
                if (File.Exists(staged)) File.Delete(staged);
            }
        }

        static void SetShortcut(string file, string launcher) {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            var shortcut = Installation.OpenShortcut(file);
            var type = shortcut.GetType();
            string current = Installation.ShortcutTarget(shortcut);
            if (String.Equals(current, launcher, StringComparison.OrdinalIgnoreCase)) return;
            if (File.Exists(file))
                File.Copy(file, Path.Combine(Path.GetDirectoryName(launcher),
                    Installation.AppName + "-previous-" + Guid.NewGuid().ToString("N") + ".lnk"));
            type.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { launcher });
            type.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut,
                new object[] { Path.GetDirectoryName(launcher) });
            type.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        }

        static bool HasGame(string directory) {
            return !String.IsNullOrEmpty(directory) && File.Exists(Path.Combine(directory, "game.exe"));
        }

        internal static string GameInLibrary(string library) {
            string game = Path.Combine(library, "steamapps", "common", "Groundwork Simulator");
            return HasGame(game) ? game : null;
        }

        static string FindSteamGame() {
            string steam = Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", null) as string;
            if (String.IsNullOrWhiteSpace(steam))
                steam = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Steam");
            string standard = GameInLibrary(steam);
            if (standard != null) return standard;
            string libraryList = Path.Combine(steam, "steamapps", "libraryfolders.vdf");
            if (!File.Exists(libraryList)) return null;
            foreach (Match item in Regex.Matches(File.ReadAllText(libraryList),
                @"(?m)^\s*""path""\s*""(?<value>[^""]+)""")) {
                string game = GameInLibrary(item.Groups["value"].Value.Replace(@"\\", @"\"));
                if (game != null) return game;
            }
            return null;
        }
    }
}
