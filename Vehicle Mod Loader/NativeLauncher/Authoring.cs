using System;
using System.Drawing;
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
                using (var dialog = new Form { Text = "Build mod", StartPosition = FormStartPosition.CenterParent,
                    BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(680, 365), Padding = new Padding(20),
                    FormBorderStyle = FormBorderStyle.FixedDialog, MinimizeBox = false, MaximizeBox = false }) {
                    var table = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 7 };
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 103));
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                    table.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                    for (int i = 0; i < 7; i++)
                        table.RowStyles.Add(i == 5 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.AutoSize));
                    dialog.Controls.Add(table);
                    var kind = Selector("Package type", "Vehicle model (GLB)", "Map export folder", "Placement or tool manifest (JSON)");
                    table.Controls.Add(TextLabel("Package type", 10, Ink), 0, 0);
                    table.Controls.Add(kind, 1, 0);
                    var source = AuthorField(table, "Source", 2);
                    var name = AuthorField(table, "Display name", 3);
                    var id = AuthorField(table, "Mod ID", 4);
                    var browse = Action("Browse");
                    table.Controls.Add(browse, 2, 2);
                    var guide = TextLabel("", 9, Fade);
                    guide.MaximumSize = new Size(480, 0);
                    guide.Margin = new Padding(3, 7, 3, 11);
                    table.Controls.Add(guide, 1, 1); table.SetColumnSpan(guide, 2);
                    var message = TextLabel("", 9, Gold);
                    message.MaximumSize = new Size(480, 0);
                    table.Controls.Add(message, 1, 5); table.SetColumnSpan(message, 2);
                    var build = Action("Build and import", true);
                    table.Controls.Add(build, 1, 6);
                    dialog.AcceptButton = build;

                    if (category == "Maps") kind.SelectedIndex = 1;
                    else if (category != "All mods" && category != "Vehicles") kind.SelectedIndex = 2;
                    Action updateType = delegate {
                        bool vehicle = kind.SelectedIndex == 0;
                        name.Parent.Visible = id.Parent.Visible = vehicle;
                        table.GetControlFromPosition(0, 3).Visible = vehicle;
                        table.GetControlFromPosition(0, 4).Visible = vehicle;
                        guide.Text = new[] {
                            "Use a GLB with the 14 named WL-19 meshes. The packer orders the roots for you.",
                            "Choose the extracted map folder with manifest.json, project.json and its terrain files.",
                            "Choose a JSON manifest for items, production facilities, prefabs or a stored tool."
                        }[kind.SelectedIndex];
                    };
                    updateType();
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
                            string filter = kind.SelectedIndex == 0 ? "Binary glTF model|*.glb" : "JSON mod manifest|*.json";
                            using (var picker = new OpenFileDialog { Filter = filter, CheckFileExists = true }) {
                                if (picker.ShowDialog(dialog) == DialogResult.OK) source.Text = picker.FileName;
                            }
                        }
                    };
                    source.TextChanged += delegate {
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
                    build.Click += async delegate {
                        var input = source.Text.Trim();
                        int type = kind.SelectedIndex;
                        var command = new[] { "pack-vehicle", "pack-map", "pack-mod" }[type];
                        var extension = new[] { ".gwsvehicle", ".groundwork-simulator-map", ".gwsmod" }[type];
                        string candidate = Path.Combine(stage, Guid.NewGuid().ToString("N") + extension);
                        string[] args = type == 0
                            ? new[] { "--author", command, "--normalise", "--name", name.Text.Trim(), "--id", id.Text.Trim(), "-o", candidate, "--", input }
                            : new[] { "--author", command, "-o", candidate, "--", input };
                        if (String.IsNullOrWhiteSpace(input)) { message.Text = "Choose a source to build."; return; }
                        building = true;
                        table.Enabled = false;
                        message.Text = "Checking the source and building the package…";
                        try {
                            store.EnsureModsFolder(settings);
                            Directory.CreateDirectory(stage);
                            await Task.Run(() => store.CallBuilder(args));
                            if (!File.Exists(candidate)) throw new IOException("The mod builder did not produce a package.");
                            output = candidate;
                        } catch (Exception error) {
                            message.Text = error.Message;
                        } finally {
                            building = false;
                            table.Enabled = true;
                        }
                        if (output != null) dialog.Close();
                    };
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
