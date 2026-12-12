using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace GroundworkLauncher {
    internal static class MapPlacements {
        public static readonly string[] Categories = { "Items", "Production Facilities", "Prefabs" };
        const string ProjectEntry = "project.json";
        static JavaScriptSerializer Serializer() {
            return new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024, RecursionLimit = 96 };
        }
        public static string Target(Dictionary<string, object> manifest, string category) {
            if (!Categories.Contains(category) || !manifest.ContainsKey("placements")) return "";
            string target = Store.Field(manifest, "target_map", "");
            if (!Regex.IsMatch(target, @"^[a-z0-9][a-z0-9_-]{0,63}$"))
                throw new InvalidDataException(L.T("Placements require a valid target_map slug."));
            var rows = List(manifest, "placements");
            if (rows.Length == 0 || rows.Length > 512)
                throw new InvalidDataException(L.T("A package needs between 1 and 512 placements."));
            foreach (var value in rows) {
                var row = Object(value);
                string reference = Store.Field(row, "asset_id", "");
                if (!Regex.IsMatch(reference, @"^[a-z0-9][a-z0-9_-]{0,79}$"))
                    throw new InvalidDataException(L.T("Each placement requires a valid asset_id."));
                Position(row);
                if (row.ContainsKey("heading")) Number(row["heading"]);
                if (row.ContainsKey("scale") && (category != "Prefabs" || Number(row["scale"]) <= 0 || Number(row["scale"]) > 8))
                    throw new InvalidDataException(L.T("Only prefabs support scale, which must be positive and no greater than 8."));
            }
            return target;
        }
        static Dictionary<string, object> Object(object value) {
            var obj = value as Dictionary<string, object>;
            if (obj == null) throw new InvalidDataException(L.T("Expected a JSON object."));
            return obj;
        }
        static object[] List(Dictionary<string, object> obj, string field) {
            object value;
            if (!obj.TryGetValue(field, out value) || !(value is IList))
                throw new InvalidDataException(L.T("Missing array ") + field + ".");
            return ((IList)value).Cast<object>().ToArray();
        }
        static double Number(object input) {
            if (!(input is double || input is decimal || input is float || input is int || input is long))
                throw new InvalidDataException(L.T("Placement coordinates and transforms must be numbers."));
            double result = Convert.ToDouble(input, CultureInfo.InvariantCulture);
            if (Double.IsNaN(result) || Double.IsInfinity(result))
                throw new InvalidDataException(L.T("Placement coordinates must be finite."));
            return result;
        }
        static double[] Position(Dictionary<string, object> row) {
            var position = List(row, "position");
            if (position.Length != 3) throw new InvalidDataException(L.T("Use [X, Y, Z] for each placement position."));
            return position.Select(Number).ToArray();
        }
        static Dictionary<string, object> Read(ZipArchive zip, string name, int limit) {
            var entry = zip.GetEntry(name);
            if (entry == null || entry.Length > limit) throw new InvalidDataException(L.T("Missing or oversized ") + name + ".");
            using (var reader = new StreamReader(entry.Open())) {
                return Serializer().Deserialize<Dictionary<string, object>>(reader.ReadToEnd());
            }
        }
        public static string Slug(string mapPath) {
            string name;
            return ReadIdentity(mapPath, out name);
        }
        public static string ReadIdentity(string mapPath, out string name) {
            using (var zip = ZipFile.OpenRead(mapPath)) {
                var manifest = Read(zip, "manifest.json", 65536);
                name = Store.Field(manifest, "name", "");
                return Store.Field(manifest, "slug", "");
            }
        }
        public static void Build(string stockMap, string map, List<Mod> overlays, string folder, bool preserveIdentity = false) {
            Dictionary<string, object> stock;
            using (var zip = ZipFile.OpenRead(stockMap)) stock = Read(zip, ProjectEntry, 64 * 1024 * 1024);
            var props = new HashSet<string>(List(stock, "entities").Select(e => Store.Field(Object(e), "assetId", "")));
            var templates = List(stock, "spawns").Select(Object)
                .Where(e => Store.Field(e, "kind", "") == "item")
                .GroupBy(e => Store.Field(e, "prototypeId", "")).ToDictionary(g => g.Key, g => g.First());
            using (var source = ZipFile.OpenRead(map)) {
                var manifest = Read(source, "manifest.json", 65536);
                var project = Read(source, ProjectEntry, 64 * 1024 * 1024);
                string baseSlug = Store.Field(manifest, "slug", "");
                var dimensions = Object(manifest["dimensions"]);
                double xmin = Number(dimensions["originX"]), zmin = Number(dimensions["originZ"]);
                double xmax = xmin + Number(dimensions["widthM"]), zmax = zmin + Number(dimensions["lengthM"]);
                var entities = List(project, "entities").ToList();
                var spawns = List(project, "spawns").ToList();
                var ids = new HashSet<string>(entities.Concat(spawns).Select(e => Store.Field(Object(e), "id", "")));
                var ordered = overlays.OrderBy(x => x.Category, StringComparer.Ordinal).ThenBy(x => x.Id, StringComparer.Ordinal).ToList();

                string signature = String.Join("|", new[] { "placement-v1", Store.Hash(map) }
                    .Concat(ordered.Select(x => x.Category + ":" + x.Id + ":" + Store.Hash(x.File))));
                byte[] key;
                using (var sha = SHA256.Create()) key = sha.ComputeHash(Encoding.UTF8.GetBytes(signature));
                string suffix = BitConverter.ToString(key.Take(8).ToArray()).Replace("-", "").ToLowerInvariant();
                string slug = "gws-mods-" + suffix;
                foreach (var mod in ordered) {
                    using (var pack = ZipFile.OpenRead(mod.File)) {
                        var config = Read(pack, "manifest.json", 65536);
                        if (Target(config, mod.Category) != baseSlug)
                            throw new InvalidDataException(mod.Name + L.T(" targets a different map."));
                        int index = 0;
                        foreach (var value in List(config, "placements")) {
                            var row = Object(value);
                            var pos = Position(row);
                            if (pos[0] < xmin || pos[0] > xmax || pos[2] < zmin || pos[2] > zmax)
                                throw new InvalidDataException(mod.Name + L.T(" has a placement outside the map bounds."));
                            string asset = Store.Field(row, "asset_id", "");
                            string recordId = slug + "-" + Array.IndexOf(Categories, mod.Category) + "-" + mod.Id + "-" + (++index);
                            if (!ids.Add(recordId)) throw new InvalidDataException(L.T("Duplicate placement ID ") + recordId);
                            string label = Store.Field(row, "label", mod.Name);
                            if (label.Length == 0 || label.Length > 120 || label.Any(Char.IsControl))
                                throw new InvalidDataException(L.T("Each placement label needs 1 to 120 printable characters."));
                            object heading;
                            bool rotated = row.TryGetValue("heading", out heading);
                            double angle = rotated ? Number(heading) : 0;
                            if (mod.Category == "Prefabs") {
                                if (!props.Contains(asset)) throw new InvalidDataException(L.T("Unknown stock prefab: ") + asset);
                                object scale;
                                entities.Add(new Dictionary<string, object> {
                                    {"id", recordId}, {"assetId", asset}, {"label", label}, {"position", pos},
                                    {"heading", angle}, {"rotation", new[] {0, angle, 0}},
                                    {"scale", row.TryGetValue("scale", out scale) ? Number(scale) : 1},
                                    {"tags", new string[0]}
                                });
                            } else {
                                Dictionary<string, object> template;
                                bool facility = asset == "mobile-trommel" || asset == "small-conveyor";
                                if ((mod.Category == "Production Facilities") != facility || !templates.TryGetValue(asset, out template))
                                    throw new InvalidDataException(L.T("Unsupported ") + L.T(mod.Category) + L.T(" prototype: ") + asset);
                                var spawn = new Dictionary<string, object>(template);
                                spawn["id"] = recordId; spawn["label"] = label; spawn["position"] = pos;
                                if (rotated) { spawn["heading"] = angle; spawn["rotation"] = new[] {0, angle, 0}; }
                                spawns.Add(spawn);
                            }
                        }
                    }
                }
                if (!preserveIdentity) {
                    string name = Store.Field(manifest, "name", baseSlug) + " · Worksite Mods";
                    string id = "map-" + new Guid(key.Take(16).ToArray()).ToString();
                    project["name"] = manifest["name"] = name;
                    project["id"] = manifest["id"] = id;
                    project["slug"] = manifest["slug"] = slug;
                }
                project["entities"] = entities; project["spawns"] = spawns;
                var counts = Object(manifest["counts"]);
                counts["entities"] = entities.Count; counts["spawns"] = spawns.Count;
                byte[] content = Encoding.UTF8.GetBytes(Serializer().Serialize(project));
                string destination = Path.Combine(folder, slug + ".groundwork-simulator-map");
                using (var sha = SHA256.Create()) {
                    byte[] buffer = new byte[65536];
                    foreach (var entry in source.Entries.Where(e => e.FullName != "manifest.json")) {
                        if (entry.FullName == ProjectEntry) sha.TransformBlock(content, 0, content.Length, null, 0);
                        else using (var stream = entry.Open()) {
                            int size;
                            while ((size = stream.Read(buffer, 0, buffer.Length)) > 0) sha.TransformBlock(buffer, 0, size, null, 0);
                        }
                    }
                    sha.TransformFinalBlock(new byte[0], 0, 0);
                    manifest["contentHash"] = BitConverter.ToString(sha.Hash).Replace("-", "").ToLowerInvariant();
                }
                using (var output = ZipFile.Open(destination, ZipArchiveMode.Create)) {
                    foreach (var entry in source.Entries) {
                        using (var stream = output.CreateEntry(entry.FullName, CompressionLevel.Optimal).Open()) {
                            if (entry.FullName == "manifest.json" || entry.FullName == ProjectEntry) {
                                var bytes = entry.FullName == ProjectEntry ? content : Encoding.UTF8.GetBytes(Serializer().Serialize(manifest));
                                stream.Write(bytes, 0, bytes.Length);
                            } else using (var input = entry.Open()) input.CopyTo(stream);
                        }
                    }
                }
            }
        }
    }
}
