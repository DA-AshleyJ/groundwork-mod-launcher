using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace GroundworkLauncher {
    internal sealed partial class Store {
        string VehicleLibrary { get { return Path.Combine(Home, "Vehicle Runtimes"); } }
        const string SharedExe = "Groundwork Shared Vehicle Mods.exe";
        const string Evicted = ".evicted-";

        static readonly HashSet<string> VehicleSupportFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
            RakeDll, RakeExe + ".sha256", "rake_mod.log",
            "shared.json", "default.ron", "dxcompiler.dll", "dxil.dll", "steam_api64.dll",
            "model-textures.packaged.json", "save-profile.txt", "steam_appid.txt",
            "GroundworkPTO.dll", "GroundworkTipperPTO.dll", "hooklift-hydraulic.wav"
        };

        sealed class VehicleEntry {
            internal DirectoryInfo Folder;
            internal string Key, Profile, ReceiptHash;
            internal bool Pending;
            internal Dictionary<string, object> Sidecars;
        }

        static bool IsLink(FileSystemInfo entry) {
            return (entry.Attributes & FileAttributes.ReparsePoint) != 0;
        }

        static VehicleEntry PublishedVehicle(DirectoryInfo folder) {
            bool pending = folder.Name.StartsWith(Evicted, StringComparison.Ordinal);
            string key = pending ? folder.Name.Substring(Evicted.Length) : folder.Name;
            if (!Regex.IsMatch(key, @"\A[0-9a-f]{24}\z") || !PlainDirectory(folder)) return null;
            var receipt = new FileInfo(Path.Combine(folder.FullName, "shared.json"));
            if (!receipt.Exists || IsLink(receipt) || receipt.Length > 1024 * 1024) return null;
            string json = File.ReadAllText(receipt.FullName);
            var record = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json);
            string profile = Field(record, "save_profile", "");
            if (!Regex.IsMatch(Field(record, "runtime_sha256", ""), @"\A[0-9a-f]{64}\z") ||
                !Regex.IsMatch(Field(record, "builder_sha256", ""), @"\A[0-9a-f]{64}\z") ||
                String.IsNullOrWhiteSpace(profile)) return null;
            if (!pending) {
                var game = new FileInfo(Path.Combine(folder.FullName, SharedExe));
                if (!game.Exists || IsLink(game)) return null;
            }
            object sidecars;
            record.TryGetValue("sidecar_sha256", out sidecars);
            if (sidecars != null && !(sidecars is Dictionary<string, object>)) return null;
            return new VehicleEntry {
                Folder = folder, Key = key, Pending = pending, Profile = profile,
                ReceiptHash = VehicleDigest(json), Sidecars = sidecars as Dictionary<string, object>
            };
        }

        static string VehicleDigest(string text) {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(text))).Replace("-", "");
        }

        // Count published slots before testing locks and pins. A pending removal
        // can be retried but never displaces either of the two automatic slots.
        IEnumerable<VehicleEntry> OldVehicleEntries(DirectoryInfo library, string current, int spare) {
            if (!PlainDirectory(library)) yield break;
            foreach (var folder in library.GetDirectories().OrderByDescending(d => d.LastWriteTimeUtc)
                        .ThenBy(d => d.Name, StringComparer.Ordinal)) {
                if (String.Equals(current, folder.Name, StringComparison.OrdinalIgnoreCase)) continue;
                VehicleEntry entry;
                try { entry = PublishedVehicle(folder); }
                catch (IOException) { continue; }
                catch (UnauthorizedAccessException) { continue; }
                catch (Exception error) { FaultLog.Record("Vehicle cache entry", error); continue; }
                if (entry == null) continue;
                if (!entry.Pending && spare > 0) { spare--; continue; }
                yield return entry;
            }
        }

        // Startup and successful preparations keep two sessions, including the
        // selected one even if its last-use timestamp could not be refreshed.
        internal void PruneVehicleRuntimes(string current) {
            try {
                var library = new DirectoryInfo(VehicleLibrary);
                if (!PlainDirectory(library)) return;
                if (current != null) {
                    var selected = new DirectoryInfo(current);
                    if (selected.Parent == null || !PlainDirectory(selected) ||
                        !String.Equals(selected.Parent.FullName, library.FullName, StringComparison.OrdinalIgnoreCase))
                        return;
                    current = selected.Name;
                    try { selected.LastWriteTimeUtc = DateTime.UtcNow; }
                    catch (IOException) { }
                }
                foreach (var entry in OldVehicleEntries(library, current, current == null ? 2 : 1)) {
                    try { EvictVehicle(library, entry, null); }
                    catch (IOException) { }
                    catch (UnauthorizedAccessException) { }
                    catch (Exception error) { FaultLog.Record("Vehicle cache entry", error); }
                }
            } catch (Exception error) { FaultLog.Record("Vehicle cache maintenance", error); }
        }

        void ScanOldVehicles(List<SpaceItem> items) {
            var library = new DirectoryInfo(VehicleLibrary);
            foreach (var entry in OldVehicleEntries(library, null, 1)) {
                try {
                    SpaceItem item = InspectVehicle(entry);
                    if (item != null) items.Add(item);
                } catch (IOException) { }
                  catch (UnauthorizedAccessException) { }
                  catch (Exception error) { FaultLog.Record("Vehicle cache scan", error); }
            }
        }

        void RemoveOldVehicle(SpaceItem item) {
            var library = new DirectoryInfo(VehicleLibrary);
            // Never derive a removal path from a caller-supplied path. Recheck
            // recency too, since Play may have reused this setup after scanning.
            foreach (var entry in OldVehicleEntries(library, null, 1)) {
                if (item != null && item.Kind == "vehicle" &&
                    String.Equals(entry.Folder.FullName, item.Path, StringComparison.OrdinalIgnoreCase) &&
                    EvictVehicle(library, entry, item)) return;
            }
            throw new IOException("The vehicle runtime has changed or is protected.");
        }

        static SpaceItem InspectVehicle(VehicleEntry entry) {
            long bytes = 0;
            var signature = new StringBuilder(entry.ReceiptHash);
            if (!VehicleTree(entry, entry.Folder, "", signature, ref bytes)) return null;
            return new SpaceItem("vehicle", entry.Folder.FullName, bytes, entry.Folder.LastWriteTimeUtc,
                entry.Key.Substring(0, 8) + " / " + entry.Profile, VehicleDigest(signature.ToString()));
        }

        static bool VehicleTree(VehicleEntry entry, DirectoryInfo folder, string prefix,
                                StringBuilder signature, ref long bytes, List<FileSystemInfo> plan = null) {
            if (!PlainDirectory(folder)) return false;
            foreach (var item in folder.GetFileSystemInfos().OrderBy(f => f.Name, StringComparer.Ordinal)) {
                string name = item.Name;
                string relative = prefix + name;
                if (IsLink(item) || name.Equals(".keep", StringComparison.OrdinalIgnoreCase) ||
                    (item.Attributes & FileAttributes.ReadOnly) != 0) return false;
                if (signature != null)
                    signature.Append('|').Append(relative).Append(':').Append(item.CreationTimeUtc.Ticks)
                             .Append(':').Append(item.LastWriteTimeUtc.Ticks).Append(':').Append((int)item.Attributes);
                var child = item as DirectoryInfo;
                if (child != null) {
                    if (prefix == "" && name != "assets" && name != "shaders") return false;
                    if (!VehicleTree(entry, child, relative + "/", signature, ref bytes, plan)) return false;
                    if (plan != null) plan.Add(child);
                    continue;
                }
                var file = (FileInfo)item;
                if (plan != null && relative != "shared.json") plan.Add(file);
                bool executable = prefix == "" && (name == SharedExe || name == RakeExe ||
                    Regex.IsMatch(name, @"\AControl Dial [0-9a-f]{16}-[0-9a-f]{16}-[0-9a-f]{16}\.exe\z"));
                string expected = Field(entry.Sidecars, relative, "");
                if (prefix == "") {
                    if (!executable && !VehicleSupportFiles.Contains(name) && expected == "") return false;
                } else if (ProtectedFile(relative)) return false;
                if (item.Extension.Equals(".ini", StringComparison.OrdinalIgnoreCase) && expected == "") return false;
                if (expected != "" && expected != Hash(file.FullName)) return false;
                // Test every member before unpublishing. Windows denies write
                // access to running game and Control Dial images.
                using (File.Open(file.FullName, FileMode.Open, executable ? FileAccess.ReadWrite : FileAccess.Read,
                                 FileShare.None)) { }
                if (signature != null) {
                    long owned = ExclusiveBytes(file);
                    bytes = checked(bytes + owned);
                    signature.Append(':').Append(file.Length).Append(':').Append(owned);
                }
            }
            return true;
        }

        static bool EvictVehicle(DirectoryInfo library, VehicleEntry entry, SpaceItem expected) {
            long unused = 0;
            if (expected != null) {
                var actual = InspectVehicle(entry);
                if (actual == null || actual.Bytes != expected.Bytes || actual.DateUtc != expected.DateUtc ||
                    actual.Fingerprint != expected.Fingerprint) return false;
            } else if (!VehicleTree(entry, entry.Folder, "", null, ref unused)) return false;

            // Unpublish first. Keep shared.json until last so a later pass can
            // finish an interrupted eviction without leaving a broken cache hit.
            var folder = entry.Folder;
            if (!PlainDirectory(folder)) return false;
            if (!entry.Pending) folder.MoveTo(Path.Combine(library.FullName, Evicted + entry.Key));
            if (!PlainDirectory(folder)) return false;
            var pending = PublishedVehicle(folder);
            if (pending == null || pending.ReceiptHash != entry.ReceiptHash) return false;
            var plan = new List<FileSystemInfo>();
            if (!VehicleTree(pending, folder, "", null, ref unused, plan)) return false;
            // Remove only the entries actually checked. Never use recursive
            // deletion, which would also remove files that appeared later.
            foreach (var item in plan) {
                if (!PlainDirectory(folder)) return false;
                var file = item as FileInfo;
                if (file != null) {
                    long size = file.Length;
                    DateTime saved = file.LastWriteTimeUtc;
                    if (!PlainDirectory(file.Directory)) return false;
                    file.Refresh();
                    if (!file.Exists || IsLink(file) || file.Length != size ||
                        file.LastWriteTimeUtc != saved) return false;
                    file.Delete();
                } else {
                    var dir = (DirectoryInfo)item;
                    if (!PlainDirectory(dir)) return false;
                    dir.Delete();
                }
            }
            if (!PlainDirectory(folder)) return false;
            var rest = folder.GetFileSystemInfos();
            if (rest.Length != 1 || rest[0].Name != "shared.json" || IsLink(rest[0])) return false;
            rest[0].Delete();
            folder.Delete();
            return true;
        }

        static bool ProtectedFile(string relative) {
            // Limit exceptions to the shipped menu worlds and Noto font notices.
            return Regex.IsMatch(relative, @"\.(gwsmod|gwsvehicle|groundwork-simulator|bak|zip|md|txt)\z", RegexOptions.IgnoreCase)
                && relative != "assets/menu/start-menu-world.groundwork-simulator"
                && relative != "assets/menu/start-menu-world.previous.groundwork-simulator"
                && relative != "assets/fonts/noto/CJK-LICENSE.txt"
                && relative != "assets/fonts/noto/OFL.txt"
                && relative != "assets/fonts/noto/README.md";
        }
    }
}
