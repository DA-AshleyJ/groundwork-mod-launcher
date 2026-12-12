using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Collections;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        sealed class MapStudio : Form {
            const string Extension=".groundwork-simulator-map";
            readonly Store backend;
            readonly string stock;
            readonly JavaScriptSerializer json=new JavaScriptSerializer {MaxJsonLength=64*1024*1024,RecursionLimit=64};
            readonly MapSurface plan=new MapSurface();
            readonly Panel left=new Panel {Dock=DockStyle.Left,Width=245,BackColor=Sidebar,Padding=new Padding(13,15,13,8)};
            readonly Panel right=new Panel {Dock=DockStyle.Right,Width=262,BackColor=Sidebar,AutoScroll=true};
            readonly Label title=TextLabel(L.T("Map editor"),15,Ink,FontStyle.Bold);
            readonly Label message=TextLabel(L.T("Loading worksite…"),10,Gold);
            readonly Label coordinates=TextLabel("",9,Fade),info=TextLabel("",9,Fade);
            readonly Label assetInfo=TextLabel("",9,Green),selectedInfo=TextLabel(L.T("Choose an object"),10,Fade);
            readonly Button undo=Action(L.T("Undo")),redo=Action(L.T("Redo")),grid=Action(L.T("Grid")),snap=Action(L.T("Snap 1 m")),existing=Action(L.T("Base objects"));
            readonly Button[] tools={Action(L.T("Select")),Action(L.T("Place")),Action(L.T("Raise")),Action(L.T("Lower")),Action(L.T("Level")),Action(L.T("Paint"))};
            readonly ListBox palette=new ListBox(),scene=new ListBox();
            readonly TextBox search=new TextBox(),label=new TextBox(),px=new TextBox(),py=new TextBox(),pz=new TextBox(),angle=new TextBox(),size=new TextBox();
            readonly Button apply=Action(L.T("Apply"),true),duplicate=Action(L.T("Copy")),remove=Action(L.T("Remove"));
            readonly LauncherSelector categories=Selector(L.T("Asset group"),L.T("All assets"),L.T("Items"),L.T("Production Facilities"),L.T("Prefabs"));
            readonly LauncherSelector radius=Selector(L.T("Brush radius"),"2 m","4 m","6 m","10 m","20 m");
            readonly Control[] inspector;
            readonly Button view=Action(L.T("2D plan"));
            static LauncherSelector Materials(){return Selector(L.T("Surface"),L.T("Grass"),L.T("Dirt"),L.T("Gravel"),L.T("Asphalt"),L.T("Sand"),L.T("Clay"),L.T("Mud"),L.T("Rock"));}
            readonly LauncherSelector material=Materials();
            bool generated;
            string initialName;
            sealed class Landscape {
                public int width,length,relief,seed,shape,surface;
                public string name,slug;
            }
            readonly string session=Path.Combine(Path.GetTempPath(),"GroundworkMap-"+Guid.NewGuid().ToString("N"));
            readonly List<string> scratch=new List<string>();
            string source;
            bool busy,updating;
            int saved;
            public Func<string,Task> ImportMap;
            static void Put(Control parent,Control item,int x,int y,int w,int h){
                item.Dock=DockStyle.None;item.SetBounds(x,y,w,h);parent.Controls.Add(item);
            }
            static void FieldAt(Control parent,string caption,TextBox field,int x,int y,int width) {
                Put(parent,TextLabel(caption,9,Fade),x,y,width,19);
                field.AccessibleName=caption;
                var frame=InputFrame(field,35);frame.Padding=new Padding(8,7,8,5);
                Put(parent,frame,x,y+20,width,35);
            }
            static void Small(Button b,int w){
                b.AutoSize=false;b.MinimumSize=Size.Empty;b.Padding=Padding.Empty;b.Size=new Size(w,34);
                b.Margin=new Padding(0,0,5,0);
            }
            static void Highlight(Button b,bool on){
                b.BackColor=on?Gold:Line;b.ForeColor=on?BaseColor:Ink;
            }
            static void ListStyle(ListBox box,string name){
                box.AccessibleName=name;box.DrawMode=DrawMode.OwnerDrawFixed;box.ItemHeight=34;
                box.BackColor=Sidebar;box.ForeColor=Ink;box.BorderStyle=BorderStyle.None;box.IntegralHeight=false;
                box.DrawItem+=delegate(object sender,DrawItemEventArgs e){
                    if(e.Index<0||e.Index>=box.Items.Count)return;
                    var o=(MapObject)box.Items[e.Index];var b=e.Bounds;
                    bool active=(e.State&DrawItemState.Selected)!=0;
                    using(var fill=new SolidBrush(active?Line:Sidebar))e.Graphics.FillRectangle(fill,b);
                    using(var mark=new SolidBrush(MapSurface.Tint(o.kind))){
                        if(o.kind=="Prefabs")e.Graphics.FillRectangle(mark,8,b.Top+13,8,8);
                        else e.Graphics.FillEllipse(mark,8,b.Top+13,8,8);
                    }
                    string text=o.label;
                    if(box.AccessibleName==L.T("Stock assets")){
                        if(text.EndsWith(" Spawn"))text=text.Substring(0,text.Length-6);
                        if(text.All(Char.IsDigit))text=CultureInfo.InvariantCulture.TextInfo.ToTitleCase(o.asset.Replace('-',' '));
                    }
                    TextRenderer.DrawText(e.Graphics,text,e.Font,new Rectangle(24,b.Top,b.Width-28,b.Height),
                        active?Gold:Ink,TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
                };
            }
            static FlowLayoutPanel Strip(int height){
                return new FlowLayoutPanel {Dock=DockStyle.Top,Height=height,WrapContents=false,AutoScroll=true,Padding=new Padding(10,7,0,0)};
            }
            void Say(string text){message.Text=text;}
            public MapStudio(Store store,string game) {
                backend=store;stock=Path.Combine(game,"assets","maps","main-map"+Extension);
                Text=L.T("Groundwork   /   Mod studio   /   Map editor");Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                StartPosition=FormStartPosition.CenterParent;BackColor=BaseColor;ForeColor=Ink;Font=new Font("Segoe UI",10);
                ClientSize=new Size(1330,810);MinimumSize=new Size(1070,665);KeyPreview=true;
                var header=new Panel{Dock=DockStyle.Top,Height=78,BackColor=Sidebar};
                var footer=new Panel{Dock=DockStyle.Bottom,Height=46};
                var centre=new Panel{Dock=DockStyle.Fill,Padding=new Padding(9,0,9,0)};
                Controls.Add(centre);Controls.Add(right);Controls.Add(left);Controls.Add(footer);Controls.Add(header);
                title.AutoSize=false;title.AutoEllipsis=true;title.UseMnemonic=false;
                Put(header,title,18,9,348,32);Put(header,info,20,44,340,23);
                var actions=Strip(57);actions.Padding=new Padding(0,6,0,0);
                Put(header,actions,374,14,ClientSize.Width-384,57);actions.Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right;
                var create=Command(L.T("New"),"\uE710");var open=Command(L.T("Open map…"),"\uE8B7");
                var campaign=Action(L.T("Main map"));var pack=Action(L.T("Placement pack…"));var save=Command(L.T("Export map…"),"\uE74E",true);
                foreach(var btn in new[]{create,open,campaign,undo,redo,pack,save}){
                    btn.MinimumSize=new Size(0,38);actions.Controls.Add(btn);
                }
                Action layoutHeader=delegate {
                    bool compact=header.ClientSize.Width<1220;
                    int start=compact?270:374;
                    title.Width=start-30;info.AutoSize=false;info.AutoEllipsis=true;info.Width=start-24;
                    actions.SetBounds(start,14,header.ClientSize.Width-start-4,61);
                    int i=0;
                    foreach(Button b in actions.Controls){
                        int w=(compact?new[]{79,125,97,68,68,146,148}:new[]{95,140,110,78,78,161,158})[i++];
                        Small(b,w);b.Height=38;
                    }
                    pack.Text=compact?L.T("Export pack…"):L.T("Placement pack…");
                };
                header.Resize+=delegate {layoutHeader();};layoutHeader();
                create.Click+=async delegate {await NewMap();};
                campaign.Click+=async delegate {if(ConfirmDiscard())await LoadSite(stock);};
                open.Click+=async delegate {
                    using(var dialog=new OpenFileDialog{Filter=L.T("Groundwork map|*")+Extension,CheckFileExists=true}){
                        if(Directory.Exists(Path.GetDirectoryName(stock)))dialog.InitialDirectory=Path.GetDirectoryName(stock);
                        if(dialog.ShowDialog(this)==DialogResult.OK&&ConfirmDiscard())await LoadSite(dialog.FileName);
                    }
                };
                save.Click+=async delegate {await Export(false);};
                pack.Click+=async delegate {await Export(true);};
                undo.Click+=delegate {plan.History(true);};redo.Click+=delegate {plan.History(false);};
                message.AutoSize=false;message.AutoEllipsis=true;message.UseMnemonic=false;
                Put(footer,message,15,3,ClientSize.Width-354,41);message.Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Top;
                coordinates.AutoSize=false;coordinates.TextAlign=ContentAlignment.MiddleRight;
                Put(footer,coordinates,ClientSize.Width-335,4,317,36);coordinates.Anchor=AnchorStyles.Right|AnchorStyles.Top;
                var top=Strip(57);var bottom=Strip(51);bottom.Dock=DockStyle.Bottom;
                centre.Controls.Add(plan);centre.Controls.Add(top);centre.Controls.Add(bottom);
                for(int j=0;j<tools.Length;j++){
                    int k=j;var button=tools[j];Small(button,60);button.Click+=delegate {SetTool(k);};top.Controls.Add(button);
                }
                var brush=TextLabel(L.T("Radius"),9,Fade);brush.Margin=new Padding(4,9,5,0);top.Controls.Add(brush);
                centre.Resize+=delegate {brush.Visible=centre.Width>595;};
                radius.Dock=DockStyle.None;radius.Width=85;radius.SelectedIndex=2;top.Controls.Add(radius);
                radius.SelectedIndexChanged+=delegate {plan.Radius=new[]{2,4,6,10,20}[radius.SelectedIndex];plan.Invalidate();};
                var fit=Action(L.T("Fit"));var minus=Action("−");var plus=Action("+");
                view.Click+=delegate {plan.View(!plan.Three);Layers();SetTool(plan.Tool);};
                foreach(var button in new[]{view,fit,minus,plus,grid,snap,existing}){
                    Small(button,button==view?78:button==existing?107:button==snap?88:button==grid?55:button==fit?48:35);bottom.Controls.Add(button);
                }
                fit.Click+=delegate {plan.Fit();};
                plus.Click+=delegate {plan.Zoom(1.35,new Point(plan.Width/2,plan.Height/2));};
                minus.Click+=delegate {plan.Zoom(.74,new Point(plan.Width/2,plan.Height/2));};
                grid.Click+=delegate {plan.Grid=!plan.Grid;Layers();};
                snap.Click+=delegate {plan.Snap=!plan.Snap;Layers();};
                existing.Click+=delegate {plan.Existing=!plan.Existing;Layers();};
                var libraryHeader=new Panel{Dock=DockStyle.Top,Height=141};
                var libraryFooter=new Panel{Dock=DockStyle.Bottom,Height=104};
                ListStyle(palette,L.T("Stock assets"));palette.Dock=DockStyle.Fill;
                left.Controls.Add(palette);left.Controls.Add(libraryHeader);left.Controls.Add(libraryFooter);
                Put(libraryHeader,TextLabel(L.T("Place objects"),13,Ink,FontStyle.Bold),1,0,211,29);
                search.AccessibleName=L.T("Search asset names or IDs");
                Put(libraryHeader,InputFrame(search,38),1,40,215,38);
                search.HandleCreated+=delegate {Cue(search.Handle,0x1501,IntPtr.Zero,L.T("Search assets…"));};
                Put(libraryHeader,categories,1,88,215,39);
                Put(libraryHeader,material,1,88,215,39);material.SelectedIndex=0;material.Visible=false;
                material.SelectedIndexChanged+=delegate {plan.Material=material.SelectedIndex;};
                assetInfo.MaximumSize=new Size(211,66);assetInfo.UseMnemonic=false;
                Put(libraryFooter,assetInfo,1,8,211,62);
                var loadPack=Action(L.T("Open placement pack…"));
                Put(libraryFooter,loadPack,1,64,216,35);
                loadPack.Click+=delegate {
                    if(plan.Data==null)return;
                    using(var file=new OpenFileDialog{Filter=L.T("Groundwork placement pack|*.gwsmod")}){
                        if(file.ShowDialog(this)!=DialogResult.OK)return;
                        try{LoadPack(file.FileName);}catch(Exception error){Say(error.Message);}
                    }
                };
                categories.SelectedIndexChanged+=delegate {Filter();};search.TextChanged+=delegate {Filter();};
                palette.SelectedIndexChanged+=delegate {if(!updating)ChooseAsset();};
                palette.Click+=delegate {if(!updating)ChooseAsset();};
                Put(right,TextLabel(L.T("Inspector"),13,Ink,FontStyle.Bold),15,15,221,25);
                selectedInfo.MaximumSize=new Size(220,44);selectedInfo.UseMnemonic=false;
                Put(right,selectedInfo,16,52,220,43);
                FieldAt(right,L.T("Label"),label,16,102,221);
                FieldAt(right,L.T("X (m)"),px,16,170,105);FieldAt(right,L.T("Z (m)"),pz,132,170,105);
                FieldAt(right,L.T("Y offset (m)"),py,16,239,105);FieldAt(right,L.T("Scale"),size,132,239,105);
                FieldAt(right,L.T("Turn (°)"),angle,16,308,105);
                var turn=Action(L.T("Turn +15°"));Small(turn,105);Put(right,turn,132,329,105,34);
                Small(apply,68);Small(duplicate,62);Small(remove,79);
                Put(right,apply,16,383,68,34);Put(right,duplicate,91,383,62,34);Put(right,remove,159,383,79,34);
                inspector=new Control[]{label,px,py,pz,size,angle,apply,turn,remove,duplicate};
                turn.Click+=delegate {Rotate();};
                apply.Click+=delegate {Apply();};
                duplicate.Click+=delegate {Duplicate();};
                remove.Click+=delegate {plan.DeleteSelected();};
                foreach(var field in new[]{label,px,pz,py,size,angle})field.KeyDown+=delegate(object sender,KeyEventArgs e){
                    if(e.KeyCode==Keys.Enter){e.SuppressKeyPress=true;Apply();}
                };
                Put(right,TextLabel(L.T("Objects and spawns"),11,Ink,FontStyle.Bold),15,446,230,26);
                ListStyle(scene,L.T("New placements and map spawns"));Put(right,scene,11,483,227,169);
                right.Resize+=delegate {scene.Height=Math.Max(91,right.ClientSize.Height-492);};
                scene.SelectedIndexChanged+=delegate {
                    if(updating||scene.SelectedItem==null)return;
                    var o=(MapObject)scene.SelectedItem;SetTool(0);plan.Pick(o);plan.Centre(o);
                };
                plan.Changed=Inspect;plan.HistoryChanged=RefreshList;
                plan.Coordinate=text=>coordinates.Text=text;plan.Hint=Say;
                Layers();Inspect();
                Shown+=async delegate {
                    await OpenTerrain(null,new Landscape{name=L.T("New worksite"),slug="draft-"+Guid.NewGuid().ToString("N"),
                        width=128,length=128,shape=1,seed=417,relief=18,surface=0});
                    if(generated){saved=0;RefreshList();}
                };
                FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy||!ConfirmDiscard())e.Cancel=true;};
                FormClosed+=delegate {Clean();};
            }
            [System.Runtime.InteropServices.DllImport("user32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode,EntryPoint="SendMessageW")]
            static extern IntPtr Cue(IntPtr handle,int message,IntPtr value,string text);
            public void LoadPack(string file){
                using(var zip=ZipFile.OpenRead(file)){
                    var entry=zip.GetEntry("manifest.json");
                    if(entry==null||entry.Length>65536||zip.Entries.Count!=1)
                        throw new InvalidDataException(L.T("Choose a placement pack containing a single manifest."));
                    Dictionary<string,object> doc;
                    using(var text=new StreamReader(entry.Open()))doc=json.Deserialize<Dictionary<string,object>>(text.ReadToEnd());
                    var category=Store.Field(doc,"category","");
                    if(Store.Field(doc,"format","")!="groundwork-mod" || !doc.ContainsKey("version") ||
                        !Object.Equals(doc["version"],1) || !MapPlacements.Categories.Contains(category))
                        throw new InvalidDataException(L.T("Choose a version 1 item, production facility or prefab pack."));
                    var target=MapPlacements.Target(doc,category);
                    if(target!=plan.Data.slug)throw new InvalidDataException(L.T("Open the target map first. This pack needs ")+target+".");
                    var assets=plan.Data.items.Where(a=>a.kind==category).ToDictionary(a=>a.asset);
                    var additions=new List<MapObject>();
                    foreach(Dictionary<string,object> row in (IList)doc["placements"]){
                        MapObject template;
                        if(!assets.TryGetValue(Store.Field(row,"asset_id",""),out template))
                            throw new InvalidDataException(L.T("The pack refers to an unavailable stock asset."));
                        var pos=(IList)row["position"];
                        var o=template.Copy();o.x=Convert.ToDouble(pos[0]);o.y=Convert.ToDouble(pos[1]);o.z=Convert.ToDouble(pos[2]);
                        if(!plan.InMap(o.x,o.z))throw new InvalidDataException(L.T("A placement falls outside the map."));
                        o.label=Store.Field(row,"label",Store.Field(doc,"name",o.label));
                        o.scale=row.ContainsKey("scale")?Convert.ToDouble(row["scale"]):1;
                        o.angle=row.ContainsKey("heading")?Convert.ToDouble(row["heading"]):0;
                        o.id="new-"+Guid.NewGuid().ToString("N");additions.Add(o);
                    }
                    SetTool(0);plan.AddGroup(additions);plan.Centre(additions[0]);
                    Say(L.T("Added ")+additions.Count+L.T(" placements from ")+Path.GetFileName(file)+L.T(". Undo removes this group."));
                }
            }
            void Layers(){
                grid.ForeColor=plan.Grid?Gold:Ink;snap.ForeColor=plan.Snap?Gold:Ink;existing.ForeColor=plan.Existing?Gold:Ink;view.Text=plan.Three?L.T("2D plan"):L.T("3D view");plan.Redraw();
            }
            void Filter(){
                if(plan.Data==null)return;
                string category=categories.SelectedIndex<=0?null:MapPlacements.Categories[categories.SelectedIndex-1],term=search.Text.Trim();
                updating=true;palette.BeginUpdate();palette.Items.Clear();
                foreach(var o in plan.Data.items.Where(a=>(categories.SelectedIndex==0||a.kind==category) &&
                    (a.label+" "+a.asset).IndexOf(term,StringComparison.OrdinalIgnoreCase)>=0)
                    .OrderBy(a=>a.kind=="Production Facilities"?0:a.kind=="Items"?1:a.asset=="forest-cabin"?2:3).ThenBy(a=>a.label))
                    palette.Items.Add(o);
                palette.EndUpdate();updating=false;
                plan.Stamp=null;assetInfo.Text=palette.Items.Count+L.T(" stock assets\nChoose one to start placing.");
                if(plan.Tool==1)SetTool(0);
            }
            void ChooseAsset(){
                var o=palette.SelectedItem as MapObject;if(o==null)return;
                plan.Stamp=o.Copy();plan.Stamp.scale=1;assetInfo.Text=L.T(o.kind)+"\n"+o.asset;
                SetTool(1);
            }
            void SetTool(int k){
                if(k==1&&plan.Stamp==null){Say(L.T("Choose an asset from the left first."));return;}
                plan.Tool=k;plan.Cursor=k==0?Cursors.Default:Cursors.Cross;
                for(int i=0;i<tools.Length;i++)Highlight(tools[i],i==k);
                radius.Enabled=k>=2;
                categories.Visible=k!=5;material.Visible=k==5;
                if(k==5){assetInfo.Text=L.T("Choose a surface above the asset list. Click an asset to place it instead.");material.BringToFront();}
                else if(plan.Stamp==null)assetInfo.Text=palette.Items.Count+L.T(" stock assets\nChoose one to start placing.");else assetInfo.Text=L.T(plan.Stamp.kind)+"\n"+plan.Stamp.asset;
                Say(k==5?L.T("Select a surface on the left, then drag to paint. Protected ground stays unchanged."):
                    k==0?(plan.Three?L.T("Drag objects to move   ·   Shift + right-drag to pan   ·   F to fit"):L.T("Drag objects to move   ·   Right-drag to pan   ·   Scroll to zoom")):
                    k==1?L.T("Click to place   ·   R to rotate   ·   Esc to select"):
                    k==4?L.T("Drag to level ground to the first point's height. Protected areas stay unchanged."):
                    L.T("Drag to ")+(k==2?L.T("raise"):L.T("lower"))+L.T(" the terrain by up to 0.5 m per stroke. Esc to finish."));
                plan.Invalidate();
            }
            void RefreshList(){
                undo.Enabled=plan.CanUndo;redo.Enabled=plan.CanRedo;
                updating=true;scene.BeginUpdate();scene.Items.Clear();
                var added=plan.Data.points.Where(plan.IsAdded).ToArray();
                foreach(var o in added.Reverse().Concat(plan.Data.points.Where(o=>!plan.IsAdded(o)&&(o.kind!="Prefabs"||o.id.StartsWith("studio-")))))
                    scene.Items.Add(o);
                scene.EndUpdate();updating=false;
                var d=plan.Data.dims;
                info.Text=String.Format(L.T("{0:0.#} × {1:0.#} m    ·    {2} added    ·    {3}"),d.widthM,d.lengthM,added.Length,plan.Revision==saved?L.T("Saved"):L.T("Edited"));
            }
            static string F(double v){return v.ToString("0.####",CultureInfo.InvariantCulture);}
            void Inspect(){
                var o=plan.Selected;
                foreach(var c in inspector)c.Enabled=o!=null;
                selectedInfo.Text=o==null?L.T("Select a marker to edit its position and rotation."):L.T(o.kind)+"\n"+o.asset;
                label.Text=o==null?"":o.label;px.Text=o==null?"":F(o.x);py.Text=o==null?"":F(o.y);pz.Text=o==null?"":F(o.z);
                angle.Text=o==null?"":F(o.angle*180/Math.PI);size.Text=o==null?"":F(o.scale);
                size.Enabled=o!=null&&o.kind=="Prefabs";
                duplicate.Enabled=o!=null&&plan.Data.items.Any(a=>a.asset==o.asset);
                remove.Enabled=o!=null&&(plan.IsAdded(o)||o.id.StartsWith("studio-"));
                updating=true;scene.SelectedItem=o;updating=false;
            }
            static double Value(TextBox field){
                double value;
                if(!Double.TryParse(field.Text,NumberStyles.Float,CultureInfo.InvariantCulture,out value)||Math.Abs(value)>100000||Double.IsNaN(value))
                    throw new ArgumentException(L.T("Enter a number for ")+field.AccessibleName+".");
                return value;
            }
            void Apply(){
                var o=plan.Selected;if(o==null)return;
                try {
                    var next=o.Copy();next.x=Value(px);next.y=Value(py);next.z=Value(pz);
                    next.angle=Value(angle)*Math.PI/180;next.label=label.Text.Trim();
                    if(size.Enabled)next.scale=Value(size);
                    if(next.label.Length<1||next.label.Length>120||next.label.Any(Char.IsControl))throw new ArgumentException(L.T("Use a label of 1–120 printable characters."));
                    if(next.scale<=0||next.scale>8)throw new ArgumentException(L.T("Scale must be positive and no greater than 8."));
                    if(!plan.InMap(next.x,next.z))throw new ArgumentException(L.T("Position outside the map."));
                    var old=o.Copy();o.Restore(next);plan.Commit(o,old);Say(L.T("Placement updated."));
                } catch(Exception error){Say(error.Message);}
            }
            void Rotate(){
                var o=plan.Tool==1?plan.Stamp:plan.Selected;if(o==null)return;
                var old=o.Copy();o.angle=(o.angle+Math.PI/12)%(2*Math.PI);
                if(o==plan.Selected)plan.Commit(o,old);
                else {plan.Invalidate();Say(L.T("Placing ")+o.label+"   ·   "+F(o.angle*180/Math.PI)+L.T("°   ·   R to rotate   ·   Esc to select"));}
            }
            void Duplicate(){
                var o=plan.Selected;if(o==null||!duplicate.Enabled)return;
                plan.Add(o,o.x+(plan.InMap(o.x+2,o.z)?2:-2),o.z);SetTool(0);
            }
            protected override bool ProcessCmdKey(ref Message msg,Keys key){
                if(busy)return base.ProcessCmdKey(ref msg,key);
                if(key==(Keys.Control|Keys.S)){ExportFromKeyboard();return true;}
                if(key==Keys.Escape){SetTool(0);plan.Focus();return true;}
                if(new[]{label,px,py,pz,size,angle,search}.Any(t=>t.Focused))return base.ProcessCmdKey(ref msg,key);
                if(key==(Keys.Control|Keys.Z)){plan.History(true);return true;}
                if(key==(Keys.Control|Keys.Y)){plan.History(false);return true;}
                if(key==(Keys.Control|Keys.D)){Duplicate();return true;}
                if(key==Keys.R){Rotate();return true;}
                if(key==Keys.Delete){plan.DeleteSelected();return true;}
                if(key==Keys.V){view.PerformClick();return true;}
                if(key==Keys.F){plan.Fit();return true;}
                return base.ProcessCmdKey(ref msg,key);
            }
            async void ExportFromKeyboard(){await Export(false);}
            bool ConfirmDiscard(){
                if(plan.Revision==saved)return true;
                using(var prompt=new Form{Text=L.T("Unsaved worksite"),StartPosition=FormStartPosition.CenterParent,
                    BackColor=Sidebar,ForeColor=Ink,ClientSize=new Size(470,164),MinimizeBox=false,MaximizeBox=false,
                    FormBorderStyle=FormBorderStyle.FixedDialog}){
                    Put(prompt,TextLabel(L.T("Discard the unsaved map changes?"),13,Ink,FontStyle.Bold),19,20,420,30);
                    Put(prompt,TextLabel(L.T("Export the map first if you want to keep this layout."),10,Fade),20,62,427,29);
                    var keep=Action(L.T("Keep editing"),true);var discard=Action(L.T("Discard changes"));
                    Put(prompt,keep,20,109,151,37);Put(prompt,discard,195,109,179,37);
                    keep.DialogResult=DialogResult.Cancel;discard.DialogResult=DialogResult.OK;
                    prompt.CancelButton=keep;prompt.AcceptButton=keep;
                    return prompt.ShowDialog(this)==DialogResult.OK;
                }
            }
            string Stage(){
                string folder=Path.Combine(session,Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(folder);scratch.Add(folder);return folder;
            }
            void Clean(){
                foreach(string folder in scratch)try{
                    foreach(string file in new[]{"generated"+Extension,"surface.bin","create.json","terrain.bin","layout.json","edited.bin","edits.json","preview.png","starter"+Extension}){
                        string path=Path.Combine(folder,file);if(File.Exists(path))File.Delete(path);
                    }
                    Directory.Delete(folder);
                }catch(IOException){}catch(UnauthorizedAccessException){}
                try{if(Directory.Exists(session))Directory.Delete(session);}catch(IOException){}catch(UnauthorizedAccessException){}
            }
            void WaitForTask(bool value){
                busy=value;UseWaitCursor=value;
                foreach(Control child in Controls)if(!child.Contains(message))child.Enabled=!value;
            }
            async Task NewMap(){
                using(var form=new Form{Text=L.T("Create map"),StartPosition=FormStartPosition.CenterParent,BackColor=Sidebar,
                    ForeColor=Ink,Font=Font,ClientSize=new Size(514,459),FormBorderStyle=FormBorderStyle.FixedDialog,
                    MinimizeBox=false,MaximizeBox=false}){
                    Put(form,TextLabel(L.T("Create terrain"),16,Ink,FontStyle.Bold),21,17,460,36);
                    var name=new TextBox{Text=L.T("New worksite"),MaxLength=100};
                    FieldAt(form,L.T("Map name"),name,23,63,466);
                    var length=Selector(L.T("Length"),"64 m","128 m","256 m","512 m","1024 m");
                    var width=Selector(L.T("Width"),"64 m","128 m","256 m","512 m","1024 m");
                    var terrain=Selector(L.T("Terrain"),L.T("Flat"),L.T("Rolling hills"),L.T("Valley"),L.T("Terraced quarry"));
                    var surface=Materials();
                    int i=0;
                    foreach(var field in new[]{width,length,terrain,surface}){
                        int x=23+i%2*241,y=134+i/2*70;
                        Put(form,TextLabel(new[]{L.T("Width"),L.T("Length"),L.T("Terrain"),L.T("Ground surface")}[i],9,Fade),x,y,220,20);
                        Put(form,field,x,y+21,225,37);field.SelectedIndex=i<3?1:0;i++;
                    }
                    var seed=new TextBox{Text="417"};var relief=new TextBox{Text="18"};
                    FieldAt(form,L.T("Height range (m)"),relief,23,275,225);FieldAt(form,L.T("Seed"),seed,264,275,225);
                    terrain.SelectedIndexChanged+=delegate {relief.Enabled=terrain.SelectedIndex!=0;};
                    var note=TextLabel(L.T("The player and pickup start on level ground."),10,Fade);
                    Put(form,note,23,344,468,40);
                    var create=Action(L.T("Create map"),true);var cancel=Action(L.T("Cancel"));Small(create,143);Small(cancel,112);
                    Put(form,cancel,222,396,112,39);Put(form,create,346,396,143,39);
                    cancel.DialogResult=DialogResult.Cancel;form.CancelButton=cancel;form.AcceptButton=create;
                    Landscape spec=null;
                    create.Click+=delegate {
                        int s,h;
                        if(name.Text.Trim().Length==0||!int.TryParse(seed.Text,out s)||s<0||s>999999||
                           !int.TryParse(relief.Text,out h)||h<0||h>100){
                            note.ForeColor=Gold;note.Text=L.T("Enter a name, height from 0 to 100 m and seed from 0 to 999999.");return;
                        }
                        spec=new Landscape{name=name.Text.Trim(),slug="draft-"+Guid.NewGuid().ToString("N"),
                            width=64<<width.SelectedIndex,length=64<<length.SelectedIndex,shape=terrain.SelectedIndex,
                            relief=h,seed=s,surface=surface.SelectedIndex};
                        form.DialogResult=DialogResult.OK;
                    };
                    if(form.ShowDialog(this)==DialogResult.OK&&spec!=null&&ConfirmDiscard())await OpenTerrain(null,spec);
                }
            }
            Task LoadSite(string path){return OpenTerrain(path,null);}
            async Task OpenTerrain(string path,Landscape landscape){
                WaitForTask(true);Say(L.T("Reading map and stock catalogue…"));
                try {
                    string folder=Stage();bool fresh=path==null;
                    if(landscape!=null)File.WriteAllText(Path.Combine(folder,"create.json"),json.Serialize(landscape),new UTF8Encoding(false));
                    if(fresh){
                        path=Path.Combine(folder,"starter"+Extension);
                        using(var stream=typeof(MapStudio).Assembly.GetManifestResourceStream("Studio.StarterMap"))
                        using(var writer=new FileStream(path,FileMode.CreateNew))stream.CopyTo(writer);
                    }
                    if(!File.Exists(stock))throw new IOException(L.T("Choose the Steam game folder in launcher settings to load the stock catalogue."));
                    var data=await Task.Run(()=>{
                        backend.CallBuilder("--author","map-studio","--stock",stock,"--folder",folder,"--",path);
                        return json.Deserialize<MapData>(File.ReadAllText(Path.Combine(folder,"layout.json")));
                    });
                    plan.LoadMap(data,Path.Combine(folder,"terrain.bin"));generated=landscape!=null;initialName=data.name;
                    source=generated?Path.Combine(folder,"generated"+Extension):path;saved=generated?-1:0;
                    title.Text=fresh&&!generated?L.T("New worksite"):data.name;search.Clear();categories.SelectedIndex=0;
                    Filter();RefreshList();Inspect();SetTool(0);
                    Say(L.T("Choose an asset to place it, or use the terrain tools above the map."));
                } catch(Exception error){Say(error.Message);}
                finally {WaitForTask(false);}
            }
            static bool Different(MapObject a,MapObject b){
                return a.x!=b.x||a.y!=b.y||a.z!=b.z||a.angle!=b.angle||a.scale!=b.scale||a.label!=b.label;
            }
            async Task SaveFile(string destination,string name,string slug,string category){
                var d=plan.Data;string folder=Stage();
                var live=new HashSet<MapObject>(d.points);
                var edits=new {name=name,slug=slug,category=category,digest=d.digest,
                    adds=d.points.Where(plan.IsAdded).ToArray(),
                    moves=d.points.Where(o=>!plan.IsAdded(o)&&Different(o,plan.Initial[o])).ToArray(),
                    removed=plan.Initial.Keys.Where(o=>!live.Contains(o)).Select(o=>o.id).ToArray()};
                File.WriteAllText(Path.Combine(folder,"edits.json"),json.Serialize(edits),new UTF8Encoding(false));
                if(category==null){
                    if(plan.Painted)File.WriteAllBytes(Path.Combine(folder,"surface.bin"),plan.surfaces);
                    if(plan.ModifiedGround){
                        byte[] raw=new byte[plan.Heights.Length*4];Buffer.BlockCopy(plan.Heights,0,raw,0,raw.Length);
                        File.WriteAllBytes(Path.Combine(folder,"edited.bin"),raw);
                    }
                    plan.Thumbnail(Path.Combine(folder,"preview.png"));
                }
                await Task.Run(()=>backend.CallBuilder("--author","map-studio","--stock",stock,"--folder",folder,"--output",destination,"--",source));
                if(category==null){saved=plan.Revision;RefreshList();}
            }
            async Task Export(bool pack){
                if(plan.Data==null||busy)return;
                var groups=plan.Data.points.Where(plan.IsAdded).GroupBy(o=>o.kind).ToArray();
                if(pack&&generated){Say(L.T("Export your new map and reopen it first so the pack can target its permanent ID."));return;}
                if(pack&&!groups.Any()){Say(L.T("Place a new asset first. A placement pack contains only additions to the source map."));return;}
                using(var form=new Form {Text=pack?L.T("Export placements"):L.T("Export worksite"),BackColor=Sidebar,ForeColor=Ink,
                    Font=Font,StartPosition=FormStartPosition.CenterParent,ClientSize=new Size(531,389),
                    FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false}){
                    var name=new TextBox();var slug=new TextBox();
                    FieldAt(form,pack?L.T("Pack name"):L.T("Map name"),name,21,21,487);FieldAt(form,pack?L.T("Mod ID"):L.T("Map ID"),slug,21,90,487);
                    name.Text=pack?L.T("Worksite additions"):generated?initialName:plan.Data.slug=="starter-worksite"?L.T("New worksite"):plan.Data.name+L.T(" edit");
                    string proposed=Regex.Replace((initialName??"").ToLowerInvariant(),"[^a-z0-9]+","-").Trim('-');
                    if(proposed.Length==0)proposed="new-worksite";
                    slug.Text=pack?"worksite-additions":generated?proposed.Substring(0,Math.Min(64,proposed.Length)):plan.Data.slug=="starter-worksite"?"new-worksite":
                        plan.Data.slug.Substring(0,Math.Min(57,plan.Data.slug.Length))+"-edit";
                    var combo=Selector(L.T("Placement group"),groups.Select(g=>L.T(g.Key)+"   ·   "+g.Count()).DefaultIfEmpty(L.T("Map")).ToArray());
                    if(pack)Put(form,combo,21,162,486,37);
                    var details=TextLabel(pack?L.T("Only this group of new objects is exported. Target map is ")+plan.Data.slug+L.T(". Ground edits and moved objects require a full map."):
                        L.T("Exports a new map with all objects and terrain. Use a unique ID to keep it separate in the launcher."),10,Fade);
                    details.MaximumSize=new Size(483,95);Put(form,details,21,214,480,92);
                    var build=Action(L.T("Export file"),true);var add=Action(L.T("Export and import"));
                    Put(form,build,21,330,160,40);Put(form,add,204,330,212,40);
                    bool import=false;
                    Action<bool> choose=flag=>{
                        if(!Regex.IsMatch(slug.Text,@"\A[a-z0-9][a-z0-9_-]{0,63}\z")||name.Text.Trim().Length==0||
                            (!pack&&(slug.Text=="main-map"||slug.Text=="main-map-v2"||slug.Text==plan.Data.slug))){
                            details.ForeColor=Gold;details.Text=L.T("Enter a name and a new ID of up to 64 lower-case letters, digits, underscores or hyphens.");return;
                        }
                        import=flag;form.DialogResult=DialogResult.OK;
                    };
                    build.Click+=delegate {choose(false);};add.Click+=delegate {choose(true);};
                    if(form.ShowDialog(this)!=DialogResult.OK)return;
                    var extension=pack?".gwsmod":Extension;
                    using(var save=new SaveFileDialog {Filter="Groundwork|*"+extension,FileName=slug.Text+extension,
                        DefaultExt=extension.Substring(1),OverwritePrompt=false}){
                        if(save.ShowDialog(this)!=DialogResult.OK)return;
                        if(File.Exists(save.FileName)){Say(L.T("Choose a new filename. Existing files are preserved."));return;}
                        WaitForTask(true);Say(L.T("Building and validating the export…"));
                        try{
                            await SaveFile(save.FileName,name.Text.Trim(),slug.Text,pack?groups[combo.SelectedIndex].Key:null);
                            Say(L.T("Validated and saved ")+save.FileName);
                            if(import && ImportMap!=null) {
                                await ImportMap(save.FileName);
                                Say(L.T("Export saved. Check the launcher library for the import result."));
                            }
                        }catch(Exception error){Say(error.Message);}
                        finally{WaitForTask(false);}

                    }
                }
            }
        }
    }
}
