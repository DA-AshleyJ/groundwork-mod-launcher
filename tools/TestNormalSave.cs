// Compile with the launcher sources, /main:TestNormalSave. No installed save paths.
using System;
using System.IO;
using System.Linq;
using GroundworkLauncher;

class TestNormalSave {
    static void Require(bool value) {
        if (!value) throw new Exception("Normal save assertion failed.");
    }
    static Store.Checkpoint Verify(string path, string difficulty) {
        Require(difficulty == "Easy");
        string content = File.ReadAllText(path);
        if (content == "corrupt") throw new InvalidDataException();
        return new Store.Checkpoint { hash=Store.Hash(path), seed="1", sequence=content=="next"?2:1, saved=50 };
    }
    static void Main() {
        foreach (string scenario in new[] {"next","unchanged","corrupt","restarted","conflict","cloud","backup","wrong map","rollback"}) {
            string root = Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"))).FullName;
            var store = new Store(root,root,root);
            string normal = Store.NormalProfile;
            string folder = Directory.CreateDirectory(Path.Combine(root,normal,normal,"data","saves","slots")).FullName;
            string index = Path.Combine(folder,"slots.ron");
            string path = Path.Combine(folder,"slot-02.groundwork-simulator");
            string other = Path.Combine(folder,"slot-03.groundwork-simulator");
            string data = "SaveSlotIndex(\n    version: 1,\n    entries: {\n" +
                "        2: SaveSlotEntry(\n            map_package: \"main\",\n            map_name: \"MAIN MAP v2\",\n" +
                "            save_name: \"Original\",\n            saved_unix_millis: 15,\n            play_time_seconds: 10,\n" +
                "            difficulty: Some(Easy),\n        ),\n        3: SaveSlotEntry(\n            save_name: \"Other\",\n        ),\n    },\n)\n";
            File.WriteAllText(index,data);
            File.WriteAllText(path,"original");
            File.WriteAllText(other,"unrelated");
            var row = store.ReadSaveSlots(normal)[1];
            string profile = store.AvailableSessionProfile();
            var run = store.StageNormalSave(row,profile,"main",Verify);
            string staged = Path.Combine(run.Folder,run.FileName);
            string recovery = Path.Combine(run.Backup,run.FileName);
            Require(File.ReadAllText(recovery)=="original" && File.ReadAllText(staged)=="original");
            Require(Directory.GetFiles(run.Folder).Length==2 && File.ReadAllText(index)==data);
            if (scenario != "unchanged") File.WriteAllText(staged,
                scenario=="corrupt" || scenario=="restarted" ? scenario : "next");
            string changed = data.Replace("Original","Session").Replace("\"main\"","\"runtime\"").Replace(": 15,",": 55,");
            File.WriteAllText(Path.Combine(run.Folder,"slots.ron"),scenario=="wrong map"?changed.Replace("MAIN MAP v2","Other"):changed);
            if (scenario=="cloud") File.AppendAllText(index,"\n");
            if (scenario=="conflict") File.WriteAllText(path,"newer");
            if (scenario=="backup") File.WriteAllText(recovery,"damaged");
            using (var hold = scenario=="rollback" ? File.OpenRead(index) : null) {
                bool failed = false;
                try {
                    bool saved = store.FinishNormalSave(run,Verify);
                    Require(saved == (scenario=="next"));
                } catch (IOException) { failed=true; }
                  catch (InvalidDataException) { failed=true; }
                Require(failed == (scenario!="next" && scenario!="unchanged"));
                Require(File.ReadAllText(path)==(scenario=="next"?"next":scenario=="conflict"?"newer":"original"));
                Require(File.ReadAllText(index)==(scenario=="next"?data.Replace(": 15,",": 55,"):scenario=="cloud"?data+"\n":data));
                Require(File.ReadAllText(other)=="unrelated");
                if (!failed) {
                    store.RetireSession(run);
                    Require(!Directory.Exists(run.Folder) && profile==store.AvailableSessionProfile());
                } else Require(File.Exists(staged));
                Console.WriteLine("PASS "+scenario);
            }
        }
    }
}
