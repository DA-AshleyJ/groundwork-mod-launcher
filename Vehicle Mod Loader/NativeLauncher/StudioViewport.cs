using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GroundworkLauncher {
    // Model-space triangles and IDs come from the bounded GLB reader. No GPU dependency.
    internal sealed class StudioViewport : Control {
        struct Point3 {
            public float X,Y,Z;
            public Point3(float x,float y,float z) {X=x;Y=y;Z=z;}
        }
        sealed class Part {
            public int Id;
            public Point3[] Vertices, Screen;
            public int[] Indices;
        }
        readonly List<Part> parts=new List<Part>();
        public event Action<int> Picked;
        int selected=-1, width,height;
        public bool HasFaces {get;private set;}
        public int Mode, Background;
        public bool Grid=true, Isolate, Perspective;
        public int SelectedNode {
            get {return selected;}
            set {if(selected==value)return;selected=value;if(Isolate) Fit(); Invalidate();}
        }
        float yaw=.62f,pitch=.28f,zoom=1,extent=1,dx,dy;
        Point3 centre;
        int[] pixels=new int[0], ids=new int[0];
        float[] depth=new float[0];
        Point last;
        bool moved;
        public StudioViewport(byte[] data) {
            SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.AllPaintingInWmPaint|ControlStyles.ResizeRedraw,true);
            Dock=DockStyle.Fill; Cursor=Cursors.Cross; AccessibleName=L.T("Interactive vehicle model");
            using(var input=new BinaryReader(new MemoryStream(data))) {
                HasFaces=new string(input.ReadChars(4))=="GWTR";
                if(!HasFaces) {
                    if(input.ReadInt32()!=1) throw new InvalidDataException(L.T("Unknown preview"));
                    int count=input.ReadInt32();
                    var grouped=new Dictionary<int,List<Point3>>();
                    for(int i=0;i<count;i++) {
                        int id=input.ReadInt32();
                        if(!grouped.ContainsKey(id)) grouped[id]=new List<Point3>();
                        grouped[id].Add(ReadPoint(input));
                    }
                    foreach(var pair in grouped) parts.Add(new Part {Id=pair.Key,Vertices=pair.Value.ToArray(),Screen=new Point3[pair.Value.Count]});
                    Mode=3;
                } else while(input.BaseStream.Position<input.BaseStream.Length) {
                    int id=input.ReadInt32(),n=input.ReadInt32(),m=input.ReadInt32();
                    if(n<1||n>800000||m<3||m>2400000||m%3!=0||12L*n+4L*m>input.BaseStream.Length-input.BaseStream.Position)
                        throw new InvalidDataException(L.T("Invalid triangle preview"));
                    var p=new Part {Id=id,Vertices=new Point3[n],Screen=new Point3[n],Indices=new int[m]};
                    for(int i=0;i<m;i++) {
                        int index=input.ReadInt32();
                        if(index<0||index>=n) throw new InvalidDataException(L.T("Invalid vertex"));
                        p.Indices[i]=index;
                    }
                    for(int i=0;i<n;i++) p.Vertices[i]=ReadPoint(input);
                    parts.Add(p);
                }
            }
            Fit();
        }
        public NodeBox[] MeasureNodes() {
            var groups=new Dictionary<int,List<NodeBox>>();
            foreach(var p in parts) {
                double x=Double.MaxValue,y=x,z=x,X=-x,Y=-x,Z=-x;
                foreach(var v in p.Vertices) {
                    x=Math.Min(x,v.X);y=Math.Min(y,v.Y);z=Math.Min(z,v.Z);
                    X=Math.Max(X,v.X);Y=Math.Max(Y,v.Y);Z=Math.Max(Z,v.Z);
                }
                if(!groups.ContainsKey(p.Id))groups.Add(p.Id,new List<NodeBox>());
                groups[p.Id].Add(new NodeBox(p.Id,(x+X)/2,(y+Y)/2,(z+Z)/2,X-x,Y-y,Z-z));
            }
            var result=new List<NodeBox>();
            foreach(var group in groups) {
                var box=NodeBox.Extents(group.Value);
                box.Id=group.Key; result.Add(box);
            }
            return result.ToArray();
        }
        static Point3 ReadPoint(BinaryReader r){return new Point3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());}
        public void Camera(int view) {
            yaw=view==0?.62f:view==2?(float)Math.PI/2:0;
            pitch=view==0?.28f:view==3?(float)Math.PI/2:0;
            Perspective=view==4;
            if(Perspective){yaw=.62f;pitch=.28f;}
            Fit();
        }
        public void Fit() {
            float x=1e9f,y=x,z=x,X=-x,Y=-x,Z=-x;
            foreach(var part in parts) {
                if(Isolate && part.Id!=selected)continue;
                foreach(var v in part.Vertices) {
                    x=Math.Min(x,v.X); y=Math.Min(y,v.Y); z=Math.Min(z,v.Z);
                    X=Math.Max(X,v.X); Y=Math.Max(Y,v.Y); Z=Math.Max(Z,v.Z);
                }
            }
            if(X<x) {Isolate=false;Invalidate();return;}
            centre=new Point3((X+x)/2,(Y+y)/2,(Z+z)/2);
            extent=Math.Max(.0001f,Math.Max(X-x,Math.Max(Y-y,Z-z)));
            zoom=1;dx=dy=0;Invalidate();
        }
        static int Colour(int r,int g,int b,float light) {
            return unchecked((int)0xff000000) | ((int)(r*light)<<16) | ((int)(g*light)<<8) | (int)(b*light);
        }
        void Triangle(Point3 a,Point3 b,Point3 c,int node) {
            float ux=b.X-a.X,uy=b.Y-a.Y,uz=b.Z-a.Z,vx=c.X-a.X,vy=c.Y-a.Y,vz=c.Z-a.Z;
            float area=ux*vy-uy*vx;
            if(Math.Abs(area)<.005f)return;
            int l=Math.Max(0,(int)Math.Min(a.X,Math.Min(b.X,c.X))), r=Math.Min(width-1,(int)Math.Max(a.X,Math.Max(b.X,c.X)));
            int t=Math.Max(0,(int)Math.Min(a.Y,Math.Min(b.Y,c.Y))), bot=Math.Min(height-1,(int)Math.Max(a.Y,Math.Max(b.Y,c.Y)));
            if(l>r||t>bot)return;
            float nx=uy*vz-uz*vy,ny=uz*vx-ux*vz;
            float light=.34f+.65f*Math.Abs((nx*-.32f-ny*.57f+area*.75f)/(float)Math.Sqrt(nx*nx+ny*ny+area*area));
            bool active=node==selected;
            int face=active?Colour(255,187,68,light):Colour(180,203,217,light);
            int edge=active?Colour(255,211,103,1):Background==2?Colour(24,45,63,1):Colour(147,182,210,1);
            if(Mode==2)edge=active?Colour(255,225,146,1):Colour(47,65,79,1);
            float reciprocal=1/area;
            float e0=0,e1=0,e2=0;
            if(Mode!=0) {
                float w=(active?.87f:.48f)*Math.Abs(reciprocal);
                e0=w*(float)Math.Sqrt(vx*vx+vy*vy);
                e1=w*(float)Math.Sqrt(ux*ux+uy*uy);
                e2=w*(float)Math.Sqrt((ux-vx)*(ux-vx)+(uy-vy)*(uy-vy));
            }
            for(int y=t;y<=bot;y++)for(int x=l;x<=r;x++){
                float px=x+.5f-a.X,py=y+.5f-a.Y;
                float u=(px*vy-py*vx)*reciprocal,v=(py*ux-px*uy)*reciprocal;
                if(u<0||v<0||u+v>1)continue;
                int pos=y*width+x;
                float d=a.Z+uz*u+vz*v;
                if(d<=depth[pos])continue;
                bool line=Mode!=0 && (u<e0||v<e1||1-u-v<e2);
                if(Mode==1&&!line)continue;
                depth[pos]=d;ids[pos]=node;pixels[pos]=line?edge:face;
            }
        }
        protected override void OnPaint(PaintEventArgs e) {
            width=ClientSize.Width;height=ClientSize.Height;
            if(width<2||height<2)return;
            int size=width*height;
            if(size!=pixels.Length){pixels=new int[size];ids=new int[size];depth=new float[size];}
            int bg=Background==2?Colour(231,235,238,1):Background==1?Colour(47,61,77,1):Colour(16,20,25,1);
            int line=Background==2?Colour(211,217,222,1):bg+0x0a0c0e;
            for(int i=0;i<size;i++){
                depth[i]=float.MinValue;ids[i]=-1;
                pixels[i]=Grid && ((i%width-width/2)%32==0||(i/width-height/2)%32==0)?line:bg;
            }
            float cs=(float)Math.Cos(yaw),sn=(float)Math.Sin(yaw),ct=(float)Math.Cos(pitch),st=(float)Math.Sin(pitch);
            float scale=Math.Min(width,height)*.78f*zoom;
            foreach(var p in parts) {
                if(Isolate && p.Id!=selected)continue;
                for(int i=0;i<p.Vertices.Length;i++) {
                    var pt=p.Vertices[i];
                    float x=(pt.X-centre.X)/extent,y=(pt.Y-centre.Y)/extent,z=(pt.Z-centre.Z)/extent;
                    float xx=x*cs+z*sn,zz=z*cs-x*sn,yy=y*ct-zz*st,d=zz*ct+y*st;
                    float k=Perspective?1/(1-d*.42f):1;
                    var q=new Point3(width*.5f+dx+xx*scale*k,height*.5f+dy-yy*scale*k,d*scale*k);
                    p.Screen[i]=q;
                    if(Mode==3||!HasFaces){
                        int px=(int)q.X,py=(int)q.Y;
                        if(px<0||py<0||px>=width-1||py>=height-1)continue;
                        int pos=py*width+px;
                        if(depth[pos]>=q.Z)continue;
                        depth[pos]=q.Z;ids[pos]=p.Id;
                        pixels[pos]=pixels[pos+1]=pixels[pos+width]=p.Id==selected?Colour(255,180,46,1):Background==2?Colour(42,77,98,1):Colour(163,195,218,1);
                    }
                }
                if(Mode==3||!HasFaces)continue;
                for(int j=0;j<p.Indices.Length;j+=3)
                    Triangle(p.Screen[p.Indices[j]],p.Screen[p.Indices[j+1]],p.Screen[p.Indices[j+2]],p.Id);
            }
            using(var image=new Bitmap(width,height,PixelFormat.Format32bppArgb)){
                var bits=image.LockBits(new Rectangle(0,0,width,height),ImageLockMode.WriteOnly,PixelFormat.Format32bppArgb);
                Marshal.Copy(pixels,0,bits.Scan0,size);image.UnlockBits(bits);
                e.Graphics.DrawImageUnscaled(image,0,0);
            }
        }
        protected override void OnMouseDown(MouseEventArgs e){Focus();last=e.Location;Capture=true;moved=false;}
        protected override void OnMouseMove(MouseEventArgs e) {
            if(!Capture||e.Button==MouseButtons.None)return;
            int x=e.X-last.X,y=e.Y-last.Y;
            if(!moved&&Math.Abs(x)+Math.Abs(y)<3)return;
            moved=true;last=e.Location;
            if(e.Button==MouseButtons.Left){yaw+=x*.01f;pitch=Math.Max(-1.571f,Math.Min(1.571f,pitch+y*.01f));}
            else {dx+=x;dy+=y;}
            Invalidate();
        }
        protected override void OnMouseWheel(MouseEventArgs e){zoom=Math.Max(.12f,Math.Min(25,zoom*(e.Delta>0?1.16f:.862f)));Invalidate();}
        protected override void OnMouseUp(MouseEventArgs e) {
            Capture=false;if(moved||e.Button!=MouseButtons.Left)return;
            int best=65,hit=-1;
            for(int y=Math.Max(0,e.Y-8);y<Math.Min(height,e.Y+9);y++)
                for(int x=Math.Max(0,e.X-8);x<Math.Min(width,e.X+9);x++){
                    int d=(x-e.X)*(x-e.X)+(y-e.Y)*(y-e.Y);
                    if(d<best && ids[y*width+x]>=0){best=d;hit=ids[y*width+x];}
                }
            if(hit>=0){SelectedNode=hit;if(Picked!=null)Picked(hit);}
        }
    }
}
