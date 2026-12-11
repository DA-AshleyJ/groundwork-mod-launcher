using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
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
    public sealed class Mod {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Category { get; set; }
        public string MapTarget { get; set; }
        public string RuntimeRole { get; set; }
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
        public List<Mod> Mods { get; set; }
        public List<Mod> PendingImports { get; set; }
        public Settings() {
            Game = @"C:\Program Files (x86)\Steam\steamapps\common\Groundwork Simulator";
            MapRuntime = ""; Window = "1280x800"; Slot = 10; Safe = true;
            Mods = new List<Mod>(); PendingImports = new List<Mod>();
        }
    }
    internal sealed partial class Store {
        internal const string ControlDialRole = "control-dial";
        public static readonly string[] Categories = {"Scripts / Tools", "Maps", "Vehicles",
            "Items", "Production Facilities", "Prefabs"};
        public static readonly string[] Sizes = {"1024x700", "1280x800", "1600x900", "1920x1080"};
        public static string WindowSize(string value) {
            var match = Regex.Match((value ?? "").Trim(), @"\A([0-9]{1,5})\s*[xX×]\s*([0-9]{1,5})\z");
            if (!match.Success) return null;
            int width = Int32.Parse(match.Groups[1].Value), height = Int32.Parse(match.Groups[2].Value);
            return Math.Min(width, height) >= 1 && Math.Max(width, height) <= 16384
                ? width.ToString() + "x" + height.ToString() : null;
        }
        public readonly string Home;
        public readonly string Base;
        readonly string saves;
        readonly object builderLock = new object();
        string builderPath;
        public Store(string home = null, string application = null, string saveRoot = null) {
            Home = home ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "GroundworkLauncher");
            Base = application ?? AppDomain.CurrentDomain.BaseDirectory;
            saves = saveRoot ?? Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        }
        public string Project {
            get { var folder = new DirectoryInfo(Base); return (folder.Parent ?? folder).FullName; }
        }
        string Builder {
            get {
                lock (builderLock) {
                    if (builderPath == null) builderPath = ExtractBuilder();
                    return builderPath;
                }
            }
        }
        public readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        string Config { get { return Path.Combine(Home, "launcher.json"); } }

        public Settings Load() {
            if (File.Exists(Config)) return Json.Deserialize<Settings>(File.ReadAllText(Config));
            var settings = new Settings();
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
                Id = "volvo-l120h", Name = "Volvo L120H", Category = "Vehicles", File = bundled, Enabled = true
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
                throw new InvalidDataException("The vehicle runtime has an invalid save profile.");
            return profile;
        }
        string VehicleSavePath(int slot, string executable) {
            string profile = VehicleProfile(executable);
            return Path.Combine(saves, profile, profile,
                "data", "saves", "slots", "slot-" + slot.ToString("00") + ".groundwork-simulator");
        }
        public void InitialiseSessionSettings(string executable, bool mapSession, bool vehicles, bool localVehicleProfile = false) {
            if (!mapSession && !vehicles) return;
            const string steam = "groundwork-simulator";
            string profile = vehicles ? VehicleProfile(executable) : Path.GetFileName(Path.GetDirectoryName(executable));
            if (!vehicles && !Regex.IsMatch(profile, @"\Agws-map-[0-9a-f]{12}\z"))
                throw new InvalidDataException("The map runtime has an invalid settings profile.");
            string source = Path.Combine(saves, steam, steam, "config", "settings.ron");
            string folder = Path.Combine(saves, profile, profile, "config");
            string target = Path.Combine(folder, "settings.ron");
            bool existing = File.Exists(target);
            if ((!existing && !File.Exists(source)) || (existing && !localVehicleProfile)) return;
            Directory.CreateDirectory(folder);
            string temporary = Path.Combine(folder, Guid.NewGuid().ToString("N") + ".tmp");
            try {
                if (localVehicleProfile) {
                    string original = File.ReadAllText(existing ? target : source);
                    string settingsText = Regex.Replace(original, @"(?m)^(\s*steam_cloud:\s*)true,", "${1}false,");
                    if (existing && settingsText == original) return;
                    File.WriteAllText(temporary, settingsText, new UTF8Encoding(false));
                }
                else File.Copy(source, temporary);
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
            return packages.ToDictionary(Key, mod => mod.Name, StringComparer.Ordinal);
        }
        public bool CheckVehicleSave(int slot, List<Mod> packages, string executable) {
            string save = VehicleSavePath(slot, executable);
            if (!File.Exists(save)) return true;
            string receipt = save + ".launcher-mods.json";
            if (!File.Exists(receipt)) return false;
            var previous = Json.Deserialize<Dictionary<string, string>>(File.ReadAllText(receipt));
            if (previous == null || previous.Count == 0)
                throw new InvalidDataException("The slot's mod list could not be read.");
            var current = VehicleSelection(packages);
            var missing = previous.Where(entry => !current.ContainsKey(entry.Key)).Select(entry => entry.Value).ToArray();
            if (missing.Length > 0)
                throw new InvalidOperationException("Slot " + slot + " requires " + String.Join(", ", missing) +
                    ". Re-enable these mods or choose a different slot.");
            var added = current.Where(entry => !previous.ContainsKey(entry.Key)).Select(entry => entry.Value).ToArray();
            if (added.Length > 0)
                throw new InvalidOperationException("Slot " + slot + " was saved without " + String.Join(", ", added) +
                    ". Restore its mod selection or choose a different slot.");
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
            return Path.Combine(Path.GetFullPath(settings.Game), "Mods");
        }
        public string EnsureModsFolder(Settings settings) {
            if (!File.Exists(Path.Combine(settings.Game, "game.exe")))
                throw new IOException("Choose the Groundwork game folder in Settings.");
            string folder = ModsFolder(settings);
            Directory.CreateDirectory(folder);
            if ((File.GetAttributes(folder) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("The Mods folder must be inside the configured game folder.");
            return folder;
        }
        static bool GameMod(Mod mod) {
            return mod.Category == "Vehicles" || mod.Category == "Maps" || !String.IsNullOrEmpty(mod.MapTarget) ||
                mod.RuntimeRole == "aggregate-tipper-pto" || mod.RuntimeRole == ControlDialRole;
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
        public List<string> RefreshLibrary(Settings settings, bool migrate) {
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
                } catch (Exception error) {
                    pending.Add(old);
                    issues.Add("Could not copy " + old.Name + ": " + error.Message);
                }
            }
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
                        throw new IOException("A link cannot be loaded as a mod.");
                    Mod mod = old != null && old.LastWriteUtcTicks == info.LastWriteTimeUtc.Ticks &&
                        old.FileLength == info.Length ? old : Inspect(path, category, old);
                    Stamp(mod, info);
                    mod.Enabled = old != null && old.Enabled && Key(old) == Key(mod) && GameMod(mod);
                    if (selected.ContainsKey(Key(mod))) {
                        issues.Add(Path.GetFileName(path) + ": duplicate ID " + mod.Id + ".");
                        continue;
                    }
                    selected.Add(Key(mod), mod);
                } catch (Exception error) {
                    issues.Add(Path.GetFileName(path) + ": " + error.Message);
                }
            }
            settings.Mods = selected.Values.ToList();
            settings.PendingImports = pending;
            return issues;
        }
        Mod Inspect(string source, string selectedCategory, Mod previous = null) {
            string extension = Path.GetExtension(source).ToLowerInvariant();
            string category = selectedCategory, name = Path.GetFileNameWithoutExtension(source), id = "", target = "", role = "";
            string contentSha256 = null;
            string[] required = new string[0];
            bool protectedPackage = (extension == ".gwsmod" || extension == ".gwsvehicle") && ProtectedPackage(source);
            if (extension == ".gwsvehicle") {
                var output = CallBuilder("--project", Project, "--validate", source);
                var data = Json.Deserialize<Dictionary<string, object>>(output);
                category = "Vehicles"; name = Field(data, "name", ""); id = Field(data, "mod_id", "");
                contentSha256 = Field(data, "content_sha256", null);
            } else if (extension == ".groundwork-simulator-map" || extension == ".gwsmod") {
                // Use the same full archive checker as the authoring tool before copying a package.
                CallBuilder("--author", "check", source);
                var manifest = protectedPackage
                    ? Json.Deserialize<Dictionary<string, object>>(CallBuilder("--project", Project, "--validate", source))
                    : Manifest(source);
                if (extension == ".groundwork-simulator-map") {
                    if (Field(manifest, "format", "") != "groundwork-simulator-map" || !VersionOne(manifest, "formatVersion"))
                        throw new InvalidDataException("This map needs the version 1 Groundwork map format.");
                    category = "Maps"; id = Field(manifest, "slug", "");
                    if (id == "main-map" || id == "main-map-v2")
                        throw new InvalidDataException("This map uses a stock campaign ID. Export it with a unique map slug.");
                } else {
                    if (Field(manifest, "format", "") != "groundwork-mod" || !VersionOne(manifest, "version"))
                        throw new InvalidDataException("This archive needs a version 1 Groundwork mod manifest.");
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
                            throw new InvalidDataException("Choose a valid mod category and package format.");
                        target = MapPlacements.Target(manifest, category);
                    }
                }
                name = Field(manifest, "name", "");
            } else {
                if (category == "All mods") throw new InvalidDataException("Choose a category for this file first.");
                if (category == "Maps" || category == "Vehicles")
                    throw new InvalidDataException("Choose a Groundwork map or vehicle package.");
                if ((extension == ".exe" || extension == ".cmd" || extension == ".bat" ||
                     extension == ".ps1" || extension == ".dll") && category != "Scripts / Tools")
                    throw new InvalidDataException("Add programs and scripts under Scripts / Tools.");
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
                throw new InvalidDataException("The mod needs a valid ID and display name.");
            return new Mod { Id = id, Name = name, File = source, Category = category, MapTarget = target,
                RuntimeRole = role, Requires = required, ContentSha256 = contentSha256 };
        }

        static bool ProtectedPackage(string path) {
            byte[] magic = Encoding.ASCII.GetBytes("GWSEAL01");
            using (var file = File.OpenRead(path)) {
                foreach (byte value in magic)
                    if (file.ReadByte() != value) return false;
                return true;
            }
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
                throw new IOException("A link cannot be imported as a mod.");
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
                    if (Hash(temp) != hash) throw new IOException("The original file changed during import.");
                    File.Move(temp, destination);
                } finally { if (File.Exists(temp)) File.Delete(temp); }
            } else if (Hash(destination) != hash) {
                throw new IOException("The library copy has changed.");
            }
            mod.File = destination;
            mod.Enabled = GameMod(mod);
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
                throw new IOException("Choose a regular ZIP file, not a link.");
            if (sourceFile.Length > limit) throw new InvalidDataException("ZIP exceeds the 512 MiB limit.");
            using (var archive = ZipFile.OpenRead(source)) {
                if (archive.Entries.Count > 64)
                    throw new InvalidDataException("ZIP contains too many entries.");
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
                        throw new InvalidDataException("ZIP contains an unsafe path: " + name);
                    if (directory) continue;
                    string filename = relative.Split('/').Last();
                    if (!GroundworkPackage(filename) || filename.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
                        filename.EndsWith(" ", StringComparison.Ordinal) || filename.EndsWith(".", StringComparison.Ordinal))
                        throw new InvalidDataException("ZIP may contain Groundwork package files only: " + name);
                    if (!filenames.Add(filename))
                        throw new InvalidDataException("ZIP contains duplicate package filenames: " + filename);
                    if (entry.Length > entryLimit || total > limit - entry.Length)
                        throw new InvalidDataException("ZIP package contents exceed the size limit.");
                    total += entry.Length;
                    entries.Add(entry);
                    if (entries.Count > 32) throw new InvalidDataException("ZIP may contain at most 32 packages.");
                }
                if (entries.Count == 0) throw new InvalidDataException("ZIP contains no Groundwork packages.");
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
                                throw new InvalidDataException("ZIP entry exceeds its declared size.");
                            output.Write(buffer, 0, length);
                        }
                        if (count != entry.Length)
                            throw new InvalidDataException("ZIP entry length does not match its data.");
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
                    throw new InvalidDataException("ZIP contains duplicate mod ID: " + mod.Id);
            }
            return packages;
        }
        static void CheckPackageFile(string path) {
            if (File.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("A link cannot be used as an installed mod.");
        }
        static bool VersionOne(Dictionary<string, object> manifest, string key) {
            object v;
            return manifest.TryGetValue(key, out v) && v is int && (int)v == 1;
        }
        Dictionary<string, object> Manifest(string path) {
            using (var zip = ZipFile.OpenRead(path)) {
                var entry = zip.GetEntry("manifest.json");
                if (entry == null || entry.Length > 65536) throw new InvalidDataException("Missing or oversized package manifest.");
                using (var reader = new StreamReader(entry.Open())) {
                    char[] text = new char[65537];
                    int length = reader.ReadBlock(text, 0, text.Length);
                    if (length == text.Length) throw new InvalidDataException("Package manifest exceeds the size limit.");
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
        string ExtractBuilder() {
            using (var resource = typeof(Store).Assembly.GetManifestResourceStream("VehicleRuntimeBuilder")) {
                if (resource == null) throw new InvalidDataException("The launcher is missing its embedded vehicle runtime builder.");
                string digest = Hash(resource);
                string folder = Path.Combine(Home, "Runtime Builder", digest);
                string path = Path.Combine(folder, "Vehicle Runtime Builder.exe");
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
            var identity = new List<string> { "groundwork-coop-v2", "exe=" + Hash(executable) };
            if (mods.Count > 0) {
                string root = Path.GetDirectoryName(executable);
                string map = "assets/maps/main-map.groundwork-simulator-map";
                identity.Add(map + "=" + Hash(Path.Combine(root, map)));
                foreach (string name in new[] {
                    "GroundworkPTO.dll", "GroundworkTipperPTO.dll", "GroundworkHookliftPTO.dll",
                    "man-cargo-runtime.dll", "hooklift-hook-positions.bin",
                    "model-textures.packaged.json", "assets/man-carrier.pak", "assets/tipper-preview.pak",
                    "assets/volvo-assets.pak"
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
            var info = new ProcessStartInfo(Builder, String.Join(" ", args.Select(Quote))) {
                CreateNoWindow = true, UseShellExecute = false, RedirectStandardOutput = true,
                RedirectStandardError = true, StandardErrorEncoding = Encoding.UTF8, StandardOutputEncoding = Encoding.UTF8
            };
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            using (var process = Process.Start(info)) {
                var error = process.StandardError.ReadToEndAsync();
                var output = process.StandardOutput.ReadToEndAsync();
                process.WaitForExit();
                Task.WaitAll(error, output);
                if (process.ExitCode != 0)
                    throw new InvalidOperationException(error.Result.Trim().Length > 0 ? error.Result.Trim() : "Vehicle builder exited with an error.");
                return output.Result.Trim();
            }
        }
        public string PrepareVehicles(Settings settings, List<Mod> vehicles, string profile = null, Mod dial = null) {
            string game = CompatibleGame(settings, allowSteam01410: true);
            var args = new List<string> {"--project", Project, "--game", game,
                "--library", Path.Combine(Home, "Vehicle Runtimes")};
            if (profile != null) args.AddRange(new [] { "--profile", profile });
            if (dial != null && Hash(Path.Combine(game, "game.exe")) == Steam01410)
                args.AddRange(new [] { "--dial-package", dial.File });
            args.Add("--");
            args.AddRange(vehicles.Select(mod => mod.File));
            string directory = CallBuilder(args.ToArray());
            string executable = Path.Combine(directory, "Groundwork Shared Vehicle Mods.exe");
            if (!File.Exists(executable)) throw new IOException("The prepared vehicle executable was not produced.");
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

        public string PrepareMaps(Settings settings, List<Mod> maps, List<Mod> placements = null) {
            placements = placements ?? new List<Mod>();
            if (String.IsNullOrWhiteSpace(settings.MapRuntime))
                throw new InvalidOperationException("Select a separate Groundwork 0.1.4.7 folder in Settings to use the legacy map menu.");
            string source = Path.GetFullPath(settings.MapRuntime);
            if (String.Equals(source.TrimEnd('\\'), Path.GetFullPath(settings.Game).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Choose your separate map-enabled game copy.");
            string exe = Path.Combine(source, "game.exe");
            if (!File.Exists(exe) || !File.Exists(Path.Combine(source, "assets", "assets.pak")))
                throw new IOException("The map game folder needs game.exe and assets\\assets.pak.");
            var spec = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(
                Path.Combine(Base, "NativeLauncher", "MapPatch", "menu-patch-data.json")));
            string originalHash = Field(spec, "original_sha256", "");
            string patchedHash = Field(spec, "patched_sha256", "");
            string executableHash = Hash(exe);
            if (executableHash != originalHash && executableHash != patchedHash)
                throw new InvalidOperationException("Maps require the supported Groundwork 0.1.4.7 copy or its Menu Map Selector build.");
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
                        throw new InvalidDataException("Enable the target map " + group.Key + " for " + group.First().Name + ".");
                    MapPlacements.Build(stockMap, path, group.ToList(), mapFolder);
                }
            }
            return stagedExe;
        }
        const string Steam0148 = "c16d7b048c2492c731de1aa2f9dfa5c05ec05dbfb58a4da1aab1987f1b050d7c";
        const string Steam01410 = "42902de1416fbb225e088c0eee89552fab25c6661b263afd94cbc5ceaf68ed7f";
        public string CompatibleGame(Settings settings, bool allowSteam01410 = false) {
            string selected = Path.GetFullPath(settings.Game);
            string executable = Path.Combine(selected, "game.exe");
            if (File.Exists(executable)) {
                string fingerprint = Hash(executable);
                if (fingerprint == Steam0148 || (allowSteam01410 && fingerprint == Steam01410)) return selected;
            }
            string compatibility = Path.Combine(Home, "groundwork-0148.path");
            if (File.Exists(compatibility)) {
                string checkedCopy = Path.GetFullPath(File.ReadAllText(compatibility).Trim());
                string candidate = Path.Combine(checkedCopy, "game.exe");
                if (File.Exists(candidate) && Hash(candidate) == Steam0148) return checkedCopy;
            }
            throw new InvalidOperationException(allowSteam01410
                ? "This mod session requires the verified Groundwork 0.1.4.8 or 0.1.4.10 build."
                : "This mod session requires the verified Groundwork 0.1.4.8 build.");
        }
        public string PrepareCurrentMap(Settings settings, Mod map, List<Mod> placements, List<Mod> vehicles = null,
                Mod dial = null, bool preserveStockIdentity = false) {
            vehicles = vehicles ?? new List<Mod>();
            string source = CompatibleGame(settings, allowSteam01410: true);
            string exe = Path.Combine(source, "game.exe");
            string stock = Path.Combine(source, "assets", "maps", "main-map.groundwork-simulator-map");
            if (!File.Exists(exe) || !File.Exists(stock))
                throw new IOException("The Steam game folder needs game.exe and its stock map.");
            string fingerprint = Hash(exe);
            bool steam01410 = fingerprint == Steam01410;
            if (fingerprint != Steam0148 && !steam01410)
                throw new InvalidOperationException("The selected map session needs a supported Steam executable.");
            string gameVersion = steam01410 ? "0.1.4.10" : "0.1.4.8";
            string selected = map == null ? stock : map.File;
            string slug = MapPlacements.Slug(selected);
            var overlays = placements.Where(item => item.MapTarget == slug)
                .OrderBy(item => item.Category, StringComparer.Ordinal).ThenBy(item => item.Id, StringComparer.Ordinal).ToList();
            if (map == null && overlays.Count == 0)
                throw new InvalidOperationException("Enable a placement package for the stock map.");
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
                            throw new InvalidDataException("Steam updated game.exe during staging. Try again when the update finishes.");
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
                    CallBuilder("--project", Project, "--game", source, "--prepare-worksite-resources", stage,
                        "--library", Path.Combine(Home, "Vehicle Runtimes"));
                try { Directory.Move(stage, final); }
                catch (IOException) {
                    if (!File.Exists(output) || !File.Exists(Path.Combine(final, "assets", "maps", Path.GetFileName(stock)))) throw;
                }
                return output;
            } finally {
                if (Directory.Exists(stage)) Directory.Delete(stage, true);
            }
        }

        const string PreviousEc950 = "2ef11a049eeb1e64186a12a80d987a7131e914b7e3ea47061f30ac216a2e2624";
        const string UpdatedEc950 = "2f1367398e5daa338a636c470a414c3f7e548c508f46b911018475e694b7c4a6";

        static string MapSaveProfile(string stock, string selected, IEnumerable<Mod> overlays, IEnumerable<Mod> vehicles, bool steam01410) {
            var fingerprints = overlays.Concat(vehicles.OrderBy(item => item.Id, StringComparer.Ordinal)).Select(item => {
                string content = ContentHash(item);
                if (steam01410 && item.Id == "volvo-ec950el" && content == UpdatedEc950) content = PreviousEc950;
                return item.Category + ":" + item.Id + ":" + content;
            });
            string definition = String.Join("|", new[] { steam01410 ? "steam-01410-map-v1" : "steam-0148-map-v1", Hash(stock), Hash(selected) }.Concat(fingerprints));
            using (var sha = SHA256.Create()) {
                var identity = sha.ComputeHash(Encoding.UTF8.GetBytes(definition));
                return "gws-map-" + BitConverter.ToString(identity, 0, 6).Replace("-", "").ToLowerInvariant();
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
                throw new InvalidDataException("Choose an existing numbered Groundwork save.");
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
                throw new FileNotFoundException("Add the quarry office JSON beside this save.", placements);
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
                        throw new InvalidDataException("The original worksite changed during staging.");
                    CallBuilder("--project", Project, "--quarry-placement-runtime", runtime,
                        Path.Combine(stage, "game.exe"), stagedMap, placements, "--profile", profile);
                    if (Hash(placements) != placementChecksum)
                        throw new InvalidDataException("Placements changed during staging. Launch the copy again.");
                    File.WriteAllText(Path.Combine(stage, "save-profile.txt"), profile, new UTF8Encoding(false));
                    Directory.Move(stage, output);
                } finally {
                    if (Directory.Exists(stage)) Directory.Delete(stage, true);
                }
            }
            if (Hash(Path.Combine(output, "assets", "maps", Path.GetFileName(map))) != mapChecksum)
                throw new InvalidDataException("The quarry placement session has a different map on disk.");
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
                if (stream.ReadByte() != value) throw new InvalidDataException("Unexpected bytes in the map save-profile adapter.");
        }
        static void WriteBytes(Stream stream, long offset, byte[] value) {
            stream.Position = offset;
            stream.Write(value, 0, value.Length);
        }
        static byte[] Hex(string value) {
            if (value.Length % 2 != 0) throw new InvalidDataException("Invalid map patch data.");
            var bytes = new byte[value.Length / 2];
            for (int i = 0; i < bytes.Length; i++) bytes[i] = Convert.ToByte(value.Substring(i * 2, 2), 16);
            return bytes;
        }
        void PatchMapExecutable(string source, string target, Dictionary<string, object> spec) {
            string dataFolder = Path.Combine(Base, "NativeLauncher", "MapPatch");
            string payloadPath = Path.Combine(dataFolder, "menu-payload.bin");
            if (Hash(payloadPath) != Field(spec, "payload_sha256", ""))
                throw new InvalidDataException("The bundled map selector payload failed verification.");
            byte[] original = File.ReadAllBytes(source), payload = File.ReadAllBytes(payloadPath);
            int split = (int)spec["payload_offset"], finalSize = (int)spec["patched_file_size"];
            if (original.Length != (int)spec["file_size"] || finalSize != original.Length + payload.Length ||
                split <= 0 || split > original.Length)
                throw new InvalidDataException("The map selector build does not match the game copy.");
            byte[] output = new byte[finalSize];
            Buffer.BlockCopy(original, 0, output, 0, split);
            foreach (var item in (System.Collections.IEnumerable)spec["patches"]) {
                var row = (Dictionary<string, object>)item;
                int offset = (int)row["offset"];
                byte[] before = Hex(Field(row, "original", "")), after = Hex(Field(row, "patched", ""));
                if (before.Length != after.Length || offset < 0 || offset > split - before.Length ||
                    !before.SequenceEqual(output.Skip(offset).Take(before.Length)))
                    throw new InvalidDataException("The map selector patch did not match the expected game bytes.");
                Buffer.BlockCopy(after, 0, output, offset, after.Length);
            }
            Buffer.BlockCopy(payload, 0, output, split, payload.Length);
            Buffer.BlockCopy(original, split, output, split + payload.Length, original.Length - split);
            using (var sha = SHA256.Create()) {
                string result = BitConverter.ToString(sha.ComputeHash(output)).Replace("-", "").ToLowerInvariant();
                if (result != Field(spec, "patched_sha256", ""))
                    throw new InvalidDataException("The staged map selector failed verification.");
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
            BaseColor = Color.FromArgb(19, 24, 31), Sidebar = Color.FromArgb(25, 32, 41),
            PanelColor = Color.FromArgb(34, 42, 53), Line = Color.FromArgb(47, 57, 70),
            Selection = Color.FromArgb(60, 70, 84),
            Gold = Color.FromArgb(252, 188, 76), Green = Color.FromArgb(140, 222, 177);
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
            string startupMessage = message ?? "";
            try { settings = store.Load(); } catch (Exception error) {
                settings = new Settings(); startupMessage = "Could not read saved settings. " + error.Message;
            }
            SuspendLayout();
            Text = "Groundwork Mod Launcher";
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(1040, 690);
            Size = new Size(1280, 815);
            WindowState = FormWindowState.Maximized;
            BackColor = BaseColor; ForeColor = Ink;
            Font = new Font("Segoe UI", 10f);
            AutoScaleMode = AutoScaleMode.Dpi;
            Build();
            EnablePackageDrop(this);
            ShowCategory("All mods");
            footer.Text = startupMessage == "" ? "Mod library ready." : startupMessage;
            ResumeLayout(true);
            Shown += async delegate { WindowState = FormWindowState.Maximized; await RefreshLibrary(true); };
            Activated += delegate { if (worksites != null && !busy) PreloadSaves(true); };
        }
        static Label TextLabel(string text, float size, Color color, FontStyle weight = FontStyle.Regular) {
            return new Label { Text = text, ForeColor = color,
                Font = new Font("Segoe UI", size, weight), AutoSize = true,
                Margin = new Padding(0), BackColor = Color.Transparent };
        }
        static Button Action(string text, bool primary = false) {
            var b = new Button { Text = text, AutoSize = true, Height = 39, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                Padding = new Padding(13, 0, 13, 0), FlatStyle = FlatStyle.Flat,
                BackColor = primary ? Gold : Line, ForeColor = primary ? BaseColor : Ink,
                Font = new Font("Segoe UI Semibold", 10f), Margin = new Padding(0, 0, 8, 0) };
            b.MinimumSize = new Size(0, 31);
            b.FlatAppearance.BorderSize = 0;
            b.Cursor = Cursors.Hand;
            Soften(b, 11);
            b.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(255, 213, 135) : Selection;
            return b;
        }
        void ShowVehicleSession() {
            var selected = SessionVehicles();
            var dial = DialFor(worksites[launchTarget.SelectedIndex]);
            if (dial != null) selected.Add(dial);
            bool stock = selected.Count == 0;
            using (var dialog = new Form { Text = "Selected session", StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(535, 368), Padding = new Padding(18),
                MinimumSize = new Size(430, 320), MinimizeBox = false, MaximizeBox = false }) {
                var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4 };
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
                layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
                layout.Controls.Add(TextLabel(stock ? "Stock game" : "Session packages",
                    17, Ink, FontStyle.Bold), 0, 0);
                var status = TextLabel(stock ? "Stock vehicles and saves are available." :
                    selected.Count + (selected.Count == 1 ? " selected package" : " selected packages"), 10, Fade);
                status.Margin = new Padding(0, 6, 0, 12);
                layout.Controls.Add(status, 0, 1);
                var list = new ListView { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true,
                    HeaderStyle = ColumnHeaderStyle.Nonclickable, BackColor = PanelColor, ForeColor = Ink,
                    BorderStyle = BorderStyle.None, AccessibleName = "Selected session packages" };
                list.Columns.Add("Package", 290);
                list.Columns.Add("Role", 145);
                foreach (var mod in selected.OrderBy(mod => mod.Category == "Vehicles" ? 0 : 1)
                        .ThenBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase))
                    list.Items.Add(new ListViewItem(new[] {mod.Name,
                        mod.RuntimeRole == Store.ControlDialRole ? "Interface" :
                        mod.RuntimeRole == "aggregate-tipper-pto" ? "Required tool" : "Vehicle"}));
                var warning = TextLabel("No mods selected for this launch.", 10, Fade);
                warning.Anchor = AnchorStyles.None;
                if (stock) layout.Controls.Add(warning, 0, 2);
                else layout.Controls.Add(list, 0, 2);
                if (selected.Any(RequiresPto) && !selected.Contains(Pto())) {
                    status.Text = "Groundwork PTO must be enabled.";
                    status.ForeColor = Gold;
                }
                var close = Action("Close");
                close.Anchor = AnchorStyles.Right;
                close.Margin = new Padding(0, 12, 0, 0);
                close.DialogResult = DialogResult.Cancel;
                layout.Controls.Add(close, 0, 3);
                dialog.Controls.Add(layout); dialog.CancelButton = close; dialog.AcceptButton = close;
                dialog.ShowDialog(this);
            }
        }
        static bool InGame(Mod mod) { return mod.Category == "Vehicles" || WorldMod(mod) ||
            mod.RuntimeRole == "aggregate-tipper-pto" || mod.RuntimeRole == Store.ControlDialRole; }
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
            return settings.Mods.Where(mod => mod.Enabled && mod.Category == "Maps")
                .OrderBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
        }

        List<Mod> EnabledPlacements() {
            return settings.Mods.Where(mod => mod.Enabled && !String.IsNullOrEmpty(mod.MapTarget)).ToList();
        }

        Worksite UpdateWorksites() {
            var previous = worksites == null ? null : worksites[launchTarget.SelectedIndex];
            worksites = new List<Worksite> { DefaultWorksite() };
            worksites.AddRange(settings.Mods.Where(mod => mod.Category == "Maps")
                .OrderBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase)
                .Select(map => new Worksite(WorksiteKind.Custom, map.Name, map.Id, map)));
            if (!String.IsNullOrWhiteSpace(settings.MapRuntime))
                worksites.Add(new Worksite(WorksiteKind.Legacy, "Legacy map menu (0.1.4.7)"));
            int index = Math.Max(0, worksites.FindIndex(site => site.SameAs(previous)));
            launchTarget.SetChoices(worksites.Select(site => site.Name).ToArray(), index);
            return worksites[index];
        }

        string defaultMapStamp;
        Worksite defaultWorksite;

        Worksite DefaultWorksite() {
            var fallback = new Worksite(WorksiteKind.Stock, "Default map");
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
            return worksite.Kind == WorksiteKind.Legacy ? new List<Mod>() : SessionVehicles();
        }

        IEnumerable<Mod> AvailableDialMods() {
            return settings.Mods.Where(mod => mod.RuntimeRole == Store.ControlDialRole);
        }

        Mod DialFor(Worksite worksite) {
            return worksite.Kind == WorksiteKind.Legacy ? null :
                AvailableDialMods().FirstOrDefault(IsSessionSelected);
        }

        IEnumerable<Mod> AvailablePlacements(Worksite worksite) {
            if (String.IsNullOrEmpty(worksite.Slug)) return Enumerable.Empty<Mod>();
            return settings.Mods.Where(mod => mod.MapTarget == worksite.Slug)
                .OrderBy(mod => mod.Category, StringComparer.Ordinal).ThenBy(mod => mod.Name, StringComparer.CurrentCultureIgnoreCase);
        }

        bool IsSessionSelected(Mod mod) {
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
            if (names.Count == 0) names.Add("No mods selected");
            if (vehicles.Any(RequiresPto) && !vehicles.Contains(Pto())) names.Add("Groundwork PTO required");
            return names.ToArray();
        }

        static string Capability(string category) {
            switch (category) {
                case "Maps": return "Launch an enabled map in Steam 0.1.4.8 or open the legacy 0.1.4.7 map menu.";
                case "Vehicles": return "Enabled packages appear in the Machine Dealer on supported Steam builds.";
                case "Scripts / Tools": return "Run standalone tools and scripts on demand. Keep supporting assets in your collection.";
                case "Items": return "Enable packages that place stock items on a target map.";
                case "Production Facilities": return "Enable packages that place native trommels and conveyors on a target map.";
                case "Prefabs": return "Enable packages that place stock prefab assets on a target map.";
                default: return "Drop Groundwork packages or a package ZIP here, or choose Install from file.";
            }
        }
        void ShowCategory(string value) {
            category = value;
            foreach (var item in navigation) {
                item.Value.BackColor = item.Key == category ? Line : Sidebar;
                item.Value.ForeColor = item.Key == category ? Gold : Ink;
            }
            title.Text = value == "All mods" ? "Mod library" : value;
            subtitle.Text = Capability(value);
            RefreshRows();
        }
        void RefreshRows() {
            var last = Selected;
            string query = search.Text.Trim();
            int filter = libraryFilter.SelectedIndex;
            refreshing = true;
            grid.Rows.Clear();
            foreach (var mod in settings.Mods.Where(m => category == "All mods" || m.Category == category)
                    .Where(m => query.Length == 0 || m.Name.IndexOf(query, StringComparison.CurrentCultureIgnoreCase) >= 0 ||
                        m.Category.IndexOf(query, StringComparison.CurrentCultureIgnoreCase) >= 0)
                    .Where(m => filter == 0 || (filter == 1 && InGame(m) && m.Enabled) ||
                        (filter == 2 && InGame(m) && !m.Enabled) || (filter == 3 && !InGame(m)))
                    .OrderBy(m => m.Name, StringComparer.CurrentCultureIgnoreCase)) {
                int index = grid.Rows.Add(InGame(mod) ? (mod.Enabled ? CheckState.Checked : CheckState.Unchecked) :
                    CheckState.Indeterminate, mod.Name, mod.Category, InGame(mod) ? (mod.Enabled ? "Enabled" : "Disabled") :
                    RunnableTool(mod) ? "On demand" : "Stored");
                var row = grid.Rows[index];
                row.Tag = mod;
                row.Cells["name"].ToolTipText = mod.Name;
                row.Cells["category"].ToolTipText = mod.Category;
                row.Cells["status"].Style.ForeColor = mod.Enabled ? Green : Fade;
                if (last != null && last.Id == mod.Id && last.Category == mod.Category) grid.CurrentCell = row.Cells["name"];
            }
            if (grid.CurrentCell == null && grid.Rows.Count > 0) grid.CurrentCell = grid.Rows[0].Cells["name"];
            refreshing = false;
            resultCount.Text = grid.Rows.Count + (grid.Rows.Count == 1 ? " package" : " packages");
            emptyLibrary.Text = query.Length > 0 || filter != 0 ? "No packages match these filters." :
                "No packages in this category. Drop a package here or choose Install from file.";
            grid.Visible = grid.Rows.Count > 0;
            emptyLibrary.Visible = grid.Rows.Count == 0;
            ShowDetail();
        }
        void ShowDetail() {
            var mod = Selected;
            detailTitle.Text = mod == null ? "No package selected" : mod.Name;
            detailKind.Text = mod == null ? "Package details" : mod.Category;
            detailStatus.Text = mod == null ? "" : InGame(mod) ? (mod.Enabled ? "Enabled for launch" : "Disabled")
                : mod.Category == "Scripts / Tools" ? "On-demand tools and files" : "Library only";
            detailBody.Text = mod == null ? "" :
                mod.Id == "volvo-l120h" ? "Articulated wheel loader with a 9 mÂ³ bucket." :
                mod.Id == "uk-aggregate-tipper" ? "15.5 mÂ³ tipper trailer with staged PTO tipping." : Capability(mod.Category);
            if (mod != null && !String.IsNullOrEmpty(mod.MapTarget))
                detailBody.Text += "\r\n\r\nTarget map: " + mod.MapTarget;
            if (mod != null && mod.RuntimeRole == "aggregate-tipper-pto")
                detailBody.Text = "Required by the UK Aggregate Tipper. Enable it for shared vehicle sessions.";
            if (mod != null && mod.RuntimeRole == Store.ControlDialRole)
                detailBody.Text = "Refreshed dial icons, smoother highlights and steadier stick selection in Groundwork 0.1.4.8.";
            if (mod != null && (mod.Requires ?? new string[0]).Contains("groundwork-pto")) {
                var dependency = Pto();
                detailBody.Text += "\r\nRequires Groundwork PTO: " +
                    (dependency == null ? "missing" : dependency.Enabled ? "enabled" : "disabled");
            }
            UpdateImage(mod);
            toggle.Visible = mod != null && InGame(mod);
            toggle.Text = mod != null && mod.Enabled ? "Disable" : "Enable";
            bool runnable = mod != null && RunnableTool(mod);
            tool.Visible = mod != null;
            tool.Text = runnable ? (Path.GetExtension(mod.File).Equals(".exe", StringComparison.OrdinalIgnoreCase) ? "Run tool" : "Run script")
                : "Show file";
            var worksite = UpdateWorksites();
            var vehicles = VehiclesFor(worksite);
            bool legacy = worksite.Kind == WorksiteKind.Legacy;
            bool mapSession = UsesMapRuntime(worksite);
            bool plainStock = !legacy && !mapSession && vehicles.Count == 0;
            bool hasSoloSlot = !legacy;
            session.Enabled = !busy && (mapSession || legacy || vehicles.Count > 0 || DialFor(worksite) != null);
            onlinePlay.Enabled = !busy && !legacy;
            launch.Enabled = !busy;
            UseWaitCursor = busy;
            saveSlot.Visible = !mapSession && !legacy && !plainStock;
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
            librarySummary.Text = installed + " installed  Â·  " + active + " enabled  Â·  " + disabled +
                " disabled  Â·  " + (installed - active - disabled) + " tools / stored";
            issuesButton.Visible = issues.Count > 0;
            issuesButton.Text = issues.Count + (issues.Count == 1 ? " folder issue" : " folder issues");
            toggle.Enabled = tool.Enabled = import.Enabled = authorMod.Enabled = configure.Enabled =
                openMods.Enabled = refreshMods.Enabled = issuesButton.Enabled = githubMods.Enabled = !busy;
            uninstall.Enabled = !busy && mod != null;
        }
        Mod Pto() {
            return settings.Mods.FirstOrDefault(m => m.Id == "groundwork-pto" && m.RuntimeRole == "aggregate-tipper-pto");
        }
        bool UsesMapRuntime(Worksite worksite) {
            return worksite.Kind == WorksiteKind.Custom ||
                (worksite.Kind == WorksiteKind.Stock && AvailablePlacements(worksite).Any(IsSessionSelected));
        }

        IEnumerable<Mod> AvailableVehicles() {
            return settings.Mods.Where(mod => mod.Category == "Vehicles")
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
            string kind = mod.RuntimeRole == Store.ControlDialRole ? "Interface" :
                mod.RuntimeRole == "aggregate-tipper-pto" ? "Required tool" : mod.Category;
            return mod.Name + "  Â·  " + kind;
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
                footer.Text = "Install Groundwork PTO before enabling the UK Aggregate Tipper.";
                return;
            }
            if (!enable && mod == dependency && settings.Mods.Any(m => m.Enabled && RequiresPto(m))) {
                footer.Text = "Disable the UK Aggregate Tipper before disabling its PTO.";
                return;
            }
            bool previousDependency = dependency != null && dependency.Enabled;
            mod.Enabled = enable;
            if (enable && RequiresPto(mod)) dependency.Enabled = true;
            try { store.Save(settings); } catch (Exception error) {
                mod.Enabled = !enable;
                if (dependency != null && dependency != mod) dependency.Enabled = previousDependency;
                footer.Text = error.Message;
            }
            if (mod.RuntimeRole == Store.ControlDialRole) sessionSelections.Remove(Store.Key(mod));
            RefreshRows();
        }
        async Task RefreshLibrary(bool migrate) {
            if (busy) return;
            busy = true; footer.Text = "Checking the Mods folderâ€¦"; ShowDetail();
            try {
                issues = await Task.Run(() => store.RefreshLibrary(settings, migrate));
                store.Save(settings);
                footer.Text = store.ModsFolder(settings);
            } catch (Exception error) {
                footer.Text = "Could not refresh Mods. " + error.Message;
            } finally { busy = false; RefreshRows(); }
        }
        readonly HashSet<Control> packageDropTargets = new HashSet<Control>();
        void EnablePackageDrop(Control control) {
            if (!packageDropTargets.Add(control)) return;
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
                footer.Text = "Drop Groundwork packages or a ZIP containing them.";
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
            using (var picker = new OpenFileDialog { Title = "Import Groundwork mods", Multiselect = true, CheckFileExists = true,
                Filter = "Groundwork packages and ZIP bundles|*.gwsvehicle;*.groundwork-simulator-map;*.gwsmod;*.zip|All files|*.*", FilterIndex = 1 }) {
                if (picker.ShowDialog(this) != DialogResult.OK) return;
                paths = picker.FileNames;
            }
            await ImportFiles(paths, category);
        }
        async Task ImportFiles(string[] paths, string target) {
            busy = true; footer.Text = "Validating and copying packagesâ€¦"; ShowDetail();
            var previous = settings.Mods.ToList();
            var pending = settings.PendingImports;
            try {
                var errors = new List<string>();
                var entries = await Task.Run(() => {
                    var good = new List<Mod>();
                    foreach (string path in paths) {
                        if (!Path.GetExtension(path).Equals(".zip", StringComparison.OrdinalIgnoreCase)) {
                            try { good.Add(store.Import(path, target, settings)); }
                            catch (Exception error) { errors.Add(Path.GetFileName(path) + ": " + error.Message); }
                            continue;
                        }
                        string staging = Path.Combine(store.Home, "Import Staging", Guid.NewGuid().ToString("N"));
                        try {
                            Directory.CreateDirectory(staging);
                            var packages = store.StagePackageBundle(path, staging);
                            foreach (string package in packages) {
                                try { good.Add(store.Import(package, "All mods", settings)); }
                                catch (Exception error) {
                                    errors.Add(Path.GetFileName(path) + " / " + Path.GetFileName(package) + ": " + error.Message);
                                }
                            }
                        } catch (Exception error) {
                            errors.Add(Path.GetFileName(path) + ": " + error.Message);
                        } finally {
                            try {
                                if (Directory.Exists(staging)) {
                                    foreach (string file in Directory.GetFiles(staging)) File.Delete(file);
                                    Directory.Delete(staging);
                                }
                            } catch (Exception error) {
                                errors.Add(Path.GetFileName(path) + ": Could not remove temporary files. " + error.Message);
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
                footer.Text = entries.Count + " imported" + (errors.Count == 0 ? "." : " Â· " + errors.Count + " could not be imported.");
                if (errors.Count != 0) ShowMessages("Import results", errors);
                if (entries.Count != 0 && target != "All mods" && entries.All(m => m.Category == entries[0].Category))
                    category = entries[0].Category;
            } catch (Exception error) {
                settings.Mods = previous; settings.PendingImports = pending; footer.Text = error.Message;
            }
            finally { busy = false; ShowCategory(category); }
        }
        void ShowMessages(string heading, IEnumerable<string> messages) {
            using (var dialog = new Form { Text = heading, StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, Size = new Size(600, 330), Padding = new Padding(15),
                MinimizeBox = false, MaximizeBox = false }) {
                var textbox = new TextBox { Dock = DockStyle.Fill, Multiline = true, ScrollBars = ScrollBars.Vertical,
                    ReadOnly = true, BackColor = PanelColor, ForeColor = Ink, Text = String.Join("\r\n\r\n", messages) };
                var close = Action("Close"); close.Dock = DockStyle.Bottom;
                close.Click += delegate { dialog.Close(); };
                dialog.Controls.Add(textbox); dialog.Controls.Add(close); dialog.ShowDialog(this);
            }
        }
        void OpenSelected() {
            var mod = Selected;
            if (busy || mod == null) return;
            try {
                if (!File.Exists(mod.File)) throw new IOException("The package file is missing. Import it again.");
                string directory = Path.GetDirectoryName(mod.File);
                if (!RunnableTool(mod)) Process.Start("explorer.exe", "/select,\"" + mod.File + "\"");
                else if (Path.GetExtension(mod.File).Equals(".ps1", StringComparison.OrdinalIgnoreCase)) {
                    string pwsh = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "WindowsPowerShell", "v1.0", "powershell.exe");
                    Process.Start(new ProcessStartInfo(pwsh, "-NoProfile -File \"" + mod.File + "\"") {
                        WorkingDirectory = directory, UseShellExecute = false
                    });
                } else Process.Start(new ProcessStartInfo(mod.File) { WorkingDirectory = directory, UseShellExecute = true });
            } catch (Exception error) { footer.Text = error.Message; }
        }
        async Task Launch(bool online = false) {
            if (busy) return;
            var worksite = worksites[launchTarget.SelectedIndex];
            bool legacy = worksite.Kind == WorksiteKind.Legacy;
            if (online && legacy) return;
            var vehicles = VehiclesFor(worksite);
            var dial = DialFor(worksite);
            var maps = MapPackagesFor(worksite);
            var placements = maps.Where(mod => !String.IsNullOrEmpty(mod.MapTarget)).ToList();
            bool mapSession = UsesMapRuntime(worksite);
            var slotSelector = SlotSelector(worksite, vehicles);
            int slot = SelectedSoloSlot(slotSelector);
            string difficulty = (string)mapDifficulty.SelectedItem;
            string window = Store.WindowSize(sessionWindow.Text);
            if (window == null) {
                footer.Text = "Enter a window size such as 1920x1080 (1 to 16384 per dimension).";
                sessionWindow.Focus();
                return;
            }
            bool safe = sessionSafe.Checked;
            string options = " --window-size " + window + (safe ? " --safe-mode" : "");
            busy = true; footer.Text = "Preparing game filesâ€¦"; ShowDetail();
            try {
                if (vehicles.Any(RequiresPto) && !vehicles.Contains(Pto()))
                    throw new InvalidOperationException("Enable Groundwork PTO for the UK Aggregate Tipper.");
                var packages = maps.Concat(vehicles).ToList();
                if (dial != null) packages.Add(dial);
                if (packages.Any(mod => !File.Exists(mod.File)))
                    throw new IOException("A selected package is missing. Refresh the Mods folder before launching.");
                if (Process.GetProcesses().Any(process => process.MainWindowTitle == "Groundwork Simulator"))
                    throw new InvalidOperationException("Close Groundwork before starting another session.");
                bool manSession = vehicles.Any(mod => mod.RuntimeRole == "man-hooklift");
                bool vehicleSlot = !manSession && !online && !legacy && vehicles.Count > 0;
                if (!manSession && !online && !legacy && (slot < 0 || (slot == 0 && slotSelector != stockSlot)))
                    throw new InvalidOperationException("Choose a save slot before starting solo play.");
                var selectedSave = slot > 0 && loadedSlots != null ? loadedSlots[slot - 1] : null;
                bool preserveStockIdentity = worksite.Kind == WorksiteKind.Stock && (selectedSave == null ||
                    !selectedSave.Exists || selectedSave.Map == worksite.Name);
                string path = await Task.Run(() => legacy
                    ? store.PrepareMaps(settings, maps.Where(mod => mod.Category == "Maps").ToList(), placements)
                    : mapSession ? store.PrepareCurrentMap(settings, worksite.Map, placements, vehicles, dial, preserveStockIdentity)
                    : vehicles.Count > 0 ? store.PrepareVehicles(settings, vehicles, dial: dial) : Path.Combine(settings.Game, "game.exe"));
                if (dial != null) path = await Task.Run(() =>
                    store.PrepareControlDial(settings, path, dial, !mapSession && vehicles.Count == 0));
                if (online && !await ReviewOnlineSetup(path, packages)) {
                    footer.Text = "Online launch cancelled.";
                    return;
                }
                if (vehicleSlot && !store.CheckVehicleSave(slot, vehicles, path) && !ConfirmSavedMods(slot, vehicles)) {
                    footer.Text = "Launch cancelled.";
                    return;
                }
                string args = SessionArguments(legacy, !manSession && !online && slot > 0, slot, difficulty.ToLowerInvariant(), options);
                if (!legacy) store.InitialiseSessionSettings(path, mapSession, vehicles.Count > 0,
                    localVehicleProfile: vehicles.Any(vehicle => vehicle.Id == "volvo-ec530el" || vehicle.Id == "volvo-ec950el"));
                if (vehicleSlot) store.RecordVehicleSave(slot, vehicles, path);
                Process.Start(new ProcessStartInfo(path, args) { WorkingDirectory = Path.GetDirectoryName(path), UseShellExecute = false });
                footer.Text = online ? "Open Multiplayer (Beta) in Groundwork to host or join." :
                    legacy ? "Game started. Choose your map in New Game." :
                    manSession ? "MAN session started. Select your slot in Load Existing Game." :
                    slot == 0 ? "Opened the Groundwork menu." :
                    "Started " + worksite.Name + " in slot " + slot.ToString("00") + " at " + window + ".";
            } catch (Exception error) {
                footer.Text = error.Message; ShowMessages("Could not start Groundwork", new[] {error.Message});
            } finally { busy = false; ShowDetail(); }
        }

        static string SessionArguments(bool legacy, bool openSave, int slot, string difficulty, string options) {
            if (legacy) return "";
            return openSave ? "--no-menu --slot " + slot + " --difficulty " + difficulty + options : options.TrimStart();
        }

        async Task<bool> ReviewOnlineSetup(string executable, List<Mod> mods) {
            var names = mods.OrderBy(Store.Key, StringComparer.Ordinal).ToList();
            var setupCode = await Task.Run(() => Store.OnlineSetupCode(executable, names));
            bool manHooklift = mods.Any(mod => mod.RuntimeRole == "man-hooklift");
            using (var dialog = new Form { Text = "Online co-op", StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(566, 380), Padding = new Padding(20),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var layout = Stack(SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize, SizeType.Percent,
                    SizeType.AutoSize, SizeType.AutoSize);
                var heading = TextLabel(mods.Count == 0 ? "Play stock co-op" : "Test modded co-op", 17, Ink, FontStyle.Bold);
                heading.Margin = new Padding(0, 0, 0, 10);
                layout.Controls.Add(heading, 0, 0);
                var instructions = TextLabel("Host: open Multiplayer (Beta), choose Host Game and select your save slot. Share the lobby code.\r\n"
                    + "Guests: open Multiplayer (Beta), choose Join by Code and enter the lobby code."
                    + (manHooklift ? "\r\nMAN bulk cargo is disabled in multiplayer." : ""), 10, Ink);
                instructions.MaximumSize = new Size(514, 0);
                instructions.Margin = new Padding(0, 0, 0, 10);
                layout.Controls.Add(instructions, 0, 1);
                var setup = TextLabel(mods.Count == 0 ? "Setup code " + setupCode
                    : "Setup code " + setupCode + ". Share it separately from the lobby code. Mod sync is unverified.", 9, Fade);
                setup.MaximumSize = new Size(514, 0);
                setup.Margin = new Padding(0, 0, 0, 8);
                layout.Controls.Add(setup, 0, 2);
                var packages = new ListBox { Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink,
                    BorderStyle = BorderStyle.None, HorizontalScrollbar = true, AccessibleName = "Online setup packages" };
                packages.Items.AddRange(names.Count == 0 ? new[] { "Stock game" } : names.Select(DescribeMod).ToArray());
                layout.Controls.Add(packages, 0, 3);
                var join = Action("Open to join", true);
                if (mods.Count > 0) {
                    var hostCode = new TextBox { Width = 210, MaxLength = 40, BackColor = PanelColor,
                        ForeColor = Ink, AccessibleName = "Host setup code" };
                    var codeRow = Inline();
                    codeRow.Margin = new Padding(0, 10, 0, 0);
                    codeRow.Controls.Add(TextLabel("Host setup code", 9, Ink));
                    codeRow.Controls.Add(hostCode);
                    layout.Controls.Add(codeRow, 0, 4);
                    join.Enabled = false;
                    hostCode.TextChanged += delegate {
                        bool empty = String.IsNullOrWhiteSpace(hostCode.Text);
                        join.Enabled = Store.OnlineCodesMatch(setupCode, hostCode.Text);
                        hostCode.ForeColor = empty || join.Enabled ? Ink : Gold;
                        setup.Text = empty ? "Setup code " + setupCode + ". Mod sync is unverified."
                            : join.Enabled ? "Host setup matches. Use their lobby code in Groundwork."
                            : "Host setup differs. Match the game build, worksite and mod packages.";
                    };
                }
                var actions = Inline();
                actions.Margin = new Padding(0, 10, 0, 0);
                var play = Action(mods.Count == 0 ? "Open game menu" : "Open to host", true);
                play.DialogResult = DialogResult.OK;
                join.DialogResult = DialogResult.OK;
                var copy = Action("Copy setup code");
                copy.Click += delegate {
                    try { Clipboard.SetText(setupCode); copy.Text = "Copied"; }
                    catch (System.Runtime.InteropServices.ExternalException error) { setup.Text = error.Message; }
                };
                var cancel = Action("Cancel");
                cancel.DialogResult = DialogResult.Cancel;
                actions.Controls.Add(play);
                if (mods.Count > 0) actions.Controls.Add(join);
                actions.Controls.AddRange(new Control[] { copy, cancel });
                layout.Controls.Add(actions, 0, 5);
                dialog.Controls.Add(layout);
                if (mods.Count == 0) dialog.AcceptButton = play;
                dialog.CancelButton = cancel;
                return dialog.ShowDialog(this) == DialogResult.OK;
            }
        }
        bool ConfirmSavedMods(int slot, List<Mod> vehicles) {
            using (var dialog = new Form { Text = "Check saved mods", StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(535, 276), Padding = new Padding(17),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var fields = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown,
                    WrapContents = false, Margin = Padding.Empty };
                var warning = TextLabel("Slot " + slot + " predates mod tracking. Launch only if this list matches the save. " +
                    "A missing vehicle package can prevent a saved vehicle from loading.", 10, Ink);
                warning.MaximumSize = new Size(488, 0);
                fields.Controls.Add(warning);
                var list = new ListBox { Width = 488, Height = 120, BackColor = PanelColor, ForeColor = Ink,
                    AccessibleName = "Selected mods" };
                list.Items.AddRange(vehicles.Select(DescribeMod).ToArray());
                fields.Controls.Add(list);
                var buttons = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
                var cancel = Action("Cancel"); cancel.DialogResult = DialogResult.Cancel;
                var launchConfirmed = Action("Launch with these mods", true); launchConfirmed.DialogResult = DialogResult.OK;
                buttons.Controls.Add(cancel);
                buttons.Controls.Add(launchConfirmed);
                fields.Controls.Add(buttons); dialog.Controls.Add(fields);
                dialog.CancelButton = cancel; dialog.AcceptButton = cancel;
                return dialog.ShowDialog(this) == DialogResult.OK;
            }
        }
        void OpenSettings() {
            if (busy) return;
            using (var dialog = new Form { Text = "Launcher settings", StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, Size = new Size(735, 400), Padding = new Padding(20),
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var table = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 7, ColumnCount = 3 };
                table.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 160));
                table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                table.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 86));
                for (int i = 0; i < 4; i++) table.RowStyles.Add(new RowStyle(SizeType.Absolute, 39));
                table.RowStyles.Add(new RowStyle(SizeType.Absolute, 38));
                table.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
                table.RowStyles.Add(new RowStyle(SizeType.Absolute, 42));
                dialog.Controls.Add(table);
                var game = FolderField(table, 0, "Steam game folder", settings.Game, dialog);
                var map = FolderField(table, 1, "Legacy map copy (optional)", settings.MapRuntime, dialog);
                var size = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 145 };
                size.Items.AddRange(Store.Sizes); size.SelectedItem = Store.Sizes.Contains(settings.Window) ? settings.Window : Store.Sizes[1];
                var safe = new CheckBox { AutoSize = true, Checked = settings.Safe, Text = "Start vehicle sessions in safe mode" };
                table.Controls.Add(TextLabel("Game window size", 10, Ink), 0, 2); table.Controls.Add(size, 1, 2);
                table.Controls.Add(safe, 1, 3);
                var guide = TextLabel("Steam 0.1.4.8 runs maps directly. Add a 0.1.4.7 folder here to reopen legacy map saves.", 9, Ink);
                guide.MaximumSize = new Size(560, 0);
                table.Controls.Add(guide, 0, 4); table.SetColumnSpan(guide, 2);
                var setup = Action("Map setup"); table.Controls.Add(setup, 2, 4);
                var message = TextLabel("", 9, Gold); message.MaximumSize = new Size(600, 0);
                table.Controls.Add(message, 0, 5); table.SetColumnSpan(message, 3);
                setup.Click += delegate {
                    try {
                        Process.Start(new ProcessStartInfo(
                            "https://github.com/DA-AshleyJ/groundwork-mod-launcher/blob/main/docs/INSTALLING-MODS.md#map-game-folder-0147") {
                            UseShellExecute = true
                        });
                    } catch (Exception error) { message.Text = error.Message; }
                };
                var apply = Action("Save settings", true); table.Controls.Add(apply, 1, 6);
                apply.Click += async delegate {
                    try {
                        if (!File.Exists(Path.Combine(game.Text, "game.exe"))) throw new IOException("Select the Steam folder containing game.exe.");
                        string steamFolder = Path.GetFullPath(game.Text);
                        string mapFolder = map.Text.Trim();
                        if (mapFolder.Length > 0) {
                            mapFolder = Path.GetFullPath(mapFolder);
                            if (String.Equals(steamFolder.TrimEnd('\\'), mapFolder.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
                                throw new IOException("Choose a separate 0.1.4.7 folder for maps, outside your usual Steam game folder.");
                            if (!File.Exists(Path.Combine(mapFolder, "game.exe")) ||
                                !File.Exists(Path.Combine(mapFolder, "assets", "assets.pak")))
                                throw new IOException("Select the separate 0.1.4.7 folder containing game.exe and assets\\assets.pak.");
                        }
                        var next = new Settings { Game = steamFolder, MapRuntime = mapFolder,
                            Slot = settings.Slot, Window = (string)size.SelectedItem, Safe = safe.Checked,
                            Mods = settings.Mods, PendingImports = settings.PendingImports };
                        store.EnsureModsFolder(next);
                        bool changedGame = !String.Equals(store.ModsFolder(settings), store.ModsFolder(next),
                            StringComparison.OrdinalIgnoreCase);
                        bool defaultsChanged = next.Window != settings.Window || next.Safe != settings.Safe;
                        store.Save(next); settings = next;
                        if (defaultsChanged) {
                            sessionWindow.SelectedIndex = Array.IndexOf(Store.Sizes, next.Window);
                            sessionSafe.Checked = next.Safe;
                        }
                        if (changedGame) sessionSelections.Clear();
                        dialog.Close(); await RefreshLibrary(changedGame);
                    } catch (Exception error) { message.Text = error.Message; }
                };
                dialog.AcceptButton = apply; dialog.ShowDialog(this);
            }
        }
        static TextBox FolderField(TableLayoutPanel table, int row, string label, string value, Form owner) {
            var text = new TextBox { Text = value, Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink };
            var browse = Action("Browse");
            table.Controls.Add(TextLabel(label, 10, Ink), 0, row);
            table.Controls.Add(text, 1, row); table.Controls.Add(browse, 2, row);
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
        }
        [STAThread] static void Main(string[] args) {
            if (args.Length != 0 && (args[0] == "--placement-copy" || args[0] == "--prepare-placement-copy")) {
                try {
                    if (args.Length != 3)
                        throw new ArgumentException("Supply the fleet runtime executable and the numbered save to copy.");
                    int slot;
                    string executable = new Store().PrepareQuarryPlacementCopy(args[1], args[2], out slot);
                    if (args[0] == "--placement-copy") {
                        Process.Start(new ProcessStartInfo(executable,
                            "--no-menu --slot " + slot + " --difficulty easy --window-size 1280x800") {
                                WorkingDirectory = Path.GetDirectoryName(executable), UseShellExecute = false
                            });
                    }
                    Console.WriteLine(executable);
                } catch (Exception error) {
                    Console.Error.WriteLine(error.Message);
                    Environment.ExitCode = 1;
                }
                return;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (!FleetSetup.ApplyLauncherUpdate(args) && !FleetSetup.Start(args)) Application.Run(new Launcher());
        }
    }
}
