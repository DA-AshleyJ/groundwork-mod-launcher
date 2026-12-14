using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Media.Imaging;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        Panel playWorkspace;
        TableLayoutPanel libraryWorkspace;
        Button playTab, modsTab;
        CoverImage worksiteImage;
        Label packageCount, readiness;
        bool gameDetected;
        TableLayoutPanel recentSaves;
        Panel mapArtwork;
        Label librarySummary;
        LauncherSelector saveSlot, mapSlot, stockSlot;
        ComboBox sessionWindow;
        TableLayoutPanel sessionOptions;
        Panel soloSlotField, difficultyField;
        CheckBox sessionSafe, rakeToggle;
        Button onlinePlay, saveInfoButton;
        TextBox search;
        LauncherSelector libraryFilter, mapDifficulty;
        Button launchTarget;
        int selectedWorksiteIndex, previousMapSlot, railDifficulty = 1;
        static readonly string[] Difficulties = {"Normal", "Easy", "Realistic", "Creative"};
        int stockDifficulty = 3, worksiteDifficulty;
        List<Worksite> worksites;
        Label resultCount, emptyLibrary, sessionHint;
        CheckedListBox sessionPackages;
        readonly Dictionary<string, bool> sessionSelections = new Dictionary<string, bool>(StringComparer.Ordinal);
        bool updatingSessionPackages;
        Button viewImage;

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

        Panel workspace, savesWorkspace;
        Button savesTab, coOpTab, browseTab, installTab, manageMods, recentLink;
        Label launchSummary, issueSummary, sessionStatus;
        readonly Dictionary<string, Image> thumbnails = new Dictionary<string, Image>();
        readonly ToolTip hints = new ToolTip();
        static readonly Color InputColor = Color.FromArgb(28, 31, 36);
        static readonly Color InputEdge = Color.FromArgb(78, 84, 94);

        // The frame owns the inset and focus ring. The native editor keeps
        // text selection, keyboard shortcuts, screen reader and IME support.
        static Panel InputFrame(Control editor, int height = 39) {
            var box = new Panel { Height = height, Dock = DockStyle.Top, BackColor = InputColor,
                Margin = Padding.Empty, Padding = new Padding(13, 8, 13, 7), Cursor = Cursors.IBeam };
            editor.BackColor = InputColor;
            editor.ForeColor = Ink;
            editor.Margin = Padding.Empty;
            editor.Dock = DockStyle.Fill;
            var text = editor as TextBox;
            if (text != null) text.BorderStyle = BorderStyle.None;
            var list = editor as ListBox;
            if (list != null) { list.BorderStyle = BorderStyle.None; list.IntegralHeight = false; }
            var view = editor as ListView;
            if (view != null) view.BorderStyle = BorderStyle.None;
            box.Controls.Add(editor);
            box.Paint += delegate(object sender, PaintEventArgs e) {
                Edges(e.Graphics, box, 9, box.Parent == null ? PanelColor : box.Parent.BackColor,
                    box.ContainsFocus ? Gold : InputEdge);
            };
            box.Click += delegate { editor.Focus(); };
            editor.GotFocus += delegate { box.Invalidate(); };
            editor.LostFocus += delegate { box.Invalidate(); };
            editor.HandleCreated += delegate { SetWindowTheme(editor.Handle,"DarkMode_Explorer",null); };
            return box;
        }

        static Control FramedList(Control editor) {
            var frame = InputFrame(editor);
            frame.Dock = DockStyle.Fill;
            frame.Padding = new Padding(10);
            frame.Margin = new Padding(0, 6, 0, 8);
            return frame;
        }

        sealed class SoftButton : Button {
            bool hot, pressed;
            public bool Navigation, ActiveTab;
            public string Glyph;
            protected override void OnMouseEnter(EventArgs e) { hot = true; Invalidate(); base.OnMouseEnter(e); }
            protected override void OnMouseLeave(EventArgs e) { hot = pressed = false; Invalidate(); base.OnMouseLeave(e); }
            protected override void OnMouseDown(MouseEventArgs e) { pressed = true; Invalidate(); base.OnMouseDown(e); }
            protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }
            protected override void OnPaint(PaintEventArgs e) {
                var g = e.Graphics;
                if (Width < 3 || Height < 3) return;
                Color outside = Parent == null ? BaseColor : Parent.BackColor;
                Color colour = BackColor;
                bool selected = Navigation && BackColor == Line;
                bool primary = BackColor == Gold;
                bool plain = Navigation || BackColor == outside;
                if (!Enabled) colour = plain ? outside : Color.FromArgb(45,49,55);
                else if (pressed) colour = primary ? Color.FromArgb(238,167,53) : Hover;
                else if (hot) colour = primary ? Color.FromArgb(255,208,116) : Hover;
                else if (selected) colour = Color.FromArgb(45,49,55);
                g.Clear(outside);
                g.SmoothingMode = SmoothingMode.AntiAlias;
                using (var path = Outline(new RectangleF(.7f,.7f,Width-1.6f,Height-1.6f), Navigation ? 9 : 8)) {
                    using (var fill = new LinearGradientBrush(ClientRectangle,
                        primary && Enabled ? ControlPaint.Light(colour, .15f) : colour, colour, LinearGradientMode.Vertical))
                        g.FillPath(fill,path);
                    if (!plain || (Focused && ShowFocusCues && !selected)) {
                        using (var border = new Pen(Focused && ShowFocusCues ? Gold :
                                primary && Enabled ? Color.FromArgb(255,211,125) : Color.FromArgb(73,79,87)))
                            g.DrawPath(border, path);
                    }
                }
                var foreground = Enabled ? ForeColor : Color.FromArgb(151,158,168);
                if (ActiveTab) using (var brush = new SolidBrush(Gold))
                    g.FillRectangle(brush, 6, Height-3, Width-12, 3);
                int left = 6, inset = 5;
                var flags = TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis | TextFormatFlags.VerticalCenter |
                    TextFormatFlags.SingleLine | TextFormatFlags.NoPadding;
                if (Navigation) {
                    if (selected) using (var fill = new SolidBrush(Gold))
                        using (var strip = Outline(new RectangleF(1, Height / 4, 3, Height / 2), 1.5f)) g.FillPath(fill,strip);
                    if (Glyph == "\uE768") {
                        using (var fill = new SolidBrush(selected ? Gold : foreground))
                            g.FillPolygon(fill, new[] {new Point(17,Height/2-7),new Point(17,Height/2+7),new Point(29,Height/2)});
                    } else if (Glyph == "\uE8B7") {
                        int y = Height / 2;
                        using (var pen = new Pen(foreground,1.5f)) {
                            g.DrawPolygon(pen,new[] {new Point(15,y-7),new Point(21,y-7),new Point(23,y-5),new Point(31,y-5),new Point(31,y+6),new Point(15,y+6)});
                            g.DrawLine(pen,15,y-3,31,y-3);
                        }
                    } else using (var font = new Font("Segoe MDL2 Assets", 13f))
                        TextRenderer.DrawText(g, Glyph, font, new Rectangle(8,0,30,Height), selected ? Gold : foreground,
                            flags | TextFormatFlags.HorizontalCenter);
                    left = 46;
                } else if (Image != null) {
                    int textWidth = TextRenderer.MeasureText(g, Text, Font, new Size(2000, Height), TextFormatFlags.NoPadding | TextFormatFlags.SingleLine).Width;
                    int begin = Math.Max(5, (Width - textWidth - 25) / 2);
                    if (primary && Glyph == "\uE768") {
                        using (var fill = new SolidBrush(foreground))
                            g.FillPolygon(fill, new[] {new Point(begin,Height/2-7),new Point(begin,Height/2+7),new Point(begin+12,Height/2)});
                    } else g.DrawImageUnscaled(Image, begin, (Height-Image.Height)/2);
                    left = begin + 24;
                } else flags |= TextFormatFlags.HorizontalCenter;
                var bounds = new Rectangle(left, 0, Math.Max(1,Width-left-inset), Height);
                int required = TextRenderer.MeasureText(g, Text, Font, new Size(2000, Height),
                    TextFormatFlags.NoPadding | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix).Width;
                if (required > bounds.Width && L.Index != 0) {
                    using (var compact = new Font(Font.FontFamily, Math.Max(8.5f, Font.Size * bounds.Width / required), Font.Style))
                        TextRenderer.DrawText(g, Text, compact, bounds, foreground, flags);
                } else TextRenderer.DrawText(g, Text, Font, bounds, foreground, flags);
            }
        }

        sealed class SaveButton : Button {
            public SaveSummary Save;
            public Func<bool> IsCurrent;
            public bool Separator;
            protected override void OnPaint(PaintEventArgs e) {
                var g = e.Graphics;
                bool selected = IsCurrent();
                g.Clear(PanelColor);
                if (Separator) using (var pen = new Pen(Line)) g.DrawLine(pen,0,0,Width,0);
                if (Focused && ShowFocusCues || ClientRectangle.Contains(PointToClient(Cursor.Position))) {
                    using (var fill = new SolidBrush(Line))
                    using (var path = Outline(new RectangleF(0,1,Width-1,Height-2),8)) g.FillPath(fill,path);
                }
                using (var symbol = new Font("Segoe MDL2 Assets", 12.5f))
                using (var titleFont = new Font("Segoe UI Semibold", 11))
                using (var small = new Font("Segoe UI", 10)) {
                    var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix | TextFormatFlags.EndEllipsis;
                    TextRenderer.DrawText(g,"\uE74E",symbol,new Rectangle(0,0,24,Height),Ink,flags);
                    int mid = Height / 2;
                    TextRenderer.DrawText(g,SlotLabel(Save)+Save.Name,titleFont,new Rectangle(29,mid-23,Width-105,23),Ink,flags);
                    TextRenderer.DrawText(g,SaveTiming(Save).Substring(6),small,new Rectangle(29,mid+1,Width-34,21),Fade,flags);
                    TextRenderer.DrawText(g,selected ? L.T("Selected") : "\uE76C",selected ? small : symbol,
                        new Rectangle(Width-75,0,74,Height),selected ? Gold : Fade,flags|TextFormatFlags.Right);
                }
            }
        }

        static readonly Color Hover = Color.FromArgb(62, 68, 77);

        static TableLayoutPanel Across(params int[] widths) {
            var row = new TableLayoutPanel { Dock = DockStyle.Fill, Margin = Padding.Empty,
                RowCount = 1, ColumnCount = widths.Length };
            row.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            foreach (int width in widths)
                row.ColumnStyles.Add(width == 0 ? new ColumnStyle(SizeType.AutoSize) :
                    new ColumnStyle(width < 0 ? SizeType.Percent : SizeType.Absolute, Math.Abs(width)));
            return row;
        }

        static GraphicsPath Outline(RectangleF r, float radius) {
            var path = new GraphicsPath();
            float d = Math.Max(1, Math.Min(Math.Min(r.Width, r.Height), radius * 2));
            path.AddArc(r.X, r.Y, d, d, 180, 90);
            path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        // Mask the corners after painting. A binary window region alone leaves
        // jagged edges at 100% scale and disappears in print/preview captures.
        static void Edges(Graphics g, Control c, int radius, Color outside, Color stroke) {
            if (c.Width < 3 || c.Height < 3) return;
            var state = g.Save();
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var p = Outline(new RectangleF(.7f, .7f, c.Width - 1.5f, c.Height - 1.5f), radius)) {
                if (stroke.A > 0) using (var pen = new Pen(stroke, 1)) g.DrawPath(pen, p);
                p.AddRectangle(new RectangleF(-2, -2, c.Width + 4, c.Height + 4));
                using (var fill = new SolidBrush(outside)) g.FillPath(fill, p);
            }
            g.Restore(state);
        }

        static void Round(Control control, int radius) {
            control.Paint += delegate(object sender, PaintEventArgs e) {
                Color outside = control.Parent == null ? BaseColor : control.Parent.BackColor;
                Color border = control.BackColor == PanelColor && outside == BaseColor ? Color.FromArgb(70, 76, 84) :
                    control.BackColor == Line && outside != Sidebar ? Color.FromArgb(90, 96, 104) : Color.Transparent;
                Edges(e.Graphics, control, radius, outside, border);
            };
            control.SizeChanged += delegate { control.Invalidate(); };
        }

        [System.Runtime.InteropServices.DllImport("uxtheme.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
        static extern int SetWindowTheme(IntPtr handle, string app, string id);

        // A Win32 combo owns a separate ComboLBox window. Inset its client
        // area so the native row hit tests and scrollbar follow the padding.
        sealed class DropDownFrame : NativeWindow {
            const int Inset = 7, Radius = 13, Gap = 5;
            const int WM_WINDOWPOSCHANGING = 0x46, WM_NCCALCSIZE = 0x83, WM_NCPAINT = 0x85, WM_PRINT = 0x317;
            const int SWP_NOSIZE = 1, SWP_NOMOVE = 2;
            [StructLayout(LayoutKind.Sequential)]
            struct Rect { public int Left, Top, Right, Bottom; }
            [StructLayout(LayoutKind.Sequential)]
            struct ComboInfo {
                public int Size;
                public Rect Item, Button;
                public int State;
                public IntPtr Combo, Edit, List;
            }
            [StructLayout(LayoutKind.Sequential)]
            struct Position {
                public IntPtr Window, After;
                public int X, Y, Width, Height, Flags;
            }
            [DllImport("user32.dll")] static extern bool GetComboBoxInfo(IntPtr hwnd, ref ComboInfo info);
            [DllImport("user32.dll")] static extern IntPtr GetWindowDC(IntPtr hwnd);
            [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
            [DllImport("user32.dll")] static extern int SetWindowRgn(IntPtr hwnd, IntPtr region, bool redraw);
            [DllImport("gdi32.dll")] static extern IntPtr CreateRoundRectRgn(int left, int top, int right, int bottom, int width, int height);
            [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr handle);

            Rectangle bounds;

            public void Prepare(DarkCombo owner) {
                var info = new ComboInfo { Size = Marshal.SizeOf(typeof(ComboInfo)) };
                if (!GetComboBoxInfo(owner.Handle, ref info) || info.List == IntPtr.Zero) return;
                if (Handle != info.List) {
                    if (Handle != IntPtr.Zero) ReleaseHandle();
                    AssignHandle(info.List);
                    SetWindowTheme(Handle, "DarkMode_Explorer", null);
                }

                Control field = owner.DropDownStyle == ComboBoxStyle.DropDown && owner.Parent != null ? owner.Parent : owner;
                var anchor = field.RectangleToScreen(field.ClientRectangle);
                var screen = Screen.FromRectangle(anchor).WorkingArea;
                int below = screen.Bottom - anchor.Bottom - Gap;
                int above = anchor.Top - screen.Top - Gap;
                int row = owner.Items.Count > 0 ? owner.GetItemHeight(0) : owner.ItemHeight;
                int count = Math.Max(1, Math.Min(owner.Items.Count, owner.MaxDropDownItems));
                int rows = Math.Max(1, Math.Min(count, (Math.Max(below, above) - 2 * Inset) / row));
                int height = rows * row + 2 * Inset;
                int width = Math.Max(anchor.Width, owner.DropDownWidth);
                int gutter = 2 * Inset + 22 + 20 + (rows < owner.Items.Count ? SystemInformation.VerticalScrollBarWidth : 0);
                foreach (var item in owner.Items)
                    width = Math.Max(width, TextRenderer.MeasureText(owner.GetItemText(item), owner.Font).Width + gutter);
                width = Math.Min(screen.Width, width);
                int x = Math.Max(screen.Left, Math.Min(anchor.Left, screen.Right - width));
                int y = height <= below ? anchor.Bottom + Gap : anchor.Top - Gap - height;
                bounds = new Rectangle(x, Math.Max(screen.Top, Math.Min(screen.Bottom - height, y)), width, height);
            }

            public void RoundCorners() {
                if (Handle == IntPtr.Zero || bounds.IsEmpty) return;
                // Windows temporarily replaces the region during its open animation.
                var region = CreateRoundRectRgn(0, 0, bounds.Width + 1, bounds.Height + 1, Radius * 2, Radius * 2);
                if (region != IntPtr.Zero && SetWindowRgn(Handle, region, true) == 0) DeleteObject(region);
            }

            void PaintFrame(IntPtr dc) {
                if (dc == IntPtr.Zero) return;
                using (var g = Graphics.FromHdc(dc)) {
                    var area = new Rectangle(Point.Empty, bounds.Size);
                    g.ExcludeClip(Rectangle.Inflate(area, -Inset, -Inset));
                    using (var fill = new SolidBrush(PanelColor)) g.FillRectangle(fill, area);
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    using (var outline = Outline(new RectangleF(.65f, .65f, area.Width - 1.3f, area.Height - 1.3f), Radius))
                    using (var edge = new Pen(Color.FromArgb(83, 90, 100))) g.DrawPath(edge, outline);
                }
            }

            protected override void WndProc(ref Message m) {
                base.WndProc(ref m);
                if (bounds.IsEmpty || Handle == IntPtr.Zero) return;
                if (m.Msg == WM_WINDOWPOSCHANGING) {
                    var pos = (Position)Marshal.PtrToStructure(m.LParam, typeof(Position));
                    if ((pos.Flags & SWP_NOSIZE) == 0) {
                        pos.Width = bounds.Width;
                        pos.Height = bounds.Height;
                    }
                    if ((pos.Flags & SWP_NOMOVE) == 0) {
                        pos.X = bounds.X;
                        pos.Y = bounds.Y;
                    }
                    Marshal.StructureToPtr(pos, m.LParam, false);
                } else if (m.Msg == WM_NCCALCSIZE) {
                    // Both forms of NCCALCSIZE start with the client RECT.
                    // Keep the native one-pixel border and scrollbar reservation.
                    var r = (Rect)Marshal.PtrToStructure(m.LParam, typeof(Rect));
                    r.Left += Inset - 1;
                    r.Top += Inset - 1;
                    r.Right -= Inset - 1;
                    r.Bottom -= Inset - 1;
                    Marshal.StructureToPtr(r, m.LParam, false);
                } else if (m.Msg == WM_NCPAINT) {
                    var dc = GetWindowDC(Handle);
                    try { PaintFrame(dc); } finally { ReleaseDC(Handle, dc); }
                } else if (m.Msg == WM_PRINT && (m.LParam.ToInt64() & 2) != 0) {
                    PaintFrame(m.WParam);
                }
            }
        }


        class DarkCombo : ComboBox {
            readonly DropDownFrame popup = new DropDownFrame();
            public bool ShowLock;

            // The native popup reports its hot row through CB_GETCURSEL even
            // without a selection event. Keep refreshes and painting on the
            // last real selection until a click or keyboard change arrives.
            int? confirmedIndex;
            public override int SelectedIndex {
                get { return confirmedIndex ?? base.SelectedIndex; }
                set { base.SelectedIndex = value; }
            }
            protected override void OnDropDown(EventArgs e) {
                confirmedIndex = base.SelectedIndex;
                popup.Prepare(this);
                base.OnDropDown(e);
                BeginInvoke(new Action(delegate {
                    if (!IsDisposed && IsHandleCreated && DroppedDown) popup.RoundCorners();
                }));
            }
            protected override void OnSelectedIndexChanged(EventArgs e) {
                if (confirmedIndex.HasValue) confirmedIndex = base.SelectedIndex;
                base.OnSelectedIndexChanged(e);
            }
            protected override void OnDropDownClosed(EventArgs e) {
                confirmedIndex = null;
                base.OnDropDownClosed(e);
                Invalidate();
            }
            protected override void OnSelectionChangeCommitted(EventArgs e) {
                // Mouse commits arrive before DropDownClosed and SelectedIndexChanged.
                confirmedIndex = null;
                base.OnSelectionChangeCommitted(e);
            }
            public override string Text {
                get {
                    if (!confirmedIndex.HasValue || DropDownStyle != ComboBoxStyle.DropDownList) return base.Text;
                    int index = confirmedIndex.Value;
                    return index >= 0 && index < Items.Count ? GetItemText(Items[index]) : "";
                }
                set { base.Text = value; }
            }

            protected override void OnHandleDestroyed(EventArgs e) {
                if (popup.Handle != IntPtr.Zero) popup.ReleaseHandle();
                base.OnHandleDestroyed(e);
            }
            protected override void OnMeasureItem(MeasureItemEventArgs e) {
                base.OnMeasureItem(e);
                if (e.Index >= 0) e.ItemHeight = Math.Max(36, Font.Height + 14);
            }
            protected override void OnDrawItem(DrawItemEventArgs e) {
                bool highlighted = (e.State & DrawItemState.Selected) != 0;
                bool field = (e.State & DrawItemState.ComboBoxEdit) != 0;
                int current = SelectedIndex;
                bool preset = DropDownStyle == ComboBoxStyle.DropDown;
                if (preset && current < 0) {
                    string size = Store.ParseWindowSize(Text);
                    if (size != null) current = Items.IndexOf(L.T(size));
                }
                bool chosen = !field && e.Index >= 0 && e.Index == current;
                using (var fill = new SolidBrush(field ? Line : PanelColor)) e.Graphics.FillRectangle(fill, e.Bounds);
                if (highlighted && !field && e.Bounds.Width > 6 && e.Bounds.Height > 4) {
                    var state = e.Graphics.Save();
                    e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                    using (var path = Outline(Rectangle.Inflate(e.Bounds, -1, -1), 8)) {
                        using (var fill = new SolidBrush(Hover)) e.Graphics.FillPath(fill, path);
                        if (ShowFocusCues && (e.State & DrawItemState.Focus) != 0)
                            using (var pen = new Pen(Fade)) e.Graphics.DrawPath(pen, path);
                    }
                    e.Graphics.Restore(state);
                }
                if (e.Index >= 0 && e.Index < Items.Count) {
                    var text = Rectangle.Inflate(e.Bounds, -11, 0);
                    if (chosen) {
                        text.Width = Math.Max(0, text.Width - 20);
                        int x = e.Bounds.Right - 22, y = e.Bounds.Top + e.Bounds.Height / 2;
                        var state = e.Graphics.Save();
                        e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                        using (var pen = new Pen(Gold, 2f))
                            e.Graphics.DrawLines(pen, new[] {new Point(x, y), new Point(x + 4, y + 4), new Point(x + 12, y - 4)});
                        e.Graphics.Restore(state);
                    }
                    string label = field ? Text : GetItemText(Items[e.Index]);
                    if (preset) label = DisplaySize(label);
                    TextRenderer.DrawText(e.Graphics, label, Font, text, Enabled ? Ink : Fade,
                        TextFormatFlags.Left | TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPrefix);
                }
            }

            public DarkCombo() {
                BackColor = Color.FromArgb(28, 31, 36);
                ForeColor = Ink;
                Font = new Font("Segoe UI", 11);
                FlatStyle = FlatStyle.Flat;
            }
            protected override void OnHandleCreated(EventArgs e) {
                base.OnHandleCreated(e);
                SetWindowTheme(Handle, "DarkMode_Explorer", null);
            }
            protected override void WndProc(ref Message m) {
                // A closed selector must not change just because the pointer is over it.
                const int WM_MOUSEWHEEL = 0x020A;
                if (m.Msg == WM_MOUSEWHEEL && !DroppedDown) return;
                base.WndProc(ref m);
                if (IsDisposed || !IsHandleCreated || Width < 5 || Height < 5) return;
                bool print = m.Msg == 0x318 || m.Msg == 0x317;
                if (m.Msg != 15 && !print) return;
                if (print && m.WParam == IntPtr.Zero) return;
                using (var g = print ? Graphics.FromHdc(m.WParam) : Graphics.FromHwnd(Handle)) {
                    var background = Color.FromArgb(28,31,36);
                    bool editable = DropDownStyle == ComboBoxStyle.DropDown;
                    if (!editable) {
                        using (var fill = new SolidBrush(background)) g.FillRectangle(fill, ClientRectangle);
                        string caption = Text;
                        int separator = caption.IndexOf(" · " + L.T("Saved "), StringComparison.Ordinal);
                        if (separator > 0) caption = caption.Substring(0,separator);
                        int left = 12;
                        TextRenderer.DrawText(g, caption, Font, new Rectangle(left, 0, Math.Max(1, Width - 39), Height),
                            Enabled || !ShowLock ? Ink : Fade, TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine |
                            TextFormatFlags.EndEllipsis | TextFormatFlags.VerticalCenter);
                    } else {
                        using (var brush = new SolidBrush(background)) {
                            g.FillRectangle(brush, Width - 21, 0, 21, Height);
                            g.FillRectangle(brush, 0, 0, Width, 3);
                            g.FillRectangle(brush, 0, Height - 3, Width, 3);
                            g.FillRectangle(brush, 0, 0, 3, Height);
                        }
                    }
                    int x = Width - 16, y = Height / 2;
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    if (ShowLock && !Enabled) {
                        using (var font = new Font("Segoe MDL2 Assets", 10f))
                            TextRenderer.DrawText(g, "", font, new Rectangle(x - 12, 0, 24, Height), Fade,
                                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
                    } else {
                        using (var pen = new Pen(Fade, 1.5f))
                            g.DrawLines(pen, new[] {new Point(x - 5, y - 2), new Point(x, y + 3), new Point(x + 5, y - 2)});
                    }
                    var surface = Parent == null ? PanelColor : Parent.BackColor;
                    if (!editable) Edges(g, this, 9, surface, Focused ? Gold : Color.FromArgb(88,94,104));
                }
            }
            protected override void OnGotFocus(EventArgs e) { base.OnGotFocus(e); Invalidate(); }
            protected override void OnLostFocus(EventArgs e) { base.OnLostFocus(e); Invalidate(); }
        }

        sealed class SafeCheck : CheckBox {
            public SafeCheck() {
                AutoSize = false;
                Cursor = Cursors.Hand;
                Height = 36;
                Width = 160;
                Font = new Font("Segoe UI", 11);
                SetStyle(ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            }
            protected override void OnPaint(PaintEventArgs e) {
                e.Graphics.Clear(Parent.BackColor);
                Tick(e.Graphics, 1, Height / 2 - 9, 18, Checked);
                using (var label = new Font(Font.FontFamily, L.Index == 0 || Width > 180 ? 11f : 9f))
                    TextRenderer.DrawText(e.Graphics, Text, label, new Rectangle(28,0,Width - 28,Height),
                    Enabled ? Ink : Fade, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                if (Focused && ShowFocusCues) ControlPaint.DrawFocusRectangle(e.Graphics, ClientRectangle);
            }
        }

        sealed class MapCover : CoverImage {
            public string MapName;
            readonly Font mapFont = new Font("Segoe UI Semibold", 18.5f);
            readonly Font labelFont = new Font("Segoe UI", 10.5f);
            protected override void Dispose(bool disposing) {
                if (disposing) { mapFont.Dispose(); labelFont.Dispose(); }
                base.Dispose(disposing);
            }
            protected override void OnPaint(PaintEventArgs e) {
                base.OnPaint(e);
                if (Width < 4 || Height < 4) return;
                var g = e.Graphics;
                g.SmoothingMode = SmoothingMode.AntiAlias;
                if (Image == null) {
                    using (var pen = new Pen(Color.FromArgb(64,75,85), 1.5f))
                        for (int i=0; i<22; ++i)
                            g.DrawBezier(pen, -30 + i*21, Height + 20, 20+i*18, -90, 230+i*28, Height, 315+i*12, -20);
                }
                var shade = new Rectangle(0, Height / 3, Width, Height - Height / 3);
                using (var fade = new LinearGradientBrush(shade, Color.FromArgb(0, 12, 17, 24),
                        Color.FromArgb(240, 12, 17, 24), LinearGradientMode.Vertical)) g.FillRectangle(fade, shade);
                if (Image != null && Height > 165) {
                    int x = (int)(Width * .68f), y = (int)(Height * .33f);
                    using (var p = new GraphicsPath()) {
                        p.AddArc(x-13, y-13, 26, 26, 150, 240);
                        p.AddLine(x+11, y+7, x, y+22);
                        p.CloseFigure();
                        using (var brush = new SolidBrush(Color.FromArgb(255,205,99))) g.FillPath(brush, p);
                        using (var brush = new SolidBrush(Color.FromArgb(70,57,39))) g.FillEllipse(brush,x-3,y-3,6,6);
                    }
                }
                bool compact = Width < 474;
                int offset = compact ? 46 : 0;
                TextRenderer.DrawText(g, L.T("Selected map"), labelFont, new Point(20, Height - 74 - offset), Ink);
                TextRenderer.DrawText(g, MapName, mapFont, new Rectangle(19, Height - 53 - offset, Math.Max(1,Width-(compact ? 38 : 193)), 36),
                    Ink, TextFormatFlags.EndEllipsis | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix);
                Edges(g, this, 14, BaseColor, Color.FromArgb(75,81,89));
            }
        }

        static void Card(Control c) {
            c.BackColor = PanelColor;
            c.Padding = new Padding(18, 14, 18, 14);
            Round(c, 14);
        }

        static Label OneLine(string text, Color color, float size = 10) {
            var label = TextLabel(text, size, color);
            label.AutoSize = false;
            label.AutoEllipsis = true;
            label.Dock = DockStyle.Fill;
            label.TextAlign = ContentAlignment.MiddleLeft;
            return label;
        }

        static Button Command(string text, string glyph, bool primary = false) {
            var b = Action(text, primary);
            b.MinimumSize = new Size(0, 38);
            b.Anchor = AnchorStyles.Right;
            b.Padding = new Padding(10, 0, 10, 0);
            Symbol(b, glyph);
            return b;
        }

        static void Symbol(Button b, string glyph) {
            var image = new Bitmap(23, 20);
            using (var g = Graphics.FromImage(image))
            using (var font = new Font("Segoe MDL2 Assets", 12))
            using (var brush = new SolidBrush(b.ForeColor)) {
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                if (glyph == "\uE8B7") {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    using (var pen = new Pen(b.ForeColor,1.4f)) {
                        g.DrawPolygon(pen,new[] {new Point(2,4),new Point(8,4),new Point(10,6),new Point(18,6),new Point(18,17),new Point(2,17)});
                        g.DrawLine(pen,2,8,18,8);
                    }
                } else g.DrawString(glyph, font, brush, -1f, 0f);
            }
            ((SoftButton)b).Glyph = glyph;
            b.Image = image;
            b.ImageAlign = ContentAlignment.MiddleLeft;
            b.TextImageRelation = TextImageRelation.ImageBeforeText;
            b.Disposed += delegate { image.Dispose(); };
        }

        static Button LinkButton(string caption) {
            var b = Action(caption);
            b.MinimumSize = new Size(0, 30);
            b.BackColor = PanelColor;
            b.ForeColor = Gold;
            b.Margin = Padding.Empty;
            b.Padding = new Padding(8, 0, 8, 0);
            return b;
        }

        static Button RailButton(string name, string glyph, EventHandler handler) {
            var b = Action(name);
            b.AutoSize = false;
            b.Height = 44;
            b.Width = 194;
            b.Dock = DockStyle.Top;
            b.Font = new Font("Segoe UI", 11f);
            b.TextAlign = ContentAlignment.MiddleLeft;
            b.Margin = new Padding(0, 1, 0, 2);
            b.Padding = new Padding(40, 0, 0, 0);
            b.BackColor = Sidebar;
            b.Click += handler;
            ((SoftButton)b).Navigation = true;
            ((SoftButton)b).Glyph = glyph;
            b.MaximumSize = new Size(198, 44);
            return b;
        }

        static Control Brand() {
            var mark = new Panel { Width = 42, Height = 42, BackColor = Gold, Anchor = AnchorStyles.Left, Margin = Padding.Empty };
            Round(mark, 10);
            mark.Paint += delegate(object sender, PaintEventArgs e) {
                e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                e.Graphics.ScaleTransform(mark.Width / 44f, mark.Height / 44f);
                using (var brush = new SolidBrush(BaseColor)) {
                    e.Graphics.FillPolygon(brush, new[] {new Point(7,27),new Point(18,10),new Point(28,10),
                        new Point(23,17),new Point(21,17),new Point(11,32)});
                    e.Graphics.FillPolygon(brush, new[] {new Point(14,32),new Point(23,19),new Point(37,19),
                        new Point(29,32),new Point(22,32),new Point(26,26),new Point(24,26),new Point(20,32)});
                }
            };
            var brand = Across(50, -100);
            brand.Padding = new Padding(6, 0, 0, 0);
            brand.Controls.Add(mark, 0, 0);
            var name = Stack(SizeType.Percent, SizeType.Percent);
            var word = TextLabel(Installation.CranePreview ? "Groundwork Crane" : "Groundwork", 14, Ink, FontStyle.Bold);
            word.Anchor = AnchorStyles.Bottom | AnchorStyles.Left;
            name.Controls.Add(word, 0, 0);
            name.Controls.Add(TextLabel(L.T("MOD LAUNCHER"), 9.5f, Fade), 0, 1);
            brand.Controls.Add(name, 1, 0);
            return brand;
        }

        LauncherSelector languagePicker;

        Control BuildLanguagePicker() {
            var picker = Selector(L.T("Launcher language"), L.Names);
            languagePicker = picker;
            picker.Name = "Language";
            picker.SelectedIndex = L.Index;
            picker.Margin = new Padding(5, 6, 5, 0);
            picker.DropDownWidth = 230;
            picker.DropDownHeight = 390;
            picker.Font = new Font("Segoe UI", 10);
            hints.SetToolTip(picker, L.T("Language"));
            // Allow the native drop-down to close before replacing its controls.
            picker.SelectionChangeCommitted += delegate {
                BeginInvoke(new Action(delegate {
                    if (!picker.IsDisposed) ChangeLanguage(picker.SelectedIndex);
                }));
            };
            return picker;
        }

        async void ChangeLanguage(int index) {
            if (IsDisposed || index < 0 || index == L.Index) return;
            if (busy) { languagePicker.SelectedIndex = L.Index; return; }
            bool saves = savesWorkspace != null, library = libraryWorkspace.Visible;
            bool checking = !checkUpdates.Enabled, safe = sessionSafe.Checked;
            string window = Store.ParseWindowSize(sessionWindow.Text) ?? sessionWindow.Text;
            int solo = saveSlot.SelectedIndex, map = mapSlot.SelectedIndex, stock = stockSlot.SelectedIndex;
            int filter = libraryFilter.SelectedIndex;
            string query = search.Text;
            var selected = Selected;
            // Your saves also contains an editable settings panel.
            string folder = null, legacy = null, display = null;
            bool safeDefault = false;
            int saveRow = -1;
            if (saves) {
                folder = savesWorkspace.Controls.Find("SteamFolder", true)[0].Text;
                legacy = savesWorkspace.Controls.Find("LegacyFolder", true)[0].Text;
                var input = savesWorkspace.Controls.Find("DefaultWindow", true)[0];
                display = Store.ParseWindowSize(input.Text) ?? input.Text;
                safeDefault = ((CheckBox)savesWorkspace.Controls.Find("DefaultSafe", true)[0]).Checked;
                var row = ((DataGridView)savesWorkspace.Controls.Find("SaveRows", true)[0]).CurrentRow;
                if (row != null) saveRow = row.Index;
            }
            try { L.Save(store.Home, index); }
            catch (Exception error) {
                FaultLog.Record("Language", error);
                languagePicker.SelectedIndex = L.Index;
                footer.Text = L.T("Could not save the language setting.");
                return;
            }

            SuspendLayout();
            try {
                ++savePreviewVersion;
                savePreview = null;
                loadedSlots = null;
                defaultWorksite = null;
                hints.RemoveAll();
                navigation.Clear();
                if (preview.Image != null) preview.Image.Dispose();
                if (worksiteImage.Image != null) worksiteImage.Image.Dispose();
                savesWorkspace = null;
                var oldView = Controls[0];
                Controls.Remove(oldView);
                oldView.Dispose();
                Build();
                sessionSafe.Checked = safe;
                sessionWindow.Text = DisplaySize(window);
                sessionWindow.SelectionLength = 0;
                saveSlot.SelectedIndex = solo;
                mapSlot.SelectedIndex = map;
                stockSlot.SelectedIndex = stock;
                search.Text = query;
                libraryFilter.SelectedIndex = filter;
                ShowCategory(category);
                if (selected != null) foreach (DataGridViewRow row in grid.Rows)
                    if (row.Tag == selected) grid.CurrentCell = row.Cells["name"];
                ShowWorkspace(library);
                if (checkedCatalogue != null) ShowGitHubUpdateCount(checkedCatalogue);
                checkUpdates.Enabled = !checking;
                pendingLauncher.Visible = launcherUpdate != null;
                if (launcherUpdate != null)
                    pendingLauncher.Text = L.T("Update launcher to ") + launcherUpdate.Tag.Replace("launcher-preview-", L.T("Preview "));
                footer.Text = L.T("Language saved.");
                languagePicker.Focus();
            } finally { ResumeLayout(true); }

            if (saves) {
                await ViewSaves();
                if (IsDisposed || savesWorkspace == null) return;
                savesWorkspace.Controls.Find("SteamFolder", true)[0].Text = folder;
                savesWorkspace.Controls.Find("LegacyFolder", true)[0].Text = legacy;
                savesWorkspace.Controls.Find("DefaultWindow", true)[0].Text = DisplaySize(display);
                ((CheckBox)savesWorkspace.Controls.Find("DefaultSafe", true)[0]).Checked = safeDefault;
                var rows = (DataGridView)savesWorkspace.Controls.Find("SaveRows", true)[0];
                if (saveRow >= 0 && saveRow < rows.Rows.Count) rows.CurrentCell = rows.Rows[saveRow].Cells[0];
            }
        }

        void Build() {
            var root = Stack(SizeType.Percent, SizeType.Absolute);
            root.RowStyles[1].Height = 34;
            Controls.Add(root);
            var shell = Across(224, -100);
            root.Controls.Add(shell, 0, 0);
            var rail = Stack(SizeType.Absolute, SizeType.AutoSize, SizeType.Percent, SizeType.AutoSize);
            rail.BackColor = Sidebar;
            rail.Padding = new Padding(12, 0, 12, 12);
            rail.RowStyles[0].Height = 90;
            rail.Controls.Add(Brand(), 0, 0);
            shell.Controls.Add(rail, 0, 0);
            playTab = RailButton(L.T("Play"), "\uE768", delegate { ShowWorkspace(false); });
            modsTab = RailButton(L.T("Mod library"), "\uE81E", delegate { ShowWorkspace(true); });
            savesTab = RailButton(L.T("Your saves"), "\uE74E", async delegate { await ViewSaves(); });
            coOpTab = RailButton(L.T("Online co-op"), "\uE716", async delegate { await OpenOnlineGuide(); });
            browseTab = RailButton(L.T("GitHub mods"), "\uE774", delegate { ShowWorkspace(true); BrowseGitHubMods(); });
            installTab = RailButton(L.T("Install from file"), "\uE896", async delegate { ShowWorkspace(true); await ImportMods(); });
            authorMod = RailButton(L.T("Mod studio…"), "\uE90F", async delegate { ShowWorkspace(true); await VehicleStudio(null); });
            openMods = RailButton(L.T("Open folder"), "\uE8B7", delegate {
                try { Process.Start("explorer.exe", "\"" + store.EnsureModsFolder(settings) + "\""); }
                catch (Exception error) { FaultLog.Record("Launcher.Layout.cs", error); footer.Text = error.Message; }
            });
            var tools = TextLabel(L.T("MOD TOOLS"), 9, Fade, FontStyle.Bold);
            tools.Margin = new Padding(12, 23, 0, 12);
            var mainNav = Stack(Enumerable.Repeat(SizeType.AutoSize, 11).ToArray());
            mainNav.AutoSize = true;
            mainNav.Dock = DockStyle.Top;
            mainNav.MaximumSize = new Size(199, 0);
            mainNav.Controls.AddRange(new Control[] {playTab, modsTab, savesTab, coOpTab,
                new Panel {Height = 1, Dock = DockStyle.Top, BackColor = Line, Margin = new Padding(9, 19, 9, 0)},
                tools, browseTab, installTab, authorMod, openMods});
            rail.Controls.Add(mainNav, 0, 1);
            foreach (Control navItem in mainNav.Controls) if (navItem is Button) navItem.MaximumSize = new Size(196, 44);
            configure = RailButton(L.T("Launcher settings"), "\uE713", delegate { OpenSettings(); });
            checkUpdates = RailButton(L.T("Check for updates"), "\uE72C", async delegate { await CheckForGitHubUpdates(true); });
            manageSpace = RailButton(L.T("Manage space"), "\uEDA2", delegate { OpenSpace(); });
            manageSpace.Name = "ManageSpace";
            var system = Stack(SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize);
            system.AutoSize = true;
            system.Dock = DockStyle.Top;
            system.MaximumSize = new Size(199, 0);
            system.Controls.AddRange(new Control[] {checkUpdates, manageSpace, configure});
            system.Controls.Add(BuildLanguagePicker(), 0, 3);
            rail.Controls.Add(system, 0, 3);
            rail.SizeChanged += delegate {
                int height = rail.Height < 660 ? 28 : rail.Height < 750 ? 32 : 39;
                rail.RowStyles[0].Height = rail.Height < 750 ? 67 : 84;
                foreach (var b in mainNav.Controls.OfType<Button>().Concat(system.Controls.OfType<Button>()))
                    if (b.Height != height) b.Height = height;
            };
            workspace = new Panel {Dock = DockStyle.Fill, Margin = Padding.Empty};
            shell.Controls.Add(workspace, 1, 0);
            footer = OneLine("", Fade, 9);
            issueSummary = OneLine("", Fade, 9);
            issueSummary.TextAlign = ContentAlignment.MiddleRight;
            issuesButton = Action(L.T("Folder issues"));
            issuesButton.Visible = false;
            issuesButton.Click += delegate { ShowMessages(L.T("Mods folder issues"), issues); };
            pendingMods = Action(L.T("Mod updates"), true);
            pendingMods.Visible = false;
            pendingMods.Click += delegate { ShowWorkspace(true); BrowseGitHubMods(); };
            pendingLauncher = Action(L.T("Update launcher"), true);
            pendingLauncher.Visible = false;
            pendingLauncher.Click += async delegate { await OpenLauncherUpdate(); };
            var status = Across(-100, 0, 0, 0, L.Index == 0 ? 252 : 291);
            status.BackColor = Sidebar;
            status.Padding = new Padding(18, 1, 16, 1);
            status.Controls.Add(footer, 0, 0);
            status.Controls.Add(issuesButton, 1, 0);
            status.Controls.Add(pendingMods, 2, 0);
            status.Controls.Add(pendingLauncher, 3, 0);
            status.Controls.Add(issueSummary, 4, 0);
            root.Controls.Add(status, 0, 1);

            BuildLibrary();
            playWorkspace = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty };
            BuildSession(playWorkspace);
            workspace.Controls.Add(playWorkspace);
            ShowWorkspace(false);
        }

        void ShowWorkspace(bool library) {
            if (savesWorkspace != null) {
                savesWorkspace.Dispose();
                savesWorkspace = null;
            }
            libraryWorkspace.Visible = library;
            playWorkspace.Visible = !library;
            playTab.BackColor = library ? Sidebar : Line;
            modsTab.BackColor = library ? Line : Sidebar;
            savesTab.BackColor = Sidebar;
            if (library) libraryWorkspace.BringToFront();
            else playWorkspace.BringToFront();
        }

        static TableLayoutPanel Header(Label caption, params Control[] buttons) {
            var row = Across(new[] {-100}.Concat(buttons.Select(b => 0)).ToArray());
            if (caption.AutoSize) caption.Anchor = AnchorStyles.Left;
            row.Controls.Add(caption, 0, 0);
            for (int i = 0; i < buttons.Length; ++i) {
                buttons[i].Anchor = AnchorStyles.Right;
                buttons[i].Margin = new Padding(9, 0, 0, 0);
                row.Controls.Add(buttons[i], i + 1, 0);
            }
            return row;
        }

        void BuildLibrary() {
            var body = Stack(SizeType.Absolute, SizeType.AutoSize, SizeType.Percent, SizeType.Absolute);
            libraryWorkspace = body;
            body.Padding = new Padding(24, 0, 24, 0);
            body.RowStyles[0].Height = 73;
            body.RowStyles[3].Height = 64;
            workspace.Controls.Add(body);
            title = TextLabel(L.T("Mod library"), 23, Ink, FontStyle.Bold);
            githubMods = Command(L.T("GitHub mods"), "\uE774");
            githubMods.Click += delegate { BrowseGitHubMods(); };
            import = Command(L.T("Install from file"), "\uE710", true);
            import.Click += async delegate { await ImportMods(); };
            refreshMods = Command(L.T("Refresh"), "\uE72C");
            refreshMods.Click += async delegate { await RefreshLibrary(false); };
            body.Controls.Add(Header(title, refreshMods, githubMods, import), 0, 0);
            var tabs = Inline();
            tabs.WrapContents = true;
            tabs.Dock = DockStyle.Fill;
            tabs.Margin = new Padding(0, 0, 0, 14);
            foreach (string entry in new[] {"All mods", "Vehicles", "Maps", "Items", "Production Facilities", "Prefabs", "Scripts / Tools"}) {
                string value = entry;
                var tab = Action(L.T(value));
                tab.Padding = new Padding(8, 0, 8, 0);
                tab.Margin = new Padding(0, 0, 4, 0);
                tab.FlatAppearance.MouseOverBackColor = Line;
                tab.Click += delegate { ShowCategory(value); };
                hints.SetToolTip(tab, Capability(value));
                tabs.Controls.Add(tab);
                navigation[value] = tab;
            }
            body.Controls.Add(tabs, 0, 1);
            var split = Across(-68, -32);
            body.Controls.Add(split, 0, 2);
            var library = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
            library.Margin = new Padding(0, 0, 17, 0);
            library.RowStyles[0].Height = 51;
            library.RowStyles[2].Height = 36;
            split.Controls.Add(library, 0, 0);
            var filters = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1,
                Margin = Padding.Empty, Padding = new Padding(0, 4, 0, 4) };
            filters.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            filters.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
            filters.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 143));
            search = new TextBox { AccessibleName = L.T("Search mod packages") };
            var searchPanel = InputFrame(search);
            searchPanel.Margin = new Padding(0, 0, 12, 0);
            var searchLabel = new Label { Text = L.T("Search"), Width = TextRenderer.MeasureText(L.T("Search"), Font).Width + 6, ForeColor = Fade,
                Dock = DockStyle.Left, TextAlign = ContentAlignment.MiddleLeft, Padding = Padding.Empty };
            searchPanel.Controls.Add(searchLabel);
            search.TextChanged += delegate { RefreshRows(); };
            searchLabel.Click += delegate { search.Focus(); };
            search.KeyDown += delegate(object sender, KeyEventArgs e) {
                if (e.KeyCode == Keys.Escape && search.Text.Length > 0) { search.Clear(); e.SuppressKeyPress = true; }
                if (e.KeyCode == Keys.Down && grid.Rows.Count > 0) { grid.Focus(); e.SuppressKeyPress = true; }
            };
            filters.Controls.Add(searchPanel, 0, 0);
            libraryFilter = Selector(L.T("Filter by library status"), L.T("All statuses"), L.T("Enabled"), L.T("Disabled"), L.T("On demand / stored"));
            libraryFilter.Margin = Padding.Empty;
            libraryFilter.DropDownWidth = 272;
            libraryFilter.SelectedIndexChanged += delegate { RefreshRows(); };
            filters.Controls.Add(libraryFilter, 1, 0);
            library.Controls.Add(filters, 0, 0);


            resultCount = TextLabel("", 9, Fade);
            librarySummary = OneLine("", Fade, 9);
            var summary = Header(librarySummary, resultCount);
            summary.Padding = new Padding(7, 0, 7, 0);
            library.Controls.Add(summary, 0, 2);
            var surface = new Panel { Dock = DockStyle.Fill, Margin = Padding.Empty, BackColor = PanelColor };
            Round(surface, 13);
            surface.Padding = new Padding(7, 7, 7, 7);
            BuildGrid();
            emptyLibrary = new Label { Dock = DockStyle.Fill, TextAlign = ContentAlignment.MiddleCenter,
                ForeColor = Fade, BackColor = PanelColor, AccessibleName = L.T("Empty mod library message") };
            surface.Controls.Add(emptyLibrary);
            surface.Controls.Add(grid);
            library.Controls.Add(surface, 0, 1);

            var details = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.AutoSize, SizeType.AutoSize,
                SizeType.AutoSize, SizeType.Percent, SizeType.Absolute, SizeType.Absolute);
            Card(details);
            details.Padding = new Padding(14, 0, 14, 14);
            details.RowStyles[0].Height = 0;
            details.RowStyles[6].Height = details.RowStyles[7].Height = 43;
            preview = new CoverImage { Dock = DockStyle.Fill, BackColor = PanelColor,
                Margin = new Padding(0, 10, 0, 8), Cursor = Cursors.Hand };
            preview.Click += delegate { ShowModImage(); };
            details.Controls.Add(preview, 0, 1);
            detailTitle = TextLabel("", 16, Ink, FontStyle.Bold);
            detailTitle.Margin = new Padding(0, 10, 0, 5);
            details.Controls.Add(detailTitle, 0, 2);
            detailStatus = TextLabel("", 9.5f, Green);
            detailKind = TextLabel("", 9.5f, Fade);
            var info = Inline();
            info.WrapContents = true;
            detailKind.Margin = new Padding(9, 0, 0, 0);
            info.Controls.AddRange(new Control[] {detailStatus, detailKind});
            details.Controls.Add(info, 0, 3);
            detailBody = OneLine("", Fade);
            detailBody.TextAlign = ContentAlignment.TopLeft;
            detailBody.Margin = new Padding(0, 12, 0, 0);
            details.Controls.Add(detailBody, 0, 5);
            toggle = Action(L.T("Enable")); toggle.Click += delegate { Toggle(); };
            tool = Action(L.T("Show file")); tool.Click += delegate { OpenSelected(); };
            viewImage = Action(L.T("Full image")); viewImage.Click += delegate { ShowModImage(); };
            uninstall = Action(L.T("Uninstall"));
            uninstall.Click += async delegate { await UninstallPackage(Selected, this); };
            foreach (var pair in new[] {new[] {tool, viewImage}, new[] {toggle, uninstall}}) {
                var row = Across(-50, -50);
                foreach (var b in pair) {
                    b.AutoSize = false;
                    b.Dock = DockStyle.Fill;
                    b.Padding = Padding.Empty;
                    b.Margin = new Padding(3, 6, 3, 0);
                    row.Controls.Add(b);
                }
                details.Controls.Add(row, 0, pair[0] == tool ? 6 : 7);
            }
            details.SizeChanged += delegate { if (preview.Image != null) UpdateImage(Selected); };
            split.Controls.Add(details, 1, 0);
            var back = Command(L.T("Back to Play"), "\uE768", true);
            back.Click += delegate { ShowWorkspace(false); };
            var help = OneLine("", Fade, 9);
            subtitle = help;
            body.Controls.Add(Header(help, back), 0, 3);
        }

        static Panel SizeFrame(ComboBox input) {
            var frame = InputFrame(input, 38);
            frame.Padding = new Padding(10, 5, 4, 4);
            return frame;
        }

        static string DisplaySize(string value) {
            string size = Store.ParseWindowSize(value);
            return size == null ? value : size == Store.UseGameDisplaySetting ? L.T(size) : size.Replace("x", " × ");
        }

        static ComboBox WindowSizeSelector(string current) {
            var selector = new DarkCombo {
                AccessibleName = L.T("Game window size"),
                AccessibleDescription = L.T("Choose a preset or type a width and height such as 1920x1080."),
                DropDownStyle = ComboBoxStyle.DropDown, Dock = DockStyle.Top, Margin = Padding.Empty,
                DrawMode = DrawMode.OwnerDrawVariable, ItemHeight = 22,
                IntegralHeight = false, MaxDropDownItems = 10, MaxLength = 32
            };
            selector.Items.AddRange(Store.Sizes.Select(L.T).ToArray());
            selector.Text = DisplaySize(current);
            selector.SelectionLength = 0;
            return selector;
        }

        sealed class LauncherSelector : DarkCombo {
            bool updatingChoices;

            public LauncherSelector(string name, string[] choices) {
                AccessibleName = name;
                Dock = DockStyle.Top;
                Margin = Padding.Empty;
                DropDownStyle = ComboBoxStyle.DropDownList;
                FlatStyle = FlatStyle.Flat;
                DrawMode = DrawMode.OwnerDrawVariable;
                IntegralHeight = false;
                ItemHeight = 32;
                MaxDropDownItems = 10;
                BackColor = Color.FromArgb(28,31,36);
                ForeColor = Ink;
                SetChoices(choices, 0);
            }

            public void SetChoices(string[] choices, int index) {
                bool rebuild = !Items.Cast<string>().SequenceEqual(choices);
                if (!rebuild && SelectedIndex == index) return;
                updatingChoices = true;
                try {
                    if (rebuild) {
                        BeginUpdate();
                        try {
                            Items.Clear();
                            Items.AddRange(choices);
                            SelectedIndex = index;
                        } finally { EndUpdate(); }
                    } else {
                        SelectedIndex = index;
                    }
                } finally { updatingChoices = false; }
            }

            protected override void OnSelectedIndexChanged(EventArgs e) {
                if (updatingChoices) return;
                base.OnSelectedIndexChanged(e);
            }
        }

        static LauncherSelector Selector(string name, params string[] options) {
            return new LauncherSelector(name, options);
        }

        class CoverImage : PictureBox {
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
            grid = new PackageGrid { Dock = DockStyle.Fill, BackgroundColor = PanelColor, BorderStyle = BorderStyle.None,
                GridColor = Line, CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal,
                EnableHeadersVisualStyles = false, ColumnHeadersBorderStyle = DataGridViewHeaderBorderStyle.None,
                AllowUserToAddRows = false, AllowUserToDeleteRows = false, AllowUserToResizeRows = false, ReadOnly = true,
                RowHeadersVisible = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect, MultiSelect = false,
                Margin = Padding.Empty, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
                AccessibleName = L.T("Mod packages") };
            grid.RowTemplate.Height = 56;
            grid.ColumnHeadersDefaultCellStyle.WrapMode = DataGridViewTriState.False;
            grid.ColumnHeadersHeight = 36;
            grid.ColumnHeadersDefaultCellStyle = new DataGridViewCellStyle { BackColor = Sidebar, ForeColor = Fade,
                SelectionBackColor = Sidebar, SelectionForeColor = Fade,
                Font = new Font("Segoe UI Semibold", 9f), Padding = new Padding(9, 0, 0, 0) };
            grid.DefaultCellStyle = new DataGridViewCellStyle { BackColor = PanelColor, ForeColor = Ink,
                SelectionBackColor = Selection, SelectionForeColor = Ink, Padding = new Padding(9, 0, 3, 0) };
            grid.Columns.Add(new DataGridViewCheckBoxColumn {
                Name = "enabled", HeaderText = "", Width = 39, AutoSizeMode = DataGridViewAutoSizeColumnMode.None,
                ThreeState = true, ToolTipText = L.T("Enable or disable the package. Space toggles the selected row.")
            });
            grid.Columns.Add("name", L.T("Package"));
            grid.Columns.Add("category", L.T("Category"));
            grid.Columns.Add("status", L.T("Status"));
            grid.Columns["name"].DefaultCellStyle.Padding = new Padding(62, 0, 0, 0);
            grid.Columns["name"].FillWeight = 51;
            grid.Columns["category"].FillWeight = 27;
            grid.Columns["status"].FillWeight = 22;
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

        // Decode map thumbnails through the Windows imaging codecs. Older Windows
        // installations may lack WebP support, so the built-in previews remain available.
        static Image MapThumbnail(ZipArchive archive) {
            var entry = archive.GetEntry("thumbnail.webp");
            if (entry == null || entry.Length < 16 || entry.Length > 2000000) return null;
            try {
                using (var source = entry.Open())
                using (var stream = new MemoryStream()) {
                    source.CopyTo(stream);
                    stream.Position = 0;
                    var decoder = BitmapDecoder.Create(stream, BitmapCreateOptions.DelayCreation, BitmapCacheOption.None);
                    var frame = decoder.Frames[0];
                    if (frame.PixelWidth > 4096 || frame.PixelHeight > 4096) return null;
                    var encoder = new PngBitmapEncoder();
                    encoder.Frames.Add(frame);
                    using (var output = new MemoryStream()) {
                        encoder.Save(output);
                        output.Position = 0;
                        return DetachedImage(output);
                    }
                }
            } catch (NotSupportedException) { }
            catch (FormatException) { }
            catch (System.Runtime.InteropServices.COMException) { }
            return null;
        }

        void ClearThumbnails() {
            foreach (var picture in thumbnails.Values) if (picture != null) picture.Dispose();
            thumbnails.Clear();
        }

        protected override void Dispose(bool disposing) {
            if (disposing) {
                hints.Dispose();
                ClearThumbnails();
                if (preview != null && preview.Image != null) preview.Image.Dispose();
                if (worksiteImage != null && worksiteImage.Image != null) worksiteImage.Image.Dispose();
            }
            base.Dispose(disposing);
        }

        void DrawThumbnail(Graphics g, Mod mod, Rectangle box) {
            if (mod == null || box.Width < 2 || box.Height < 2) return;
            string key = Store.Key(mod) + "|" + mod.File + "|" + mod.LastWriteUtcTicks;
            Image image;
            if (!thumbnails.TryGetValue(key, out image)) {
                if (thumbnails.Count >= 150) ClearThumbnails();
                bool fit;
                using (var source = mod.RuntimeRole == "aggregate-tipper-pto" ? null : LoadModImage(mod, out fit)) {
                    if (source != null) {
                        float ratio = Math.Min(132f / source.Width, 88f / source.Height);
                        image = new Bitmap(source, Math.Max(1, (int)(ratio * source.Width)), Math.Max(1, (int)(ratio * source.Height)));
                    }
                }
                thumbnails[key] = image;
            }
            if (image == null) {
                using (var font = new Font("Segoe MDL2 Assets", 16))
                    TextRenderer.DrawText(g, mod.Category == "Maps" ? "\uE707" :
                        mod.Category == "Scripts / Tools" ? "\uE713" : "\uE7B8", font, box, Fade,
                        TextFormatFlags.VerticalCenter | TextFormatFlags.HorizontalCenter);
                return;
            }
            float scale = Math.Min((float)box.Width / image.Width, (float)box.Height / image.Height);
            int w = (int)(image.Width * scale), h = (int)(image.Height * scale);
            if (mod.Category == "Maps") {
                var state = g.Save();
                using (var clip = Outline(box, 6)) g.SetClip(clip, CombineMode.Intersect);
                g.DrawImage(image, box);
                g.Restore(state);
            } else g.DrawImage(image, box.X + (box.Width - w) / 2, box.Y + (box.Height - h) / 2, w, h);
        }

        static void Tick(Graphics g, int x, int y, int size, bool on) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (var path = Outline(new Rectangle(x, y, size, size), 4)) {
                if (!on) {
                    using (var pen = new Pen(Fade, 1.3f)) g.DrawPath(pen, path);
                    return;
                }
                using (var fill = new SolidBrush(Gold)) g.FillPath(fill, path);
            }
            using (var pen = new Pen(BaseColor, 1.9f))
                g.DrawLines(pen, new[] {new Point(x + size / 5, y + size / 2),
                    new Point(x + 2 * size / 5, y + 7 * size / 10), new Point(x + 4 * size / 5, y + size / 3)});
        }

        sealed class SessionList : CheckedListBox {
            readonly Launcher owner;
            public SessionList(Launcher parent) {
                owner = parent;
                // WinForms derives the native checkbox hit area and row height from the list font.
                Font = new Font("Segoe UI", 32);
                SetStyle(ControlStyles.OptimizedDoubleBuffer, true);
            }
            protected override void OnHandleCreated(EventArgs e) {
                base.OnHandleCreated(e);
                SetWindowTheme(Handle, "DarkMode_Explorer", null);
            }
            protected override void OnDrawItem(DrawItemEventArgs e) {
                if (e.Index < 0 || e.Index >= Items.Count) return;
                var row = (SessionRow)Items[e.Index];
                var box = e.Bounds;
                var g = e.Graphics;
                using (var brush = new SolidBrush(PanelColor)) g.FillRectangle(brush,box);
                if (box.Bottom > ClientSize.Height && box.Top > 0) return;
                if (Focused && SelectedIndex == e.Index)
                    using (var fill = new SolidBrush(Hover))
                    using (var path = Outline(Rectangle.Inflate(box, -1,-1), 8)) g.FillPath(fill,path);
                using (var pen = new Pen(Line)) g.DrawLine(pen, 0, box.Y, box.Width, box.Y);
                var mod = row.Artwork;
                int y = box.Y + box.Height / 2;
                if (mod != null) {
                    Tick(g, 3, y - 8, 16, GetItemChecked(e.Index));
                    owner.DrawThumbnail(g, mod, new Rectangle(34, box.Y + 6, 68, box.Height - 12));
                }
                string[] parts = row.Label.Split('·');
                if (mod != null && mod.RuntimeRole == "aggregate-tipper-pto" && parts.Length > 1)
                    parts[1] = owner.SessionVehicles().Any(m => m.Id == "uk-aggregate-tipper") ? L.T("Required by tipper") : L.T("Required tool");
                var flags = TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis | TextFormatFlags.SingleLine | TextFormatFlags.NoPrefix;
                int right = box.Width > 380 && parts.Length > 1 ? 128 : 0;
                if (right > 0)
                    TextRenderer.DrawText(g, mod != null && mod.Category == "Vehicles" ? L.T("Vehicle") :
                        mod != null && mod.Category == "Maps" ? L.T("Map") : parts[1].Trim(), owner.packageCount.Font, new Rectangle(box.Right-right, box.Y, right, box.Height),
                        Fade, flags | TextFormatFlags.Right);
                int start = mod == null ? 0 : 115;
                TextRenderer.DrawText(g, mod == null ? row.Label : mod.Name, owner.readiness.Font, new Rectangle(start, box.Y, Math.Max(0, box.Width - start - right), box.Height),
                    mod == null ? Fade : Ink, flags);
                if (Focused && SelectedIndex == e.Index) e.DrawFocusRectangle();
            }
        }

        sealed class PackageGrid : DataGridView {
            public PackageGrid() { DoubleBuffered = true; }
            protected override void OnRowPrePaint(DataGridViewRowPrePaintEventArgs e) {
                base.OnRowPrePaint(e);
                if ((e.State & DataGridViewElementStates.Selected) == 0) return;
                var r = e.RowBounds;
                r.Width = ClientSize.Width - (VerticalScrollBar.Visible ? VerticalScrollBar.Width : 0);
                var g = e.Graphics;
                using (var fill = new SolidBrush(PanelColor)) g.FillRectangle(fill, r);
                g.SmoothingMode = SmoothingMode.AntiAlias;
                using (var fill = new SolidBrush(Selection))
                using (var shape = Outline(Rectangle.Inflate(r, -1,-1), 9)) g.FillPath(fill,shape);
                e.PaintParts &= ~(DataGridViewPaintParts.SelectionBackground | DataGridViewPaintParts.Background);
            }
            protected override void OnHandleCreated(EventArgs e) {
                base.OnHandleCreated(e);
                SetWindowTheme(Handle,"DarkMode_Explorer",null);
                foreach (Control child in Controls) if (child is ScrollBar) SetWindowTheme(child.Handle,"DarkMode_Explorer",null);
            }
        }

        void PaintPackageCheck(object sender, DataGridViewCellPaintingEventArgs e) {
            if (e.RowIndex < 0 || e.ColumnIndex < 0) return;
            var mod = grid.Rows[e.RowIndex].Tag as Mod;
            if (mod == null) return;
            var cell = e.CellBounds;
            if (e.ColumnIndex == grid.Columns["name"].Index) {
                e.Paint(cell, e.PaintParts);
                DrawThumbnail(e.Graphics, mod, new Rectangle(cell.Left + 3, cell.Top + 6, 53, cell.Height - 12));
                e.Handled = true;
            } else if (e.ColumnIndex == grid.Columns["enabled"].Index) {
                e.Paint(cell, e.PaintParts & (DataGridViewPaintParts.Background | DataGridViewPaintParts.SelectionBackground |
                    DataGridViewPaintParts.Border | DataGridViewPaintParts.Focus));
                e.Handled = true;
                if (grid.Rows[e.RowIndex].Selected)
                    using (var brush = new SolidBrush(Gold)) e.Graphics.FillRectangle(brush, cell.Left + 1, cell.Top + 9, 3, cell.Height - 18);
                if (InGame(mod)) Tick(e.Graphics, cell.Left + (cell.Width - 16) / 2, cell.Top + (cell.Height - 16) / 2, 16, mod.Enabled);
            }
        }

        void BuildSession(Panel parent) {
            var page = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
            page.Padding = new Padding(30, 0, 30, 0);
            page.RowStyles[0].Height = 90;
            page.RowStyles[2].Height = 88;
            session = Command(L.T("Review setup"), "\uE9D5");
            session.Click += delegate { ReviewSession(); };
            saveInfoButton = Command(L.T("Your saves"), "\uE74E");
            saveInfoButton.Click += async delegate { await ViewSaves(); };
            normalPlay = NormalPlayButton();
            FormClosing += delegate(object sender, FormClosingEventArgs e) {
                if (normalSessionActive && e.CloseReason == CloseReason.UserClosing) {
                    e.Cancel = true;
                    footer.Text = L.T("Keep the launcher open until Groundwork closes.");
                }
            };
            page.Controls.Add(Header(TextLabel(L.T("Play"), 23, Ink, FontStyle.Bold), session, saveInfoButton, normalPlay), 0, 0);
            var columns = Across(-51, -49);
            page.Controls.Add(columns, 0, 1);
            var left = Stack(SizeType.Percent, SizeType.Absolute);
            left.Margin = new Padding(0, 0, 9, 0);
            left.RowStyles[1].Height = 327;
            columns.Controls.Add(left, 0, 0);

            mapArtwork = new Panel {Dock = DockStyle.Fill, Margin = new Padding(0, 0, 0, 16), BackColor = PanelColor};
            worksiteImage = new MapCover { Dock = DockStyle.Fill, BackColor = PanelColor };
            mapArtwork.Controls.Add(worksiteImage);
            launchTarget = Action(L.T("Change map"));
            launchTarget.Dock = DockStyle.None;
            launchTarget.AutoSize = false;
            launchTarget.Size = new Size(145, 38);
            launchTarget.Click += delegate { ShowMapChoices(); };
            worksiteImage.Controls.Add(launchTarget);
            worksiteImage.SizeChanged += delegate {
                launchTarget.Location = new Point(worksiteImage.Width - launchTarget.Width - 19,
                    worksiteImage.Height - launchTarget.Height - 21);
                worksiteImage.Invalidate();
            };
            left.Controls.Add(mapArtwork, 0, 0);

            var setup = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
            Card(setup);
            setup.RowStyles[0].Height = 62;
            setup.Padding = new Padding(22, 20, 22, 14);
            setup.RowStyles[2].Height = 47;
            setup.Controls.Add(TextLabel(L.T("Session settings"), 13.5f, Ink, FontStyle.Bold), 0, 0);
            left.Controls.Add(setup, 0, 1);
            sessionOptions = new TableLayoutPanel {Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 2, Margin = Padding.Empty};
            for (int i = 0; i < 2; ++i) {
                sessionOptions.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50));
                sessionOptions.RowStyles.Add(new RowStyle(SizeType.Percent, 50));
            }
            var slots = Enumerable.Range(1, 10).Select(slot => L.T("Slot ") + slot.ToString("00")).ToArray();
            saveSlot = Selector(L.T("Solo vehicle save slot"), slots);
            saveSlot.SelectedIndex = Math.Min(10, Math.Max(1, settings.Slot)) - 1;
            mapSlot = Selector(L.T("Solo map save slot"), slots);
            var slotOptions = new Panel { Dock = DockStyle.Top, Height = 40, Margin = Padding.Empty };
            slotOptions.Controls.Add(saveSlot);
            slotOptions.Controls.Add(mapSlot);
            stockSlot = Selector(L.T("Stock game save slot"), new[] {L.T("Game menu")}.Concat(slots).ToArray());
            slotOptions.Controls.Add(stockSlot);
            foreach (var slotSelector in new[] {saveSlot, mapSlot, stockSlot})
                slotSelector.DropDownClosed += delegate {
                    BeginInvoke(new Action(UpdateSaveSlotLabels));
                };
            soloSlotField = SessionField(L.T("Save slot"), slotOptions, true);
            sessionOptions.Controls.Add(soloSlotField, 0, 0);
            mapDifficulty = Selector(L.T("Solo session difficulty"), Difficulties.Select(L.T).ToArray());
            mapDifficulty.ShowLock = true;
            mapDifficulty.AccessibleDescription = L.T("Choose a difficulty for an empty slot. Existing saves keep their own difficulty.");
            mapDifficulty.SelectedIndexChanged += delegate {
                if (Store.RailMap(worksites[selectedWorksiteIndex].Map)) railDifficulty = mapDifficulty.SelectedIndex;
                else if (UsesMapRuntime(worksites[selectedWorksiteIndex])) worksiteDifficulty = mapDifficulty.SelectedIndex;
                else stockDifficulty = mapDifficulty.SelectedIndex;
            };
            difficultyField = SessionField(L.T("Difficulty"), mapDifficulty, false);
            sessionOptions.Controls.Add(difficultyField, 1, 0);
            sessionWindow = WindowSizeSelector(settings.Window);
            sessionOptions.Controls.Add(SessionField(L.T("Window size"), SizeFrame(sessionWindow), true), 0, 1);
            sessionSafe = new SafeCheck { Text = L.T("Safe graphics"), Checked = settings.Safe,
                ForeColor = Ink, Margin = Padding.Empty };
            sessionOptions.Controls.Add(SessionField(L.T("Graphics"), sessionSafe, false), 1, 1);
            setup.Controls.Add(sessionOptions, 0, 1);
            sessionHint = OneLine("", Fade, 10);
            sessionHint.Paint += delegate(object sender, PaintEventArgs e) { using (var rule = new Pen(Line)) e.Graphics.DrawLine(rule, 0, 0, sessionHint.Width, 0); };
            sessionHint.TextChanged += delegate { hints.SetToolTip(sessionHint, sessionHint.Text); };
            sessionHint.Margin = new Padding(0, 4, 0, 0);
            setup.Controls.Add(sessionHint, 0, 2);
            foreach (var slotSelector in new[] {saveSlot, mapSlot, stockSlot})
                slotSelector.SelectedIndexChanged += delegate { UpdateSelectedSaveDetails(); };
            var right = Stack(SizeType.Percent, SizeType.Absolute);
            right.Margin = new Padding(9, 0, 0, 0);
            right.RowStyles[1].Height = 224;
            columns.Controls.Add(right, 1, 0);
            var packages = Stack(SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
            Card(packages);
            packages.Padding = new Padding(22, 13, 22, 11);
            packages.RowStyles[0].Height = 45;
            packages.RowStyles[2].Height = 48;
            packages.Margin = new Padding(0, 0, 0, 16);
            packageCount = TextLabel("", 10, Fade);
            packages.Controls.Add(Header(TextLabel(L.T("Session mods"), 14, Ink, FontStyle.Bold), packageCount), 0, 0);
            sessionPackages = new SessionList(this) { CheckOnClick = true, BackColor = PanelColor, ForeColor = Ink,
                BorderStyle = BorderStyle.None, IntegralHeight = false, Dock = DockStyle.Fill,
                Margin = Padding.Empty, AccessibleName = L.T("Session packages. Tick the vehicles and placements to include.") };
            sessionPackages.ItemCheck += UpdateSessionSelection;
            packages.Controls.Add(sessionPackages, 0, 1);

            manageMods = LinkButton(L.T("Manage mods"));
            Symbol(manageMods, "\uE81E");
            manageMods.Anchor = AnchorStyles.Left;
            manageMods.Click += delegate { ShowWorkspace(true); };
            sessionStatus = OneLine("", Fade, 10);
            sessionStatus.TextAlign = ContentAlignment.MiddleRight;
            var links = Across(0, -100);
            links.Controls.AddRange(new Control[] {manageMods, sessionStatus});
            links.Paint += delegate(object sender, PaintEventArgs e) {
                using (var pen = new Pen(Line)) e.Graphics.DrawLine(pen,0,0,links.Width,0);
            };
            packages.Controls.Add(links, 0, 2);
            right.Controls.Add(packages, 0, 0);
            var recent = Stack(SizeType.Absolute, SizeType.Percent);
            Card(recent);
            recent.Padding = new Padding(22, 15, 22, 15);
            recent.RowStyles[0].Height = 40;
            recentLink = LinkButton(L.T("View all  ›"));
            recentLink.Click += async delegate { await ViewSaves(); };
            recent.Controls.Add(Header(TextLabel(L.T("Recent saves"), 13.5f, Ink, FontStyle.Bold), recentLink), 0, 0);
            recentSaves = Stack(SizeType.Percent, SizeType.Percent);
            recent.Controls.Add(recentSaves, 0, 1);
            right.Controls.Add(recent, 0, 1);
            launchSummary = OneLine("", Fade, 11);
            onlinePlay = Command(L.T("Online co-op"), "\uE716");
            onlinePlay.MinimumSize = new Size(159, 46);
            onlinePlay.Click += async delegate { await OpenOnlineGuide(); };
            launch = Command(L.T("Play solo"), "\uE768", true);
            launch.MinimumSize = new Size(202, 46);
            launch.Font = new Font("Segoe UI Semibold", 12);
            launch.Click += async delegate { await Launch(); };
            rakeToggle = new SafeCheck { Text = L.T("Rake"), Checked = settings.RakeEnabled,
                Name = "RakeToggle", AccessibleName = L.T("Rake"), Width = 124, Anchor = AnchorStyles.Left };
            hints.SetToolTip(rakeToggle, L.T("Rake") + "  ·  Home  ·  0.75–6 m");
            rakeToggle.CheckedChanged += delegate {
                if (settings.RakeEnabled == rakeToggle.Checked) return;
                settings.RakeEnabled = rakeToggle.Checked;
                try { store.Save(settings); }
                catch (Exception error) {
                    settings.RakeEnabled = !settings.RakeEnabled;
                    rakeToggle.Checked = settings.RakeEnabled;
                    footer.Text = error.Message;
                }
            };
            var actions = Across(143, -100, 0, 0, 0);
            readiness = OneLine("", Green, 11);
            readiness.Font = new Font("Segoe UI Semibold", 11);
            actions.Controls.AddRange(new Control[] {readiness, launchSummary, rakeToggle, onlinePlay, launch});
            launch.Margin = new Padding(2, 0, 0, 0);
            page.Controls.Add(actions, 0, 2);
            page.SizeChanged += delegate {
                int h = page.ClientSize.Height;
                int w = page.ClientSize.Width;
                bool shortPage = h < 785;
                page.Padding = new Padding(w < 950 ? 17 : 30, 0, w < 950 ? 17 : 30, 0);
                page.RowStyles[0].Height = shortPage ? 63 : 90;
                page.RowStyles[2].Height = shortPage ? 64 : 88;
                left.RowStyles[1].Height = shortPage ? 237 : Math.Min(340, h * .39f);
                setup.RowStyles[0].Height = shortPage ? 33 : 62;
                setup.RowStyles[2].Height = shortPage ? 35 : 47;
                setup.Padding = shortPage ? new Padding(16, 12, 16, 9) : new Padding(22, 20, 22, 14);
                right.RowStyles[1].Height = shortPage ? 155 : 224;
                recent.Padding = shortPage ? new Padding(15, 6, 15, 5) : new Padding(22, 15, 22, 15);
                packages.Padding = shortPage ? new Padding(15, 5, 15, 5) : new Padding(22, 13, 22, 11);
                actions.ColumnStyles[0].Width = w < 870 ? 0 : 143;
            };
            parent.Controls.Add(page);
        }

        static Panel SessionField(string caption, Control field, bool left) {
            var panel = new Panel { Dock = DockStyle.Fill, Margin = new Padding(0, 0, left ? 14 : 0, 1) };
            var label = TextLabel(caption, 10.5f, Ink);
            label.Dock = DockStyle.Top;
            label.AutoSize = false;
            label.Height = 25;
            field.Dock = DockStyle.Top;
            panel.Controls.Add(field);
            panel.Controls.Add(label);
            return panel;
        }

        void UpdateWorksitePreview(Worksite site) {
            string stockFile = Path.Combine(settings.Game ?? "", "assets", "maps", "main-map.groundwork-simulator-map");
            string key = site.Map == null ? site.Name + "|" + stockFile + "|" + defaultMapStamp : site.Map.File + "|" + site.Map.LastWriteUtcTicks;
            if (!String.Equals(worksiteImage.Tag as string, key, StringComparison.Ordinal)) {
                var old = worksiteImage.Image;
                bool fit;
                var map = site.Map;
                if (site.Kind == WorksiteKind.Stock && File.Exists(stockFile))
                    map = new Mod {Category = "Maps", Id = "main-map", File = stockFile};
                worksiteImage.Image = map == null ? null : LoadModImage(map, out fit);
                if (old != null) old.Dispose();
                worksiteImage.Tag = key;
            }
            ((MapCover)worksiteImage).MapName = site.Name;
            worksiteImage.Invalidate();
            worksiteImage.AccessibleName = site.Name + L.T(" map preview");
            hints.SetToolTip(launchTarget, site.Name);
            mapArtwork.Invalidate();
        }

        sealed class SessionRow {
            public readonly string Label;
            public readonly Mod Package, Artwork;
            public SessionRow(string label, Mod package = null, Mod artwork = null) {
                Label = label;
                Package = package;
                Artwork = artwork ?? package;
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
            if (e.NewValue == CheckState.Checked && row.Package.Category == "Vehicles" && row.Package.Id != FellwardId) {
                foreach (var excavator in settings.Mods.Where(mod => mod.Id == FellwardId))
                    sessionSelections[Store.Key(excavator)] = false;
            }
            sessionSelections[Store.Key(row.Package)] = e.NewValue == CheckState.Checked;
            BeginInvoke(new Action(ShowDetail));
        }

        void ShowSessionPackages(Worksite site, List<Mod> selected) {
            var current = sessionPackages.SelectedItem as SessionRow;
            int first = Math.Max(0, sessionPackages.TopIndex);
            updatingSessionPackages = true;
            sessionPackages.BeginUpdate();
            try {
                sessionPackages.Items.Clear();
                if (site.Kind == WorksiteKind.Legacy || Store.RailMap(site.Map)) {
                    foreach (var package in MapPackagesFor(site))
                        sessionPackages.Items.Add(new SessionRow(DescribeMod(package), null, package), true);
                } else {
                    if (site.Map != null) sessionPackages.Items.Add(new SessionRow(DescribeMod(site.Map), null, site.Map), true);
                    var options = AvailablePlacements(site).Concat(AvailableVehicles()).Concat(AvailableDialMods()).ToList();
                    // Keep a stable order while ticking rows. Put enabled packages above stored ones.
                    var pto = Pto();
                    bool addedPto = false;
                    foreach (var package in options.OrderByDescending(m => m.Enabled).ThenBy(m => RequiresPto(m))) {
                        if (!package.Enabled && !addedPto && pto != null && selected.Contains(pto)) {
                            sessionPackages.Items.Add(new SessionRow(DescribeMod(pto), null, pto), true);
                            addedPto = true;
                        }
                        int index = sessionPackages.Items.Add(new SessionRow(DescribeMod(package) + (package.Id == FellwardId ? L.T("  ·  Solo vehicle") : ""), package),
                            IsSessionSelected(package));
                        if (current != null && current.Package != null && Store.Key(current.Package) == Store.Key(package))
                            sessionPackages.SelectedIndex = index;
                    }
                    if (!addedPto && pto != null && selected.Contains(pto)) sessionPackages.Items.Add(new SessionRow(DescribeMod(pto), null, pto), true);
                    if (pto == null && selected.Any(RequiresPto))
                        sessionPackages.Items.Add(new SessionRow(L.T("Groundwork PTO required")), false);
                }
                if (sessionPackages.Items.Count == 0)
                    sessionPackages.Items.Add(new SessionRow(L.T("No mods selected")), false);
                int count = sessionPackages.CheckedItems.Count;
                packageCount.Text = count + L.T(" selected");
                bool missing = selected.Any(RequiresPto) && !selected.Contains(Pto());
                var active = selected.Concat(MapPackagesFor(site)).ToList();
                var dial = DialFor(site);
                if (dial != null) active.Add(dial);
                var ids = new HashSet<string>(active.Select(m => m.Id), StringComparer.Ordinal);
                bool verified = active.All(m => (m.Requires ?? new string[0]).All(ids.Contains));
                sessionStatus.Text = missing ? L.T("Groundwork PTO required") : verified ? L.T("Dependencies met") : L.T("Check dependencies");
                readiness.Text = busy ? L.T("Working…") : missing || !verified ? L.T("Check mods") : gameDetected ? L.T("●  Ready to play") : L.T("Set game folder");
                readiness.ForeColor = !busy && verified && !missing && gameDetected ? Ink : Gold;
                sessionStatus.ForeColor = missing ? Gold : Fade;
                issueSummary.Text = (issues.Count == 0 ? L.T("No folder issues     |     ") : "") + count + (count == 1 ? L.T(" mod selected") : L.T(" mods selected"));
            } finally {
                if (first > 0 && first < sessionPackages.Items.Count) sessionPackages.TopIndex = first;
                sessionPackages.EndUpdate();
                updatingSessionPackages = false;
            }
        }

        void ShowMapChoices() {
            if (busy || worksites == null) return;
            var menu = new ContextMenuStrip {
                BackColor = PanelColor, ForeColor = Ink, Font = launchTarget.Font,
                ShowImageMargin = false, ShowCheckMargin = true, AccessibleName = L.T("Available maps")
            };
            for (int index = 0; index < worksites.Count; index++) {
                int choice = index;
                var item = new ToolStripMenuItem(worksites[index].Name.Replace("&", "&&")) {
                    Checked = index == selectedWorksiteIndex, ForeColor = Ink,
                    Padding = new Padding(8, 6, 16, 6)
                };
                item.Click += delegate {
                    if (busy) return;
                    if (Store.RailMap(worksites[choice].Map) != Store.RailMap(worksites[selectedWorksiteIndex].Map)) {
                        bool rail = Store.RailMap(worksites[choice].Map);
                        if (rail) previousMapSlot = mapSlot.SelectedIndex;
                        mapSlot.SelectedIndex = rail ? 2 : Math.Max(0, previousMapSlot);
                    }
                    selectedWorksiteIndex = choice;
                    ShowDetail();
                };
                menu.Items.Add(item);
            }
            menu.Closed += delegate {
                // Complete menu click dispatch before disposing the selected item.
                BeginInvoke(new Action(menu.Dispose));
            };
            menu.Show(launchTarget, new Point(launchTarget.Width, launchTarget.Height), ToolStripDropDownDirection.BelowLeft);
        }

        void ReviewSession() {
            var selected = worksites[selectedWorksiteIndex];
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
            details.RowStyles[1].Height = hasImage ? Math.Max(80, Math.Min(350, Math.Min(details.ClientSize.Height - 290, details.ClientSize.Width * 3 / 4))) : 0;
            int textWidth = Math.Max(240, details.ClientSize.Width - 40);
            detailTitle.MaximumSize = new Size(textWidth, 65);
            hints.SetToolTip(detailBody, detailBody.Text);
            if (hasImage) preview.Invalidate();
            preview.Visible = viewImage.Visible = hasImage;
            preview.AccessibleName = mod == null ? L.T("Mod preview") : mod.Name + L.T(" preview");
        }

        static Image LoadModImage(Mod mod, out bool fit) {
            fit = true;
            try {
                if ((mod.Category == "Maps" || Path.GetExtension(mod.File).Equals(".gwsvehicle",
                        StringComparison.OrdinalIgnoreCase)) && File.Exists(mod.File)) {
                    using (var archive = ZipFile.OpenRead(mod.File)) {
                        if (mod.Category == "Maps") {
                            var thumbnail = MapThumbnail(archive);
                            if (thumbnail != null) return thumbnail;
                        }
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
                    AccessibleName = Selected.Name + L.T(" image") };
                dialog.KeyDown += delegate(object sender, KeyEventArgs e) { if (e.KeyCode == Keys.Escape) dialog.Close(); };
                dialog.Controls.Add(image);
                if (screenshot != null) {
                    var swap = Action(L.T("Show in-game screenshot"));
                    swap.Dock = DockStyle.Bottom;
                    swap.Click += delegate {
                        bool showingShop = ReferenceEquals(image.Image, preview.Image);
                        image.Image = showingShop ? screenshot : preview.Image;
                        swap.Text = showingShop ? L.T("Show shop image") : L.T("Show in-game screenshot");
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
