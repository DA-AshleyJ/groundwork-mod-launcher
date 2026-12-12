// Build with Framework csc /r:System.Windows.Forms.dll /r:System.Drawing.dll.
// No launcher Main, network, real profile, Steam install or controller required.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows.Forms;
using System.Threading;

class TestSpaceWindow {
    const BindingFlags F = BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
    static T Find<T>(Control root, string name) where T:Control {
        return (T)root.Controls.Find(name, true).Single();
    }
    static void Check(bool ok, string name) { if (!ok) throw new Exception(name); }
    static void Wait(Func<bool> done) {
        var sw = Stopwatch.StartNew();
        do {
            Application.DoEvents();
            Thread.Sleep(12);
            if (sw.Elapsed.TotalSeconds > 18) throw new Exception("Timed out waiting for space window");
        } while (!done());
        Application.DoEvents();
    }
    static void Capture(Form f, string file) {
        using (var image = new Bitmap(f.Width, f.Height)) {
            f.DrawToBitmap(image, new Rectangle(0, 0, image.Width, image.Height));
            image.Save(file, System.Drawing.Imaging.ImageFormat.Png);
        }
    }
    static string Sample(string home, string name, int number) {
        byte[] bytes = new byte[1024*1024*number];
        string hash;
        using (var sha = System.Security.Cryptography.SHA256.Create())
            hash = BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
        string dir = Directory.CreateDirectory(Path.Combine(home,"GitHub Downloads",hash)).FullName;
        var file = Path.Combine(dir,name);
        File.WriteAllBytes(file,bytes);
        return file;
    }
    static void Run(string[] args) {
        var asm = Assembly.Load(File.ReadAllBytes(args[0]));
        var root = Directory.CreateDirectory(args[1]).FullName;
        string home = Directory.CreateDirectory(Path.Combine(root,Guid.NewGuid().ToString("N"))).FullName;
        var store = Activator.CreateInstance(asm.GetType("GroundworkLauncher.Store"),F,null,new object[]{home,home,home},null);
        var settings = Activator.CreateInstance(asm.GetType("GroundworkLauncher.Settings"));
        settings.GetType().GetProperty("Game").SetValue(settings,home,null);
        store.GetType().GetMethod("Save").Invoke(store,new object[]{settings});
        var first = Sample(home,"volvo-ec530el.gwsvehicle",4);
        var second = Sample(home,"scania-xt-6x4.gwsvehicle",6);
        var third = Sample(home,"uk-aggregate-tipper.gwsmod",2);
        var pos = new Point(-2400,0);
        using (var parent=(Form)Activator.CreateInstance(asm.GetType("GroundworkLauncher.Launcher"),F,null,new object[]{store,null},null)) {
            parent.StartPosition=FormStartPosition.Manual; parent.WindowState=FormWindowState.Normal;
            parent.ShowInTaskbar=false; parent.Location=pos; parent.Size=new Size(1040,690); parent.Show();
            Wait(()=>parent.Visible);
            var button=Find<Button>(parent,"ManageSpace");
            Check(button.Enabled && button.Visible && parent.RectangleToScreen(parent.ClientRectangle).Contains(
                button.RectangleToScreen(button.ClientRectangle)),"Missing space button");
            Capture(parent,Path.Combine(root,"rail.png"));
            using (var dialog = (Form)Activator.CreateInstance(asm.GetType("GroundworkLauncher.Launcher+SpaceWindow"),F,null,new object[]{parent},null)) {
                dialog.StartPosition=FormStartPosition.Manual;
                dialog.Location=pos; dialog.Show();
                var grid=Find<DataGridView>(dialog,"SpaceFiles");
                var action=Find<Button>(dialog,"SpaceAction");
                var back=Find<Button>(dialog,"SpaceBack");
                var toggle=Find<Button>(dialog,"SelectGroup");
                var auto=Find<CheckBox>(dialog,"AutomaticRetention");
                Wait(()=>toggle.Enabled);
                Check(grid.Rows.Count==3 && !action.Enabled,"No default deletion");
                auto.Checked=true;
                var saved=store.GetType().GetMethod("Load").Invoke(store,null);
                Check((bool)saved.GetType().GetProperty("TrimBuildCache").GetValue(saved,null),"Preference not saved");
                toggle.PerformClick();
                Wait(()=>action.Enabled);
                Capture(dialog,Path.Combine(root,"selected.png"));
                action.PerformClick();
                Wait(()=>!toggle.Visible);
                Capture(dialog,Path.Combine(root,"review.png"));
                Check(File.Exists(first) && File.Exists(second) && File.Exists(third),"Deleted before confirmation");
                back.PerformClick();
                Check(toggle.Visible && grid.Rows.Count==3 && File.Exists(first),"Review cancellation");
                toggle.PerformClick();
                Check(!action.Enabled,"Clear selection failed");
                grid.Rows[0].Cells[0].Value=true;
                Wait(()=>action.Enabled);
                var removed=((object)grid.Rows[0].Tag);
                string selected=(string)removed.GetType().GetField("Path").GetValue(removed);
                action.PerformClick();
                Check(grid.Rows.Count==1 && !toggle.Visible,"Wrong review row count");
                action.PerformClick();
                Wait(()=>toggle.Visible && back.Enabled);
                Check(!File.Exists(selected) && grid.Rows.Count==2 && !action.Enabled,"Selection was not applied");
                Capture(dialog,Path.Combine(root,"result.png"));
                back.PerformClick();
            }
        }
        Console.WriteLine("PASS Manage space navigation, review, back, automatic preference, explicit removal and rescan.");
    }
    [STAThread] static int Main(string[] args) {
        if (args.Length < 3 || args[2]!="classic") Application.EnableVisualStyles();
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
        Application.SetCompatibleTextRenderingDefault(false);
        Exception error = null;
        var timer = new System.Windows.Forms.Timer { Interval=10 };
        timer.Tick += delegate {
            timer.Stop();
            try { Run(args); } catch (Exception e) { error=e; }
            finally { Application.ExitThread(); }
        };
        timer.Start();
        Application.Run();
        if(error!=null) {Console.Error.WriteLine(error);return 1;}
        return 0;
    }
}
