// Offline regression tests. Compile with NativeLauncher/PlacementMatcher.cs.
using System;
using System.Linq;
using GroundworkLauncher;

static class TestPlacementMatcher {
    static void Check(bool ok,string message){if(!ok)throw new Exception(message);}
    static void Main(){
        string[] targets={"wheel_fl","wheel_fr","wheel_rl","wheel_rr"};
        string[] input={"p0","p1","p2","p3"};
        var wheels=new[]{
            new NodeBox(0,-1,1,2,.5,2,2), new NodeBox(1,1,1,-2,.5,2,2),
            new NodeBox(2,1,1,2,.5,2,2), new NodeBox(3,-1,1,-2,.5,2,2)};
        for(int n=0;n<4;n++) {
            var rotated=wheels.Select(b=>b.Facing(new[]{0,1,3,2}[n])).ToArray();
            var found=new PlacementMatcher(rotated,n,input,input,targets,"stock-cat980c",false).Find(targets);
            Check(found.Count==4 && found[0].Index==2 && found[1].Index==0 && found[2].Index==1 && found[3].Index==3,"wheel axes");
            Check(!found.Any(x=>x.Strong),"geometry guesses should require review");
        }
        var extra=wheels.Concat(new[]{new NodeBox(4,1,1,2,.5,2,2)}).ToArray();
        var extraNames=input.Concat(new[]{"rim"}).ToArray();
        Check(new PlacementMatcher(extra,0,extraNames,extraNames,targets,"stock-cat980c",false).Find(targets).Count==0,"ambiguous wheels");
        var manual=(string[])input.Clone();manual[0]="custom";manual[1]="wheel_rl";
        Check(new PlacementMatcher(wheels,0,input,manual,targets,"stock-cat980c",false).Find(targets).Count==2,"manual edits");
        manual[1]="wheel_rr";
        Check(new PlacementMatcher(wheels,0,input,manual,targets,"stock-cat980c",false).Find(targets).Count==0,"conflicting known side");
        var reference=new[]{new NodeBox(0,4,7,8,.8,.8,2),new NodeBox(1,2,5,6,1,1,3),new NodeBox(2,6,9,10,1,1,1)};
        var moved=reference.Select(b=>new NodeBox(2-b.Id,b.X*2-7,b.Y*2-4,b.Z*2,2*b.W,2*b.H,2*b.D)).ToArray();
        var names=new[]{"jib","bucket","cab"};
        var unknown=new[]{"x","y","z"};
        var result=new PlacementMatcher(moved,0,unknown,unknown,names,"custom",false).Find(names,reference,names);
        Check(result.Count==3 && result.All(x=>x.Name==names[2-x.Index] && x.Strong),"reference size, translation and order");
        result=new PlacementMatcher(moved,0,unknown,unknown,names,"custom",true).Find(names,reference,names);
        Check(result.Count==3 && !result.Any(x=>x.Strong),"point sample confidence");
        var ambiguous=moved.Concat(new[]{new NodeBox(3,1,10,16,1.6,1.6,4)}).ToArray();
        Check(!new PlacementMatcher(ambiguous,0,input,input,names,"custom",false).Find(names,reference,names).Any(x=>x.Name=="jib"),"ambiguous reference");
        var spelling=new[]{"WHEEL.FL","wheel-rr","wheel_RR","x"};
        result=new PlacementMatcher(new NodeBox[0],0,spelling,spelling,targets,"custom",false).Find(targets);
        Check(result.Count==1 && result[0].Name=="wheel_fl","name-only fallback");
        Console.WriteLine("All placement checks passed.");
    }
}
