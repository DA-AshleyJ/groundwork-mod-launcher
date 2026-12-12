using System;
using System.Drawing;
using System.Linq;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        async Task BuildAndImportMod() {
            if (busy) return;
            string stage = Path.Combine(Path.GetTempPath(), "GroundworkAuthor-" + Guid.NewGuid().ToString("N"));
            string output = null;
            try {
                using (var dialog = new Form { Text = L.T("Build mod"), StartPosition = FormStartPosition.CenterParent,
                    BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(820, 485), Padding = new Padding(20),
                    FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                    var table = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 8 };
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                    for (int i = 0; i < 8; i++)
                        table.RowStyles.Add(i == 6 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.AutoSize));
                    dialog.Controls.Add(table);
                    var kind = Selector(L.T("Package type"), L.T("Vehicle model (GLB)"), L.T("Map export folder"), L.T("Placement or tool manifest (JSON)"));
                    table.Controls.Add(TextLabel(L.T("Package type"), 10, Ink), 0, 0);
                    table.Controls.Add(kind, 1, 0);
                    var vehicleType = Selector(L.T("Vehicle type"), VehicleTypes.Select(v => L.T(v[0])).ToArray());
                    vehicleType.SelectedIndex = Array.FindIndex(VehicleTypes, v => v[1] == "stock-wl-19");
                    var typeLabel = TextLabel(L.T("Vehicle type"), 10, Ink);
                    table.Controls.Add(typeLabel, 0, 1); table.Controls.Add(vehicleType, 1, 1);
                    var review = Action(L.T("Match nodes"));
                    table.Controls.Add(review, 2, 1);
                    var source = AuthorField(table, L.T("Source"), 3);
                    var name = AuthorField(table, L.T("Display name"), 4);
                    var id = AuthorField(table, L.T("Mod ID"), 5);
                    var browse = Action(L.T("Browse"));
                    table.Controls.Add(browse, 2, 3);
                    var guide = TextLabel("", 9, Fade);
                    guide.MaximumSize = new Size(480, 0);
                    guide.Margin = new Padding(3, 7, 3, 11);
                    table.Controls.Add(guide, 1, 2); table.SetColumnSpan(guide, 2);
                    var message = TextLabel("", 9, Gold);
                    message.MaximumSize = new Size(480, 0);
                    table.Controls.Add(message, 1, 6); table.SetColumnSpan(message, 2);
                    var build = Action(L.T("Build and import"), true);
                    table.Controls.Add(build, 1, 7);
                    dialog.AcceptButton = build;

                    if (category == "Maps") kind.SelectedIndex = 1;
                    else if (category != "All mods" && category != "Vehicles") kind.SelectedIndex = 2;
                    NodeReview report = null;
                    var choices = new Dictionary<string, int[]>();
                    Action resetNodes = delegate { report = null; choices.Clear(); message.Text = ""; };
                    Action updateType = delegate {
                        bool vehicle = kind.SelectedIndex == 0;
                        typeLabel.Visible = vehicleType.Visible = review.Visible = vehicle;
                        name.Parent.Visible = id.Parent.Visible = vehicle;
                        table.GetControlFromPosition(0, 4).Visible = vehicle;
                        table.GetControlFromPosition(0, 5).Visible = vehicle;
                        guide.Text = new[] {
                            VehicleTypes[vehicleType.SelectedIndex][1] == "wl19"
                                ? L.T("Legacy WL-19 packer. Use 14 separate mesh roots, up to 128 MiB.")
                                : id.Text.Trim() == "volvo-ewr130e" && VehicleTypes[vehicleType.SelectedIndex][1] == "stock-ex-25"
                                    ? L.T("Volvo EWR130E has a separate dealer entry. Use the modkit with a dealer thumbnail.")
                                : id.Text.Trim() == "johndeere50g" && VehicleTypes[vehicleType.SelectedIndex][1] == "stock-ex-20c"
                                    ? L.T("John Deere 50G has a separate dealer entry. Use the modkit with a dealer thumbnail.")
                                    : L.T("Replaces the selected stock model. No new dealer entry. ") +
                                      L.T("Match nodes checks names and texture UVs before building."),
                            L.T("Choose the extracted map folder with manifest.json, project.json and its terrain files."),
                            L.T("Choose a JSON manifest for items, production facilities, prefabs or a stored tool.")
                        }[kind.SelectedIndex];
                    };
                    updateType();
                    id.TextChanged += delegate { updateType(); };
                    vehicleType.SelectedIndexChanged += delegate { resetNodes(); updateType(); };
                    kind.SelectedIndexChanged += delegate {
                        source.Clear(); name.Clear(); id.Clear(); message.Text = "";
                        updateType();
                    };
                    browse.Click += delegate {
                        if (kind.SelectedIndex == 1) {
                            using (var picker = new FolderBrowserDialog { ShowNewFolderButton = false }) {
                                if (picker.ShowDialog(dialog) == DialogResult.OK) source.Text = picker.SelectedPath;
                            }
                        } else {
                            string filter = kind.SelectedIndex == 0 ? L.T("Binary glTF model|*.glb") : L.T("JSON mod manifest|*.json");
                            using (var picker = new OpenFileDialog { Filter = filter, CheckFileExists = true }) {
                                if (picker.ShowDialog(dialog) == DialogResult.OK) source.Text = picker.FileName;
                            }
                        }
                    };
                    source.TextChanged += delegate {
                        resetNodes();
                        if (kind.SelectedIndex != 0 || name.TextLength != 0 || !File.Exists(source.Text.Trim())) return;
                        name.Text = Path.GetFileNameWithoutExtension(source.Text.Trim()).Replace('_', ' ').Replace('-', ' ');
                    };
                    string lastSuggestion = "";
                    name.TextChanged += delegate {
                        if (kind.SelectedIndex != 0) return;
                        var suggested = Regex.Replace(name.Text.ToLowerInvariant(), @"[^a-z0-9]+", "-").Trim('-');
                        if (suggested.Length > 64) suggested = suggested.Substring(0, 64).TrimEnd('-');
                        if (id.TextLength == 0 || id.Text == lastSuggestion) id.Text = suggested;
                        lastSuggestion = suggested;
                    };

                    bool building = false;
                    dialog.FormClosing += delegate(object sender, FormClosingEventArgs e) { e.Cancel = building; };
                    Func<bool, Task> run = async reviewOnly => {
                        var input = source.Text.Trim();
                        int type = kind.SelectedIndex;
                        if (String.IsNullOrWhiteSpace(input)) { message.Text = L.T("Choose a source to build."); return; }
                        var command = new[] { "pack-vehicle", "pack-map", "pack-mod" }[type];
                        var extension = new[] { ".gwsvehicle", ".groundwork-simulator-map", ".gwsmod" }[type];
                        string candidate = Path.Combine(stage, Guid.NewGuid().ToString("N") + extension);
                        var args = new List<string> { "--author", command };
                        building = true;
                        table.Enabled = false;
                        try {
                            Directory.CreateDirectory(stage);
                            if (type == 0) {
                                string runtime = VehicleTypes[vehicleType.SelectedIndex][1];
                                message.Text = L.T("Checking model nodes…");
                                var result = await Task.Run(() => store.CallBuilder("--author", "inspect-vehicle",
                                    "--runtime", runtime, "--", input));
                                var scan = store.Json.Deserialize<NodeReview>(result);
                                bool fresh = report == null || report.identity != scan.identity || report.runtime != runtime;
                                if (fresh) {
                                    choices.Clear();
                                    foreach (var row in scan.rows)
                                        if (row.index >= 0) choices.Add(row.target, new[] { row.index });
                                }
                                report = scan;
                                bool missing = scan.rows.Any(r => r.required && !choices.ContainsKey(r.target));
                                bool renamed = scan.rows.Any(r => r.status == "Rename");
                                if (reviewOnly || missing || (fresh && renamed)) {
                                    var draft = new Dictionary<string, int[]>(choices);
                                    bool accepted = ReviewNodes(dialog, scan, draft, store, input, stage);
                                    if (!accepted) {
                                        report = null;
                                        message.Text = L.T("Node review cancelled. Your source is unchanged.");
                                        return;
                                    }
                                    choices = draft;
                                    message.Text = choices.Count + L.T(" parts matched. Changes apply to the package copy only.");
                                    if (reviewOnly) return;
                                }
                                string nodeMap = Path.Combine(stage, "nodes.json");
                                File.WriteAllText(nodeMap, store.Json.Serialize(new { scan.identity, runtime, choices }));
                                args.AddRange(new[] { "--runtime", runtime, "--node-map", nodeMap,
                                    "--name", name.Text.Trim(), "--id", id.Text.Trim() });
                                if (runtime == "wl19") args.Add("--normalise");
                            }
                            args.AddRange(new[] { "-o", candidate, "--", input });
                            message.Text = L.T("Checking the source and building the package…");
                            store.EnsureModsFolder(settings);
                            await Task.Run(() => store.CallBuilder(args.ToArray()));
                            if (!File.Exists(candidate)) throw new IOException(L.T("The mod builder did not produce a package."));
                            output = candidate;
                        } catch (Exception error) { FaultLog.Record("Authoring.cs", error);
                            message.Text = error.Message;
                        } finally {
                            building = false;
                            table.Enabled = true;
                        }
                        if (output != null) dialog.Close();
                    };
                    review.Click += async delegate { await run(true); };
                    build.Click += async delegate { await run(false); };
                    dialog.ShowDialog(this);
                }
                if (output != null) await ImportFiles(new[] { output }, "All mods");
            } finally {
                if (Directory.Exists(stage)) {
                    foreach (string package in Directory.GetFiles(stage)) File.Delete(package);
                    Directory.Delete(stage);
                }
            }
        }

        static TextBox AuthorField(TableLayoutPanel table, string label, int row) {
            var field = new TextBox { AccessibleName = label, Dock = DockStyle.Fill,
                BackColor = PanelColor, ForeColor = Ink, Margin = new Padding(3, 4, 3, 5) };
            table.Controls.Add(TextLabel(label, 10, Ink), 0, row);
            var frame = InputFrame(field);
            frame.Margin = new Padding(0, 3, 10, 5);
            table.Controls.Add(frame, 1, row);
            return field;
        }
    }
}
