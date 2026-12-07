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
        const string LauncherName = "Groundwork Mod Launcher";

        internal static bool Start(string[] args) {
            if (args.Length != 0) return false;
            var assembly = typeof(FleetSetup).Assembly;
            var packages = assembly.GetManifestResourceNames()
                .Where(name => name.StartsWith(ResourcePrefix, StringComparison.Ordinal)).ToArray();
            if (packages.Length == 0) return false;

            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string install = Path.Combine(local, "Programs", LauncherName, LauncherName + ".exe");
            string running = Application.ExecutablePath;
            if (String.Equals(running, install, StringComparison.OrdinalIgnoreCase)) return false;

            try {
                var store = new Store();
                string shortcut = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                    LauncherName + ".lnk");
                Install(store, running, install, shortcut, assembly, packages);
                Process.Start(new ProcessStartInfo(install) {
                    UseShellExecute = true,
                    WorkingDirectory = Path.GetDirectoryName(install)
                });
            } catch (Exception error) {
                Application.Run(new Launcher(null, "Fleet setup could not finish. " + error.Message));
            }
            return true;
        }

        internal static void Install(Store store, string source, string launcher, string shortcut,
            Assembly assembly, string[] resources) {
            Directory.CreateDirectory(store.Home);
            string lockName = Path.Combine(store.Home, ".fleet-setup.lock");
            using (new FileStream(lockName, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None,
                4096, FileOptions.DeleteOnClose)) {
                var settings = store.Load();
                var installed = settings.Mods ?? new List<Mod>();
                var pending = settings.PendingImports ?? new List<Mod>();
                string packageFolder = Path.Combine(store.Home, "Fleet Packages", Store.Hash(source));
                Directory.CreateDirectory(packageFolder);

                foreach (string resource in resources) {
                    string filename = resource.Substring(ResourcePrefix.Length);
                    if (Path.GetFileName(filename) != filename ||
                        !Regex.IsMatch(filename, @"\A[a-z0-9][a-z0-9-]*\.(gwsvehicle|gwsmod|groundwork-simulator-map)\z"))
                        throw new InvalidDataException("The fleet has an invalid package name.");
                    string id = Path.GetFileNameWithoutExtension(filename);
                    if (installed.Any(mod => mod.Id == id && File.Exists(mod.File))) continue;

                    string path = Path.Combine(packageFolder, filename);
                    using (var input = assembly.GetManifestResourceStream(resource)) {
                        if (input == null) throw new InvalidDataException("The setup is missing " + filename + ".");
                        StagePackage(input, path);
                    }
                    pending.RemoveAll(mod => mod.Id == id);
                    pending.Add(new Mod { Id = id, Name = filename, Category = "All mods", File = path, Enabled = true });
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
                store.Save(settings);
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
            string staged = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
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
            var shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell", true));
            var shortcut = shell.GetType().InvokeMember("CreateShortcut", BindingFlags.InvokeMethod,
                null, shell, new object[] { file });
            var type = shortcut.GetType();
            string current = (string)type.InvokeMember("TargetPath", BindingFlags.GetProperty,
                null, shortcut, null);
            if (String.Equals(current, launcher, StringComparison.OrdinalIgnoreCase)) return;
            if (File.Exists(file))
                File.Copy(file, Path.Combine(Path.GetDirectoryName(launcher),
                    LauncherName + "-previous-" + Guid.NewGuid().ToString("N") + ".lnk"));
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
