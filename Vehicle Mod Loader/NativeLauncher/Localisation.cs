using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace GroundworkLauncher {
    // Only presentation strings pass through this catalogue. Never translate a
    // package ID, save profile, command-line argument or persisted game option.
    internal static class L {
        internal static readonly string[] Codes = {
            "en-GB", "zh-CN", "ru-RU", "es-ES", "pt-BR", "de-DE", "fr-FR", "ja-JP", "pl-PL", "ko-KR"
        };
        internal static readonly string[] Names = {
            "English", "简体中文", "Русский", "Español", "Português (Brasil)",
            "Deutsch", "Français", "日本語", "Polski", "한국어"
        };
        static readonly Dictionary<string, string[]> Catalogue = ReadCatalogue();
        static volatile int language;
        internal static int Index { get { return language; } }
        internal static CultureInfo Culture { get { return CultureInfo.GetCultureInfo(Codes[language]); } }

        static Dictionary<string, string[]> ReadCatalogue() {
            var result = new Dictionary<string, string[]>(StringComparer.Ordinal);
            using (var data = typeof(L).Assembly.GetManifestResourceStream("LauncherLanguages")) {
                if (data == null) return result;
                using (var reader = new StreamReader(data, Encoding.UTF8)) {
                    var rows = new JavaScriptSerializer().Deserialize<string[][]>(reader.ReadToEnd());
                    foreach (var row in rows)
                        if (row.Length == Codes.Length) result.Add(row[0], row);
                }
            }
            return result;
        }

        internal static string T(string source) {
            int index = language;
            string[] row;
            return index != 0 && source != null && Catalogue.TryGetValue(source, out row)
                && !String.IsNullOrEmpty(row[index]) ? row[index] : source;
        }

        // Separate from launcher.json so setup, the standalone uninstaller and
        // first-run users without a game folder can use the same preference.
        static string Preference(string home) { return Path.Combine(home, "language.txt"); }

        internal static void Load(string home) {
            language = 0;
            try {
                string code = File.ReadAllText(Preference(home)).Trim();
                language = Math.Max(0, Array.IndexOf(Codes, code));
            } catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        internal static void Save(string home, int index) {
            string code = Codes[index];
            Directory.CreateDirectory(home);
            string file = Preference(home);
            string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try {
                File.WriteAllText(temp, code, new UTF8Encoding(false));
                if (File.Exists(file)) File.Replace(temp, file, null);
                else File.Move(temp, file);
                language = index;
            } finally { if (File.Exists(temp)) File.Delete(temp); }
        }
    }
}
