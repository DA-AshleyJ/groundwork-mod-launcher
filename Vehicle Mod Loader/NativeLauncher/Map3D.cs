using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GroundworkLauncher {
 internal sealed partial class Launcher {
  sealed partial class MapSurface {
   // Orthographic orbit camera. Depth under the cursor is retained before drawing the props.
   public bool Three=true;
   double yaw=.51,tilt=.72,cy;
   bool orbit,dirty=true;
   float[] depth,ground;
   int[] pixels,owner;
   int rw,rh,who;
   double ca,sa,ct,st;
   struct V {
    public float x,y,d;
    public V(double a,double b,double c){x=(float)a;y=(float)b;d=(float)c;}
    public PointF P {get{return new PointF(x,y);}}
   }
   V Project(double x,double y,double z){
    x-=cx;y-=cy;z-=cz;
    double a=x*ca-z*sa,b=x*sa+z*ca;
    return new V(rw*.5+a*scale,rh*.5+(b*st-y*ct)*scale,b*ct+y*st);
   }
   double Ground(double x,double z){
    var d=Data.dims;
    double u=Math.Max(0,Math.Min(d.pointsX-1,(x-d.originX)*(d.pointsX-1)/d.widthM));
    double v=Math.Max(0,Math.Min(d.pointsZ-1,(z-d.originZ)*(d.pointsZ-1)/d.lengthM));
    int a=Math.Min(d.pointsX-2,(int)u),b=Math.Min(d.pointsZ-2,(int)v),k=a+b*d.pointsX;
    u-=a;v-=b;
    double p=Heights[k],q=Heights[k+1],r=Heights[k+d.pointsX],s=Heights[k+d.pointsX+1];
    return u+v<=1?p+(q-p)*u+(r-p)*v:s+(r-s)*(1-u)+(q-s)*(1-v);
   }
   bool World(Point pos,out double x,out double z){
    if(!Three){x=X(pos.X);z=Z(pos.Y);return InMap(x,z);}
    x=z=double.NaN;
    if(pos.X<0||pos.Y<0||pos.X>=rw||pos.Y>=rh||ground==null)return false;
    double d=ground[pos.X+pos.Y*rw];
    if(d<=-1e9)return false;
    double u=(pos.X+.5-rw*.5)/scale,v=(pos.Y+.5-rh*.5)/scale;
    double b=v*st+d*ct;
    x=cx+ca*u+sa*b;z=cz-sa*u+ca*b;
    return InMap(x,z);
   }
   void OrbitFit(){
    cy=Ground(cx,cz);
    double lo=cy,hi=cy;
    foreach(float h in Heights){lo=Math.Min(lo,h);hi=Math.Max(hi,h);}
    cy=(lo+hi)*.5;
    var dims=Data.dims;double a=Math.Abs(Math.Cos(yaw)),b=Math.Abs(Math.Sin(yaw));
    scale=Math.Max(.005,Math.Min((Width-52)/(a*dims.widthM+b*dims.lengthM),
      (Height-64)/((a*dims.lengthM+b*dims.widthM)*Math.Sin(tilt)+(hi-lo)*Math.Cos(tilt))));
    dirty=true;
   }
   void Shift(int dx,int dy){
    double a=dx/scale,b=dy/scale/Math.Sin(tilt);
    cx-=a*Math.Cos(yaw)+b*Math.Sin(yaw);cz+=a*Math.Sin(yaw)-b*Math.Cos(yaw);dirty=true;
   }
   public void View(bool three){Finish();Three=three;hover=null;dirty=true;Fit();}
   static int Light(int rgb,double f){
    return unchecked((int)0xff000000)|(Clamp(((rgb>>16)&255)*f)<<16)|(Clamp(((rgb>>8)&255)*f)<<8)|Clamp((rgb&255)*f);
   }
   void Tri(V a,V b,V c,int colour){
    int left=Math.Max(0,(int)Math.Min(a.x,Math.Min(b.x,c.x))),right=Math.Min(rw-1,(int)Math.Max(a.x,Math.Max(b.x,c.x)));
    int top=Math.Max(0,(int)Math.Min(a.y,Math.Min(b.y,c.y))),bottom=Math.Min(rh-1,(int)Math.Max(a.y,Math.Max(b.y,c.y)));
    if(left>right||top>bottom)return;
    float bx=b.x-a.x,by=b.y-a.y,cx1=c.x-a.x,cy1=c.y-a.y,det=bx*cy1-by*cx1;
    if(Math.Abs(det)<.00001f)return;
    float ux=cy1/det,uy=-cx1/det,vx=-by/det,vy=bx/det;
    for(int y=top;y<=bottom;y++){
     int i=y*rw+left;
     float u=(left+.5f-a.x)*ux+(y+.5f-a.y)*uy,v=(left+.5f-a.x)*vx+(y+.5f-a.y)*vy;
     for(int x=left;x<=right;x++,u+=ux,v+=vx,i++){
      if(u<-.0001f||v<-.0001f||u+v>1.0001f)continue;
      float d=a.d+u*(b.d-a.d)+v*(c.d-a.d);
      if(d>=depth[i]){pixels[i]=colour;depth[i]=d;owner[i]=who;}
     }
    }
   }
   void Face(V a,V b,V c,V d,int colour){Tri(a,b,c,colour);Tri(a,c,d,colour);}
   void Land(){
    var dim=Data.dims;int w=dim.pointsX,h=dim.pointsZ;
    double sx=dim.widthM/(w-1),sz=dim.lengthM/(h-1);
    int step=Math.Max(1,(int)(2.8/(scale*Math.Min(sx,sz))));
    who=-1;
    for(int j=0;j<h-1;j+=step){
     int j1=Math.Min(h-1,j+step);double z=dim.originZ+j*sz,z1=dim.originZ+j1*sz;
     for(int i=0;i<w-1;i+=step){
      int i1=Math.Min(w-1,i+step),k=i+j*w;
      double x=dim.originX+i*sx,x1=dim.originX+i1*sx;
      double u=(x-cx)*ca-(z-cz)*sa;
      if(Math.Abs(u)>rw*.51/scale+step*(sx+sz))continue;
      double a=Heights[k],b=Heights[j*w+i1],c=Heights[j1*w+i],d=Heights[j1*w+i1];
      V p=Project(x,a,z),q=Project(x1,b,z),r=Project(x,c,z1),s=Project(x1,d,z1);
      double nx=(b-a+d-c)*.5/(x1-x),nz=(c-a+d-b)*.5/(z1-z);
      double f=Math.Max(.48,Math.Min(1.44,(1+.61*nx+.56*nz)/Math.Sqrt(1+nx*nx+nz*nz)));
      f*=.98+((i*31^j*127)%11)*.004;
      int rgb=water[k]!=0?0x397994:Palette[surfaces[k]&7];
      if(mask[k]!=0&&((i+j)%5==0))rgb=0xc48c62;
      Tri(p,q,r,Light(rgb,f));Tri(q,r,s,Light(rgb,f*.996));
     }
    }
    Array.Copy(depth,ground,depth.Length);
    if(Grid){
     double spacing=scale>42?1:scale>9?5:scale>3?10:scale>.85?50:scale>.26?100:500;
     for(int y=0,i=0;y<rh;y++)for(int x=0;x<rw;x++,i++){
      if(ground[i]<=-1e9)continue;
      double u=(x+.5-rw*.5)/scale,v=(y+.5-rh*.5)/scale*st+ground[i]*ct;
      double a=(cx+ca*u+sa*v)/spacing,b=(cz-sa*u+ca*v)/spacing;
      double dist=Math.Min(Math.Abs(a-Math.Round(a)),Math.Abs(b-Math.Round(b)))*spacing*scale;
      if(dist<.66)pixels[i]=Light(pixels[i],1+.19*(1-dist/.66));
     }
    }
   }
   double ox,oy,oz,cs,sn,unit;
   bool gold;
   V Local(double x,double y,double z){return Project(ox+x*cs+z*sn,oy+unit*y,oz+z*cs-x*sn);}
   void Box(double x,double y,double z,double w,double h,double l,int rgb){
    if(gold)rgb=0xffbe54;
    double a=x-w*.5,b=x+w*.5,c=z-l*.5,d=z+l*.5;
    V p=Local(a,y,c),q=Local(b,y,c),r=Local(b,y,d),s=Local(a,y,d);
    V t=Local(a,y+h,c),u=Local(b,y+h,c),v=Local(b,y+h,d),w1=Local(a,y+h,d);
    Face(p,q,u,t,Light(rgb,.86));Face(q,r,v,u,Light(rgb,.61));Face(s,r,v,w1,Light(rgb,.76));
    Face(p,s,w1,t,Light(rgb,.96));Face(t,u,v,w1,Light(rgb,1.14));Face(p,q,r,s,Light(rgb,.5));
   }
   void Crown(double y,double r,double h,int rgb){
    if(gold)rgb=0xffbe54;
    V a=Local(0,y+h,0),p=Local(r,y,0);
    for(int i=1;i<=7;i++){
     double angle=i*2*Math.PI/7;
     V q=Local(r*Math.Cos(angle),y,r*Math.Sin(angle));
     Tri(a,p,q,Light(rgb,1-.22*Math.Sin(angle)-.13*Math.Cos(angle)));p=q;
    }
   }
   void Prop(MapObject o,double x,double z,bool ghost){
    string a=o.asset??"";
    ox=x;oz=z;oy=Ground(x,z)+o.y;unit=o.scale>0?o.scale:1;
    V centre=Project(x,oy,z);double f=unit*scale;
    if(centre.x< -16*f||centre.x>rw+16*f||centre.y< -16*f||centre.y>rh+16*f)return;
    cs=Math.Cos(o.angle)*unit;sn=Math.Sin(o.angle)*unit;gold=ghost;
    bool tree=a.Contains("tree"),rock=a.Contains("rock")||a.Contains("stone");
    if(f<1.6&&o.kind=="Prefabs"&&!ghost&&!IsAdded(o)&&!o.id.StartsWith("studio-")){
     Crown(0,tree?1.4:.74,tree?6:1,tree?0x30583d:0x706859);return;
    }
    if(tree||a.Contains("bush")||a.Contains("plant")){
     if(tree){Box(0,0,0,.46,3,.46,0x654337);Crown(1.4,2,4.2,0x325c3f);Crown(3.5,1.6,4.1,0x48784c);}
     else Crown(0,1.25,1.5,0x507b44);
    }else if(rock){Crown(-.1,1,.95,0x867f78);}
    else if(a.Contains("cabin")||a.Contains("house")||a.Contains("warehouse")||a=="sawmill"){
     if(a.Contains("warehouse")){unit*=2;cs*=2;sn*=2;}
     Box(0,0,0,7,3.2,5,0xc08b59);
     Box(0,0,2.52,1.2,2.3,.12,0x553d31);
     for(int j=-1;j<=1;j+=2)Box(2.1*j,1.15,2.54,1.28,1.15,.12,0x87b8c6);
     V r=Local(-4,3.15,-3),s=Local(4,3.15,-3),t=Local(4,3.15,3),u=Local(-4,3.15,3),m=Local(-4,5,0),n=Local(4,5,0);
     int roof=gold?0xffac31:0x455465;
     Face(r,s,n,m,Light(roof,1.26));Face(m,n,t,u,Light(roof,.82));Tri(r,m,u,Light(roof,.8));Tri(s,n,t,Light(roof,.65));
     Box(2.1,3.5,-.9,.7,2,.65,0x88513b);
    }else if(a.Contains("fence")||a.Contains("bridge")||a.Contains("pier")){
     Box(-2,0,0,.2,1.6,.25,0x845838);Box(2,0,0,.2,1.6,.25,0x845838);
     Box(0,.5,0,4.4,.28,.18,0xbb9062);Box(0,1.15,0,4.4,.28,.18,0xbb9062);
    }else if(o.kind=="vehicle"||a.Contains("trommel")||a.Contains("conveyor")||a.Contains("trailer")){
     bool car=o.kind=="vehicle";
     Box(0,.45,0,2,1,car?4.7:7,car?0x5795b6:0xe0a034);
     Box(0,1.45,.45,1.8,car?.85:1.6,car?2.1:4,car?0x324657:0x62747a);
     Box(0,car?2.29:3,0,2,.16,car?2.7:4.4,car?0x81bbcd:0xfac65a);
     for(int i=-1;i<=1;i+=2)for(int j=-1;j<=1;j+=2)Box(i,0,j*1.6,.42,.92,.97,0x24292e);
     if(!car)Box(0,1,3.8,1.1,.48,3.8,0x4e5c65);
    }else if(o.kind=="player"){
     Box(0,0,0,.53,1.55,.5,0xffac36);Box(0,1.48,0,.5,.44,.52,0xffefbd);
    }else if(a.Contains("table")){
     Box(0,.76,0,2,.26,1.4,0xf2b954);for(int j=-1;j<=1;j+=2)Box(j*.78,0,0,.17,.77,1.24,0x34404b);
    }else {Box(0,0,0,1.35,1.35,1.55,Tint(o.kind).ToArgb());Box(0,1.35,.4,1.2,.12,.3,0xfbf4df);}
   }
   void RenderLand(){
    if(rw!=Width||rh!=Height||pixels==null){
     rw=Width;rh=Height;int count=rw*rh;
     pixels=new int[count];owner=new int[count];depth=new float[count];ground=new float[count];
    }
    ca=Math.Cos(yaw);sa=Math.Sin(yaw);ct=Math.Cos(tilt);st=Math.Sin(tilt);
    for(int j=0,i=0;j<rh;j++){
     int rgb=Light(0x263540,1.06-.64*j/rh);
     for(int x=0;x<rw;x++,i++){pixels[i]=rgb;depth[i]=-1e10f;owner[i]=-1;}
    }
    Land();dirty=false;
   }
   int[] frame,hitIds;
   float[] frameDepth;
   void DrawWorld(Graphics g){
    if(Width<1||Height<1)return;
    if(dirty||Width!=rw||Height!=rh||frame==null){
     RenderLand();
     for(int i=0;i<Data.points.Count;i++){
      var o=Data.points[i];if(!VisibleObject(o))continue;
      who=i;Prop(o,o.x,o.z,false);
     }
     if(frame==null||frame.Length!=pixels.Length){frame=new int[pixels.Length];hitIds=new int[pixels.Length];frameDepth=new float[pixels.Length];}
     Array.Copy(pixels,frame,pixels.Length);Array.Copy(depth,frameDepth,pixels.Length);Array.Copy(owner,hitIds,pixels.Length);
    }
    double x=0,z=0;bool valid=inside&&!panning&&World(cursor,out x,out z);
    bool ghost=valid&&Tool==1&&Stamp!=null;
    if(ghost){
     x=RoundMetre(x);z=RoundMetre(z);ghost=InMap(x,z);
     if(ghost){
      Array.Copy(frame,pixels,pixels.Length);Array.Copy(frameDepth,depth,pixels.Length);
      who=-1;Prop(Stamp,x,z,true);
     }
    }
    using(var b=new Bitmap(rw,rh,PixelFormat.Format32bppArgb)){
     var bits=b.LockBits(new Rectangle(0,0,rw,rh),ImageLockMode.WriteOnly,b.PixelFormat);
     Marshal.Copy(ghost?pixels:frame,0,bits.Scan0,pixels.Length);b.UnlockBits(bits);g.DrawImageUnscaled(b,0,0);
    }
    g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
    foreach(var o in Data.points){
     if(!VisibleObject(o)||o==Selected)continue;
     if(!IsAdded(o)&&o.kind!="player"&&o.kind!="vehicle"&&!o.id.StartsWith("studio-"))continue;
     if(scale>9&&o.kind!="player")continue;
     var p=Project(o.x,Ground(o.x,o.z)+o.y,o.z);
     using(var b=new SolidBrush(Tint(o.kind)))g.FillEllipse(b,p.x-3,p.y-3,6,6);
     g.DrawEllipse(Pens.Black,p.x-3,p.y-3,6,6);
    }
    MapObject focus=ghost?Stamp:Tool==0&&hover!=null&&Data.points.Contains(hover)&&!drag?hover:Selected;
    if(focus!=null&&Tool<2){
     double a=ghost?x:focus.x,b=ghost?z:focus.z;
     V p=Project(a,Ground(a,b)+focus.y,b);
     double t=focus.angle-yaw;
     using(var pen=new Pen(Gold,2)){
      g.DrawEllipse(pen,p.x-13,p.y-10,26,20);
      g.DrawLine(pen,p.x,p.y,p.x+23*(float)Math.Sin(t),p.y+23*(float)(Math.Cos(focus.angle-yaw)*st));
     }
     int w=Math.Min(260,TextRenderer.MeasureText(focus.label,Font).Width+16);
     var rect=new Rectangle((int)p.x+18,(int)p.y-32,w,25);
     if(rect.Right>Width)rect.X=(int)p.x-18-w;
     using(var brush=new SolidBrush(BaseColor))g.FillRectangle(brush,rect);
     TextRenderer.DrawText(g,focus.label,Font,rect,Gold,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
    }
    if(valid&&Tool>=2){
     PointF[] ring=new PointF[65];
     for(int i=0;i<=64;i++){
      double u=x+Radius*Math.Cos(Math.PI*i/32),v=z+Radius*Math.Sin(Math.PI*i/32);
      ring[i]=Project(u,Ground(u,v)+.05,v).P;
     }
     using(var brush=new SolidBrush(Color.FromArgb(44,Gold)))g.FillPolygon(brush,ring);
     using(var pen=new Pen(Gold,2))g.DrawLines(pen,ring);
    }
    TextRenderer.DrawText(g,L.T("3D    /    Right-drag to orbit    ·    Middle-drag to pan    ·    Wheel to zoom"),Font,new Point(12,8),Ink,BackColor);
    TextRenderer.DrawText(g,L.T("Approximate models"),Font,new Point(Math.Max(0,Width-151),Height-30),Fade,BackColor);
   }
  }
 }
}
