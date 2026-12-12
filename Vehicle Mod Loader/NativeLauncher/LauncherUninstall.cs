using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

namespace GroundworkLauncher {
    internal static class LauncherUninstall {
        [STAThread]
        static void Main() {
            L.Load(Installation.Home);
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            string launcher = Installation.LauncherPath;
            string installedHelper = Path.Combine(Path.GetDirectoryName(launcher), Installation.UninstallerName);
            try {
                if (Installation.SamePath(Application.ExecutablePath, installedHelper)) {
                    string worker = Path.Combine(Path.GetTempPath(), "Groundwork-Uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
                    File.Copy(installedHelper, worker);
                    using (Process.Start(new ProcessStartInfo(worker) { UseShellExecute = false,
                        WorkingDirectory = Path.GetTempPath() })) { }
                    return;
                }
                Application.Run(Dialog(launcher));
            } catch (Exception error) {
                using (var dialog = Dialog(launcher, error.Message)) dialog.ShowDialog();
            }
        }

        static Form Dialog(string launcher, string startupError = null) {
            var form = new Form { Text = L.T("Uninstall ") + Installation.AppName, StartPosition = FormStartPosition.CenterScreen,
                ClientSize = new Size(600, 300), FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false,
                MinimizeBox = false, Font = new Font("Segoe UI", 10), Padding = new Padding(20) };
            var content = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4 };
            content.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            content.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            content.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
            content.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            content.Controls.Add(new Label { AutoSize = true, MaximumSize = new Size(542, 0), Margin = new Padding(0,0,0,12),
                Text = L.T("Remove the installed launcher and its Start menu shortcut. Groundwork, saves, save backups and settings stay on this PC.") }, 0, 0);
            var packages = new CheckBox { Text = L.T("Permanently delete installed and cached mod packages"), AutoSize = true, MaximumSize = new Size(542, 0),
                Margin = new Padding(0,0,0,8) };
            content.Controls.Add(packages, 0, 1);
            var status = new Label { Dock = DockStyle.Fill, Text = startupError ?? "" };
            content.Controls.Add(status, 0, 2);
            var buttons = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, FlowDirection = FlowDirection.RightToLeft };
            var cancel = new Button { Text = L.T("Cancel"), AutoSize = true, DialogResult = DialogResult.Cancel };
            var uninstall = new Button { Text = L.T("Uninstall"), AutoSize = true, Enabled = startupError == null };
            buttons.Controls.Add(cancel);
            buttons.Controls.Add(uninstall);
            content.Controls.Add(buttons, 0, 3);
            form.Controls.Add(content);
            form.CancelButton = cancel;
            packages.CheckedChanged += delegate {
                status.Text = packages.Checked
                    ? L.T("You’ll need to reinstall any packages required by your modded saves.") : "";
            };
            uninstall.Click += delegate {
                try {
                    using (var key = Registry.CurrentUser.OpenSubKey(Installation.RegistryFolder, true))
                        Remove(launcher, Installation.ShortcutPath, Installation.Home, packages.Checked, key);
                    status.Text = Installation.AppName + L.T(" has been uninstalled.");
                    uninstall.Enabled = packages.Enabled = false;
                    cancel.Text = L.T("Close");
                } catch (IOException error) {
                    status.Text = L.T("Close the launcher and retry. ") + error.Message;
                } catch (Exception error) {
                    status.Text = error.Message;
                }
            };
            return form;
        }

        internal static void Remove(string launcher, string shortcut, string home, bool deletePackages, RegistryKey registry) {
            using (Installation.Lock(home)) {
                string folder = Path.GetDirectoryName(launcher);
                if (Directory.Exists(folder) && !PlainDirectory(folder))
                    throw new IOException(L.T("The launcher program folder is a link."));
                var packages = deletePackages ? PackageFiles(home).Distinct(StringComparer.OrdinalIgnoreCase).ToArray()
                    : new string[0];

                if (File.Exists(launcher)) File.Delete(launcher);
                foreach (string path in packages) File.Delete(path);
                if (File.Exists(shortcut) && Installation.SamePath(Installation.ShortcutTarget(Installation.OpenShortcut(shortcut)), launcher))
                    File.Delete(shortcut);
                if (Directory.Exists(folder)) {
                    foreach (string path in Directory.EnumerateFiles(folder)) {
                        string name = Path.GetFileName(path);
                        if (name == Installation.UninstallerName || Regex.IsMatch(name,
                            @"\A" + Regex.Escape(Installation.AppName) + @"(?:\.exe\.previous-[0-9a-f]{32}|-previous-[0-9a-f]{32}\.lnk)\z"))
                            File.Delete(path);
                    }
                    if (!Directory.EnumerateFileSystemEntries(folder).Any()) Directory.Delete(folder);
                }
                if (registry != null) registry.DeleteSubKey(Installation.RegistryName, false);
            }
        }

        static IEnumerable<string> PackageFiles(string home) {
            string config = Path.Combine(home, "launcher.json");
            if (Installation.CranePreview) {
                foreach (string path in TopPackages(Installation.ModsPath(home, null))) yield return path;
            } else if (File.Exists(config)) {
                var settings = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(config));
                object value;
                string game = settings.TryGetValue("Game", out value) ? value as string : null;
                if (!String.IsNullOrEmpty(game) && Path.IsPathRooted(game) && File.Exists(Path.Combine(game, "game.exe"))) {
                    foreach (string path in TopPackages(Installation.ModsPath(home, game))) yield return path;
                }
            }

            foreach (string folder in new[] { "Fleet Packages", "GitHub Downloads", "Uninstalled Mods" }) {
                string cache = Path.Combine(home, folder);
                if (!PlainDirectory(cache)) continue;
                foreach (string version in Directory.EnumerateDirectories(cache)) {
                    if (!Regex.IsMatch(Path.GetFileName(version), @"\A(?:[a-fA-F0-9]{64}|[0-9]{8}-[0-9]{6}-[a-fA-F0-9]{32})\z"))
                        continue;
                    foreach (string path in TopPackages(version)) yield return path;
                }
            }
        }

        static IEnumerable<string> TopPackages(string folder) {
            if (!PlainDirectory(folder)) yield break;
            foreach (string file in Directory.EnumerateFiles(folder)) {
                string extension = Path.GetExtension(file).ToLowerInvariant();
                if ((extension == ".gwsmod" || extension == ".gwsvehicle" || extension == ".groundwork-simulator-map") &&
                    (File.GetAttributes(file) & FileAttributes.ReparsePoint) == 0)
                    yield return file;
            }
        }

        static bool PlainDirectory(string path) {
            return Directory.Exists(path) && (File.GetAttributes(path) & FileAttributes.ReparsePoint) == 0;
        }
    }
}
