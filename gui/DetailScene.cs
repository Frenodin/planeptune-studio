using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class DetailScene : IDisposable
    {
        #pragma warning disable 0649 // Filled from the scene manifest by JavaScriptSerializer.
        public class Mesh {
            public int id,count;
            public long offset;
            public string name;
            public double[] lo,hi;
            public int[] indices;
        }
        public class Paint {
            public int id,length;
            public long offset;
            public string name,texture;
            public double[] uv;
        }
        public class Zone {
            public string name;
            public int shape,direction,option;
            public Zone Copy(){return (Zone)MemberwiseClone();}
            public bool trigger,passable;
            public double[] center,size,rotation;
            public double radius,height;
        }
        public class Reward { public int id,count; }
        public class Part {
            public string path;
            public double[] pos,rot,scale;
        }
        public class Locator {
            public Part[] parts;
            public int destination,mode,point,menu;
            public ScenePlacement.RouteData route;
            public string key,subtype,name,asset,bundle,pathID,fields,table;
            public int number,treasure,money,coins,locatorType;
            public double[] pos,rot,scale;
            public Zone[] zones;
            public Reward[] items;
            public int[] quests,npcIds;
            public Locator CopyAt(MapObjectInfo entry){
                var copy=(Locator)MemberwiseClone();
                copy.key=entry.key;copy.number=Int32.Parse(entry.id);copy.name=entry.name;
                copy.pos=new[]{entry.x,entry.y,entry.z};
                copy.quests=new int[0];
                return copy;
            }
            public string[] models;
            public bool inferred;
        }
        public class Manifest {
            public string asset,bundle;
            public string[] names,errors;
            public int count,map,offset,renderers,components;
            public Locator[] locators;
            public Dictionary<string,string> scripts,fields;
            public Dictionary<string,int[]> extra;
            public Dictionary<string,int[][]> additional;
            public Mesh[] meshes;
            public Paint[] materials;
        }
        #pragma warning restore 0649
        public class Row {
            public string Title { get; set; }
            // Most native IDs are never shown. Format on demand instead of
            // retaining one separate string for each scene node and script.
            private string displayId;
            public int NativeId;
            public string Id {get {return displayId??NativeId.ToString();} set {displayId=value;}}
            public bool MatchesId(string query,int value,bool numeric){
                return displayId!=null?displayId==query:numeric && value==NativeId && Id==query;
            }
            public string Layer,Search;
            public int Parent,Renderer,Mesh,Mat,Mat2,Group,Lod,Script;
            public bool Enabled,Hidden;
            public string Instance;
            public Row CloneInstance(string key,int group) {
                var r=(Row)MemberwiseClone();r.Instance=key;r.Group=group;r.Hidden=false;
                return r;
            }
            // Unity stores 3x4 floats. Preserve the centred translation and all edits
            // in double precision, without a 4x4 double matrix per indexed object.
            private struct Basis { public float a,b,c,d,e,f,g,h,i; public double x,y,z; }
            private Basis basis;
            private object edited;
            public void InitWorld(Matrix3D m) {
                basis=new Basis {a=(float)m.M11,b=(float)m.M12,c=(float)m.M13,
                    d=(float)m.M21,e=(float)m.M22,f=(float)m.M23,g=(float)m.M31,h=(float)m.M32,i=(float)m.M33,
                    x=m.OffsetX,y=m.OffsetY,z=m.OffsetZ};
            }
            public Matrix3D World {
                get {
                    if(edited!=null)return (Matrix3D)edited;
                    if(Layer=="script" && Owner!=null)return Owner.World;
                    return new Matrix3D(basis.a,basis.b,basis.c,0,basis.d,basis.e,basis.f,0,
                        basis.g,basis.h,basis.i,0,basis.x,basis.y,basis.z,1);
                }
                set {edited=value;}
            }
            public Point3D Center;
            public double Radius;
            public MapObjectInfo Entry;
            public Locator Locator;
            public Zone Zone;
            public Row Owner;
            public override string ToString() {return Title;}
        }
        internal class Draw { public Row Row; public Model3DGroup Model; public double Score; }
        public Manifest Data;
        public List<Row> Rows=new List<Row>();
        public Dictionary<int,Mesh> Meshes;
        public Dictionary<int,Paint> Materials;
        private Dictionary<long,Material> textures=new Dictionary<long,Material>();
        private Dictionary<string,Model3DGroup> cache=new Dictionary<string,Model3DGroup>();
        private readonly Dictionary<int,Row[]> lodMembers=new Dictionary<int,Row[]>();
        private sealed class LodSet {
            public Point3D Center;
            public double Radius;
            public int Near,Middle,Far,Chosen,Stamp;
            public int Select(double distance,int frame){
                bool recent=Stamp!=0 && Stamp==frame-1;
                double near=Radius*(!recent?3:Chosen==Near?3.3:2.7);
                double far=Radius*(!recent?8:Chosen==Far?7.2:8.8);
                return distance<near?Near:distance<far?Middle:Far;
            }
        }
        private readonly Dictionary<int,LodSet> lodSets=new Dictionary<int,LodSet>();
        private readonly List<Row> render=new List<Row>();
        private readonly List<Row> helpers=new List<Row>();
        private sealed class Cell {
            public Point3D Center;
            public double Radius;
            public readonly List<Row> Items=new List<Row>();
        }
        private Cell[] cells;
        private int stamp;
        public int Candidates {get;private set;}
        private void Reindex() {
            var grid=new Dictionary<Point3D,Cell>();
            foreach(var r in render) {
                var p=r.Center;
                var key=new Point3D(Math.Floor(p.X/12)*12+6,Math.Floor(p.Y/12)*12+6,Math.Floor(p.Z/12)*12+6);
                Cell cell;
                if(!grid.TryGetValue(key,out cell))grid.Add(key,cell=new Cell {Center=key});
                cell.Items.Add(r);
                // Even a floor passing through the camera can have a distant centre.
                cell.Radius=Math.Max(cell.Radius,(p-key).Length+r.Radius);
            }
            cells=grid.Values.ToArray();
        }
        private FileStream file;
        private readonly object gate=new object();

        public static DetailScene Open(string path, string json, Dictionary<string,double> center, CancellationToken token) {
            var scene=new DetailScene();
            try {
                scene.file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete,65536,
                    FileOptions.RandomAccess|FileOptions.DeleteOnClose);
                scene.Data=new JavaScriptSerializer {MaxJsonLength=Int32.MaxValue}.Deserialize<Manifest>(json);
                scene.ReadIndex(center,token);
                return scene;
            } catch {scene.Dispose();throw;}
        }
        public void Dispose() {
            lock(gate) {
                if(file!=null) file.Dispose();
                file=null;
                cache.Clear(); textures.Clear();
            }
        }
        private void ReadIndex(Dictionary<string,double> center,CancellationToken token) {
            Meshes=Data.meshes.ToDictionary(m=>m.id);
            Materials=Data.materials.ToDictionary(m=>m.id);
            var reader=new BinaryReader(file);
            file.Position=Data.offset;
            Rows.Capacity=checked(Data.count+Data.components+4096);
            render.Capacity=Data.renderers;
            const int chunk=512;
            var raw=new byte[chunk*100];
            var a=new int[25]; var v=new float[12];
            var scripts=Data.scripts.ToDictionary(p=>Int32.Parse(p.Key),p=>p.Value);
            var additional=Data.additional.ToDictionary(p=>Int32.Parse(p.Key),p=>p.Value);
            for (int i=0;i<Data.count;i++) {
                if ((i&1023)==0) token.ThrowIfCancellationRequested();
                int start=(i%chunk)*100;
                if(start==0) {
                    int length=Math.Min(chunk,Data.count-i)*100;
                    for(int n=0;n<length;) {
                        int got=reader.Read(raw,n,length-n);
                        if(got==0)throw new EndOfStreamException();
                        n+=got;
                    }
                }
                Buffer.BlockCopy(raw,start,a,0,52); Buffer.BlockCopy(raw,start+52,v,0,48);
                // Unity column vectors -> WPF row vectors. Mesh coordinates stay in Unity space.
                var m=new Matrix3D(v[0],v[4],-v[8],0,v[1],v[5],-v[9],0,v[2],v[6],-v[10],0,
                    v[3]-center["x"],v[7]-center["y"],center["z"]-v[11],1);
                var r=new Row { NativeId=a[0],Parent=a[1],Title=Data.names[a[2]],Enabled=a[3]!=0,
                    Mesh=a[9]!=0?a[9]:a[4],Mat=a[5],Mat2=a[6],Group=a[7],Lod=a[8],Renderer=a[12],
                    Layer=a[9]!=0?"collision":a[12]!=0?"environment":"node",Center=m.Transform(new Point3D()) };
                r.InitWorld(m);
                Rows.Add(r);
                if(r.Layer=="node")helpers.Add(r);
                Mesh mesh;
                if (r.Mesh!=0 && Meshes.TryGetValue(r.Mesh,out mesh)) {
                    var lo=mesh.lo; var hi=mesh.hi;
                    r.Center=m.Transform(new Point3D((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,(lo[2]+hi[2])/2));
                    // A transformed diagonal can shrink under shear. Enclose all eight corners.
                    double x=hi[0]-lo[0],y=hi[1]-lo[1],z=hi[2]-lo[2];
                    for(int j=0;j<4;j++)r.Radius=Math.Max(r.Radius,m.Transform(new Vector3D(x,(j&1)==0?y:-y,(j&2)==0?z:-z)).Length/2);
                    if (r.Renderer!=0 || a[9]!=0) render.Add(r);
                }
                if (a[11]!=0) AddScript(r,a[10],a[11],scripts);
                int[][] extra;
                if(additional.TryGetValue(a[0],out extra))
                    foreach(var component in extra)AddScript(r,component[0],component[1],scripts);
            }
            Data.additional=null;Data.names=null;Data.scripts=null;
            foreach(var group in render.Where(r=>r.Group!=0).GroupBy(r=>r.Group)) {
                lodMembers[group.Key]=group.ToArray();
                UpdateLod(group.Key);
            }
        }
        private void UpdateLod(int id) {
            var group=lodMembers[id];
            var levels=group.Where(r=>r.Enabled).Select(r=>r.Lod).Distinct().OrderBy(i=>i).ToArray();
            if(levels.Length==0)return;
            var first=group.First(r=>r.Enabled && r.Lod==levels[0]);
            var set=new LodSet {Center=first.Center,Radius=first.Radius,Near=levels[0],
                Middle=levels[Math.Min(1,levels.Length-1)],Far=levels[levels.Length-1]};
            foreach(var r in group)if(r.Enabled)set.Radius=Math.Max(set.Radius,(r.Center-set.Center).Length+r.Radius);
            lodSets[id]=set;
        }
        public void ChangeLayout(Action change) {lock(gate)change();}
        public void AddMeshes(Row[] copies) {
            cells=null;
            Rows.AddRange(copies);render.AddRange(copies);
            if(copies[0].Group!=0){lodMembers.Add(copies[0].Group,copies);UpdateLod(copies[0].Group);}
        }
        public void RemoveMeshes(HashSet<Row> copies) {
            foreach(var r in copies)if(r.Group!=0) {lodSets.Remove(r.Group);lodMembers.Remove(r.Group);}
            cells=null;
            Rows.RemoveAll(copies.Contains);render.RemoveAll(copies.Contains);
        }
        public void TransformRows(Row row,Action<Row> update) {
            lock(gate) {
                cells=null;
                Row[] members;
                if(row.Group!=0 && lodMembers.TryGetValue(row.Group,out members)) {
                    foreach(var part in members)update(part);
                    UpdateLod(row.Group);
                } else update(row);
            }
        }
        private void AddScript(Row r,int typeId,int id,Dictionary<int,string> scripts) {
            string type;
            if (!scripts.TryGetValue(typeId,out type)) type="MonoBehaviour";
            var row=new Row { NativeId=id,Title=type+" · "+r.Title,Owner=r,Layer="script",
                Script=typeId,Center=r.World.Transform(new Point3D()) };
            Rows.Add(row);helpers.Add(row);
        }
        private byte[] Read(long offset,int length) {
            file.Position=offset;
            byte[] data=new byte[length];
            for(int p=0;p<length;) {
                int n=file.Read(data,p,length-p);
                if(n==0) throw new EndOfStreamException();
                p+=n;
            }
            return data;
        }
        private static bool IsWater(Paint paint) {
            return paint!=null && paint.name!=null && paint.name.IndexOf("water",StringComparison.OrdinalIgnoreCase)>=0;
        }
        private Material ColorFor(Paint paint,bool collider) {
            if(collider) return new DiffuseMaterial(new SolidColorBrush(Color.FromArgb(78,100,206,254)));
            // A missing sky shader must not hide the project's own sky behind a solid grey dome.
            if(paint!=null && paint.length==0 && paint.name!=null && paint.name.EndsWith("_sky",StringComparison.OrdinalIgnoreCase))
                return new DiffuseMaterial(Brushes.Transparent);
            if(paint==null || paint.length==0)
                return new DiffuseMaterial(new SolidColorBrush(IsWater(paint)?
                    Color.FromArgb(182,65,167,197):Color.FromRgb(164,177,185)));
            Material material;
            if(!textures.TryGetValue(paint.offset,out material)) {
                var bytes=Read(paint.offset,paint.length);
                string key;
                using(var sha=System.Security.Cryptography.SHA256.Create())
                    key="paint/"+Convert.ToBase64String(sha.ComputeHash(bytes));
                material=PreviewCache.Get<Material>(key);
                if(material!=null){textures.Add(paint.offset,material);return material;}
                using(var stream=new MemoryStream(bytes)) {
                    // BitmapFrame retains its thread-affine decoder even after Freeze.
                    // Copy decoded pixels once, so later mesh batches may share the image on any worker.
                    var decoded=BitmapFrame.Create(stream,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad);
                    var rgba=new FormatConvertedBitmap(decoded,PixelFormats.Bgra32,null,0);
                    int stride=rgba.PixelWidth*4;
                    var pixels=new byte[stride*rgba.PixelHeight];
                    rgba.CopyPixels(pixels,stride,0);
                    var image=BitmapSource.Create(rgba.PixelWidth,rgba.PixelHeight,96,96,PixelFormats.Bgra32,null,pixels,stride);
                    image.Freeze();
                    var brush=new ImageBrush(image) { TileMode=TileMode.Tile,ViewportUnits=BrushMappingMode.Absolute,
                        Viewport=new Rect(0,0,1,1) };
                    material=new DiffuseMaterial(brush); material.Freeze();textures.Add(paint.offset,material);
                    PreviewCache.Put(key,material,1024L+pixels.Length);
                }
            }
            return material;
        }
        internal int PendingInstances {get;private set;}
        internal int LoadedModels {get;private set;}
        private Model3DGroup Model(Row r,bool allowRead=true) {
            var mesh=Meshes[r.Mesh];
            int[] paints;
            if(!Data.extra.TryGetValue(r.Renderer.ToString(),out paints)) paints=new[]{r.Mat,r.Mat2};
            var key=r.Layer+"/"+r.Mesh+"/"+String.Join("/",paints);
            Model3DGroup result;
            if(cache.TryGetValue(key,out result)) return result;
            if(!allowRead)return null;
            LoadedModels++;
            result=new Model3DGroup();
            int count=mesh.count;
            var v=new float[5*count];
            Buffer.BlockCopy(Read(mesh.offset,v.Length*4),0,v,0,v.Length*4);
            // A Unity mesh shares its vertex stream across material slots.
            // Each WPF submesh and DX11 draw only needs the vertices it indexes.
            int[] remap=mesh.indices.Length>1?new int[count]:null;
            int[] used=remap==null?null:new int[count];
            long offset=mesh.offset+v.Length*4;
            for(int sub=0;sub<mesh.indices.Length;sub++) {
                int size=mesh.indices[sub];
                if(size==0) continue;
                Paint paint; Materials.TryGetValue(paints[Math.Min(sub,paints.Length-1)],out paint);
                var material=ColorFor(paint,r.Layer=="collision");
                var f=new int[size];
                Buffer.BlockCopy(Read(offset,size*4),0,f,0,size*4); offset+=size*4;
                int active=count;
                if(remap!=null){
                    active=0;
                    for(int i=0;i<f.Length;i++){
                        int original=f[i];
                        if(remap[original]==0){
                            used[active++]=original;
                            remap[original]=active;
                        }
                        f[i]=remap[original]-1;
                    }
                }
                var points=new Point3DCollection(active);
                var uv=new PointCollection(active);
                var scale=paint==null || paint.uv==null?new double[]{1,1,0,0}:paint.uv;
                for(int j=0;j<active;j++){
                    int source=used==null?j:used[j];
                    if(remap!=null)remap[source]=0;
                    int i=source*5;
                    points.Add(new Point3D(v[i],v[i+1],v[i+2]));
                    uv.Add(new Point(v[i+3]*scale[0]+scale[2],1-v[i+4]*scale[1]-scale[3]));
                }
                var shape=new MeshGeometry3D { Positions=points, TextureCoordinates=uv, TriangleIndices=new Int32Collection(f) };
                var part=new GeometryModel3D(shape,material) {BackMaterial=material};
                if(IsWater(paint) && paint.length==0 && r.Layer=="environment")part.SetValue(SceneGpu.WaterSurfaceProperty,true);
                result.Children.Add(part);
            }
            result.Freeze();
            cache.Add(key,result);
            return result;
        }
        public List<Draw> Frame(Point3D eye,Vector3D direction,double aspect,HashSet<string> shown,Row selected,bool solo,CancellationToken token,int batch=0,double horizontalFov=48) {
            lock(gate) {
                token.ThrowIfCancellationRequested();
                PendingInstances=LoadedModels=0;
                return BuildFrame(eye,direction,aspect,shown,selected,solo,token,batch,horizontalFov);
            }
        }
        private List<Draw> BuildFrame(Point3D eye,Vector3D direction,double aspect,HashSet<string> shown,Row selected,bool solo,CancellationToken token,int batch,double horizontalFov) {
            if(solo) {
                var result=new List<Draw>();
                if(selected!=null && selected.Entry==null && selected.Zone==null) {
                    lock(gate) {
                        token.ThrowIfCancellationRequested();
                        result.Add(new Draw {Row=selected,Model=Meshes.ContainsKey(selected.Mesh)?Model(selected):null});
                    }
                }
                return result;
            }
            direction.Normalize();
            var right=Vector3D.CrossProduct(direction,Math.Abs(direction.Y)>.999999?new Vector3D(0,0,-1):new Vector3D(0,1,0)); right.Normalize();
            var up=Vector3D.CrossProduct(right,direction);
            if(cells==null)Reindex();
            stamp++;
            Candidates=0;
            // Retain a margin for motion during streaming, also on wide cameras.
            double sx=Math.Max(.53,Math.Tan(horizontalFov*Math.PI/360)*1.19);
            double sy=sx/aspect,nx=Math.Sqrt(1+sx*sx),ny=Math.Sqrt(1+sy*sy);
            var visible=new List<Draw>();
            foreach(var cell in cells) {
                token.ThrowIfCancellationRequested();
                var delta=cell.Center-eye;
                double depth=Vector3D.DotProduct(direction,delta),bound=cell.Radius;
                if((selected==null || (selected.Center-cell.Center).LengthSquared>bound*bound) &&
                    (depth+bound<0 || Math.Abs(Vector3D.DotProduct(delta,right))>depth*sx+bound*nx ||
                     Math.Abs(Vector3D.DotProduct(delta,up))>depth*sy+bound*ny))continue;
                Candidates+=cell.Items.Count;
                foreach(var r in cell.Items) {
                if(r.Hidden)continue;
                if (!shown.Contains(r.Layer)) continue;
                bool pick=r==selected;
                var v=r.Center-eye;
                double z=Vector3D.DotProduct(direction,v), radius=r.Radius;
                if(!pick) {
                    if(!r.Enabled || z+radius<0 || radius<z*.003 || Math.Abs(Vector3D.DotProduct(v,right))>z*sx+radius*nx ||
                        Math.Abs(Vector3D.DotProduct(v,up))>z*sy+radius*ny) continue;
                    if(r.Group!=0) {
                        LodSet set;
                        if(!lodSets.TryGetValue(r.Group,out set))continue;
                        if(set.Stamp!=stamp) {
                            double distance=(set.Center-eye).Length;
                            set.Chosen=selected!=null && selected.Group==r.Group?selected.Lod:
                                set.Select(distance,stamp);
                            set.Stamp=stamp;
                        }
                        if(r.Lod!=set.Chosen)continue;
                    }
                }
                visible.Add(new Draw {Row=r,Score=pick?1e9:radius/Math.Max(.5,v.Length)});
            }
            }
            var frame=new List<Draw>();
            // Widen the budget only for wide views. Otherwise a handful of nearby
            // high-detail props can evict an entire section of the ceiling or floor.
            double coverage=Math.Min(2.5,sx/.53);
            int vertexLimit=(int)(600000*coverage), instanceLimit=(int)(1100*coverage);
            int vertices=0,accepted=0;
            var decoding=System.Diagnostics.Stopwatch.StartNew();
            lock(gate) {
                foreach(var d in visible.OrderByDescending(c=>c.Score)) {
                    token.ThrowIfCancellationRequested();
                    var mesh=Meshes[d.Row.Mesh];
                    if(accepted>0 && vertices+mesh.count>vertexLimit) continue;
                    // Reserve the same visible set on every pass, including pending
                    // draws. Cached instances stay visible when the camera moves.
                    bool read=batch<=0 || LoadedModels==0 || d.Row==selected ||
                        (LoadedModels<batch && (LoadedModels<4 || decoding.ElapsedMilliseconds<22));
                    d.Model=Model(d.Row,read);
                    if(d.Model==null)PendingInstances++;
                    else frame.Add(d);
                    vertices+=mesh.count;
                    if(++accepted>=instanceLimit) break;
                }
                if(cache.Count>220) {
                    var keep=new HashSet<Model3DGroup>(frame.Select(d=>d.Model));
                    cache=cache.Where(p=>keep.Contains(p.Value)).ToDictionary(p=>p.Key,p=>p.Value);
                    var live=new HashSet<Material>(keep.SelectMany(g=>g.Children.Cast<GeometryModel3D>()).Select(m=>m.Material));
                    textures=textures.Where(p=>live.Contains(p.Value)).ToDictionary(p=>p.Key,p=>p.Value);
                }
            }
            if(shown.Contains("script") || shown.Contains("node")) {
                var nearby=new List<Draw>();
                foreach(var r in helpers) {
                    if(r.Hidden)continue;
                    if(!shown.Contains(r.Layer))continue;
                    var v=r.Center-eye;
                    double z=Vector3D.DotProduct(direction,v);
                    if(z<0 || Math.Abs(Vector3D.DotProduct(v,right))>z*.46 || Math.Abs(Vector3D.DotProduct(v,up))>z*.46/aspect)continue;
                    nearby.Add(new Draw {Row=r,Score=v.LengthSquared});
                }
                frame.AddRange(nearby.OrderBy(d=>d.Score).Take(240));
            }
            return frame.OrderBy(d=>d.Row.Layer=="collision"?2:d.Row.Title.IndexOf("grass",StringComparison.OrdinalIgnoreCase)>=0?1:0)
                .ThenByDescending(d=>(d.Row.Center-eye).LengthSquared).ToList();
        }
    }
}
