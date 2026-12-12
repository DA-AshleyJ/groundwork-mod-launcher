using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using Microsoft.Win32.SafeHandles;

namespace GroundworkLauncher {
    internal sealed partial class Store {
        static readonly Regex ShaderProfile = new Regex(@"\Agws-map-[0-9a-f]{12}\z");
        static readonly Regex ShaderVersion = new Regex(@"\Av1-[0-9a-f]{64}\z");
        static readonly Regex ShaderFile = new Regex(@"\A[0-9a-f]{64}\.(?:pso|dxil)\z");
        static readonly Regex ShaderSession = new Regex(@"\A(gws-map-[0-9a-f]{12})(?:-|\z)", RegexOptions.IgnoreCase);

        // The two launchers have independent runtime libraries and a common
        // roaming profile root. Only follow their shallow session layout.
        static void ShaderReferences(DirectoryInfo folder, int levels, HashSet<string> keep) {
            if (!folder.Exists) return;
            if (!PlainDirectory(folder)) throw new IOException("Unsafe runtime library.");
            var name = ShaderSession.Match(folder.Name);
            if (name.Success) keep.Add(name.Groups[1].Value);
            foreach (string key in new[] { "shared.json", "save-profile.txt" }) {
                var file = new FileInfo(Path.Combine(folder.FullName, key));
                if (!file.Exists) continue;
                if (IsLink(file) || file.Length > 1024 * 1024) throw new IOException("Unsafe runtime receipt.");
                string profile = File.ReadAllText(file.FullName).Trim();
                if (key == "shared.json") {
                    var record = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(profile);
                    object value;
                    if (record == null || !record.TryGetValue("save_profile", out value) || !(value is string))
                        throw new IOException("Missing runtime profile.");
                    profile = (string)value;
                }
                keep.Add(profile);
            }
            if (levels > 0)
                foreach (var sub in folder.GetDirectories()) ShaderReferences(sub, levels - 1, keep);
        }

        HashSet<string> CurrentShaderProfiles() {
            var keep = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var homes = new List<DirectoryInfo> { new DirectoryInfo(Home) };
            var primary = homes[0];
            if (primary.Parent != null)
                foreach (string name in new[] { "GroundworkLauncher", "GroundworkCraneLauncher" })
                    if (String.Equals(primary.Name, name, StringComparison.OrdinalIgnoreCase))
                        homes.Add(new DirectoryInfo(Path.Combine(primary.Parent.FullName,
                            name == "GroundworkLauncher" ? "GroundworkCraneLauncher" : "GroundworkLauncher")));
            foreach (var home in homes) {
                ShaderReferences(new DirectoryInfo(Path.Combine(home.FullName, "Vehicle Runtimes")), 1, keep);
                ShaderReferences(new DirectoryInfo(Path.Combine(home.FullName, "Map Sessions")), 2, keep);
                ShaderReferences(new DirectoryInfo(Path.Combine(home.FullName, "Placement Sessions")), 2, keep);
            }
            return keep;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct ShaderInfo {
            public uint Attributes, CreatedLow, CreatedHigh, AccessLow, AccessHigh, WrittenLow, WrittenHigh;
            public uint Volume, SizeHigh, SizeLow, Links, IdHigh, IdLow;
        }
        [DllImport("kernel32.dll", EntryPoint="CreateFileW", ExactSpelling=true, CharSet=CharSet.Unicode, SetLastError=true)]
        static extern SafeFileHandle ShaderOpen(string path, uint access, uint share, IntPtr security,
                                               uint mode, uint flags, IntPtr template);
        [DllImport("kernel32.dll", EntryPoint="GetFileInformationByHandle", SetLastError=true)]
        static extern bool ShaderIdentity(SafeFileHandle handle, out ShaderInfo info);
        [DllImport("kernel32.dll", EntryPoint="SetFileInformationByHandle", SetLastError=true)]
        static extern bool ShaderDisposition(SafeFileHandle handle, int kind, ref byte value, uint size);

        static bool ShaderDirectory(DirectoryInfo directory) {
            return PlainDirectory(directory) && directory.GetFileSystemInfos(".keep").Length == 0;
        }

        // Each group consists exclusively of generated shader files. Never
        // walk the save tree or delete directories. A lock or unexpected
        // item disqualifies the entire profile, including other versions.
        SpaceItem InspectShader(string profile, List<SafeFileHandle> locked) {
            if (!ShaderProfile.IsMatch(profile)) return null;
            var folder = new DirectoryInfo(saves);
            foreach (string part in new[] { profile, profile, "data", "cache", "dx12" }) {
                folder = new DirectoryInfo(Path.Combine(folder.FullName, part));
                if (!folder.Exists || !ShaderDirectory(folder)) return null;
            }
            long bytes = 0;
            DateTime newest = DateTime.MinValue;
            var stamp = new StringBuilder(profile);
            foreach (var entry in folder.GetFileSystemInfos().OrderBy(x => x.Name, StringComparer.Ordinal)) {
                var version = entry as DirectoryInfo;
                if (version == null || !ShaderVersion.IsMatch(version.Name) || !ShaderDirectory(version)) return null;
                stamp.Append('|').Append(version.Name);
                foreach (var file in version.GetFileSystemInfos().OrderBy(x => x.Name, StringComparer.Ordinal)) {
                    if (!(file is FileInfo) || !ShaderFile.IsMatch(file.Name) || IsLink(file)) return null;
                    // READ_ATTRIBUTES alone bypasses sharing checks. Ask Windows
                    // for delete permission too, without reading any shader data.
                    // Scans only query metadata and close the handle. There is no
                    // delete-on-close flag. Only RemoveOldShader sets disposition.
                    const uint attributesAndDelete = 0x80 | 0x10000;
                    var handle = ShaderOpen(file.FullName, attributesAndDelete, 0, IntPtr.Zero,
                                            3, 0x00200000, IntPtr.Zero);
                    try {
                        ShaderInfo info;
                        const FileAttributes unsafeFlags = FileAttributes.ReparsePoint | FileAttributes.Directory |
                            FileAttributes.ReadOnly | FileAttributes.Offline | FileAttributes.System | FileAttributes.Hidden;
                        if (handle.IsInvalid || !ShaderIdentity(handle, out info) || info.Links != 1 ||
                            ((FileAttributes)info.Attributes & unsafeFlags) != 0) return null;
                        long length = ((long)info.SizeHigh << 32) | info.SizeLow;
                        if (length <= 0) return null;
                        long time = ((long)info.WrittenHigh << 32) | info.WrittenLow;
                        DateTime date = DateTime.FromFileTimeUtc(time);
                        if (date > newest) newest = date;
                        bytes = checked(bytes + length);
                        stamp.Append('|').Append(file.Name).Append(':').Append(info.Volume)
                            .Append(':').Append(info.IdHigh).Append(':').Append(info.IdLow)
                            .Append(':').Append(length).Append(':').Append(time);
                        if (locked != null) { locked.Add(handle); handle = null; }
                    } finally { if (handle != null) handle.Dispose(); }
                }
            }
            if (bytes == 0) return null;
            using (var hash = SHA256.Create()) {
                string fingerprint = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(stamp.ToString())));
                return new SpaceItem("shader", folder.FullName, bytes, newest, profile, fingerprint);
            }
        }

        void ScanOldShaders(List<SpaceItem> items) {
            try {
                var root = new DirectoryInfo(saves);
                if (!root.Exists || !PlainDirectory(root)) return;
                var keep = CurrentShaderProfiles();
                var groups = new List<SpaceItem>();
                DateTime newest = DateTime.MinValue;
                // Bound concurrent filesystem requests. A scan never holds
                // more than one shader file handle per worker.
                var options = new ParallelOptions { MaxDegreeOfParallelism = 4 };
                Parallel.ForEach(root.GetDirectories("gws-map-*"), options, profile => {
                    try {
                        if (IsLink(profile)) return;
                        var item = InspectShader(profile.Name, null);
                        if (item == null) return;
                        lock (groups) {
                            if (item.DateUtc > newest) newest = item.DateUtc;
                            if (!keep.Contains(profile.Name)) groups.Add(item);
                        }
                    } catch (IOException) { }
                      catch (UnauthorizedAccessException) { }
                });
                // Retain all ties. A current session may also be the newest.
                items.AddRange(groups.Where(x => x.DateUtc < newest)
                                     .OrderBy(x => x.Path, StringComparer.Ordinal));
            } catch (IOException) { }
              catch (UnauthorizedAccessException) { }
              catch (InvalidOperationException) { }
              catch (ArgumentException) { }
        }

        // The caller refreshes protected profiles once before the batch.
        // Revalidate only this group and lock every file before marking any
        // for deletion. Deleting by handle avoids reopening a replaced path.
        void RemoveOldShader(SpaceItem item) {
            var held = new List<SafeFileHandle>();
            try {
                var current = item.Kind == "shader" && item.Detail != null ? InspectShader(item.Detail, held) : null;
                if (current == null || current.Path != item.Path || current.Fingerprint != item.Fingerprint ||
                    current.Bytes != item.Bytes || current.DateUtc != item.DateUtc)
                    throw new IOException("The shader cache changed or is in use.");
                byte delete = 1;
                foreach (var handle in held)
                    if (!ShaderDisposition(handle, 4, ref delete, 1))
                        throw new IOException("Could not remove a cached shader.", Marshal.GetLastWin32Error());
            } finally { foreach (var handle in held) handle.Dispose(); }
        }
    }
}
