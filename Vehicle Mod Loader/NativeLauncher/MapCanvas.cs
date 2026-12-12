using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Linq;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        sealed class MapDimensions {
            public double originX {get;set;}
            public double originZ {get;set;}
            public double widthM {get;set;}
            public double lengthM {get;set;}
            public int pointsX {get;set;}
            public int pointsZ {get;set;}
        }
        sealed class MapObject {
            public string id {get;set;}
            public string asset {get;set;}
            public string kind {get;set;}
            public string label {get;set;}
            public double x {get;set;}
            public double y {get;set;}
            public double z {get;set;}
            public double angle {get;set;}
            public double scale {get;set;}
            public MapObject Copy(){return (MapObject)MemberwiseClone();}
            public void Restore(MapObject from){
                x=from.x;y=from.y;z=from.z;angle=from.angle;scale=from.scale;label=from.label;
            }
            public override string ToString(){return label??asset;}
        }
        sealed class MapData {
            public string name {get;set;}
            public string slug {get;set;}
            public string digest {get;set;}
            public MapDimensions dims {get;set;}
            public MapObject[] items {get;set;}
            public List<MapObject> points {get;set;}
        }
        sealed partial class MapSurface : Control {
            public MapData Data;
            public MapObject Selected,Stamp;
            public Dictionary<MapObject,MapObject> Initial=new Dictionary<MapObject,MapObject>();
            public Action Changed,HistoryChanged;
            public Action<string> Coordinate,Hint;
            public int Tool,Radius=6;
            public bool Grid=true,Snap=true,Existing=true;
            public float[] Heights;
            public bool ModifiedGround;
            public byte[] surfaces;
            byte[] mask,water;
            public int Material;
            public bool Painted;
            bool painting;
            public void Redraw(){dirty=true;Invalidate();}
            Bitmap raster;
            double scale=1,cx,cz;
            Point previous,cursor;
            bool panning,drag,active,inside;
            MapObject hover;
            double fromX,fromZ,level;
            MapObject before;
            Dictionary<int,float> stroke;
            sealed class Change {public Action Back,Forward;}
            readonly List<Change> undo=new List<Change>(),redo=new List<Change>();
            public bool CanUndo {get{return undo.Count!=0;}}
            public bool CanRedo {get{return redo.Count!=0;}}
            public int Revision;
            public MapSurface() {
                DoubleBuffered=true;ResizeRedraw=true;BackColor=Color.FromArgb(15,19,23);
                Dock=DockStyle.Fill;TabStop=true;AccessibleName=L.T("Worksite plan");
            }
            protected override void Dispose(bool disposing){if(disposing&&raster!=null)raster.Dispose();base.Dispose(disposing);}
            public void LoadMap(MapData map,string file) {
                int n=checked(map.dims.pointsX*map.dims.pointsZ);
                var h=new float[n];
                using(var r=new BinaryReader(File.OpenRead(file))){
                    if(r.BaseStream.Length!=n*7L)throw new IOException(L.T("Incomplete terrain data."));
                    Buffer.BlockCopy(r.ReadBytes(n*4),0,h,0,n*4);
                    surfaces=r.ReadBytes(n);mask=r.ReadBytes(n);water=r.ReadBytes(n);
                }
                Heights=h;Data=map;Selected=Stamp=null;Tool=0;
                undo.Clear();redo.Clear();Initial.Clear();
                foreach(var o in map.points)Initial[o]=o.Copy();
                Revision=0;ModifiedGround=Painted=false;hover=null;inside=false;dirty=true;
                if(raster!=null)raster.Dispose();
                raster=new Bitmap(map.dims.pointsX,map.dims.pointsZ,PixelFormat.Format32bppArgb);
                Shade(new Rectangle(0,0,raster.Width,raster.Height));
                Fit();
            }
            public void Fit(){
                if(Data==null)return;
                var d=Data.dims;cx=d.originX+d.widthM/2;cz=d.originZ+d.lengthM/2;
                if(Three){OrbitFit();Invalidate();return;}
                scale=Math.Max(.02,Math.Min((Width-52)/d.widthM,(Height-52)/d.lengthM));
                Invalidate();
            }
            PointF ScreenAt(double x,double z){return new PointF((float)((x-cx)*scale+Width*.5),(float)((z-cz)*scale+Height*.5));}
            double X(int pixel){return cx+(pixel-Width*.5)/scale;}
            double Z(int pixel){return cz+(pixel-Height*.5)/scale;}
            public bool InMap(double x,double z){
                if(Data==null)return false;
                var d=Data.dims;
                return x>=d.originX&&z>=d.originZ&&x<=d.originX+d.widthM&&z<=d.originZ+d.lengthM;
            }
            public void Centre(MapObject o) {
                if(o==null)return;
                cx=o.x;cz=o.z;cy=Ground(cx,cz);scale=Math.Max(Three?19:6,scale);Redraw();
            }
            public void Zoom(double factor,Point focus) {
                if(Data==null)return;
                if(Three){
                    double old=scale;scale=Math.Max(.005,Math.Min(160,scale*factor));
                    double k=scale/old-1;
                    Shift((int)((Width*.5-focus.X)*k),(int)((Height*.5-focus.Y)*k));Invalidate();return;
                }
                double x=X(focus.X),z=Z(focus.Y);
                scale=Math.Min(160,Math.Max(.025,scale*factor));
                cx+=x-X(focus.X);cz+=z-Z(focus.Y);Invalidate();
            }
            public void Pick(MapObject o){Selected=o;Redraw();if(Changed!=null)Changed();}
            void Record(Action back,Action forward){
                undo.Add(new Change{Back=back,Forward=forward});redo.Clear();
                if(undo.Count>100)undo.RemoveAt(0);
                Revision++;if(HistoryChanged!=null)HistoryChanged();Pick(Selected);
            }
            public void History(bool reverse) {
                var origin=reverse?undo:redo;var destination=reverse?redo:undo;
                if(origin.Count==0||active||drag)return;
                var change=origin[origin.Count-1];origin.RemoveAt(origin.Count-1);
                if(reverse)change.Back();else change.Forward();
                destination.Add(change);Revision++;
                if(HistoryChanged!=null)HistoryChanged();Pick(Selected);
            }
            public void Add(MapObject asset,double x,double z){
                if(asset==null||!InMap(x,z))return;
                var o=asset.Copy();
                o.id="new-"+Guid.NewGuid().ToString("N");o.x=x;o.z=z;
                if(o.scale<=0)o.scale=1;
                Data.points.Add(o);Selected=o;
                Record(delegate{Data.points.Remove(o);Selected=null;},delegate{Data.points.Add(o);Selected=o;});
            }
            public void AddGroup(List<MapObject> additions){
                var group=new HashSet<MapObject>(additions);
                Data.points.AddRange(additions);Selected=additions[0];
                Record(delegate {Data.points.RemoveAll(group.Contains);Selected=null;},
                    delegate {Data.points.AddRange(additions);Selected=additions[0];});
            }
            public void DeleteSelected() {
                var o=Selected;
                if(o==null)return;
                if(Initial.ContainsKey(o)&&!o.id.StartsWith("studio-")){Hint(L.T("Original map objects can be moved. Only Studio additions can be removed."));return;}
                int at=Data.points.IndexOf(o);Data.points.Remove(o);Selected=null;
                Record(delegate{Data.points.Insert(at,o);Selected=o;},delegate{Data.points.Remove(o);Selected=null;});
            }
            public void Commit(MapObject o,MapObject original) {
                if(!InMap(o.x,o.z)||o.scale>8){o.Restore(original);Hint(L.T("Check map bounds and the maximum prefab scale of 8."));Invalidate();return;}
                var next=o.Copy();
                Record(delegate{o.Restore(original);Selected=o;},delegate{o.Restore(next);Selected=o;});
            }
            public static Color Tint(string category){
                if(category=="player")return Color.FromArgb(245,241,223);
                if(category=="vehicle")return Color.FromArgb(126,184,247);
                if(category=="Production Facilities")return Color.FromArgb(255,154,91);
                if(category=="Items")return Color.FromArgb(209,159,246);
                if(category=="Prefabs")return Color.FromArgb(114,219,178);
                return Fade;
            }
            static int Clamp(double v){return Math.Min(255,Math.Max(0,(int)v));}
            static readonly int[] Palette={0x788954,0x966f4b,0xa49d90,0x505458,0xc7ac76,0xa2765b,0x675649,0x86867e};
            void Shade(Rectangle rect) {
                var d=Data.dims;int w=d.pointsX,h=d.pointsZ;
                rect.Intersect(new Rectangle(0,0,w,h));if(rect.Width<1||rect.Height<1)return;
                var bits=raster.LockBits(rect,ImageLockMode.WriteOnly,PixelFormat.Format32bppArgb);
                try {
                    int[] row=new int[rect.Width];
                    for(int j=rect.Top;j<rect.Bottom;j++){
                        for(int i=rect.Left;i<rect.Right;i++) {
                            int k=i+j*w;
                            double sx=(Heights[k+(i==w-1?0:1)]-Heights[k-(i==0?0:1)])*(w-1)/(2*d.widthM);
                            double sz=(Heights[k+(j==h-1?0:w)]-Heights[k-(j==0?0:w)])*(h-1)/(2*d.lengthM);
                            double light=Math.Max(.42,Math.Min(1.46,(1+.58*sx+.43*sz)/Math.Sqrt(1+sx*sx+sz*sz)));
                            int code=water[k]>0?0x397994:Palette[surfaces[k]&7];
                            if(mask[k]!=0 && ((i+j)%5==0))code=0xc48c62;
                            row[i-rect.Left]=unchecked((int)0xff000000)|(Clamp((code>>16)*light)<<16)|(Clamp(((code>>8)&255)*light)<<8)|Clamp((code&255)*light);
                        }
                        Marshal.Copy(row,0,IntPtr.Add(bits.Scan0,(j-rect.Top)*bits.Stride),row.Length);
                    }
                }finally{raster.UnlockBits(bits);}
            }
            int Nearest(double x,double z){
                var d=Data.dims;
                return (int)Math.Round((x-d.originX)*(d.pointsX-1)/d.widthM)+d.pointsX*(int)Math.Round((z-d.originZ)*(d.pointsZ-1)/d.lengthM);
            }
            void Brush(double x,double z) {
                var d=Data.dims;int w=d.pointsX,h=d.pointsZ;
                double dx=d.widthM/(w-1),dz=d.lengthM/(h-1);
                int l=Math.Max(0,(int)((x-d.originX-Radius)/dx)),r=Math.Min(w-1,(int)((x-d.originX+Radius)/dx)+1);
                int top=Math.Max(0,(int)((z-d.originZ-Radius)/dz)),bot=Math.Min(h-1,(int)((z-d.originZ+Radius)/dz)+1);
                for(int j=top;j<=bot;j++)for(int i=l;i<=r;i++) {
                    int k=i+j*w;if(mask[k]!=0)continue;
                    double u=(d.originX+i*dx-x)/Radius,v=(d.originZ+j*dz-z)/Radius,f=1-u*u-v*v;
                    if(f<=0)continue;
                    if(painting){
                        if(surfaces[k]!=Material){
                            if(!stroke.ContainsKey(k))stroke.Add(k,surfaces[k]);
                            surfaces[k]=(byte)Material;
                        }
                        continue;
                    }
                    if(!stroke.ContainsKey(k))stroke.Add(k,Heights[k]);
                    double target=Tool==4?level:stroke[k]+(Tool==2?.5:-.5);
                    double value=stroke[k]+(target-stroke[k])*Math.Min(1,f*1.55);
                    if(Math.Abs(value-stroke[k])>Math.Abs(Heights[k]-stroke[k]))Heights[k]=(float)value;
                }
                Shade(Rectangle.FromLTRB(l-1,top-1,r+2,bot+2));Redraw();
            }
            void RestoreStroke(Dictionary<int,float> values,bool paint){
                foreach(var p in values)if(paint)surfaces[p.Key]=(byte)p.Value;else Heights[p.Key]=p.Value;
                dirty=true;
                Shade(new Rectangle(0,0,raster.Width,raster.Height));Invalidate();
            }
            public bool IsAdded(MapObject o){return !Initial.ContainsKey(o);}
            bool VisibleObject(MapObject o){return Existing||IsAdded(o)||o.kind=="player"||o==Selected||o.id.StartsWith("studio-");}
            MapObject Hit(Point p){
                MapObject found=null;double best=110;
                if(Three&&hitIds!=null&&p.X>=0&&p.Y>=0&&p.X<rw&&p.Y<rh){
                    int id=hitIds[p.Y*rw+p.X];
                    if(!dirty&&id>=0&&id<Data.points.Count)return Data.points[id];
                }
                for(int i=Data.points.Count-1;i>=0;i--) {
                    var o=Data.points[i];if(!VisibleObject(o))continue;
                    var q=Three?Project(o.x,Ground(o.x,o.z)+o.y,o.z).P:ScreenAt(o.x,o.z);double dist=(q.X-p.X)*(q.X-p.X)+(q.Y-p.Y)*(q.Y-p.Y);
                    if(dist<best){found=o;best=dist;}
                }
                return found;
            }
            double RoundMetre(double n){return Snap?Math.Round(n):n;}
            protected override void OnMouseWheel(MouseEventArgs e){Zoom(e.Delta>0?1.25:.8,e.Location);}
            protected override void OnMouseLeave(EventArgs e){inside=false;Invalidate();}
            protected override void OnMouseDown(MouseEventArgs e) {
                if(Data==null)return;Focus();previous=cursor=e.Location;
                if(e.Button==MouseButtons.Right||e.Button==MouseButtons.Middle){if(active||drag)return;orbit=Three&&e.Button==MouseButtons.Right&&(ModifierKeys&Keys.Shift)==0;Capture=true;panning=true;return;}
                if(e.Button!=MouseButtons.Left||panning)return;
                if(Three&&(dirty||rw!=Width||rh!=Height))Refresh();
                double x,z;inside=true;
                if(!World(e.Location,out x,out z)){
                    if(Tool==0&&Three)Pick(Hit(e.Location));
                    return;
                }
                if(Tool==0) {
                    Pick(Hit(e.Location));
                    if(Selected!=null){before=Selected.Copy();fromX=Selected.x-x;fromZ=Selected.z-z;drag=true;Capture=true;}
                } else if(Tool==1)Add(Stamp,RoundMetre(x),RoundMetre(z));
                else {active=true;painting=Tool==5;Capture=true;stroke=new Dictionary<int,float>();level=Heights[Nearest(x,z)];Brush(x,z);}
            }
            protected override void OnMouseMove(MouseEventArgs e){
                if(Data==null)return;
                inside=true;cursor=e.Location;
                if(panning){
                    int dx=e.X-previous.X,dy=e.Y-previous.Y;
                    if(orbit){yaw+=dx*.009;tilt=Math.Max(.12,Math.Min(1.54,tilt+dy*.008));}
                    else if(Three)Shift(dx,dy);
                    else {cx-=dx/scale;cz-=dy/scale;}
                    previous=e.Location;hover=null;Redraw();return;
                }
                double x,z;
                bool valid=World(e.Location,out x,out z);
                Coordinate(valid?String.Format(L.T("X {0:0.0}    Z {1:0.0}    Height {2:0.00} m"),x,z,Heights[Nearest(x,z)]):L.T("Outside worksite"));
                if(valid&&drag && Selected!=null){dirty=true;
                    double a=RoundMetre(x+fromX),b=RoundMetre(z+fromZ);
                    if(InMap(a,b)){Selected.x=a;Selected.z=b;}
                }
                if(active&&valid){
                    double startX,startZ;
                    if(!World(previous,out startX,out startZ)){startX=x;startZ=z;}
                    int count=Math.Min(128,1+(int)(Math.Max(Math.Abs(startX-x),Math.Abs(startZ-z))*2/Radius));
                    for(int i=1;i<=count;i++)Brush(startX+(x-startX)*i/count,startZ+(z-startZ)*i/count);
                }
                previous=e.Location;
                var hit=Tool==0&&!drag&&!panning?Hit(cursor):null;
                if(Tool!=0||drag||panning||hover!=hit)Invalidate();
                hover=hit;
            }
            protected override void OnMouseUp(MouseEventArgs e) {Finish();}
            protected override void OnMouseCaptureChanged(EventArgs e){if(!Capture)Finish();}
            void Finish(){
                bool wasDrag=drag,wasBrush=active;
                panning=active=drag=false;
                if(Capture)Capture=false;
                if(wasDrag&&Selected!=null&&(Selected.x!=before.x||Selected.z!=before.z))Commit(Selected,before);
                if(wasBrush&&stroke.Count>0){
                    bool paint=painting;
                    if(paint)Painted=true;else ModifiedGround=true;
                    var old=stroke;var next=old.Keys.ToDictionary(i=>i,i=>paint?(float)surfaces[i]:Heights[i]);
                    Record(delegate{RestoreStroke(old,paint);},delegate{RestoreStroke(next,paint);});
                }
            }
            void Marker(Graphics g,MapObject o,PointF p,bool focus,bool ghost) {
                float r=focus?9:6;
                Color colour=focus?Gold:Tint(o.kind);
                using(var brush=new SolidBrush(Color.FromArgb(ghost?140:245,colour)))
                using(var pen=new Pen(BaseColor,1.8f)){
                    float a=(float)o.angle;
                    if(focus||ghost||o.kind=="vehicle"||o.kind=="player") {
                        float x=p.X+(float)Math.Sin(a)*(r+9),z=p.Y+(float)Math.Cos(a)*(r+9);
                        using(var yaw=new Pen(colour,3))g.DrawLine(yaw,p.X,p.Y,x,z);
                    }
                    if((focus||ghost||IsAdded(o)||o.id.StartsWith("studio-")) && !String.IsNullOrEmpty(o.asset)){
                        var state=g.Save();
                        g.TranslateTransform(p.X,p.Y);
                        g.RotateTransform((float)(-o.angle*180/Math.PI));
                        g.SmoothingMode=SmoothingMode.AntiAlias;
                        float k=(float)Math.Max(.8,Math.Min(1.9,o.scale*scale*.22));
                        g.ScaleTransform(k,k);
                        if(o.asset=="mobile-trommel"||o.asset=="small-conveyor"){
                            g.FillRectangle(brush,-5,-12,10,24);g.DrawRectangle(pen,-5,-12,10,24);
                            for(int i=-7;i<10;i+=5)g.DrawLine(pen,-5,i,5,i);
                            g.FillRectangle(brush,-3,12,6,5);g.DrawRectangle(pen,-3,12,6,5);
                        }else if(o.asset.Contains("house")||o.asset.Contains("cabin")||o.asset.Contains("warehouse")){
                            g.FillRectangle(brush,-10,-7,20,14);g.DrawRectangle(pen,-10,-7,20,14);
                            g.DrawLine(pen,-10,0,10,0);g.DrawLine(pen,-3,6,3,6);
                        }else if(o.kind=="Prefabs"){
                            g.FillRectangle(brush,-7,-5,14,10);g.DrawRectangle(pen,-7,-5,14,10);
                            g.DrawLine(pen,0,0,0,5);
                        }else{
                            g.FillEllipse(brush,-7,-7,14,14);g.DrawEllipse(pen,-7,-7,14,14);g.DrawLine(pen,0,0,0,7);
                        }
                        g.Restore(state);
                    }else if(o.kind=="Prefabs") {
                        g.FillRectangle(brush,p.X-r,p.Y-r,r*2,r*2);g.DrawRectangle(pen,p.X-r,p.Y-r,r*2,r*2);
                    }else{
                        g.FillEllipse(brush,p.X-r,p.Y-r,r*2,r*2);g.DrawEllipse(pen,p.X-r,p.Y-r,r*2,r*2);
                    }
                    if(focus||ghost) {
                        using(var ring=new Pen(colour,1.4f))g.DrawEllipse(ring,p.X-13,p.Y-13,26,26);
                        var rect=new Rectangle((int)p.X+16,(int)p.Y-26,Math.Min(215,TextRenderer.MeasureText(o.label,Font).Width+14),23);
                        if(rect.Right>Width)rect.X=(int)p.X-16-rect.Width;
                        g.FillRectangle(pen.Brush,rect);TextRenderer.DrawText(g,o.label,Font,rect,colour,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
                    }
                }
            }
            public void DrawPlan(Graphics g,bool preview) {
                var d=Data.dims;
                var a=ScreenAt(d.originX,d.originZ);
                var box=new RectangleF(a.X,a.Y,(float)(d.widthM*scale),(float)(d.lengthM*scale));
                g.InterpolationMode=scale>5?InterpolationMode.NearestNeighbor:InterpolationMode.HighQualityBilinear;
                g.PixelOffsetMode=PixelOffsetMode.Half;
                using(var attrs=new ImageAttributes()){
                    attrs.SetWrapMode(WrapMode.TileFlipXY);
                    g.DrawImage(raster,Rectangle.Round(box),0,0,raster.Width,raster.Height,GraphicsUnit.Pixel,attrs);
                }
                if(Grid&&!preview){
                    var saved=g.Save();g.SetClip(box,CombineMode.Intersect);
                    double step=scale>42?1:scale>9?5:scale>3?10:scale>.85?50:scale>.26?100:500;
                    using(var lines=new Pen(Color.FromArgb(56,255,255,255)))
                    for(double x=Math.Ceiling(X(0)/step)*step;x<X(Width);x+=step){
                        var p=ScreenAt(x,0);g.DrawLine(lines,p.X,0,p.X,Height);
                    }
                    using(var lines=new Pen(Color.FromArgb(56,255,255,255)))
                    for(double z=Math.Ceiling(Z(0)/step)*step;z<Z(Height);z+=step){
                        var p=ScreenAt(0,z);g.DrawLine(lines,0,p.Y,Width,p.Y);
                    }
                    g.Restore(saved);
                }
                using(var trees=new SolidBrush(Color.FromArgb(155,33,65,40)))
                using(var props=new SolidBrush(Color.FromArgb(190,64,59,51)))
                foreach(var o in Data.points){
                    if(!preview && (!VisibleObject(o)||o==Selected))continue;
                    var p=ScreenAt(o.x,o.z);
                    if(p.X< -12||p.Y< -12||p.X>Width+12||p.Y>Height+12)continue;
                    if(o.kind=="Prefabs"&&Initial.ContainsKey(o)&&!o.id.StartsWith("studio-")) {
                        bool green=o.asset.Contains("tree")||o.asset.Contains("bush")||o.asset.Contains("plant");
                        float r=(float)Math.Max(.85,Math.Min(5,scale*.75*o.scale));
                        g.FillEllipse(green?trees:props,p.X-r,p.Y-r,2*r,2*r);
                    } else Marker(g,o,p,false,false);
                }
                if(preview)return;
                g.SmoothingMode=SmoothingMode.AntiAlias;
                if(Selected!=null)Marker(g,Selected,ScreenAt(Selected.x,Selected.z),true,false);
                if(inside&&Tool==0&&!drag&&!panning&&hover!=null&&hover!=Selected&&Data.points.Contains(hover))
                    Marker(g,hover,ScreenAt(hover.x,hover.z),false,true);
                if(inside&&!panning&&InMap(X(cursor.X),Z(cursor.Y))) {
                    if(Tool==1&&Stamp!=null)Marker(g,Stamp,ScreenAt(RoundMetre(X(cursor.X)),RoundMetre(Z(cursor.Y))),false,true);
                    if(Tool>=2){
                        float r=(float)(Radius*scale);
                        using(var b=new SolidBrush(Color.FromArgb(40,Gold)))g.FillEllipse(b,cursor.X-r,cursor.Y-r,2*r,2*r);
                        using(var pen=new Pen(Gold,2))g.DrawEllipse(pen,cursor.X-r,cursor.Y-r,2*r,2*r);
                    }
                }
            }
            public void Thumbnail(string file) {
                double oldX=cx,oldZ=cz,oldScale=scale;bool oldThree=Three;Three=false;
                try{
                    Fit();
                    using(var image=new Bitmap(Width,Height))
                    using(var g=Graphics.FromImage(image)){
                        g.Clear(BackColor);DrawPlan(g,true);image.Save(file,ImageFormat.Png);
                    }
                }finally{cx=oldX;cz=oldZ;scale=oldScale;Three=oldThree;dirty=true;}
            }
            protected override void OnPaint(PaintEventArgs e) {
                if(Data==null)return;
                if(Three){DrawWorld(e.Graphics);return;}
                DrawPlan(e.Graphics,false);
                TextRenderer.DrawText(e.Graphics,"−Z  ↑",Font,new Point(12,7),Ink,BackColor);
                int metres=scale>38?1:scale>8?5:scale>2?20:scale>.3?100:500;
                int width=(int)(metres*scale);
                e.Graphics.FillRectangle(Brushes.White,15,Height-14,width,2);
                TextRenderer.DrawText(e.Graphics,metres+" m",Font,new Point(12,Height-35),Ink,BackColor);
            }
        }
    }
}
