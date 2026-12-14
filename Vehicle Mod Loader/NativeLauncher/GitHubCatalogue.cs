using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Cache;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace GroundworkLauncher {
    internal sealed class GitHubPackage {
        public string Id { get; set; }
        public string Name { get; set; }
        public string Category { get; set; }
        public string File { get; set; }
        public string Tag { get; set; }
        public string Sha256 { get; set; }
        public string Content { get; set; }
        public string[] Requires { get; set; }
        public string Version { get; set; }
        public string Notes { get; set; }
        public GitHubPackageHistory[] History { get; set; }
        internal string Key { get { return Category + ":" + Id; } }
        internal string DisplayVersion {
            get {
                if (!string.IsNullOrWhiteSpace(Version)) return Version;
                const string prefix = "launcher-preview-";
                return Tag != null && Tag.StartsWith(prefix) ? L.T("Preview ") + Tag.Substring(prefix.Length) : Tag ?? "";
            }
        }
    }

    internal sealed class GitHubPackageHistory {
        public string Date { get; set; }
        public string Commit { get; set; }
        public string Subject { get; set; }
        public string Version { get; set; }
    }

    internal sealed class GitHubCatalogue {
        const string CatalogueUrl = "https://raw.githubusercontent.com/DA-AshleyJ/groundwork-mod-launcher/main/downloads/mod-catalogue.json";
        const string ReleaseUrl = "https://github.com/DA-AshleyJ/groundwork-mod-launcher/releases/download/";
        const string LatestReleaseApi = "https://api.github.com/repos/DA-AshleyJ/groundwork-mod-launcher/releases/latest";
        internal const int LauncherPreview = 47;

        public int Version { get; set; }
        public GitHubPackage[] Packages { get; set; }

        sealed class GitHubClient : WebClient {
            readonly int timeout;
            public GitHubClient(bool refresh = false) {
                ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
                Headers[HttpRequestHeader.UserAgent] = "Groundwork Mod Launcher";
                Encoding = Encoding.UTF8;
                timeout = refresh ? 8000 : 90000;
                if (refresh) CachePolicy = new RequestCachePolicy(RequestCacheLevel.NoCacheNoStore);
            }
            protected override WebRequest GetWebRequest(Uri address) {
                var request = base.GetWebRequest(address);
                request.Timeout = timeout;
                var http = request as HttpWebRequest;
                if (http != null) http.ReadWriteTimeout = timeout;
                return request;
            }
        }

        internal static GitHubCatalogue Read() {
            using (var client = new GitHubClient(true)) {
                var live = Parse(client.DownloadString(CatalogueUrl + "?refresh=" + Guid.NewGuid().ToString("N")));
                var assembly = typeof(GitHubCatalogue).Assembly;
                using (var stream = assembly.GetManifestResourceStream("FleetCatalogue")) {
                    if (stream == null) return live;
                    using (var reader = new StreamReader(stream)) {
                        var local = Parse(reader.ReadToEnd()).Packages.ToDictionary(entry => entry.Id);
                        for (int i = 0; i < live.Packages.Length; i++) {
                            var entry = live.Packages[i];
                            GitHubPackage candidate;
                            if (entry.Tag == "launcher-preview-45" && local.TryGetValue(entry.Id, out candidate)
                                && candidate.Tag == "local-fleet-1412"
                                && assembly.GetManifestResourceInfo(FleetSetup.ResourcePrefix + candidate.File) != null)
                                live.Packages[i] = candidate;
                        }
                    }
                }
                return live;
            }
        }

        internal static GitHubLauncherUpdate ReadLauncherUpdate() {
            using (var client = new GitHubClient(true)) {
                client.Headers[HttpRequestHeader.Accept] = "application/vnd.github+json";
                return ParseLauncherUpdate(client.DownloadString(LatestReleaseApi));
            }
        }

        internal static GitHubLauncherUpdate ParseLauncherUpdate(string json) {
            var release = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(json);
            object value;
            string tag = release != null && release.TryGetValue("tag_name", out value) ? value as string : null;
            const string prefix = "launcher-preview-";
            int preview;
            if (!Matches(tag, @"\Alauncher-preview-[0-9]{1,6}\z") ||
                !Int32.TryParse(tag.Substring(prefix.Length), out preview))
                throw new InvalidDataException(L.T("GitHub returned an unsupported launcher version."));
            if (preview <= LauncherPreview) return null;
            var assets = release["assets"] as System.Collections.IEnumerable;
            if (assets == null) throw new InvalidDataException(L.T("GitHub returned no launcher downloads."));
            var update = new GitHubLauncherUpdate { Tag = tag };
            foreach (var entry in assets.OfType<Dictionary<string,object>>()) {
                string name = Store.Field(entry, "name", "");
                string digest = Store.Field(entry, "digest", "");
                if (!Matches(digest, @"\Asha256:[0-9a-f]{64}\z")) continue;
                if (name == GitHubLauncherUpdate.Portable) update.PortableHash = digest.Substring(7);
                if (name == GitHubLauncherUpdate.Fleet) update.FleetHash = digest.Substring(7);
            }
            if (update.PortableHash == null || update.FleetHash == null)
                throw new InvalidDataException(L.T("GitHub returned incomplete launcher checksums."));
            return update;
        }

        internal static string DownloadLauncher(GitHubLauncherUpdate update, string home, bool fleet) {
            string file = fleet ? GitHubLauncherUpdate.Fleet : GitHubLauncherUpdate.Portable;
            string checksum = fleet ? update.FleetHash : update.PortableHash;
            return DownloadVerified(update.Tag, file, checksum, L.T("the launcher"), Path.Combine(home, "Launcher Updates"));
        }

        internal static GitHubCatalogue Parse(string json) {
            var catalogue = new JavaScriptSerializer { MaxJsonLength = 65536 }
                .Deserialize<GitHubCatalogue>(json);
            if (catalogue == null || catalogue.Version != 1 || catalogue.Packages == null ||
                    catalogue.Packages.Length == 0 || catalogue.Packages.Length > 100)
                throw new InvalidDataException(L.T("GitHub returned an unsupported mod catalogue."));
            var ids = new HashSet<string>(StringComparer.Ordinal);
            foreach (var package in catalogue.Packages) {
                if (package == null || !Matches(package.Id, @"\A[a-z0-9][a-z0-9-]{0,63}\z") ||
                        !ids.Add(package.Id) || String.IsNullOrWhiteSpace(package.Name) || package.Name.Length > 96 ||
                        !Store.Categories.Contains(package.Category) ||
                        !Matches(package.File, @"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(gwsvehicle|gwsmod|groundwork-simulator-map)\z") ||
                        !Matches(package.Tag, @"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,64}\z") ||
                        !Matches(package.Sha256, @"\A[0-9a-f]{64}\z") || !Matches(package.Content, @"\A[0-9a-f]{64}\z") ||
                        package.Requires == null)
                    throw new InvalidDataException(L.T("GitHub returned an invalid mod entry."));
            }
            foreach (var package in catalogue.Packages) catalogue.InstallOrder(package);
            return catalogue;
        }

        static bool Matches(string value, string pattern) {
            return value != null && Regex.IsMatch(value, pattern, RegexOptions.CultureInvariant);
        }

        internal List<GitHubPackage> InstallOrder(GitHubPackage selected) {
            var available = Packages.ToDictionary(p => p.Id, StringComparer.Ordinal);
            var complete = new HashSet<string>(StringComparer.Ordinal);
            var visiting = new HashSet<string>(StringComparer.Ordinal);
            var ordered = new List<GitHubPackage>();
            AddDependency(selected.Id, available, complete, visiting, ordered);
            return ordered;
        }

        static void AddDependency(string id, Dictionary<string, GitHubPackage> available, HashSet<string> complete,
            HashSet<string> visiting, List<GitHubPackage> ordered) {
            if (complete.Contains(id)) return;
            GitHubPackage package;
            if (id == null || !available.TryGetValue(id, out package) || !visiting.Add(id))
                throw new InvalidDataException(L.T("The GitHub catalogue has an invalid dependency."));
            foreach (string dependency in package.Requires)
                AddDependency(dependency, available, complete, visiting, ordered);
            if (package.Id == "man-hooklift")
                AddDependency("groundwork-pto", available, complete, visiting, ordered);
            visiting.Remove(id);
            complete.Add(id);
            ordered.Add(package);
        }

        internal static string Download(GitHubPackage package, string cache) {
            if (package.Tag == "local-fleet-1412") {
                var folder = Path.Combine(cache, package.Sha256);
                Directory.CreateDirectory(folder);
                var path = Path.Combine(folder, package.File);
                using (var source = typeof(GitHubCatalogue).Assembly.GetManifestResourceStream(FleetSetup.ResourcePrefix + package.File)) {
                    if (source == null) throw new InvalidDataException("Missing local package.");
                    if (!File.Exists(path)) using (var output = File.Open(path, FileMode.CreateNew)) source.CopyTo(output);
                }
                if (Store.Hash(path) != package.Sha256) throw new InvalidDataException("Incorrect local package checksum.");
                return path;
            }
            return DownloadVerified(package.Tag, package.File, package.Sha256, package.Name, cache);
        }

        static string DownloadVerified(string tag, string file, string checksum, string name, string cache) {
            string folder = Path.Combine(cache, checksum);
            Directory.CreateDirectory(folder);
            string target = Path.Combine(folder, file);
            if (File.Exists(target) && Store.Hash(target) == checksum) return target;
            string pending = target + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try {
                using (var client = new GitHubClient())
                    client.DownloadFile(ReleaseUrl + Uri.EscapeDataString(tag) + "/" +
                        Uri.EscapeDataString(file), pending);
                if (Store.Hash(pending) != checksum)
                    throw new InvalidDataException(L.T("The download checksum did not match for ") + name + ".");
                if (File.Exists(target)) File.Replace(pending, target, null);
                else File.Move(pending, target);
                return target;
            } finally {
                if (File.Exists(pending)) File.Delete(pending);
            }
        }
    }

    internal sealed class GitHubLauncherUpdate {
        internal const string Portable = "Groundwork-Mod-Launcher-GitHub-Windows-x64.exe";
        internal const string Fleet = "Groundwork-Mod-Launcher-Fleet-Setup.exe";
        internal string Tag, PortableHash, FleetHash;
    }

    internal sealed partial class Store {
        internal static bool MatchesRelease(Mod installed, GitHubPackage package) {
            return installed != null && File.Exists(installed.File) && ContentHash(installed) == package.Content;
        }

        // During a staged rollout the public catalogue can still describe an
        // older preview. Only protect an exact match to this fleet installer.
        // Download verification continues to use MatchesRelease exclusively.
        internal static bool NewerFleetCopy(Mod installed, GitHubPackage package) {
            if (installed == null || Key(installed) != package.Key || !File.Exists(installed.File))
                return false;
            var match = Regex.Match(package.Tag ?? "", @"\Alauncher-preview-([0-9]{1,6})\z");
            if (!match.Success || Int32.Parse(match.Groups[1].Value) >= GitHubCatalogue.LauncherPreview)
                return false;
            using (var source = typeof(FleetSetup).Assembly.GetManifestResourceStream(
                    FleetSetup.ResourcePrefix + package.File)) {
                return source != null && FleetSetup.SamePackageBytes(source, installed.File);
            }
        }

        internal static bool NeedsDownload(Mod installed, GitHubPackage package) {
            return !MatchesRelease(installed, package) && !NewerFleetCopy(installed, package);
        }

        internal string FetchGitHubPackage(GitHubPackage package) {
            string file = GitHubCatalogue.Download(package, Path.Combine(Home, "GitHub Downloads"));
            var inspected = Inspect(file, package.Category);
            if (Key(inspected) != package.Key || !MatchesRelease(inspected, package) ||
                    !(inspected.Requires ?? new string[0]).OrderBy(id => id, StringComparer.Ordinal)
                        .SequenceEqual(package.Requires.OrderBy(id => id, StringComparer.Ordinal)))
                throw new InvalidDataException(L.T("The download does not match the catalogue entry for ") + package.Name + ".");
            return file;
        }

        internal string ArchiveMod(Settings settings, Mod mod) {
            string modsFolder = Path.GetFullPath(EnsureModsFolder(settings));
            string installedPath = Path.GetFullPath(mod.File);
            if (!SameFile(Path.GetDirectoryName(installedPath), modsFolder) || !File.Exists(installedPath))
                throw new IOException(L.T("Refresh the Mods folder before uninstalling this package."));
            CheckPackageFile(installedPath);
            string key = Key(mod);
            var dependent = settings.Mods.FirstOrDefault(other => other.Enabled && Key(other) != key &&
                ((other.Requires ?? new string[0]).Contains(mod.Id) ||
                 (mod.Id == "groundwork-pto" && other.RuntimeRole == "man-hooklift")));
            if (dependent != null)
                throw new InvalidOperationException(dependent.Name + L.T(" requires this package. Disable or uninstall it first."));

            var copies = new List<string> { installedPath };
            foreach (string path in Directory.GetFiles(modsFolder)) {
                if (SameFile(path, installedPath) ||
                        !SameFile(Path.GetExtension(path), Path.GetExtension(installedPath)) ||
                        (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0) continue;
                Mod candidate;
                try { candidate = Inspect(path, mod.Category); }
                catch (InvalidDataException) { continue; }
                catch (InvalidOperationException) { continue; }
                if (Key(candidate) == key) copies.Add(path);
            }
            string backup = Path.Combine(Home, "Uninstalled Mods", DateTime.Now.ToString("yyyyMMdd-HHmmss") +
                "-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(backup);
            var oldMods = settings.Mods;
            var oldPending = settings.PendingImports;
            var moved = new Stack<string>();
            try {
                foreach (string path in copies) {
                    File.Move(path, Path.Combine(backup, Path.GetFileName(path)));
                    moved.Push(path);
                }
                settings.Mods = oldMods.Where(item => Key(item) != key).ToList();
                settings.PendingImports = (oldPending ?? new List<Mod>()).Where(item => item.Id != mod.Id).ToList();
                Save(settings);
            } catch {
                settings.Mods = oldMods;
                settings.PendingImports = oldPending;
                foreach (string path in moved) File.Move(Path.Combine(backup, Path.GetFileName(path)), path);
                throw;
            }
            return backup;
        }
    }
}
