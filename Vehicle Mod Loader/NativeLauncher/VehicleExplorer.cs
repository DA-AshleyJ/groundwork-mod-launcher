using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;
namespace GroundworkLauncher {
    internal sealed class VehicleExplorer : Control {
        struct Vertex { public int Node; public float X,Y,Z; }
        readonly Vertex[] points;
        int selected = -1;
        float yaw = .75f, pitch = .35f, zoom = 1f;
        float cx,cy,cz,extent;
        Point last;
        bool dragging;
        public event Action<int> Picked;
        public int SelectedNode { get { return selected; } set { selected = value; Invalidate(); } }
        public VehicleExplorer(string file) {
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer, true);
            BackColor = Color.FromArgb(17,20,24); Dock = DockStyle.Fill; AccessibleName = L.T("3D model view");
            using (var stream = new BinaryReader(File.OpenRead(file))) {
                if (new string(stream.ReadChars(4)) != "GWPV" || stream.ReadInt32() != 1) throw new InvalidDataException(L.T("Invalid model preview."));
                int count = stream.ReadInt32();
                if (count < 1 || count > 120000) throw new InvalidDataException(L.T("Invalid model preview size."));
                points = new Vertex[count];
                float minx=float.MaxValue,miny=float.MaxValue,minz=float.MaxValue,maxx=float.MinValue,maxy=float.MinValue,maxz=float.MinValue;
                for (int i=0;i<count;i++) {
                    points[i] = new Vertex { Node=stream.ReadInt32(), X=stream.ReadSingle(), Y=stream.ReadSingle(), Z=stream.ReadSingle() };
                    var p=points[i];
                    minx=Math.Min(minx,p.X); maxx=Math.Max(maxx,p.X);
                    miny=Math.Min(miny,p.Y); maxy=Math.Max(maxy,p.Y);
                    minz=Math.Min(minz,p.Z); maxz=Math.Max(maxz,p.Z);
                }
                cx=(minx+maxx)/2; cy=(miny+maxy)/2; cz=(minz+maxz)/2;
                extent=Math.Max(1,Math.Max(maxx-minx,Math.Max(maxy-miny,maxz-minz)));
            }
        }
        PointF Project(Vertex p) {
            float x=p.X-cx,y=p.Y-cy,z=p.Z-cz;
            float yy=(float)(y*Math.Cos(pitch)-z*Math.Sin(pitch));
            float zz=(float)(y*Math.Sin(pitch)+z*Math.Cos(pitch));
            float xx=(float)(x*Math.Cos(yaw)+zz*Math.Sin(yaw));
            float scale=Math.Min(Width,Height)*.77f*zoom/extent;
            return new PointF(Width/2f+xx*scale,Height/2f-yy*scale);
        }
        protected override void OnPaint(PaintEventArgs e) {
            base.OnPaint(e); e.Graphics.Clear(BackColor);
            using(var grey=new SolidBrush(Color.FromArgb(110,132,144)))
            using(var bright=new SolidBrush(Color.FromArgb(255,187,76))) {
                foreach(var p in points) {
                    if (p.Node==selected) continue;
                    var q=Project(p); if(q.X>=0 && q.X<Width && q.Y>=0 && q.Y<Height) e.Graphics.FillRectangle(grey,q.X,q.Y,2,2);
                }
                foreach(var p in points) if (p.Node==selected) {
                    var q=Project(p);if(q.X>=0 && q.X<Width && q.Y>=0 && q.Y<Height)e.Graphics.FillRectangle(bright,q.X-1,q.Y-1,4,4);
                }
            }
        }
        protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); last=e.Location; dragging=false; Capture=true; }
        protected override void OnMouseMove(MouseEventArgs e) {
            base.OnMouseMove(e); if(e.Button!=MouseButtons.Left)return;
            int dx=e.X-last.X,dy=e.Y-last.Y;
            if(Math.Abs(dx)+Math.Abs(dy)>1){yaw+=dx*.009f;pitch=Math.Max(-1.45f,Math.Min(1.45f,pitch+dy*.009f));dragging=true;Invalidate();}
            last=e.Location;
        }
        protected override void OnMouseUp(MouseEventArgs e) {
            base.OnMouseUp(e);Capture=false;if(dragging)return;
            float distance=144;int found=-1;
            foreach(var p in points){var q=Project(p);float d=(q.X-e.X)*(q.X-e.X)+(q.Y-e.Y)*(q.Y-e.Y);if(d<distance){distance=d;found=p.Node;}}
            if(found>=0){SelectedNode=found;if(Picked!=null)Picked(found);}
        }
        protected override void OnMouseWheel(MouseEventArgs e) { base.OnMouseWheel(e);zoom=Math.Max(.15f,Math.Min(20f,zoom*(e.Delta>0?1.15f:.87f)));Invalidate(); }
        public static int Pick(Form owner,string file,string[] names) {
            using(var form=new Form {Text=L.T("Explore model nodes"),StartPosition=FormStartPosition.CenterParent,
                BackColor=Color.FromArgb(27,30,35),ForeColor=Color.White,ClientSize=new Size(1000,650),MinimumSize=new Size(720,490)}) {
                var grid=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=2,RowCount=2};
                grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,74));grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,26));
                grid.RowStyles.Add(new RowStyle(SizeType.Percent,100));grid.RowStyles.Add(new RowStyle(SizeType.Absolute,52));form.Controls.Add(grid);
                var view=new VehicleExplorer(file);grid.Controls.Add(view,0,0);
                var list=new ListBox {AccessibleName=L.T("Model nodes"),Dock=DockStyle.Fill,BackColor=Color.FromArgb(28,31,36),ForeColor=Color.White,
                    Font=new Font("Segoe UI",9),HorizontalScrollbar=true};
                foreach(var entry in names.Select((name,i)=>(String.IsNullOrEmpty(name)?L.T("(unnamed)"):name)+"  #"+i))list.Items.Add(entry);
                grid.Controls.Add(list,1,0);
                var help=new Label {Text=L.T("Drag to rotate · Scroll to zoom · Click a part to identify its node"),Dock=DockStyle.Fill,
                    ForeColor=Color.LightGray,TextAlign=ContentAlignment.MiddleLeft,Padding=new Padding(12,0,0,0)};
                grid.Controls.Add(help,0,1);
                var use=new Button {Text=L.T("Select node"),Dock=DockStyle.Fill,Enabled=false,BackColor=Color.FromArgb(255,187,76),FlatStyle=FlatStyle.Flat};grid.Controls.Add(use,1,1);
                view.Picked+=i=>{if(i>=0 && i<list.Items.Count){list.SelectedIndex=i;use.Enabled=true;}};
                list.SelectedIndexChanged+=(sender,e)=>{view.SelectedNode=list.SelectedIndex;use.Enabled=list.SelectedIndex>=0;};
                use.Click+=(sender,e)=>{form.DialogResult=DialogResult.OK;};
                return form.ShowDialog(owner)==DialogResult.OK?list.SelectedIndex:-1;
            }
        }
    }
}
