using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Linq;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        static readonly string[][] VehicleTypes = {
            new[] { "Motor grader", "stock-motor-grader" },
            new[] { "Articulated hauler · AH-66", "stock-ah-66" },
            new[] { "Dozer · DZ-05", "stock-dz-05" },
            new[] { "Dozer · DZ-21", "stock-dz-21" },
            new[] { "Dozer · DZ-51", "stock-dz-51" },
            new[] { "Drill truck · DR-64", "stock-dr-64" },
            new[] { "Dump truck · DT-44", "stock-dt-44" },
            new[] { "Dump truck · DT-88", "stock-dt-88" },
            new[] { "Excavator · EX-20C", "stock-ex-20c" },
            new[] { "Excavator · EX-25", "stock-ex-25" },
            new[] { "Excavator · EX-25 LR", "stock-ex-25-lr" },
            new[] { "Excavator · EX-36", "stock-ex-36" },
            new[] { "Excavator · EX-76", "stock-ex-76" },
            new[] { "Excavator · EX-94", "stock-ex-94" },
            new[] { "Low loader", "stock-low-loader" },
            new[] { "Motorhome · RV-44", "stock-rv-44" },
            new[] { "Pickup · PU-44", "stock-pu-44" },
            new[] { "Platform trailer", "stock-platform-trailer" },
            new[] { "Tractor unit · TT-44C", "stock-tt-44c" },
            new[] { "Tractor unit · TT-64", "stock-tt-64" },
            new[] { "Tractor unit · TT-66", "stock-tt-66" },
            new[] { "Wheel loader · CAT 980C", "stock-cat980c" },
            new[] { "Wheel loader · WL-19", "stock-wl-19" },
            new[] { "Wheel loader · WL-19 (legacy 14-part model)", "wl19" }
        };

        public sealed class NodeRow {
            public string target { get; set; }
            public bool required { get; set; }
            public int index { get; set; }
            public string status { get; set; }
            public int[] suggestions { get; set; }
        }
        public sealed class NodeReview {
            public string identity { get; set; }
            public string runtime { get; set; }
            public string[] names { get; set; }
            public NodeRow[] rows { get; set; }
            public long size { get; set; }
        }

        static ListBox NodeList(string caption) {
            return new ListBox { AccessibleName = caption, Dock = DockStyle.Fill, BorderStyle = BorderStyle.None,
                Font = new Font("Segoe UI", 10), BackColor = InputColor, ForeColor = Ink, IntegralHeight = false,
                HorizontalScrollbar = true, Margin = new Padding(0, 6, 12, 8) };
        }

        static bool ReviewNodes(Form owner, NodeReview data, Dictionary<string, int[]> choices, Store store, string input, string stage) {
            using (var form = new Form { Text = L.T("Match vehicle nodes"), StartPosition = FormStartPosition.CenterParent,
                BackColor = Sidebar, ForeColor = Ink, ClientSize = new Size(850, 540), MinimumSize = new Size(690, 460),
                Padding = new Padding(20), MinimizeBox = false, MaximizeBox = false }) {
                var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 6 };
                layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 51));
                layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 49));
                foreach (int height in new[] { 34, 46, 0, 46, 55, 40 })
                    layout.RowStyles.Add(height == 0 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.Absolute, height));
                form.Controls.Add(layout);
                var summary = TextLabel("", 11, Ink, FontStyle.Bold);
                layout.Controls.Add(summary, 0, 0); layout.SetColumnSpan(summary, 2);
                layout.Controls.Add(TextLabel(L.T("Rig parts (* required)"), 10, Fade), 0, 1);
                var filter = new TextBox { AccessibleName = L.T("Filter source nodes"), Font = new Font("Segoe UI", 10) };
                var search = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, Margin = Padding.Empty };
                search.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
                search.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
                search.Controls.Add(TextLabel(L.T("Search"), 10, Fade), 0, 0); search.Controls.Add(InputFrame(filter), 1, 0);
                layout.Controls.Add(search, 1, 1);
                var targets = NodeList(L.T("Rig parts"));
                var sources = NodeList(L.T("Source nodes"));
                if (data.runtime != "wl19") sources.SelectionMode = SelectionMode.MultiExtended;
                layout.Controls.Add(targets, 0, 2); layout.Controls.Add(sources, 1, 2);
                var detail = TextLabel("", 9, Gold);
                detail.Dock = DockStyle.Fill; detail.AutoSize = false; detail.AutoEllipsis = true; detail.UseMnemonic = false;
                layout.Controls.Add(detail, 0, 3);
                var buttons = new FlowLayoutPanel { Dock = DockStyle.Fill, Margin = Padding.Empty };
                var assign = Action(L.T("Assign")); var clear = Action(L.T("Clear")); var explore = Action(L.T("Explore 3D"));
                buttons.Controls.Add(assign); buttons.Controls.Add(clear); buttons.Controls.Add(explore);
                layout.Controls.Add(buttons, 1, 3);
                var help = TextLabel(L.T("Only the package copy changes. Check left and right, scale and pivots. ") +
                    (data.runtime == "wl19" ? L.T("Each part needs its own mesh root.") :
                    L.T("Ctrl-select sibling nodes to group them. Tyre hints identify possible shells, not complete wheels.")), 9, Fade);
                help.Dock = DockStyle.Fill; help.AutoSize = false;
                layout.Controls.Add(help, 0, 4); layout.SetColumnSpan(help, 2);
                var done = Action(L.T("Use matches"), true); var cancel = Action(L.T("Cancel"));
                cancel.DialogResult = DialogResult.Cancel; form.CancelButton = cancel;
                layout.Controls.Add(done, 0, 5); layout.Controls.Add(cancel, 1, 5);
                var ids = new List<int>();
                Func<int, string> label = i => (String.IsNullOrEmpty(data.names[i]) ? L.T("(unnamed)") : data.names[i]) + "  #" + i;
                Func<NodeRow, string> caption = row => {
                    int[] selected;
                    var status = choices.TryGetValue(row.target, out selected)
                        ? (selected.Length == 1 ? label(selected[0]) : selected.Length + L.T(" grouped nodes"))
                        : (row.required || row.suggestions.Length != 0 ? L.T(row.status) : L.T("Optional"));
                    return (row.required ? "* " : "   ") + row.target + "   —   " + status;
                };
                Action update = delegate {
                    int required = data.rows.Count(r => r.required);
                    int matched = data.rows.Count(r => r.required && choices.ContainsKey(r.target));
                    summary.Text = matched + L.T(" of ") + required + L.T(" required parts matched     ·     ") + data.names.Length +
                        L.T(" source nodes     ·     ") + (data.size / 1048576.0).ToString("0.0") + " MiB";
                    done.Enabled = matched == required;
                };
                Action refresh = delegate {
                    if (targets.SelectedIndex < 0) return;
                    var row = data.rows[targets.SelectedIndex];
                    int[] current;
                    if (!choices.TryGetValue(row.target, out current)) current = new int[0];
                    var hints = new HashSet<int>(row.suggestions);
                    sources.BeginUpdate();
                    try {
                        ids.Clear(); sources.Items.Clear();
                        foreach (int i in current.Concat(row.suggestions).Concat(Enumerable.Range(0, data.names.Length)).Distinct()) {
                            string item = label(i);
                            if (item.IndexOf(filter.Text.Trim(), StringComparison.OrdinalIgnoreCase) < 0) continue;
                            ids.Add(i);
                            sources.Items.Add((hints.Contains(i) ? "•  " : "    ") + item);
                            if (current.Contains(i)) sources.SetSelected(ids.Count - 1, true);
                        }
                    } finally { sources.EndUpdate(); }
                    detail.Text = row.status == "Tyre hint" ? L.T("Possible tyre shells marked •. Check the axle and side.") :
                        row.suggestions.Length > 1 ? L.T("Multiple candidates. Check the nodes marked •.") :
                        L.T("Select a source node, then choose Assign.");
                };
                foreach (var row in data.rows) targets.Items.Add(caption(row));
                filter.TextChanged += delegate { refresh(); };
                targets.SelectedIndexChanged += delegate { filter.Clear(); refresh(); };
                Action changed = delegate {
                    int i = targets.SelectedIndex;
                    targets.Items[i] = caption(data.rows[i]); targets.SelectedIndex = i;
                    update(); refresh();
                };
                assign.Click += delegate {
                    var row = data.rows[targets.SelectedIndex];
                    var selected = sources.SelectedIndices.Cast<int>().Select(i => ids[i]).ToArray();
                    if (selected.Length == 0) { detail.Text = L.T("Select a source node first."); return; }
                    foreach (var other in choices)
                        if (row.target != other.Key && other.Value.Intersect(selected).Any()) {
                            detail.Text = L.T("Already assigned to ") + other.Key + L.T(". Clear that match first."); return;
                        }
                    choices[row.target] = selected;
                    changed();
                };
                explore.Click += async delegate {
                    explore.Enabled = false;
                    detail.Text = L.T("Preparing 3D node view…");
                    try {
                        string preview = Path.Combine(stage, "preview-" + Guid.NewGuid().ToString("N") + ".bin");
                        await Task.Run(() => store.CallBuilder("--author", "preview-vehicle", "--output", preview, "--", input));
                        int index = VehicleExplorer.Pick(form, preview, data.names);
                        if (index >= 0) {
                            filter.Clear();
                            int position = ids.IndexOf(index);
                            if (position >= 0) sources.SetSelected(position, true);
                            detail.Text = L.T("Selected ") + data.names[index] + " #" + index + L.T(". Choose Assign to use it.");
                        }
                    } catch (Exception error) { FaultLog.Record("VehicleNodeReview.cs", error); detail.Text = error.Message; }
                    finally { explore.Enabled = true; }
                };
                clear.Click += delegate { choices.Remove(data.rows[targets.SelectedIndex].target); changed(); };
                sources.DoubleClick += delegate { assign.PerformClick(); };
                done.Click += delegate { form.DialogResult = DialogResult.OK; };
                update();
                targets.SelectedIndex = Math.Max(0, Array.FindIndex(data.rows, r => r.required && !choices.ContainsKey(r.target)));
                return form.ShowDialog(owner) == DialogResult.OK;
            }
        }
    }
}
