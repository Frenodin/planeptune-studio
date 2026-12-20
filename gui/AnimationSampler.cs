using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.IO.Pipes;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed class AnimationSource
    {
        public ImportClip imported {get;set;}
        public string[] bundles { get; set; }
        public string[] meshes { get; set; }
        public string prefabBundle { get; set; }
        public string prefab { get; set; }
        public string controllerBundle { get; set; }
        public string controller { get; set; }
        public double floorY { get; set; }
        public AnimationMount[] mounts { get; set; }
    }

    internal sealed class ImportClip
    {
        public string[] expressions {get;set;}
        public string[] missingChannels {get;set;}
        public string[] notes {get;set;}
        public string effect {get;set;}
        public string effectPath {get;set;}
        public int fxTime {get;set;}
        public int frames {get;set;}
        public int bones {get;set;}
        public int influences {get;set;}
        public float step {get;set;}
        public string matrices {get;set;}
        public string joints {get;set;}
        public string weights {get;set;}
        public string points {get;set;}
        public int uvTracks {get;set;}
        public string uvPoints {get;set;}
        public string uvIndices {get;set;}
        public string uvOffsets {get;set;}
        public int materialTracks {get;set;}
        public string materialValues {get;set;}
        public bool materialLoop {get;set;}
    }

    internal sealed class AnimationMount
    {
        public string asset { get; set; }
        public string bundle { get; set; }
        public string parent { get; set; }
        public float[] position { get; set; }
        public float[] rotation { get; set; }
        public float[] scale { get; set; }
    }

    internal sealed class MotionClip
    {
        public string Name { get; set; }
        public string Label {
            get {
                if (Seconds==0) return Name;
                string kind=Name.Contains("_DG_Idle") ? "Ожидание" : Name.Contains("_BT_Idle") ? "Боевая стойка" :
                    Name.Contains("_Walk") ? "Ходьба" : Name.Contains("_Run") ? "Бег" : Name.Contains("_Jump") ? "Прыжок" :
                    Name.Contains("_ATK_") ? "Атака" : null;
                return kind==null ? Name : EditorText.T(kind)+" · "+Name;
            }
        }
        public float Seconds, Rate;
        public bool Loop;
        public override string ToString() { return Name; }
    }

    internal sealed class MeshPose
    {
        public Point3DCollection Points;
        public PointCollection Coordinates;
        public MatrixTransform3D Transform;
    }

    // One sampler belongs to one open model. Geometry stays in the WPF viewport.
    internal sealed class AnimationSampler : IDisposable
    {
        private readonly NamedPipeServerStream pipe;
        private readonly Process player;
        private readonly BinaryReader reader;
        private readonly BinaryWriter writer;
        private readonly int[] vertexCounts;
        private int disposed;
        private string motionKey;
        public MotionClip[] Clips { get; private set; }

        private readonly float[] poseMatrices,vertices,weights;
        private readonly int[] offsets;
        private readonly int influences;
        private readonly float[] uvPoints,uvOffsets;
        private readonly int[] uvIndices;
        private readonly ImportClip imported;
        private readonly float[] materialValues;
        private ImageBrush[] paints;
        private TranslateTransform[] shifts;
        public bool MaterialOnly {get{return imported!=null && imported.bones==0;}}
        public int MaterialTracks {get{return imported==null ? 0 : imported.materialTracks;}}

        private static float[] ReadValues(string encoded,int size){
            var bytes=Convert.FromBase64String(encoded);
            if(bytes.Length!=checked(size*4))throw new InvalidDataException("Motion dimensions");
            var result=new float[size];
            Buffer.BlockCopy(bytes,0,result,0,bytes.Length);
            return result;
        }
        private AnimationSampler(AnimationSource source,int[] counts){
            imported=source.imported;
            int n=counts.Single();
            influences=imported.influences==0 ? 4 : imported.influences;
            if(n<1 || n>250000 || !(imported.step>=.008f && imported.step<=1) ||
                imported.frames<2 || imported.frames>(MaterialOnly?7200:3600) ||
                (MaterialOnly ? MaterialTracks==0 || imported.uvTracks!=0 : imported.bones<2 || imported.bones>1024) ||
                MaterialTracks<0 || MaterialTracks>256 ||
                (influences!=4 && influences!=8) ||
                imported.frames*imported.bones>3600*129 || imported.uvTracks<0 || imported.uvTracks>257)
                throw new InvalidDataException("Motion limits");
            if(MaterialTracks>0){
                materialValues=ReadValues(imported.materialValues,imported.frames*MaterialTracks*3);
                for(int i=0;i<materialValues.Length;i++){
                    if(!(Math.Abs(materialValues[i])<100000))throw new InvalidDataException("Material value");
                }
            }
            Clips=new[]{new MotionClip{Name=source.controller,Seconds=imported.frames*imported.step,
                Rate=1/imported.step,Loop=!MaterialOnly || imported.materialLoop}};
            if(MaterialOnly)return;
            vertices=ReadValues(imported.points,n*3);
            weights=ReadValues(imported.weights,n*influences);
            offsets=ReadValues(imported.joints,n*influences).Select(v=>{
                if(!(v>=0 && v<imported.bones) || (int)v!=v)throw new InvalidDataException("Motion joint");
                return (int)v*12;
            }).ToArray();
            poseMatrices=ReadValues(imported.matrices,imported.frames*imported.bones*12);
            if(imported.uvTracks>0){
                uvPoints=ReadValues(imported.uvPoints,n*2);
                uvOffsets=ReadValues(imported.uvOffsets,imported.frames*imported.uvTracks*2);
                uvIndices=ReadValues(imported.uvIndices,n).Select(v=>{
                    if(!(v>=0 && v<imported.uvTracks) || (int)v!=v)throw new InvalidDataException("Motion UV index");
                    return (int)v*2;
                }).ToArray();
            }
        }
        // The original material and bitmap can be shared by other scenes.
        // Change just the tiled brush on this animated surface, once per frame.
        public void BindMaterials(GeometryModel3D[] parts){
            if(parts.Length!=MaterialTracks)throw new InvalidDataException("Material count");
            paints=new ImageBrush[parts.Length];
            shifts=new TranslateTransform[parts.Length];
            for(int i=0;i<parts.Length;i++){
                var part=parts[i];
                var paint=(DiffuseMaterial)part.Material;
                var source=(ImageBrush)paint.Brush;
                var shift=shifts[i]=new TranslateTransform();
                var brush=paints[i]=new ImageBrush(source.ImageSource) {
                    TileMode=source.TileMode,ViewportUnits=source.ViewportUnits,Viewport=source.Viewport,
                    Stretch=source.Stretch,Transform=shift };
                var animated=new DiffuseMaterial(brush);
                part.Material=animated;
                if(part.BackMaterial==paint)part.BackMaterial=animated;
            }
        }
        private int Frame(double seconds){
            return Math.Max(0,Math.Min(imported.frames-1,(int)Math.Floor(seconds/imported.step+1e-6)));
        }
        public void ApplyMaterials(double seconds){
            if(paints==null)return;
            int j=Frame(seconds)*MaterialTracks*3;
            for(int i=0;i<paints.Length;i++,j+=3){
                var shift=shifts[i];
                double x=-materialValues[j], y=-materialValues[j+1];
                double opacity=Math.Max(0,Math.Min(1,materialValues[j+2]));
                if(shift.X!=x)shift.X=x;
                if(shift.Y!=y)shift.Y=y;
                if(paints[i].Opacity!=opacity)paints[i].Opacity=opacity;
            }
        }
        private MeshPose[] SampleImported(double seconds){
            var m=poseMatrices;
            int frame=Frame(seconds);
            int start=frame*imported.bones*12;
            var pts=new Point3DCollection(vertices.Length/3);
            for(int i=0,v=0;i<vertices.Length;i+=3,v+=influences){
                float x=vertices[i],y=vertices[i+1],z=vertices[i+2];
                double px=0,py=0,pz=0;
                for(int k=v;k<v+influences;k++){
                    float w=weights[k];
                    if(w==0)continue;
                    int j=start+offsets[k];
                    px+=w*(x*m[j]+y*m[j+1]+z*m[j+2]+m[j+3]);
                    py+=w*(x*m[j+4]+y*m[j+5]+z*m[j+6]+m[j+7]);
                    pz+=w*(x*m[j+8]+y*m[j+9]+z*m[j+10]+m[j+11]);
                }
                pts.Add(new Point3D(px,py,pz));
            }
            pts.Freeze();
            var pose=new MeshPose{Points=pts};
            if(uvIndices!=null){
                int first=frame*imported.uvTracks*2;
                var uv=new PointCollection(uvIndices.Length);
                for(int i=0;i<uvIndices.Length;i++){
                    int at=first+uvIndices[i];
                    uv.Add(new Point(uvPoints[2*i]+uvOffsets[at],uvPoints[2*i+1]+uvOffsets[at+1]));
                }
                uv.Freeze();
                pose.Coordinates=uv;
            }
            return new[]{pose};
        }

        private AnimationSampler(string exe,int[] counts)
        {
            vertexCounts=counts;
            string name="PlaneptuneMotion-"+Guid.NewGuid().ToString("N");
            pipe=new NamedPipeServerStream(name,PipeDirection.InOut,1,PipeTransmissionMode.Byte,PipeOptions.Asynchronous);
            try {
                var start=new ProcessStartInfo(exe,"-batchmode -nographics -logFile NUL") {
                    UseShellExecute=false, CreateNoWindow=true, WindowStyle=ProcessWindowStyle.Hidden };
                start.EnvironmentVariables["PLANEPTUNE_MOTION_PIPE"]=name;
                player=Process.Start(start);
                reader=new BinaryReader(pipe,Encoding.UTF8,true);
                writer=new BinaryWriter(pipe,Encoding.UTF8,true);
            } catch { pipe.Dispose(); throw; }
        }

        public static AnimationSampler Open(string exe,AnimationSource source,int[] counts,CancellationToken cancel,string[] lookBones=null)
        {
            cancel.ThrowIfCancellationRequested();
            if(source.imported!=null)return new AnimationSampler(source,counts);
            if(lookBones!=null)counts=counts.Concat(new int[lookBones.Length]).ToArray();
            var client=new AnimationSampler(exe,counts);
            client.lookBones=lookBones;
            try {
                using (var limit=CancellationTokenSource.CreateLinkedTokenSource(cancel)) {
                    limit.CancelAfter(TimeSpan.FromSeconds(60));
                    using (limit.Token.Register(client.Dispose)) {
                        try {
                            client.Connect(source,limit.Token);
                            limit.Token.ThrowIfCancellationRequested();
                        } catch {
                            cancel.ThrowIfCancellationRequested();
                            if (limit.IsCancellationRequested) throw new TimeoutException(EditorText.T("Модуль анимации не ответил вовремя."));
                            throw;
                        }
                    }
                }
                return client;
            } catch { client.Dispose(); throw; }
        }

        private string[] lookBones;
        private void Connect(AnimationSource source,CancellationToken cancel)
        {
            var connection=pipe.BeginWaitForConnection(null,null);
            using (var ready=connection.AsyncWaitHandle) {
                while (!ready.WaitOne(120)) {
                    cancel.ThrowIfCancellationRequested();
                    if (player.HasExited) throw new IOException(EditorText.T("Не удалось запустить модуль анимации."));
                }
                pipe.EndWaitForConnection(connection);
            }
            var serializer=new JavaScriptSerializer();
            var json=serializer.Serialize(source);
            if(lookBones!=null){
                var data=serializer.Deserialize<Dictionary<string,object>>(json);
                data["lookBones"]=lookBones;
                json=serializer.Serialize(data);
            }
            motionKey=PreviewCache.Motion(json,(source.bundles??new string[0])
                .Concat(new[]{source.prefabBundle,source.controllerBundle})
                .Concat((source.mounts??new AnimationMount[0]).Select(m=>m.bundle)));
            writer.Write(json);
            writer.Flush();
            CheckResponse();
            int count=reader.ReadInt32();
            Clips=new MotionClip[count];
            for (int i=0;i<count;i++) Clips[i]=new MotionClip {Name=reader.ReadString(),Seconds=reader.ReadSingle(),
                Rate=reader.ReadSingle(),Loop=reader.ReadBoolean()};
        }

        private void CheckResponse()
        {
            string error=reader.ReadString();
            if (error.Length!=0) throw new InvalidDataException(error);
        }

        public MeshPose[] Sample(int index,double seconds)
        {
            if(MaterialOnly)return new MeshPose[0];
            if(imported!=null)return SampleImported(seconds);
            string key=motionKey+index+"/"+BitConverter.ToInt32(BitConverter.GetBytes((float)seconds),0);
            var hit=PreviewCache.Get<MeshPose[]>(key);
            if(hit!=null)return hit;
            writer.Write(index); writer.Write((float)seconds); writer.Flush();
            CheckResponse();
            var pose=new MeshPose[vertexCounts.Length];
            for (int i=0;i<pose.Length;i++) {
                int count=reader.ReadInt32();
                if (count!=-1 && count!=vertexCounts[i])
                    throw new InvalidDataException(EditorText.T("Число вершин в позе отличается от модели."));
                int size=count==-1 ? 12 : checked(count*3);
                var bytes=reader.ReadBytes(checked(size*4));
                if (bytes.Length!=size*4) throw new EndOfStreamException();
                var values=new float[size];
                Buffer.BlockCopy(bytes,0,values,0,bytes.Length);
                var mesh=pose[i]=new MeshPose();
                if (count==-1) {
                    mesh.Transform=new MatrixTransform3D(new Matrix3D(values[0],values[4],values[8],0,values[1],values[5],values[9],0,
                        values[2],values[6],values[10],0,values[3],values[7],values[11],1));
                    mesh.Transform.Freeze();
                } else {
                    var positions=new Point3DCollection(count);
                    for (int n=0;n<size;n+=3) positions.Add(new Point3D(values[n],values[n+1],values[n+2]));
                    positions.Freeze();
                    mesh.Points=positions;
                }
            }
            PreviewCache.Put(key,pose,pose.Sum(m=>512L+(m.Points==null?0:m.Points.Count*24L)));
            return pose;
        }

        public void Dispose()
        {
            if (Interlocked.Exchange(ref disposed,1)!=0) return;
            if(imported!=null)return;
            try { if (!player.HasExited) player.Kill(); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
            finally { pipe.Dispose(); player.Dispose(); }
        }
    }
}
