using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed class SaveSummary {
        public int Slot;
        public bool Exists;
        public DateTime LastSavedAt;
        public string Name, Map, MapPackage, Difficulty, PlayTime, LastSaved;
    }

    internal sealed partial class Store {
        static readonly Regex SaveEntry = new Regex(
            @"(?ms)^[ \t]*(?<slot>10|[1-9])\s*:\s*SaveSlotEntry\(\s*(?<body>.*?)^[ \t]*\),");
        static readonly Regex SaveField = new Regex(
            @"(?m)^[ \t]*(?<key>save_name|map_name|map_package|difficulty|saved_unix_millis|play_time_seconds):[ \t]*(?:""(?<text>(?:[^""\\]|\\.)*)""|Some\((?<word>[A-Za-z]+)\)|(?<number>[0-9]+))[ \t]*,");
        static readonly Regex RonEscape = new Regex(@"\\(?:u\{(?<cp>[0-9a-fA-F]{1,6})\}|(?<single>.))");

        static string ReadRonText(string value) {
            return RonEscape.Replace(value, m => {
                int cp;
                if (m.Groups["cp"].Success && Int32.TryParse(m.Groups["cp"].Value, NumberStyles.HexNumber,
                        CultureInfo.InvariantCulture, out cp) && cp <= 0x10ffff && (cp < 0xd800 || cp > 0xdfff))
                    return Char.ConvertFromUtf32(cp);
                string letter = m.Groups["single"].Value;
                return letter == "r" || letter == "n" || letter == "t" ? " " : letter;
            });
        }

        public string PreviewSaveProfile(Settings settings, bool legacy, bool stagedMap, Mod map,
                List<Mod> placements, List<Mod> vehicles) {
            if (legacy) return "groundwork-map-mods0";
            string source = stagedMap || vehicles.Count > 0
                ? CompatibleGame(settings, allowSteam01410: true) : null;
            bool steam01410 = source != null && Hash(Path.Combine(source, "game.exe")) == Steam01410;
            return ResolveSaveProfile(source,steam01410,stagedMap,map,placements,vehicles);
        }

        string SteamFleetProfile(IEnumerable<Mod> vehicles) {
            var args = new List<string> {"--project", Project, "--save-profile-only", "--steam-01410-fleet-profile", "--"};
            args.AddRange(vehicles.Select(mod => mod.Id));
            return Installation.SaveProfile(CallBuilder(args.ToArray()));
        }

        private string ResolveSaveProfile(string source, bool steam01410, bool stagedMap, Mod map,
                List<Mod> placements, List<Mod> vehicles, bool previousMap = false) {
            string profile = null;
            if (stagedMap) {
                string stock = Path.Combine(source, "assets", "maps", "main-map.groundwork-simulator-map");
                string selected = map == null ? stock : map.File;
                string slug = MapPlacements.Slug(selected);
                var overlays = placements.Where(p => p.MapTarget == slug)
                    .OrderBy(p => p.Category, StringComparer.Ordinal).ThenBy(p => p.Id, StringComparer.Ordinal);
                profile = MapSaveProfile(stock, selected, overlays, vehicles, steam01410, previousMap);
            }
            if (vehicles.Count == 0) return profile ?? "groundwork-simulator";
            if (steam01410) return profile ?? SteamFleetProfile(vehicles);
            var args = new List<string> {"--project", Project, "--save-profile-only"};
            if (profile != null) args.AddRange(new[] {"--profile", profile});
            if (vehicles.Any(mod => mod.RuntimeRole == "aggregate-tipper")) args.Add("--has-tipper");
            if (vehicles.Any(mod => mod.RuntimeRole == "man-hooklift")) args.Add("--has-man");
            args.Add("--");
            args.AddRange(vehicles.Where(mod => mod.Category == "Vehicles" &&
                mod.RuntimeRole != "aggregate-tipper" && mod.RuntimeRole != "man-hooklift")
                .Select(mod => mod.Id));
            return CallBuilder(args.ToArray());
        }

        public List<SaveSummary> ReadSaveSlots(string profile) {
            if (!Regex.IsMatch(profile, @"\A(?:groundwork-(?:simulator|map-mods0|mix-test0|tipper-v1|mods-test)|gws-map-[0-9a-f]{12})\z"))
                throw new InvalidDataException("The session has an invalid save profile.");
            string folder = Path.Combine(saves, profile, profile, "data", "saves", "slots");
            string index = Path.Combine(folder, "slots.ron");
            var metadata = new Dictionary<int, Dictionary<string, string>>();
            if (File.Exists(index)) {
                using (var stream = new FileStream(index, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var reader = new StreamReader(stream)) {
                    var buffer = new char[131073];
                    int length = reader.ReadBlock(buffer, 0, buffer.Length);
                    if (length < buffer.Length) {
                        foreach (Match entry in SaveEntry.Matches(new string(buffer, 0, length))) {
                            var fields = new Dictionary<string, string>(StringComparer.Ordinal);
                            foreach (Match field in SaveField.Matches(entry.Groups["body"].Value)) {
                                var text = field.Groups["text"];
                                var word = field.Groups["word"];
                                fields[field.Groups["key"].Value] = text.Success ? ReadRonText(text.Value) :
                                    word.Success ? word.Value : field.Groups["number"].Value;
                            }
                            metadata[Int32.Parse(entry.Groups["slot"].Value, CultureInfo.InvariantCulture)] = fields;
                        }
                    }
                }
            }
            var slots = new List<SaveSummary>();
            for (int slot = 1; slot <= 10; slot++) {
                string path = Path.Combine(folder, "slot-" + slot.ToString("00") + ".groundwork-simulator");
                var save = new FileInfo(path);
                var row = new SaveSummary { Slot = slot, Exists = save.Exists };
                if (row.Exists) {
                    Dictionary<string, string> fields;
                    if (!metadata.TryGetValue(slot, out fields)) fields = new Dictionary<string, string>();
                    row.Map = ReadSaveField(fields, "map_name");
                    row.MapPackage = ReadSaveField(fields, "map_package");
                    row.Name = ReadSaveField(fields, "save_name");
                    if (String.IsNullOrWhiteSpace(row.Name))
                        row.Name = String.IsNullOrWhiteSpace(row.Map) ? "Save " + slot.ToString("00") : row.Map;
                    row.Difficulty = ReadSaveField(fields, "difficulty");
                    long seconds = SaveNumber(fields, "play_time_seconds");
                    if (seconds >= 0)
                        row.PlayTime = seconds >= 3600 ? (seconds / 3600) + "h " + (seconds / 60 % 60) + "m" :
                            seconds >= 60 ? (seconds / 60) + "m" : seconds + "s";
                    long time = SaveNumber(fields, "saved_unix_millis");
                    row.LastSavedAt = time >= 0 && time <= 253402300799999
                        ? new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddMilliseconds(time) : save.LastWriteTimeUtc;
                    row.LastSaved = row.LastSavedAt.ToLocalTime().ToString("d MMM yyyy, HH:mm", CultureInfo.GetCultureInfo("en-GB"));
                }
                slots.Add(row);
            }
            return slots;
        }

        internal static void CopyVehicleSlot(string previousFolder, int sourceSlot, string destinationFolder,
                int destinationSlot, Dictionary<string,string> before, Dictionary<string,string> after, string stockMap,
                string sessionMap = null) {
            CopyVehicleSlotCore(previousFolder, sourceSlot, destinationFolder, destinationSlot,
                before, after, stockMap, sessionMap, null, null);
        }

        static void CopyVehicleSlotCore(string previousFolder, int sourceSlot, string destinationFolder,
                int destinationSlot, Dictionary<string,string> before, Dictionary<string,string> after, string stockMap,
                string sessionMap, string removedKey, Action<string,string> transform, bool preserveCargo = false) {
            if (sourceSlot < 1 || sourceSlot > 10 || destinationSlot < 1 || destinationSlot > 10 ||
                    String.Equals(Path.GetFullPath(previousFolder), Path.GetFullPath(destinationFolder), StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Choose separate source and destination profiles.");
            if (removedKey == null && before.Keys.Any(key => !after.ContainsKey(key)))
                throw new InvalidDataException("The destination must keep every previous vehicle mod.");
            if (removedKey != null && (!before.ContainsKey(removedKey) ||
                    !new HashSet<string>(before.Keys.Where(key => key != removedKey)).SetEquals(after.Keys)))
                throw new InvalidDataException("This copy must keep every other package from the selected save.");
            string oldName = "slot-" + sourceSlot.ToString("00");
            string newName = "slot-" + destinationSlot.ToString("00");
            string extension = ".groundwork-simulator";
            string source = Path.Combine(previousFolder, oldName + extension);
            string target = Path.Combine(destinationFolder, newName + extension);
            string receipt = target + ".launcher-mods.json";
            var json = new System.Web.Script.Serialization.JavaScriptSerializer();
            string sourceReceipt = source + ".launcher-mods.json";
            if (before.Count != 0 || File.Exists(sourceReceipt)) {
                if (!File.Exists(sourceReceipt)) throw new IOException("The previous save has no launcher mod record.");
                var recorded = json.Deserialize<Dictionary<string,string>>(File.ReadAllText(sourceReceipt));
                if (recorded == null || !new HashSet<string>(before.Keys).SetEquals(recorded.Keys))
                    throw new IOException("The previous save requires a different mod selection.");
            }
            string oldIndex = File.ReadAllText(Path.Combine(previousFolder, "slots.ron"));
            var entry = SaveEntry.Matches(oldIndex).Cast<Match>().SingleOrDefault(
                m => m.Groups["slot"].Value == sourceSlot.ToString(CultureInfo.InvariantCulture));
            if (entry == null) throw new IOException("Groundwork has no index entry for this save.");
            if (stockMap != null) {
                var path = Regex.Match(entry.Value, @"(?m)^\s*map_package:\s*""(?<path>(?:[^""\\]|\\.)*)"",");
                string recordedMap = path.Success ? ReadRonText(path.Groups["path"].Value) : "";
                if (!File.Exists(recordedMap) || !SameSaveMap(Hash(recordedMap), Hash(stockMap)))
                    throw new IOException("This save uses a different map. Select its matching worksite first.");
            }
            var number = entry.Groups["slot"];
            string newEntry = entry.Value.Remove(number.Index-entry.Index,number.Length)
                .Insert(number.Index-entry.Index,destinationSlot.ToString(CultureInfo.InvariantCulture));
            if (sessionMap != null) {
                var map = Regex.Match(newEntry, @"(?m)^\s*map_package:\s*""(?<path>(?:[^""\\]|\\.)*)""").Groups["path"];
                if (!map.Success || !File.Exists(sessionMap)) throw new IOException("The session map could not be located.");
                string escaped = sessionMap.Replace("\\", "\\\\").Replace("\"", "\\\"");
                newEntry = newEntry.Remove(map.Index, map.Length).Insert(map.Index, escaped);
            }
            Directory.CreateDirectory(destinationFolder);
            string index = Path.Combine(destinationFolder, "slots.ron");
            string lockName = Path.Combine(destinationFolder, ".launcher-save-copy.lock");
            using (var guard = new FileStream(lockName, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None,
                                              4096, FileOptions.DeleteOnClose)) {
                if (File.Exists(target) || File.Exists(receipt) || File.Exists(Path.Combine(destinationFolder,newName+".previous"+extension)) ||
                        Directory.EnumerateFiles(destinationFolder,newName+extension+".tipper-cargo-*.dat").Any())
                    throw new IOException("The destination slot is occupied. Choose an empty slot.");
                bool hadIndex = File.Exists(index);
                string original = hadIndex ? File.ReadAllText(index) : "SaveSlotIndex(\n    version: 1,\n    entries: {\n    },\n)\n";
                if (SaveEntry.Matches(original).Cast<Match>().Any(m=>m.Groups["slot"].Value == destinationSlot.ToString()))
                    throw new IOException("The destination already has a save index entry.");
                var header = Regex.Match(original, @"(?m)^\s*entries:\s*\{");
                if (!header.Success) throw new IOException("The destination save index could not be read.");
                string stage = Path.Combine(destinationFolder, ".copy-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(stage);
                string stagedSave = Path.Combine(stage,"save"), stagedIndex = Path.Combine(stage,"index");
                bool movedSave = false, movedReceipt = false;
                var movedCargo = new List<string>();
                try {
                    using (var input = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read)) {
                        if (input.Length == 0) throw new IOException("The source save is empty.");
                        if (transform != null) transform(source, stagedSave);
                        else using (var output = new FileStream(stagedSave, FileMode.CreateNew)) input.CopyTo(output);
                    }
                    File.WriteAllText(stagedIndex, original.Insert(header.Index+header.Length,"\n"+newEntry), new System.Text.UTF8Encoding(false));
                    string stagedReceipt = Path.Combine(stage,"receipt");
                    File.WriteAllText(stagedReceipt,json.Serialize(after), new System.Text.UTF8Encoding(false));
                    var cargoFiles = Directory.GetFiles(previousFolder, oldName + extension + ".tipper-cargo-*.dat");
                    string oldCargoHash = null, newCargoHash = null;
                    if (transform != null && cargoFiles.Length != 0) {
                        string sourceHash = Hash(source);
                        if (cargoFiles.Any(file => file.EndsWith(sourceHash + ".dat", StringComparison.OrdinalIgnoreCase))) {
                            string updatedHash = Hash(stagedSave);
                            if (updatedHash != sourceHash) {
                                if (!preserveCargo)
                                    throw new IOException("This checkpoint has an active companion cargo file. The original was kept.");
                                oldCargoHash = sourceHash;
                                newCargoHash = updatedHash;
                            }
                        }
                    }
                    for (int i = 0; i < cargoFiles.Length; i++)
                        File.Copy(cargoFiles[i], Path.Combine(stage, "cargo-" + i.ToString(CultureInfo.InvariantCulture)));
                    if (hadIndex && original != File.ReadAllText(index)) throw new IOException("The destination changed during the copy.");
                    for (int i = 0; i < cargoFiles.Length; i++) {
                        string name = newName + Path.GetFileName(cargoFiles[i]).Substring(oldName.Length);
                        if (oldCargoHash != null && name.EndsWith(oldCargoHash + ".dat", StringComparison.OrdinalIgnoreCase))
                            name = name.Substring(0, name.Length - oldCargoHash.Length - 4) + newCargoHash + ".dat";
                        string destination = Path.Combine(destinationFolder, name);
                        File.Move(Path.Combine(stage, "cargo-" + i.ToString(CultureInfo.InvariantCulture)), destination);
                        movedCargo.Add(destination);
                    }
                    File.Move(stagedSave,target); movedSave = true;
                    File.Move(stagedReceipt,receipt); movedReceipt = true;
                    if (hadIndex) File.Replace(stagedIndex,index,null);
                    else File.Move(stagedIndex,index);
                } catch {
                    if (movedReceipt) File.Delete(receipt);
                    if (movedSave) File.Delete(target);
                    foreach (string cargo in movedCargo) File.Delete(cargo);
                    throw;
                } finally {
                    foreach (string file in Directory.GetFiles(stage)) File.Delete(file);
                    Directory.Delete(stage);
                }
            }
        }

        internal static bool CanRemoveFromSave(Mod mod) {
            return mod.Category == "Vehicles" && (mod.Id == "volvo-l120h" ||
                mod.Id == "volvo-ec530el" || mod.Id == "scania-xt-6x4");
        }

        internal int CopyWithoutVehicleMod(Settings settings, Mod map, List<Mod> placements, bool staged,
                List<Mod> vehicles, Mod dial, int sourceSlot, Mod target) {
            if (!CanRemoveFromSave(target) || !vehicles.Any(mod => Key(mod) == Key(target)))
                throw new InvalidDataException("Select a supported vehicle mod used in this save.");
            var game = CompatibleGame(settings, allowSteam01410: true);
            if (Hash(Path.Combine(game,"game.exe")) != Steam01410)
                throw new InvalidDataException("Removing a vehicle from a copy requires Steam Groundwork 0.1.4.10.");

            var reduced = vehicles.Where(mod => Key(mod) != Key(target)).ToList();
            string before = PreviewSaveProfile(settings, false, staged, map, placements, vehicles);
            string after = PreviewSaveProfile(settings, false, staged, map, placements, reduced);
            var empty = ReadSaveSlots(after).FirstOrDefault(row => !row.Exists);
            if (empty == null) throw new IOException("There is no empty slot for this mod selection.");
            string sourceFolder = Path.Combine(saves,before,before,"data","saves","slots");
            string destinationFolder = Path.Combine(saves,after,after,"data","saves","slots");
            string stockMap = Path.Combine(game,"assets","maps","main-map.groundwork-simulator-map");
            string sessionMap = stockMap;
            if (staged) {
                string runtime = PrepareCurrentMap(settings,map,placements,reduced,dial,preserveStockIdentity: map == null);
                sessionMap = Path.Combine(Path.GetDirectoryName(runtime),"assets","maps","main-map.groundwork-simulator-map");
            }
            CopyVehicleSlotCore(sourceFolder,sourceSlot,destinationFolder,empty.Slot,VehicleSelection(vehicles),
                VehicleSelection(reduced),staged ? null : stockMap,sessionMap,Key(target),
                (source,copy) => CallBuilder("--project",Project,"--copy-without-vehicle-mod",source,copy,target.Id));
            return empty.Slot;
        }

        internal string BackupSave(string profile, int slot) {
            var save = ReadSaveSlots(profile).SingleOrDefault(row => row.Slot == slot && row.Exists);
            if (save == null) throw new FileNotFoundException("Choose an existing save to back up.");
            string folder = Path.Combine(saves, profile, profile, "data", "saves", "slots");
            string prefix = "slot-" + slot.ToString("00") + ".";
            string backups = Path.Combine(Home, "Save Backups");
            string snapshot = DateTime.Now.ToString("yyyy-MM-dd_HH-mm-ss-fff", CultureInfo.InvariantCulture) +
                "_" + profile + "_" + prefix.TrimEnd('.');
            string pending = Path.Combine(backups, "." + Guid.NewGuid().ToString("N"));
            string target = Path.Combine(backups, snapshot);
            Directory.CreateDirectory(pending);
            try {
                foreach (string file in Directory.EnumerateFiles(folder, prefix + "*"))
                    File.Copy(file, Path.Combine(pending, Path.GetFileName(file)));
                if (!File.Exists(Path.Combine(pending, prefix + "groundwork-simulator")))
                    throw new FileNotFoundException("The save disappeared during backup.");
                string index = Path.Combine(folder, "slots.ron");
                if (File.Exists(index)) File.Copy(index, Path.Combine(pending, "slots.ron"));
                Directory.Move(pending, target);
            } finally { if (Directory.Exists(pending)) Directory.Delete(pending, true); }
            return target;
        }

        internal sealed class CopySource {
            public SaveSummary Save;
            public string Profile, Folder, Destination, StockMap, WorksiteUpgrade;
            public Dictionary<string,string> Previous;
            public override string ToString() {
                string owners = Previous.Count == 0 ? "No vehicle mods" : String.Join(", ", Previous.Values.OrderBy(s => s));
                return "Slot " + Save.Slot.ToString("00") + " · " + Save.Name + " · " + owners + " · " + Save.LastSaved;
            }
        }

        internal List<CopySource> FindVehicleSaveSources(Settings config, Mod map, List<Mod> placements,
                bool staged, List<Mod> vehicles) {
            string game = CompatibleGame(config, allowSteam01410:true);
            bool fixedDealerIds = Hash(Path.Combine(game, "game.exe")) == Steam01410;
            var enabled = vehicles.ToDictionary(Key, StringComparer.Ordinal);
            var profiles = new Dictionary<string,string>(StringComparer.Ordinal);
            bool previousMapAvailable = fixedDealerIds && staged && placements.Count == 0 && HasPreviousMapVersion(map);
            Func<List<Mod>,bool,string> profileFor = (parts, previousMap) => {
                string key = (previousMap ? "previous\n" : "") + String.Join("\n", parts.Select(Key).OrderBy(k => k,StringComparer.Ordinal));
                string profile;
                if (!profiles.TryGetValue(key,out profile)) {
                    profile = ResolveSaveProfile(game,fixedDealerIds,staged,map,placements,parts,previousMap);
                    profiles.Add(key,profile);
                }
                return profile;
            };
            string target = profileFor(vehicles, false);
            var baseProfiles = new HashSet<string>(StringComparer.Ordinal) { profileFor(new List<Mod>(), false) };
            if (previousMapAvailable) baseProfiles.Add(profileFor(new List<Mod>(), true));
            string targetFolder = Path.Combine(saves,target,target,"data","saves","slots");
            var choices = new List<CopySource>();
            string mapPath = map == null ? Path.Combine(game,"assets","maps","main-map.groundwork-simulator-map") : map.File;
            var mapHashes = new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
            Func<string,string> mapHash = path => {
                string value;
                if (!mapHashes.TryGetValue(path, out value)) mapHashes[path] = value = Hash(path);
                return value;
            };
            foreach (string root in Directory.EnumerateDirectories(saves)) {
                string profile = Path.GetFileName(root);
                if (profile == target || !Regex.IsMatch(profile, @"\A(?:gws-map-[0-9a-f]{12}|groundwork-simulator)\z")) continue;
                bool stock = profile == "groundwork-simulator";
                if (stock && placements.Count != 0 && (!fixedDealerIds || map != null)) continue;
                if (!stock && !baseProfiles.Contains(profile) && !fixedDealerIds) continue;
                string folder = Path.Combine(root,profile,"data","saves","slots");
                if (!File.Exists(Path.Combine(folder,"slots.ron"))) continue;
                foreach (var row in ReadSaveSlots(profile).Where(s => s.Exists)) {
                    string receipt = Path.Combine(folder,"slot-"+row.Slot.ToString("00")+".groundwork-simulator.launcher-mods.json");
                    var before = new Dictionary<string,string>();
                    bool previousMap = previousMapAvailable && profile == profileFor(new List<Mod>(), true);
                    if (File.Exists(receipt)) {
                        try { before = Json.Deserialize<Dictionary<string,string>>(File.ReadAllText(receipt)); }
                        catch (ArgumentException) { continue; }
                        catch (InvalidOperationException) { continue; }
                        if (before == null || before.Count == 0 ||
                                before.Keys.Any(k => !enabled.ContainsKey(k))) continue;
                        if (!fixedDealerIds) continue;
                        var previousVehicles = before.Keys.Select(k => enabled[k]).ToList();
                        previousMap = previousMapAvailable && profile == profileFor(previousVehicles, true);
                        if (!previousMap && previousMapAvailable && !String.IsNullOrEmpty(row.MapPackage) &&
                                Path.IsPathRooted(row.MapPackage) && File.Exists(row.MapPackage))
                            previousMap = mapHash(row.MapPackage) == PreviousHighFell;
                        if (profile != profileFor(previousVehicles, false) &&
                                !previousMap &&
                                (map != null || placements.Count == 0 ||
                                profile != ResolveSaveProfile(game, true, false, null, new List<Mod>(), previousVehicles))) continue;
                    } else if (!stock && !baseProfiles.Contains(profile)) continue;
                    if (stock && (String.IsNullOrEmpty(row.MapPackage) || !Path.IsPathRooted(row.MapPackage) ||
                            !File.Exists(row.MapPackage) || !SameSaveMap(mapHash(row.MapPackage), mapHash(mapPath)))) continue;
                    if (stock && previousMapAvailable && mapHash(row.MapPackage) == PreviousHighFell) previousMap = true;
                    choices.Add(new CopySource {Save=row, Profile=profile, Folder=folder, Destination=targetFolder,
                        Previous=before, StockMap=stock ? mapPath : null, WorksiteUpgrade=previousMap ? mapPath : null});
                }
            }
            return choices.OrderByDescending(c => c.Save.LastSavedAt).ToList();
        }

        internal void CopyVehicleSave(CopySource source, int slot, List<Mod> vehicles, string sessionMap) {
            BackupSave(source.Profile, source.Save.Slot);
            if (source.WorksiteUpgrade != null) {
                CopyVehicleSlotCore(source.Folder, source.Save.Slot, source.Destination, slot, source.Previous,
                    VehicleSelection(vehicles), source.StockMap, sessionMap, null,
                    (original, copy) => CallBuilder("--project", Project, "--copy-high-fell-update", original, copy,
                        source.WorksiteUpgrade), preserveCargo: true);
                return;
            }
            CopyVehicleSlot(source.Folder,source.Save.Slot,source.Destination,slot,source.Previous,
                            VehicleSelection(vehicles),source.StockMap,sessionMap);
        }

        static string ReadSaveField(Dictionary<string, string> fields, string name) {
            string value;
            return fields.TryGetValue(name, out value) ? value : "";
        }

        static long SaveNumber(Dictionary<string, string> fields, string name) {
            long result;
            return Int64.TryParse(ReadSaveField(fields, name), NumberStyles.None, CultureInfo.InvariantCulture, out result)
                ? result : -1;
        }
    }

    internal sealed partial class Launcher {
        string savePreviewKey;
        int savePreviewVersion;
        bool loadingSaveLabels;
        Task<List<SaveSummary>> savePreview;
        List<SaveSummary> loadedSlots;

        LauncherSelector SlotSelector(Worksite site, List<Mod> vehicles) {
            if (site.Kind == WorksiteKind.Legacy) return null;
            return UsesMapRuntime(site) ? mapSlot : vehicles.Count > 0 ? saveSlot : stockSlot;
        }

        int SelectedSoloSlot(LauncherSelector selector) {
            if (selector == null || selector.SelectedIndex < 0) return -1;
            return selector == stockSlot ? selector.SelectedIndex : selector.SelectedIndex + 1;
        }

        void PreloadSaves(bool refresh = false) {
            if (!IsHandleCreated || IsDisposed) return;
            var site = worksites[launchTarget.SelectedIndex];
            var vehicles = VehiclesFor(site);
            var placements = MapPackagesFor(site).Where(mod => !String.IsNullOrEmpty(mod.MapTarget)).ToList();
            bool legacy = site.Kind == WorksiteKind.Legacy, staged = UsesMapRuntime(site);
            var config = settings;
            var files = new[] {site.Map}.Concat(placements).Concat(vehicles).Where(mod => mod != null)
                .OrderBy(Store.Key, StringComparer.Ordinal)
                .Select(mod => Store.Key(mod) + "|" + mod.File + "|" + mod.LastWriteUtcTicks + "|" + mod.FileLength);
            string key = String.Join("\n", new[] {site.Kind.ToString(), staged.ToString(), config.Game}.Concat(files));
            bool changed = savePreview == null || key != savePreviewKey;
            if (!changed && (!refresh || !savePreview.IsCompleted)) return;
            savePreviewKey = key;
            int version = ++savePreviewVersion;
            if (changed) {
                loadingSaveLabels = true;
                loadedSlots = null;
                UpdateSaveSlotLabels();
                UpdateSelectedSaveDetails();
                RenderRecentSaves(null, "Reading saves…");
            }
            savePreview = LoadSessionSaves(config, site, legacy, staged, placements, vehicles, version);
            ApplySavePreview(savePreview, version);
        }

        async Task<List<SaveSummary>> LoadSessionSaves(Settings config, Worksite site, bool legacy, bool staged,
                List<Mod> placements, List<Mod> vehicles, int version) {
            await Task.Delay(140);
            if (version != savePreviewVersion) return null;
            return await Task.Run(() => store.ReadSaveSlots(store.PreviewSaveProfile(config, legacy, staged,
                site.Map, placements, vehicles)));
        }

        async void ApplySavePreview(Task<List<SaveSummary>> request, int version) {
            try {
                var rows = await request;
                if (IsDisposed || version != savePreviewVersion || rows == null) return;
                loadedSlots = rows;
                loadingSaveLabels = false;
                UpdateSaveSlotLabels();
                UpdateSelectedSaveDetails();
                RenderRecentSaves(rows, "No saves for this setup.");
            } catch (Exception) {
                if (!IsDisposed && version == savePreviewVersion && loadedSlots == null) {
                    loadingSaveLabels = false;
                    UpdateSaveSlotLabels();
                    UpdateSelectedSaveDetails();
                    RenderRecentSaves(null, "Save details unavailable.");
                }
            }
        }

        void UpdateSaveSlotLabels() {
            // Slot numbers stay selectable while their descriptions load. Disabling a
            // focused WinForms control moves focus to the next editor automatically.
            var rows = loadedSlots == null ? Enumerable.Range(1, 10).Select(slot => "Slot " + slot.ToString("00")).ToArray() :
                loadedSlots.Select(row => SlotLabel(row) + (row.Exists ? row.Name + " · " + SaveTiming(row) : "Empty")).ToArray();
            foreach (var selector in new[] {saveSlot, mapSlot, stockSlot}) {
                if (selector.DroppedDown) continue;
                var choices = selector == stockSlot ? new[] {"Game menu"}.Concat(rows).ToArray() : rows;
                selector.SetChoices(choices, Math.Max(selector.SelectedIndex, 0));
                int preferred = choices.Max(choice => TextRenderer.MeasureText(choice, selector.Font).Width) + 45;
                selector.DropDownWidth = Math.Min(Screen.FromControl(this).WorkingArea.Width - 30,
                    Math.Max(selector.Width, preferred));
            }
        }

        static string SlotLabel(SaveSummary row) {
            return "Slot " + row.Slot.ToString("00") + " · ";
        }

        static string SaveTiming(SaveSummary row) {
            return "Saved " + row.LastSaved + "  ·  " +
                (String.IsNullOrEmpty(row.PlayTime) ? "Playtime unavailable" : row.PlayTime + " played");
        }

        void UpdateSelectedSaveDetails() {
            if (worksites == null || sessionHint == null) return;
            var site = worksites[launchTarget.SelectedIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            int slot = SelectedSoloSlot(selector);
            if (launch != null)
                launch.Text = site.Kind == WorksiteKind.Legacy ? "Open map menu" : slot == 0 ? "Open game menu" : "Play solo";
            var row = loadedSlots != null && slot > 0 ? loadedSlots[slot - 1] : null;
            bool existing = row != null && row.Exists;
            launchSummary.Text = busy ? "Preparing session…" : site.Name +
                (slot > 0 ? "   /   Slot " + slot.ToString("00") : "   /   Game menu");
            recentSaves.Invalidate(true);
            bool placementVariant = AvailablePlacements(site).Any(IsSessionSelected);
            int savedDifficulty = existing ? Array.IndexOf(Difficulties, row.Difficulty) : -1;
            int newDifficulty = UsesMapRuntime(site) ? worksiteDifficulty : stockDifficulty;
            bool canChooseDifficulty = slot > 0 && !existing && !loadingSaveLabels;
            // A refreshed save can lock Difficulty while it owns the keyboard.
            // Return to the owning slot before WinForms auto-tabs into Window size.
            if (!canChooseDifficulty && mapDifficulty.ContainsFocus && selector != null && selector.CanFocus) {
                if (mapDifficulty.DroppedDown) mapDifficulty.DroppedDown = false;
                selector.Focus();
            }
            mapDifficulty.SetChoices(Difficulties, savedDifficulty >= 0 ? savedDifficulty : newDifficulty);
            mapDifficulty.Enabled = canChooseDifficulty;
            sessionHint.Text = loadingSaveLabels ? "Reading saves…" :
                site.Kind == WorksiteKind.Legacy ? "Choose a map in Groundwork." :
                slot == 0 ? "Game menu opens Groundwork without choosing a save." :
                !existing && site.Kind == WorksiteKind.Stock && (placementVariant || selector == saveSlot)
                    ? "Open Your saves to use an existing MAIN MAP v2 save with these mods." :
                existing ? "Last saved " + row.LastSaved + (String.IsNullOrEmpty(row.PlayTime) ? "" : "  ·  " + row.PlayTime + " played") :
                "Play solo opens this slot. Online co-op opens the game menu.";
        }

        void RenderRecentSaves(List<SaveSummary> rows, string emptyMessage) {
            recentSaves.SuspendLayout();
            while (recentSaves.Controls.Count > 0) recentSaves.Controls[0].Dispose();
            var latest = (rows ?? new List<SaveSummary>()).Where(row => row.Exists)
                .OrderByDescending(row => row.LastSavedAt).ThenBy(row => row.Slot).Take(2).ToList();
            if (latest.Count == 0) {
                var hint = TextLabel(emptyMessage, 9, Fade);
                hint.Margin = new Padding(0, 6, 0, 0);
                recentSaves.Controls.Add(hint, 0, 0);
            }
            var site = worksites[launchTarget.SelectedIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            for (int index = 0; index < latest.Count; index++) {
                var row = latest[index];
                var button = new SaveButton { Save = row, Separator = index > 0,
                    IsCurrent = () => selector != null && SelectedSoloSlot(selector) == row.Slot,
                    AccessibleName = SlotLabel(row) + row.Name + " " + SaveTiming(row),
                    Cursor = Cursors.Hand, FlatStyle = FlatStyle.Flat, Dock = DockStyle.Fill };
                button.TextAlign = ContentAlignment.MiddleLeft;
                button.Margin = new Padding(0, 0, 0, 3);
                button.Enabled = selector != null;
                button.Click += delegate {
                    if (busy || selector == null) return;
                    SelectSaveSlot(selector, row.Slot);
                    recentSaves.Invalidate(true);
                };
                recentSaves.Controls.Add(button, 0, index);
            }
            recentSaves.ResumeLayout(true);
        }

        void SelectSaveSlot(LauncherSelector selector, int slot) {
            selector.SelectedIndex = selector == stockSlot ? slot : slot - 1;
        }

        async Task ViewSaves() {
            if (busy) return;
            var site = worksites[launchTarget.SelectedIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            PreloadSaves(true);
            busy = true;
            footer.Text = "Reading local saves…";
            ShowDetail();
            try {
                var rows = await savePreview;
                if (rows != null && !IsDisposed) {
                    ShowSaveSlots(site.Name, rows, selector);
                    footer.Text = "Local saves checked.";
                }
            } catch (Exception error) {
                footer.Text = error.Message;
                ShowMessages("Could not read saves", new[] {error.Message});
            } finally {
                busy = false;
                if (!IsDisposed) ShowDetail();
            }
        }

        Mod ChooseVehicleToRemove(IWin32Window owner, List<Mod> removable) {
            using (var dialog = new Form { Text = "Copy a save without a mod", StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(475, 248), Padding = new Padding(16), BackColor = Sidebar, ForeColor = Ink,
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var layout = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize);
                var detail = TextLabel("Choose a vehicle mod to remove from the copy. The launcher keeps your original save.", 10, Ink);
                detail.MaximumSize = new Size(438,0);
                var list = new ListBox { Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink,
                    DisplayMember = "Name", AccessibleName = "Vehicle mod to remove" };
                list.Items.AddRange(removable.Cast<object>().ToArray());
                list.SelectedIndex = 0;
                var actions = Inline();
                var cancel = Action("Cancel");
                var copy = Action("Create copy", true);
                cancel.DialogResult = DialogResult.Cancel;
                copy.DialogResult = DialogResult.OK;
                actions.Controls.AddRange(new Control[] {copy,cancel});
                layout.Controls.Add(detail,0,0);
                layout.Controls.Add(list,0,1);
                layout.Controls.Add(actions,0,2);
                dialog.Controls.Add(layout);
                dialog.CancelButton = cancel;
                return dialog.ShowDialog(owner) == DialogResult.OK ? list.SelectedItem as Mod : null;
            }
        }

        void ShowSaveSlots(string worksite, List<SaveSummary> saves, LauncherSelector selector) {
            using (var dialog = new Form { Text = "Saves · " + worksite, StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(790, 458), MinimumSize = new Size(665, 380), Padding = new Padding(18),
                BackColor = Sidebar, ForeColor = Ink, MinimizeBox = false }) {
                var layout = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize);
                var detail = TextLabel("Choose a vehicle mod to remove from the copy. The launcher keeps your original save.", 10, Ink);
                detail.MaximumSize = new Size(438,0);
                var list = new ListBox { Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink,
                    DisplayMember = "Name", AccessibleName = "Vehicle mod to remove" };
                list.Items.AddRange(removable.Cast<object>().ToArray());
                list.SelectedIndex = 0;
                var actions = Inline();
                var cancel = Action("Cancel");
                var copy = Action("Create copy", true);
                cancel.DialogResult = DialogResult.Cancel;
                copy.DialogResult = DialogResult.OK;
                actions.Controls.AddRange(new Control[] {copy,cancel});
                layout.Controls.Add(detail,0,0);
                layout.Controls.Add(FramedList(list),0,1);
                layout.Controls.Add(actions,0,2);
                dialog.Controls.Add(layout);
                dialog.CancelButton = cancel;
                return dialog.ShowDialog(owner) == DialogResult.OK ? list.SelectedItem as Mod : null;
            }
        }

        Control BuildOnlinePanel(Worksite site) {
            var panel = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute, SizeType.Absolute,
                SizeType.Percent, SizeType.Absolute);
            Card(panel);
            panel.RowStyles[0].Height = 36;
            panel.RowStyles[1].Height = 61;
            panel.RowStyles[2].Height = 51;
            panel.RowStyles[3].Height = 70;
            panel.RowStyles[5].Height = 42;
            panel.Controls.Add(TextLabel("Online co-op", 13.5f, Ink, FontStyle.Bold), 0, 0);
            panel.Controls.Add(OneLine("Match your mods with the host. The setup code is separate from the lobby code.", Fade, 10), 0, 1);
            var code = OneLine("Your setup code", Ink);
            var prepare = Action("Prepare setup");
            prepare.Padding = new Padding(6,0,6,0);
            panel.Controls.Add(Header(code, prepare), 0, 2);
            var host = new TextBox { AccessibleName = "Host setup code", MaxLength = 40, BorderStyle = BorderStyle.None,
                BackColor = BaseColor, ForeColor = Ink, Dock = DockStyle.Top };
            var input = InputFrame(host);
            panel.Controls.Add(SessionField("Host setup code", input, false), 0, 3);
            panel.Controls.Add(OneLine(site.Kind == WorksiteKind.Legacy ? "Unavailable for legacy maps." :
                "Mod sync is unverified.", Fade, 9), 0, 4);
            var join = Action("Open to join");
            var play = Action("Open to host");
            var buttons = Across(-50, -50);
            foreach (var b in new[] {join, play}) {
                b.AutoSize = false;
                b.Dock = DockStyle.Fill;
                b.Margin = new Padding(3, 5, 3, 0);
                b.Padding = Padding.Empty;
                buttons.Controls.Add(b);
            }
            join.Enabled = false;
            host.TextChanged += delegate { join.Enabled = !String.IsNullOrWhiteSpace(host.Text); };
            // The code hashes the prepared executable and its files, never just the UI selection.
            string shareCode = null;
            prepare.Click += async delegate {
                if (shareCode == null) {
                    await Launch(true, null, delegate(string value) {
                        if (panel.IsDisposed) return;
                        shareCode = value;
                        code.Text = value;
                        prepare.Text = "Copy setup code";
                    });
                } else {
                    try { Clipboard.SetText(shareCode); footer.Text = "Setup code copied."; }
                    catch (System.Runtime.InteropServices.ExternalException error) { footer.Text = error.Message; }
                }
            };
            play.Click += async delegate { await Launch(true); };
            join.Click += async delegate { await Launch(true, host.Text); };
            panel.Controls.Add(buttons, 0, 5);
            panel.Enabled = site.Kind != WorksiteKind.Legacy;
            return panel;
        }

        void EndSaveView() {
            ShowWorkspace(false);
            ShowDetail();
        }

        void SaveOperation(bool running) {
            busy = running;
            if (IsDisposed) return;
            foreach (Control c in Controls) c.Enabled = !running;
            UseWaitCursor = running;
            if (!running) ShowDetail();
        }

        void ShowSaveSlots(string worksite, List<SaveSummary> saves, LauncherSelector selector) {
                if (savesWorkspace != null) savesWorkspace.Dispose();
                var dialog = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty, BackColor = BaseColor };
                savesWorkspace = dialog;
                var page = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
                page.Padding = new Padding(25, 0, 25, 18);
                page.RowStyles[0].Height = 74;
                page.RowStyles[2].Height = 384;
                var change = Selector("Save worksite", worksites.Select(w => w.Name).ToArray());
                change.SelectedIndex = launchTarget.SelectedIndex;
                change.Width = 238;
                change.Dock = DockStyle.None;
                change.SelectedIndexChanged += async delegate {
                    if (busy || change.SelectedIndex < 0) return;
                    launchTarget.SelectedIndex = change.SelectedIndex;
                    ShowWorkspace(false);
                    await ViewSaves();
                };
                var heading = Header(TextLabel("Your saves", 23, Ink, FontStyle.Bold), change);
                page.Controls.Add(heading, 0, 0);
                var layout = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
                Card(layout);
                layout.Padding = new Padding(9, 9, 9, 1);
                layout.RowStyles[0].Height = 0;
                layout.RowStyles[2].Height = 56;
                page.Controls.Add(layout, 0, 1);
                var rows = new PackageGrid { Dock = DockStyle.Fill, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                    RowHeadersVisible = false, ReadOnly = true, MultiSelect = false, AllowUserToAddRows = false,
                    AllowUserToDeleteRows = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                    BackgroundColor = PanelColor, BorderStyle = BorderStyle.None, EnableHeadersVisualStyles = false,
                    GridColor = Line, AccessibleName = "Local save slots" };
                rows.DefaultCellStyle = new DataGridViewCellStyle { ForeColor = Ink, BackColor = PanelColor,
                    SelectionBackColor = Selection, SelectionForeColor = Ink };
                rows.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle { ForeColor = Fade, BackColor = BaseColor };
                rows.RowTemplate.Height = 43;
                rows.ColumnHeadersHeight = 36;
                rows.CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal;
                rows.ColumnHeadersBorderStyle = DataGridViewHeaderBorderStyle.None;
                rows.DefaultCellStyle.Padding = rows.ColumnHeadersDefaultCellStyle.Padding = new Padding(8,0,0,0);
                rows.ColumnHeadersDefaultCellStyle.SelectionBackColor = Sidebar;
                rows.ColumnHeadersDefaultCellStyle.BackColor = PanelColor;
                foreach (string title in new[] {"Slot", "Save", "Map", "Difficulty", "Played", "Last saved"})
                    rows.Columns.Add(title, title);
                rows.Columns[0].FillWeight = 40;
                rows.Columns[4].FillWeight = 55;
                rows.Columns[5].FillWeight = 110;
                foreach (DataGridViewColumn column in rows.Columns)
                    column.SortMode = DataGridViewColumnSortMode.NotSortable;
                foreach (var save in saves)
                    rows.Rows.Add(save.Slot.ToString("00"), save.Exists ? save.Name : "Empty", save.Map, save.Difficulty,
                        save.PlayTime, save.LastSaved);
                int selectedRow = selector == null ? 0 : selector == stockSlot ? Math.Max(0, selector.SelectedIndex - 1) : selector.SelectedIndex;
                rows.CurrentCell = rows.Rows[selectedRow].Cells[0];
                layout.Controls.Add(rows, 0, 1);
                var actions = Inline();
                actions.Anchor = AnchorStyles.Left;
                actions.Margin = new Padding(13, 0, 0, 0);
                var site = worksites[launchTarget.SelectedIndex];
                var vehicles = VehiclesFor(site);
                var placements = MapPackagesFor(site).Where(m => !String.IsNullOrEmpty(m.MapTarget)).ToList();
                bool staged = UsesMapRuntime(site);
                var backup = Action("Back up slot");
                backup.Enabled = saves[selectedRow].Exists;
                rows.SelectionChanged += delegate {
                    backup.Enabled = rows.CurrentRow != null && saves[rows.CurrentRow.Index].Exists;
                };
                backup.Click += async delegate {
                    if (rows.CurrentRow == null) return;
                    int slot = saves[rows.CurrentRow.Index].Slot;
                    SaveOperation(true);
                    try {
                        string folder = await Task.Run(() => store.BackupSave(store.PreviewSaveProfile(settings,
                            site.Kind == WorksiteKind.Legacy, staged, site.Map, placements, vehicles), slot));
                        if (!dialog.IsDisposed) ShowMessages("Save backed up", new[] { folder });
                    } catch (Exception error) { if (!dialog.IsDisposed) ShowMessages("Could not back up save", new[] {error.Message}); }
                    finally { SaveOperation(false); }
                };
                actions.Controls.Add(backup);
                var removable = vehicles.Where(Store.CanRemoveFromSave).ToList();
                if (removable.Count > 0 && site.Kind != WorksiteKind.Legacy) {
                    var remove = Action("Copy without mod…");
                    remove.Enabled = saves[selectedRow].Exists;
                    rows.SelectionChanged += delegate {
                        remove.Enabled = rows.CurrentRow != null && saves[rows.CurrentRow.Index].Exists;
                    };
                    remove.Click += async delegate {
                        if (rows.CurrentRow == null) return;
                        int sourceSlot = saves[rows.CurrentRow.Index].Slot;
                        var target = ChooseVehicleToRemove(dialog, removable);
                        if (target == null) return;
                        SaveOperation(true);
                        var dial = DialFor(site);
                        try {
                            int destination = await Task.Run(() => store.CopyWithoutVehicleMod(settings,site.Map,
                                placements,staged,vehicles,dial,sourceSlot,target));
                            sessionSelections[Store.Key(target)] = false;
                            var reducedSelector = SlotSelector(site,VehiclesFor(site));
                            if (reducedSelector != null) SelectSaveSlot(reducedSelector,destination);
                            ShowMessages("Save copy created", new[] {"Use slot " + destination.ToString("00") +
                                " to play without " + target.Name + ". The original save stays with the original mod selection."});
                            EndSaveView();
                            PreloadSaves(true);
                        } catch (Exception error) {
                            if (!dialog.IsDisposed) ShowMessages("Could not remove the mod from this copy", new[] {error.Message});
                        } finally { SaveOperation(false); }
                    };
                    actions.Controls.Add(remove);
                }
                if (selector != null) {
                    var use = Action("Use this slot", true);
                    use.Click += delegate {
                        if (rows.CurrentRow == null) return;
                        SelectSaveSlot(selector, saves[rows.CurrentRow.Index].Slot);
                        EndSaveView();
                    };
                    actions.Controls.Add(use);
                    if (vehicles.Count > 0 || (staged && (site.Kind == WorksiteKind.Stock || Store.HasPreviousMapVersion(site.Map)))) {
                        var copy = Action("Use existing save…");
                        copy.Enabled = saves.Any(save => !save.Exists);
                        copy.Click += async delegate {
                            if (rows.CurrentRow == null) return;
                            var destination = saves[rows.CurrentRow.Index];
                            int slot = (destination.Exists ? saves.First(save => !save.Exists) : destination).Slot;
                            var dial = DialFor(site);
                            SaveOperation(true);
                            try {
                                var sources = await Task.Run(() => store.FindVehicleSaveSources(settings,site.Map,placements,staged,vehicles));
                                if (dialog.IsDisposed) return;
                                if (sources.Count == 0) throw new IOException("No compatible saves were found for this worksite and vehicle selection.");
                                using (var sourceDialog = new Form {Text="Copy into slot "+slot.ToString("00"), BackColor=Sidebar,
                                        ForeColor=Ink, StartPosition=FormStartPosition.CenterParent, Padding=new Padding(14),
                                        ClientSize=new Size(735,270), MinimumSize=new Size(520,200), MinimizeBox=false}) {
                                    var content = Stack(SizeType.AutoSize,SizeType.Percent,SizeType.AutoSize);
                                    content.Controls.Add(TextLabel("Choose the save to back up and copy into this session.",10,Fade),0,0);
                                    var list = new ListBox {Dock=DockStyle.Fill,BackColor=PanelColor,ForeColor=Ink,
                                        HorizontalScrollbar=true,AccessibleName="Compatible saves"};
                                    list.Items.AddRange(sources.Cast<object>().ToArray()); list.SelectedIndex=0;
                                    content.Controls.Add(FramedList(list),0,1);
                                    var buttons=Inline(); var cancel=Action("Cancel"); var accept=Action("Copy save",true);
                                    cancel.DialogResult=DialogResult.Cancel; accept.DialogResult=DialogResult.OK;
                                    buttons.Controls.Add(cancel); buttons.Controls.Add(accept); content.Controls.Add(buttons,0,2);
                                    sourceDialog.Controls.Add(content); sourceDialog.CancelButton=cancel; sourceDialog.AcceptButton=accept;
                                    if (sourceDialog.ShowDialog(dialog)!=DialogResult.OK) return;
                                    var selected=(Store.CopySource)list.SelectedItem;
                                    await Task.Run(() => {
                                        string sessionMap = null;
                                        if (staged) {
                                            string runtime = store.PrepareCurrentMap(settings, site.Map, placements, vehicles, dial,
                                                preserveStockIdentity: site.Kind == WorksiteKind.Stock);
                                            sessionMap = Path.Combine(Path.GetDirectoryName(runtime), "assets", "maps", "main-map.groundwork-simulator-map");
                                        }
                                        store.CopyVehicleSave(selected, slot, vehicles, sessionMap);
                                    });
                                }
                                if (dialog.IsDisposed) return;
                                SelectSaveSlot(selector,slot); EndSaveView(); PreloadSaves(true);
                            } catch (Exception error) { if (!dialog.IsDisposed) ShowMessages("Could not copy save",new[] {error.Message}); }
                            finally { SaveOperation(false); }
                        };
                        heading.ColumnCount++;
                        heading.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                        copy.Anchor = AnchorStyles.Right;
                        copy.Margin = new Padding(10,0,0,0);
                        heading.Controls.Add(copy, 2, 0);
                    }
                }
                layout.Controls.Add(actions, 0, 2);
                var lower = Across(-55, -45);
                lower.Margin = new Padding(0, 17, 0, 0);
                var settingsPanel = BuildSettingsPanel(null);
                settingsPanel.Margin = new Padding(0, 0, 9, 0);
                lower.Controls.Add(settingsPanel, 0, 0);
                var coOp = BuildOnlinePanel(site);
                coOp.Margin = new Padding(9, 0, 0, 0);
                lower.Controls.Add(coOp, 1, 0);
                page.Controls.Add(lower, 0, 2);
                page.SizeChanged += delegate {
                    page.RowStyles[0].Height = page.Height < 720 ? 56 : 74;
                    page.RowStyles[2].Height = page.Height < 720 ? 360 : 396;
                    int height = page.Height < 720 ? 32 : 43;
                    foreach (DataGridViewRow r in rows.Rows) if (r.Height != height) r.Height = height;
                };
                dialog.Controls.Add(page);
                workspace.Controls.Add(dialog);
                playWorkspace.Visible = libraryWorkspace.Visible = false;
                savesTab.BackColor = Line;
                playTab.BackColor = modsTab.BackColor = Sidebar;
                dialog.BringToFront();
        }
    }
}
