using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal static class FaultLog {
        static readonly object Gate = new object();
        internal static string Folder {
            get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "GroundworkLauncher", "Logs"); }
        }
        internal static void Record(string area, Exception error) {
            if (error == null) return;
            try {
                string detail = error.ToString();
                if (detail.Length > 16384) detail = detail.Substring(0, 16384) + "\n[truncated]";
                string line = DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture) +
                    " UTC | " + area + Environment.NewLine + detail + Environment.NewLine + Environment.NewLine;
                lock (Gate) {
                    Directory.CreateDirectory(Folder);
                    string current = Path.Combine(Folder, "launcher.log");
                    string previous = Path.Combine(Folder, "launcher.previous.log");
                    if (File.Exists(current) && new FileInfo(current).Length + Encoding.UTF8.GetByteCount(line) > 2 * 1024 * 1024) {
                        if (File.Exists(previous)) File.Delete(previous);
                        File.Move(current, previous);
                    }
                    File.AppendAllText(current, line, new UTF8Encoding(false));
                }
            } catch { /* Logging must not mask the original fault. */ }
        }
    }
    public sealed class Mod {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Category { get; set; }
        public string MapTarget { get; set; }
        public string RuntimeRole { get; set; }
        public string StockTarget { get; set; }
        public string[] Requires { get; set; }
        public string File { get; set; }
        public string ContentSha256 { get; set; }
        public bool Enabled { get; set; }
        public long FileLength { get; set; }
        public long LastWriteUtcTicks { get; set; }
    }
    public sealed class Settings {
        public string Game { get; set; }
        public string MapRuntime { get; set; }
        public string Window { get; set; }
        public int Slot { get; set; }
        public bool Safe { get; set; }
        public bool RakeEnabled { get; set; }
        public bool TrimBuildCache { get; set; }
        public List<Mod> Mods { get; set; }
        public List<Mod> PendingImports { get; set; }
        public Settings() {
            Game = @"C:\Program Files (x86)\Steam\steamapps\common\Groundwork Simulator";
            MapRuntime = ""; Window = Store.DefaultWindowSize; Slot = 10; Safe = true;
            Mods = new List<Mod>(); PendingImports = new List<Mod>();
        }
    }
    internal sealed partial class Store {
        internal static bool RailMap(Mod map) {
            return map != null && map.Category == "Maps" && map.Id == "beckdale-stations";
        }
        internal const string WoodlandRole = "tree-replacement";
        internal static bool Scenery(Mod mod) {
            return mod.RuntimeRole == WoodlandRole || mod.RuntimeRole == "rock-replacement" ||
                mod.RuntimeRole == "grass-replacement";
        }
        internal const string ControlDialRole = "control-dial";
        public static readonly string[] Categories = {"Scripts / Tools", "Maps", "Vehicles",
            "Items", "Production Facilities", "Prefabs"};
        internal const string DefaultWindowSize = "1280x800";
        internal const string UseGameDisplaySetting = "Use game setting";
        internal const string InvalidWindowSize = "Enter a window size like 1920x1080. Each dimension must be between 1 and 16384.";
        const int MaxWindowDimension = 16384;
        public static readonly string[] Sizes = {
            UseGameDisplaySetting, "1024x700", "1280x720", DefaultWindowSize, "1366x768", "1600x900",
            "1920x1080", "1920x1200", "2560x1080", "2560x1440", "2560x1600", "2880x1800",
            "3440x1440", "3840x1080", "3840x1600", "3840x2160", "5120x1440", "5120x2160", "7680x2160"
        };
        public static string ParseWindowSize(string value) {
            string text = (value ?? "").Trim();
            if (String.Equals(text, UseGameDisplaySetting, StringComparison.OrdinalIgnoreCase) ||
                String.Equals(text, L.T(UseGameDisplaySetting), StringComparison.OrdinalIgnoreCase))
                return UseGameDisplaySetting;
            var match = Regex.Match(text, @"\A([0-9]{1,5})\s*[xX×]\s*([0-9]{1,5})\z");
            if (!match.Success) return null;
            int width = int.Parse(match.Groups[1].Value, CultureInfo.InvariantCulture);
            int height = int.Parse(match.Groups[2].Value, CultureInfo.InvariantCulture);
            if (Math.Min(width, height) < 1 || Math.Max(width, height) > MaxWindowDimension) return null;
            return String.Format(CultureInfo.InvariantCulture, "{0}x{1}", width, height);
        }
        public readonly string Home;
        public readonly string Base;
        readonly string saves;
        readonly object builderLock = new object();
        string builderPath;
        public Store(string home = null, string application = null, string saveRoot = null) {
            Home = home ?? Installation.Home;
            Base = application ?? AppDomain.CurrentDomain.BaseDirectory;
            saves = saveRoot ?? Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        }
        public string Project {
            get { var folder = new DirectoryInfo(Base); return (folder.Parent ?? folder).FullName; }
        }
        string Builder {
            get {
                lock (builderLock) {
                    if (builderPath == null) builderPath = ExtractRuntimeFile("VehicleRuntimeBuilder", "Vehicle Runtime Builder.exe");
                    return builderPath;
                }
            }
        }
        public readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        string Config { get { return Path.Combine(Home, "launcher.json"); } }

        public Settings Load() {
            if (File.Exists(Config)) return Json.Deserialize<Settings>(File.ReadAllText(Config));
            var settings = new Settings();
            if (Installation.CranePreview) return settings;
            string old = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "GroundworkVehicleModLoader", "settings.json");
            if (File.Exists(old)) {
                var previous = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(old));
                settings.Game = Field(previous, "game", settings.Game);
                settings.Window = Field(previous, "window_size", settings.Window);
                object slot, safe, packages;
                if (previous.TryGetValue("slot", out slot) && slot is int) settings.Slot = (int)slot;
                if (previous.TryGetValue("safe_mode", out safe) && safe is bool) settings.Safe = (bool)safe;
                if (previous.TryGetValue("packages", out packages) && packages is System.Collections.IEnumerable) {
                    foreach (var item in (System.Collections.IEnumerable)packages) {
                        var record = item as Dictionary<string, object>;
                        if (record == null) continue;
                        string archive = Field(record, "archive", "");
                        if (File.Exists(archive)) settings.Mods.Add(new Mod {
                            Id = Field(record, "mod_id", ""), Name = Field(record, "name", ""), Category = "Vehicles",
                            File = archive, Enabled = !record.ContainsKey("enabled") || Equals(record["enabled"], true)
                        });
                    }
                }
            }
            string bundled = Path.Combine(Base, "Packages", "Volvo L120H.gwsvehicle");
            if (settings.Mods.Count == 0 && File.Exists(bundled)) settings.Mods.Add(new Mod {
                Id = "volvo-l120h", Name = "Dunfell Q19", Category = "Vehicles", File = bundled, Enabled = true
            });
            return settings;
        }
        public void Save(Settings settings) {
            Directory.CreateDirectory(Home);
            string temp = Path.Combine(Home, Guid.NewGuid().ToString("N") + ".tmp");
            try {
                System.IO.File.WriteAllText(temp, Json.Serialize(settings), new UTF8Encoding(false));
                if (File.Exists(Config)) File.Replace(temp, Config, null);
                else File.Move(temp, Config);
            } finally { if (File.Exists(temp)) File.Delete(temp); }
        }
        string VehicleProfile(string executable) {
            string receipt = Path.Combine(Path.GetDirectoryName(executable), "shared.json");
            var runtime = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(receipt));
            string profile = Field(runtime, "save_profile", "");
            if (!Regex.IsMatch(profile, @"\A(?:groundwork-(?:mix-test0|tipper-v1|mods-test)|gws-map-[0-9a-f]{12})\z"))
                throw new InvalidDataException(L.T("The vehicle runtime has an invalid save profile."));
            return profile;
        }
        string VehicleSavePath(int slot, string executable) {
            string profile = VehicleProfile(executable);
            return Path.Combine(saves, profile, profile,
                "data", "saves", "slots", "slot-" + slot.ToString("00") + ".groundwork-simulator");
        }
        // Groundwork writes these three fields together inside ControlBindingOverrides.
        static readonly Regex UsbControls = new Regex(
            @"(?ms)^(?<manual> {8}joystick:.*?^ {8}joystick_machine_contexts:.*?)^(?<dual> {8}dual_joystick: DualJoystickSettings\(.*?^ {8}\),)",
            RegexOptions.CultureInvariant);
        static readonly Regex UsbEnabled = new Regex(@"(?m)^ {12}enabled: true,", RegexOptions.CultureInvariant);
        static readonly Regex UsbAssigned = new Regex(
            @"(?ms)^ {12}devices:(?:(?!^ {12}[a-z_]+:).)*?\bSome\(", RegexOptions.CultureInvariant);
        static readonly Regex NoManualUsbBindings = new Regex(
            @"\A\s*joystick:\s*\{\s*\},\s*joystick_machine_contexts:\s*\{\s*\},\s*\z",
            RegexOptions.CultureInvariant);
        static readonly Regex GamepadBindings = new Regex(
            @"(?ms)^ {8}xbox_controller:.*?^ {8}xbox_machine_contexts:.*?(?=^ {8}joystick:)",
            RegexOptions.CultureInvariant);
        static readonly Regex NoGamepadBindings = new Regex(
            @"\A\s*xbox_controller:\s*\{\s*\},\s*xbox_machine_contexts:\s*\{\s*\},\s*\z",
            RegexOptions.CultureInvariant);

        internal static string InheritUsbControls(string session, string steam) {
            var gamepadTarget = GamepadBindings.Match(session);
            var gamepadSource = GamepadBindings.Match(steam);
            if (gamepadTarget.Success && gamepadSource.Success && NoGamepadBindings.IsMatch(gamepadTarget.Value))
                session = session.Substring(0, gamepadTarget.Index) + gamepadSource.Value +
                          session.Substring(gamepadTarget.Index + gamepadTarget.Length);

            var target = UsbControls.Match(session);
            var source = UsbControls.Match(steam);
            if (!target.Success || !source.Success) return session;
            string dual = target.Groups["dual"].Value;
            string steamDual = source.Groups["dual"].Value;
            if ((!UsbEnabled.IsMatch(dual) || !UsbAssigned.IsMatch(dual)) &&
                UsbEnabled.IsMatch(steamDual) && UsbAssigned.IsMatch(steamDual)) dual = steamDual;
            string manual = target.Groups["manual"].Value;
            if (NoManualUsbBindings.IsMatch(manual)) manual = source.Groups["manual"].Value;
            return session.Substring(0, target.Index) + manual + dual + session.Substring(target.Index + target.Length);
        }

        public void InitialiseSessionSettings(string executable, bool mapSession, bool vehicles, bool localVehicleProfile = false) {
            if (!mapSession && !vehicles) return;
            const string steam = "groundwork-simulator";
            string profile;
            if (vehicles) profile = VehicleProfile(executable);
            else {
                var directory = Path.GetFileName(Path.GetDirectoryName(executable));
                var match = Regex.Match(directory, @"\A(gws-map-[0-9a-f]{12})(?:-main-map)?\z");
                if (!match.Success) throw new InvalidDataException(L.T("The map runtime has an invalid settings profile."));
                profile = match.Groups[1].Value;
            }
            string source = Path.Combine(saves, steam, steam, "config", "settings.ron");
            string folder = Path.Combine(saves, profile, profile, "config");
            string target = Path.Combine(folder, "settings.ron");
            bool existing = File.Exists(target);
            bool steamExists = File.Exists(source);
            if (!existing && !steamExists) return;
            string original = File.ReadAllText(existing ? target : source);
            string settingsText = existing && steamExists
                ? InheritUsbControls(original, File.ReadAllText(source)) : original;
            if (localVehicleProfile)
                settingsText = Regex.Replace(settingsText, @"(?m)^(\s*steam_cloud:\s*)true,", "${1}false,");
            if (existing && settingsText == original) return;
            Directory.CreateDirectory(folder);
            string temporary = Path.Combine(folder, Guid.NewGuid().ToString("N") + ".tmp");
            try {
                File.WriteAllText(temporary, settingsText, new UTF8Encoding(false));
                if (existing) File.Replace(temporary, target, null);
                else {
                    try { File.Move(temporary, target); }
                    catch (IOException) { if (!File.Exists(target)) throw; }
                }
            } finally {
                if (File.Exists(temporary)) File.Delete(temporary);
            }
        }
        static Dictionary<string, string> VehicleSelection(IEnumerable<Mod> packages) {
            // Woodland has no saved machines, even when it is the only selected package.
            return packages.Where(mod => !Scenery(mod))
                .ToDictionary(Key, mod => mod.Name, StringComparer.Ordinal);
        }
        public bool CheckVehicleSave(int slot, List<Mod> packages, string executable) {
            string save = VehicleSavePath(slot, executable);
            if (!File.Exists(save)) return true;
            string receipt = save + ".launcher-mods.json";
            if (!File.Exists(receipt)) return false;
            var previous = Json.Deserialize<Dictionary<string, string>>(File.ReadAllText(receipt));
            if (previous == null || previous.Count == 0)
                throw new InvalidDataException(L.T("The slot's mod list could not be read."));
            var current = VehicleSelection(packages);
            var missing = previous.Where(entry => !current.ContainsKey(entry.Key)).Select(entry => entry.Value).ToArray();
            if (missing.Length > 0)
                throw new InvalidOperationException(L.T("Slot ") + slot + L.T(" requires ") + String.Join(", ", missing) +
                    L.T(". Re-enable these mods or choose a different slot."));
            var added = current.Where(entry => !previous.ContainsKey(entry.Key)).Select(entry => entry.Value).ToArray();
            if (added.Length > 0)
                throw new InvalidOperationException(L.T("Slot ") + slot + L.T(" was saved without ") + String.Join(", ", added) +
                    L.T(". Restore its mod selection or choose a different slot."));
            return true;
        }
        public void RecordVehicleSave(int slot, List<Mod> packages, string executable) {
            string save = VehicleSavePath(slot, executable);
            string receipt = save + ".launcher-mods.json";
            Directory.CreateDirectory(Path.GetDirectoryName(save));
            string temp = Path.Combine(Path.GetDirectoryName(save), Guid.NewGuid().ToString("N") + ".tmp");
            try {
                File.WriteAllText(temp, Json.Serialize(VehicleSelection(packages)), new UTF8Encoding(false));
                if (File.Exists(receipt)) File.Replace(temp, receipt, null);
                else File.Move(temp, receipt);
            } finally { if (File.Exists(temp)) File.Delete(temp); }
        }

        public string ModsFolder(Settings settings) {
            return Installation.ModsPath(Home, settings.Game);
        }
        public string EnsureModsFolder(Settings settings) {
            if (!File.Exists(Path.Combine(settings.Game, "game.exe")))
                throw new IOException(L.T("Choose the Groundwork game folder in Settings."));
            string folder = ModsFolder(settings);
            Directory.CreateDirectory(folder);
            if ((File.GetAttributes(folder) & FileAttributes.ReparsePoint) != 0)
                throw new IOException(L.T("The Mods folder cannot be a link."));
            return folder;
        }
        static bool GameMod(Mod mod) {
            return mod.Category == "Vehicles" || mod.Category == "Maps" || !String.IsNullOrEmpty(mod.MapTarget) ||
                mod.RuntimeRole == "aggregate-tipper-pto" || mod.RuntimeRole == ControlDialRole || Scenery(mod);
        }
        static bool SameFile(string left, string right) {
            return String.Equals(left, right, StringComparison.OrdinalIgnoreCase);
        }
        public static string Key(Mod mod) {
            return mod.Category + ":" + mod.Id;
        }
        static void Stamp(Mod mod, FileInfo info) {
            mod.FileLength = info.Length;
            mod.LastWriteUtcTicks = info.LastWriteTimeUtc.Ticks;
        }
        static string AutoCategory(string path) {
            switch (Path.GetExtension(path).ToLowerInvariant()) {
                case ".gwsvehicle": case ".groundwork-simulator-map": case ".gwsmod": return "All mods";
                case ".exe": case ".cmd": case ".bat": case ".ps1": case ".dll": return "Scripts / Tools";
                default: return null;
            }
        }
        sealed class PackageScanCache {
            public string LauncherBuild { get; set; }
            public Dictionary<string, Mod> Packages { get; set; }
        }

        Dictionary<string, Mod> ReadScanCache(string path) {
            try {
                if (File.Exists(path) && new FileInfo(path).Length < 2 * 1024 * 1024) {
                    var cache = Json.Deserialize<PackageScanCache>(File.ReadAllText(path));
                    if (cache != null && cache.LauncherBuild == typeof(Store).Module.ModuleVersionId.ToString() &&
                        cache.Packages != null)
                        return new Dictionary<string, Mod>(cache.Packages, StringComparer.OrdinalIgnoreCase);
                }
            } catch (Exception error) { FaultLog.Record("Read package scan cache", error); }
            return new Dictionary<string, Mod>(StringComparer.OrdinalIgnoreCase);
        }

        void SaveScanCache(string path, Dictionary<string, Mod> packages) {
            string temporary = Path.Combine(Home, Guid.NewGuid().ToString("N") + ".tmp");
            try {
                Directory.CreateDirectory(Home);
                File.WriteAllText(temporary, Json.Serialize(new PackageScanCache {
                    LauncherBuild = typeof(Store).Module.ModuleVersionId.ToString(), Packages = packages
                }), new UTF8Encoding(false));
                if (File.Exists(path)) File.Replace(temporary, path, null);
                else File.Move(temporary, path);
            } catch (Exception error) { FaultLog.Record("Write package scan cache", error); }
            finally {
                try { File.Delete(temporary); }
                catch (IOException error) { FaultLog.Record("Remove temporary package scan cache", error); }
                catch (UnauthorizedAccessException error) { FaultLog.Record("Remove temporary package scan cache", error); }
            }
        }

        static bool StillCurrent(Mod mod, FileInfo info) {
            return mod != null && mod.LastWriteUtcTicks == info.LastWriteTimeUtc.Ticks &&
                (mod.StockTarget != null || !info.Extension.Equals(".gwsvehicle", StringComparison.OrdinalIgnoreCase)) &&
                mod.FileLength == info.Length;
        }

        public List<string> RefreshLibrary(Settings settings, bool migrate) {
            if (migrate) {
                PruneVehicleRuntimes(null);
                if (settings.TrimBuildCache) TrimBuilds();
            }
            string folder = EnsureModsFolder(settings);
            var issues = new List<string>();
            var previous = (settings.Mods ?? new List<Mod>()).Where(m => !String.IsNullOrEmpty(m.File)).ToList();
            var known = previous.GroupBy(m => m.File, StringComparer.OrdinalIgnoreCase)
                .ToDictionary(group => group.Key, group => group.First(), StringComparer.OrdinalIgnoreCase);
            var pending = new List<Mod>();
            var migrations = settings.PendingImports ?? new List<Mod>();
            if (migrate) migrations = migrations.Concat(previous.Where(
                m => !SameFile(Path.GetDirectoryName(m.File), folder))).ToList();
            foreach (var old in migrations.Where(m => File.Exists(m.File)).GroupBy(
                     m => m.File, StringComparer.OrdinalIgnoreCase).Select(group => group.First())) {
                try {
                    var installed = Import(old.File, old.Category, settings, old);
                    installed.Enabled = old.Enabled && GameMod(installed);
                    known[installed.File] = installed;
                } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                    pending.Add(old);
                    issues.Add(L.T("Could not copy ") + old.Name + ": " + error.Message);
                }
            }
            string cachePath = Path.Combine(Home, "package-scan.json");
            var cached = ReadScanCache(cachePath);
            var nextCache = new Dictionary<string, Mod>(StringComparer.OrdinalIgnoreCase);
            bool cacheChanged = false;
            // The existing selection wins if a second file declares the same mod ID.
            var selected = new Dictionary<string, Mod>(StringComparer.OrdinalIgnoreCase);
            foreach (string path in Directory.GetFiles(folder).OrderByDescending(path => known.ContainsKey(path))
                     .ThenBy(path => path, StringComparer.OrdinalIgnoreCase)) {
                Mod old;
                known.TryGetValue(path, out old);
                string category = old == null ? AutoCategory(path) : old.Category;
                if (category == null) continue;
                try {
                    var info = new FileInfo(path);
                    if ((info.Attributes & FileAttributes.ReparsePoint) != 0)
                        throw new IOException(L.T("A link cannot be loaded as a mod."));
                    Mod mod;
                    if (StillCurrent(old, info)) {
                        mod = old;
                    } else {
                        Mod inspected;
                        if (old != null || !cached.TryGetValue(path, out inspected) || !StillCurrent(inspected, info) ||
                            !SameFile(inspected.File, path)) {
                            inspected = Inspect(path, category, old);
                            Stamp(inspected, info);
                            cacheChanged = true;
                        }
                        mod = inspected;
                        nextCache[path] = inspected;
                    }
                    mod.Enabled = old != null && old.Enabled && Key(old) == Key(mod) && GameMod(mod);
                    Mod active;
                    if (selected.TryGetValue(Key(mod), out active)) {
                        // Import keeps superseded packages available for older saves.
                        if (!known.ContainsKey(active.File) || !IsLibraryRevision(active, mod))
                            issues.Add(Path.GetFileName(path) + L.T(": duplicate ID ") + mod.Id + ".");
                        continue;
                    }
                    selected.Add(Key(mod), mod);
                } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                    issues.Add(Path.GetFileName(path) + ": " + error.Message);
                }
            }
            // Settings store the selected package. Keep inspection results for other revisions separately.
            foreach (var mod in selected.Values) nextCache.Remove(mod.File);
            if (nextCache.Count != cached.Count || (cacheChanged && nextCache.Count != 0) ||
                nextCache.Keys.Any(path => !cached.ContainsKey(path)))
                SaveScanCache(cachePath, nextCache);
            settings.Mods = selected.Values.ToList();
            settings.PendingImports = pending;
            return issues;
        }
        static bool IsLibraryRevision(Mod active, Mod other) {
            string extension = Path.GetExtension(active.File);
            if (AutoCategory(active.File) != "All mods" || !SameFile(extension, Path.GetExtension(other.File)))
                return false;
            string canonical = active.Id + extension;
            foreach (var mod in new[] { active, other }) {
                string name = Path.GetFileName(mod.File);
                if (SameFile(name, canonical)) continue;
                if (!name.StartsWith(active.Id + "-", StringComparison.OrdinalIgnoreCase) ||
                    name.Length != canonical.Length + 17 ||
                    !SameFile(name, active.Id + "-" + Hash(mod.File).Substring(0, 16) + extension))
                    return false;
            }
            return true;
        }

        Mod Inspect(string source, string selectedCategory, Mod previous = null) {
            string extension = Path.GetExtension(source).ToLowerInvariant();
            string category = selectedCategory, name = Path.GetFileNameWithoutExtension(source), id = "", target = "", role = "";
            string contentSha256 = null, stockTarget = null;
            string[] required = new string[0];
            bool protectedPackage = (extension == ".gwsmod" || extension == ".gwsvehicle") && ProtectedPackage(source);
            if (extension == ".gwsvehicle") {
                var output = CallBuilder("--project", Project, "--validate", source);
                var data = Json.Deserialize<Dictionary<string, object>>(output);
                category = "Vehicles"; name = Field(data, "name", ""); id = Field(data, "mod_id", "");
                stockTarget = Field(data, "stock_target", "");
                contentSha256 = Field(data, "content_sha256", null);
            } else if (extension == ".groundwork-simulator-map" || extension == ".gwsmod") {
                CallBuilder("--author", "check", source);
                var manifest = protectedPackage
                    ? Json.Deserialize<Dictionary<string, object>>(CallBuilder("--project", Project, "--validate", source))
                    : Manifest(source);
                if (extension == ".groundwork-simulator-map") {
                    if (Field(manifest, "format", "") != "groundwork-simulator-map" || !VersionOne(manifest, "formatVersion"))
                        throw new InvalidDataException(L.T("This map needs the version 1 Groundwork map format."));
                    category = "Maps"; id = Field(manifest, "slug", "");
                    if (id == "main-map" || id == "main-map-v2")
                        throw new InvalidDataException(L.T("This map uses a stock campaign ID. Export it with a unique map slug."));
                } else {
                    if (Field(manifest, "format", "") != "groundwork-mod" || !VersionOne(manifest, "version"))
                        throw new InvalidDataException(L.T("This archive needs a version 1 Groundwork mod manifest."));
                    category = Field(manifest, "category", "");
                    id = Field(manifest, "mod_id", "");
                    role = Field(manifest, "runtime_role", "");
                    if (role.Length != 0) {
                        var checkedAddon = protectedPackage ? manifest :
                            Json.Deserialize<Dictionary<string, object>>(CallBuilder("--project", Project, "--validate", source));
                        category = Field(checkedAddon, "category", "");
                        id = Field(checkedAddon, "mod_id", "");
                        role = Field(checkedAddon, "runtime_role", "");
                        contentSha256 = Field(checkedAddon, "content_sha256", null);
                        required = ((System.Collections.IList)checkedAddon["requires"]).Cast<string>().ToArray();
                    } else {
                        if (!Categories.Contains(category) || category == "Maps" || category == "Vehicles")
                            throw new InvalidDataException(L.T("Choose a valid mod category and package format."));
                        target = MapPlacements.Target(manifest, category);
                    }
                }
                name = Field(manifest, "name", "");
            } else {
                if (category == "All mods") throw new InvalidDataException(L.T("Choose a category for this file first."));
                if (category == "Maps" || category == "Vehicles")
                    throw new InvalidDataException(L.T("Choose a Groundwork map or vehicle package."));
                if ((extension == ".exe" || extension == ".cmd" || extension == ".bat" ||
                     extension == ".ps1" || extension == ".dll") && category != "Scripts / Tools")
                    throw new InvalidDataException(L.T("Add programs and scripts under Scripts / Tools."));
                if (previous == null) {
                    id = Regex.Replace(name.ToLowerInvariant(), @"[^a-z0-9]+", "-").Trim('-');
                    if (id.Length > 48) id = id.Substring(0, 48).TrimEnd('-');
                } else {
                    id = previous.Id;
                    name = previous.Name;
                }
            }
            if (!Regex.IsMatch(id, @"^[a-z0-9][a-z0-9_-]{0,63}$") ||
                name.Length < 1 || name.Length > 120 || name.Any(Char.IsControl))
                throw new InvalidDataException(L.T("The mod needs a valid ID and display name."));
            return new Mod { Id = id, Name = name, File = source, Category = category, MapTarget = target,
                RuntimeRole = role, StockTarget = stockTarget, Requires = required, ContentSha256 = contentSha256 };
        }

        static bool ProtectedPackage(string path) {
            byte[] magic = Encoding.ASCII.GetBytes("GWSEAL01");
            using (var file = File.OpenRead(path)) {
                foreach (byte value in magic)
                    if (file.ReadByte() != value) return false;
                return true;
            }
        }

        internal static bool CanRepairVehicle(string path) {
            if (!String.Equals(Path.GetExtension(path), ".gwsvehicle", StringComparison.OrdinalIgnoreCase)) return false;
            try {
                var info = new FileInfo(path);
                if (!info.Exists || (info.Attributes & FileAttributes.ReparsePoint) != 0) return false;
                using (var reader = new BinaryReader(File.OpenRead(path)))
                    return reader.ReadUInt32() == 0x04034b50; // ZIP local header, excluding sealed packages.
            } catch (IOException) { return false; }
              catch (UnauthorizedAccessException) { return false; }
        }

        static string ContentHash(Mod mod) {
            return !String.IsNullOrEmpty(mod.ContentSha256) && Regex.IsMatch(mod.ContentSha256, @"\A[0-9a-f]{64}\z")
                ? mod.ContentSha256 : Hash(mod.File);
        }
        public Mod Import(string source, string selectedCategory, Settings settings, Mod previous = null) {
            string folder = EnsureModsFolder(settings);
            source = Path.GetFullPath(source);
            var info = new FileInfo(source);
            if ((info.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException(L.T("A link cannot be imported as a mod."));
            string hash = Hash(source);
            var mod = Inspect(source, selectedCategory, previous);
            string extension = Path.GetExtension(source).ToLowerInvariant();
            string destination = SameFile(Path.GetDirectoryName(source), folder) ? source :
                Path.Combine(folder, mod.Id + extension);
            if (File.Exists(destination) && !SameFile(destination, source)) {
                CheckPackageFile(destination);
                if (Hash(destination) != hash)
                    destination = Path.Combine(folder, mod.Id + "-" + hash.Substring(0, 16) + extension);
            }
            CheckPackageFile(destination);
            if (!File.Exists(destination)) {
                string temp = destination + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try {
                    File.Copy(source, temp);
                    if (Hash(temp) != hash) throw new IOException(L.T("The original file changed during import."));
                    File.Move(temp, destination);
                } finally { if (File.Exists(temp)) File.Delete(temp); }
            } else if (Hash(destination) != hash) {
                throw new IOException(L.T("The library copy has changed."));
            }
            mod.File = destination;
            mod.Enabled = GameMod(mod) && mod.Id != "fellward-f30x" && mod.Id != "fellward-f46x";
            Stamp(mod, new FileInfo(destination));
            return mod;
        }
        internal static bool PackageDropFile(string path) {
            if (String.IsNullOrEmpty(path)) return false;
            try {
                string extension = Path.GetExtension(path).ToLowerInvariant();
                return extension == ".gwsvehicle" || extension == ".gwsmod" ||
                    extension == ".groundwork-simulator-map" || extension == ".zip";
            } catch (ArgumentException) { return false; }
        }
        static bool GroundworkPackage(string path) {
            return PackageDropFile(path) && !Path.GetExtension(path).Equals(".zip", StringComparison.OrdinalIgnoreCase);
        }
        internal static List<string> ExtractPackageBundle(string source, string folder) {
            const long limit = 512L * 1024 * 1024;
            const long entryLimit = 256L * 1024 * 1024;
            var sourceFile = new FileInfo(source);
            if (!sourceFile.Exists || (sourceFile.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException(L.T("Choose a regular ZIP file, not a link."));
            if (sourceFile.Length > limit) throw new InvalidDataException(L.T("ZIP exceeds the 512 MiB limit."));
            using (var archive = ZipFile.OpenRead(source)) {
                if (archive.Entries.Count > 64)
                    throw new InvalidDataException(L.T("ZIP contains too many entries."));
                var entries = new List<ZipArchiveEntry>();
                var filenames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                long total = 0;
                foreach (var entry in archive.Entries) {
                    string name = entry.FullName;
                    bool directory = name.EndsWith("/", StringComparison.Ordinal);
                    string relative = directory ? name.Substring(0, name.Length - 1) : name;
                    if (relative.Length == 0 || relative.IndexOf('\\') >= 0 ||
                        relative.IndexOf(':') >= 0 || relative.Any(Char.IsControl) ||
                        relative.Split('/').Any(part => part.Length == 0 || part == "." || part == ".."))
                        throw new InvalidDataException(L.T("ZIP contains an unsafe path: ") + name);
                    if (directory) continue;
                    string filename = relative.Split('/').Last();
                    if (!GroundworkPackage(filename) || filename.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
                        filename.EndsWith(" ", StringComparison.Ordinal) || filename.EndsWith(".", StringComparison.Ordinal))
                        throw new InvalidDataException(L.T("ZIP may contain Groundwork package files only: ") + name);
                    if (!filenames.Add(filename))
                        throw new InvalidDataException(L.T("ZIP contains duplicate package filenames: ") + filename);
                    if (entry.Length > entryLimit || total > limit - entry.Length)
                        throw new InvalidDataException(L.T("ZIP package contents exceed the size limit."));
                    total += entry.Length;
                    entries.Add(entry);
                    if (entries.Count > 32) throw new InvalidDataException(L.T("ZIP may contain at most 32 packages."));
                }
                if (entries.Count == 0) throw new InvalidDataException(L.T("ZIP contains no Groundwork packages."));
                var files = new List<string>();
                foreach (var entry in entries) {
                    string destination = Path.Combine(folder, entry.FullName.Split('/').Last());
                    using (var input = entry.Open())
                    using (var output = new FileStream(destination, FileMode.CreateNew)) {
                        var buffer = new byte[65536];
                        long count = 0;
                        int length;
                        while ((length = input.Read(buffer, 0, buffer.Length)) != 0) {
                            count += length;
                            if (count > entryLimit || count > entry.Length)
                                throw new InvalidDataException(L.T("ZIP entry exceeds its declared size."));
                            output.Write(buffer, 0, length);
                        }
                        if (count != entry.Length)
                            throw new InvalidDataException(L.T("ZIP entry length does not match its data."));
                    }
                    files.Add(destination);
                }
                return files;
            }
        }
        internal Mod ValidatePackage(string source) {
            return Inspect(Path.GetFullPath(source), "All mods");
        }
        internal List<string> StagePackageBundle(string source, string folder) {
            var packages = ExtractPackageBundle(source, folder);
            // Reject malformed or ambiguous bundles before copying any package into Mods.
            var identities = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (string package in packages) {
                var mod = ValidatePackage(package);
                if (!identities.Add(Key(mod)))
                    throw new InvalidDataException(L.T("ZIP contains duplicate mod ID: ") + mod.Id);
            }
            return packages;
        }
        static void CheckPackageFile(string path) {
            if (File.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new IOException(L.T("A link cannot be used as an installed mod."));
        }
        static bool VersionOne(Dictionary<string, object> manifest, string key) {
            object v;
            return manifest.TryGetValue(key, out v) && v is int && (int)v == 1;
        }
        Dictionary<string, object> Manifest(string path) {
            using (var zip = ZipFile.OpenRead(path)) {
                var entry = zip.GetEntry("manifest.json");
                if (entry == null || entry.Length > 65536) throw new InvalidDataException(L.T("Missing or oversized package manifest."));
                using (var reader = new StreamReader(entry.Open())) {
                    char[] text = new char[65537];
                    int length = reader.ReadBlock(text, 0, text.Length);
                    if (length == text.Length) throw new InvalidDataException(L.T("Package manifest exceeds the size limit."));
                    return Json.Deserialize<Dictionary<string, object>>(new string(text, 0, length));
                }
            }
        }
        public static string Field(Dictionary<string, object> data, string field, string fallback) {
            object value;
            return data != null && data.TryGetValue(field, out value) && value is string ? (string)value : fallback;
        }
        public static string Hash(string path) {
            using (var file = File.OpenRead(path))
                return Hash(file);
        }
        static string Hash(Stream stream) {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
        }
        static string WorksiteHash(string path) {
            using (var map = ZipFile.OpenRead(path)) {
                var entries = new List<string>();
                foreach (var entry in map.Entries.OrderBy(item => item.FullName, StringComparer.Ordinal)) {
                    using (var stream = entry.Open())
                        entries.Add(entry.FullName.Length + ":" + entry.FullName + "=" + Hash(stream));
                }
                using (var identity = new MemoryStream(Encoding.UTF8.GetBytes(String.Join("\n", entries))))
                    return Hash(identity);
            }
        }
        internal string ExtractRuntimeFile(string resourceName, string filename, string destination = null) {
            using (var resource = typeof(Store).Assembly.GetManifestResourceStream(resourceName)) {
                if (resource == null) throw new InvalidDataException(L.T("The launcher is missing its embedded vehicle runtime builder."));
                string digest = Hash(resource);
                string folder = destination ?? Path.Combine(Home, "Runtime Builder", digest);
                string path = Path.Combine(folder, filename);
                if (File.Exists(path) && Hash(path) == digest) return path;

                Directory.CreateDirectory(folder);
                string pending = Path.Combine(folder, Guid.NewGuid().ToString("N") + ".tmp");
                try {
                    resource.Position = 0;
                    using (var output = new FileStream(pending, FileMode.CreateNew)) resource.CopyTo(output);
                    if (File.Exists(path)) File.Replace(pending, path, null);
                    else File.Move(pending, path);
                } catch (IOException) {
                    if (!File.Exists(path) || Hash(path) != digest) throw;
                } finally { File.Delete(pending); }
                return path;
            }
        }
        internal static string OnlineSetupCode(string executable, IEnumerable<Mod> packages) {
            var mods = packages.OrderBy(Key, StringComparer.Ordinal).ToList();
            var identity = new List<string> { mods.Count == 0 ? "groundwork-coop-v2" : "groundwork-coop-v3",
                "exe=" + Hash(executable) };
            if (Path.GetFileName(executable) == RakeExe)
                identity.Add(RakeDll + "=" + Hash(Path.Combine(Path.GetDirectoryName(executable), RakeDll)));
            if (mods.Count > 0) {
                string root = Path.GetDirectoryName(executable);
                string map = "assets/maps/main-map.groundwork-simulator-map";
                identity.Add(map + "=" + WorksiteHash(Path.Combine(root, map)));
                foreach (string name in new[] {
                    "GroundworkPTO.dll", "GroundworkTipperPTO.dll", "GroundworkHookliftPTO.dll",
                    "man-cargo-runtime.dll", "man_drag_actuator.dll", "man_tipper_visual.dll",
                    "tipper_bed.dll", "tipper_visual.dll", "tipper_walk.dll",
                    "dada.dll", "EwrWheels.dll", "GroundworkCranePanel.dll", "GroundworkCabCamera.dll",
                    "ec530_levelling.dll", "ec530_scenery.bin", "hooklift-hook-positions.bin",
                    "model-textures.packaged.json", "assets/man-carrier.pak", "assets/tipper-preview.pak",
                    "assets/volvo-assets.pak", "assets/rigs/scania-xt-6x4.rig.ron", "assets/rigs/v0950.rig.ron",
                    "assets/cabin-cameras.ron", "assets/seated-workers.ron", "assets/vehicle-lights.ron"
                }) {
                    string file = Path.Combine(root, name);
                    if (File.Exists(file)) identity.Add(name + "=" + Hash(file));
                }
                identity.AddRange(mods.Select(mod => Key(mod) + "=" + ContentHash(mod)));
            }
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(String.Join("\n", identity))), 0, 8);
        }
        internal static bool OnlineCodesMatch(string local, string host) {
            return String.Equals(local.Replace("-", ""), host.Trim().Replace("-", ""), StringComparison.OrdinalIgnoreCase);
        }
        static string Quote(string part) {
            string escaped = Regex.Replace(part, @"(\\*)""", @"$1$1\""");
            return "\"" + Regex.Replace(escaped, @"(\\+)$", "$1$1") + "\"";
        }
        public string CallBuilder(params string[] args) {
            return RunBuilder(Builder, args);
        }
        static string RunBuilder(string executable, params string[] args) {
            var info = new ProcessStartInfo(executable, String.Join(" ", args.Select(Quote))) {
                CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true,
                RedirectStandardError = true, StandardErrorEncoding = Encoding.UTF8, StandardOutputEncoding = Encoding.UTF8
            };
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            using (var process = Process.Start(info)) {
                var error = process.StandardError.ReadToEndAsync();
                var output = process.StandardOutput.ReadToEndAsync();
                process.WaitForExit();
                Task.WaitAll(error, output);
                if (process.ExitCode != 0) {
                    var failure = new InvalidOperationException(error.Result.Trim().Length > 0
                        ? error.Result.Trim() : L.T("Vehicle builder exited with an error."));
                    FaultLog.Record("Runtime builder " + info.FileName + " exit " + process.ExitCode, failure);
                    throw failure;
                }
                return output.Result.Trim();
            }
        }
        public string PrepareVehicles(Settings settings, List<Mod> vehicles, string profile = null, Mod dial = null) {
            string game = CompatibleGame(settings, allowSteam01410: true);
            if (Installation.CranePreview) {
                if (Hash(Path.Combine(game, "game.exe")) != Steam01410)
                    throw new InvalidOperationException(L.T("The crane preview requires Steam Groundwork 0.1.4.10."));
                if (profile == null) profile = SteamFleetProfile(vehicles);
            }
            var args = new List<string> {"--project", Project, "--game", game,
                "--library", VehicleLibrary};
            if (profile != null) args.AddRange(new [] { "--profile", profile });
            if (dial != null && Hash(Path.Combine(game, "game.exe")) == Steam01410)
                args.AddRange(new [] { "--dial-package", dial.File });
            args.Add("--");
            args.AddRange(vehicles.Select(mod => mod.File));
            string directory = CallBuilder(args.ToArray());
            string executable = Path.Combine(directory, "Groundwork Shared Vehicle Mods.exe");
            if (!File.Exists(executable)) throw new IOException(L.T("The prepared vehicle executable was not produced."));
            PruneVehicleRuntimes(directory);
            return executable;
        }

        public string PrepareControlDial(Settings settings, string executable, Mod dial, bool stock) {
            string source = stock ? CompatibleGame(settings, allowSteam01410: true) : Path.GetDirectoryName(executable);
            if (stock) executable = Path.Combine(source, "game.exe");
            if (ProtectedPackage(dial.File))
                CallBuilder("--project", Project, "--validate", dial.File);
            string receipt = Path.Combine(source, "shared.json");
            if (!stock && File.Exists(receipt)) {
                var runtime = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(receipt));
                if (String.Equals(Field(runtime, "control_dial_sha256", ""), ContentHash(dial), StringComparison.Ordinal))
                    return executable;
            }
            string stamp = Hash(executable).Substring(0, 16) + "-" +
                ContentHash(dial).Substring(0, 16) + "-" + Hash(Builder).Substring(0, 16);
            string folder = stock ? Path.Combine(Home, "Control Dial Runtimes", stamp) : source;
            string filename = stock ? "game.exe" : "Control Dial " + stamp + ".exe";
            string output = Path.Combine(folder, filename);
            if (File.Exists(output)) return output;

            Directory.CreateDirectory(stock ? Path.GetDirectoryName(folder) : folder);
            string temporary = stock ? folder + "." + Guid.NewGuid().ToString("N") :
                Path.Combine(folder, Guid.NewGuid().ToString("N") + ".tmp.exe");
            try {
                if (stock) {
                    Directory.CreateDirectory(temporary);
                    StageMapFiles(source, temporary);
                    string appId = Path.Combine(temporary, "steam_appid.txt");
                    if (!File.Exists(appId)) File.WriteAllText(appId, "5306540\r\n");
                }
                CallBuilder("--project", Project, "--control-dial", dial.File, executable,
                    stock ? Path.Combine(temporary, filename) : temporary);
                try {
                    if (stock) Directory.Move(temporary, folder);
                    else File.Move(temporary, output);
                } catch (IOException) {
                    if (!File.Exists(output)) throw;
                }
                return output;
            } finally {
                if (stock && Directory.Exists(temporary)) Directory.Delete(temporary, true);
                else if (File.Exists(temporary)) File.Delete(temporary);
            }
        }
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool CreateHardLink(string newFile, string existingFile, IntPtr unused);

        public bool CanOpenLegacyMapMenu(Settings settings) {
            if (String.IsNullOrWhiteSpace(settings.MapRuntime)) return false;
            var patch = Path.Combine(Base, "NativeLauncher", "MapPatch");
            return File.Exists(Path.Combine(patch, "menu-patch-data.json")) &&
                File.Exists(Path.Combine(settings.MapRuntime, "game.exe")) &&
                File.Exists(Path.Combine(settings.MapRuntime, "assets", "assets.pak"));
        }

        public string PrepareMaps(Settings settings, List<Mod> maps, List<Mod> placements = null) {
            placements = placements ?? new List<Mod>();
            if (String.IsNullOrWhiteSpace(settings.MapRuntime))
                throw new InvalidOperationException(L.T("Select a separate Groundwork 0.1.4.7 folder in Settings to use the legacy map menu."));
            string source = Path.GetFullPath(settings.MapRuntime);
            if (String.Equals(source.TrimEnd('\\'), Path.GetFullPath(settings.Game).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException(L.T("Choose your separate map-enabled game copy."));
            string exe = Path.Combine(source, "game.exe");
            if (!File.Exists(exe) || !File.Exists(Path.Combine(source, "assets", "assets.pak")))
                throw new IOException(L.T("The map game folder needs game.exe and assets\\assets.pak."));
            var spec = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(
                Path.Combine(Base, "NativeLauncher", "MapPatch", "menu-patch-data.json")));
            string originalHash = Field(spec, "original_sha256", "");
            string patchedHash = Field(spec, "patched_sha256", "");
            string executableHash = Hash(exe);
            if (executableHash != originalHash && executableHash != patchedHash)
                throw new InvalidOperationException(L.T("Maps require the supported Groundwork 0.1.4.7 copy or its Menu Map Selector build."));
            string workspace = Path.Combine(Home, "Map Sessions");
            Directory.CreateDirectory(workspace);
            string stage = Path.Combine(workspace, Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(stage);
            StageMapFiles(source, stage);
            string stagedExe = Path.Combine(stage, "game.exe");
            if (executableHash == patchedHash) File.Copy(exe, stagedExe);
            else PatchMapExecutable(exe, stagedExe, spec);
            IsolateMapProfile(stagedExe);
            string mapFolder = Path.Combine(stage, "assets", "maps");
            Directory.CreateDirectory(mapFolder);
            foreach (var mod in maps)
                File.Copy(mod.File, Path.Combine(mapFolder, mod.Id + ".groundwork-simulator-map"));
            if (placements.Count > 0) {
                string stockMap = Path.Combine(mapFolder, "main-map.groundwork-simulator-map");
                var targets = maps.ToDictionary(x => x.Id, x => x.File);
                targets.Add(MapPlacements.Slug(stockMap), stockMap);
                foreach (var group in placements.GroupBy(x => x.MapTarget)) {
                    string path;
                    if (!targets.TryGetValue(group.Key, out path))
                        throw new InvalidDataException(L.T("Enable the target map ") + group.Key + L.T(" for ") + group.First().Name + ".");
                    MapPlacements.Build(stockMap, path, group.ToList(), mapFolder);
                }
            }
            return stagedExe;
        }
        const string Steam0148 = "c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c";
        const string Steam01410 = "42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f";
        static string SteamBuildId(string selected) {
            try {
                var common = Directory.GetParent(selected);
                if (common == null || common.Parent == null ||
                    !String.Equals(common.Name, "common", StringComparison.OrdinalIgnoreCase)) return "unavailable";
                string manifest = Path.Combine(common.Parent.FullName, "appmanifest_5306540.acf");
                if (!File.Exists(manifest)) return "unavailable";
                var match = Regex.Match(File.ReadAllText(manifest), @"""buildid""\s*""(?<id>[0-9]+)""");
                return match.Success ? match.Groups["id"].Value : "unavailable";
            } catch (IOException) { return "unavailable"; }
            catch (UnauthorizedAccessException) { return "unavailable"; }
        }
        public string CompatibleGame(Settings settings, bool allowSteam01410 = false) {
            if (settings == null || String.IsNullOrWhiteSpace(settings.Game))
                throw new InvalidOperationException("Choose the Groundwork Steam folder containing game.exe.");
            string selected = Path.GetFullPath(settings.Game);
            string executable = Path.Combine(selected, "game.exe");
            string problem;
            if (!Directory.Exists(selected)) {
                problem = "The selected Groundwork game folder does not exist:\r\n" + selected;
            } else if (!File.Exists(executable)) {
                problem = "The selected Groundwork folder has no game.exe:\r\n" + executable;
            } else {
                string fingerprint = Hash(executable);
                if (fingerprint == Steam0148 || (allowSteam01410 && fingerprint == Steam01410)) return selected;
                string version = "unknown";
                try {
                    var metadata = FileVersionInfo.GetVersionInfo(executable);
                    version = String.IsNullOrWhiteSpace(metadata.ProductVersion)
                        ? metadata.FileVersion : metadata.ProductVersion;
                    if (String.IsNullOrWhiteSpace(version)) version = "unknown";
                } catch (Exception) { /* A broken version resource must not hide the file hash. */ }
                problem = "The selected Groundwork game.exe is not a verified build.\r\n"
                    + "Path: " + executable + "\r\n"
                    + "File version: " + version + "\r\n"
                    + "Steam build ID: " + SteamBuildId(selected) + "\r\n"
                    + "SHA-256: " + fingerprint;
            }
            string compatibility = Path.Combine(Home, "groundwork-0148.path");
            if (File.Exists(compatibility)) {
                string checkedCopy = Path.GetFullPath(File.ReadAllText(compatibility).Trim());
                string candidate = Path.Combine(checkedCopy, "game.exe");
                if (File.Exists(candidate) && Hash(candidate) == Steam0148) return checkedCopy;
            }
            string supported = allowSteam01410
                ? L.T("This mod session requires the verified Groundwork 0.1.4.8 or 0.1.4.10 build.")
                : L.T("This mod session requires the verified Groundwork 0.1.4.8 build.");
            throw new InvalidOperationException(supported + "\r\n\r\n" + problem + "\r\n\r\nSupported Steam builds:\r\n"
                + "0.1.4.8 SHA-256 " + Steam0148
                + (allowSteam01410 ? "\r\n0.1.4.10 SHA-256 " + Steam01410 : "")
                + "\r\n\r\nIn Steam, select the public branch, update Groundwork and verify its installed files."
                + " If the SHA-256 still differs, send these details to support.");
        }
        public string PrepareCurrentMap(Settings settings, Mod map, List<Mod> placements, List<Mod> vehicles = null,
                Mod dial = null, bool preserveStockIdentity = false) {
            vehicles = vehicles ?? new List<Mod>();
            string source = CompatibleGame(settings, allowSteam01410: true);
            string exe = Path.Combine(source, "game.exe");
            string stock = Path.Combine(source, "assets", "maps", "main-map.groundwork-simulator-map");
            if (!File.Exists(exe) || !File.Exists(stock))
                throw new IOException(L.T("The Steam game folder needs game.exe and its stock map."));
            string fingerprint = Hash(exe);
            bool steam01410 = fingerprint == Steam01410;
            if (fingerprint != Steam0148 && !steam01410)
                throw new InvalidOperationException(L.T("The selected map session needs a supported Steam executable."));
            string gameVersion = steam01410 ? "0.1.4.10" : "0.1.4.8";
            string selected = map == null ? stock : map.File;
            string slug = MapPlacements.Slug(selected);
            var overlays = placements.Where(item => item.MapTarget == slug)
                .OrderBy(item => item.Category, StringComparer.Ordinal).ThenBy(item => item.Id, StringComparer.Ordinal).ToList();
            if (map == null && overlays.Count == 0)
                throw new InvalidOperationException(L.T("Enable a placement package for the stock map."));
            string profile = MapSaveProfile(stock, selected, overlays, vehicles, steam01410);
            string vehicleRuntime = vehicles.Count == 0 ? null : PrepareVehicles(settings, vehicles, profile, dial);
            string workspace = Path.Combine(Home, "Map Sessions", gameVersion);
            Directory.CreateDirectory(workspace);
            string runtimeId = vehicleRuntime == null ? null : Path.GetFileName(Path.GetDirectoryName(vehicleRuntime));
            bool preserveIdentity = preserveStockIdentity && steam01410 && map == null;
            string folder = runtimeId == null ? profile : profile + "-" + runtimeId;
            string final = Path.Combine(workspace, preserveIdentity ? folder + "-main-map" : folder);
            string output = Path.Combine(final, "game.exe");
            if (File.Exists(output) && File.Exists(Path.Combine(final, "assets", "maps", Path.GetFileName(stock))))
                return output;
            string stage = Path.Combine(workspace, Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(stage);
            try {
                string stagedExe = Path.Combine(stage, "game.exe");
                if (vehicleRuntime != null) {
                    StageMapFiles(Path.GetDirectoryName(vehicleRuntime), stage);
                    if (!CreateHardLink(stagedExe, vehicleRuntime, IntPtr.Zero)) File.Copy(vehicleRuntime, stagedExe);
                } else {
                    StageMapFiles(source, stage);
                    if (steam01410) {
                        CallBuilder("--project", Project, "--isolate-map", exe, stagedExe, "--profile", profile);
                    } else {
                        File.Copy(exe, stagedExe);
                        if (Hash(stagedExe) != Steam0148)
                            throw new InvalidDataException(L.T("Steam updated game.exe during staging. Try again when the update finishes."));
                        IsolateCurrentMapProfile(stagedExe, profile);
                    }
                }
                string mapFolder = Path.Combine(stage, "assets", "maps");
                string launchMap = Path.Combine(mapFolder, Path.GetFileName(stock));
                if (overlays.Count > 0) {
                    string variantFolder = Path.Combine(stage, "Placement Build");
                    Directory.CreateDirectory(variantFolder);
                    MapPlacements.Build(stock, selected, overlays, variantFolder, preserveIdentity);
                    string generated = Directory.GetFiles(variantFolder, "*.groundwork-simulator-map").Single();
                    if (File.Exists(launchMap)) File.Replace(generated, launchMap, null);
                    else File.Move(generated, launchMap);
                    Directory.Delete(variantFolder);
                } else File.Copy(selected, launchMap, true);
                if (steam01410 && vehicleRuntime != null)
                    CallBuilder("--project", Project, "--game", source, "--prepare-worksite-resources", stage);
                try { Directory.Move(stage, final); }
                catch (IOException) {
                    if (!File.Exists(output) || !File.Exists(Path.Combine(final, "assets", "maps", Path.GetFileName(stock)))) throw;
                }
                return output;
            } finally {
                if (Directory.Exists(stage)) Directory.Delete(stage, true);
            }
        }

        const string PreviousHighFell = "af3633fbb3c853d57da3830eb521cc00d1dbdb47bb320a65bee5667cc25fceaf";
        const string UpdatedHighFell = "06fb9bd8baeb524b775e8726b644c3561883b3fc85f4221c7b44cff6d77cc017";
        const string PreviousEc950 = "2ef11a049eeb1e64186a12a80d987a7131e914b7e3ea47061f30ac216a2e2624";
        const string UpdatedEc950 = "2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6";

        static bool SameSaveMap(string existing, string selected) {
            return existing == selected || (existing == PreviousHighFell && selected == UpdatedHighFell);
        }

        internal static bool HasPreviousMapVersion(Mod map) {
            return map != null && map.Id == "high-fell-quarries-v7" && ContentHash(map) == UpdatedHighFell;
        }

        static string MapSaveProfile(string stock, string selected, IEnumerable<Mod> overlays, IEnumerable<Mod> vehicles,
                bool steam01410, bool previousMap = false) {
            var fingerprints = overlays.Concat(vehicles.Where(item => !Scenery(item)).OrderBy(item => item.Id, StringComparer.Ordinal)).Select(item => {
                string content = ContentHash(item);
                if (steam01410 && item.Id == "volvo-ec950el" && content == UpdatedEc950) content = PreviousEc950;
                return item.Category + ":" + item.Id + ":" + content;
            });
            string selectedHash = Hash(selected);
            if (previousMap && selectedHash == UpdatedHighFell) selectedHash = PreviousHighFell;
            string definition = String.Join("|", new[] { steam01410 ? "steam-01410-map-v1" : "steam-0148-map-v1", Hash(stock), selectedHash }.Concat(fingerprints));
            using (var sha = SHA256.Create()) {
                var identity = sha.ComputeHash(Encoding.UTF8.GetBytes(definition));
                return Installation.SaveProfile("gws-map-" + BitConverter.ToString(identity, 0, 6).Replace("-", "").ToLowerInvariant());
            }
        }

        static void IsolateCurrentMapProfile(string executable, string name) {
            const int sectionSizeField = 592, sectionRva = 0x97f9000, sectionFile = 0x97f8200;
            const int virtualSize = 0x30b288a, stockNameRva = 0x9e8c4ae, codeOffset = 0xc00;
            byte[] profile = Encoding.ASCII.GetBytes(name);
            using (var stream = new FileStream(executable, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) {
                CheckBytes(stream, sectionSizeField, BitConverter.GetBytes(virtualSize));
                CheckBytes(stream, sectionFile + virtualSize, new byte[profile.Length]);
                foreach (int rva in new[] { 0x4daa2b5, 0x4daa2cc }) {
                    CheckBytes(stream, rva - codeOffset, Hex("488d15").Concat(
                        BitConverter.GetBytes(stockNameRva - rva - 7)).ToArray());
                }
                CheckBytes(stream, 0x93f5c21, Hex("ff25f1364000"));
                foreach (int rva in new[] { 0x4daa2b5, 0x4daa2cc })
                    WriteBytes(stream, rva - codeOffset + 3, BitConverter.GetBytes(sectionRva + virtualSize - rva - 7));
                WriteBytes(stream, 0x93f5c21, Hex("31c0c3909090"));
                WriteBytes(stream, sectionFile + virtualSize, profile);
                WriteBytes(stream, sectionSizeField, BitConverter.GetBytes(virtualSize + profile.Length));
            }
        }

        static void StageMapFiles(string source, string stage) {
            CopyFolder(Path.Combine(source, "assets"), Path.Combine(stage, "assets"), true);
            string shaders = Path.Combine(source, "shaders");
            if (Directory.Exists(shaders)) CopyFolder(shaders, Path.Combine(stage, "shaders"), false);
            foreach (string path in Directory.GetFiles(source)) {
                string extension = Path.GetExtension(path).ToLowerInvariant();
                if (extension == ".dll" || extension == ".ron" || extension == ".json" || extension == ".ini" ||
                    Path.GetFileName(path) == "steam_appid.txt" || Path.GetFileName(path) == "save-profile.txt" ||
                    Path.GetFileName(path) == "ec530_scenery.bin" ||
                    Path.GetFileName(path) == "hooklift-hook-positions.bin" ||
                    Path.GetFileName(path) == "hooklift-hydraulic.wav")
                    File.Copy(path, Path.Combine(stage, Path.GetFileName(path)));
            }
        }

        public string PrepareQuarryPlacementCopy(string runtime, string checkpoint, out int slot) {
            runtime = Path.GetFullPath(runtime);
            checkpoint = Path.GetFullPath(checkpoint);
            var name = Regex.Match(Path.GetFileName(checkpoint), @"\Aslot-(0[1-9]|10)\.groundwork-simulator\z");
            if (!name.Success || !File.Exists(checkpoint))
                throw new InvalidDataException(L.T("Choose an existing numbered Groundwork save."));
            slot = Int32.Parse(name.Groups[1].Value);
            string source = Path.GetDirectoryName(runtime);
            string map = Path.Combine(source, "assets", "maps", "main-map.groundwork-simulator-map");
            string profile;
            using (var sha = SHA256.Create()) {
                var key = sha.ComputeHash(Encoding.UTF8.GetBytes("quarry-office-copy|" + checkpoint.ToUpperInvariant()));
                profile = "gws-map-" + BitConverter.ToString(key, 0, 6).Replace("-", "").ToLowerInvariant();
            }
            string profileRoot = Path.Combine(saves, profile, profile, "data", "saves", "slots");
            string targetSave = Path.Combine(profileRoot, Path.GetFileName(checkpoint));
            string placements = Path.ChangeExtension(targetSave, ".quick-placements.json");
            if (!File.Exists(placements)) placements = Path.ChangeExtension(checkpoint, ".placements.json");
            if (!File.Exists(placements))
                throw new FileNotFoundException(L.T("Add the quarry office JSON beside this save."), placements);
            string placementChecksum = Hash(placements);
            string identity = Hash(runtime).Substring(0, 16) + "-" + placementChecksum.Substring(0, 16);
            string library = Path.Combine(Home, "Placement Sessions", profile);
            string output = Path.Combine(library, identity);
            string executable = Path.Combine(output, "game.exe");
            string mapChecksum = Hash(map);
            if (!File.Exists(executable)) {
                Directory.CreateDirectory(library);
                string stage = Path.Combine(library, Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(stage);
                try {
                    StageMapFiles(source, stage);
                    string stagedMap = Path.Combine(stage, "assets", "maps", Path.GetFileName(map));
                    if (Hash(stagedMap) != mapChecksum)
                        throw new InvalidDataException(L.T("The original worksite changed during staging."));
                    CallBuilder("--project", Project, "--quarry-placement-runtime", runtime,
                        Path.Combine(stage, "game.exe"), stagedMap, placements, "--profile", profile);
                    if (Hash(placements) != placementChecksum)
                        throw new InvalidDataException(L.T("Placements changed during staging. Launch the copy again."));
                    File.WriteAllText(Path.Combine(stage, "save-profile.txt"), profile, new UTF8Encoding(false));
                    Directory.Move(stage, output);
                } finally {
                    if (Directory.Exists(stage)) Directory.Delete(stage, true);
                }
            }
            if (Hash(Path.Combine(output, "assets", "maps", Path.GetFileName(map))) != mapChecksum)
                throw new InvalidDataException(L.T("The quarry placement session has a different map on disk."));
            if (!File.Exists(targetSave)) {
                Directory.CreateDirectory(profileRoot);
                string payloadPattern = Path.GetFileName(checkpoint) + ".tipper-cargo-*.dat";
                foreach (string file in Directory.GetFiles(Path.GetDirectoryName(checkpoint), payloadPattern)) {
                    string target = Path.Combine(profileRoot, Path.GetFileName(file));
                    if (!File.Exists(target)) File.Copy(file, target);
                }
                string pending = targetSave + "." + Guid.NewGuid().ToString("N") + ".tmp";
                try {
                    File.Copy(checkpoint, pending);
                    File.Move(pending, targetSave);
                } finally {
                    if (File.Exists(pending)) File.Delete(pending);
                }
            }
            return executable;
        }

        static void IsolateMapProfile(string executable) {
            // The upstream 0.1.4.7 image has already passed the selector hash check.
            // Only the staged copy receives a separate save path and disables cloud writes.
            int sectionSizeField = 592;
            int rdataRva = 0x97e2000, rdataRaw = 0x97e0800, originalSize = 0x30abeda;
            byte[] profile = Encoding.ASCII.GetBytes("groundwork-map-mods0");
            using (var stream = new FileStream(executable, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) {
                CheckBytes(stream, sectionSizeField, BitConverter.GetBytes(originalSize));
                CheckBytes(stream, rdataRaw + originalSize, new byte[profile.Length]);
                foreach (int call in new[] { 0x4da8f15, 0x4da8f2c }) {
                    int callRva = call + 0xc00;
                    int originalRelative = 0x9e75246 - callRva - 7;
                    CheckBytes(stream, call, new byte[] {0x48, 0x8d, 0x15}.Concat(BitConverter.GetBytes(originalRelative)).ToArray());
                    WriteBytes(stream, call + 3, BitConverter.GetBytes(rdataRva + originalSize - callRva - 7));
                }
                CheckBytes(stream, 0x93de2e1, Hex("ff2531404000"));
                WriteBytes(stream, 0x93de2e1, Hex("31c0c3909090"));
                WriteBytes(stream, rdataRaw + originalSize, profile);
                WriteBytes(stream, sectionSizeField, BitConverter.GetBytes(originalSize + profile.Length));
            }
        }
        static void CheckBytes(Stream stream, long offset, byte[] expected) {
            stream.Position = offset;
            foreach (byte value in expected)
                if (stream.ReadByte() != value) throw new InvalidDataException(L.T("Unexpected bytes in the map save-profile adapter."));
        }
        static void WriteBytes(Stream stream, long offset, byte[] value) {
            stream.Position = offset;
            stream.Write(value, 0, value.Length);
        }
        static byte[] Hex(string value) {
            if (value.Length % 2 != 0) throw new InvalidDataException(L.T("Invalid map patch data."));
            var bytes = new byte[value.Length / 2];
            for (int i = 0; i < bytes.Length; i++) bytes[i] = Convert.ToByte(value.Substring(i * 2, 2), 16);
            return bytes;
        }
        void PatchMapExecutable(string source, string target, Dictionary<string, object> spec) {
            string dataFolder = Path.Combine(Base, "NativeLauncher", "MapPatch");
            string payloadPath = Path.Combine(dataFolder, "menu-payload.bin");
            if (Hash(payloadPath) != Field(spec, "payload_sha256", ""))
                throw new InvalidDataException(L.T("The bundled map selector payload failed verification."));
            byte[] original = File.ReadAllBytes(source), payload = File.ReadAllBytes(payloadPath);
            int split = (int)spec["payload_offset"], finalSize = (int)spec["patched_file_size"];
            if (original.Length != (int)spec["file_size"] || finalSize != original.Length + payload.Length ||
                split <= 0 || split > original.Length)
                throw new InvalidDataException(L.T("The map selector build does not match the game copy."));
            byte[] output = new byte[finalSize];
            Buffer.BlockCopy(original, 0, output, 0, split);
            foreach (var item in (System.Collections.IEnumerable)spec["patches"]) {
                var row = (Dictionary<string, object>)item;
                int offset = (int)row["offset"];
                byte[] before = Hex(Field(row, "original", "")), after = Hex(Field(row, "patched", ""));
                if (before.Length != after.Length || offset < 0 || offset > split - before.Length ||
                    !before.SequenceEqual(output.Skip(offset).Take(before.Length)))
                    throw new InvalidDataException(L.T("The map selector patch did not match the expected game bytes."));
                Buffer.BlockCopy(after, 0, output, offset, after.Length);
            }
            Buffer.BlockCopy(payload, 0, output, split, payload.Length);
            Buffer.BlockCopy(original, split, output, split + payload.Length, original.Length - split);
            using (var sha = SHA256.Create()) {
                string result = BitConverter.ToString(sha.ComputeHash(output)).Replace("-", "").ToLowerInvariant();
                if (result != Field(spec, "patched_sha256", ""))
                    throw new InvalidDataException(L.T("The staged map selector failed verification."));
            }
            File.WriteAllBytes(target, output);
        }
        static void CopyFolder(string source, string destination, bool omitMaps) {
            Directory.CreateDirectory(destination);
            foreach (string file in Directory.GetFiles(source)) {
                if ((File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0) continue;
                string target = Path.Combine(destination, Path.GetFileName(file));
                if (Path.GetFileName(file) != "assets.pak" || !CreateHardLink(target, file, IntPtr.Zero))
                    File.Copy(file, target);
            }
            foreach (string folder in Directory.GetDirectories(source)) {
                if ((File.GetAttributes(folder) & FileAttributes.ReparsePoint) != 0) continue;
                if (omitMaps && String.Equals(Path.GetFileName(folder), "maps", StringComparison.OrdinalIgnoreCase)) {
                    string target = Path.Combine(destination, "maps");
                    Directory.CreateDirectory(target);
                    foreach (string map in Directory.GetFiles(folder))
                        if (Path.GetFileName(map).StartsWith("main-map.", StringComparison.OrdinalIgnoreCase) ||
                            Path.GetFileName(map).StartsWith("main-map-v2.", StringComparison.OrdinalIgnoreCase))
                            File.Copy(map, Path.Combine(target, Path.GetFileName(map)));
                } else CopyFolder(folder, Path.Combine(destination, Path.GetFileName(folder)), false);
            }
        }
    }


    internal sealed partial class Launcher : Form {
        static readonly Color Ink = Color.FromArgb(238, 240, 243), Fade = Color.FromArgb(174, 184, 196),
            BaseColor = Color.FromArgb(20, 23, 28), Sidebar = Color.FromArgb(28, 32, 38),
            PanelColor = Color.FromArgb(36, 40, 46), Line = Color.FromArgb(51, 56, 63),
            Selection = Color.FromArgb(54, 51, 46),
            Gold = Color.FromArgb(255, 191, 80), Green = Color.FromArgb(140, 222, 177);
        readonly Store store;
        Settings settings;
        string category = "All mods";
        readonly Dictionary<string, Button> navigation = new Dictionary<string, Button>();
        DataGridView grid;
        Button launch, import, authorMod, toggle, tool, configure, openMods, refreshMods, issuesButton, session, githubMods, uninstall;
        Label title, subtitle, detailTitle, detailKind, detailBody, detailStatus, footer;
        List<string> issues = new List<string>();
        CoverImage preview;
        bool busy, refreshing;
        Mod Selected {
            get { return grid.CurrentRow == null ? null : grid.CurrentRow.Tag as Mod; }
        }
        public Launcher(Store source = null, string message = null) {
            store = source ?? new Store();
            if (source != null) L.Load(store.Home);
            string startupMessage = message ?? "";
            try { settings = store.Load(); } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                settings = new Settings(); startupMessage = L.T("Could not read saved settings. ") + error.Message;
            }
            SuspendLayout();
            Text = Installation.AppName;
            if (source == null) Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(1040, 690);
            Size = new Size(1280, 815);
            WindowState = FormWindowState.Maximized;
            BackColor = BaseColor; ForeColor = Ink;
            Font = new Font("Segoe UI", 11f);
            AutoScaleMode = AutoScaleMode.Dpi;
            Build();
            EnablePackageDrop(this);
            gameDetected = File.Exists(Path.Combine(settings.Game ?? "", "game.exe"));
            ShowCategory("All mods");
            footer.Text = startupMessage == "" ? L.T("Mod library ready.") : startupMessage;
            ResumeLayout(true);
            if (source == null) Shown += async delegate {
                WindowState = FormWindowState.Maximized;
                if (message == null) await RefreshLibrary(true);
                if (!IsDisposed) await CheckForGitHubUpdates(false);
            };
            Activated += delegate { if (worksites != null && !busy) PreloadSaves(true); };
        }
        static Label TextLabel(string text, float size, Color color, FontStyle weight = FontStyle.Regular) {
            return new Label { Text = text, ForeColor = color,
                Font = new Font("Segoe UI", size, weight), AutoSize = true,
                Margin = new Padding(0), BackColor = Color.Transparent };
        }
        static Button Action(string text, bool primary = false) {
            var b = new SoftButton { Text = text, AutoSize = true, Height = 39, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                Padding = new Padding(13, 0, 13, 0), FlatStyle = FlatStyle.Flat,
                BackColor = primary ? Gold : Line, ForeColor = primary ? BaseColor : Ink,
                Font = new Font("Segoe UI Semibold", 10f), Margin = new Padding(0, 0, 8, 0) };
            b.MinimumSize = new Size(0, 31);
            b.FlatAppearance.BorderSize = 0;
            b.Cursor = Cursors.Hand;
            b.UseMnemonic = false;
            b.AutoEllipsis = true;
            b.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(255, 213, 135) : Hover;
            return b;
        }
        void ShowVehicleSession() {
            var selected = SessionVehicles();
            var dial = DialFor(worksites[selectedWorksiteIndex]);
            if (dial != null) selected.Add(dial);
            bool stock = selected.Count == 0;
            using (var dialog = new Form { Text = L.T("Selected session"), StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(535, 368), Padding = new Padding(18),
                MinimumSize = new Size(430, 320), MinimizeBox = false, MaximizeBox = false }) {
                var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4 };
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.Controls.Add(TextLabel(stock ? L.T("Stock game") : L.T("Session packages"),
                    17, Ink, FontStyle.Bold), 0, 0);
                var status = TextLabel(stock ? L.T("Stock vehicles and saves are available.") :
                    selected.Count + (selected.Count == 1 ? L.T(" selected package") : L.T(" selected packages")), 10, Fade);
                status.Margin = new Padding(0, 6, 0, 12);
                layout.Controls.Add(status, 0, 1);
                var list = new ListView { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true,
                    HeaderStyle = ColumnHeaderStyle.Nonclickable, BackColor = PanelColor, ForeColor = Ink,
                    BorderStyle = BorderStyle.None, AccessibleName = L.T("Selected session packages") };
                list.Columns.Add(L.T("Package"), 290);
                list.Columns.Add(L.T("Role"), 145);
                foreach (var mod in selected.OrderBy(mod => mod.Category == "Vehicles" ? 0 : 1)
                        .ThenBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase))
                    list.Items.Add(new ListViewItem(new[] {mod.Name,
                        mod.RuntimeRole == Store.ControlDialRole ? L.T("Interface") :
                        mod.RuntimeRole == "aggregate-tipper-pto" ? L.T("Required tool") :
                        !String.IsNullOrEmpty(mod.StockTarget) ? L.T("Replaces ") + mod.StockTarget : L.T("Vehicle")}));
                var warning = TextLabel(L.T("No mods selected for this launch."), 10, Fade);
                warning.Anchor = AnchorStyles.None;
                if (stock) layout.Controls.Add(warning, 0, 2);
                else layout.Controls.Add(FramedList(list), 0, 2);
                if (selected.Any(RequiresPto) && !selected.Contains(Pto())) {
                    status.Text = L.T("Groundwork PTO must be enabled.");
                    status.ForeColor = Gold;
                }
                var close = Action(L.T("Close"));
                close.Anchor = AnchorStyles.Right;
                close.Margin = new Padding(0, 12, 0, 0);
                close.DialogResult = DialogResult.Cancel;
                layout.Controls.Add(close, 0, 3);
                dialog.Controls.Add(layout); dialog.CancelButton = close; dialog.AcceptButton = close;
                dialog.ShowDialog(this);
            }
        }
        static bool InGame(Mod mod) { return mod.Category == "Vehicles" || WorldMod(mod) ||
            mod.RuntimeRole == "aggregate-tipper-pto" || mod.RuntimeRole == Store.ControlDialRole || Store.Scenery(mod); }
        static bool WorldMod(Mod mod) { return mod.Category == "Maps" || !String.IsNullOrEmpty(mod.MapTarget); }
        static bool RunnableTool(Mod mod) {
            if (mod.Category != "Scripts / Tools") return false;
            switch (Path.GetExtension(mod.File).ToLowerInvariant()) {
                case ".exe": case ".cmd": case ".bat": case ".ps1": return true;
                default: return false;
            }
        }
        enum WorksiteKind { Stock, Custom, Legacy }

        sealed class Worksite {
            public readonly WorksiteKind Kind;
            public readonly string Name, Slug;
            public readonly Mod Map;

            public Worksite(WorksiteKind kind, string name, string slug = null, Mod map = null) {
                Kind = kind;
                Name = name;
                Slug = slug;
                Map = map;
            }

            public bool SameAs(Worksite other) {
                return other != null && Kind == other.Kind && (Kind != WorksiteKind.Custom || Slug == other.Slug);
            }
        }

        List<Mod> EnabledMaps() {
            return settings.Mods.Where(mod => mod.Enabled && mod.Category == "Maps" && !Store.RailMap(mod))
                .OrderBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
        }

        List<Mod> EnabledPlacements() {
            return settings.Mods.Where(mod => mod.Enabled && !String.IsNullOrEmpty(mod.MapTarget)).ToList();
        }

        Worksite UpdateWorksites() {
            var previous = worksites == null ? null : worksites[selectedWorksiteIndex];
            worksites = new List<Worksite> { DefaultWorksite() };
            worksites.AddRange(settings.Mods.Where(mod => mod.Category == "Maps" && (!Store.RailMap(mod) || mod.Enabled))
                .OrderBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase)
                .Select(map => new Worksite(WorksiteKind.Custom, map.Name, map.Id, map)));
            if (!Installation.CranePreview && store.CanOpenLegacyMapMenu(settings))
                worksites.Add(new Worksite(WorksiteKind.Legacy, L.T("Legacy map menu (0.1.4.7)")));
            int index = Math.Max(0, worksites.FindIndex(site => site.SameAs(previous)));
            selectedWorksiteIndex = index;
            return worksites[index];
        }

        string defaultMapStamp;
        Worksite defaultWorksite;

        Worksite DefaultWorksite() {
            var fallback = new Worksite(WorksiteKind.Stock, L.T("Default map"));
            try {
                var file = new FileInfo(Path.Combine(settings.Game, "assets", "maps", "main-map.groundwork-simulator-map"));
                if (!file.Exists) return fallback;
                string stamp = file.FullName + "|" + file.Length + "|" + file.LastWriteTimeUtc.Ticks;
                if (stamp == defaultMapStamp && defaultWorksite != null) return defaultWorksite;
                string name;
                string slug = MapPlacements.ReadIdentity(file.FullName, out name);
                defaultWorksite = new Worksite(WorksiteKind.Stock, String.IsNullOrWhiteSpace(name) ? fallback.Name : name, slug);
                defaultMapStamp = stamp;
                return defaultWorksite;
            } catch (IOException) { return fallback; }
            catch (InvalidDataException) { return fallback; }
            catch (UnauthorizedAccessException) { return fallback; }
            catch (ArgumentException) { return fallback; }
        }

        List<Mod> VehiclesFor(Worksite worksite) {
            return worksite.Kind == WorksiteKind.Legacy || Store.RailMap(worksite.Map) ? new List<Mod>() : SessionVehicles();
        }

        IEnumerable<Mod> AvailableDialMods() {
            return settings.Mods.Where(mod => mod.RuntimeRole == Store.ControlDialRole);
        }

        Mod DialFor(Worksite worksite) {
            return worksite.Kind == WorksiteKind.Legacy || Store.RailMap(worksite.Map) ? null :
                AvailableDialMods().FirstOrDefault(IsSessionSelected);
        }

        IEnumerable<Mod> AvailablePlacements(Worksite worksite) {
            if (Store.RailMap(worksite.Map) || String.IsNullOrEmpty(worksite.Slug)) return Enumerable.Empty<Mod>();
            return settings.Mods.Where(mod => mod.MapTarget == worksite.Slug)
                .OrderBy(mod => mod.Category, StringComparer.Ordinal).ThenBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase);
        }

        static bool SoloExcavator(string id) { return id == "fellward-f30x" || id == "fellward-f46x"; }

        bool IsSessionSelected(Mod mod) {
            // Keep prior choices intact while the dedicated excavator is active.
            if (mod.Category == "Vehicles") {
                var solo = settings.Mods.FirstOrDefault(item => SoloExcavator(item.Id) && Requested(item));
                if (solo != null) return solo.Id == mod.Id;
            }
            return Requested(mod);
        }

        bool Requested(Mod mod) {
            bool selected;
            return sessionSelections.TryGetValue(Store.Key(mod), out selected) ? selected : mod.Enabled;
        }

        List<Mod> MapPackagesFor(Worksite worksite) {
            if (worksite.Kind == WorksiteKind.Legacy)
                return EnabledMaps().Concat(EnabledPlacements()).ToList();
            var mods = new List<Mod>();
            if (worksite.Map != null) mods.Add(worksite.Map);
            mods.AddRange(AvailablePlacements(worksite).Where(IsSessionSelected));
            return mods;
        }

        string[] SessionPackageNames(Worksite worksite, List<Mod> vehicles) {
            var names = MapPackagesFor(worksite).Concat(vehicles.OrderBy(mod => mod.Category == "Vehicles" ? 0 : 1)
                .ThenBy(mod => mod.Name)).Select(DescribeMod).ToList();
            var dial = DialFor(worksite);
            if (dial != null) names.Add(DescribeMod(dial));
            if (names.Count == 0) names.Add(L.T("No mods selected"));
            if (vehicles.Any(RequiresPto) && !vehicles.Contains(Pto())) names.Add(L.T("Groundwork PTO required"));
            return names.ToArray();
        }

        static string Capability(string category) {
            switch (category) {
                case "Maps": return L.T("Launch an enabled map in Steam 0.1.4.8 or open the legacy 0.1.4.7 map menu.");
                case "Vehicles": return L.T("Enabled packages appear in the Machine Dealer on supported Steam builds.");
                case "Scripts / Tools": return L.T("Run standalone tools and scripts on demand. Keep supporting assets in your collection.");
                case "Items": return L.T("Enable packages that place stock items on a target map.");
                case "Production Facilities": return L.T("Enable packages that place native trommels and conveyors on a target map.");
                case "Prefabs": return L.T("Enable packages that place stock prefab assets on a target map.");
                default: return L.T("Manage the packages installed in your Mods folder.");
            }
        }
        void ShowCategory(string value) {
            category = value;
            foreach (var item in navigation) {
                item.Value.BackColor = BaseColor;
                ((SoftButton)item.Value).ActiveTab = item.Key == category;
                item.Value.Invalidate();
                item.Value.ForeColor = item.Key == category ? Ink : Fade;
            }
            title.Text = L.T("Mod library");
            subtitle.Text = Capability(value);
            RefreshRows();
        }
        void RefreshRows() {
            if (savesWorkspace != null) ShowWorkspace(false);
            var last = Selected;
            string query = search.Text.Trim();
            int filter = libraryFilter.SelectedIndex;
            refreshing = true;
            grid.Rows.Clear();
            foreach (var mod in settings.Mods.Where(m => category == "All mods" || m.Category == category)
                    .Where(m => query.Length == 0 || m.Name.IndexOf(query, StringComparison.CurrentCultureIgnoreCase) >= 0 ||
                        L.T(m.Category).IndexOf(query, StringComparison.CurrentCultureIgnoreCase) >= 0)
                    .Where(m => filter == 0 || (filter == 1 && InGame(m) && m.Enabled) ||
                        (filter == 2 && InGame(m) && !m.Enabled) || (filter == 3 && !InGame(m)))
                    .OrderBy(m => m.Name, StringComparer.CurrentCultureIgnoreCase)) {
                int index = grid.Rows.Add(InGame(mod) ? (mod.Enabled ? CheckState.Checked : CheckState.Unchecked) :
                    CheckState.Indeterminate, mod.Name, L.T(mod.Category), InGame(mod) ? (mod.Enabled ? L.T("Enabled") : L.T("Disabled")) :
                    RunnableTool(mod) ? L.T("On demand") : L.T("Stored"));
                var row = grid.Rows[index];
                row.Tag = mod;
                row.Cells["name"].ToolTipText = mod.Name;
                row.Cells["category"].ToolTipText = L.T(mod.Category);
                row.Cells["status"].Style.ForeColor = mod.Enabled ? Green : Fade;
                if (last != null && last.Id == mod.Id && last.Category == mod.Category) grid.CurrentCell = row.Cells["name"];
            }
            if (grid.CurrentCell == null && grid.Rows.Count > 0) grid.CurrentCell = grid.Rows[0].Cells["name"];
            refreshing = false;
            resultCount.Text = grid.Rows.Count + (grid.Rows.Count == 1 ? L.T(" package") : L.T(" packages"));
            emptyLibrary.Text = query.Length > 0 || filter != 0 ? L.T("No packages match these filters.") :
                L.T("No packages in this category. Use GitHub mods or install from a file.");
            grid.Visible = grid.Rows.Count > 0;
            emptyLibrary.Visible = grid.Rows.Count == 0;
            ShowDetail();
        }
        void ShowDetail() {
            var mod = Selected;
            detailTitle.Text = mod == null ? L.T("No package selected") : mod.Name;
            detailKind.Text = mod == null ? L.T("Package details") : L.T(mod.Category);
            detailStatus.Text = mod == null ? "" : InGame(mod) ? (mod.Enabled ? L.T("Enabled for launch") : L.T("Disabled"))
                : mod.Category == "Scripts / Tools" ? L.T("On-demand tools and files") : L.T("Library only");
            detailBody.Text = mod == null ? "" :
                !String.IsNullOrEmpty(mod.StockTarget) ? L.T("Replaces ") + mod.StockTarget +
                    L.T(" for this session. Uses the existing dealer entry and controls.") :
                mod.Id == "volvo-ewr130e" ? L.T("Separate Machine Dealer entry for the wheeled excavator. The original EX-25 remains available.") :
                mod.Id == "johndeere50g" ? L.T("Separate Machine Dealer entry with EX-20C controls. The original EX-20C remains available.") :
                SoloExcavator(mod.Id) ? L.T("United Ore (Max) model. Select this excavator to drive it alone. Untick it to restore your fleet. Num * switches the cab display.") :
                mod.Id == "dunfell-q52" ? L.T("Quarry loader with a separate dealer entry. Press Num * in the cab to switch between load data and the rear camera.") :
                mod.Id == "volvo-l120h" ? L.T("Articulated wheel loader with a 9 m³ bucket.") :
                mod.Id == "uk-aggregate-tipper" ? L.T("15.5 m³ tipper trailer with staged PTO tipping.") : Capability(mod.Category);
            if (mod != null && !String.IsNullOrEmpty(mod.MapTarget))
                detailBody.Text += L.T("\r\n\r\nTarget map: ") + mod.MapTarget;
            if (mod != null && mod.RuntimeRole == "aggregate-tipper-pto")
                detailBody.Text = L.T("PTO controls for the Tarwick Hooklift and UK Aggregate Tipper.");
            if (mod != null && Store.Scenery(mod))
                detailBody.Text = mod.RuntimeRole == "rock-replacement"
                    ? L.T("Four 4K scans for boulders, quarry outcrops and loose stones. Keeps native rock physics.")
                    : mod.RuntimeRole == "grass-replacement"
                    ? L.T("3D blades on existing Plant 06 clumps and finer grass across meadows. Uses native wind.")
                    : L.T("Wind-responsive fir trees. Standing deadwood is preserved.");
            if (mod != null && mod.RuntimeRole == Store.ControlDialRole)
                detailBody.Text = L.T("Refreshed dial icons, smoother highlights and steadier stick selection in Groundwork 0.1.4.8.");
            if (mod != null && (mod.Requires ?? new string[0]).Contains("groundwork-pto")) {
                var dependency = Pto();
                detailBody.Text += L.T("\r\nRequires Groundwork PTO: ") +
                    (dependency == null ? L.T("missing") : dependency.Enabled ? L.T("Enabled") : L.T("disabled"));
            }
            UpdateImage(mod);
            if (savesWorkspace != null) savesWorkspace.Enabled = !busy;
            githubMods.Enabled = !busy;
            pendingMods.Enabled = pendingLauncher.Enabled = !busy;
            uninstall.Enabled = !busy && mod != null;
            toggle.Visible = mod != null && InGame(mod);
            toggle.Text = mod != null && mod.Enabled ? L.T("Disable") : L.T("Enable");
            bool runnable = mod != null && RunnableTool(mod);
            tool.Visible = mod != null;
            tool.Text = runnable ? (Path.GetExtension(mod.File).Equals(".exe", StringComparison.OrdinalIgnoreCase) ? L.T("Run tool") : L.T("Run script"))
                : L.T("Show file");
            var worksite = UpdateWorksites();
            var vehicles = VehiclesFor(worksite);
            bool legacy = worksite.Kind == WorksiteKind.Legacy;
            bool mapSession = UsesMapRuntime(worksite);
            bool plainStock = !legacy && !mapSession && vehicles.Count == 0;
            bool hasSoloSlot = !legacy;
            session.Enabled = !busy && (mapSession || legacy || vehicles.Count > 0 || DialFor(worksite) != null);
            onlinePlay.Enabled = coOpTab.Enabled = !busy && !legacy && !Store.RailMap(worksite.Map);
            savesTab.Enabled = recentLink.Enabled = browseTab.Enabled = installTab.Enabled = !busy;
            launch.Enabled = !busy;
            rakeToggle.Enabled = !busy && !legacy && !Store.RailMap(worksite.Map);
            sessionPackages.Enabled = !busy && !Store.RailMap(worksite.Map);
            saveSlot.Visible = !mapSession && !legacy && !plainStock;
            normalPlay.Visible = worksite.Kind == WorksiteKind.Stock && !mapSession && vehicles.Count > 0;
            normalPlay.Enabled = !busy;
            mapSlot.Visible = mapSession;
            stockSlot.Visible = plainStock;
            soloSlotField.Visible = difficultyField.Visible = hasSoloSlot;
            sessionOptions.Visible = !legacy;
            sessionOptions.Enabled = !busy;
            launchTarget.Enabled = saveInfoButton.Enabled = !busy;
            UpdateSelectedSaveDetails();
            UpdateWorksitePreview(worksite);
            ShowSessionPackages(worksite, vehicles);
            PreloadSaves();
            int installed = settings.Mods.Count;
            int active = settings.Mods.Count(m => InGame(m) && m.Enabled);
            int disabled = settings.Mods.Count(m => InGame(m) && !m.Enabled);
            librarySummary.Text = installed + L.T(" installed  ·  ") + active + L.T(" enabled  ·  ") + disabled +
                L.T(" disabled  ·  ") + (installed - active - disabled) + L.T(" tools / stored");
            issuesButton.Visible = issues.Count > 0;
            detailStatus.ForeColor = mod != null && mod.Enabled ? Green : Fade;
            issuesButton.Text = issues.Count + (issues.Count == 1 ? L.T(" folder issue") : L.T(" folder issues"));
            toggle.Enabled = tool.Enabled = import.Enabled = authorMod.Enabled = configure.Enabled = manageSpace.Enabled =
                openMods.Enabled = refreshMods.Enabled = issuesButton.Enabled = languagePicker.Enabled = !busy;
        }
        Mod Pto() {
            return settings.Mods.FirstOrDefault(m => m.Id == "groundwork-pto" && m.RuntimeRole == "aggregate-tipper-pto");
        }
        bool UsesMapRuntime(Worksite worksite) {
            return worksite.Kind == WorksiteKind.Custom ||
                (worksite.Kind == WorksiteKind.Stock && AvailablePlacements(worksite).Any(IsSessionSelected));
        }

        IEnumerable<Mod> AvailableVehicles() {
            return settings.Mods.Where(mod => mod.Category == "Vehicles" || Store.Scenery(mod))
                .OrderBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase);
        }

        List<Mod> SessionVehicles() {
            var vehicles = AvailableVehicles().Where(IsSessionSelected).ToList();
            var pto = Pto();
            if (vehicles.Any(RequiresPto) && pto != null)
                vehicles.Add(pto);
            return vehicles;
        }
        static string DescribeMod(Mod mod) {
            string kind = mod.RuntimeRole == Store.ControlDialRole ? L.T("Interface") :
                mod.RuntimeRole == "aggregate-tipper-pto" ? L.T("Required tool") : L.T(mod.Category);
            return mod.Name + "  ·  " + kind;
        }
        static bool RequiresPto(Mod mod) {
            return (mod.Requires ?? new string[0]).Contains("groundwork-pto");
        }
        void Toggle(Mod mod = null) {
            mod = mod ?? Selected;
            if (busy || mod == null || !InGame(mod)) return;
            bool enable = !mod.Enabled;
            var dependency = Pto();
            if (enable && RequiresPto(mod) && dependency == null) {
                footer.Text = L.T("Install Groundwork PTO before enabling the UK Aggregate Tipper.");
                return;
            }
            if (!enable && mod == dependency && settings.Mods.Any(m => m.Enabled &&
                    (RequiresPto(m) || m.RuntimeRole == "man-hooklift"))) {
                footer.Text = L.T("Disable the Tarwick Hooklift and UK Aggregate Tipper before disabling PTO.");
                return;
            }
            bool previousDependency = dependency != null && dependency.Enabled;
            mod.Enabled = enable;
            if (enable && RequiresPto(mod)) dependency.Enabled = true;
            try { store.Save(settings); } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                mod.Enabled = !enable;
                if (dependency != null && dependency != mod) dependency.Enabled = previousDependency;
                footer.Text = error.Message;
            }
            if (SoloExcavator(mod.Id) || mod.RuntimeRole == Store.ControlDialRole || Store.Scenery(mod)) sessionSelections.Remove(Store.Key(mod));
            RefreshRows();
        }
        async Task RefreshLibrary(bool migrate) {
            if (busy) return;
            ClearThumbnails();
            busy = true; footer.Text = L.T("Checking the Mods folder…"); ShowDetail();
            try {
                issues = await Task.Run(() => store.RefreshLibrary(settings, migrate));
                store.Save(settings);
                var game = Path.Combine(settings.Game ?? "", "game.exe");
                gameDetected = File.Exists(game);
                footer.Text = gameDetected ? L.T("●   Groundwork Simulator detected     |     Steam ") + FileVersionInfo.GetVersionInfo(game).FileVersion + L.T("     |     Launcher Preview ") + GitHubCatalogue.LauncherPreview :
                    L.T("Choose the Steam game folder in Launcher settings.");
                hints.SetToolTip(footer, store.ModsFolder(settings));
            } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                footer.Text = L.T("Could not refresh Mods. ") + error.Message;
            } finally { busy = false; RefreshRows(); }
        }
        readonly HashSet<Control> packageDropTargets = new HashSet<Control>();
        void EnablePackageDrop(Control control) {
            if (!packageDropTargets.Add(control)) return;
            control.Disposed += delegate { packageDropTargets.Remove(control); };
            // Keep native text editing and combo-box behaviour on input controls.
            if (!(control is TextBoxBase) && !(control is ComboBox)) {
                control.AllowDrop = true;
                control.DragEnter += PackageDragEnter;
                control.DragDrop += PackageDragDrop;
            }
            control.ControlAdded += delegate(object sender, ControlEventArgs args) {
                EnablePackageDrop(args.Control);
            };
            foreach (Control child in control.Controls) EnablePackageDrop(child);
        }
        static string[] DroppedFiles(IDataObject data) {
            if (data == null) return null;
            try {
                return data.GetDataPresent(DataFormats.FileDrop)
                    ? data.GetData(DataFormats.FileDrop) as string[] : null;
            } catch (ExternalException) { return null; }
        }
        void PackageDragEnter(object sender, DragEventArgs args) {
            args.Effect = DragDropEffects.None;
            if (busy) return;
            var files = DroppedFiles(args.Data);
            if (files == null || files.Length == 0) return;
            bool supported = files.All(Store.PackageDropFile);
            if (supported && (args.AllowedEffect & DragDropEffects.Copy) != 0)
                args.Effect = DragDropEffects.Copy;
            else if (!supported)
                footer.Text = L.T("Drop Groundwork packages or a ZIP containing them.");
        }
        async void PackageDragDrop(object sender, DragEventArgs args) {
            if (busy) return;
            var files = DroppedFiles(args.Data);
            if (files == null || files.Length == 0 || !files.All(Store.PackageDropFile) ||
                (args.AllowedEffect & DragDropEffects.Copy) == 0) return;
            ShowWorkspace(true);
            await ImportFiles(files, "All mods");
        }
        async Task ImportMods() {
            if (busy) return;
            string[] paths;
            using (var picker = new OpenFileDialog { Title = L.T("Import Groundwork mods"), Multiselect = true, CheckFileExists = true,
                Filter = L.T("Groundwork packages and ZIP bundles|*.gwsvehicle;*.groundwork-simulator-map;*.gwsmod;*.zip|All files|*.*"), FilterIndex = 1 }) {
                if (picker.ShowDialog(this) != DialogResult.OK) return;
                paths = picker.FileNames;
            }
            await ImportFiles(paths, category);
        }
        async Task ImportFiles(string[] paths, string target, bool repair = true) {
            busy = true; footer.Text = L.T("Validating and copying packages…"); ShowDetail();
            var previous = settings.Mods.ToList();
            var pending = settings.PendingImports;
            try {
                var errors = new List<string>();
                var entries = await Task.Run(() => {
                    var good = new List<Mod>();
                    foreach (string path in paths) {
                        if (!Path.GetExtension(path).Equals(".zip", StringComparison.OrdinalIgnoreCase)) {
                            try { good.Add(store.Import(path, target, settings)); }
                            catch (Exception error) { FaultLog.Record("Launcher.cs", error); errors.Add(Path.GetFileName(path) + ": " + error.Message); }
                            continue;
                        }
                        string staging = Path.Combine(store.Home, "Import Staging", Guid.NewGuid().ToString("N"));
                        try {
                            Directory.CreateDirectory(staging);
                            var packages = store.StagePackageBundle(path, staging);
                            foreach (string package in packages) {
                                try { good.Add(store.Import(package, "All mods", settings)); }
                                catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                                    errors.Add(Path.GetFileName(path) + " / " + Path.GetFileName(package) + ": " + error.Message);
                                }
                            }
                        } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                            errors.Add(Path.GetFileName(path) + ": " + error.Message);
                        } finally {
                            try {
                                if (Directory.Exists(staging)) {
                                    foreach (string file in Directory.GetFiles(staging)) File.Delete(file);
                                    Directory.Delete(staging);
                                }
                            } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                                errors.Add(Path.GetFileName(path) + L.T(": Could not remove temporary files. ") + error.Message);
                            }
                        }
                    }

                    return good;
                });
                foreach (var mod in entries) {
                    var old = settings.Mods.FirstOrDefault(m => m.Category == mod.Category && m.Id == mod.Id);
                    if (old != null) { mod.Enabled = old.Enabled; settings.Mods.Remove(old); }
                    settings.Mods.Add(mod);
                }
                if (entries.Count != 0) {
                    issues = await Task.Run(() => store.RefreshLibrary(settings, false));
                    var dependency = Pto();
                    foreach (var trailer in settings.Mods.Where(RequiresPto)) {
                        if (dependency == null) trailer.Enabled = false;
                        else if (trailer.Enabled) dependency.Enabled = true;
                    }
                    store.Save(settings);
                }
                footer.Text = entries.Count + L.T(" imported") + (errors.Count == 0 ? "." : " · " + errors.Count + L.T(" could not be imported."));
                if (repair && errors.Count != 0 && paths.Length == 1 && Store.CanRepairVehicle(paths[0])) {
                    footer.Text = errors[0];
                    await VehicleStudio(paths[0]);
                } else if (errors.Count != 0) ShowMessages(L.T("Import results"), errors);
                if (entries.Count != 0 && target != "All mods" && entries.All(m => m.Category == entries[0].Category))
                    category = entries[0].Category;
            } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                settings.Mods = previous; settings.PendingImports = pending; footer.Text = error.Message;
            }
            finally {
                busy = false; ShowCategory(category);
                if (checkedCatalogue != null) ShowGitHubUpdateCount(checkedCatalogue);
            }
        }
        void ShowMessages(string heading, IEnumerable<string> messages) {
            using (var dialog = new Form { Text = heading, StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, Size = new Size(600, 330), Padding = new Padding(15),
                MinimizeBox = false, MaximizeBox = false }) {
                var textbox = new TextBox { Dock = DockStyle.Fill, Multiline = true, ScrollBars = ScrollBars.Vertical,
                    ReadOnly = true, BackColor = PanelColor, ForeColor = Ink, Text = String.Join("\r\n\r\n", messages) };
                var close = Action(L.T("Close")); close.Dock = DockStyle.Bottom;
                close.Click += delegate { dialog.Close(); };
                dialog.Controls.Add(FramedList(textbox)); dialog.Controls.Add(close); dialog.ShowDialog(this);
            }
        }
        void OpenSelected() {
            var mod = Selected;
            if (busy || mod == null) return;
            try {
                if (!File.Exists(mod.File)) throw new IOException(L.T("The package file is missing. Import it again."));
                string directory = Path.GetDirectoryName(mod.File);
                if (!RunnableTool(mod)) Process.Start("explorer.exe", "/select,\"" + mod.File + "\"");
                else if (Path.GetExtension(mod.File).Equals(".ps1", StringComparison.OrdinalIgnoreCase)) {
                    string pwsh = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "WindowsPowerShell", "v1.0", "powershell.exe");
                    Process.Start(new ProcessStartInfo(pwsh, "-NoProfile -File \"" + mod.File + "\"") {
                        WorkingDirectory = directory, UseShellExecute = false
                    });
                } else Process.Start(new ProcessStartInfo(mod.File) { WorkingDirectory = directory, UseShellExecute = true });
            } catch (Exception error) { FaultLog.Record("Launcher.cs", error); footer.Text = error.Message; }
        }
        async Task LaunchBeckdaleRail(Mod route, int slot, string difficulty) {
            if (busy) return;
            busy = true;
            footer.Text = "Preparing Beckdale Rail and its separate saveâ€¦";
            ShowDetail();
            try {
                if (!route.Enabled || !File.Exists(route.File) || slot < 1 || slot > 10)
                    throw new InvalidOperationException("Enable Beckdale Rail and choose a solo save slot.");
                if (Process.GetProcesses().Any(p => p.MainWindowTitle == "Groundwork Simulator" ||
                    p.ProcessName == "Groundwork Shared Vehicle Mods" ||
                    p.ProcessName == "Beckdale Freight"))
                    throw new InvalidOperationException("Close Groundwork before starting Beckdale Rail.");
                if (Process.GetProcessesByName("steam").Length == 0)
                    throw new InvalidOperationException("Start Steam before opening Beckdale Rail.");
                string game = store.CompatibleGame(settings, allowSteam01410: true);
                string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "GroundworkLauncher", "Beckdale Rail BDR 64018");
                string path = Path.Combine(folder, "Beckdale Freight.exe");
                await Task.Run(delegate {
                    var build = new ProcessStartInfo(store.ExtractRuntimeFile("RailBuilder", "RailBuilder.exe"),
                        "\"" + game.TrimEnd('\\') + "\" \"" + route.File + "\"") {
                        UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true
                    };
                    using (var process = Process.Start(build)) {
                        string error = process.StandardError.ReadToEnd();
                        process.WaitForExit();
                        if (process.ExitCode != 0) {
                            FaultLog.Record("RailBuilder", new Exception(error));
                            var detail = error.Split(new [] {'\r','\n'}, StringSplitOptions.RemoveEmptyEntries)
                                .FirstOrDefault(line => line.StartsWith("ValueError: "));
                            throw new InvalidOperationException(detail == null ?
                                "Could not prepare Beckdale Rail. Check the Steam installation and available disk space." :
                                detail.Substring(12));
                        }
                    }
                    using (var sha = SHA256.Create())
                    using (var input = File.OpenRead(path))
                        if (BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "") != "6F170D1E2B78366C61AC8E1F3281EEA881C9A934A0E0EF6DD75C38F300172FE6")
                            throw new InvalidDataException("The Beckdale Rail game files failed verification.");
                });
                var start = new ProcessStartInfo(path, "--no-menu --slot " + slot + " --difficulty " + difficulty.ToLowerInvariant()) {
                    UseShellExecute = false, WorkingDirectory = folder
                };
                start.EnvironmentVariables["SteamAppId"] = "5306540";
                start.EnvironmentVariables["SteamGameId"] = "5306540";
                Process.Start(start);
                footer.Text = "Beckdale Rail started. Press E to board and F2 for the train controls.";
            } catch (Exception error) {
                FaultLog.Record("Beckdale Rail", error);
                footer.Text = error.Message;
                ShowMessages("Could not start Beckdale Rail", new[] {error.Message});
            } finally { busy = false; ShowDetail(); }
        }


        async Task Launch(bool online = false, string joinCode = null, Action<string> prepared = null, SaveSummary normalSave = null) {
            if (busy) return;
            var worksite = worksites[selectedWorksiteIndex];
            bool legacy = worksite.Kind == WorksiteKind.Legacy;
            if (online && legacy) return;
            if (Store.RailMap(worksite.Map)) {
                if (!online) await LaunchBeckdaleRail(worksite.Map, SelectedSoloSlot(mapSlot), Difficulties[mapDifficulty.SelectedIndex]);
                return;
            }
            var vehicles = VehiclesFor(worksite);
            var dial = DialFor(worksite);
            var maps = MapPackagesFor(worksite);
            var placements = maps.Where(mod => !String.IsNullOrEmpty(mod.MapTarget)).ToList();
            bool mapSession = UsesMapRuntime(worksite);
            var slotSelector = SlotSelector(worksite, vehicles);
            int slot = SelectedSoloSlot(slotSelector);
            string difficulty = Difficulties[mapDifficulty.SelectedIndex];
            string window = legacy ? Store.UseGameDisplaySetting : Store.ParseWindowSize(sessionWindow.Text);
            bool safe = sessionSafe.Checked;
            bool rake = !legacy && rakeToggle.Checked;
            busy = true; footer.Text = L.T("Preparing game files…"); ShowDetail();
            try {
                if (window == null) throw new ArgumentException(L.T(Store.InvalidWindowSize));
                if (Installation.CranePreview && !mapSession && vehicles.Count == 0)
                    throw new InvalidOperationException(L.T("Enable the Cragmere C54 to start a crane preview session."));
                string options = DisplayArguments(window, safe);
                if (vehicles.Any(RequiresPto) && !vehicles.Contains(Pto()))
                    throw new InvalidOperationException(L.T("Enable Groundwork PTO for the UK Aggregate Tipper."));
                var packages = maps.Concat(vehicles).ToList();
                if (dial != null) packages.Add(dial);
                if (packages.Any(mod => !File.Exists(mod.File)))
                    throw new IOException(L.T("A selected package is missing. Refresh the Mods folder before launching."));
                if (Process.GetProcesses().Any(process => process.MainWindowTitle == "Groundwork Simulator"))
                    throw new InvalidOperationException(L.T("Close Groundwork before starting another session."));
                if (normalSave != null) {
                    if (online || worksite.Kind != WorksiteKind.Stock || mapSession || vehicles.Count == 0)
                        throw new InvalidOperationException("Normal saves require MAIN MAP v2 without map changes.");
                    await PlayNormalSave(normalSave,vehicles,dial,rake,options);
                    return;
                }
                bool openManMenu = !mapSession && vehicles.Any(mod => mod.RuntimeRole == "man-hooklift");
                if (!openManMenu && !online && !legacy && (slot < 0 || (slot == 0 && slotSelector != stockSlot)))
                    throw new InvalidOperationException(L.T("Choose a save slot before starting solo play."));
                bool openSoloSlot = !openManMenu && !online && !legacy && slot > 0;
                bool vehicleSlot = openSoloSlot && vehicles.Any(mod => !Store.Scenery(mod));
                var selectedSave = slot > 0 && loadedSlots != null ? loadedSlots[slot - 1] : null;
                bool preserveStockIdentity = worksite.Kind == WorksiteKind.Stock && (online || selectedSave == null ||
                    !selectedSave.Exists || selectedSave.Map == worksite.Name);
                string path = await Task.Run(() => legacy
                    ? store.PrepareMaps(settings, maps.Where(mod => mod.Category == "Maps").ToList(), placements)
                    : mapSession ? store.PrepareCurrentMap(settings, worksite.Map, placements, vehicles, dial, preserveStockIdentity)
                    : vehicles.Count > 0 ? store.PrepareVehicles(settings, vehicles, dial: dial) : Path.Combine(settings.Game, "game.exe"));
                if (dial != null) path = await Task.Run(() =>
                    store.PrepareControlDial(settings, path, dial, !mapSession && vehicles.Count == 0));
                if (rake) path = await Task.Run(() => store.PrepareRake(path, settings.Game));
                if (online && prepared != null) {
                    var code = await Task.Run(() => Store.OnlineSetupCode(path, packages));
                    if (!IsDisposed) { prepared(code); footer.Text = L.T("Online setup ready."); }
                    return;
                }
                if (online && !await ReviewOnlineSetup(path, packages, joinCode)) {
                    footer.Text = L.T("Online launch cancelled.");
                    return;
                }
                if (vehicleSlot && !store.CheckVehicleSave(slot, vehicles, path) && !ConfirmSavedMods(slot, vehicles)) {
                    footer.Text = L.T("Launch cancelled.");
                    return;
                }
                string args = SessionArguments(legacy, openSoloSlot, slot, difficulty.ToLowerInvariant(), options);
                if (!legacy) store.InitialiseSessionSettings(path, mapSession, vehicles.Count > 0,
                    localVehicleProfile: Installation.CranePreview ||
                        (!mapSession && vehicles.Count > 0 && vehicles.All(mod => Store.Scenery(mod))) ||
                        vehicles.Any(vehicle => vehicle.Id == "volvo-ec530el" ||
                        vehicle.Id == "volvo-ec950el" || SoloExcavator(vehicle.Id)));
                if (vehicleSlot) store.RecordVehicleSave(slot, vehicles, path);
                var start = new ProcessStartInfo(path, args) { WorkingDirectory = Path.GetDirectoryName(path), UseShellExecute = false };
                if (rake) start.EnvironmentVariables["GWS_RAKE_INI"] = store.RakeSettings;
                Process.Start(start);
                footer.Text = online ? L.T("Open Multiplayer (Beta) in Groundwork to host or join.") :
                    legacy ? L.T("Game started. Choose your map in New Game.") :
                    openManMenu ? L.T("Tarwick session started. Select your slot in Load Existing Game.") :
                    slot == 0 ? L.T("Opened the Groundwork menu.") :
                    L.T("Started ") + worksite.Name + L.T(" in slot ") + slot.ToString("00") +
                        (window == Store.UseGameDisplaySetting ? "." : L.T(" at ") + window + ".");
            } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                footer.Text = error.Message; ShowMessages(L.T("Could not start Groundwork"), new[] {error.Message});
            } finally { busy = false; ShowDetail(); }
        }

        static string DisplayArguments(string window, bool safe) {
            string size = window == Store.UseGameDisplaySetting ? "" : " --window-size " + window;
            return size + (safe ? " --safe-mode" : "");
        }

        static string SessionArguments(bool legacy, bool openSave, int slot, string difficulty, string options) {
            if (legacy) return "";
            return openSave ? "--no-menu --slot " + slot + " --difficulty " + difficulty + options : options.TrimStart();
        }

        async Task<bool> ReviewOnlineSetup(string executable, List<Mod> mods, string joinCode) {
            var names = mods.OrderBy(Store.Key, StringComparer.Ordinal).ToList();
            var setupCode = await Task.Run(() => Store.OnlineSetupCode(executable, names));
            bool joining = joinCode != null;
            bool rake = Path.GetFileName(executable) == Store.RakeExe;
            bool modded = mods.Count > 0 || rake;
            using (var dialog = new Form { Text = joining ? L.T("Join co-op") : L.T("Host co-op"),
                StartPosition = FormStartPosition.CenterParent, BackColor = Sidebar, ForeColor = Ink,
                ClientSize = new Size(660, 520), Padding = new Padding(22),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var layout = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute,
                    SizeType.Percent, SizeType.Absolute, SizeType.Absolute, SizeType.Absolute);
                layout.RowStyles[0].Height = 51;
                layout.RowStyles[1].Height = 78;
                layout.RowStyles[2].Height = 57;
                layout.RowStyles[4].Height = joining && modded ? 58 : 0;
                layout.RowStyles[5].Height = 60;
                layout.RowStyles[6].Height = 48;
                layout.Controls.Add(TextLabel(joining ? L.T("Check before joining") : L.T("Check before hosting"),
                    17, Ink, FontStyle.Bold), 0, 0);
                var instruction = TextLabel(joining
                    ? L.T("Your game will open to Multiplayer (Beta). Choose Join by Code, then enter the lobby code from your host.")
                    : L.T("Your game will open to Multiplayer (Beta). Choose Host Game and a save slot, then share the lobby code with your guests."),
                    10, Ink);
                instruction.MaximumSize = new Size(560, 0);
                layout.Controls.Add(instruction, 0, 1);
                var setup = TextLabel(L.T("Setup code  ") + setupCode +
                    (modded ? L.T("    ·    Check this with the other player before opening the game.") :
                    L.T("    ·    Stock game")), 10, Fade);
                setup.MaximumSize = new Size(560, 0);
                layout.Controls.Add(setup, 0, 2);
                var packages = new ListBox { Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink,
                    BorderStyle = BorderStyle.None, AccessibleName = L.T("Online setup packages") };
                packages.Items.AddRange(!modded ? new[] { L.T("Stock game") } :
                    names.Select(DescribeMod).ToArray());
                if (rake) packages.Items.Add(L.T("Rake") + "  ·  Home");
                layout.Controls.Add(FramedList(packages), 0, 3);
                var note = TextLabel(L.T("Co-op is unverified with two players. A matching setup code checks files, not multiplayer behaviour. Mods are not transferred automatically."), 9, Fade);
                note.MaximumSize = new Size(560, 0);
                layout.Controls.Add(note, 0, 5);
                var open = Action(joining ? L.T("Open game to join") : L.T("Open game to host"), true);
                open.DialogResult = DialogResult.OK;
                if (joining && modded) {
                    var hostCode = new TextBox { AccessibleName = L.T("Host setup code"), MaxLength = 40,
                        BackColor = PanelColor, ForeColor = Ink };
                    var row = Inline();
                    row.Controls.Add(TextLabel(L.T("Host setup code"), 9, Ink));
                    var frame = InputFrame(hostCode);
                    frame.Dock = DockStyle.None; frame.Width = 238;
                    frame.Margin = new Padding(9, 0, 0, 0);
                    row.Controls.Add(frame);
                    layout.Controls.Add(row, 0, 4);
                    open.Enabled = false;
                    hostCode.TextChanged += delegate {
                        bool empty = String.IsNullOrWhiteSpace(hostCode.Text);
                        open.Enabled = !empty && Store.OnlineCodesMatch(setupCode, hostCode.Text);
                        setup.Text = empty ? L.T("Setup code  ") + setupCode + L.T("    ·    Enter the host's setup code below.") :
                            open.Enabled ? L.T("Setup matches. You will enter the lobby code inside Groundwork.") :
                            L.T("Setup differs. Match the game build, worksite and packages with the host.");
                        setup.ForeColor = empty || open.Enabled ? Fade : Gold;
                    };
                    hostCode.Text = joinCode;
                    dialog.ActiveControl = hostCode;
                }
                var actions = Inline();
                actions.Controls.Add(open);
                if (!joining) {
                    var copy = Action(L.T("Copy setup code"));
                    copy.Click += delegate {
                        try { Clipboard.SetText(setupCode); copy.Text = L.T("Copied"); }
                        catch (System.Runtime.InteropServices.ExternalException error) { setup.Text = error.Message; }
                    };
                    actions.Controls.Add(copy);
                }
                var cancel = Action(L.T("Back"));
                cancel.DialogResult = DialogResult.Cancel;
                actions.Controls.Add(cancel);
                layout.Controls.Add(actions, 0, 6);
                dialog.Controls.Add(layout);
                dialog.CancelButton = cancel;
                if (open.Enabled) dialog.AcceptButton = open;
                return dialog.ShowDialog(this) == DialogResult.OK;
            }
        }
        bool ConfirmSavedMods(int slot, List<Mod> vehicles) {
            using (var dialog = new Form { Text = L.T("Check saved mods"), StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(535, 276), Padding = new Padding(17),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var fields = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown,
                    WrapContents = false, Margin = Padding.Empty };
                var warning = TextLabel(L.T("Slot ") + slot + L.T(" predates mod tracking. Launch only if this list matches the save. ") +
                    L.T("A missing vehicle package can prevent a saved vehicle from loading."), 10, Ink);
                warning.MaximumSize = new Size(488, 0);
                fields.Controls.Add(warning);
                var list = new ListBox { Width = 488, Height = 120, BackColor = PanelColor, ForeColor = Ink,
                    AccessibleName = L.T("Selected mods") };
                list.Items.AddRange(vehicles.Select(DescribeMod).ToArray());
                var selectedMods = FramedList(list);
                selectedMods.Dock = DockStyle.None;
                selectedMods.Size = new Size(488, 114);
                fields.Controls.Add(selectedMods);
                var buttons = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
                var cancel = Action(L.T("Cancel")); cancel.DialogResult = DialogResult.Cancel;
                var launchConfirmed = Action(L.T("Launch with these mods"), true); launchConfirmed.DialogResult = DialogResult.OK;
                buttons.Controls.Add(cancel);
                buttons.Controls.Add(launchConfirmed);
                fields.Controls.Add(buttons); dialog.Controls.Add(fields);
                dialog.CancelButton = cancel; dialog.AcceptButton = cancel;
                return dialog.ShowDialog(this) == DialogResult.OK;
            }
        }
        void OpenSettings() {
            if (busy) return;
            using (var dialog = new Form { Text = L.T("Launcher settings"), StartPosition = FormStartPosition.CenterParent,
                BackColor = BaseColor, ForeColor = Ink, ClientSize = new Size(650, 428), Padding = new Padding(14),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                dialog.Controls.Add(BuildSettingsPanel(dialog));
                dialog.ShowDialog(this);
            }
        }

        Control BuildSettingsPanel(Form dialog) {
                var table = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute, SizeType.Absolute,
                    SizeType.Percent, SizeType.Absolute);
                Card(table);
                table.RowStyles[0].Height = 37;
                table.RowStyles[1].Height = table.RowStyles[2].Height = 75;
                table.RowStyles[3].Height = 68;
                table.RowStyles[5].Height = 39;
                table.Controls.Add(TextLabel(L.T("Launcher settings"), 13.5f, Ink, FontStyle.Bold), 0, 0);
                var game = FolderField(table, 1, L.T("Steam game folder"), settings.Game, dialog ?? this);
                var map = FolderField(table, 2, L.T("Legacy map copy (optional)"), settings.MapRuntime, dialog ?? this);
                game.Name = "SteamFolder"; map.Name = "LegacyFolder";
                var size = WindowSizeSelector(settings.Window);
                size.Name = "DefaultWindow";
                var safe = new SafeCheck { Checked = settings.Safe, Text = L.T("Safe mode"), Width = 191,
                    Anchor = AnchorStyles.Left, Margin = new Padding(0, 13, 0, 0) };
                safe.Name = "DefaultSafe";
                hints.SetToolTip(safe, L.T("Start vehicle sessions in safe mode"));
                var sizing = Across(-100, 192);
                sizing.Controls.Add(SessionField(L.T("Game window size"), SizeFrame(size), true), 0, 0);
                sizing.Controls.Add(safe, 1, 0);
                sizing.SizeChanged += delegate {
                    sizing.ColumnStyles[1].Width = Math.Min(192, sizing.Width * .49f);
                };
                table.Controls.Add(sizing, 0, 3);
                hints.SetToolTip(size, size.AccessibleDescription);
                var setup = Command(L.T("Map setup"), "\uE707");
                var message = OneLine("", Gold, 9);
                message.TextChanged += delegate { hints.SetToolTip(message, message.Text); };
                table.Controls.Add(message, 0, 4);
                setup.Click += delegate {
                    try {
                        Process.Start(new ProcessStartInfo(
                            "https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/INSTALLING-MODS.md#map-game-folder-0147") {
                            UseShellExecute = true
                        });
                    } catch (Exception error) { FaultLog.Record("Launcher.cs", error); message.Text = error.Message; }
                };
                var apply = Command(L.T("Save settings"), "\uE73E");
                var buttons = Across(-31, -30, -39);
                buttons.Controls.Add(setup, 0, 0);
                var openLogs = Command(L.T("Open logs"), "\uE8A5");
                openLogs.Click += delegate {
                    try {
                        Directory.CreateDirectory(FaultLog.Folder);
                        Process.Start(new ProcessStartInfo(FaultLog.Folder) { UseShellExecute = true });
                    } catch (Exception error) { FaultLog.Record("Launcher.cs", error); FaultLog.Record("Open logs", error); message.Text = error.Message; }
                };
                foreach (var b in new[] {setup, openLogs, apply}) {
                    b.AutoSize = false;
                    b.Dock = DockStyle.Fill;
                    b.Margin = new Padding(0, 0, 5, 0);
                    b.Padding = Padding.Empty;
                    hints.SetToolTip(b, b.Text);
                }
                buttons.Controls.Add(openLogs, 1, 0);
                buttons.Controls.Add(apply, 2, 0);
                table.Controls.Add(buttons, 0, 5);
                apply.Click += async delegate {
                    try {
                        if (busy) return;
                        string window = Store.ParseWindowSize(size.Text);
                        if (window == null) throw new ArgumentException(L.T(Store.InvalidWindowSize));
                        if (!File.Exists(Path.Combine(game.Text, "game.exe"))) throw new IOException(L.T("Select the Steam folder containing game.exe."));
                        string steamFolder = Path.GetFullPath(game.Text);
                        string mapFolder = map.Text.Trim();
                        if (mapFolder.Length > 0) {
                            mapFolder = Path.GetFullPath(mapFolder);
                            if (String.Equals(steamFolder.TrimEnd('\\'), mapFolder.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                                throw new IOException(L.T("Choose a separate 0.1.4.7 folder for maps, outside your usual Steam game folder."));
                            if (!File.Exists(Path.Combine(mapFolder, "game.exe")) ||
                                !File.Exists(Path.Combine(mapFolder, "assets", "assets.pak")))
                                throw new IOException(L.T("Select the separate 0.1.4.7 folder containing game.exe and assets\\assets.pak."));
                        }
                        var next = new Settings { Game = steamFolder, MapRuntime = mapFolder,
                            Slot = settings.Slot, Window = window, Safe = safe.Checked, RakeEnabled = settings.RakeEnabled, TrimBuildCache = settings.TrimBuildCache,
                            Mods = settings.Mods, PendingImports = settings.PendingImports };
                        store.EnsureModsFolder(next);
                        bool changedGame = !String.Equals(store.ModsFolder(settings), store.ModsFolder(next),
                            StringComparison.OrdinalIgnoreCase);
                        bool defaultsChanged = next.Window != settings.Window || next.Safe != settings.Safe;
                        store.Save(next); settings = next;
                        if (defaultsChanged) {
                            sessionWindow.Text = L.T(next.Window);
                            sessionSafe.Checked = next.Safe;
                        }
                        if (changedGame) sessionSelections.Clear();
                        if (dialog != null) dialog.Close();
                        if (savesWorkspace != null) ShowWorkspace(false);
                        await RefreshLibrary(changedGame);
                    } catch (Exception error) { FaultLog.Record("Launcher.cs", error); message.Text = error.Message; }
                };
                if (dialog != null) dialog.AcceptButton = apply;
                return table;
        }
        static TextBox FolderField(TableLayoutPanel table, int row, string label, string value, Form owner) {
            var text = new TextBox { Text = value, Dock = DockStyle.Top, BackColor = BaseColor, ForeColor = Ink,
                BorderStyle = BorderStyle.None, AccessibleName = label };
            var browse = Command(L.T("Browse"), "\uE8B7");
            var line = Across(-100, 0);
            line.Dock = DockStyle.Top;
            line.Height = 39;
            var box = InputFrame(text);
            box.Margin = new Padding(0, 0, 10, 0);
            line.Controls.Add(box, 0, 0);
            browse.Margin = Padding.Empty;
            browse.MinimumSize = new Size(95, 38);
            line.Controls.Add(browse, 1, 0);
            table.Controls.Add(SessionField(label, line, false), 0, row);
            browse.Click += delegate {
                using (var picker = new FolderBrowserDialog { ShowNewFolderButton = false, SelectedPath = text.Text })
                    if (picker.ShowDialog(owner) == DialogResult.OK) text.Text = picker.SelectedPath;
            };
            return text;
        }
        [DllImport("dwmapi.dll")]
        static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int length);
        protected override void OnHandleCreated(EventArgs e) {
            base.OnHandleCreated(e);
            int enabled = 1;
            DwmSetWindowAttribute(Handle, 20, ref enabled, sizeof(int));
            int round = 2, caption = 0x201B18;
            DwmSetWindowAttribute(Handle, 33, ref round, sizeof(int));
            DwmSetWindowAttribute(Handle, 35, ref caption, sizeof(int));
        }
        [STAThread] static void Main(string[] args) {
            AppDomain.CurrentDomain.UnhandledException += delegate(object sender, UnhandledExceptionEventArgs error) {
                FaultLog.Record("Unhandled launcher fault", error.ExceptionObject as Exception);
            };
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object sender, System.Threading.ThreadExceptionEventArgs error) {
                FaultLog.Record("UI thread fault", error.Exception);
                using (var dialog = new Form { Text = L.T("Groundwork Launcher fault"),
                    StartPosition = FormStartPosition.CenterScreen, ClientSize = new Size(480, 170),
                    BackColor = Color.FromArgb(25, 29, 34), ForeColor = Color.White,
                    FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false }) {
                    var note = new Label { Text = L.T("The launcher recorded a fault. Open the log for details."),
                        Dock = DockStyle.Top, Height = 76, Padding = new Padding(18, 20, 18, 0) };
                    var open = new Button { Text = L.T("Open logs"), Left = 18, Top = 105, Width = 125 };
                    open.Click += delegate { Directory.CreateDirectory(FaultLog.Folder);
                        Process.Start(new ProcessStartInfo(FaultLog.Folder) { UseShellExecute = true }); };
                    var close = new Button { Text = L.T("Close"), Left = 350, Top = 105, Width = 110,
                        DialogResult = DialogResult.OK };
                    dialog.Controls.Add(note); dialog.Controls.Add(open); dialog.Controls.Add(close);
                    dialog.AcceptButton = close;
                    dialog.ShowDialog();
                }
            };
            if (args.Length != 0 && (args[0] == "--placement-copy" || args[0] == "--prepare-placement-copy")) {
                try {
                    if (args.Length != 3)
                        throw new ArgumentException(L.T("Supply the fleet runtime executable and the numbered save to copy."));
                    int slot;
                    string executable = new Store().PrepareQuarryPlacementCopy(args[1], args[2], out slot);
                    if (args[0] == "--placement-copy") {
                        Process.Start(new ProcessStartInfo(executable,
                            "--no-menu --slot " + slot + " --difficulty easy --window-size 1280x800") {
                                WorkingDirectory = Path.GetDirectoryName(executable), UseShellExecute = false
                            });
                    }
                    Console.WriteLine(executable);
                } catch (Exception error) { FaultLog.Record("Launcher.cs", error);
                    Console.Error.WriteLine(error.Message);
                    Environment.ExitCode = 1;
                }
                return;
            }
            L.Load(Installation.Home);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (!FleetSetup.ApplyLauncherUpdate(args) && !FleetSetup.Start(args)) Application.Run(new Launcher());
        }
    }
}
