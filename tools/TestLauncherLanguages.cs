using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using System.Linq;
using System.Collections.Generic;

// Compile with the .NET Framework C# compiler and references to Forms and Drawing.
// Run with the built launcher path and a scratch directory. Does not run Main,
// contact GitHub or use the installed launcher profile.
class LocalisationSmoke {
    const BindingFlags flags = BindingFlags.NonPublic | BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static;
    static Assembly a;
    static Form form;
    static string output;
    static Type TypeFor(string name) { return a.GetType("GroundworkLauncher." + name, true); }
    static T Get<T>(string name) { return (T)form.GetType().GetField(name,flags).GetValue(form); }
    static object Call(string name, params object[] args) { return form.GetType().GetMethod(name,flags).Invoke(form,args); }
    static string T(string key) { return (string)TypeFor("L").GetMethod("T",flags).Invoke(null,new object[]{key}); }
    static void Check(bool ok,string message) { if(!ok) throw new Exception(message); }
    static void Pump(int ms) {
        var till=DateTime.UtcNow.AddMilliseconds(ms);
        do {Application.DoEvents(); Thread.Sleep(8);} while(DateTime.UtcNow < till);
        Application.DoEvents();
    }
    static void Shot(string name) { Shot(name,form); }
    static void Shot(string name, Form form) {
        using(var b=new Bitmap(form.Width,form.Height)){
            form.DrawToBitmap(b, new Rectangle(0,0,b.Width,b.Height));
            b.Save(Path.Combine(output,name+".png"),ImageFormat.Png);
        }
    }
    static void Switch(int index) {
        var language=Get<ComboBox>("languagePicker");
        Check(language.Enabled && language.Visible && language.Width>100 && language.Items.Count==10,"language control");
        language.SelectedIndex=index;
        typeof(ComboBox).GetMethod("OnSelectionChangeCommitted",flags).Invoke(language,new object[]{EventArgs.Empty});
        Pump(410);
        Check(Get<ComboBox>("languagePicker").SelectedIndex==index,"language change "+index);
    }
    static void CheckLabels(int index) {
        Check(Get<Button>("playTab").Text==T("Play"), "play label");
        Check(Get<Button>("authorMod").Text==T("Mod studio…"),"studio link");
        Check(Get<Button>("playTab").Text!="Play" || index==0,"English fallback");
        Check(Get<Button>("configure").Text==T("Launcher settings"),"settings label");
        Check(Get<ComboBox>("mapDifficulty").Items[3].ToString()==T("Creative"),"difficulty label");
        Check(Get<ComboBox>("stockSlot").SelectedIndex==6,"slot lost");
        Check(Get<ComboBox>("sessionWindow").Text==T("Use game setting"),"window preset");
        Check(Get<ComboBox>("libraryFilter").SelectedIndex==2,"filter lost");
        Check(Get<TextBox>("search").Text=="Demo","search lost");
        Check(Get<CheckBox>("sessionSafe").Checked==false,"graphics lost");
        Check((string)TypeFor("Store").GetMethod("ParseWindowSize",flags).Invoke(null,new object[]{T("Use game setting")})=="Use game setting","window parse");
        Check(Get<string[]>("Difficulties")[3]=="Creative","CLI difficulty");
        Check(Get<DataGridView>("grid").Rows.Count==1,"category filter");
        Check((string)Get<DataGridView>("grid").Rows[0].Cells["category"].Value==T("Vehicles"),"category label");
        var picker=Get<ComboBox>("languagePicker");
        Check(form.RectangleToScreen(form.ClientRectangle).Contains(picker.RectangleToScreen(picker.ClientRectangle)),"selector clipping");
        Console.WriteLine(index+" "+picker.Text+" "+Get<Button>("playTab").Text+" / "+Get<Button>("configure").Text);
    }
    static void Run(string[] args) {
        a=Assembly.Load(File.ReadAllBytes(args[0]));
        output=args[1];
        Directory.CreateDirectory(output);
        var path=Directory.CreateDirectory(Path.Combine(output,Guid.NewGuid().ToString("N"))).FullName;
        var store=Activator.CreateInstance(TypeFor("Store"),flags,null,new object[]{path,path,path},null);
        var original="{\"Game\":\""+path.Replace("\\","\\\\")+"\",\"Window\":\"Use game setting\",\"Mods\":[{\"Id\":\"demo\",\"Category\":\"Vehicles\",\"Enabled\":false,\"Name\":\"Demo\",\"File\":\"demo.gwsvehicle\"}]}";
        File.WriteAllText(Path.Combine(path,"launcher.json"),original);
        var pref=Path.Combine(path,"language.txt");
        File.WriteAllText(pref,"bad-code");
        using(form=(Form)Activator.CreateInstance(TypeFor("Launcher"),flags,null,new object[]{store,null},null)){
            form.WindowState=FormWindowState.Normal; form.StartPosition=FormStartPosition.Manual;
            form.Location=new Point(-8000,-8000); form.Size=new Size(1280,815); form.ShowInTaskbar=false;
            form.Show(); Pump(350);
            Check(Get<ComboBox>("languagePicker").SelectedIndex==0,"fallback");
            Get<ComboBox>("stockSlot").SelectedIndex=6; Get<CheckBox>("sessionSafe").Checked=false;
            Get<TextBox>("search").Text="Demo"; Get<ComboBox>("libraryFilter").SelectedIndex=2;
            Call("ShowCategory","Vehicles");
            for(int i=0;i<10;i++){
                if(i!=0) Switch(i);
                CheckLabels(i);
                if (i==2) {
                    Check(T("Play")=="Играть" && T("Your saves")=="Сохранения","Russian labels");
                    Shot("ru-play");
                    var studioType=TypeFor("Launcher+StudioWindow");
                    var note=(string)studioType.GetMethod("ReviewNote",flags).Invoke(null,new object[]{"Rename wheelA to wheelB"});
                    Check(!note.StartsWith("Rename") && note.Contains("wheelA") && note.Contains("wheelB"),"studio note: "+note);
                    using(var editor=(Form)Activator.CreateInstance(studioType,flags,null,new object[]{store,null,path},null)){
                        editor.StartPosition=FormStartPosition.Manual;
                        editor.Location=form.Location; editor.ShowInTaskbar=false;
                        editor.Show(); Pump(110);
                        Check(editor.Text==T("Groundwork   /   Mod studio"),"studio");
                        Shot("ru-studio",editor);
                    }
                    using(var map=(Form)Activator.CreateInstance(TypeFor("Launcher+MapStudio"),flags,null,new object[]{store,path},null)){
                        Check(map.Text==T("Groundwork   /   Mod studio   /   Map editor"),"map studio");
                        var group=(ComboBox)map.GetType().GetField("categories",flags).GetValue(map);
                        Check(group.Items[1].ToString()==T("Items"),"map asset groups");
                    }
                    Get<Button>("modsTab").PerformClick(); Pump(80); Shot("ru-library");
                    Get<Button>("savesTab").PerformClick(); Pump(650);
                    Check(form.Controls.Find("SteamFolder",true).Length==1 && Get<Panel>("savesWorkspace")!=null,"saves missing");
                    Shot("ru-saves");
                    form.Size=new Size(1040,690); Pump(100); Shot("ru-saves-min");
                    form.Controls.Find("SteamFolder",true)[0].Text="unsaved draft";
                    Switch(5); Pump(400);
                    Check(form.Controls.Find("SteamFolder",true)[0].Text=="unsaved draft","settings lost");
                    Get<Button>("playTab").PerformClick(); Pump(125);
                }
                if (i==5) {form.Size=new Size(1040,690); Pump(80); Shot("de-min");}
                if (i==7) Shot("ja-min");
                if (i==4) Shot("pt-min");
                if (i==9) Shot("ko-min");
            }
            Switch(2); Pump(100);
            Check(File.ReadAllText(pref)=="ru-RU","persistence");
            Check(File.ReadAllText(Path.Combine(path,"launcher.json"))==original,"game config changed");
        }
        using(form=(Form)Activator.CreateInstance(TypeFor("Launcher"),flags,null,new object[]{store,null},null)){
            Check(Get<Button>("playTab").Text=="Играть","reopen in Russian");
        }
        Console.WriteLine("PASS");
    }
    [STAThread] static int Main(string[] args) {
        try {
            Console.OutputEncoding=System.Text.Encoding.UTF8;
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
            if(args.Length<3 || args[2]!="classic") Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Exception failure = null;
            var timer = new System.Windows.Forms.Timer{Interval=25};
            timer.Tick += delegate { timer.Stop(); try {Run(args);}catch(Exception ex){failure=ex;}finally{Application.ExitThread();} };
            timer.Start();
            Application.Run();
            if (failure!=null){Console.Error.WriteLine(failure);return 1;}
            return 0;
        }catch(Exception ex){Console.Error.WriteLine(ex);return 1;}
    }
}
