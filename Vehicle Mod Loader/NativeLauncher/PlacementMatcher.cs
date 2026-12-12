using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

namespace GroundworkLauncher {
    internal sealed class NodeBox {
        public int Id;
        public double X,Y,Z,W,H,D;
        public NodeBox(int id,double x,double y,double z,double w,double h,double d) {
            Id=id; X=x;Y=y;Z=z;W=w;H=h;D=d;
        }
        // Rotate the measured extents into a Y-up, +Z-forward frame, without editing the GLB.
        public NodeBox Facing(int axis) {
            switch(axis) {
                case 1: return new NodeBox(Id,-X,Y,-Z,W,H,D);
                case 2: return new NodeBox(Id,-Z,Y,X,D,H,W);
                case 3: return new NodeBox(Id,Z,Y,-X,D,H,W);
                default:return this;
            }
        }
        public static NodeBox Extents(IEnumerable<NodeBox> boxes) {
            double x=Double.MaxValue,y=x,z=x,X=-x,Y=-x,Z=-x;
            foreach(var b in boxes) {
                x=Math.Min(x,b.X-b.W/2); X=Math.Max(X,b.X+b.W/2);
                y=Math.Min(y,b.Y-b.H/2); Y=Math.Max(Y,b.Y+b.H/2);
                z=Math.Min(z,b.Z-b.D/2); Z=Math.Max(Z,b.Z+b.D/2);
            }
            return X<x?null:new NodeBox(-1,(X+x)/2,(Y+y)/2,(Z+z)/2,X-x,Y-y,Z-z);
        }
        public double[] Features(NodeBox frame) {
            double l=Math.Max(frame.W,Math.Max(frame.H,frame.D));
            if(l<1e-6) l=1;
            return new[]{(X-frame.X)/l,(Y-frame.Y)/l,(Z-frame.Z)/l,W/l,H/l,D/l};
        }
    }

    internal sealed class PlacementMatcher {
        internal sealed class Suggestion {
            public int Index;
            public string Name,Reason;
            public bool Strong;
        }
        readonly List<Suggestion> result=new List<Suggestion>();
        readonly HashSet<string> needed;
        readonly HashSet<int> available=new HashSet<int>();
        readonly string[] current;
        readonly NodeBox[] boxes;
        readonly NodeBox frame;
        readonly string runtime;
        readonly bool sampled;
        public PlacementMatcher(NodeBox[] measured,int axis,string[] original,string[] values,string[] required,string profile,bool approximate) {
            current=values; runtime=profile; sampled=approximate;
            boxes=measured.Select(b=>b.Facing(axis)).ToArray();
            frame=NodeBox.Extents(boxes);
            needed=new HashSet<string>(required,StringComparer.Ordinal);
            var assigned=new HashSet<string>(values);
            for(int i=0;i<values.Length;i++)
                if(values[i]==original[i] && !needed.Contains(values[i]))available.Add(i);
            needed.ExceptWith(assigned);
        }
        static string Key(string value) {return Regex.Replace(value.ToLowerInvariant(),"[^a-z0-9]","");}
        void Suggest(int i,string target,string reason,bool reliable=false) {
            if(!available.Contains(i)||!needed.Contains(target))return;
            available.Remove(i); needed.Remove(target);
            result.Add(new Suggestion {Index=i,Name=target,Reason=reason,Strong=reliable});
        }
        public static int Front(NodeBox[] boxes,string[] names,string[] required) {
            var frame=NodeBox.Extents(boxes);
            if(frame==null)return 0;
            foreach(var b in boxes) {
                if(!Key(names[b.Id]).EndsWith("kingpin"))continue;
                double x=b.X-frame.X,z=b.Z-frame.Z;
                if(Math.Abs(z)>frame.D*.24 && Math.Abs(z)>Math.Abs(x)) return z>0?0:1;
                if(Math.Abs(x)>frame.W*.24 && Math.Abs(x)>Math.Abs(z)) return x>0?2:3;
            }
            if(required.Contains("Trailer_Kingpin")) {
                // A small, flat hitch near one end of an otherwise centred drawbar.
                bool alongZ=frame.D>=frame.W;
                var pins=boxes.Where(b=>b.H<frame.H*.05 && b.W<frame.W*.18 && b.D<frame.D*.18 &&
                    b.Y<frame.Y && (alongZ ? Math.Abs(b.Z-frame.Z)>frame.D*.38 && Math.Abs(b.X-frame.X)<frame.W*.09 :
                                             Math.Abs(b.X-frame.X)>frame.W*.38 && Math.Abs(b.Z-frame.Z)<frame.D*.09)).ToArray();
                if(pins.Length==1)return alongZ?(pins[0].Z>frame.Z?0:1):(pins[0].X>frame.X?2:3);
            }
            return 0;
        }
        public List<Suggestion> Find(string[] required,NodeBox[] reference=null,string[] labels=null) {
            var spelling=available.GroupBy(i=>Key(current[i])).ToDictionary(g=>g.Key,g=>g.ToArray());
            foreach(var group in needed.ToArray().GroupBy(Key)) {
                int[] ids;
                if(group.Key.Length!=0 && group.Count()==1 && spelling.TryGetValue(group.Key,out ids) && ids.Length==1)
                    Suggest(ids[0],group.First(),"Same spelling",true);
            }
            if(frame==null || needed.Count==0)return result;
            if(reference!=null) {
                Compare(reference,labels,"Reference");
                return result;
            }
            WheelPairs(required);
            if(runtime=="wl19"||runtime=="volvo-full-dash")
                Compare(Loader(),LoaderNames,"WL-19");
            if(required.Contains("Mast_Base") && required.Contains("Trailer_Kingpin")) Tower();
            return result;
        }
        static string WheelSlot(string name) {
            var k=Key(name);
            var m=Regex.Match(k,@"wheels?([fmr])([lr])$");
            if(m.Success)return m.Groups[1].Value+m.Groups[2].Value;
            m=Regex.Match(k,@"wheels?([lr])([123])$");
            if(m.Success)return m.Groups[2].Value+m.Groups[1].Value;
            m=Regex.Match(k,@"wheel(?:(left|right)(front|rear)|(front|rear)(left|right))$");
            if(m.Success)return m.Groups[1].Success?""+m.Groups[2].Value[0]+m.Groups[1].Value[0]:""+m.Groups[3].Value[0]+m.Groups[4].Value[0];
            return "";
        }
        void WheelPairs(string[] required) {
            var slots=new Dictionary<string,string>();
            foreach(string target in required) {
                string key=WheelSlot(target);
                if(key!="")slots[key]=target;
            }
            if(runtime=="wl19"||runtime=="volvo-full-dash"||runtime=="stock-wl-19") {
                // The legacy 14-root example and the stock hierarchical model number opposite sides first.
                bool stock=runtime=="stock-wl-19";
                slots["fl"]=stock?"wheel_2":"wheel_1";slots["fr"]=stock?"wheel_1":"wheel_2";
                slots["rl"]=stock?"wheel_4":"wheel_3";slots["rr"]=stock?"wheel_3":"wheel_4";
            }
            if(required.Contains("Wheel_1")&&required.Contains("Wheel_2")&&required.Contains("Mast_Base")) {
                slots["1l"]="Wheel_1";slots["1r"]="Wheel_2";
            }
            if(slots.Count!=2 && slots.Count!=4 && slots.Count!=6)return;
            double ground=frame.Y-frame.H/2;
            var wheels=boxes.Where(b=>b.H>frame.H*.065 && b.W>b.H*.12 && b.W<b.H*.92 &&
                Math.Abs(b.H-b.D)<b.H*.16 && b.Y-b.H/2<=ground+b.H*.34 &&
                Math.Abs(b.X-frame.X)>frame.W*.13).OrderByDescending(b=>b.Z).ToArray();
            // Extra rims or tyres at the same station are ambiguous. Never guess which one to bind.
            if(wheels.Length!=slots.Count)return;
            var pairs=new List<NodeBox[]>();
            for(int i=0;i<wheels.Length;i+=2) {
                var a=wheels[i];var b=wheels[i+1];double h=Math.Max(a.H,b.H);
                if(Math.Abs(a.Z-b.Z)>.18*h || Math.Abs(a.Y-b.Y)>.14*h || Math.Abs(a.H-b.H)>.12*h ||
                    Math.Abs(a.W-b.W)>.2*h || (a.X-frame.X)*(b.X-frame.X)>=0 ||
                    (i>0 && wheels[i-1].Z-a.Z<h*.52))return;
                pairs.Add(a.X>b.X?new[]{a,b}:new[]{b,a});
            }
            var proposed=new List<Suggestion>();
            for(int axle=0;axle<pairs.Count;axle++) {
                string station=pairs.Count==1?"single":axle==0?"front":axle==pairs.Count-1?"rear":"middle";
                for(int side=0;side<2;side++) {
                    string suffix=side==0?"l":"r",target;
                    if(!slots.TryGetValue((axle+1)+suffix,out target) && !slots.TryGetValue(station[0]+suffix,out target))return;
                    int i=pairs[axle][side].Id;
                    if(current.Contains(target)&&current[i]!=target)return;
                    proposed.Add(new Suggestion{Index=i,Name=target,Reason=station+" axle, "+(side==0?"left":"right")});
                }
            }
            foreach(var pick in proposed)Suggest(pick.Index,pick.Name,pick.Reason);
        }
        void Tower() {
            var legs=boxes.Where(b=>b.H>frame.H*.12 && b.H>4*Math.Max(b.W,b.D) &&
                Math.Abs(b.X-frame.X)>frame.W*.31 && Math.Abs(b.Z-frame.Z)>frame.D*.15).ToArray();
            if(legs.Length==4 && legs.Select(b=>Tuple.Create(b.X>frame.X,b.Z>frame.Z)).Distinct().Count()==4)
                foreach(var b in legs)Suggest(b.Id,"Leg_"+(b.Z>frame.Z?"F":"R")+(b.X>frame.X?"L":"R"),"Corner support");
            var mast=boxes.Where(b=>b.H>frame.H*.18 && b.H>4*Math.Max(b.W,b.D) &&
                Math.Abs(b.X-frame.X)<frame.W*.21).OrderByDescending(b=>b.W+b.D).ToArray();
            if(mast.Length==3 && mast.Max(b=>b.Z)-mast.Min(b=>b.Z)<frame.D*.035 &&
                mast.Max(b=>b.X)-mast.Min(b=>b.X)<frame.W*.035 && mast[0].W>mast[1].W*1.03 && mast[1].W>mast[2].W*1.03)
                for(int k=0;k<3;k++)Suggest(mast[k].Id,"Mast_Stage_"+(k+1),"Nested mast, outer to inner");
            foreach(string target in new[]{"Chassis","Trailer_Kingpin","Light_Support","Mast_Base"}) {
                var candidates=boxes.Where(b=>target=="Chassis"? b.W>.7*frame.W&&b.D>.7*frame.D :
                    target=="Trailer_Kingpin"? b.Z>frame.Z+.39*frame.D && Math.Abs(b.X-frame.X)<.12*frame.W && b.W<.2*frame.W :
                    target=="Light_Support"? b.Y>frame.Y+.22*frame.H && b.W>.3*frame.W :
                    b.W>.32*frame.W && b.D>.32*frame.D && b.H>.28*frame.H && b.Y>frame.Y-.2*frame.H).ToArray();
                if(candidates.Length==1)Suggest(candidates[0].Id,target,target=="Chassis"?"Wide lower frame":target=="Trailer_Kingpin"?"Forward centre":target=="Light_Support"?"Upper crossbar":"Central mast support");
            }
        }

        // Centre and full spans in metres, measured from examples/starters/starter-loader.gwsvehicle.
        static readonly string[] LoaderNames={"body","front","door","a1","a2","p1","p2","h2","h3","ground",
            "wheel_1","wheel_2","wheel_3","wheel_4"};
        static NodeBox[] Loader() {
            return new[]{
                new NodeBox(0,0,2.167,-1.535,2.65,3.115,3.99),new NodeBox(1,0,1.262,1.354,2.65,1.355,2.127),
                new NodeBox(2,.716,2.777,-.57,.098,1.385,1.044),new NodeBox(3,0,1,2.053,1.192,1.22,1.974),
                new NodeBox(4,0,.641,3.435,2.77,1.079,1.45),new NodeBox(5,0,1.23,1.79,1.04,.134,.134),
                new NodeBox(6,0,2.025,1.975,.14,.24,1.599),new NodeBox(7,0,.89,2.445,.12,.15,.716),
                new NodeBox(8,0,1.525,2.37,.23,1.153,.958),new NodeBox(9,0,0,0,.2,0,.2),
                new NodeBox(10,1.063,.78,1.64,.659,1.544,1.544),new NodeBox(11,-1.063,.78,1.64,.659,1.544,1.544),
                new NodeBox(12,1.063,.78,-1.63,.659,1.544,1.544),new NodeBox(13,-1.063,.78,-1.63,.659,1.544,1.544)};
        }
        static double Distance(double[] a,double[] b) {
            double error=0;
            for(int i=0;i<6;i++){double d=a[i]-b[i];error+=d*d*(i<3?1:.65);}
            return Math.Sqrt(error);
        }
        void Compare(NodeBox[] reference,string[] labels,string source) {
            var other=NodeBox.Extents(reference);
            if(other==null)return;
            var targets=reference.Where(b=>b.Id>=0 && b.Id<labels.Length && needed.Contains(labels[b.Id]) &&
                (source!="WL-19" || !labels[b.Id].StartsWith("wheel_"))).GroupBy(b=>labels[b.Id]).Where(g=>g.Count()==1)
                .ToDictionary(g=>g.Key,g=>g.First().Features(other));
            if(targets.Count==0 || (long)targets.Count*boxes.Length>2000000)return;
            var input=boxes.ToDictionary(b=>b.Id,b=>b.Features(frame));
            foreach(var t in targets) {
                var best=input.Select(a=>new{Id=a.Key,Cost=Distance(a.Value,t.Value)}).OrderBy(a=>a.Cost).Take(2).ToArray();
                if(best.Length==0 || best[0].Cost>.105 || (best.Length>1 && best[1].Cost-best[0].Cost<.025))continue;
                int id=best[0].Id;
                if(targets.Any(x=>x.Key!=t.Key && Distance(input[id],x.Value)<best[0].Cost+.025))continue;
                Suggest(id,t.Key,source+" centre and size",!sampled && best[0].Cost<.009);
            }
        }
    }
}
