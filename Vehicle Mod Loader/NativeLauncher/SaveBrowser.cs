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
        public string Name, Map, Difficulty, PlayTime, LastSaved;
    }

    internal sealed partial class Store {
        static readonly Regex SaveEntry = new Regex(
            @"(?ms)^[ \t]*(?<slot>10|[1-9])\s*:\s*SaveSlotEntry\(\s*(?<body>.*?)^[ \t]*\),");
        static readonly Regex SaveField = new Regex(
            @"(?m)^[ \t]*(?<key>save_name|map_name|difficulty|saved_unix_millis|play_time_seconds):[ \t]*(?:""(?<text>(?:[^""\\]|\\.)*)""|Some\((?<word>[A-Za-z]+)\)|(?<number>[0-9]+))[ \t]*,");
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
            string profile = null;
            string source = stagedMap || vehicles.Count > 0
                ? CompatibleGame(settings, allowSteam01410: true) : null;
            bool steam01410 = source != null && Hash(Path.Combine(source, "game.exe")) == Steam01410;
            if (stagedMap) {
                string stock = Path.Combine(source, "assets", "maps", "main-map.groundwork-simulator-map");
                string selected = map == null ? stock : map.File;
                string slug = MapPlacements.Slug(selected);
                var overlays = placements.Where(p => p.MapTarget == slug)
                    .OrderBy(p => p.Category, StringComparer.Ordinal).ThenBy(p => p.Id, StringComparer.Ordinal);
                profile = MapSaveProfile(stock, selected, overlays, vehicles, steam01410);
            }
            if (vehicles.Count == 0) return profile ?? "groundwork-simulator";
            var args = new List<string> {"--project", Project, "--save-profile-only"};
            if (steam01410) {
                if (profile != null) return profile;
                args.AddRange(new[] {"--steam-01410-fleet-profile", "--"});
                args.AddRange(vehicles.Select(mod => mod.Id));
                return CallBuilder(args.ToArray());
            }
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
            var rows = loadingSaveLabels ? Enumerable.Repeat("Reading saves…", 10).ToArray() :
                loadedSlots == null ? Enumerable.Range(1, 10).Select(slot => "Slot " + slot.ToString("00")).ToArray() :
                loadedSlots.Select(row => SlotLabel(row) + (row.Exists ? row.Name + " · " + SaveTiming(row) : "Empty")).ToArray();
            foreach (var selector in new[] {saveSlot, mapSlot, stockSlot}) {
                selector.Enabled = !loadingSaveLabels;
                if (selector.DroppedDown) continue;
                var choices = selector == stockSlot ? new[] {loadingSaveLabels ? "Reading saves…" : "Game menu"}.Concat(rows).ToArray() : rows;
                selector.SetChoices(choices, Math.Max(selector.SelectedIndex, 0));
                int preferred = choices.Max(choice => TextRenderer.MeasureText(choice, selector.Font).Width) + 25;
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
            bool placementVariant = AvailablePlacements(site).Any(IsSessionSelected);
            int savedDifficulty = existing ? Array.IndexOf(Difficulties, row.Difficulty) : -1;
            int newDifficulty = UsesMapRuntime(site) ? worksiteDifficulty : stockDifficulty;
            mapDifficulty.SetChoices(Difficulties, savedDifficulty >= 0 ? savedDifficulty : newDifficulty);
            mapDifficulty.Enabled = slot > 0 && !existing && !loadingSaveLabels;
            sessionHint.Text = loadingSaveLabels ? "Reading saves…" :
                site.Kind == WorksiteKind.Legacy ? "Choose a map in Groundwork." :
                slot == 0 ? "Game menu opens Groundwork without choosing a save." :
                placementVariant && !existing ? "Placement mods create a map variant with its own saves." :
                existing ? SaveTiming(row) + "  ·  Uses saved difficulty" :
                "Play solo opens this slot. Online co-op opens the game menu.";
        }

        void RenderRecentSaves(List<SaveSummary> rows, string emptyMessage) {
            recentSaves.SuspendLayout();
            while (recentSaves.Controls.Count > 0) recentSaves.Controls[0].Dispose();
            var latest = (rows ?? new List<SaveSummary>()).Where(row => row.Exists)
                .OrderByDescending(row => row.LastSavedAt).ThenBy(row => row.Slot).Take(3).ToList();
            if (latest.Count == 0) {
                var hint = TextLabel(emptyMessage, 9, Fade);
                hint.Margin = new Padding(0, 6, 0, 0);
                recentSaves.Controls.Add(hint, 0, 0);
            }
            var site = worksites[launchTarget.SelectedIndex];
            var selector = SlotSelector(site, VehiclesFor(site));
            for (int index = 0; index < latest.Count; index++) {
                var row = latest[index];
                var button = Action(SlotLabel(row) + row.Name + "\r\n" + SaveTiming(row));
                button.AutoSize = false;
                button.UseCompatibleTextRendering = true;
                button.Dock = DockStyle.Fill;
                button.TextAlign = ContentAlignment.MiddleLeft;
                button.Margin = new Padding(0, 0, 0, 3);
                button.Enabled = selector != null;
                button.Click += delegate {
                    if (busy || selector == null) return;
                    SelectSaveSlot(selector, row.Slot);
                    footer.Text = "Selected " + row.Name + " in slot " + row.Slot.ToString("00") + ".";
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

        void ShowSaveSlots(string worksite, List<SaveSummary> saves, LauncherSelector selector) {
            using (var dialog = new Form { Text = "Saves · " + worksite, StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(790, 458), MinimumSize = new Size(665, 380), Padding = new Padding(18),
                BackColor = Sidebar, ForeColor = Ink, MinimizeBox = false }) {
                var layout = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize);
                var hint = TextLabel(selector == null ? "Choose the save in Groundwork." :
                    "Select a slot for your next solo launch.", 10, Fade);
                hint.Margin = new Padding(0, 0, 0, 11);
                layout.Controls.Add(hint, 0, 0);
                var rows = new DataGridView { Dock = DockStyle.Fill, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                    RowHeadersVisible = false, ReadOnly = true, MultiSelect = false, AllowUserToAddRows = false,
                    AllowUserToDeleteRows = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect,
                    BackgroundColor = PanelColor, BorderStyle = BorderStyle.None, EnableHeadersVisualStyles = false,
                    GridColor = Line, AccessibleName = "Local save slots" };
                rows.DefaultCellStyle = new DataGridViewCellStyle { ForeColor = Ink, BackColor = PanelColor,
                    SelectionBackColor = Selection, SelectionForeColor = Ink };
                rows.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle { ForeColor = Fade, BackColor = BaseColor };
                rows.RowTemplate.Height = 30;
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
                actions.Margin = new Padding(0, 10, 0, 0);
                var close = Action("Close");
                close.DialogResult = DialogResult.Cancel;
                actions.Controls.Add(close);
                if (selector != null) {
                    var use = Action("Use this slot", true);
                    use.Click += delegate {
                        if (rows.CurrentRow == null) return;
                        SelectSaveSlot(selector, saves[rows.CurrentRow.Index].Slot);
                        dialog.Close();
                    };
                    actions.Controls.Add(use);
                }
                layout.Controls.Add(actions, 0, 2);
                dialog.Controls.Add(layout);
                dialog.CancelButton = close;
                dialog.ShowDialog(this);
            }
        }
    }
}
