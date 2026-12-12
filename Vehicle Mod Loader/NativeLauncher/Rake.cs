using System;
using System.IO;
using System.Text;

namespace GroundworkLauncher {
    internal sealed partial class Store {
        internal const string RakeExe = "Groundwork Rake.exe";
        const string RakeDll = "GroundworkRake.dll";
        internal string RakeSettings { get { return Path.Combine(Home, "rake_mod.ini"); } }

        // Keep the original fleet, map and dial binaries available for unmodified sessions.
        internal string PrepareRake(string source, string steamFolder) {
            var steam = Path.Combine(steamFolder, "game.exe");
            if (Hash(steam) != Steam01410)
                throw new InvalidOperationException("Rake requires Groundwork Simulator 0.1.4.10.");
            string folder = Path.GetDirectoryName(source);
            string input = Hash(source);
            if (String.Equals(Path.GetFullPath(source), Path.GetFullPath(steam), StringComparison.OrdinalIgnoreCase)) {
                var stock = Path.Combine(Home, "Rake", input);
                if (!Directory.Exists(stock)) {
                    string stage = stock + "." + Guid.NewGuid().ToString("N");
                    Directory.CreateDirectory(stage);
                    try {
                        StageMapFiles(folder, stage);
                        File.WriteAllText(Path.Combine(stage, "steam_appid.txt"), "5306540\r\n");
                        Directory.Move(stage, stock);
                    } finally { if (Directory.Exists(stage)) Directory.Delete(stage, true); }
                }
                folder = stock;
            }
            string helper = ExtractRuntimeFile("RakeBuilder", "RakeBuilder.exe");
            string target = Path.Combine(folder, RakeExe);
            string receipt = target + ".sha256";
            string identity = input + " " + Hash(helper) + " ";
            ExtractRuntimeFile("RakeLicence", "Rake-LICENSE.txt");
            ExtractRuntimeFile("LiefLicence", "LIEF-LICENSE.txt");
            ExtractRuntimeFile("RakePlugin", RakeDll, folder);
            if (File.Exists(target) && File.Exists(receipt) &&
                File.ReadAllText(receipt) == identity + Hash(target)) return target;
            string temporary = Path.Combine(folder, Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(temporary);
            try {
                string output = Path.Combine(temporary, RakeExe);
                RunBuilder(helper, source, output);
                string stamp = identity + Hash(output);
                if (File.Exists(target)) File.Replace(output, target, null);
                else File.Move(output, target);
                File.WriteAllText(receipt, stamp, Encoding.ASCII);
                return target;
            } finally { Directory.Delete(temporary, true); }
        }
    }
}
