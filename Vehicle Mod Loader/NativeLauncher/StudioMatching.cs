using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        sealed partial class StudioWindow {
            readonly Button undoMatch=Action(L.T("Undo match"));
            readonly Dictionary<int,Tuple<string,string>> previousNames=new Dictionary<int,Tuple<string,string>>();
            void ClearMatches() {
                previousNames.Clear();undoMatch.Visible=false;
            }
            void UndoMatch() {
                grid.EndEdit();
                int count=0;
                foreach(var pair in previousNames) {
                    var cell=grid.Rows[pair.Key].Cells[1];
                    if(Convert.ToString(cell.Value)==pair.Value.Item2) {
                        cell.Value=pair.Value.Item1;count++;
                    }
                }
                ClearMatches();UpdateNodes();
                status.Text=L.T("Restored ")+count+L.T(" names. Later manual edits were kept.");
            }
            string[] Targets() {
                string[] required;
                if(project.parts.TryGetValue(runtime.Text,out required))return required;
                var block=Regex.Match(rig.Text,@"\brequired_nodes\s*:\s*\[([^]]*)\]");
                return Regex.Matches(block.Groups[1].Value,"\"([^\"]+)\"")
                    .Cast<Match>().Select(m=>m.Groups[1].Value).Distinct().ToArray();
            }
            void MatchNodes() {
                grid.EndEdit();
                var required=Targets();
                if(required.Length==0) {status.Text=L.T("Choose a vehicle runtime or load a rig with required_nodes first.");return;}
                var current=Names();
                var measured=modelView==null ? new NodeBox[0] : modelView.MeasureNodes();
                using(var dialog=new Form {Text=L.T("Mod studio   /   Auto-match nodes"),Icon=Icon,
                    BackColor=BaseColor,ForeColor=Ink,Font=Font,ClientSize=new Size(1040,636),AutoScroll=true,
                    StartPosition=FormStartPosition.CenterParent,MinimizeBox=false,MaximizeBox=true}) {
                    Place(dialog,TextLabel(L.T("Match by placement"),19,Ink,FontStyle.Bold),24,15,520,39);
                    Caption(dialog,L.T("Check which way the vehicle faces. Select a row to see the part, then tick the names to apply."),26,62);
                    var facing=Selector(L.T("Front of the model"),L.T("Front   +Z"),L.T("Front   −Z"),L.T("Front   +X"),L.T("Front   −X"));
                    facing.Dock=DockStyle.None;
                    facing.SelectedIndex=PlacementMatcher.Front(measured,current,required);
                    Place(dialog,facing,26,101,160,38);
                    var use=Action(L.T("Use reference…"));
                    var reset=Action(L.T("Clear reference"));reset.Visible=false;
                    var referenceAxis=Selector(L.T("Front of reference"),L.T("Ref   +Z"),L.T("Ref   −Z"),L.T("Ref   +X"),L.T("Ref   −X"));
                    referenceAxis.Dock=DockStyle.None;referenceAxis.Visible=false;
                    Place(dialog,referenceAxis,483,101,125,38);
                    Place(dialog,use,201,102,167,36); Place(dialog,reset,347,102,130,36);
                    var label=TextLabel(L.T("Using vehicle layout"),10,Fade);
                    label.MaximumSize=new Size(392,48);label.UseMnemonic=false;Place(dialog,label,618,97,380,47);
                    var list=new DataGridView {AllowUserToAddRows=false,AllowUserToDeleteRows=false,
                        AllowUserToResizeRows=false,MultiSelect=false,RowHeadersVisible=false,BackgroundColor=Sidebar,
                        GridColor=Line,BorderStyle=BorderStyle.None,CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal,
                        ColumnHeadersBorderStyle=DataGridViewHeaderBorderStyle.None,EnableHeadersVisualStyles=false,
                        ColumnHeadersHeight=36,SelectionMode=DataGridViewSelectionMode.FullRowSelect,
                        AccessibleName=L.T("Suggested bindings")};
                    list.DefaultCellStyle.BackColor=Sidebar;list.DefaultCellStyle.ForeColor=Ink;
                    list.DefaultCellStyle.SelectionBackColor=Selection; list.DefaultCellStyle.SelectionForeColor=Gold;
                    list.ColumnHeadersDefaultCellStyle.BackColor=PanelColor;list.ColumnHeadersDefaultCellStyle.ForeColor=Fade;
                    list.RowTemplate.Height=31;
                    list.Columns.Add(new DataGridViewCheckBoxColumn {HeaderText=L.T("Use"),Width=44});
                    list.Columns.Add("from",L.T("Model part"));list.Columns.Add("to",L.T("Export as"));list.Columns.Add("source",L.T("Evidence"));
                    list.Columns[1].Width=150;list.Columns[2].Width=175;list.Columns[3].AutoSizeMode=DataGridViewAutoSizeColumnMode.Fill;
                    foreach(DataGridViewColumn col in list.Columns){col.SortMode=DataGridViewColumnSortMode.NotSortable;col.ReadOnly=col.Index!=0;}
                    Place(dialog,list,26,153,571,342);
                    var canvas=new Panel {Padding=new Padding(7),BackColor=Color.FromArgb(16,20,25)};
                    Round(canvas,13);Place(dialog,canvas,616,153,396,342);
                    var preview=modelView==null?null:new StudioViewport(Convert.FromBase64String(project.cloud));
                    if(preview!=null)canvas.Controls.Add(preview);
                    var note=TextLabel("",10,Fade);note.MaximumSize=new Size(970,60);note.UseMnemonic=false;
                    Place(dialog,note,26,507,970,58);
                    var all=Action(L.T("Select all suggestions"));
                    var cancel=Action(L.T("Cancel"));var apply=Action(L.T("Apply selected"),true);
                    cancel.DialogResult=DialogResult.Cancel;dialog.CancelButton=cancel;
                    Place(dialog,all,26,578,214,38);Place(dialog,cancel,738,578,92,38);Place(dialog,apply,852,578,160,38);
                    NodeBox[] reference=null;
                    string[] labels=null;
                    bool loading=false,changing=false,approximate=false;
                    Action update=delegate {
                        if(changing)return;
                        var rows=list.Rows.Cast<DataGridViewRow>().Where(row=>row.Tag!=null).ToArray();
                        int selected=rows.Count(row=>Convert.ToBoolean(row.Cells[0].Value));
                        apply.Enabled=selected>0;apply.Text=L.T("Apply selected (")+selected+")";
                        all.Enabled=rows.Length>0;
                        all.Text=selected==rows.Length&&selected>0?L.T("Clear selection"):L.T("Select all suggestions");
                    };
                    Action refresh=delegate {
                        changing=true;
                        var matcher=new PlacementMatcher(measured,facing.SelectedIndex,project.names,current,required,
                            runtime.Text,modelView==null||!modelView.HasFaces||approximate);
                        var aligned=reference==null?null:reference.Select(b=>b.Facing(referenceAxis.SelectedIndex)).ToArray();
                        var suggestions=matcher.Find(required,aligned,labels);
                        list.Rows.Clear();
                        foreach(var s in suggestions) {
                            var from=String.IsNullOrEmpty(current[s.Index])?L.T("Node ")+s.Index:current[s.Index];
                            int i=list.Rows.Add(s.Strong,from,s.Name,L.T(s.Reason));
                            list.Rows[i].Tag=s;
                            list.Rows[i].Cells[2].Style.ForeColor=Gold;
                        }
                        var proposed=new HashSet<string>(suggestions.Select(s=>s.Name));
                        var byName=current.Select((value,i)=>new{value,i}).GroupBy(x=>x.value).ToDictionary(g=>g.Key,g=>g.First().i);
                        int unresolved=0;
                        foreach(var target in required.Where(t=>!proposed.Contains(t)).OrderBy(t=>byName.ContainsKey(t))) {
                            int id;bool present=byName.TryGetValue(target,out id);
                            if(!present)unresolved++;
                            int i=list.Rows.Add(false,present?target:"—",target,present?L.T("Already named"):L.T("Needs manual match"));
                            var row=list.Rows[i];row.ReadOnly=true;
                            row.Cells[0]=new DataGridViewTextBoxCell {Value=""};
                            row.DefaultCellStyle.ForeColor=present?Fade:Gold;
                            row.Cells[1].Tag=present?id:-1;
                        }
                        foreach(DataGridViewRow row in list.Rows) {
                            var s=row.Tag as PlacementMatcher.Suggestion;
                            if(s!=null)row.Cells[1].Tag=s.Index;
                        }
                        note.Text=suggestions.Count+L.T(" suggested   ·   ")+unresolved+L.T(" unresolved   ·   Existing names and manual edits stay in place.\n")+
                            (measured.Length==0?L.T("No mesh preview. Only spelling matches are available."):
                            suggestions.Count==0&&unresolved==0?L.T("All target names are present. This does not verify pivots or gameplay."):
                            reference!=null?L.T("Check both front axes. Compare the highlighted meshes before applying."):
                            L.T("Check left and right before applying. A named reference can help with unmatched parts."));
                        changing=false;update();
                        if(list.Rows.Count>0) {
                            list.CurrentCell=list.Rows[0].Cells[1];
                            if(preview!=null)preview.SelectedNode=Convert.ToInt32(list.Rows[0].Cells[1].Tag);
                        }
                    };
                    list.CurrentCellChanged+=delegate {
                        if(!changing && preview!=null && list.CurrentRow!=null)
                            preview.SelectedNode=Convert.ToInt32(list.CurrentRow.Cells[1].Tag);
                    };
                    if(preview!=null)preview.Picked+=delegate(int index) {
                        foreach(DataGridViewRow row in list.Rows)if(Convert.ToInt32(row.Cells[1].Tag)==index){
                            list.CurrentCell=row.Cells[1];return;
                        }
                    };
                    list.CurrentCellDirtyStateChanged+=delegate {if(list.IsCurrentCellDirty)list.CommitEdit(DataGridViewDataErrorContexts.Commit);};
                    list.CellValueChanged+=delegate {update();};
                    all.Click+=delegate {
                        var rows=list.Rows.Cast<DataGridViewRow>().Where(row=>row.Tag!=null).ToArray();
                        bool value=rows.Any(row=>!Convert.ToBoolean(row.Cells[0].Value));
                        changing=true;foreach(var row in rows)row.Cells[0].Value=value;changing=false;update();
                    };
                    facing.SelectedIndexChanged+=delegate {refresh();};
                    referenceAxis.SelectedIndexChanged+=delegate {if(!loading && reference!=null)refresh();};
                    reset.Click+=delegate {referenceAxis.Visible=false;labels=null;reference=null;approximate=false;label.Text=L.T("Using vehicle layout");reset.Visible=false;refresh();};
                    dialog.FormClosing+=delegate(object sender,FormClosingEventArgs e){if(loading)e.Cancel=true;};
                    use.Click+=async delegate {
                        var path=Pick(dialog,L.T("Named reference model|*.glb;*.gwsvehicle;*.gwsdraft;*.zip"));
                        if(path==null)return;
                        loading=true;
                        use.Enabled=facing.Enabled=referenceAxis.Enabled=reset.Enabled=apply.Enabled=all.Enabled=list.Enabled=false;
                        note.Text=L.T("Reading reference geometry…");
                        try {
                            var data=await Task.Run(()=>json.Deserialize<StudioSource>(backend.CallBuilder("--author","studio","--",path)));
                            if(String.IsNullOrEmpty(data.cloud))throw new InvalidDataException(L.T("The reference has no mesh preview."));
                            using(var view=new StudioViewport(Convert.FromBase64String(data.cloud))){
                                var boxes=view.MeasureNodes();
                                if(!boxes.Any(b=>required.Contains(data.names[b.Id])))throw new InvalidDataException(L.T("No target names on reference meshes. Choose a named model for this vehicle type."));
                                labels=data.names;reference=boxes;approximate=!view.HasFaces;
                                referenceAxis.SelectedIndex=PlacementMatcher.Front(reference,labels,required);
                                referenceAxis.Visible=true;
                            }
                            label.Text=L.T("Reference   ")+Path.GetFileName(path);reset.Visible=true;refresh();
                        } catch(Exception error) {note.Text=error.Message;}
                        finally {loading=false;use.Enabled=facing.Enabled=referenceAxis.Enabled=reset.Enabled=list.Enabled=true;update();}
                    };
                    apply.Click+=delegate {
                        list.EndEdit();
                        ClearMatches();
                        foreach(DataGridViewRow row in list.Rows) {
                            var s=row.Tag as PlacementMatcher.Suggestion;
                            if(s==null||!Convert.ToBoolean(row.Cells[0].Value))continue;
                            previousNames[s.Index]=Tuple.Create(current[s.Index],s.Name);
                            grid.Rows[s.Index].Cells[1].Value=s.Name;
                        }
                        undoMatch.Visible=previousNames.Count>0;
                        if(previousNames.Count>0)grid.CurrentCell=grid.Rows[previousNames.Keys.First()].Cells[1];
                        UpdateNodes();
                        status.Text=L.T("Applied ")+previousNames.Count+L.T(" names. Review the highlighted parts before export.");
                        dialog.DialogResult=DialogResult.OK;
                    };
                    refresh();dialog.ShowDialog(this);
                }
            }
        }
    }
}
