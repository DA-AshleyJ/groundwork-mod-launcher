using System;
using System.Drawing;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        Button checkUpdates;
        string launcherUpdateUrl;

        async Task CheckForGitHubUpdates(bool manual) {
            if (!checkUpdates.Enabled) return;
            checkUpdates.Enabled = false;
            if (manual) footer.Text = "Checking GitHub for updates…";
            var release = Task.Run(() => GitHubCatalogue.ReadLauncherUpdate());
            var catalogue = Task.Run(() => GitHubCatalogue.Read());
            bool launcherChecked = false, modsChecked = false;
            int updates = 0;
            try {
                launcherUpdateUrl = await release;
                launcherChecked = true;
            } catch (Exception) { }
            try {
                var latest = await catalogue;
                if (IsDisposed) return;
                updates = ShowGitHubUpdateCount(latest);
                modsChecked = true;
            } catch (Exception) { }
            if (IsDisposed) return;
            checkUpdates.Text = launcherUpdateUrl == null ? "Check for updates" : "Launcher update available";
            checkUpdates.Enabled = true;
            if (manual) {
                if (!launcherChecked || !modsChecked) footer.Text = "Could not complete the GitHub update check. Try again.";
                else if (launcherUpdateUrl != null) footer.Text = "A new launcher is available. Open the release to download it.";
                else footer.Text = updates == 0 ? "Your launcher and installed mods are current."
                    : updates + (updates == 1 ? " mod update available in GitHub mods." : " mod updates available in GitHub mods.");
            }
        }

        int ShowGitHubUpdateCount(GitHubCatalogue catalogue) {
            int count = catalogue.Packages.Count(package => {
                var installed = InstalledPackage(package);
                return installed != null && !Store.MatchesRelease(installed, package);
            });
            githubMods.Text = count == 0 ? "GitHub mods" : "GitHub mods (" + count + " updates)";
            return count;
        }

        async Task OpenLauncherUpdate() {
            if (launcherUpdateUrl == null) await CheckForGitHubUpdates(true);
            if (launcherUpdateUrl == null || IsDisposed) return;
            try { Process.Start(new ProcessStartInfo(launcherUpdateUrl) { UseShellExecute = true }); }
            catch (Exception error) { footer.Text = error.Message; }
        }

        Mod InstalledPackage(GitHubPackage package) {
            return package == null ? null : settings.Mods.FirstOrDefault(mod => Store.Key(mod) == package.Key);
        }

        void BrowseGitHubMods() {
            if (busy) return;
            using (var dialog = new Form { Text = "GitHub mods", StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(650, 411), MinimumSize = new Size(510, 360),
                Padding = new Padding(18), BackColor = Sidebar, ForeColor = Ink, MinimizeBox = false }) {
                var layout = Stack(SizeType.Percent, SizeType.AutoSize, SizeType.AutoSize);
                var packages = new ListView { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true,
                    MultiSelect = false, HideSelection = false, BackColor = PanelColor, ForeColor = Ink,
                    Font = new Font("Segoe UI", 10f), AccessibleName = "GitHub mod catalogue" };
                packages.Columns.Add("Mod", 270);
                packages.Columns.Add("Category", 134);
                packages.Columns.Add("Status", 136);
                var status = TextLabel("", 9, Fade);
                status.Margin = new Padding(0, 9, 0, 9);
                var buttons = Inline();
                var install = Action("Install", true);
                var remove = Action("Uninstall");
                var refresh = Action("Refresh");
                var close = Action("Close");
                buttons.Controls.AddRange(new Control[] { install, remove, refresh, close });
                layout.Controls.Add(packages, 0, 0);
                layout.Controls.Add(status, 0, 1);
                layout.Controls.Add(buttons, 0, 2);
                dialog.Controls.Add(layout);
                close.Click += delegate { dialog.Close(); };
                dialog.CancelButton = close;

                GitHubCatalogue catalogue = null;
                bool working = false;
                Func<GitHubPackage> selected = () => packages.SelectedItems.Count == 0 ? null :
                    (GitHubPackage)packages.SelectedItems[0].Tag;
                Action buttonsState = () => {
                    var package = selected();
                    var installed = InstalledPackage(package);
                    install.Text = installed == null ? "Install" : "Update";
                    install.Enabled = !working && package != null && catalogue.InstallOrder(package)
                        .Any(entry => !Store.MatchesRelease(InstalledPackage(entry), entry));
                    remove.Enabled = !working && installed != null;
                    refresh.Enabled = close.Enabled = !working;
                };
                Action update = () => {
                    var previous = selected();
                    packages.BeginUpdate();
                    packages.Items.Clear();
                    if (catalogue != null) {
                        foreach (var entry in catalogue.Packages.OrderBy(item => item.Name, StringComparer.CurrentCultureIgnoreCase)) {
                            var current = InstalledPackage(entry);
                            string state = current == null ? "Available" :
                                !Store.MatchesRelease(current, entry) ? "Update available" :
                                catalogue.InstallOrder(entry).Any(dependency => InstalledPackage(dependency) == null) ? "Needs a dependency" :
                                current.Enabled ? "Installed" : "Installed · disabled";
                            var row = new ListViewItem(new[] { entry.Name, entry.Category, state }) { Tag = entry };
                            packages.Items.Add(row);
                            if (previous != null && previous.Key == entry.Key) row.Selected = true;
                        }
                    }
                    if (packages.SelectedItems.Count == 0 && packages.Items.Count != 0) packages.Items[0].Selected = true;
                    packages.EndUpdate();
                    buttonsState();
                };
                Func<Task> load = async () => {
                    working = true; status.Text = "Checking GitHub…"; buttonsState();
                    try {
                        catalogue = await Task.Run(() => GitHubCatalogue.Read());
                        ShowGitHubUpdateCount(catalogue);
                        status.Text = "Choose a mod to install, update or uninstall.";
                    } catch (Exception error) {
                        status.Text = "Could not reach the GitHub catalogue. " + error.Message;
                    } finally { working = false; update(); }
                };
                packages.SelectedIndexChanged += delegate { buttonsState(); };
                refresh.Click += async delegate { await load(); };
                install.Click += async delegate {
                    var target = selected();
                    if (working || target == null) return;
                    working = true;
                    status.Text = "Downloading " + target.Name + " from GitHub…";
                    buttonsState();
                    try {
                        store.EnsureModsFolder(settings);
                        var required = catalogue.InstallOrder(target).Where(item =>
                            !Store.MatchesRelease(InstalledPackage(item), item)).ToArray();
                        var files = await Task.Run(() => required.Select(store.FetchGitHubPackage).ToArray());
                        await ImportFiles(files, "All mods");
                        status.Text = Store.MatchesRelease(InstalledPackage(target), target) ?
                            target.Name + " is installed." : footer.Text;
                    } catch (Exception error) {
                        status.Text = error.Message;
                    } finally { working = false; update(); }
                };
                remove.Click += async delegate {
                    var installed = InstalledPackage(selected());
                    if (working || installed == null) return;
                    working = true; buttonsState();
                    try { await UninstallPackage(installed, dialog); status.Text = footer.Text; }
                    finally { working = false; update(); }
                };
                dialog.FormClosing += delegate(object sender, FormClosingEventArgs e) { e.Cancel = working; };
                dialog.Shown += async delegate { await load(); };
                buttonsState();
                dialog.ShowDialog(this);
            }
        }

        async Task UninstallPackage(Mod mod, IWin32Window owner) {
            if (busy || mod == null) return;
            using (var confirm = new Form { Text = "Uninstall " + mod.Name, StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(475, 161), Padding = new Padding(18), BackColor = Sidebar,
                ForeColor = Ink, FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false }) {
                var layout = Stack(SizeType.Percent, SizeType.AutoSize);
                var message = TextLabel("Move " + mod.Name + " to the Uninstalled Mods folder? Your saves keep their mod records. Reinstall the package to reopen a save that uses it.", 10, Ink);
                message.MaximumSize = new Size(435, 0);
                var buttons = Inline();
                var cancel = Action("Cancel");
                var remove = Action("Uninstall", true);
                cancel.DialogResult = DialogResult.Cancel;
                remove.DialogResult = DialogResult.OK;
                buttons.Controls.AddRange(new Control[] { remove, cancel });
                layout.Controls.Add(message, 0, 0);
                layout.Controls.Add(buttons, 0, 1);
                confirm.Controls.Add(layout);
                confirm.CancelButton = cancel;
                confirm.ActiveControl = cancel;
                if (confirm.ShowDialog(owner) != DialogResult.OK) return;
            }

            busy = true; ShowDetail();
            footer.Text = "Archiving " + mod.Name + "…";
            try {
                await Task.Run(() => store.ArchiveMod(settings, mod));
                sessionSelections.Remove(Store.Key(mod));
                footer.Text = mod.Name + " was moved to Uninstalled Mods.";
            } catch (Exception error) { footer.Text = error.Message; }
            finally { busy = false; RefreshRows(); }
        }
    }
}
