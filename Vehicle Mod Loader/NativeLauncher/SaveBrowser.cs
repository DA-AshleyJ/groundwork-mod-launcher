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
        internal const string NormalProfile = "groundwork-simulator";
        const string MainMapDigest = "7b6952967f08c51c56c0557e05d6a7e257ba46c9bb01a7f9f6953dc638660b1d";

        internal sealed class Checkpoint {
            public string hash { get; set; }
            public string seed { get; set; }
            public long sequence { get; set; }
            public long saved { get; set; }
        }

        internal sealed class NormalSession {
            internal string Profile, Backup, Folder, FileName, Map, OriginalIndex, Difficulty;
            internal int Slot;
            internal Checkpoint Start;
        }

        internal string VerifyNormalGame(Settings config) {
            string game = CompatibleGame(config, allowSteam01410:true);
            string map = Path.Combine(game, "assets", "maps", "main-map.groundwork-simulator-map");
            if (Hash(Path.Combine(game,"game.exe")) != Steam01410 || Hash(map) != MainMapDigest)
                throw new InvalidDataException("This session needs the original Steam 0.1.4.10 game and MAIN MAP v2.");
            return map;
        }

        internal Checkpoint CheckNormalSave(string path, string difficulty) {
            return Json.Deserialize<Checkpoint>(CallBuilder("--project",Project,"--check-normal-save",path,difficulty));
        }

        string SlotFolder(string profile) {
            return Path.Combine(saves,profile,profile,"data","saves","slots");
        }

        static Match OneEntry(string index, int slot) {
            var entries = SaveEntry.Matches(index).Cast<Match>().Where(
                m => m.Groups["slot"].Value == slot.ToString(CultureInfo.InvariantCulture)).ToList();
            if (entries.Count != 1) throw new InvalidDataException("The slot index is missing or ambiguous.");
            return entries[0];
        }

        static string WithMap(string entry, string map) {
            var path = Regex.Match(entry, @"(?m)^\s*map_package:\s*""(?<path>(?:[^""\\]|\\.)*)""").Groups["path"];
            if (!path.Success) throw new InvalidDataException("The save has no map path.");
            return entry.Remove(path.Index,path.Length).Insert(path.Index,map.Replace("\\","\\\\").Replace("\"","\\\""));
        }

        // Reuse the private runtime across clean sessions. An interrupted session
        // keeps its own directory and can never be mistaken for a new game.
        internal string AvailableSessionProfile() {
            string key = Path.Combine(Home,"normal-session.txt");
            if (File.Exists(key)) {
                string previous = File.ReadAllText(key);
                if (Regex.IsMatch(previous,@"\Agws-map-[0-9a-f]{12}\z") &&
                        PlainDirectory(new DirectoryInfo(Path.GetDirectoryName(SlotFolder(previous)))) &&
                        !Directory.Exists(SlotFolder(previous))) return previous;
            }
            string profile = "gws-map-" + Guid.NewGuid().ToString("N").Substring(0,12);
            if (Directory.Exists(Path.Combine(saves,profile))) throw new IOException("Save profile already exists.");
            File.WriteAllText(key,profile);
            return profile;
        }

        internal NormalSession StageNormalSave(SaveSummary selected, string profile, string map,
                Func<string,string,Checkpoint> verify) {
            if (!Regex.IsMatch(profile,@"\Agws-map-[0-9a-f]{12}\z") || selected.Slot < 1 || selected.Slot > 10)
                throw new InvalidDataException("Invalid play session.");
            string normal = SlotFolder(NormalProfile);
            string file = "slot-" + selected.Slot.ToString("00") + ".groundwork-simulator";
            string source = Path.Combine(normal,file);
            string index = Path.Combine(normal,"slots.ron");
            string folder = SlotFolder(profile);
            if (!PlainDirectory(new DirectoryInfo(normal)) || ExclusiveBytes(new FileInfo(source)) == 0 ||
                    ExclusiveBytes(new FileInfo(index)) == 0 || Directory.Exists(folder))
                throw new IOException("The selected save is unavailable.");
            using (var saveLock = File.OpenRead(source))
            using (var indexLock = File.OpenRead(index)) {
                var current = ReadSaveSlots(NormalProfile)[selected.Slot-1];
                if (!current.Exists || current.Map != "MAIN MAP v2" || current.Difficulty != selected.Difficulty ||
                        current.Name != selected.Name || current.LastSavedAt != selected.LastSavedAt ||
                        current.MapPackage != selected.MapPackage || String.IsNullOrEmpty(current.Difficulty))
                    throw new IOException("The save changed. Choose it again.");
                string original = File.ReadAllText(index);
                string entry = WithMap(OneEntry(original,selected.Slot).Value,map);
                var checkpoint = verify(source,current.Difficulty);
                string backup = BackupSave(NormalProfile,selected.Slot);
                if (Hash(Path.Combine(backup,file)) != checkpoint.hash ||
                        Hash(Path.Combine(backup,"slots.ron")) != Hash(index))
                    throw new IOException("The recovery backup failed verification.");
                Directory.CreateDirectory(Path.GetDirectoryName(folder));
                if (!PlainDirectory(new DirectoryInfo(Path.GetDirectoryName(folder))))
                    throw new IOException("The session directory is not a local folder.");
                string stage = folder + "-" + Guid.NewGuid().ToString("N");
                Directory.CreateDirectory(stage);
                File.Copy(source,Path.Combine(stage,file));
                File.WriteAllText(Path.Combine(stage,"slots.ron"),
                    "SaveSlotIndex(\n    version: 1,\n    entries: {\n" + entry + "\n    },\n)\n");
                Directory.Move(stage,folder);
                return new NormalSession {Profile=profile, Slot=selected.Slot, Backup=backup, Folder=folder,
                    FileName=file, Start=checkpoint, OriginalIndex=original, Map=map, Difficulty=current.Difficulty};
            }
        }

        internal void CheckNormalRuntime(string path, string profile) {
            if (VehicleProfile(path) != profile)
                throw new IOException("Unexpected runtime save profile.");
            InitialiseSessionSettings(path,false,true,true);
            string config = Path.Combine(saves,profile,profile,"config","settings.ron");
            if (!File.Exists(config) || !Regex.IsMatch(File.ReadAllText(config),@"(?m)^\s*steam_cloud:\s*false,"))
                throw new IOException("Could not disable Cloud for the temporary session.");
        }

        internal static void RequireClosedGame() {
            if (SpaceInUse() || System.Diagnostics.Process.GetProcessesByName("Groundwork Rake").Length != 0)
                throw new IOException(L.T("Close Groundwork before starting another session."));
        }

        internal void RetireSession(NormalSession session) {
            // Remove only our duplicate checkpoint and generated index. Preserve
            // additional saves, game recovery files and companion data.
            string file = Path.Combine(session.Folder,session.FileName);
            if (Hash(file) != Hash(Path.Combine(SlotFolder(NormalProfile),session.FileName))) return;
            string previous = Path.ChangeExtension(file,"previous.groundwork-simulator");
            if (File.Exists(previous) && Hash(previous) == session.Start.hash &&
                    Hash(Path.Combine(session.Backup,session.FileName)) == session.Start.hash)
                File.Delete(previous);
            if (Directory.EnumerateFileSystemEntries(session.Folder).Any(item =>
                    item != file && Path.GetFileName(item) != "slots.ron")) return;
            File.Delete(file);
            if (!Directory.EnumerateFileSystemEntries(session.Folder).All(
                    entry => Path.GetFileName(entry) == "slots.ron")) return;
            File.Delete(Path.Combine(session.Folder,"slots.ron"));
            Directory.Delete(session.Folder);
        }

        internal bool FinishNormalSave(NormalSession session, Func<string,string,Checkpoint> verify) {
            string normal = SlotFolder(NormalProfile);
            string source = Path.Combine(session.Folder,session.FileName);
            string target = Path.Combine(normal,session.FileName);
            string index = Path.Combine(normal,"slots.ron");
            if (!PlainDirectory(new DirectoryInfo(normal)) || !PlainDirectory(new DirectoryInfo(session.Folder)) ||
                    ExclusiveBytes(new FileInfo(source)) == 0 || ExclusiveBytes(new FileInfo(target)) == 0 ||
                    ExclusiveBytes(new FileInfo(index)) == 0)
                throw new IOException("The save is no longer available.");
            using (var input = File.OpenRead(source)) {
                if (Hash(input) == session.Start.hash) return false;
                var next = verify(source,session.Difficulty);
                if (next.seed != session.Start.seed || next.sequence <= session.Start.sequence ||
                        next.saved < session.Start.saved)
                    throw new InvalidDataException("The session did not continue the original checkpoint.");
                string updated = File.ReadAllText(Path.Combine(session.Folder,"slots.ron"));
                var saved = ReadSaveSlots(session.Profile)[session.Slot-1];
                if (!saved.Exists || saved.Map != "MAIN MAP v2" || saved.Difficulty != session.Difficulty)
                    throw new InvalidDataException("The saved map or difficulty changed.");
                // Never import a runtime path, a renamed slot or another slot's metadata.
                string original = session.OriginalIndex;
                Match before = OneEntry(original,session.Slot);
                string entry = WithMap(before.Value,session.Map);
                string after = OneEntry(updated,session.Slot).Value;
                foreach (string field in new[] {"saved_unix_millis","play_time_seconds"}) {
                    var pattern = new Regex(@"(?m)^\s*" + field + @":\s*(?<value>\d+),");
                    var left = pattern.Match(entry).Groups["value"];
                    var right = pattern.Match(after).Groups["value"];
                    if (!left.Success || !right.Success) throw new InvalidDataException("Incomplete save metadata.");
                    entry = entry.Remove(left.Index,left.Length).Insert(left.Index,right.Value);
                }
                string pending = Path.Combine(normal,".normal-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(pending);
                string data = Path.Combine(pending,"game"), meta = Path.Combine(pending,"index");
                string rollback = Path.Combine(pending,"original");
                string oldIndex = Path.Combine(pending,"old-index");
                bool complete = false;
                try {
                    File.Copy(source,data);
                    File.WriteAllText(meta,original.Remove(before.Index,before.Length).Insert(before.Index,entry));
                    if (Hash(data) != next.hash || Hash(Path.Combine(session.Backup,session.FileName)) != session.Start.hash ||
                            File.ReadAllText(Path.Combine(session.Backup,"slots.ron")) != original ||
                            Hash(target) != session.Start.hash || File.ReadAllText(index) != original)
                        throw new IOException("The original slot or index changed during play. Both saves have been kept.");
                    File.Replace(data,target,rollback);
                    try {
                        if (Hash(rollback) != session.Start.hash || File.ReadAllText(index) != original)
                            throw new IOException("Another program changed the save.");
                        File.Replace(meta,index,oldIndex);
                        if (File.ReadAllText(oldIndex) != original) {
                            File.Replace(oldIndex,index,null);
                            throw new IOException("Another program changed the save index.");
                        }
                        complete = true;
                    } catch {
                        File.Replace(rollback,target,null);
                        throw;
                    }
                } finally {
                    // Leave the original available if Windows could not roll back.
                    try {
                        foreach (string tmp in new[] {data,meta}) if (File.Exists(tmp)) File.Delete(tmp);
                        if (complete) {
                            File.Delete(rollback);
                            File.Delete(oldIndex);
                        }
                        if (!Directory.EnumerateFileSystemEntries(pending).Any()) Directory.Delete(pending);
                    } catch (Exception error) { FaultLog.Record("Save staging cleanup",error); }
                }
                return true;
            }
        }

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
            if (RailMap(map)) return "gws-map-bd6644000002";
            if (legacy) return "groundwork-map-mods0";
            string source = stagedMap || vehicles.Count > 0
                ? CompatibleGame(settings, allowSteam01410: true) : null;
            bool steam01410 = source != null && Hash(Path.Combine(source, "game.exe")) == Steam01410;
            return ResolveSaveProfile(source,steam01410,stagedMap,map,placements,vehicles);
        }

        string SteamFleetProfile(IEnumerable<Mod> vehicles) {
            var args = new List<string> {"--project", Project, "--save-profile-only", "--steam-01410-fleet-profile", "--"};
            args.AddRange(vehicles.Where(mod => !Scenery(mod)).Select(mod => mod.Id));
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
            if (vehicles.Any(mod => Scenery(mod)))
                throw new InvalidOperationException(L.T("Scenery replacements require Groundwork Steam 0.1.4.10."));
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
                throw new InvalidDataException(L.T("The session has an invalid save profile."));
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
                        row.Name = String.IsNullOrWhiteSpace(row.Map) ? L.T("Save ") + slot.ToString("00") : row.Map;
                    row.Difficulty = ReadSaveField(fields, "difficulty");
                    long seconds = SaveNumber(fields, "play_time_seconds");
                    if (seconds >= 0)
                        row.PlayTime = seconds >= 3600 ? (seconds / 3600) + L.T("h ") + (seconds / 60 % 60) + L.T("m") :
                            seconds >= 60 ? (seconds / 60) + L.T("m") : seconds + L.T("s");
                    long time = SaveNumber(fields, "saved_unix_millis");
                    row.LastSavedAt = time >= 0 && time <= 253402300799999
                        ? new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc).AddMilliseconds(time) : save.LastWriteTimeUtc;
                    row.LastSaved = row.LastSavedAt.ToLocalTime().ToString("g", L.Culture);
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
                throw new InvalidDataException(L.T("Choose separate source and destination profiles."));
            if (removedKey == null && before.Keys.Any(key => !after.ContainsKey(key)))
                throw new InvalidDataException(L.T("The destination must keep every previous vehicle mod."));
            if (removedKey != null && (!before.ContainsKey(removedKey) ||
                    !new HashSet<string>(before.Keys.Where(key => key != removedKey)).SetEquals(after.Keys)))
                throw new InvalidDataException(L.T("This copy must keep every other package from the selected save."));
            string oldName = "slot-" + sourceSlot.ToString("00");
            string newName = "slot-" + destinationSlot.ToString("00");
            string extension = ".groundwork-simulator";
            string source = Path.Combine(previousFolder, oldName + extension);
            string target = Path.Combine(destinationFolder, newName + extension);
            string receipt = target + ".launcher-mods.json";
            var json = new System.Web.Script.Serialization.JavaScriptSerializer();
            string sourceReceipt = source + ".launcher-mods.json";
            if (before.Count != 0 || File.Exists(sourceReceipt)) {
                if (!File.Exists(sourceReceipt)) throw new IOException(L.T("The previous save has no launcher mod record."));
                var recorded = json.Deserialize<Dictionary<string,string>>(File.ReadAllText(sourceReceipt));
                if (recorded == null || !new HashSet<string>(before.Keys).SetEquals(recorded.Keys))
                    throw new IOException(L.T("The previous save requires a different mod selection."));
            }
            string oldIndex = File.ReadAllText(Path.Combine(previousFolder, "slots.ron"));
            var entry = SaveEntry.Matches(oldIndex).Cast<Match>().SingleOrDefault(
                m => m.Groups["slot"].Value == sourceSlot.ToString(CultureInfo.InvariantCulture));
            if (entry == null) throw new IOException(L.T("Groundwork has no index entry for this save."));
            if (stockMap != null) {
                var path = Regex.Match(entry.Value, @"(?m)^\s*map_package:\s*""(?<path>(?:[^""\\]|\\.)*)"",");
                string recordedMap = path.Success ? ReadRonText(path.Groups["path"].Value) : "";
                if (!File.Exists(recordedMap) || !SameSaveMap(Hash(recordedMap), Hash(stockMap)))
                    throw new IOException(L.T("This save uses a different map. Select its matching worksite first."));
            }
            var number = entry.Groups["slot"];
            string newEntry = entry.Value.Remove(number.Index-entry.Index,number.Length)
                .Insert(number.Index-entry.Index,destinationSlot.ToString(CultureInfo.InvariantCulture));
            if (sessionMap != null) {
                if (!File.Exists(sessionMap)) throw new IOException(L.T("The session map could not be located."));
                newEntry = WithMap(newEntry,sessionMap);
            }
            Directory.CreateDirectory(destinationFolder);
            string index = Path.Combine(destinationFolder, "slots.ron");
            string lockName = Path.Combine(destinationFolder, ".launcher-save-copy.lock");
            using (var guard = new FileStream(lockName, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None,
                                              4096, FileOptions.DeleteOnClose)) {
                if (File.Exists(target) || File.Exists(receipt) || File.Exists(Path.Combine(destinationFolder,newName+".previous"+extension)) ||
                        Directory.EnumerateFiles(destinationFolder,newName+extension+".tipper-cargo-*.dat").Any())
                    throw new IOException(L.T("The destination slot is occupied. Choose an empty slot."));
                bool hadIndex = File.Exists(index);
                string original = hadIndex ? File.ReadAllText(index) : "SaveSlotIndex(\n    version: 1,\n    entries: {\n    },\n)\n";
                if (SaveEntry.Matches(original).Cast<Match>().Any(m=>m.Groups["slot"].Value == destinationSlot.ToString()))
                    throw new IOException(L.T("The destination already has a save index entry."));
                var header = Regex.Match(original, @"(?m)^\s*entries:\s*\{");
                if (!header.Success) throw new IOException(L.T("The destination save index could not be read."));
                string stage = Path.Combine(destinationFolder, ".copy-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(stage);
                string stagedSave = Path.Combine(stage,"save"), stagedIndex = Path.Combine(stage,"index");
                bool movedSave = false, movedReceipt = false;
                var movedCargo = new List<string>();
                try {
                    using (var input = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read)) {
                        if (input.Length == 0) throw new IOException(L.T("The source save is empty."));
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
                                    throw new IOException(L.T("This checkpoint has an active companion cargo file. The original was kept."));
                                oldCargoHash = sourceHash;
                                newCargoHash = updatedHash;
                            }
                        }
                    }
                    for (int i = 0; i < cargoFiles.Length; i++)
                        File.Copy(cargoFiles[i], Path.Combine(stage, "cargo-" + i.ToString(CultureInfo.InvariantCulture)));
                    if (hadIndex && original != File.ReadAllText(index)) throw new IOException(L.T("The destination changed during the copy."));
                    for (int i = 0; i < cargoFiles.Length; i++) {
                        string name = newName + Path.GetFileName(cargoFiles[i]).Substring(oldName.Length);
                        if (oldCargoHash != null && name.EndsWith(oldCargoHash + ".dat", StringComparison.OrdinalIgnoreCase))
                            name = name.Substring(0, name.Length - oldCargoHash.Length - 4) + newCargoHash + ".dat";
                        string destination = Path.Combine(destinationFolder, name);
                        File.Move(Path.Combine(stage, "cargo-" + i.ToString(CultureInfo.InvariantCulture)), destination);
                        movedCargo.Add(destination);
                    }
                    File.Move(stagedSave,target); movedSave = true;
                    if (after.Count != 0) {
                        File.Move(stagedReceipt,receipt);
                        movedReceipt = true;
                    }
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
                throw new InvalidDataException(L.T("Select a supported vehicle mod used in this save."));
            var game = CompatibleGame(settings, allowSteam01410: true);
            if (Hash(Path.Combine(game,"game.exe")) != Steam01410)
                throw new InvalidDataException(L.T("Removing a vehicle from a copy requires Steam Groundwork 0.1.4.10."));

            var reduced = vehicles.Where(mod => Key(mod) != Key(target)).ToList();
            string before = PreviewSaveProfile(settings, false, staged, map, placements, vehicles);
            string after = PreviewSaveProfile(settings, false, staged, map, placements, reduced);
            var empty = ReadSaveSlots(after).FirstOrDefault(row => !row.Exists);
            if (empty == null) throw new IOException(L.T("There is no empty slot for this mod selection."));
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
            if (save == null) throw new FileNotFoundException(L.T("Choose an existing save to back up."));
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
                    throw new FileNotFoundException(L.T("The save disappeared during backup."));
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
                string owners = Previous.Count == 0 ? L.T("No vehicle mods") : String.Join(", ", Previous.Values.OrderBy(s => s));
                return L.T("Slot ") + Save.Slot.ToString("00") + " · " + Save.Name + " · " + owners + " · " + Save.LastSaved;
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
            // A scenery-only stock session has a separate, empty-fleet profile.
            if (fixedDealerIds && !staged)
                baseProfiles.Add(SteamFleetProfile(new List<Mod>()));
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
        Button normalPlay;
        bool normalSessionActive;

        Button NormalPlayButton() {
            var button = Command(L.T("Play normal save…"), "\uE768");
            button.Click += async delegate {
                if (busy) return;
                try {
                    var choices = store.ReadSaveSlots(Store.NormalProfile)
                        .Where(row => row.Exists && row.Map == "MAIN MAP v2" && Difficulties.Contains(row.Difficulty))
                        .OrderByDescending(row => row.LastSavedAt).ToList();
                    if (choices.Count == 0) {
                        ShowMessages(L.T("Your saves"), new[] {L.T("No MAIN MAP v2 saves in the normal game.")});
                        return;
                    }
                    var selected = ChooseNormalSave(choices);
                    if (selected != null) await Launch(normalSave:selected);
                } catch (Exception error) {
                    FaultLog.Record("Normal saves",error);
                    ShowMessages(L.T("Could not read saves"),new[] {error.Message});
                }
            };
            return button;
        }

        SaveSummary ChooseNormalSave(List<SaveSummary> choices) {
            using (var dialog = new Form { Text=L.T("Play normal save…"), BackColor=Sidebar, ForeColor=Ink,
                    StartPosition=FormStartPosition.CenterParent, Padding=new Padding(18),
                    ClientSize=new Size(690,420), MinimumSize=new Size(520,380), MinimizeBox=false }) {
                var layout = Stack(SizeType.AutoSize,SizeType.Percent,SizeType.AutoSize);
                var note = TextLabel(L.T("Play with your selected mods. We back up the slot first and update it when you quit. In the normal game, vehicles use their standard models."),10,Ink);
                note.MaximumSize = new Size(640,0);
                dialog.ClientSizeChanged += delegate { note.MaximumSize = new Size(dialog.ClientSize.Width-50,0); };
                layout.Controls.Add(note,0,0);
                var list = new ListBox {Dock=DockStyle.Fill,BackColor=PanelColor,ForeColor=Ink,
                    Font=Font, HorizontalScrollbar=true,AccessibleName=L.T("Local save slots")};
                foreach (var row in choices)
                    list.Items.Add(SlotLabel(row) + row.Name + "   ·   " + L.T(row.Difficulty) + "   ·   " + SaveTiming(row));
                layout.Controls.Add(FramedList(list),0,1);
                var buttons = Inline();
                var cancel = Action(L.T("Cancel"));
                var play = Action(L.T("Play solo"),true);
                list.SelectedIndexChanged += delegate {
                    play.Enabled = list.SelectedIndex >= 0;
                    if (play.Enabled) play.Text = L.T("Play and update slot ") + choices[list.SelectedIndex].Slot.ToString("00");
                };
                list.SelectedIndex = 0;
                cancel.DialogResult=DialogResult.Cancel;
                play.DialogResult=DialogResult.OK;
                buttons.Controls.AddRange(new Control[] {play,cancel});
                layout.Controls.Add(buttons,0,2);
                dialog.Controls.Add(layout);
                dialog.CancelButton=cancel;
                return dialog.ShowDialog(this)==DialogResult.OK ? choices[list.SelectedIndex] : null;
            }
        }

        async Task PlayNormalSave(SaveSummary selected, List<Mod> vehicles, Mod dial, bool rake, string options) {
            Store.NormalSession session = null;
            normalSessionActive = true;
            try {
                using (var guard = new FileStream(Path.Combine(store.Home,"normal-session.lock"),FileMode.OpenOrCreate,
                        FileAccess.ReadWrite, FileShare.None,4096,FileOptions.DeleteOnClose)) {
                    string path = await Task.Run(() => {
                        Store.RequireClosedGame();
                        string map = store.VerifyNormalGame(settings);
                        string profile = store.AvailableSessionProfile();
                        string exe = store.PrepareVehicles(settings,vehicles,profile,dial);
                        if (dial != null) exe = store.PrepareControlDial(settings,exe,dial,false);
                        if (rake) exe = store.PrepareRake(exe,settings.Game);
                        store.CheckNormalRuntime(exe,profile);
                        session = store.StageNormalSave(selected,profile,map,store.CheckNormalSave);
                        Store.RequireClosedGame();
                        return exe;
                    });
                    string args = SessionArguments(false,true,selected.Slot,selected.Difficulty.ToLowerInvariant(),options);
                    var start = new System.Diagnostics.ProcessStartInfo(path,args) {
                        WorkingDirectory=Path.GetDirectoryName(path), UseShellExecute=false };
                    if (rake) start.EnvironmentVariables["GWS_RAKE_INI"] = store.RakeSettings;
                    footer.Text = SlotLabel(selected) + selected.Name + "  ·  " + L.T("Keep the launcher open until Groundwork closes.");
                    using (var game = System.Diagnostics.Process.Start(start)) {
                        await Task.Run(() => game.WaitForExit());
                        if (game.ExitCode != 0) throw new IOException("Groundwork closed unexpectedly.");
                    }
                    footer.Text = L.T("Reading saves…");
                    bool changed = await Task.Run(() => {
                        Store.RequireClosedGame();
                        if (store.VerifyNormalGame(settings) != session.Map) throw new IOException("Game folder changed.");
                        return store.FinishNormalSave(session,store.CheckNormalSave);
                    });
                    footer.Text = SlotLabel(selected) + selected.Name + "  ·  " +
                        (changed ? L.T("Normal game updated.") : L.T("No new save."));
                    try { store.RetireSession(session); }
                    catch (Exception cleanup) { FaultLog.Record("Session cleanup",cleanup); }
                }
            } catch (Exception error) {
                FaultLog.Record("Normal save session",error);
                footer.Text = L.T("Normal save not updated.");
                ShowMessages(footer.Text,session == null ? new[] {error.Message} :
                    new[] {error.Message,session.Folder,session.Backup});
            } finally { normalSessionActive = false; }
        }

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
            var site = worksites[selectedWorksiteIndex];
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
                RenderRecentSaves(null, L.T("Reading saves…"));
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
                RenderRecentSaves(rows, L.T("No saves for this setup."));
            } catch (Exception) {
                if (!IsDisposed && version == savePreviewVersion && loadedSlots == null) {
                    loadingSaveLabels = false;
                    UpdateSaveSlotLabels();
                    UpdateSelectedSaveDetails();
                    RenderRecentSaves(null, L.T("Save details unavailable."));
                }
            }
        }

        void UpdateSaveSlotLabels() {
            // Slot numbers stay selectable while their descriptions load. Disabling a
            // focused WinForms control moves focus to the next editor automatically.
            var rows = loadedSlots == null ? Enumerable.Range(1, 10).Select(slot => L.T("Slot ") + slot.ToString("00")).ToArray() :
                loadedSlots.Select(row => SlotLabel(row) + (row.Exists ? row.Name + " · " + SaveTiming(row) : L.T("Empty"))).ToArray();
            foreach (var selector in new[] {saveSlot, mapSlot, stockSlot}) {
                if (selector.DroppedDown) continue;
                var choices = selector == stockSlot ? new[] {L.T("Game menu")}.Concat(rows).ToArray() : rows;
                selector.SetChoices(choices, Math.Max(selector.SelectedIndex, 0));
                int preferred = choices.Max(choice => TextRenderer.MeasureText(choice, selector.Font).Width) + 45;
                selector.DropDownWidth = Math.Min(Screen.FromControl(this).WorkingArea.Width - 30,
                    Math.Max(selector.Width, preferred));
            }
        }

        static string SlotLabel(SaveSummary row) {
            return L.T("Slot ") + row.Slot.ToString("00") + " · ";
        }

        static string SaveTiming(SaveSummary row) {
            return L.T("Saved ") + row.LastSaved + "  ·  " +
                (String.IsNullOrEmpty(row.PlayTime) ? L.T("Playtime unavailable") : row.PlayTime + L.T(" played"));
        }

        void UpdateSelectedSaveDetails() {
            if (worksites == null || sessionHint == null) return;
            var site = worksites[selectedWorksiteIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            int slot = SelectedSoloSlot(selector);
            if (launch != null)
                launch.Text = site.Kind == WorksiteKind.Legacy ? L.T("Open map menu") : slot == 0 ? L.T("Open game menu") : L.T("Play solo");
            var row = loadedSlots != null && slot > 0 ? loadedSlots[slot - 1] : null;
            bool existing = row != null && row.Exists;
            launchSummary.Text = busy ? L.T("Preparing session…") : site.Name +
                (slot > 0 ? L.T("   /   Slot ") + slot.ToString("00") : L.T("   /   Game menu"));
            recentSaves.Invalidate(true);
            bool placementVariant = AvailablePlacements(site).Any(IsSessionSelected);
            int savedDifficulty = existing ? Array.IndexOf(Difficulties, row.Difficulty) : -1;
            int newDifficulty = Store.RailMap(site.Map) ? railDifficulty : UsesMapRuntime(site) ? worksiteDifficulty : stockDifficulty;
            bool canChooseDifficulty = slot > 0 && !existing && !loadingSaveLabels;
            // A refreshed save can lock Difficulty while it owns the keyboard.
            // Return to the owning slot before WinForms auto-tabs into Window size.
            if (!canChooseDifficulty && mapDifficulty.ContainsFocus && selector != null && selector.CanFocus) {
                if (mapDifficulty.DroppedDown) mapDifficulty.DroppedDown = false;
                selector.Focus();
            }
            mapDifficulty.SetChoices(Difficulties.Select(L.T).ToArray(), savedDifficulty >= 0 ? savedDifficulty : newDifficulty);
            mapDifficulty.Enabled = canChooseDifficulty;
            sessionHint.Text = loadingSaveLabels ? L.T("Reading saves…") :
                site.Kind == WorksiteKind.Legacy ? L.T("Choose a map in Groundwork.") :
                slot == 0 ? L.T("Game menu opens Groundwork without choosing a save.") :
                !existing && site.Kind == WorksiteKind.Stock && (placementVariant || selector == saveSlot)
                    ? selector == saveSlot ? L.T("Play normal save…") : L.T("Open Your saves to use an existing MAIN MAP v2 save with these mods.") :
                existing ? L.T("Last saved ") + row.LastSaved + (String.IsNullOrEmpty(row.PlayTime) ? "" : "  ·  " + row.PlayTime + L.T(" played")) :
                L.T("Play solo opens this slot. Online co-op opens the game menu.");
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
            var site = worksites[selectedWorksiteIndex];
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
            var site = worksites[selectedWorksiteIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            PreloadSaves(true);
            busy = true;
            footer.Text = L.T("Reading local saves…");
            ShowDetail();
            try {
                var rows = await savePreview;
                if (rows != null && !IsDisposed) {
                    ShowSaveSlots(site.Name, rows, selector);
                    footer.Text = L.T("Local saves checked.");
                }
            } catch (Exception error) { FaultLog.Record("SaveBrowser.cs", error);
                footer.Text = error.Message;
                ShowMessages(L.T("Could not read saves"), new[] {error.Message});
            } finally {
                busy = false;
                if (!IsDisposed) ShowDetail();
            }
        }

        Mod ChooseVehicleToRemove(IWin32Window owner, List<Mod> removable) {
            using (var dialog = new Form { Text = L.T("Copy a save without a mod"), StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(475, 248), Padding = new Padding(16), BackColor = Sidebar, ForeColor = Ink,
                FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                var layout = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize);
                var detail = TextLabel(L.T("Choose a vehicle mod to remove from the copy. The launcher keeps your original save."), 10, Ink);
                detail.MaximumSize = new Size(438,0);
                var list = new ListBox { Dock = DockStyle.Fill, BackColor = PanelColor, ForeColor = Ink,
                    DisplayMember = "Name", AccessibleName = L.T("Vehicle mod to remove") };
                list.Items.AddRange(removable.Cast<object>().ToArray());
                list.SelectedIndex = 0;
                var actions = Inline();
                var cancel = Action(L.T("Cancel"));
                var copy = Action(L.T("Create copy"), true);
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

        Control BuildOnlinePanel(Worksite site) {
            var panel = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute,
                SizeType.Percent, SizeType.Absolute);
            Card(panel);
            panel.Padding = new Padding(19, 14, 19, 15);
            panel.RowStyles[0].Height = 46;
            panel.RowStyles[1].Height = 68;
            panel.RowStyles[2].Height = 67;
            panel.RowStyles[4].Height = 50;
            panel.Controls.Add(TextLabel(L.T("Online co-op"), 13.5f, Ink, FontStyle.Bold), 0, 0);
            var help = TextLabel(L.T("Choose Host or Join. Check setup codes first, then use the lobby code inside Groundwork."),
                10, Ink);
            help.AutoSize = false; help.Dock = DockStyle.Fill;
            panel.Controls.Add(help, 0, 1);
            var safety = TextLabel(L.T("Co-op is unverified with two players. Match the game build, worksite and mod packages. Mods are not sent automatically."),
                9, Fade);
            safety.AutoSize = false; safety.Dock = DockStyle.Fill;
            panel.Controls.Add(safety, 0, 2);
            var guide = Action(L.T("Set up co-op"), true);
            guide.Dock = DockStyle.Fill;
            guide.AutoSize = false;
            guide.Margin = Padding.Empty;
            guide.Click += async delegate { await OpenOnlineGuide(); };
            guide.Enabled = site.Kind != WorksiteKind.Legacy;
            panel.Controls.Add(guide, 0, 4);
            if (site.Kind == WorksiteKind.Legacy)
                help.Text = L.T("Online co-op is unavailable for legacy maps.");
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
                var change = Selector(L.T("Save worksite"), worksites.Select(w => w.Name).ToArray());
                change.SelectedIndex = selectedWorksiteIndex;
                change.Width = selector == saveSlot ? 170 : 238;
                change.Dock = DockStyle.None;
                change.SelectedIndexChanged += async delegate {
                    if (busy || change.SelectedIndex < 0) return;
                    selectedWorksiteIndex = change.SelectedIndex;
                    ShowDetail();
                    ShowWorkspace(false);
                    await ViewSaves();
                };
                var normal = NormalPlayButton();
                normal.Visible = selector == saveSlot;
                var titleLabel = TextLabel(L.T("Your saves"), selector == saveSlot ? 19 : 23, Ink, FontStyle.Bold);
                var heading = Header(titleLabel, change, normal);
                page.Controls.Add(heading, 0, 0);
                var layout = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
                Card(layout);
                layout.Padding = new Padding(9, 9, 9, 1);
                layout.RowStyles[0].Height = 0;
                layout.RowStyles[2].Height = 56;
                page.Controls.Add(layout, 0, 1);
                var rows = new PackageGrid { Name = "SaveRows", Dock = DockStyle.Fill, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                    RowHeadersVisible = false, ReadOnly = true, MultiSelect = false, AllowUserToAddRows = false,
                    AllowUserToDeleteRows = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                    BackgroundColor = PanelColor, BorderStyle = BorderStyle.None, EnableHeadersVisualStyles = false,
                    GridColor = Line, AccessibleName = L.T("Local save slots") };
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
                foreach (string title in new[] {L.T("Slot"), L.T("Save"), L.T("Map"), L.T("Difficulty"), L.T("Played"), L.T("Last saved")})
                    rows.Columns.Add(title, title);
                rows.Columns[0].AutoSizeMode = DataGridViewAutoSizeColumnMode.None;
                rows.Columns[0].Width = TextRenderer.MeasureText(rows.Columns[0].HeaderText, rows.Font).Width + 28;
                rows.Columns[4].FillWeight = 55;
                rows.Columns[5].FillWeight = 123;
                foreach (DataGridViewColumn column in rows.Columns)
                    column.SortMode = DataGridViewColumnSortMode.NotSortable;
                foreach (var save in saves)
                    rows.Rows.Add(save.Slot.ToString("00"), save.Exists ? save.Name : L.T("Empty"), save.Map, L.T(save.Difficulty),
                        save.PlayTime, save.LastSaved);
                int selectedRow = selector == null ? 0 : selector == stockSlot ? Math.Max(0, selector.SelectedIndex - 1) : selector.SelectedIndex;
                rows.CurrentCell = rows.Rows[selectedRow].Cells[0];
                layout.Controls.Add(rows, 0, 1);
                var actions = Inline();
                actions.Anchor = AnchorStyles.Left;
                actions.Margin = new Padding(13, 0, 0, 0);
                var site = worksites[selectedWorksiteIndex];
                var vehicles = VehiclesFor(site);
                var placements = MapPackagesFor(site).Where(m => !String.IsNullOrEmpty(m.MapTarget)).ToList();
                bool staged = UsesMapRuntime(site);
                var backup = Action(L.T("Back up slot"));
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
                        if (!dialog.IsDisposed) ShowMessages(L.T("Save backed up"), new[] { folder });
                    } catch (Exception error) { FaultLog.Record("SaveBrowser.cs", error); if (!dialog.IsDisposed) ShowMessages(L.T("Could not back up save"), new[] {error.Message}); }
                    finally { SaveOperation(false); }
                };
                actions.Controls.Add(backup);
                var removable = vehicles.Where(Store.CanRemoveFromSave).ToList();
                if (removable.Count > 0 && site.Kind != WorksiteKind.Legacy) {
                    var remove = Action(L.T("Copy without mod…"));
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
                            ShowMessages(L.T("Save copy created"), new[] {L.T("Use slot ") + destination.ToString("00") +
                                L.T(" to play without ") + target.Name + L.T(". The original save stays with the original mod selection.")});
                            EndSaveView();
                            PreloadSaves(true);
                        } catch (Exception error) { FaultLog.Record("SaveBrowser.cs", error);
                            if (!dialog.IsDisposed) ShowMessages(L.T("Could not remove the mod from this copy"), new[] {error.Message});
                        } finally { SaveOperation(false); }
                    };
                    actions.Controls.Add(remove);
                }
                if (selector != null) {
                    var use = Action(L.T("Use this slot"), true);
                    use.Click += delegate {
                        if (rows.CurrentRow == null) return;
                        SelectSaveSlot(selector, saves[rows.CurrentRow.Index].Slot);
                        EndSaveView();
                    };
                    actions.Controls.Add(use);
                    if (vehicles.Count > 0 || (staged && (site.Kind == WorksiteKind.Stock || Store.HasPreviousMapVersion(site.Map)))) {
                        var copy = Action(L.T("Copy a save…"));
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
                                if (sources.Count == 0) throw new IOException(L.T("No compatible saves were found for this worksite and vehicle selection."));
                                using (var sourceDialog = new Form {Text=L.T("Copy into slot ")+slot.ToString("00"), BackColor=Sidebar,
                                        ForeColor=Ink, StartPosition=FormStartPosition.CenterParent, Padding=new Padding(14),
                                        ClientSize=new Size(735,270), MinimumSize=new Size(520,200), MinimizeBox=false}) {
                                    var content = Stack(SizeType.AutoSize,SizeType.Percent,SizeType.AutoSize);
                                    content.Controls.Add(TextLabel(L.T("Choose the save to back up and copy into this session."),10,Fade),0,0);
                                    var list = new ListBox {Dock=DockStyle.Fill,BackColor=PanelColor,ForeColor=Ink,
                                        HorizontalScrollbar=true,AccessibleName=L.T("Compatible saves")};
                                    list.Items.AddRange(sources.Cast<object>().ToArray()); list.SelectedIndex=0;
                                    content.Controls.Add(FramedList(list),0,1);
                                    var buttons=Inline(); var cancel=Action(L.T("Cancel")); var accept=Action(L.T("Copy save"),true);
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
                            } catch (Exception error) { FaultLog.Record("SaveBrowser.cs", error); if (!dialog.IsDisposed) ShowMessages(L.T("Could not copy save"),new[] {error.Message}); }
                            finally { SaveOperation(false); }
                        };
                        heading.ColumnCount++;
                        heading.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                        copy.Anchor = AnchorStyles.Right;
                        copy.Margin = new Padding(10,0,0,0);
                        heading.Controls.Add(copy, 3, 0);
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
