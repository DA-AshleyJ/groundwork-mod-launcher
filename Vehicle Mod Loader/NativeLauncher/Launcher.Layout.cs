using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Collections.Generic;
using System.Linq;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        Panel playWorkspace;
        TableLayoutPanel libraryWorkspace;
        Button playTab, modsTab;
        CoverImage worksiteImage;
        Label worksiteName, packageCount;
        TableLayoutPanel recentSaves;
        Panel mapArtwork;
        Label librarySummary;
        LauncherSelector saveSlot, mapSlot, stockSlot;
        ComboBox sessionWindow;
        TableLayoutPanel sessionOptions, soloSlotField, difficultyField;
        CheckBox sessionSafe;
        Button onlinePlay, saveInfoButton;
        TextBox search;
        LauncherSelector libraryFilter, launchTarget, mapDifficulty;
        static readonly string[] Difficulties = {"Normal", "Easy", "Realistic", "Creative"};
        int stockDifficulty = 3, worksiteDifficulty;
        List<Worksite> worksites;
        Label resultCount, emptyLibrary, sessionHint;
        CheckedListBox sessionPackages;
        readonly Dictionary<string, bool> sessionSelections = new Dictionary<string, bool>(StringComparer.Ordinal);
        bool updatingSessionPackages;
        Button viewImage;

        static void Soften(Control control, int radius) {
            control.SizeChanged += delegate {
                if (control.Width < 2 || control.Height < 2) return;
                int curve = Math.Min(radius * 2, Math.Min(control.Width, control.Height));
                using (var path = new GraphicsPath()) {
                    var bounds = new Rectangle(0, 0, control.Width - 1, control.Height - 1);
                    path.AddArc(bounds.Left, bounds.Top, curve, curve, 180, 90);
                    path.AddArc(bounds.Right - curve, bounds.Top, curve, curve, 270, 90);
                    path.AddArc(bounds.Right - curve, bounds.Bottom - curve, curve, curve, 0, 90);
                    path.AddArc(bounds.Left, bounds.Bottom - curve, curve, curve, 90, 90);
                    path.CloseFigure();
                    var old = control.Region;
                    control.Region = new Region(path);
                    if (old != null) old.Dispose();
                }
            };
        }

        static TableLayoutPanel Stack(params SizeType[] rows) {
            var panel = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = rows.Length,
                Margin = Padding.Empty };
            foreach (var row in rows)
                panel.RowStyles.Add(new RowStyle(row, row == SizeType.Percent ? 100 : 0));
            return panel;
        }

        static FlowLayoutPanel Inline() {
            return new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                WrapContents = false, Margin = Padding.Empty };
        }

        void Build() {
            var root = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
            root.RowStyles[0].Height = 67;
            root.RowStyles[2].Height = 34;
            Controls.Add(root);

            var header = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1,
                Margin = Padding.Empty, Padding = new Padding(20, 0, 18, 0), BackColor = Sidebar };
            header.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 324));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            header.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            var brand = Inline();
            brand.Anchor = AnchorStyles.Left;
            var mark = new Panel { Size = new Size(36, 34), BackColor = Gold, Margin = new Padding(0, 0, 12, 0) };
            mark.Paint += delegate(object sender, PaintEventArgs e) {
                using (var line = new Pen(BaseColor, 2.5f)) {
                    e.Graphics.DrawLines(line, new[] {new Point(6, 22), new Point(13, 12),
                        new Point(19, 17), new Point(28, 8), new Point(30, 10)});
                    e.Graphics.DrawLine(line, 6, 26, 30, 26);
                }
            };
            Soften(mark, 11);
            var brandText = TextLabel("Groundwork Mod Launcher", 14, Ink, FontStyle.Bold);
            brandText.Margin = new Padding(0, 4, 0, 0);
            brand.Controls.Add(mark);
            brand.Controls.Add(brandText);
            header.Controls.Add(brand, 0, 0);

            var tabs = Inline();
            tabs.Anchor = AnchorStyles.Left;
            playTab = Action("Play");
            modsTab = Action("Mods");
            foreach (var tab in new[] {playTab, modsTab}) tab.Padding = new Padding(21, 0, 21, 0);
            playTab.Click += delegate { ShowWorkspace(false); };
            modsTab.Click += delegate { ShowWorkspace(true); };
            tabs.Controls.AddRange(new Control[] {playTab, modsTab});
            header.Controls.Add(tabs, 1, 0);
            configure = Action("Launcher settings");
            configure.Anchor = AnchorStyles.Right;
            configure.Margin = Padding.Empty;
            configure.Click += delegate { OpenSettings(); };
            var headerActions = Inline();
            headerActions.Anchor = AnchorStyles.Right;
            pendingMods = Action("Mod updates", true);
            pendingMods.Visible = false;
            pendingMods.Click += delegate { BrowseGitHubMods(); };
            pendingLauncher = Action("Update launcher", true);
            pendingLauncher.Visible = false;
            pendingLauncher.Click += async delegate { await OpenLauncherUpdate(); };
            headerActions.Controls.AddRange(new Control[] {pendingMods, pendingLauncher, configure});
            header.Controls.Add(headerActions, 2, 0);
            root.Controls.Add(header, 0, 0);

            var workspace = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty };
            root.Controls.Add(workspace, 0, 1);
            var body = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1, Margin = Padding.Empty };
            body.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 174));
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 61));
            body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 39));
            libraryWorkspace = body;
            workspace.Controls.Add(body);

            var rail = Stack(SizeType.AutoSize, SizeType.Percent);
            rail.BackColor = Sidebar;
            rail.Padding = new Padding(12, 20, 12, 12);
            var railTitle = TextLabel("Categories", 10, Fade, FontStyle.Bold);
            railTitle.Margin = new Padding(8, 0, 0, 12);
            rail.Controls.Add(railTitle, 0, 0);
            var navList = Stack(Enumerable.Repeat(SizeType.Absolute, Store.Categories.Length + 1).ToArray());
            navList.Dock = DockStyle.Top;
            navList.Height = 39 * (Store.Categories.Length + 1);
            foreach (string entry in new[] {"All mods", "Vehicles", "Maps", "Items", "Production Facilities", "Prefabs", "Scripts / Tools"}) {
                string value = entry;
                var nav = Action(entry);
                nav.AutoSize = false;
                nav.Dock = DockStyle.Fill;
                nav.TextAlign = ContentAlignment.MiddleLeft;
                nav.Padding = new Padding(8, 0, 0, 0);
                nav.Margin = new Padding(0, 0, 0, 3);
                nav.FlatAppearance.MouseOverBackColor = Line;
                nav.Click += delegate { ShowCategory(value); };
                navList.RowStyles[navigation.Count].Height = 39;
                navList.Controls.Add(nav, 0, navigation.Count);
                navigation[value] = nav;
            }
            rail.Controls.Add(navList, 0, 1);
            body.Controls.Add(rail, 0, 0);

            var library = Stack(SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize, SizeType.Absolute, SizeType.AutoSize, SizeType.Percent);
            library.Padding = new Padding(22, 18, 20, 14);
            library.RowStyles[3].Height = 48;
            var heading = Stack(SizeType.AutoSize, SizeType.AutoSize);
            heading.AutoSize = true;
            heading.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            title = TextLabel("", 23, Ink, FontStyle.Bold);
            subtitle = TextLabel("", 9.5f, Fade);
            subtitle.Dock = DockStyle.Fill;
            subtitle.AutoSize = false;
            subtitle.AutoEllipsis = true;
            subtitle.Height = 23;
            subtitle.Margin = new Padding(0, 4, 0, 12);
            heading.Controls.Add(title, 0, 0);
            heading.Controls.Add(subtitle, 0, 1);
            library.Controls.Add(heading, 0, 0);
            librarySummary = TextLabel("", 9, Fade);
            librarySummary.Margin = new Padding(0, 0, 0, 7);
            library.Controls.Add(librarySummary, 0, 1);

            var libraryToolbar = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true,
                WrapContents = true, Margin = new Padding(0, 3, 0, 5) };
            githubMods = Action("GitHub mods", true);
            githubMods.Click += delegate { BrowseGitHubMods(); };
            import = Action("Install from file");
            import.AccessibleDescription = "Choose a Groundwork package, or drag one onto the launcher window.";
            import.Click += async delegate { await ImportMods(); };
            uninstall = Action("Uninstall");
            uninstall.Click += async delegate { await UninstallPackage(Selected, this); };
            authorMod = Action("Build mod…");
            authorMod.Click += async delegate { await BuildAndImportMod(); };
            openMods = Action("Open folder");
            openMods.Click += delegate {
                try { Process.Start("explorer.exe", "\"" + store.EnsureModsFolder(settings) + "\""); }
                catch (Exception error) { footer.Text = error.Message; }
            };
            refreshMods = Action("Refresh");
            refreshMods.Click += async delegate { await RefreshLibrary(false); };
            checkUpdates = Action("Check for updates");
            checkUpdates.Click += async delegate { await CheckForGitHubUpdates(true); };
            libraryToolbar.Controls.AddRange(new Control[] {githubMods, import, uninstall, authorMod, openMods, refreshMods, checkUpdates});
            library.Controls.Add(libraryToolbar, 0, 2);

            var filters = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1,
                Margin = Padding.Empty, Padding = new Padding(0, 4, 0, 4) };
            filters.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            filters.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            filters.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 143));
            var searchPanel = new Panel { BackColor = PanelColor, Dock = DockStyle.Fill,
                Margin = new Padding(0, 4, 10, 4) };
            Soften(searchPanel, 12);
            var searchLabel = new Label { Text = "Search", Dock = DockStyle.Left, Width = 58,
                ForeColor = Fade, Padding = new Padding(9, 0, 0, 0),
                TextAlign = ContentAlignment.MiddleLeft };
            var searchArea = new Panel { Dock = DockStyle.Fill, Padding = new Padding(0, 8, 8, 0) };
            search = new TextBox { BorderStyle = BorderStyle.None, BackColor = PanelColor, ForeColor = Ink,
                Dock = DockStyle.Top, Margin = Padding.Empty, AccessibleName = "Search mod packages" };
            search.TextChanged += delegate { RefreshRows(); };
            searchLabel.Click += delegate { search.Focus(); };
            search.KeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.KeyCode == Keys.Escape && search.Text.Length > 0) { search.Clear(); e.SuppressKeyPress = true; }
                if (e.KeyCode == Keys.Down && grid.Rows.Count > 0) { grid.Focus(); e.SuppressKeyPress = true; }
            };
            searchArea.Controls.Add(search);
            searchPanel.Controls.Add(searchArea);
            searchPanel.Controls.Add(searchLabel);
            filters.Controls.Add(searchPanel, 0, 0);
            libraryFilter = Selector("Filter by library status", "All statuses", "Enabled", "Disabled", "On demand / stored");
            libraryFilter.Margin = new Padding(0, 5, 0, 0);
            libraryFilter.SelectedIndexChanged += delegate { RefreshRows(); };
            filters.Controls.Add(libraryFilter, 1, 0);
            library.Controls.Add(filters, 0, 3);

            resultCount = TextLabel("", 9, Fade);
            resultCount.Margin = new Padding(0, 0, 0, 8);
            library.Controls.Add(resultCount, 0, 4);
            var librarySurface = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty, BackColor = PanelColor };
            Soften(librarySurface, 16);
            BuildGrid();
            emptyLibrary = new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter,
                ForeColor = Fade, BackColor = PanelColor, AccessibleName = "Empty mod library message" };
            librarySurface.Controls.Add(emptyLibrary);
            librarySurface.Controls.Add(grid);
            library.Controls.Add(librarySurface, 0, 5);
            body.Controls.Add(library, 1, 0);

            var right = Stack(SizeType.Percent);
            right.Padding = new Padding(0, 17, 14, 14);
            var details = Stack(SizeType.AutoSize, SizeType.Absolute, SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize,
                SizeType.AutoSize);
            details.BackColor = PanelColor;
            details.Margin = Padding.Empty;
            details.Padding = new Padding(18, 18, 18, 16);
            Soften(details, 16);
            detailKind = TextLabel("", 9, Fade, FontStyle.Bold);
            detailKind.Margin = new Padding(0, 0, 0, 7);
            details.Controls.Add(detailKind, 0, 0);
            preview = new CoverImage { Dock = DockStyle.Fill,
                BackColor = BaseColor, Margin = new Padding(0, 0, 0, 7), Cursor = Cursors.Hand };
            Soften(preview, 10);
            preview.Click += delegate { ShowModImage(); };
            details.Controls.Add(preview, 0, 1);
            detailTitle = TextLabel("", 16, Ink, FontStyle.Bold);
            detailTitle.MaximumSize = new Size(300, 0);
            details.Controls.Add(detailTitle, 0, 2);
            detailStatus = TextLabel("", 9, Green, FontStyle.Bold);
            detailStatus.Margin = new Padding(0, 4, 0, 5);
            details.Controls.Add(detailStatus, 0, 3);
            detailBody = TextLabel("", 9, Fade);
            detailBody.MaximumSize = new Size(262, 0);
            detailBody.Margin = new Padding(0, 0, 0, 7);
            details.Controls.Add(detailBody, 0, 4);
            var detailActions = Inline();
            toggle = Action("Enable"); toggle.Click += delegate { Toggle(); };
            tool = Action("Show file"); tool.Click += delegate { OpenSelected(); };
            viewImage = Action("Full image");
            viewImage.Click += delegate { ShowModImage(); };
            foreach (var action in new[] {toggle, tool, viewImage}) {
                action.Padding = new Padding(8, 0, 8, 0);
                action.Margin = new Padding(0, 0, 6, 0);
            }
            detailActions.Controls.AddRange(new Control[] {toggle, tool, viewImage});
            details.Controls.Add(detailActions, 0, 5);
            right.Controls.Add(details, 0, 0);
            details.SizeChanged += delegate { if (preview.Image != null) UpdateImage(Selected); };
            body.Controls.Add(right, 2, 0);
            playWorkspace = new Panel { Dock = DockStyle.Fill };
            BuildSession(playWorkspace);
            workspace.Controls.Add(playWorkspace);

            var statusBar = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1,
                BackColor = Sidebar, Padding = new Padding(15, 1, 8, 1), Margin = Padding.Empty };
            statusBar.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            statusBar.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            statusBar.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            footer = new Label { Dock = DockStyle.Fill, ForeColor = Fade, AutoEllipsis = true,
                TextAlign = ContentAlignment.MiddleLeft, Margin = Padding.Empty };
            issuesButton = Action("Folder issues");
            issuesButton.Anchor = AnchorStyles.Right;
            issuesButton.Visible = false;
            issuesButton.Click += delegate { ShowMessages("Mods folder issues", issues); };
            statusBar.Controls.Add(footer, 0, 0);
            statusBar.Controls.Add(issuesButton, 1, 0);
            root.Controls.Add(statusBar, 0, 2);
            ShowWorkspace(false);
        }

        void ShowWorkspace(bool library) {
            libraryWorkspace.Visible = library;
            playWorkspace.Visible = !library;
            playTab.BackColor = library ? Sidebar : Line;
            playTab.ForeColor = library ? Ink : Gold;
            modsTab.BackColor = library ? Line : Sidebar;
            modsTab.ForeColor = library ? Gold : Ink;
            if (library) libraryWorkspace.BringToFront();
            else playWorkspace.BringToFront();
        }

        static ComboBox WindowSizeSelector(string current) {
            var selector = new ComboBox {
                AccessibleName = "Game window size",
                AccessibleDescription = "Choose a preset or type a width and height such as 1920x1080.",
                DropDownStyle = ComboBoxStyle.DropDown, Dock = DockStyle.Top, Margin = Padding.Empty,
                FlatStyle = FlatStyle.Flat, BackColor = Line, ForeColor = Ink, MaxDropDownItems = 12, MaxLength = 32
            };
            selector.Items.AddRange(Store.Sizes);
            selector.Text = Store.WindowSize(current) ?? Store.Sizes[1];
            return selector;
        }

        sealed class LauncherSelector : ComboBox {
            bool updatingChoices;

            public LauncherSelector(string name, string[] choices) {
                AccessibleName = name;
                Dock = DockStyle.Top;
                Margin = Padding.Empty;
                DropDownStyle = ComboBoxStyle.DropDownList;
                FlatStyle = FlatStyle.Flat;
                DrawMode = DrawMode.OwnerDrawFixed;
                ItemHeight = 25;
                MaxDropDownItems = 10;
                BackColor = Line;
                ForeColor = Ink;
                SetChoices(choices, 0);
            }

            public void SetChoices(string[] choices, int index) {
                if (Items.Cast<string>().SequenceEqual(choices) && SelectedIndex == index) return;
                updatingChoices = true;
                BeginUpdate();
                try {
                    Items.Clear();
                    Items.AddRange(choices);
                    SelectedIndex = index;
                } finally {
                    EndUpdate();
                    updatingChoices = false;
                }
            }

            protected override void OnSelectedIndexChanged(EventArgs e) {
                if (updatingChoices) return;
                base.OnSelectedIndexChanged(e);
            }

            protected override void OnDrawItem(DrawItemEventArgs e) {
                bool highlighted = (e.State & DrawItemState.Selected) != 0;
                bool field = (e.State & DrawItemState.ComboBoxEdit) != 0;
                var background = field ? Line : highlighted ? Selection : PanelColor;
                using (var fill = new SolidBrush(background)) e.Graphics.FillRectangle(fill, e.Bounds);
                if (e.Index >= 0 && e.Index < Items.Count) {
                    var text = Rectangle.Inflate(e.Bounds, -7, 0);
                    TextRenderer.DrawText(e.Graphics, GetItemText(Items[e.Index]), Font, text, Enabled ? Ink : Fade,
                        TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
                }
                e.DrawFocusRectangle();
            }
        }

        static LauncherSelector Selector(string name, params string[] options) {
            return new LauncherSelector(name, options);
        }

        sealed class CoverImage : PictureBox {
            public bool Fit { get; set; }
            protected override void OnPaint(PaintEventArgs e) {
                if (Image == null || Width <= 0 || Height <= 0) return;
                if (Fit) {
                    float fit = Math.Min((Width - 20f) / Image.Width, (Height - 14f) / Image.Height);
                    var target = new RectangleF((Width - Image.Width * fit) / 2, (Height - Image.Height * fit) / 2,
                        Image.Width * fit, Image.Height * fit);
                    e.Graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                    e.Graphics.DrawImage(Image, target);
                    return;
                }
                float scale = Math.Max((float)Width / Image.Width, (float)Height / Image.Height);
                float width = Width / scale, height = Height / scale;
                e.Graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                e.Graphics.DrawImage(Image, new Rectangle(0, 0, Width, Height),
                    new RectangleF((Image.Width - width) / 2, (Image.Height - height) / 2, width, height), GraphicsUnit.Pixel);
            }
        }

        void BuildGrid() {
            grid = new DataGridView { Dock = DockStyle.Fill, BackgroundColor = PanelColor, BorderStyle = BorderStyle.None,
                GridColor = Line, CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal,
                EnableHeadersVisualStyles = false, ColumnHeadersBorderStyle = DataGridViewHeaderBorderStyle.None,
                AllowUserToAddRows = false, AllowUserToDeleteRows = false, AllowUserToResizeRows = false, ReadOnly = true,
                RowHeadersVisible = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect, MultiSelect = false,
                Margin = Padding.Empty, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                AccessibleName = "Mod packages" };
            grid.RowTemplate.Height = 44;
            grid.ColumnHeadersHeight = 36;
            grid.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle { BackColor = Sidebar, ForeColor = Fade,
                SelectionBackColor = Sidebar, SelectionForeColor = Fade,
                Font = new Font("Segoe UI Semibold", 9f), Padding = new Padding(9, 0, 0, 0) };
            grid.DefaultCellStyle = new DataGridViewCellStyle { BackColor = PanelColor, ForeColor = Ink,
                SelectionBackColor = Selection, SelectionForeColor = Ink, Padding = new Padding(9, 0, 3, 0) };
            grid.Columns.Add(new DataGridViewCheckBoxColumn {
                Name = "enabled", HeaderText = "", Width = 39, AutoSizeMode = DataGridViewAutoSizeColumnMode.None,
                ThreeState = true, ToolTipText = "Enable or disable the package. Space toggles the selected row."
            });
            grid.Columns.Add("name", "Package");
            grid.Columns.Add("category", "Category");
            grid.Columns.Add("status", "Status");
            grid.Columns["name"].FillWeight = 48;
            grid.Columns["category"].FillWeight = 31;
            grid.Columns["status"].FillWeight = 21;
            foreach (DataGridViewColumn column in grid.Columns)
                column.SortMode = DataGridViewColumnSortMode.NotSortable;
            grid.CurrentCellChanged += delegate { if (!refreshing) ShowDetail(); };
            grid.CellPainting += PaintPackageCheck;
            grid.CellClick += delegate(object sender, DataGridViewCellEventArgs e) {
                if (e.RowIndex >= 0 && e.ColumnIndex == grid.Columns["enabled"].Index)
                    Toggle(grid.Rows[e.RowIndex].Tag as Mod);
            };
            grid.KeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.KeyCode == Keys.Space) { Toggle(); e.SuppressKeyPress = true; }
            };
        }

        void PaintPackageCheck(object sender, DataGridViewCellPaintingEventArgs e) {
            if (e.RowIndex < 0 || e.ColumnIndex != grid.Columns["enabled"].Index) return;
            e.Paint(e.CellBounds, DataGridViewPaintParts.Background | DataGridViewPaintParts.SelectionBackground |
                DataGridViewPaintParts.Border | DataGridViewPaintParts.Focus);
            e.Handled = true;
            var mod = grid.Rows[e.RowIndex].Tag as Mod;
            if (mod == null || !InGame(mod)) return;
            int size = (int)Math.Round(15 * e.Graphics.DpiX / 96);
            int x = e.CellBounds.Left + (e.CellBounds.Width - size) / 2;
            int y = e.CellBounds.Top + (e.CellBounds.Height - size) / 2;
            var bounds = new Rectangle(x, y, size, size);
            if (!mod.Enabled) {
                using (var outline = new Pen(Fade, 1.3f)) e.Graphics.DrawRectangle(outline, bounds);
                return;
            }
            using (var fill = new SolidBrush(Gold)) e.Graphics.FillRectangle(fill, bounds);
            using (var check = new Pen(BaseColor, 1.9f))
                e.Graphics.DrawLines(check, new[] {new Point(x + size / 5, y + size / 2),
                    new Point(x + 2 * size / 5, y + 7 * size / 10), new Point(x + 4 * size / 5, y + size / 3)});
        }

        void BuildSession(Panel workspace) {
            var page = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.Absolute);
            page.Padding = new Padding(24, 17, 24, 0);
            page.RowStyles[2].Height = 68;
            var pageTitle = TextLabel("Play", 26, Ink, FontStyle.Bold);
            pageTitle.Margin = new Padding(1, 0, 0, 14);
            page.Controls.Add(pageTitle, 0, 0);

            var columns = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1,
                Margin = Padding.Empty };
            columns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 52));
            columns.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 48));
            columns.RowStyles.Add(new RowStyle(SizeType.Percent, 100));

            var setup = Stack(SizeType.AutoSize, SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize, SizeType.AutoSize);
            setup.BackColor = PanelColor;
            Soften(setup, 16);
            setup.Padding = new Padding(17, 14, 17, 12);
            setup.Margin = new Padding(0, 0, 9, 0);
            var mapLabel = TextLabel("Map", 12, Ink, FontStyle.Bold);
            mapLabel.Margin = new Padding(0, 0, 0, 7);
            setup.Controls.Add(mapLabel, 0, 0);
            launchTarget = Selector("Select map", "Default map");
            launchTarget.Margin = new Padding(0, 0, 0, 11);
            launchTarget.SelectedIndexChanged += delegate { ShowDetail(); };
            setup.Controls.Add(launchTarget, 0, 1);

            mapArtwork = new Panel { Dock = DockStyle.Fill, BackColor = BaseColor, Margin = new Padding(0, 0, 0, 13) };
            Soften(mapArtwork, 16);
            mapArtwork.Paint += PaintWorksiteBackdrop;
            worksiteName = TextLabel("", 19, Ink, FontStyle.Bold);
            worksiteName.Margin = Padding.Empty;
            worksiteName.Location = new Point(16, 16);
            mapArtwork.Controls.Add(worksiteName);
            mapArtwork.SizeChanged += delegate {
                worksiteName.MaximumSize = new Size(Math.Max(100, mapArtwork.ClientSize.Width - 32), 0);
            };
            worksiteImage = new CoverImage { Dock = DockStyle.Fill, BackColor = BaseColor, Visible = false };
            Soften(worksiteImage, 16);
            mapArtwork.Controls.Add(worksiteImage);
            setup.Controls.Add(mapArtwork, 0, 2);

            sessionOptions = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 2,
                AutoSize = true, Margin = Padding.Empty };
            sessionOptions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            sessionOptions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
            var slots = Enumerable.Range(1, 10).Select(slot => "Slot " + slot.ToString("00")).ToArray();
            saveSlot = Selector("Solo vehicle save slot", slots);
            saveSlot.SelectedIndex = Math.Min(10, Math.Max(1, settings.Slot)) - 1;
            mapSlot = Selector("Solo map save slot", slots);
            var slotOptions = new Panel { Dock = DockStyle.Fill, Height = 30, Margin = Padding.Empty };
            slotOptions.Controls.Add(saveSlot);
            slotOptions.Controls.Add(mapSlot);
            stockSlot = Selector("Stock game save slot", new[] {"Game menu"}.Concat(slots).ToArray());
            slotOptions.Controls.Add(stockSlot);
            foreach (var slotSelector in new[] {saveSlot, mapSlot, stockSlot})
                slotSelector.DropDownClosed += delegate {
                    BeginInvoke(new Action(UpdateSaveSlotLabels));
                };
            soloSlotField = SessionField("Save slot", slotOptions, true);
            sessionOptions.Controls.Add(soloSlotField, 0, 0);
            mapDifficulty = Selector("Solo session difficulty", Difficulties);
            mapDifficulty.SelectedIndexChanged += delegate {
                if (UsesMapRuntime(worksites[launchTarget.SelectedIndex])) worksiteDifficulty = mapDifficulty.SelectedIndex;
                else stockDifficulty = mapDifficulty.SelectedIndex;
            };
            difficultyField = SessionField("Difficulty", mapDifficulty, false);
            sessionOptions.Controls.Add(difficultyField, 1, 0);
            sessionWindow = WindowSizeSelector(settings.Window);
            sessionOptions.Controls.Add(SessionField("Window size", sessionWindow, true), 0, 1);
            sessionSafe = new CheckBox { Text = "Safe graphics", Checked = settings.Safe, AutoSize = true,
                ForeColor = Ink, Margin = new Padding(1, 5, 0, 0) };
            sessionOptions.Controls.Add(SessionField("Graphics", sessionSafe, false), 1, 1);
            setup.Controls.Add(sessionOptions, 0, 3);
            sessionHint = TextLabel("", 9, Fade);
            sessionHint.Margin = new Padding(0, 4, 0, 0);
            setup.Controls.Add(sessionHint, 0, 4);
            foreach (var slotSelector in new[] {saveSlot, mapSlot, stockSlot})
                slotSelector.SelectedIndexChanged += delegate { UpdateSelectedSaveDetails(); };
            columns.Controls.Add(setup, 0, 0);

            var packages = Stack(SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize, SizeType.Absolute);
            packages.Padding = new Padding(17, 14, 17, 13);
            packages.BackColor = PanelColor;
            Soften(packages, 16);
            packages.Margin = new Padding(9, 0, 0, 0);
            var packageHeading = new TableLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, ColumnCount = 2,
                RowCount = 1, Margin = new Padding(0, 0, 0, 9) };
            packageHeading.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            packageHeading.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            var packagesTitle = TextLabel("Session mods", 13, Ink, FontStyle.Bold);
            packageHeading.Controls.Add(packagesTitle, 0, 0);
            packageCount = TextLabel("", 9, Fade);
            packageCount.Anchor = AnchorStyles.Right;
            packageHeading.Controls.Add(packageCount, 1, 0);
            packages.Controls.Add(packageHeading, 0, 0);
            sessionPackages = new CheckedListBox { CheckOnClick = true, BackColor = BaseColor, ForeColor = Ink,
                BorderStyle = BorderStyle.None, IntegralHeight = false, HorizontalScrollbar = true, Dock = DockStyle.Fill,
                Margin = Padding.Empty, AccessibleName = "Session packages. Tick the vehicles and placements to include." };
            Soften(sessionPackages, 10);
            sessionPackages.ItemCheck += UpdateSessionSelection;
            packages.Controls.Add(sessionPackages, 0, 1);
            var recentTitle = TextLabel("Recent saves", 13, Ink, FontStyle.Bold);
            recentTitle.Margin = new Padding(0, 14, 0, 7);
            packages.Controls.Add(recentTitle, 0, 2);
            packages.RowStyles[3].Height = 135;
            recentSaves = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute);
            foreach (RowStyle row in recentSaves.RowStyles) row.Height = 45;
            packages.Controls.Add(recentSaves, 0, 3);
            columns.Controls.Add(packages, 1, 0);
            page.Controls.Add(columns, 0, 1);

            var actions = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, RowCount = 1,
                Margin = Padding.Empty };
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            actions.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
            actions.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            var secondary = Inline();
            secondary.Anchor = AnchorStyles.Left;
            session = Action("Review setup");
            session.Click += delegate { ReviewSession(); };
            saveInfoButton = Action("Your saves");
            saveInfoButton.Click += async delegate { await ViewSaves(); };
            secondary.Controls.AddRange(new Control[] {saveInfoButton, session});
            actions.Controls.Add(secondary, 0, 0);
            onlinePlay = Action("Online co-op…");
            onlinePlay.Anchor = AnchorStyles.Right;
            onlinePlay.MinimumSize = new Size(140, 39);
            onlinePlay.Click += async delegate { await Launch(true); };
            actions.Controls.Add(onlinePlay, 1, 0);
            launch = Action("Play solo", true);
            launch.Anchor = AnchorStyles.Right;
            launch.MinimumSize = new Size(156, 39);
            launch.Margin = Padding.Empty;
            launch.Click += async delegate { await Launch(); };
            actions.Controls.Add(launch, 2, 0);
            page.Controls.Add(actions, 0, 2);
            workspace.Controls.Add(page);
        }

        static TableLayoutPanel SessionField(string caption, Control field, bool left) {
            var panel = Stack(SizeType.AutoSize, SizeType.AutoSize);
            panel.AutoSize = true;
            panel.Margin = new Padding(0, 0, left ? 10 : 0, 6);
            var label = TextLabel(caption, 9, Fade);
            label.Margin = new Padding(0, 0, 0, 4);
            panel.Controls.Add(label, 0, 0);
            panel.Controls.Add(field, 0, 1);
            return panel;
        }

        void PaintWorksiteBackdrop(object sender, PaintEventArgs e) {
            if (worksiteImage == null || worksiteImage.Image != null) return;
            var bounds = mapArtwork.ClientRectangle;
            e.Graphics.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            using (var pen = new Pen(Selection)) {
                for (int line = 0; line < 6; line++) {
                    int shift = line * 18;
                    e.Graphics.DrawBezier(pen, bounds.Width / 3 + shift, bounds.Bottom + 20,
                        bounds.Width * 2 / 3 + shift, bounds.Top - 38,
                        bounds.Width + shift, bounds.Bottom + 10,
                        bounds.Width - 64 + shift, bounds.Top - 28);
                }
            }
        }

        void UpdateWorksitePreview(Worksite site) {
            string key = site.Map == null ? site.Name : site.Map.File + "|" + site.Map.LastWriteUtcTicks;
            if (!String.Equals(worksiteImage.Tag as string, key, StringComparison.Ordinal)) {
                var old = worksiteImage.Image;
                bool fit;
                worksiteImage.Image = site.Map == null ? null : LoadModImage(site.Map, out fit);
                if (old != null) old.Dispose();
                worksiteImage.Tag = key;
            }
            worksiteImage.Visible = worksiteImage.Image != null;
            worksiteImage.AccessibleName = site.Name + " map preview";
            worksiteName.Text = site.Name;
            worksiteName.Visible = worksiteImage.Image == null;
            worksiteName.MaximumSize = new Size(Math.Max(100, mapArtwork.ClientSize.Width - 32), 0);
            mapArtwork.Invalidate();
        }

        sealed class SessionRow {
            public readonly string Label;
            public readonly Mod Package;
            public SessionRow(string label, Mod package = null) {
                Label = label;
                Package = package;
            }
            public override string ToString() { return Label; }
        }

        void UpdateSessionSelection(object sender, ItemCheckEventArgs e) {
            if (updatingSessionPackages) return;
            var row = (SessionRow)sessionPackages.Items[e.Index];
            if (busy || row.Package == null) {
                e.NewValue = e.CurrentValue;
                return;
            }
            sessionSelections[Store.Key(row.Package)] = e.NewValue == CheckState.Checked;
            BeginInvoke(new Action(ShowDetail));
        }

        void ShowSessionPackages(Worksite site, List<Mod> selected) {
            var current = sessionPackages.SelectedItem as SessionRow;
            updatingSessionPackages = true;
            sessionPackages.BeginUpdate();
            try {
                sessionPackages.Items.Clear();
                if (site.Kind == WorksiteKind.Legacy) {
                    foreach (var package in MapPackagesFor(site))
                        sessionPackages.Items.Add(new SessionRow(DescribeMod(package)), true);
                } else {
                    if (site.Map != null) sessionPackages.Items.Add(new SessionRow(DescribeMod(site.Map)), true);
                    foreach (var package in AvailablePlacements(site).Concat(AvailableVehicles()).Concat(AvailableDialMods())) {
                        int index = sessionPackages.Items.Add(new SessionRow(DescribeMod(package), package),
                            IsSessionSelected(package));
                        if (current != null && current.Package != null && Store.Key(current.Package) == Store.Key(package))
                            sessionPackages.SelectedIndex = index;
                    }
                    var pto = Pto();
                    if (pto != null && selected.Contains(pto)) sessionPackages.Items.Add(new SessionRow(DescribeMod(pto)), true);
                    else if (selected.Any(RequiresPto))
                        sessionPackages.Items.Add(new SessionRow("Groundwork PTO required"), false);
                }
                if (sessionPackages.Items.Count == 0)
                    sessionPackages.Items.Add(new SessionRow("No mods selected"), false);
                int count = sessionPackages.CheckedItems.Count;
                packageCount.Text = count + " selected";
            } finally {
                sessionPackages.EndUpdate();
                updatingSessionPackages = false;
            }
        }

        void ReviewSession() {
            var selected = worksites[launchTarget.SelectedIndex];
            if (selected.Kind == WorksiteKind.Stock && !UsesMapRuntime(selected)) { ShowVehicleSession(); return; }
            ShowMessages(selected.Name, SessionPackageNames(selected, VehiclesFor(selected)));
        }

        protected override bool ProcessCmdKey(ref Message message, Keys keyData) {
            if (keyData == (Keys.Control | Keys.F)) {
                ShowWorkspace(true);
                search.Focus();
                search.SelectAll();
                return true;
            }
            return base.ProcessCmdKey(ref message, keyData);
        }

        void UpdateImage(Mod mod) {
            string key = mod == null ? "" : mod.Id + "|" + mod.File + "|" + mod.LastWriteUtcTicks;
            if (!String.Equals(preview.Tag as string, key, StringComparison.Ordinal)) {
                var old = preview.Image;
                bool fit = false;
                preview.Image = mod == null ? null : LoadModImage(mod, out fit);
                preview.Fit = fit;
                if (old != null) old.Dispose();
                preview.Tag = key;
            }
            bool hasImage = preview.Image != null;
            var details = (TableLayoutPanel)preview.Parent;
            details.RowStyles[1].Height = hasImage ? Math.Max(120, Math.Min(350, Math.Min(details.ClientSize.Height - 200, details.ClientSize.Width * 9 / 16))) : 0;
            int textWidth = Math.Max(240, details.ClientSize.Width - 40);
            detailTitle.MaximumSize = detailBody.MaximumSize = new Size(textWidth, 0);
            if (hasImage) preview.Invalidate();
            preview.Visible = viewImage.Visible = hasImage;
            preview.AccessibleName = mod == null ? "Mod preview" : mod.Name + " preview";
        }

        static Image LoadModImage(Mod mod, out bool fit) {
            fit = true;
            try {
                if ((mod.Category == "Maps" || Path.GetExtension(mod.File).Equals(".gwsvehicle",
                        StringComparison.OrdinalIgnoreCase)) && File.Exists(mod.File)) {
                    using (var archive = ZipFile.OpenRead(mod.File)) {
                        var entry = archive.GetEntry("thumbnail.png");
                        if (entry != null && entry.Length >= 24 && entry.Length <= 2000000) {
                            using (var input = new BinaryReader(entry.Open())) {
                                var bytes = input.ReadBytes((int)entry.Length);
                                if (bytes.Length == entry.Length &&
                                    bytes[0] == 137 && bytes[1] == 80 && bytes[2] == 78 && bytes[3] == 71 &&
                                    bytes[12] == 'I' && bytes[13] == 'H' && bytes[14] == 'D' && bytes[15] == 'R' &&
                                    PreviewDimension(bytes, 16) > 0 && PreviewDimension(bytes, 16) <= 2048 &&
                                    PreviewDimension(bytes, 20) > 0 && PreviewDimension(bytes, 20) <= 2048) {
                                    using (var buffer = new MemoryStream(bytes, false)) return DetachedImage(buffer);
                                }
                            }
                        }
                    }
                }
            } catch (IOException) { }
            catch (InvalidDataException) { }
            catch (UnauthorizedAccessException) { }
            catch (ArgumentException) { }

            var shop = EmbeddedImage("DealerPreview.", mod.Id);
            if (shop != null) return shop;
            fit = false;
            return EmbeddedImage("ModPreview.", mod.Id);
        }

        static Image EmbeddedImage(string prefix, string modId) {
            using (var stream = typeof(Launcher).Assembly.GetManifestResourceStream(prefix + modId))
                return stream == null ? null : DetachedImage(stream);
        }

        static uint PreviewDimension(byte[] header, int offset) {
            return ((uint)header[offset] << 24) | ((uint)header[offset + 1] << 16) |
                ((uint)header[offset + 2] << 8) | header[offset + 3];
        }

        static Image DetachedImage(Stream stream) {
            using (var image = Image.FromStream(stream, false, true)) return new Bitmap(image);
        }

        void ShowModImage() {
            if (preview.Image == null || Selected == null) return;
            var work = Screen.FromControl(this).WorkingArea;
            using (var screenshot = preview.Fit ? EmbeddedImage("ModPreview.", Selected.Id) : null)
            using (var dialog = new Form { Text = Selected.Name, StartPosition = FormStartPosition.CenterParent,
                BackColor = BaseColor, ClientSize = new Size(Math.Min(1080, work.Width - 80), Math.Min(720, work.Height - 100)),
                MinimizeBox = false, KeyPreview = true }) {
                var image = new PictureBox { Image = preview.Image, Dock = DockStyle.Fill, SizeMode = PictureBoxSizeMode.Zoom,
                    AccessibleName = Selected.Name + " image" };
                dialog.KeyDown += delegate(object sender, KeyEventArgs e) { if (e.KeyCode == Keys.Escape) dialog.Close(); };
                dialog.Controls.Add(image);
                if (screenshot != null) {
                    var swap = Action("Show in-game screenshot");
                    swap.Dock = DockStyle.Bottom;
                    swap.Click += delegate {
                        bool showingShop = ReferenceEquals(image.Image, preview.Image);
                        image.Image = showingShop ? screenshot : preview.Image;
                        swap.Text = showingShop ? "Show shop image" : "Show in-game screenshot";
                    };
                    dialog.Controls.Add(swap);
                    swap.BringToFront();
                }
                dialog.ShowDialog(this);
                image.Image = null;
            }
        }
    }
}
