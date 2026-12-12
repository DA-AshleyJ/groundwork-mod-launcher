using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace GroundworkLauncher {
    internal sealed partial class Store {
        string VehicleLibrary { get { return Path.Combine(Home, "Vehicle Runtimes"); } }
        const string SharedExe = "Groundwork Shared Vehicle Mods.exe";
        const string Evicted = ".evicted-";

        // Root support files copied by stage_stock_files, plus generated session files.
        static readonly HashSet<string> VehicleSupportFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
            "shared.json", "default.ron", "dxcompiler.dll", "dxil.dll", "steam_api64.dll",
            "model-textures.packaged.json", "save-profile.txt", "steam_appid.txt",
            "GroundworkPTO.dll", "GroundworkTipperPTO.dll", "hooklift-hydraulic.wav"
        };

        // Called on the library worker and after successful preparation, including cache hits.
        // Only the builder's published shared runtimes participate. Never age out staging
        // directories, user folders or files in other libraries.
        internal void PruneVehicleRuntimes(string current) {
            try {
                var library = new DirectoryInfo(VehicleLibrary);
                if (!library.Exists || IsLink(library) || IsLink(library.Parent)) return;
                if (current != null) {
                    var selected = new DirectoryInfo(current);
                    if (!selected.Exists || IsLink(selected) ||
                        !String.Equals(selected.Parent.FullName, library.FullName, StringComparison.OrdinalIgnoreCase))
                        return;
                    current = selected.Name;
                    try { selected.LastWriteTimeUtc = DateTime.UtcNow; }
                    catch (IOException) { } // Still reserve the current slot below.
                }
                int spare = current == null ? 2 : 1;
                foreach (var folder in library.GetDirectories().OrderByDescending(d => d.LastWriteTimeUtc)) {
                    if (String.Equals(current, folder.Name, StringComparison.OrdinalIgnoreCase)) continue;
                    try {
                        bool pending = folder.Name.StartsWith(Evicted, StringComparison.Ordinal);
                        string key = pending ? folder.Name.Substring(Evicted.Length) : folder.Name;
                        if (!Regex.IsMatch(key, @"\A[0-9a-f]{24}\z") || IsLink(folder)) continue;
                        var receipt = new FileInfo(Path.Combine(folder.FullName, "shared.json"));
                        if (!receipt.Exists || IsLink(receipt) || receipt.Length > 1024 * 1024) continue;
                        var record = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(
                            File.ReadAllText(receipt.FullName));
                        if (!Regex.IsMatch(Field(record, "runtime_sha256", ""), @"\A[0-9a-f]{64}\z") ||
                            !Regex.IsMatch(Field(record, "builder_sha256", ""), @"\A[0-9a-f]{64}\z") ||
                            Field(record, "save_profile", "") == "") continue;
                        if (!pending) {
                            if (!File.Exists(Path.Combine(folder.FullName, SharedExe))) continue;
                            if (spare > 0) { spare--; continue; }
                        }
                        object sidecars;
                        record.TryGetValue("sidecar_sha256", out sidecars);
                        if (!CanEvict(folder, sidecars as Dictionary<string, object>)) continue;

                        // Unpublish first. An interrupted delete cannot leave a broken cache hit.
                        // Keep the receipt until last so a later pass can retry.
                        if (!pending) folder.MoveTo(Path.Combine(library.FullName, Evicted + key));
                        foreach (var child in folder.GetDirectories()) child.Delete(true);
                        foreach (var file in folder.GetFiles())
                            if (!file.Name.Equals("shared.json", StringComparison.OrdinalIgnoreCase)) file.Delete();
                        File.Delete(Path.Combine(folder.FullName, "shared.json"));
                        folder.Delete();
                    } catch (IOException) { } // In use by the game or another launcher.
                      catch (UnauthorizedAccessException) { }
                      catch (Exception error) { FaultLog.Record("Vehicle cache entry", error); }
                }
            } catch (Exception error) { FaultLog.Record("Vehicle cache maintenance", error); }
        }

        static bool IsLink(FileSystemInfo entry) {
            return (entry.Attributes & FileAttributes.ReparsePoint) != 0;
        }

        static bool CanEvict(DirectoryInfo folder, Dictionary<string, object> sidecars) {
            foreach (var item in folder.GetFileSystemInfos()) {
                if (IsLink(item) || item.Name.Equals(".keep", StringComparison.OrdinalIgnoreCase)) return false;
                var child = item as DirectoryInfo;
                if (child != null) {
                    if (child.Name != "assets" && child.Name != "shaders") return false;
                    if (!SafeAssets(child)) return false;
                } else if (item.Name == SharedExe ||
                           Regex.IsMatch(item.Name, @"\AControl Dial [0-9a-f]{16}-[0-9a-f]{16}-[0-9a-f]{16}\.exe\z")) {
                    // Includes generated Control Dial executables. Windows denies write access
                    // to a running image even when it has no visible game window.
                    using (File.Open(item.FullName, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { }
                } else if (item.Extension.Equals(".ini", StringComparison.OrdinalIgnoreCase)) {
                    if (Field(sidecars, item.Name, "") != Hash(item.FullName)) return false;
                } else if (!VehicleSupportFiles.Contains(item.Name) &&
                           (sidecars == null || !sidecars.ContainsKey(item.Name))) return false;
            }
            return true;
        }

        static bool SafeAssets(DirectoryInfo folder) {
            foreach (var item in folder.GetFileSystemInfos()) {
                if (IsLink(item) || ProtectedFile(item)) return false;
                var child = item as DirectoryInfo;
                if (child != null && !SafeAssets(child)) return false;
            }
            return true;
        }

        static bool ProtectedFile(FileSystemInfo item) {
            // The two stock start-menu worlds ship in assets/menu with the save extension.
            return Regex.IsMatch(item.Name, @"\.(gwsmod|gwsvehicle|groundwork-simulator)\z", RegexOptions.IgnoreCase)
                && item.Name != "start-menu-world.groundwork-simulator"
                && item.Name != "start-menu-world.previous.groundwork-simulator";
        }
    }
}
