using System;
using System.IO;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace GroundworkLauncher {
    internal sealed class SpaceItem {
        public readonly string Kind, Path, Detail, Fingerprint;
        public readonly long Bytes;
        public readonly DateTime DateUtc;
        internal SpaceItem(string kind, string path, long bytes, DateTime dateUtc, string detail, string fingerprint) {
            Kind = kind; Path = path; Bytes = bytes; DateUtc = dateUtc;
            Detail = detail; Fingerprint = fingerprint;
        }
        internal bool Matches(SpaceItem other) {
            return other != null && Kind == other.Kind && Bytes == other.Bytes && DateUtc == other.DateUtc &&
                Fingerprint == other.Fingerprint && Installation.SamePath(Path, other.Path);
        }
    }
    internal sealed class SpaceResult {
        public int Removed, Skipped;
        public long Bytes;
    }

    internal sealed partial class Store {
        // Explorer counts shared Steam hardlinks as full copies. Count private files only.
        [StructLayout(LayoutKind.Sequential)]
        struct SpaceFileInfo {
            public uint Attributes;
            public System.Runtime.InteropServices.ComTypes.FILETIME Created, Accessed, Modified;
            public uint Volume, SizeHigh, SizeLow, Links, IndexHigh, IndexLow;
        }
        [DllImport("kernel32.dll", EntryPoint="GetFileInformationByHandle", SetLastError=true)]
        static extern bool SpaceInfo(SafeFileHandle handle, out SpaceFileInfo info);
        [DllImport("kernel32.dll", EntryPoint="CreateFileW", CharSet=CharSet.Unicode, SetLastError=true)]
        static extern SafeFileHandle SpaceOpen(string path, uint access, uint share, IntPtr security,
                                              uint disposition, uint flags, IntPtr template);
        [DllImport("kernel32.dll", EntryPoint="SetFileInformationByHandle", SetLastError=true)]
        static extern bool SpaceDelete(SafeFileHandle handle, int kind, ref int remove, int size);

        internal static bool PlainDirectory(DirectoryInfo dir) {
            for (var entry = dir; entry != null; entry = entry.Parent)
                if (!entry.Exists || IsLink(entry)) return false;
            return dir != null;
        }
        static bool SingleFile(SafeFileHandle handle) {
            SpaceFileInfo info;
            return !handle.IsInvalid && SpaceInfo(handle, out info) && info.Links == 1 &&
                (info.Attributes & (uint)(FileAttributes.Directory | FileAttributes.ReparsePoint |
                                         FileAttributes.ReadOnly | FileAttributes.Offline | FileAttributes.System | FileAttributes.Hidden)) == 0;
        }
        internal static long ExclusiveBytes(FileInfo file) {
            if (!file.Exists || IsLink(file)) return 0;
            using (var handle = SpaceOpen(file.FullName, 0, 7, IntPtr.Zero, 3, 0x00200000, IntPtr.Zero))
                return SingleFile(handle) ? file.Length : 0;
        }
        internal static bool SpaceInUse() {
            bool running = false;
            foreach (var process in Process.GetProcesses()) using (process) {
                try {
                    var name = process.ProcessName;
                    if (name.Equals("game", StringComparison.OrdinalIgnoreCase) ||
                        name.StartsWith("Groundwork Shared Vehicle Mods", StringComparison.OrdinalIgnoreCase) ||
                        name.StartsWith("Control Dial ", StringComparison.OrdinalIgnoreCase) ||
                        name.StartsWith("Vehicle Runtime Builder", StringComparison.OrdinalIgnoreCase))
                        running = true;
                } catch (InvalidOperationException) { } // Process exited during enumeration.
            }
            return running;
        }

        static readonly Regex SpaceDigest = new Regex(@"\A[0-9a-f]{64}\z");
        static readonly Regex SpacePackage = new Regex(@"\A[a-z0-9][a-z0-9-]*\.(?:gwsmod|gwsvehicle|groundwork-simulator-map)\z");
        static bool PinnedSpaceFolder(DirectoryInfo folder) {
            return !PlainDirectory(folder) || folder.GetFileSystemInfos(".keep").Length != 0;
        }
        static string BundleBuilderHash() {
            using (var embedded = typeof(Store).Assembly.GetManifestResourceStream("VehicleRuntimeBuilder")) {
                if (embedded == null) throw new InvalidDataException();
                return Hash(embedded);
            }
        }

        // Only candidates inside recognised launcher caches are enumerated. Nothing in a
        // save slot, a project, Steam Mods, Uninstalled Mods or an external backup qualifies.
        IEnumerable<FileInfo> CachedFiles(string category, string kind) {
            var root = new DirectoryInfo(Path.Combine(Home, category));
            if (PinnedSpaceFolder(root)) yield break;
            foreach (var folder in root.GetDirectories()) {
                if (!SpaceDigest.IsMatch(folder.Name) || PinnedSpaceFolder(folder)) continue;
                var entries = folder.GetFileSystemInfos();
                if (entries.Length == 0 || entries.Any(e => !(e is FileInfo) || IsLink(e))) continue;
                if (kind != "fleet" && entries.Length != 1) continue;
                if (kind == "fleet" && entries.Any(e => !SpacePackage.IsMatch(e.Name))) continue;
                foreach (var entry in entries.Cast<FileInfo>()) {
                    if (kind == "builder" && entry.Name != "Vehicle Runtime Builder.exe") continue;
                    if (kind == "download" && !SpacePackage.IsMatch(entry.Name)) continue;
                    if (kind == "update" && entry.Name != GitHubLauncherUpdate.Fleet &&
                        entry.Name != GitHubLauncherUpdate.Portable) continue;
                    yield return entry;
                }
            }
        }
        // AppDomain.BaseDirectory ends in a separator. Compare full file paths so
        // both installed and portable launchers see the correct retention policy.
        internal static bool LauncherFolder(string folder, string installedFile) {
            return Installation.SamePath(Path.GetFullPath(Path.Combine(folder, Installation.AppName + ".exe")),
                                         Path.GetFullPath(installedFile));
        }
        bool CanManageInstallation() {
            return !Installation.SamePath(Home, Installation.Home) || LauncherFolder(Base, Installation.LauncherPath);
        }
        IEnumerable<FileInfo> OldLaunchers() {
            if (!CanManageInstallation()) yield break;
            var folder = new DirectoryInfo(Base);
            if (PinnedSpaceFolder(folder)) yield break;
            var pattern = new Regex(@"\A" + Regex.Escape(Installation.AppName + ".exe.previous-") + @"[a-f0-9]{32}\z");
            var backups = folder.GetFiles("*.previous-*").Where(f => pattern.IsMatch(f.Name) && !IsLink(f))
                .OrderByDescending(f => f.LastWriteTimeUtc).ThenByDescending(f => f.CreationTimeUtc)
                .ThenBy(f => f.Name, StringComparer.Ordinal);
            bool reserve = true;
            foreach (var file in backups) {
                string name;
                try { name = AssemblyName.GetAssemblyName(file.FullName).Name; }
                catch (BadImageFormatException) { continue; }
                catch (IOException) { continue; }
                catch (UnauthorizedAccessException) { continue; }
                if (name != "Groundwork-Mod-Launcher-Fleet-Setup" && name != "Groundwork-Mod-Launcher-GitHub-Windows-x64")
                    continue;
                if (reserve) { reserve = false; continue; }
                yield return file;
            }
        }
        static HashSet<string> SpaceReferences(Settings settings) {
            if (settings == null || settings.Mods == null || settings.PendingImports == null)
                throw new InvalidDataException();
            var files = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (var mod in settings.Mods.Concat(settings.PendingImports)) {
                if (mod == null || String.IsNullOrWhiteSpace(mod.File)) throw new InvalidDataException();
                files.Add(Path.GetFullPath(mod.File));
            }
            return files;
        }
        void AddCacheFiles(List<SpaceItem> items, IEnumerable<FileInfo> files, string kind,
                           HashSet<string> references, string activeBuilder, bool automatic) {
            var matches = files.Where(f => !references.Contains(f.FullName) &&
                (kind != "builder" || f.Directory.Name != activeBuilder))
                .OrderByDescending(f => f.LastWriteTimeUtc).ThenBy(f => f.Name, StringComparer.Ordinal);
            bool keepBuilder = automatic && kind == "builder";
            foreach (var file in matches) {
                try {
                    if (file.Length == 0 || ExclusiveBytes(file) == 0) continue;
                    if (keepBuilder) { keepBuilder = false; continue; }
                    string hash;
                    using (var stream = File.Open(file.FullName, FileMode.Open, FileAccess.Read, FileShare.None))
                        hash = Hash(stream);
                    if (kind == "fleet") {
                        // A fleet folder is keyed by the installer, not by its individual mods.
                        // Require a byte-identical installed copy before offering it for removal.
                        if (!references.Any(path => !path.StartsWith(Home.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase) &&
                            String.Equals(Path.GetFileName(path), file.Name, StringComparison.OrdinalIgnoreCase) &&
                            File.Exists(path) && !IsLink(new FileInfo(path)) && PlainDirectory(new FileInfo(path).Directory) &&
                            Hash(path) == hash)) continue;
                    } else if (kind != "launcher" && file.Directory.Name != hash) continue;
                    items.Add(new SpaceItem(kind, file.FullName, file.Length, file.LastWriteTimeUtc,
                        kind == "launcher" || kind == "builder" ? hash.Substring(0, 12) : file.Name, hash));
                } catch (IOException) { } catch (UnauthorizedAccessException) { }
            }
        }
        List<SpaceItem> ScanSpaceCore(bool automatic) {
            var items = new List<SpaceItem>();
            if (!PlainDirectory(new DirectoryInfo(Home)) || !File.Exists(Config) || IsLink(new FileInfo(Config)))
                return items;
            var settings = Load();
            var references = SpaceReferences(settings);
            if (automatic && !settings.TrimBuildCache) return items;
            string builder = BundleBuilderHash();
            // Do not clean another installed launcher's builder from a portable session.
            if (CanManageInstallation() || !File.Exists(Installation.LauncherPath))
                AddCacheFiles(items, CachedFiles("Runtime Builder", "builder"), "builder", references, builder, automatic);
            AddCacheFiles(items, OldLaunchers(), "launcher", references, builder, automatic);
            if (!automatic) {
                AddCacheFiles(items, CachedFiles("GitHub Downloads", "download"), "download", references, builder, false);
                AddCacheFiles(items, CachedFiles("Fleet Packages", "fleet"), "fleet", references, builder, false);
                AddCacheFiles(items, CachedFiles("Launcher Updates", "update"), "update", references, builder, false);
                ScanOldVehicles(items);
                ScanOldShaders(items);
            }
            return items;
        }
        internal List<SpaceItem> ScanSpace() { return ScanSpaceCore(false); }

        static void RemoveSpaceFile(SpaceItem item) {
            var file = new FileInfo(item.Path);
            if (!PlainDirectory(file.Directory) || IsLink(file) || file.LastWriteTimeUtc != item.DateUtc ||
                file.Length != item.Bytes || PinnedSpaceFolder(file.Directory)) throw new IOException();
            // Acquire DELETE access without sharing and check the same file handle we remove.
            // OPEN_REPARSE_POINT prevents a last-moment link swap from following a target.
            using (var handle = SpaceOpen(file.FullName, 0x80010000, 0, IntPtr.Zero, 3, 0x00200000, IntPtr.Zero)) {
                if (!SingleFile(handle)) throw new IOException();
                using (var stream = new FileStream(handle, FileAccess.Read)) {
                    int delete = 1;
                    if (Hash(stream) != item.Fingerprint || !SpaceDelete(handle, 4, ref delete, sizeof(int)))
                        throw new IOException();
                }
            }
            if (item.Kind != "launcher") {
                try { file.Directory.Delete(false); } // Only if now empty.
                catch (IOException) { } catch (UnauthorizedAccessException) { }
            }
        }
        SpaceResult RemoveCandidates(IEnumerable<SpaceItem> selected, List<SpaceItem> current) {
            var result = new SpaceResult();
            var valid = current.ToDictionary(x => x.Path, StringComparer.OrdinalIgnoreCase);
            foreach (var previous in selected) {
                SpaceItem item;
                if (!valid.TryGetValue(previous.Path, out item) || !item.Matches(previous)) {
                    result.Skipped++; continue;
                }
                valid.Remove(item.Path);
                try {
                    if (item.Kind == "vehicle") RemoveOldVehicle(item);
                    else if (item.Kind == "shader") RemoveOldShader(item);
                    else RemoveSpaceFile(item);
                    result.Removed++;
                    result.Bytes += item.Bytes;
                } catch (IOException) { result.Skipped++; }
                  catch (UnauthorizedAccessException) { result.Skipped++; }
            }
            return result;
        }
        internal SpaceResult RemoveSpace(List<SpaceItem> selected) {
            if (selected.Count == 0) return new SpaceResult();
            using (Installation.Lock(Home)) {
                var current = ScanSpace();
                if (SpaceInUse()) throw new IOException(L.T("Close the game and builder before removing files."));
                return RemoveCandidates(selected, current);
            }
        }
        void TrimBuilds() {
            try {
                if (SpaceInUse() || !File.Exists(Config)) return;
                using (Installation.Lock(Home)) {
                    var current = ScanSpaceCore(true);
                    RemoveCandidates(current, current);
                }
            } catch (Exception error) { FaultLog.Record("Build retention", error); }
        }
    }
}
