using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        Button manageSpace;
        void OpenSpace() {
            if (busy) return;
            using (var window = new SpaceWindow(this)) window.ShowDialog(this);
        }

        // An independent modal keeps the play configuration intact during a scan.
        // Deletion requires a second, read-only review of every selected path.
        sealed class SpaceWindow : Form {
            readonly Store library;
            readonly string[] kinds = { "vehicle", "builder", "launcher", "update", "fleet", "download", "shader" };
            readonly string[] captions = { L.T("Vehicle builds"), L.T("Old builders"), L.T("Previous launchers"),
                L.T("Launcher updates"), L.T("Fleet copies"), L.T("Mod downloads"), L.T("Shader caches") };
            readonly HashSet<SpaceItem> chosen = new HashSet<SpaceItem>();
            readonly List<Button> groups = new List<Button>();
            readonly DataGridView list = new DataGridView();
            readonly Label total = OneLine("", Gold, 12), available = OneLine("", Fade), heading = OneLine("", Ink, 12);
            readonly Label note = OneLine("", Fade, 10), selected = OneLine("", Ink, 11);
            readonly Button apply = Action(L.T("Review selection"), true), back = Action(L.T("Close"));
            readonly Button refresh = Action(L.T("Refresh")), toggle = Action(L.T("Select all"));
            readonly CheckBox automatic = new CheckBox();
            readonly TableLayoutPanel columns = Across(269, -100);
            readonly TableLayoutPanel categories = Stack(Enumerable.Repeat(SizeType.Absolute, 7).ToArray());
            List<SpaceItem> items = new List<SpaceItem>();
            List<SpaceItem> visibleItems = new List<SpaceItem>();
            int group;
            bool reading, reviewing, rendering;
            string result = "";

            internal SpaceWindow(Launcher parent) {
                library = parent.store;
                Text = L.T("Space management");
                Name = "SpaceWindow";
                BackColor = BaseColor; ForeColor = Ink; Font = new Font("Segoe UI", 10);
                StartPosition = FormStartPosition.CenterParent; MinimizeBox = false;
                ShowInTaskbar = false; AutoScaleMode = AutoScaleMode.Dpi;
                MinimumSize = new Size(870, 573); ClientSize = new Size(960, 594);
                var frame = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Percent,
                                  SizeType.Absolute, SizeType.Absolute, SizeType.Absolute);
                frame.Padding = new Padding(22, 10, 22, 12);
                frame.RowStyles[0].Height = 53; frame.RowStyles[1].Height = 40;
                frame.RowStyles[3].Height = 37; frame.RowStyles[4].Height = 35; frame.RowStyles[5].Height = 55;
                Controls.Add(frame);
                var header = Header(TextLabel(Text, 19, Ink, FontStyle.Bold), refresh);
                frame.Controls.Add(header, 0, 0);
                var summary = Across(-61, -39);
                available.TextAlign = ContentAlignment.MiddleRight;
                summary.Controls.Add(total, 0, 0); summary.Controls.Add(available, 1, 0);
                frame.Controls.Add(summary, 0, 1);
                frame.Controls.Add(columns, 0, 2);
                categories.Margin = new Padding(0, 0, 15, 0);
                columns.Controls.Add(categories, 0, 0);
                for (int i = 0; i < kinds.Length; i++) {
                    int index = i;
                    categories.RowStyles[i].SizeType = SizeType.Percent;
                    categories.RowStyles[i].Height = 100f / kinds.Length;
                    var button = new Button { Dock = DockStyle.Fill, Margin = new Padding(0, 1, 0, 2),
                        TextAlign = ContentAlignment.MiddleLeft, FlatStyle = FlatStyle.Flat, ForeColor = Ink,
                        Padding = new Padding(10, 0, 4, 0), Cursor = Cursors.Hand, UseMnemonic = false,
                        Name = "Group_" + kinds[index], Text = captions[index], BackColor = Sidebar };
                    button.FlatAppearance.BorderSize = 0;
                    button.FlatAppearance.MouseOverBackColor = Line;
                    button.Click += delegate { group = index; result = ""; Render(); };
                    groups.Add(button);
                    categories.Controls.Add(button, 0, i);
                }
                var files = Stack(SizeType.Absolute, SizeType.Percent);
                files.RowStyles[0].Height = 44;
                var toolbar = Across(-100, 0);
                toolbar.Padding = new Padding(10, 0, 0, 0);
                toolbar.BackColor = PanelColor;
                toolbar.Controls.Add(heading, 0, 0);
                toggle.Anchor = AnchorStyles.Right;
                toggle.Name = "SelectGroup";
                toolbar.Controls.Add(toggle, 1, 0);
                files.Controls.Add(toolbar, 0, 0);
                SetupList();
                files.Controls.Add(list, 0, 1);
                columns.Controls.Add(files, 1, 0);
                note.Name = "SpaceMessage";
                frame.Controls.Add(note, 0, 3);
                automatic.Name = "AutomaticRetention";
                automatic.Checked = parent.settings.TrimBuildCache;
                automatic.Text = L.T("Keep only two builders and one launcher backup automatically");
                automatic.Dock = DockStyle.Fill; automatic.ForeColor = Ink;
                automatic.CheckedChanged += delegate {
                    if (rendering) return;
                    try {
                        using (Installation.Lock(library.Home)) {
                            var saved = library.Load();
                            saved.TrimBuildCache = automatic.Checked;
                            library.Save(saved);
                            parent.settings.TrimBuildCache = automatic.Checked;
                        }
                    } catch (Exception error) {
                        rendering = true; automatic.Checked = parent.settings.TrimBuildCache; rendering = false;
                        note.Text = error.Message; FaultLog.Record("Retention preference", error);
                    }
                };
                frame.Controls.Add(automatic, 0, 4);
                var buttons = Across(-100, 0, 0);
                buttons.Controls.Add(selected, 0, 0);
                back.Anchor = apply.Anchor = AnchorStyles.Right;
                apply.Name = "SpaceAction"; back.Name = "SpaceBack"; refresh.Name = "SpaceRefresh";
                apply.Margin = Padding.Empty;
                buttons.Controls.Add(back, 1, 0); buttons.Controls.Add(apply, 2, 0);
                frame.Controls.Add(buttons, 0, 5);
                toggle.Click += delegate {
                    bool clear = visibleItems.All(chosen.Contains);
                    foreach (var item in visibleItems)
                        if (clear) chosen.Remove(item); else chosen.Add(item);
                    Render();
                };
                back.Click += delegate {
                    if (reviewing) { reviewing = false; Render(); }
                    else Close();
                };
                CancelButton = back;
                back.DialogResult = DialogResult.None; // Back must leave a modal review open.
                refresh.Click += async delegate { await Run(false); };
                apply.Click += async delegate {
                    if (reading || chosen.Count == 0) return;
                    if (reviewing) await Run(true);
                    else { reviewing = true; Render(); back.Focus(); }
                };
                FormClosing += delegate(object sender, FormClosingEventArgs args) {
                    if (reading && reviewing && args.CloseReason == CloseReason.UserClosing) args.Cancel = true;
                };
                Shown += async delegate { await Run(false); };
            }
            static string SizeText(long bytes) {
                if (bytes == 0) return "0 B";
                var unit = bytes >= 1073741824 ? " GiB" : bytes >= 1048576 ? " MiB" : " KiB";
                return (bytes / (unit == " GiB" ? 1073741824d : unit == " MiB" ? 1048576d : 1024d))
                    .ToString("0.##", L.Culture) + unit;
            }
            void SetupList() {
                list.Name = "SpaceFiles"; list.Dock = DockStyle.Fill; list.Margin = Padding.Empty;
                list.BackgroundColor = Sidebar; list.BorderStyle = BorderStyle.None;
                list.GridColor = Line; list.CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal;
                list.EnableHeadersVisualStyles = false;
                list.ColumnHeadersBorderStyle = DataGridViewHeaderBorderStyle.None;
                list.RowHeadersVisible = list.AllowUserToResizeRows = list.AllowUserToAddRows =
                    list.AllowUserToDeleteRows = list.MultiSelect = false;
                list.DefaultCellStyle = new DataGridViewCellStyle { BackColor = Sidebar, ForeColor = Ink,
                    SelectionBackColor = Line, SelectionForeColor = Ink, Padding = new Padding(2, 0, 2, 0) };
                list.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle { BackColor = PanelColor,
                    ForeColor = Fade, SelectionBackColor = PanelColor, Padding = new Padding(2, 0, 2, 0) };
                list.SelectionMode = DataGridViewSelectionMode.FullRowSelect;
                list.ColumnHeadersHeight = 34; list.RowTemplate.Height = 35;
                list.Columns.Add(new DataGridViewCheckBoxColumn { Name = "Pick", Width = 36, HeaderText = "" });
                list.Columns.Add("Group", L.T("Group"));
                list.Columns.Add("Detail", L.T("File or folder"));
                list.Columns.Add("Date", L.T("Modified"));
                list.Columns.Add("Bytes", L.T("Size"));
                foreach (DataGridViewColumn col in list.Columns) {
                    col.ReadOnly = col.Index != 0; col.SortMode = DataGridViewColumnSortMode.NotSortable;
                }
                list.Columns["Detail"].AutoSizeMode = DataGridViewAutoSizeColumnMode.Fill;
                list.Columns["Group"].Width = 206;
                list.Columns["Date"].Width = 117; list.Columns["Bytes"].Width = 110;
                list.Columns["Bytes"].DefaultCellStyle.Alignment = DataGridViewContentAlignment.MiddleRight;
                list.Columns["Bytes"].HeaderCell.Style.Alignment = DataGridViewContentAlignment.MiddleRight;
                list.CurrentCellDirtyStateChanged += delegate {
                    if (list.IsCurrentCellDirty && !rendering) list.CommitEdit(DataGridViewDataErrorContexts.Commit);
                };
                list.CellValueChanged += delegate(object sender, DataGridViewCellEventArgs e) {
                    if (rendering || reviewing || reading || e.ColumnIndex != 0 || e.RowIndex < 0) return;
                    var row = list.Rows[e.RowIndex];
                    var item = row.Tag as SpaceItem;
                    if (item == null) return;
                    if (Convert.ToBoolean(row.Cells[0].Value)) chosen.Add(item); else chosen.Remove(item);
                    UpdateTotals();
                };
            }
            void UpdateTotals() {
                for (int i = 0; i < kinds.Length; ++i) {
                    var all = items.Where(x => x.Kind == kinds[i]).ToList();
                    int count = all.Count(chosen.Contains);
                    groups[i].Text = captions[i] + (count == 0 ? "" : "   ✓ " + count)
                        + (all.Count == 0 ? "    —" : "    " + SizeText(all.Sum(x => x.Bytes)));
                    groups[i].BackColor = group == i ? Selection : Sidebar;
                    groups[i].ForeColor = group == i ? Gold : all.Count > 0 ? Ink : Fade;
                }
                toggle.Text = visibleItems.Count > 0 && visibleItems.All(chosen.Contains) ?
                    L.T("Clear selection") : L.T("Select all");
                toggle.Enabled = !reading && visibleItems.Count != 0;
                selected.Text = String.Format("{0}   {1}    ·    {2}", L.T("Selected"), chosen.Count,
                    SizeText(chosen.Sum(x => x.Bytes)));
                apply.Enabled = !reading && chosen.Count > 0;
            }
            void Render() {
                rendering = true;
                list.SuspendLayout(); columns.SuspendLayout();
                try {
                    categories.Visible = !reviewing;
                    columns.ColumnStyles[0].Width = reviewing ? 0 : 269;
                    automatic.Visible = toggle.Visible = refresh.Visible = !reviewing;
                    list.Columns["Group"].Visible = reviewing;
                    list.Columns["Pick"].Visible = !reviewing;
                    heading.Text = reviewing ? L.T("Delete selected files?") : captions[group];
                    apply.Text = reviewing ? L.T("Delete files") : L.T("Review selection");
                    back.Text = reviewing ? L.T("Back") : L.T("Close");
                    list.Rows.Clear();
                    visibleItems = (reviewing ? chosen.AsEnumerable() : items.Where(x => x.Kind == kinds[group]))
                        .OrderBy(x => x.DateUtc).ThenBy(x => x.Path).ToList();
                    foreach (var item in visibleItems) {
                        int id = Array.IndexOf(kinds, item.Kind);
                        int index = list.Rows.Add(chosen.Contains(item), captions[id], item.Detail,
                            item.DateUtc.ToLocalTime().ToString("d", L.Culture), SizeText(item.Bytes));
                        var row = list.Rows[index]; row.Tag = item;
                        foreach (DataGridViewCell cell in row.Cells) cell.ToolTipText = item.Path;
                    }
                    list.ClearSelection();
                    total.Text = L.T("Space to reclaim") + "    " + SizeText(items.Sum(x => x.Bytes));
                    if (visibleItems.Count == 0) heading.Text = L.T("Nothing to remove.");
                    note.ForeColor = reviewing ? Gold : Fade;
                    note.Text = reviewing ? L.T("This cannot be undone.") + "  " + L.T("Saves, installed mods and the latest build are protected.") :
                        result != "" ? result : group == 6 ? L.T("Shader caches rebuild when you play.") :
                        group == 2 ? L.T("Latest launcher backup protected.") : L.T("Saves, installed mods and the latest build are protected.");
                    UpdateTotals();
                } finally { columns.ResumeLayout(true); list.ResumeLayout(true); rendering = false; }
            }
            async Task Run(bool remove) {
                if (reading) return;
                reading = true;
                var selection = chosen.ToList();
                apply.Enabled = refresh.Enabled = columns.Enabled = automatic.Enabled = false;
                back.Enabled = !remove;
                note.ForeColor = total.ForeColor = Gold;
                note.Text = total.Text = remove ? L.T("Removing files…") : L.T("Scanning files…");
                try {
                    result = "";
                    if (remove) {
                        var done = await Task.Run(() => library.RemoveSpace(selection));
                        result = L.T("Items removed") + "   " + done.Removed + "    ·    " + SizeText(done.Bytes) +
                            (done.Skipped == 0 ? "" : "    ·    " + L.T("Skipped") + "   " + done.Skipped);
                    }
                    var fresh = await Task.Run(() => library.ScanSpace());
                    if (IsDisposed) return;
                    if (items.Count == 0 && fresh.Count > 0) group = Array.IndexOf(kinds, fresh.OrderByDescending(x => x.Bytes).First().Kind);
                    items = fresh;
                    chosen.Clear();
                    reviewing = false;
                    var drive = new DriveInfo(Path.GetPathRoot(library.Home));
                    available.Text = drive.Name + "   " + L.T("Available") + "    " + SizeText(drive.AvailableFreeSpace);
                } catch (Exception error) {
                    FaultLog.Record("Manage space", error);
                    if (IsDisposed) return;
                    reviewing = false; items.Clear(); chosen.Clear();
                    result = remove ? error.Message : L.T("Couldn't finish the scan.");
                } finally {
                    if (!IsDisposed) {
                        reading = false;
                        refresh.Enabled = columns.Enabled = automatic.Enabled = back.Enabled = true;
                        Render();
                    }
                }
            }
        }
    }
}
