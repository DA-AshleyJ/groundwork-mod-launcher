using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        async Task VehicleStudio(string failed) {
            using (var editor = new StudioWindow(store, failed, settings.Game)) {
                editor.ImportMap=path=>ImportFiles(new[]{path},"All mods",false);
                editor.ShowDialog(this);
                if (editor.Other) await BuildAndImportMod();
                if (editor.ImportPath != null) {
                    try { await ImportFiles(new[] {editor.ImportPath}, "Vehicles", false); }
                    finally {
                        File.Delete(editor.ImportPath);
                        Directory.Delete(Path.GetDirectoryName(editor.ImportPath));
                    }
                }
            }
        }

        sealed class StudioSource {
            public string name {get;set;}
            public string id {get;set;}
            public string runtime {get;set;}
            public string fingerprint {get;set;}
            public string image {get;set;}
            public string cloud {get;set;}
            public string rig {get;set;}
            public string[] names {get;set;}
            public string[] reserved {get;set;}
            public string[] notes {get;set;}
            public Dictionary<string,string[]> parts {get;set;}
            public Dictionary<string,string[]> dealers {get;set;}
            public Dictionary<string,string> listing {get;set;}
        }

        sealed partial class StudioWindow : Form {
            readonly Store backend;
            readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 16777216 };
            sealed class Pages : Panel {
                int index;
                public event EventHandler SelectedIndexChanged;
                public int SelectedIndex {
                    get {return index;}
                    set {
                        if(value==index || value<0 || value>=Controls.Count) return;
                        Controls[index].Visible=false;
                        index=value; Controls[index].Visible=true;
                        if(SelectedIndexChanged!=null) SelectedIndexChanged(this,EventArgs.Empty);
                    }
                }
            }
            readonly Pages steps = new Pages { Dock=DockStyle.Fill };
            readonly Panel rail = new Panel { Dock=DockStyle.Left, Width=220, BackColor=Sidebar };
            readonly List<Button> links = new List<Button>();
            readonly Panel viewer = new Panel { BackColor=Color.FromArgb(17,20,24) };
            readonly Label heading=TextLabel("",20,Ink,FontStyle.Bold);
            readonly Label current=TextLabel("",10,Fade);
            readonly Label picked=TextLabel("",9,Gold);
            StudioViewport modelView;
            readonly Panel viewTools=new Panel {BackColor=Sidebar};
            readonly LauncherSelector renderMode=Selector(L.T("Display mode"),L.T("Solid"),L.T("Wireframe"),L.T("Solid + wire"),L.T("Points"));
            readonly LauncherSelector camera=Selector(L.T("Camera"),L.T("3/4 view"),L.T("Front"),L.T("Side"),L.T("Top"),L.T("Perspective"));
            readonly LauncherSelector background=Selector(L.T("Background"),L.T("Graphite"),L.T("Slate"),L.T("Light"));
            readonly Button gridToggle=Action(L.T("Grid")), isolate=Action(L.T("Isolate")),fit=Action(L.T("Fit")), enlarge=Action(L.T("Expand"));
            readonly Panel reviewList=new Panel {AutoScroll=true,BackColor=BaseColor};
            readonly Label reviewHeading=TextLabel(L.T("Package review"),15,Ink,FontStyle.Bold);
            readonly Label reviewHint=TextLabel(L.T("Drop a GLB, vehicle ZIP or saved draft here.\nYour original stays untouched."),11,Fade);
            string lastCheck="",reviewKey="";
            bool passed;
            int reviewY;
            void ReviewLine(string text,Color colour,float size=10,bool bold=false,int link=-1) {
                var label=TextLabel(text,size,colour,bold?FontStyle.Bold:FontStyle.Regular);
                label.UseMnemonic=false;
                label.MaximumSize=new Size(371,0);
                if(link>=0) {
                    label.Cursor=Cursors.Hand;
                    label.Click+=delegate {steps.SelectedIndex=link;};
                    label.MouseEnter+=delegate {label.ForeColor=Gold;};
                    label.MouseLeave+=delegate {label.ForeColor=colour;};
                }
                Place(reviewList,label,0,reviewY,370,22);
                reviewY+=label.GetPreferredSize(new Size(371,0)).Height+(bold?5:10);
            }
            void PackageReview() {
                if(project==null || (steps.SelectedIndex!=0 && steps.SelectedIndex!=4))return;
                string[] required;
                bool supported=project.parts.TryGetValue(runtime.Text,out required);
                bool tower=runtime.Text=="low-loader" && project.names.Contains("Mast_Base");
                string[] absent=supported?required.Except(Names()).ToArray():new string[0];
                bool local=runtime.Text=="wl19" && !project.reserved.Contains(id.Text.Trim());
                string[] bindings;
                bool namedOffer=project.dealers.TryGetValue(id.Text.Trim(),out bindings) && bindings.Contains(runtime.Text);
                bool stock=runtime.Text.StartsWith("stock-") && !namedOffer;
                bool rigMissing=(runtime.Text=="tt64-tractor" || runtime.Text=="dr64-crane" || id.Text=="volvo-ec950el") && String.IsNullOrWhiteSpace(rig.Text);
                bool needsImage=art.Image==null && (namedOffer && runtime.Text.StartsWith("stock-")||local||runtime.Text=="tt64-tractor"||runtime.Text=="dr64-crane"||runtime.Text=="ex76-excavator");
                bool needsText=local && (title.Text.Trim()==""||description.Text.Trim()=="");
                bool clearText=stock && (title.Text.Trim()!=""||description.Text.Trim()!="");
                var parent=steps.Controls[steps.SelectedIndex];
                int y=steps.SelectedIndex==0?55:2;
                if(reviewList.Parent!=parent) {
                    Place(parent,reviewHeading,2,y,388,32);
                    Place(parent,reviewList,2,y+38,397,steps.SelectedIndex==0?349:340);
                }
                string key=String.Join("|",new[]{source.Text,runtime.Text,id.Text,title.Text,description.Text,
                    lastCheck,String.Join(",",absent),rigMissing.ToString(),needsImage.ToString(),steps.SelectedIndex.ToString()});
                if(key==reviewKey)return;
                reviewKey=key;
                reviewHeading.Text=L.T("Package review");
                reviewList.SuspendLayout();
                while(reviewList.Controls.Count>0)reviewList.Controls[0].Dispose();
                reviewList.AutoScrollPosition=Point.Empty;reviewY=0;
                if(!supported) {
                    ReviewLine(tower?L.T("Blocked   ·   The tower needs its own trailer"):L.T("Blocked   ·   Unsupported vehicle type"),Gold,12,true);
                    ReviewLine(tower?L.T("The stock low loader has six wheels, a gooseneck and a ramp. This model has two wheels, stabilisers and a telescopic mast. Renaming parts won’t make them work."):
                        L.T("The launcher cannot put this vehicle type in the shop yet."),Ink);
                    ReviewLine(L.T("What needs to happen"),Ink,11,true);
                    ReviewLine(tower?L.T("1.   Save a draft to keep your repairs.\n2.   The launcher needs support for towing, deploying the legs and raising the mast before you can buy it."):L.T("Save a draft. The launcher needs support for this vehicle before you can import it."),Fade);
                } else {
                    int tasks=0;
                    Action<string,int> todo=(message,page)=>{
                        tasks++;
                        ReviewLine(tasks+".   "+message+"   ›",Gold,10,true,page);
                    };
                    if(String.IsNullOrWhiteSpace(name.Text)||String.IsNullOrWhiteSpace(id.Text))todo(L.T("Enter the library name and stable ID"),1);
                    if(needsImage)todo(L.T("Choose a PNG for the shop"),1);
                    if(needsText)todo(L.T("Add a title and description for the local loader slot"),1);
                    if(clearText)todo(L.T("Clear the title and description to keep the stock listing"),1);
                    if(absent.Length>0) {
                        todo(L.T("Auto-match ")+absent.Length+L.T(" missing model nodes"),2);
                        ReviewLine(String.Join(", ",absent.Take(5))+(absent.Length>5?" …":""),Fade);
                    }
                    if(rigMissing)todo(L.T("Load the vehicle rig"),3);
                    if(stock && !String.IsNullOrWhiteSpace(rig.Text))todo(L.T("Save a draft, then clear the custom rig for a stock replacement"),3);
                    if(lastCheck.Length>0)ReviewLine(lastCheck,passed?Green:Gold,11,true);
                    else if(tasks==0) {
                        ReviewLine(L.T("Ready for package checks"),Green,12,true);
                        ReviewLine(L.T("All required node names are present. Run checks to verify the model, rig and files together."),Ink,10,false,4);
                    }
                    if(local)ReviewLine(L.T("Enable only one loader. Disable the Dunfell before starting this fleet."),Fade);
                    if(!install.Enabled && !local)ReviewLine(L.T("Export only. This ID and vehicle type have no matching shop slot."),Gold);
                }
                var repairs=project.notes.Where(line=>line.StartsWith("Remove ")||line.StartsWith("Rename ")||
                    line.StartsWith("Match ")||line.StartsWith("Resize ")).ToList();
                if(repairs.Count>0) {
                    ReviewLine(L.T("Studio fixes these on save"),Ink,11,true);
                    ReviewLine(String.Join("\n",repairs.Select(x=>"•   "+ReviewNote(x))),Fade,9.5f);
                }
                foreach(var line in project.notes.Where(x=>x.StartsWith("All ")||x.StartsWith("Missing rig")||
                        x.StartsWith("Point preview")||x.StartsWith("3D preview")))
                    ReviewLine(ReviewNote(line),line.StartsWith("All ")?Green:Gold,10,true);
                reviewList.ResumeLayout();
            }
            static string ReviewNote(string line) {
                // The runtime returns English diagnostics. Match only its known
                // templates, retaining paths, numbers and mesh names verbatim.
                foreach (var template in new[] {
                    "Rename {0} to {1}", "Remove enclosing folder {0}", "Match rig and manifest to {0}",
                    "Resize {0} artwork for the shop", "Missing rig nodes: {0}", "All {0} required rig nodes found"
                }) {
                    string pattern = "^" + System.Text.RegularExpressions.Regex.Escape(template)
                        .Replace(@"\{0}", "(.+)").Replace(@"\{1}", "(.+)") + "$";
                    var match = System.Text.RegularExpressions.Regex.Match(line, pattern);
                    if (match.Success) return String.Format(L.T(template), match.Groups[1].Value, match.Groups[2].Value);
                }
                return L.T(line);
            }
            void ViewTools() {
                Place(rail,viewTools,10,378,200,274);
                Caption(viewTools,L.T("MODEL VIEW"),15,0);
                int y=27;
                foreach(var box in new[]{renderMode,camera,background}) {
                    box.Dock=DockStyle.None;
                    Place(viewTools,box,6,y,188,38);
                    y+=45;
                }
                foreach(Button button in new[]{gridToggle,isolate,fit,enlarge}){
                    button.AutoSize=false;button.Padding=Padding.Empty;
                }
                Place(viewTools,gridToggle,6,167,89,34); Place(viewTools,isolate,104,167,90,34);
                Place(viewTools,fit,6,209,89,34); Place(viewTools,enlarge,104,209,90,34);
                renderMode.SelectedIndexChanged+=delegate {
                    if(modelView==null)return;
                    modelView.Mode=renderMode.SelectedIndex;modelView.Invalidate();
                };
                camera.SelectedIndexChanged+=delegate {if(modelView!=null)modelView.Camera(camera.SelectedIndex);};
                background.SelectedIndexChanged+=delegate {
                    if(modelView==null)return;
                    modelView.Background=background.SelectedIndex;
                    viewer.BackColor=new[]{Color.FromArgb(16,20,25),Color.FromArgb(47,61,77),Color.FromArgb(231,235,238)}[background.SelectedIndex];
                    modelView.Invalidate();
                };
                gridToggle.Click+=delegate {if(modelView!=null){modelView.Grid=!modelView.Grid;modelView.Invalidate();ViewState();}};
                isolate.Click+=delegate {
                    if(modelView==null)return;
                    if(modelView.SelectedNode<0){status.Text=L.T("Pick a visible part or choose a node in the list.");return;}
                    modelView.Isolate=!modelView.Isolate; modelView.Fit();ViewState();
                    status.Text=modelView.Isolate ? L.T("Showing only the selected part.") :
                        L.T("Showing the whole model. Right-drag to pan, scroll to zoom.");
                };
                fit.Click+=delegate {if(modelView!=null)modelView.Fit();};
                enlarge.Click+=delegate {
                    if(modelView==null)return;
                    using(var window=new Form {Text=L.T("Model view   /   ")+name.Text,BackColor=BaseColor,ForeColor=Ink,
                            ClientSize=new Size(1100,730),StartPosition=FormStartPosition.CenterParent,
                            MinimumSize=new Size(700,490),Icon=Icon}) {
                        var controls=new Panel {Dock=DockStyle.Left,BackColor=Sidebar,Width=218};
                        var close=Action(L.T("Return to studio"));
                        Place(controls,close,16,305,182,39);
                        close.Click+=delegate {window.Close();};
                        var caption=TextLabel(L.T("Drag to orbit   ·   Right-drag to pan   ·   Scroll to zoom"),10,Fade);
                        caption.Dock=DockStyle.Bottom;caption.Padding=new Padding(12);
                        window.Controls.Add(modelView);window.Controls.Add(caption);window.Controls.Add(controls);
                        Place(controls,viewTools,9,15,200,274);
                        enlarge.Visible=false;
                        Action<int> show=i=>caption.Text=L.T("Selected    ")+Convert.ToString(grid.Rows[i].Cells[1].Value);
                        modelView.Picked+=show;
                        try { window.ShowDialog(this); }
                        finally {
                            modelView.Picked-=show; viewer.Controls.Add(modelView);
                            Place(rail,viewTools,10,378,200,274);enlarge.Visible=true;
                        }
                    }
                };
            }
            void ViewState() {
                viewTools.Visible=modelView!=null && (steps.SelectedIndex==0||steps.SelectedIndex==2||steps.SelectedIndex==4);
                if(modelView==null)return;
                gridToggle.ForeColor=modelView.Grid?Gold:Ink;
                isolate.ForeColor=modelView.Isolate?Gold:Ink;
                isolate.Text=modelView.Isolate?L.T("Show all"):L.T("Isolate");
                renderMode.Enabled=modelView.HasFaces;
            }
            readonly TextBox source = Field(), name = Field(), id = Field(), title = Field(), description = Field();
            readonly TextBox rig = Field(), status = Field(), missing = Field();
            readonly ComboBox runtime = Selector(L.T("Vehicle runtime"), "wl19");
            readonly DataGridView grid = new DataGridView();
            readonly PictureBox art = new PictureBox { SizeMode = PictureBoxSizeMode.Zoom, BackColor = BaseColor };
            readonly Label dealer = TextLabel("",10,Gold);
            readonly Button next = Action(L.T("Next"),true), draft = Action(L.T("Save draft")), export = Action(L.T("Export package")), install = Action(L.T("Build and import"),true);
            readonly Button browse = Action(L.T("Open vehicle…"),true), other = Action(L.T("Maps and tools…"));
            StudioSource project;
            string imagePath;
            bool working;
            public bool Other;
            public string ImportPath;
            public Func<string,Task> ImportMap;

            static TextBox Field() {
                return new TextBox { BackColor = PanelColor, ForeColor = Ink, BorderStyle = BorderStyle.FixedSingle };
            }
            static void Place(Control parent, Control item, int x, int y, int width, int height) {
                item.SetBounds(x,y,width,height);
                parent.Controls.Add(item);
            }
            static void Caption(Control parent,string text,int x,int y) {
                Place(parent,TextLabel(text,10,Fade),x,y,320,23);
            }
            static void Multi(TextBox field, bool readOnly) {
                field.Multiline = true; field.ReadOnly = readOnly; field.ScrollBars = ScrollBars.Vertical;
                if(readOnly) field.TabStop=false;
            }
            Panel Page(string text,string glyph) {
                int index=links.Count;
                var page=new Panel {Dock=DockStyle.Fill,AutoScroll=true,Visible=index==0,BackColor=BaseColor};
                steps.Controls.Add(page);
                var link=RailButton(text,glyph,delegate {steps.SelectedIndex=index;});
                link.Dock=DockStyle.None;
                Place(rail,link,12,115+index*50,196,44);
                links.Add(link);
                return page;
            }
            static void EditField(Control page,TextBox editor,int x,int y,int width,int height=39) {
                var frame=InputFrame(editor,height);
                frame.Dock=DockStyle.None;
                Place(page,frame,x,y,width,height);
            }
            static void Readout(Control page,TextBox text,int x,int y,int width,int height) {
                Multi(text,true); text.BorderStyle=BorderStyle.None; text.BackColor=page.BackColor;
                text.ForeColor=Fade; text.ScrollBars=ScrollBars.None;
                Place(page,text,x,y,width,height);
            }
            void LoadView(string points) {
                if(modelView!=null) { modelView.Dispose(); modelView=null; }
                if(String.IsNullOrEmpty(points)) return;
                modelView=new StudioViewport(Convert.FromBase64String(points));
                renderMode.SelectedIndex=modelView.HasFaces?0:3;
                camera.SelectedIndex=0;
                modelView.Background=background.SelectedIndex;
                modelView.Picked+=delegate(int i) {
                    if(i<0 || i>=grid.Rows.Count) return;
                    grid.CurrentCell=grid.Rows[i].Cells[1];
                    picked.Text=L.T("Selected    ")+Convert.ToString(grid.Rows[i].Cells[1].Value);
                };
                viewer.Controls.Add(modelView);
                modelView.BringToFront();
                ViewState();
            }
            static string Pick(IWin32Window owner, string filter) {
                using (var picker = new OpenFileDialog { Filter = filter, CheckFileExists = true })
                    return picker.ShowDialog(owner) == DialogResult.OK ? picker.FileName : null;
            }
            public StudioWindow(Store store, string failed, string game) {
                backend = store;
                Text = L.T("Groundwork   /   Mod studio");
                BackColor = Sidebar; ForeColor = Ink; Font = new Font("Segoe UI",10);
                StartPosition = FormStartPosition.CenterParent;
                Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
                BackColor=BaseColor;
                ClientSize = new Size(1090,664); MinimumSize = new Size(880,570);
                var body=new Panel {Dock=DockStyle.Fill,Padding=new Padding(28,0,18,0)};
                var header=new Panel {Dock=DockStyle.Top,Height=96};
                var bottom=new Panel {Dock=DockStyle.Bottom,Height=114};
                Controls.Add(body); Controls.Add(rail);
                body.Controls.Add(steps); body.Controls.Add(header); body.Controls.Add(bottom);
                var brand=Brand(); brand.Dock=DockStyle.None; Place(rail,brand,10,17,206,58);
                Caption(rail,L.T("MOD STUDIO"),25,87);
                Place(header,heading,0,16,790,40);
                heading.MaximumSize=new Size(591,43);
                var maps=Command(L.T("Map editor"),"\uE707",true);
                Place(header,maps,638,20,155,39);maps.BringToFront();
                maps.Anchor=AnchorStyles.Top|AnchorStyles.Right;
                maps.Click+=delegate {
                    if(working)return;
                    using(var editor=new MapStudio(backend,game)) {
                        editor.ImportMap=ImportMap;
                        editor.ShowDialog(this);
                    }
                };
                current.AutoSize=false; current.AutoEllipsis=true;
                Place(header,current,3,60,785,26);
                Readout(bottom,status,2,5,788,44);
                status.ForeColor=Gold;
                status.Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right;
                var bar=new FlowLayoutPanel {Dock=DockStyle.Bottom,Height=59,AutoScroll=true,WrapContents=false,
                    FlowDirection=FlowDirection.RightToLeft};
                bottom.Controls.Add(bar);
                var back=Action(L.T("Back")); back.BackColor=BaseColor;
                draft.BackColor=BaseColor;
                bar.Controls.AddRange(new Control[] {install,next,export,draft,back});
                foreach(Button button in bar.Controls) button.MinimumSize=new Size(92,38);
                var start=Page(L.T("Source"),"\uE8B7");
                Place(start,browse,2,9,178,40);
                other.Text=L.T("Classic builder…"); other.BackColor=Sidebar;
                Place(start,other,175,9,170,40); other.BackColor=BaseColor;
                rail.AutoScroll=true; ViewTools();
                reviewHint.MaximumSize=new Size(388,83);
                Place(start,reviewHint,3,77,384,76);
                source.ReadOnly=true; source.Visible=false; start.Controls.Add(source);
                viewer.Paint+=delegate(object sender, PaintEventArgs e) {
                    if(modelView==null) TextRenderer.DrawText(e.Graphics,L.T("3D model preview"),Font,viewer.ClientRectangle,Fade,
                        TextFormatFlags.VerticalCenter|TextFormatFlags.HorizontalCenter);
                };
                Round(viewer,16);
                viewer.Padding=new Padding(10);
                picked.MaximumSize=new Size(360,26);
                var shop=Page(L.T("Shop listing"),"\uE719");
                Caption(shop,L.T("Library name"),2,4); EditField(shop,name,2,28,412);
                Caption(shop,L.T("Stable mod ID"),2,84); EditField(shop,id,2,108,412);
                Caption(shop,L.T("Vehicle runtime"),2,164); runtime.Dock=DockStyle.None; Place(shop,runtime,2,188,412,40);
                Caption(shop,L.T("Shop title"),2,242); EditField(shop,title,2,266,412);
                Caption(shop,L.T("Shop description"),2,322); Multi(description,false); description.ScrollBars=ScrollBars.None;
                EditField(shop,description,2,346,412,84);
                Caption(shop,L.T("Dealer artwork"),448,4);
                Place(shop,art,448,28,350,198); Round(art,13);
                var chooseArt=Action(L.T("Choose PNG…"));
                Place(shop,chooseArt,448,242,180,36);
                dealer.MaximumSize=new Size(350,125); Place(shop,dealer,448,301,350,120);
                var parts=Page(L.T("Model nodes"),"\uE809");
                grid.BorderStyle=BorderStyle.None; grid.CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal;
                grid.ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None;
                grid.EnableHeadersVisualStyles=false; grid.ColumnHeadersDefaultCellStyle.BackColor=PanelColor;
                grid.ColumnHeadersDefaultCellStyle.ForeColor=Fade; grid.ColumnHeadersHeight=36;
                grid.RowTemplate.Height=30;
                grid.SelectionMode=DataGridViewSelectionMode.FullRowSelect;
                grid.MultiSelect=false;
                grid.CurrentCellChanged+=delegate {
                    if(modelView!=null && grid.CurrentCell!=null && steps.SelectedIndex==2) {
                        modelView.SelectedNode=grid.CurrentCell.RowIndex;
                        picked.Text=L.T("Selected    ")+Convert.ToString(grid.CurrentRow.Cells[1].Value);
                    }
                };
                grid.AllowUserToAddRows = grid.AllowUserToDeleteRows = grid.RowHeadersVisible = false;
                grid.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill;
                grid.BackgroundColor = BaseColor; grid.GridColor = Line;
                grid.DefaultCellStyle.BackColor = PanelColor; grid.DefaultCellStyle.ForeColor = Ink;
                grid.DefaultCellStyle.SelectionBackColor = Selection;
                grid.DefaultCellStyle.SelectionForeColor = Gold;
                grid.Columns.Add("original",L.T("Original node")); grid.Columns.Add("target",L.T("Export as"));
                grid.Columns[0].ReadOnly=true;
                foreach(DataGridViewColumn col in grid.Columns) col.SortMode=DataGridViewColumnSortMode.NotSortable;
                Place(parts,grid,2,4,425,298);
                Readout(parts,missing,4,315,423,77);
                var match=Action(L.T("Auto-match nodes…"),true);
                Place(parts,match,2,405,198,38);
                Place(parts,undoMatch,205,405,173,38);
                undoMatch.Click+=delegate { UndoMatch(); };
                var bindings=Page(L.T("Rig"),"\uE90F");
                var load=Action(L.T("Load rig…"));
                Place(bindings,load,2,5,126,34);
                var generate=Action(L.T("Start from TT-64"));
                Place(bindings,generate,148,5,176,34);
                Caption(bindings,L.T("Use RON for TT-64 and JSON for DR-64."),362,12);
                generate.Click += delegate {
                    if(runtime.Text!="tt64-tractor" || rig.TextLength!=0) {
                        status.Text=L.T("Select the TT-64 runtime with an empty rig first."); return;
                    }
                    try {
                        string stock=Path.Combine(game,"assets","rigs","tt-64.rig.ron");
                        rig.Text=File.ReadAllText(stock).Replace("\r\n","\n").Replace("\n","\r\n");
                        status.Text=L.T("Stock measurements loaded. Fit the camera, fifth wheel and collision boxes to your model.");
                    } catch(Exception error) { status.Text=error.Message; }
                };
                Multi(rig,false); rig.WordWrap=false; rig.ScrollBars=ScrollBars.Both;
                rig.Font = new Font("Consolas",10);
                EditField(bindings,rig,2,59,796,375);
                var review=Page(L.T("Check and build"),"\uE73E");
                var check=Action(L.T("Run checks"),true); Place(review,check,2,391,171,37);
                Action refresh = delegate {
                    int index=steps.SelectedIndex;
                    ViewState();
                    for(int i=0;i<links.Count;i++) {
                        links[i].Enabled=i==0 || project!=null;
                        links[i].BackColor=i==index ? Line : Sidebar;
                        links[i].ForeColor=i==index ? Gold : Ink;
                    }
                    heading.Text=index==0 ? (project==null ? L.T("Create or repair a vehicle") : project.name) : links[index].Text;
                    current.Text=index==0 ? (project==null ? L.T("Start with a model or an existing package.") :
                        Path.GetFileName(source.Text)+"    ·    "+project.names.Length+L.T(" nodes    ·    ")+project.runtime)
                        : new[]{"",L.T("Set the name, artwork and dealer details."),L.T("Select a part in the view or edit its name in the right column."),
                            L.T("Check the attachment points and measurements against your model."),L.T("Review the model and listing before building a copy.")}[index];
                    if(index==0 || index==2 || index==4) {
                        var page=steps.Controls[index];
                        int left=index==2 ? 449 : 420;
                        if(viewer.Parent!=page) {
                            Place(page,viewer,left,4,804-left,366);
                            Place(page,picked,left,388,350,30);
                        }
                        picked.Text=modelView==null ? "" : modelView.SelectedNode>=0 ?
                            L.T("Selected    ")+Convert.ToString(grid.Rows[modelView.SelectedNode].Cells[1].Value) :
                            L.T("Drag to rotate   ·   Scroll to zoom   ·   Click a part");
                    }
                    next.Text=new[]{L.T("Shop listing  ›"),L.T("Model nodes  ›"),L.T("Rig  ›"),L.T("Check and build  ›"),L.T("Next")}[index];
                    back.Enabled=index>0; next.Visible=index<4; next.Enabled=project!=null;
                    draft.Enabled=project!=null;
                    export.Visible=install.Visible=index==4;
                    if(project==null) return;
                    generate.Enabled=runtime.Text=="tt64-tractor";
                    bool supported=project.parts.ContainsKey(runtime.Text);
                    string[] choices;
                    bool eligible=project.dealers.TryGetValue(id.Text.Trim(),out choices) && choices.Contains(runtime.Text);
                    dealer.Text=eligible ? L.T("Steam 0.1.4.10   /   Existing dealer slot. Keep this ID for saved vehicles.")
                        : L.T("The shop cannot list this combination of vehicle type and mod ID.");
                    if(!supported)dealer.Text=L.T("You can save these details in a draft. The game cannot sell this vehicle yet.");
                    if(runtime.Text=="wl19" && !project.reserved.Contains(id.Text.Trim())) {
                        eligible=art.Image!=null && title.Text.Trim()!="" && description.Text.Trim()!="";
                        dealer.Text=eligible ? L.T("Local WL-19 slot. Enable only this loader, with the Dunfell disabled.") :
                            L.T("Add a title, description and PNG to use the local WL-19 slot. One loader per fleet.");
                    }
                    if(runtime.Text.StartsWith("stock-") && !eligible) {
                        eligible=true;
                        dealer.Text=L.T("Replaces the stock model. Its shop listing, physics and rig stay unchanged. Leave both shop fields blank.");
                    }
                    install.Enabled=supported && eligible;
                    export.Enabled=check.Enabled=supported;
                    install.Visible=index==4 && supported && eligible;
                    export.Visible=index==4 && supported;
                    check.Visible=supported;
                    reviewHint.Visible=false;
                    draft.BackColor=supported?BaseColor:Gold;
                    draft.ForeColor=supported?Ink:BaseColor;
                    next.BackColor=supported?Gold:Line;
                    next.ForeColor=supported?BaseColor:Ink;
                    PackageReview();
                };
                steps.SelectedIndexChanged += delegate {
                    UpdateNodes(); refresh();
                    if(modelView!=null && steps.SelectedIndex==2 && grid.CurrentRow!=null) {
                        modelView.SelectedNode=grid.CurrentRow.Index;
                        picked.Text=L.T("Selected    ")+Convert.ToString(grid.CurrentRow.Cells[1].Value);
                    }
                };
                AllowDrop=true;
                DragEnter += delegate(object sender, DragEventArgs e) {
                    if(!working && project==null && e.Data.GetDataPresent(DataFormats.FileDrop))
                        e.Effect=DragDropEffects.Copy;
                };
                DragDrop += async delegate(object sender, DragEventArgs e) {
                    var paths=e.Data.GetData(DataFormats.FileDrop) as string[];
                    if(!working && project==null && paths!=null && paths.Length==1) { await OpenSource(paths[0]); refresh(); }
                };
                runtime.SelectedIndexChanged += delegate { ClearMatches(); UpdateNodes(); refresh(); };
                id.TextChanged += delegate { refresh(); };
                title.TextChanged += delegate { refresh(); };
                description.TextChanged += delegate { refresh(); };
                EventHandler invalidateCheck=delegate {passed=false;lastCheck=reviewKey="";};
                foreach(Control input in new Control[]{name,id,title,description,runtime,rig})input.TextChanged+=invalidateCheck;
                grid.CellValueChanged+=delegate {passed=false;lastCheck=reviewKey="";};
                grid.CellEndEdit += delegate {
                    UpdateNodes();
                    if(grid.CurrentRow!=null) picked.Text=L.T("Selected    ")+Convert.ToString(grid.CurrentRow.Cells[1].Value);
                };
                back.Click += delegate { if(steps.SelectedIndex>0) steps.SelectedIndex--; };
                next.Click += delegate { if(steps.SelectedIndex<4) steps.SelectedIndex++; };
                other.Click += delegate { Other=true; Close(); };
                browse.Click += async delegate {
                    var file=Pick(this,L.T("Vehicles and models|*.glb;*.gwsvehicle;*.zip;*.gwsdraft"));
                    if(file!=null) { await OpenSource(file); refresh(); }
                };
                chooseArt.Click += delegate {
                    var file=Pick(this,L.T("Shop artwork|*.png"));
                    if(file==null) return;
                    try {
                        if(new FileInfo(file).Length>16000000) throw new IOException(L.T("Choose a PNG below 16 MB."));
                        Preview(File.ReadAllBytes(file)); imagePath=file; passed=false;lastCheck=reviewKey="";refresh();
                    } catch(Exception error) { status.Text=error.Message; }
                };
                load.Click += delegate {
                    var file=Pick(this,L.T("Vehicle rig|*.ron;*.json"));
                    if(file==null) return;
                    try {
                        if(new FileInfo(file).Length>65536) throw new IOException(L.T("Choose a rig below 64 KiB."));
                        rig.Text=File.ReadAllText(file);
                    } catch(Exception error) { status.Text=error.Message; }
                };
                match.Click += delegate { MatchNodes(); };
                check.Click += async delegate { await Build("check"); };
                draft.Click += async delegate { await Build("draft"); };
                export.Click += async delegate { await Build("export"); };
                install.Click += async delegate { await Build("import"); };
                FormClosing += delegate(object sender,FormClosingEventArgs e) { e.Cancel=working; };
                FormClosed += delegate { if(art.Image!=null) art.Image.Dispose(); };
                Shown += async delegate { if(failed!=null) await OpenSource(failed); refresh(); };
                refresh();
            }

            void Preview(byte[] bytes) {
                Image picture=null;
                if(bytes.Length>0) using(var input=new MemoryStream(bytes))
                    using(var decoded=Image.FromStream(input,false,true)) {
                        if((long)decoded.Width*decoded.Height>16000000) throw new IOException(L.T("Image too large."));
                        picture=new Bitmap(decoded);
                    }
                if(art.Image!=null) art.Image.Dispose();
                art.Image=picture;
            }
            void WaitForBuilder(bool value) {
                working=value;
                foreach(Control control in Controls) {
                    if(control==rail) rail.Enabled=!value;
                    else foreach(Control child in control.Controls) {
                        if(child==steps) child.Enabled=!value;
                        else foreach(Control c in child.Controls) if(c is FlowLayoutPanel) c.Enabled=!value;
                    }
                }
                UseWaitCursor=value;
            }
            async Task OpenSource(string path) {
                WaitForBuilder(true); status.Text=L.T("Reading model and checking package contents…");
                try {
                    var result=await Task.Run(()=>backend.CallBuilder("--author","studio","--",path));
                    if(InvokeRequired) { Invoke(new Action(()=>DisplaySource(path,result))); return; }
                    DisplaySource(path,result);
                } catch(Exception error) { status.Text=error.Message; }
                finally {
                    if(InvokeRequired) Invoke(new Action(()=>WaitForBuilder(false)));
                    else WaitForBuilder(false);
                }
            }
            void DisplaySource(string path,string result) {
                    var data=json.Deserialize<StudioSource>(result);
                    Preview(Convert.FromBase64String(data.image)); imagePath=null;
                    project=null;
                    source.Text=path; name.Text=data.name; id.Text=data.id;
                    title.Text=data.listing==null ? "" : data.listing["title"];
                    description.Text=data.listing==null ? "" : data.listing["description"];
                    runtime.Items.Clear();
                    foreach(string key in data.parts.Keys) runtime.Items.Add(key);
                    if(!data.parts.ContainsKey(data.runtime)) runtime.Items.Add(data.runtime);
                    runtime.SelectedItem=data.runtime;
                    runtime.Enabled=data.parts.ContainsKey(data.runtime);
                    rig.Text=data.rig.Replace("\r\n","\n").Replace("\n","\r\n");
                    grid.Rows.Clear();
                    foreach(string node in data.names) grid.Rows.Add(node,node);
                    project=data; ClearMatches(); UpdateNodes();
                    passed=false; lastCheck=reviewKey="";
                    LoadView(data.cloud);
                    status.Text=data.parts.ContainsKey(data.runtime) ? L.T("Source loaded. Review the listing and model bindings.") :
                        L.T("Save a draft to keep your work. This vehicle cannot be added to the shop yet.");
            }
            string[] Names() {
                return grid.Rows.Cast<DataGridViewRow>().Select(row=>Convert.ToString(row.Cells[1].Value).Trim()).ToArray();
            }
            void UpdateNodes() {
                if(project==null) return;
                var required=Targets();
                if(required.Length==0) {missing.Text=L.T("No runtime contract or rig node list.");return;}
                var absent=required.Except(Names()).ToArray();
                missing.Text=absent.Length==0 ? L.T("All required names present. Check the model structure before export.") :
                    L.T("Missing   /   ")+String.Join(", ",absent);
            }
            async Task Build(string mode) {
                grid.EndEdit();
                string destination=null;
                if(mode=="draft" || mode=="export") {
                    string extension=mode=="draft" ? ".gwsdraft" : ".gwsvehicle";
                    using(var save=new SaveFileDialog { Filter="Groundwork|*"+extension, DefaultExt=extension.Substring(1),
                        FileName="vehicle-edit"+extension, OverwritePrompt=false }) {
                        if(save.ShowDialog(this)!=DialogResult.OK) return;
                        destination=save.FileName;
                        if(File.Exists(destination)) { status.Text=L.T("Choose a new filename. Existing files are preserved."); return; }
                    }
                }
                string folder=Path.Combine(Path.GetTempPath(),"GroundworkStudio-"+Guid.NewGuid().ToString("N"));
                string recipe=Path.Combine(folder,"recipe.json");
                string path=source.Text;
                bool done=false;
                WaitForBuilder(true); status.Text=L.T("Checking assets and rebuilding file hashes…");
                try {
                    Directory.CreateDirectory(folder);
                    File.WriteAllText(recipe,json.Serialize(new {
                        name=name.Text.Trim(),id=id.Text.Trim(),runtime=runtime.Text,names=Names(),
                        fingerprint=project.fingerprint,imagePath=imagePath,rig=rig.Text.Replace("\r\n","\n"),
                        listing=title.Text.Trim()=="" && description.Text.Trim()=="" ? null :
                            new {title=title.Text.Trim(),description=description.Text.Trim()}
                    }),new UTF8Encoding(false));
                    if(mode=="import") destination=Path.Combine(folder,"vehicle.gwsvehicle");
                    var args=new List<string>{"--author","studio","--recipe",recipe};
                    if(destination!=null) { args.Add("--output"); args.Add(destination); }
                    args.Add("--"); args.Add(path);
                    await Task.Run(()=>backend.CallBuilder(args.ToArray()));
                    if(mode!="draft") {passed=true;lastCheck=L.T("Package checks passed. Test the vehicle in a disposable save.");}
                    if(mode=="import") { ImportPath=destination; done=true; }
                    status.Text=destination==null ? L.T("Passed the package reader. Game behaviour has not been tested.") : L.T("Saved ")+destination;
                } catch(Exception error) { passed=false;status.Text=lastCheck=error.Message; }
                finally {
                    WaitForBuilder(false);PackageReview();
                    if(File.Exists(recipe)) File.Delete(recipe);
                    if(!done && Directory.Exists(folder) && !Directory.EnumerateFileSystemEntries(folder).Any()) Directory.Delete(folder);
                }
                if(done) Close();
            }
        }
    }
}
