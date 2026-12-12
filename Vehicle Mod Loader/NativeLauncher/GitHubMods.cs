using System;
using System.Drawing;
using System.Diagnostics;
using System.Linq;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        Button checkUpdates;
        Button pendingMods, pendingLauncher;
        GitHubCatalogue checkedCatalogue;
        GitHubLauncherUpdate launcherUpdate;

        async Task CheckForGitHubUpdates(bool manual) {
            if (!checkUpdates.Enabled) return;
            checkUpdates.Enabled = false;
            if (manual) footer.Text = "Checking GitHub for updatesÃ¢â‚¬Â¦";
            var release = Installation.CranePreview
                ? Task.FromResult<GitHubLauncherUpdate>(null)
                : Task.Run(() => GitHubCatalogue.ReadLauncherUpdate());
            var catalogue = Task.Run(() => GitHubCatalogue.Read());
            bool launcherChecked = false, modsChecked = false;
            int updates = 0;
            try {
                launcherUpdate = await release;
                launcherChecked = true;
            } catch (Exception) { }
            try {
                var latest = await catalogue;
                if (IsDisposed) return;
                updates = ShowGitHubUpdateCount(latest);
                modsChecked = true;
            } catch (Exception) { }
            if (IsDisposed) return;
            checkUpdates.Text = "Check for updates";
            pendingLauncher.Visible = launcherUpdate != null;
            pendingLauncher.Text = launcherUpdate == null ? "Update launcher" :
                "Update launcher to " + launcherUpdate.Tag.Replace("launcher-preview-", "Preview ");
            checkUpdates.Enabled = true;
            if (manual) {
                if (!launcherChecked || !modsChecked) footer.Text = "Could not complete the GitHub update check. Try again.";
                else if (launcherUpdate != null) footer.Text = "Launcher Preview " + GitHubCatalogue.LauncherPreview +
                    ": update to " + launcherUpdate.Tag.Replace("launcher-preview-", "Preview ") + " is ready.";
                else footer.Text = updates == 0 ? (Installation.CranePreview
                    ? "Your installed GitHub mods are current." : "Launcher Preview " + GitHubCatalogue.LauncherPreview + " and installed mods are current.")
                    : updates + (updates == 1 ? " mod update available in GitHub mods." : " mod updates available in GitHub mods.");
            }
        }

        int ShowGitHubUpdateCount(GitHubCatalogue catalogue) {
            checkedCatalogue = catalogue;
            int count = PendingPackages(catalogue).Length;
            githubMods.Text = count == 0 ? "GitHub mods" : "GitHub mods (" + count + " updates)";
            pendingMods.Text = count + (count == 1 ? " mod update" : " mod updates");
            pendingMods.Visible = count > 0;
            return count;
        }

        GitHubPackage[] PendingPackages(GitHubCatalogue catalogue) {
            return catalogue.Packages.Where(package => {
                var installed = InstalledPackage(package);
                return installed != null && catalogue.InstallOrder(package)
                    .Any(entry => Store.NeedsDownload(InstalledPackage(entry), entry));
            }).ToArray();
        }

        async Task OpenLauncherUpdate() {
            if (busy || launcherUpdate == null) return;
            var update = launcherUpdate;
            busy = true; ShowDetail();
            footer.Text = "Downloading and verifying the launcher updateÃ¢â‚¬Â¦";
            try {
                string staged = await Task.Run(() => GitHubCatalogue.DownloadLauncher(update, store.Home,
                    String.Equals(Application.ExecutablePath, Installation.LauncherPath, StringComparison.OrdinalIgnoreCase)));
                int pid = Process.GetCurrentProcess().Id;
                using (var ready = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset,
                        "Local\\GroundworkUpdate-" + pid)) {
                    string args = "--apply-launcher-update " + pid + " \"" + Application.ExecutablePath + "\"";
                    using (var updater = Process.Start(new ProcessStartInfo(staged, args) { UseShellExecute = false })) {
                        if (!await Task.Run(() => ready.WaitOne(8000)))
                            throw new InvalidOperationException("The launcher updater did not start.");
                    }
                }
                Close();
            } catch (Exception error) { FaultLog.Record("GitHubMods.cs", error); footer.Text = error.Message; }
            finally { busy = false; if (!IsDisposed) ShowDetail(); }
        }

        Mod InstalledPackage(GitHubPackage package) {
            return package == null ? null : settings.Mods.FirstOrDefault(mod => Store.Key(mod) == package.Key);
        }

        void BrowseGitHubMods() {
            if (busy) return;
            using (var dialog = new Form { Text = "GitHub mods", StartPosition = FormStartPosition.CenterParent,
                ClientSize = new Size(760, 580), MinimumSize = new Size(650, 440),
                Padding = new Padding(18), BackColor = Sidebar, ForeColor = Ink, MinimizeBox = false }) {
                var layout = Stack(SizeType.Percent, SizeType.AutoSize, SizeType.AutoSize, SizeType.AutoSize);
                var packages = new ListView { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true,
                    MultiSelect = false, HideSelection = false, BackColor = PanelColor, ForeColor = Ink,
                    Font = new Font("Segoe UI", 10f), AccessibleName = "GitHub mod catalogue" };
                packages.Columns.Add("Mod", 250);
                packages.Columns.Add("Version", 104);
                packages.Columns.Add("Category", 120);
                packages.Columns.Add("Status", 136);
                var details = new TextBox { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true,
                    ScrollBars = ScrollBars.Vertical, Font = new Font("Segoe UI", 9.5f),
                    BackColor = PanelColor, ForeColor = Ink, Height = 150,
                    AccessibleName = "Selected mod release notes and commit history" };
                var status = TextLabel("", 9, Fade);
                status.Margin = new Padding(0, 9, 0, 9);
                var buttons = Inline();
                var install = Action("Install", true);
                var updateAll = Action("Update all", true);
                var remove = Action("Uninstall");
                var refresh = Action("Refresh");
                var close = Action("Close");
                buttons.Controls.AddRange(new Control[] { updateAll, install, remove, refresh, close });
                layout.Controls.Add(FramedList(packages), 0, 0);
                layout.Controls.Add(details, 0, 1);
                layout.Controls.Add(status, 0, 2);
                layout.Controls.Add(buttons, 0, 3);
                dialog.Controls.Add(layout);
                close.Click += delegate { dialog.Close(); };
                dialog.CancelButton = close;

                GitHubCatalogue catalogue = null;
                bool working = false;
                Func<GitHubPackage> selected = () => packages.SelectedItems.Count == 0 ? null :
                    (GitHubPackage)packages.SelectedItems[0].Tag;
                Action showDetails = () => {
                    var package = selected();
                    if (package == null) { details.Text = ""; return; }
                    var text = new System.Text.StringBuilder();
                    text.AppendLine(package.Name + " - " + package.DisplayVersion);
                    if (!string.IsNullOrWhiteSpace(package.Notes)) {
                        text.AppendLine();
                        text.AppendLine(package.Notes);
                    }
                    if (package.History != null && package.History.Length > 0) {
                        text.AppendLine();
                        text.AppendLine("Commit history:");
                        foreach (var entry in package.History)
                            text.AppendLine((string.IsNullOrWhiteSpace(entry.Version) ? "       " : "v" + entry.Version + "  ") +
                                (entry.Date ?? "") + "  " + (entry.Commit ?? "") + "  " + (entry.Subject ?? ""));
                    }
                    details.Text = text.ToString();
                    details.SelectionStart = 0;
                    details.ScrollToCaret();
                };
                Action buttonsState = () => {
                    var package = selected();
                    showDetails();
                    var installed = InstalledPackage(package);
                    install.Text = installed == null ? "Install" : "Update";
                    install.Enabled = !working && package != null && catalogue.InstallOrder(package)
                        .Any(entry => Store.NeedsDownload(InstalledPackage(entry), entry));
                    remove.Enabled = !working && installed != null;
                    int count = catalogue == null ? 0 : PendingPackages(catalogue).Length;
                    updateAll.Enabled = !working && count > 0;
                    updateAll.Text = count == 0 ? "Update all" : "Update all (" + count + ")";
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
                                Store.NeedsDownload(current, entry) ? "Update available" :
                                !Store.MatchesRelease(current, entry) ? "Newer fleet version" :
                                catalogue.InstallOrder(entry).Any(dependency => InstalledPackage(dependency) == null) ? "Needs a dependency" :
                                current.Enabled ? "Installed" : "Installed Ã‚Â· disabled";
                            var row = new ListViewItem(new[] { entry.Name, entry.DisplayVersion, entry.Category, state }) { Tag = entry };
                            packages.Items.Add(row);
                            if (previous != null && previous.Key == entry.Key) row.Selected = true;
                        }
                    }
                    if (packages.SelectedItems.Count == 0 && packages.Items.Count != 0) packages.Items[0].Selected = true;
                    packages.EndUpdate();
                    buttonsState();
                };
                Func<Task> load = async () => {
                    working = true; status.Text = "Checking GitHubÃ¢â‚¬Â¦"; buttonsState();
                    try {
                        catalogue = await Task.Run(() => GitHubCatalogue.Read());
                        int count = ShowGitHubUpdateCount(catalogue);
                        status.Text = count == 0 ? "Installed mods are current." : updateAll.Text + " to update your installed mods.";
                    } catch (Exception error) { FaultLog.Record("GitHubMods.cs", error);
                        status.Text = "Could not reach the GitHub catalogue. " + error.Message;
                    } finally { working = false; update(); }
                };
                packages.SelectedIndexChanged += delegate { buttonsState(); };
                refresh.Click += async delegate { await load(); };
                updateAll.Click += async delegate {
                    if (working || catalogue == null) return;
                    var targets = PendingPackages(catalogue);
                    if (targets.Length == 0) return;
                    working = true; buttonsState();
                    status.Text = "Downloading and verifying mod updatesÃ¢â‚¬Â¦";
                    try {
                        store.EnsureModsFolder(settings);
                        var required = targets.SelectMany(catalogue.InstallOrder).GroupBy(item => item.Key)
                            .Select(group => group.First()).Where(item =>
                                Store.NeedsDownload(InstalledPackage(item), item)).ToArray();
                        var files = await Task.Run(() => required.Select(store.FetchGitHubPackage).ToArray());
                        await ImportFiles(files, "All mods");
                        int remaining = PendingPackages(catalogue).Length;
                        status.Text = remaining == 0 ? "Installed mods are current." :
                            remaining + " mod updates still pending. " + footer.Text;
                    } catch (Exception error) { FaultLog.Record("GitHubMods.cs", error); status.Text = error.Message; }
                    finally { working = false; ShowGitHubUpdateCount(catalogue); update(); }
                };
                install.Click += async delegate {
                    var target = selected();
                    if (working || target == null) return;
                    working = true;
                    status.Text = "Downloading " + target.Name + " from GitHubÃ¢â‚¬Â¦";
                    buttonsState();
                    try {
                        store.EnsureModsFolder(settings);
                        var required = catalogue.InstallOrder(target).Where(item =>
                            Store.NeedsDownload(InstalledPackage(item), item)).ToArray();
                        var files = await Task.Run(() => required.Select(store.FetchGitHubPackage).ToArray());
                        await ImportFiles(files, "All mods");
                        status.Text = Store.MatchesRelease(InstalledPackage(target), target) ?
                            target.Name + " is installed." : footer.Text;
                    } catch (Exception error) { FaultLog.Record("GitHubMods.cs", error);
                        status.Text = error.Message;
                    } finally { working = false; ShowGitHubUpdateCount(catalogue); update(); }
                };
                remove.Click += async delegate {
                    var installed = InstalledPackage(selected());
                    if (working || installed == null) return;
                    working = true; buttonsState();
                    try { await UninstallPackage(installed, dialog); status.Text = footer.Text; }
                    finally { working = false; ShowGitHubUpdateCount(catalogue); update(); }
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
            footer.Text = "Archiving " + mod.Name + "Ã¢â‚¬Â¦";
            try {
                await Task.Run(() => store.ArchiveMod(settings, mod));
                sessionSelections.Remove(Store.Key(mod));
                footer.Text = mod.Name + " was moved to Uninstalled Mods.";
            } catch (Exception error) { FaultLog.Record("GitHubMods.cs", error); footer.Text = error.Message; }
            finally { busy = false; RefreshRows(); }
        }
    }
}
