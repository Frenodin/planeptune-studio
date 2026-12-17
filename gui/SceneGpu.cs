using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Svs.ModManager {
    // All native resources are owned by one open inspector. The CPU visual
    // tree remains the source of truth for ray tests, transforms and edits.
    internal sealed class SceneGpu : IDisposable {
        const string Native="SceneGpu.dll";
        [StructLayout(LayoutKind.Sequential)]
        struct Batch {
            public IntPtr mesh,texture;
            public int first,count,alpha;
        }
        [DllImport(Native)] static extern int startScene(IntPtr hwnd,out IntPtr dev);
        [DllImport(Native)] static extern int sizeScene(IntPtr dev,int w,int h,out IntPtr surface);
        [DllImport(Native)] static extern int drawSceneLit(IntPtr dev,float[] camera,float[] transforms,int n,Batch[] groups,int count);
        [DllImport(Native)] static extern int drawWorldLit(IntPtr dev,float[] camera,float[] transforms,int n,Batch[] groups,int count);
        [DllImport(Native)] static extern int worldPasses(IntPtr dev);
        [DllImport(Native)] static extern int makeMesh(IntPtr dev,float[] xyz,int n,int[] indices,int m,out IntPtr mesh);
        [DllImport(Native)] static extern int makeTexture(IntPtr dev,int w,int h,byte[] pixels,out IntPtr tex,int compress,out int rms100);
        [DllImport(Native)] static extern void dropMesh(IntPtr mesh);
        [DllImport(Native)] static extern void dropTexture(IntPtr tex);
        [DllImport(Native)] static extern long sceneMemory(IntPtr dev);
        public long Memory {get {return dev==IntPtr.Zero?0:sceneMemory(dev);}}
        [DllImport(Native)] static extern void clearScene(IntPtr dev);
        [DllImport(Native)] static extern int parkScene(IntPtr dev);
        [DllImport(Native)] static extern void stopScene(IntPtr dev);
        // Only the device and compiled shaders survive a trip back to the catalog.
        // Never keep a D3DImage, UI controls or models alive through this cache.
        internal sealed class DeviceCache : IDisposable {
            private IntPtr idle, owner;
            private bool closed;
            internal IntPtr Rent(IntPtr hwnd) {
                if (closed) throw new ObjectDisposedException("Map window");
                if (idle != IntPtr.Zero && hwnd != owner) { stopScene(idle); idle = IntPtr.Zero; }
                owner = hwnd;
                var result = idle;
                idle = IntPtr.Zero;
                return result;
            }
            internal bool Return(IntPtr device) {
                if (closed || idle != IntPtr.Zero) return false;
                try { if (parkScene(device) < 0) return false; }
                catch (EntryPointNotFoundException) { return false; } // older standalone SceneGpu.dll
                idle = device;
                return true;
            }
            public void Dispose() {
                closed = true;
                if (idle != IntPtr.Zero) { stopScene(idle); idle = IntPtr.Zero; }
            }
        }
        private class Resource {
            public IntPtr Handle;
            public int Frame,Bytes,Saved;
        }
        private struct Item {
            public IntPtr Mesh,Texture;
            public Matrix3D World;
            public Color Color;
            public bool Unlit,Water;
            public double Depth,Level;
        }
        private readonly Dictionary<MeshGeometry3D,Resource> meshes=new Dictionary<MeshGeometry3D,Resource>();
        private readonly Dictionary<string,Resource> images=new Dictionary<string,Resource>();
        private readonly System.Runtime.CompilerServices.ConditionalWeakTable<BitmapSource,string> signatures=
            new System.Runtime.CompilerServices.ConditionalWeakTable<BitmapSource,string>();
        private readonly List<Item> items=new List<Item>(),transparent=new List<Item>();
        private readonly float[] view=new float[48];
        // Upload buffers are scratch only. Native creation copies the data
        // synchronously and may pack the supplied arrays in place.
        private float[] vertices=new float[0];
        private int[] indices=new int[0];
        private byte[] pixels=new byte[0];
        private float[] data=new float[0];
        private Batch[] groups=new Batch[0];
        private int frame,width,height;
        private IntPtr dev,white;
        private readonly D3DImage image=new D3DImage();
        public int Count, Calls, TextureKiB, SavedKiB, Culled;
        private double farPlane;
        private bool terrain,water;
        public int Passes;
        public ModelVisual3D Shade,Mirror;
        public readonly HashSet<ModelVisual3D> Water=new HashSet<ModelVisual3D>();
        public double Plane,ShadowStrength;
        public bool World;
        public bool MapEffects;
        public static readonly DependencyProperty WaterSurfaceProperty=
            DependencyProperty.RegisterAttached("WaterSurface",typeof(bool),typeof(SceneGpu),new PropertyMetadata(false));
        private double mirrorDistance;
        private double eyeHeight;
        private ModelVisual3D environment;
        public Image Host;
        private static void Check(int hr) {if(hr<0)Marshal.ThrowExceptionForHR(hr);}
        public void Open(Window window,Image host,ModelVisual3D geometry) {
            Open(window,host,geometry,null);
        }
        internal void Open(Window window,Image host,ModelVisual3D geometry,DeviceCache cache) {
            environment=geometry;
            Host=host;
            var hwnd = new WindowInteropHelper(window).Handle;
            if (cache != null) dev = cache.Rent(hwnd);
            if (dev == IntPtr.Zero) Check(startScene(hwnd,out dev));
            int unused;
            Check(makeTexture(dev,1,1,new byte[]{255,255,255,255},out white,0,out unused));
            Host.Source=image;
        }
        private IntPtr Upload(MeshGeometry3D mesh) {
            Resource entry;
            if(!meshes.TryGetValue(mesh,out entry)) {
                var points=mesh.Positions;var uv=mesh.TextureCoordinates;
                int n=points.Count;
                int size=mesh.TriangleIndices.Count==0?n:mesh.TriangleIndices.Count;
                if(indices.Length<size)indices=new int[size];
                if(mesh.TriangleIndices.Count==0){for(int j=0;j<size;j++)indices[j]=j;}
                else mesh.TriangleIndices.CopyTo(indices,0);
                if(vertices.Length<checked(n*8))vertices=new float[n*8];
                else Array.Clear(vertices,0,n*8);
                for(int i=0;i<n;++i) {
                    var p=points[i];int k=i*8;
                    vertices[k]=(float)p.X;vertices[k+1]=(float)p.Y;vertices[k+2]=(float)p.Z;
                    if(i<uv.Count) {var t=uv[i];vertices[k+3]=(float)t.X;vertices[k+4]=(float)t.Y;}
                }
                entry=new Resource();
                Check(makeMesh(dev,vertices,n,indices,size,out entry.Handle));
                meshes.Add(mesh,entry);
            }
            entry.Frame=frame;
            return entry.Handle;
        }
        private IntPtr Upload(BitmapSource texture) {
            Resource entry;
            string signature;
            int w=texture.PixelWidth,h=texture.PixelHeight,length=checked(w*h*4);
            bool known=signatures.TryGetValue(texture,out signature);
            string key=(terrain?"terrain:":"full:")+signature;
            if(!known || !images.TryGetValue(key,out entry)) {
                if(pixels.Length<length)pixels=new byte[length];
                BitmapSource bgra=texture.Format==PixelFormats.Bgra32?texture:
                    new FormatConvertedBitmap(texture,PixelFormats.Bgra32,null,0);
                bgra.CopyPixels(pixels,w*4,0);
                if(!known){
                    using(var digest=System.Security.Cryptography.SHA256.Create())
                        signature=w+"x"+h+":"+Convert.ToBase64String(digest.ComputeHash(pixels,0,length));
                    if(texture.IsFrozen)signatures.Add(texture,signature);
                    key=(terrain?"terrain:":"full:")+signature;
                }
                if(!images.TryGetValue(key,out entry)){
                    entry=new Resource();
                    int error;
                    Check(makeTexture(dev,w,h,pixels,out entry.Handle,terrain?1:0,out error));
                    entry.Bytes=error<0?length:error>=1000?length/4:length/8;
                    entry.Saved=length-entry.Bytes;
                    images.Add(key,entry);
                }
            }
            entry.Frame=frame;
            return entry.Handle;
        }
        private void Collect(Model3D model,Matrix3D parent) {
            if(model==null || model is Light)return;
            var world=model.Transform.Value*parent;
            var group=model as Model3DGroup;
            if(group!=null){
                foreach(var child in group.Children){
                    // Bounds already include the child's local transform.
                    if(Outside(child.Bounds,world)){Culled++;continue;}
                    Collect(child,world);
                }
                return;
            }
            var part=model as GeometryModel3D;
            if(part==null)return;
            var mesh=part.Geometry as MeshGeometry3D;
            if(mesh==null || mesh.Positions.Count<3)return;
            if(World && terrain && part.BackMaterial==null && eyeHeight>=world.Transform(part.Geometry.Bounds.Location).Y+part.Geometry.Bounds.SizeY)return;
            var diffuse=part.Material as DiffuseMaterial;
            var emit=part.Material as EmissiveMaterial;
            var materials=part.Material as MaterialGroup;
            if(materials!=null){diffuse=materials.Children.OfType<DiffuseMaterial>().FirstOrDefault();emit=materials.Children.OfType<EmissiveMaterial>().FirstOrDefault();}
            Brush brush=diffuse!=null?diffuse.Brush:emit!=null?emit.Brush:null;
            if(brush==null || brush.Opacity<=0)return;
            var bitmap=brush as ImageBrush;
            var solid=brush as SolidColorBrush;
            var color=solid==null?Colors.White:solid.Color;
            color.A=(byte)Math.Round(color.A*brush.Opacity);
            if(color.A==0)return;
            var tex=bitmap==null?null:bitmap.ImageSource as BitmapSource;
            var item=new Item {Mesh=Upload(mesh),Texture=tex==null?white:Upload(tex),World=world,Color=color,Unlit=emit!=null,Water=water};
            if(color.A<255) {
                var bounds=part.Geometry.Bounds;
                var center=world.Transform(bounds.Location+new Vector3D(bounds.SizeX,bounds.SizeY,bounds.SizeZ)*.5);
                double height=Math.Abs(world.M12)*bounds.SizeX+Math.Abs(world.M22)*bounds.SizeY+Math.Abs(world.M32)*bounds.SizeZ;
                item.Depth=view[8]*center.X+view[9]*center.Y+view[10]*center.Z+view[11];
                // A river may span multiple levels. Never mirror a waterfall or a sloping mesh.
                if(MapEffects && terrain && height<.01 && center.Y<eyeHeight &&
                    (bool)part.GetValue(WaterSurfaceProperty)){
                    item.Level=center.Y;item.Water=true;
                    if(eyeHeight-center.Y<mirrorDistance){mirrorDistance=eyeHeight-center.Y;Plane=center.Y;}
                }
                transparent.Add(item);
            }
            else items.Add(item);
        }
        // Prefabs and actor variants are loaded independently of the terrain
        // index. Reject their world-space bounds before allocating GPU resources.
        private bool Outside(Rect3D bounds,Matrix3D world) {
            if(bounds.IsEmpty)return true;
            var c=world.Transform(new Point3D(bounds.X+bounds.SizeX*.5,bounds.Y+bounds.SizeY*.5,bounds.Z+bounds.SizeZ*.5));
            double r=.5*(bounds.SizeX*world.Transform(new Vector3D(1,0,0)).Length+
                bounds.SizeY*world.Transform(new Vector3D(0,1,0)).Length+
                bounds.SizeZ*world.Transform(new Vector3D(0,0,1)).Length);
            double z=view[8]*c.X+view[9]*c.Y+view[10]*c.Z+view[11];
            if(z+r<0 || (farPlane>0 && z-r>farPlane))return true;
            for(int i=0;i<8;i+=4){
                double x=view[i]*c.X+view[i+1]*c.Y+view[i+2]*c.Z+view[i+3];
                double norm=Math.Sqrt(view[i]*view[i]+view[i+1]*view[i+1]+view[i+2]*view[i+2]);
                if(Math.Abs(x)>z*1.35+r*(norm+1.35))return true;
            }
            return false;
        }
        private void Collect(ModelVisual3D visual,Matrix3D parent) {
            var world=visual.Transform.Value*parent;
            if(!world.HasInverse)return;
            if(visual.Content!=null){if(Outside(visual.Content.Bounds,world))Culled++;else Collect(visual.Content,world);}
            foreach(ModelVisual3D child in visual.Children)Collect(child,world);
        }
        private static int Compare(Item a,Item b) {
            int c=a.Texture.ToInt64().CompareTo(b.Texture.ToInt64());
            return c!=0?c:a.Mesh.ToInt64().CompareTo(b.Mesh.ToInt64());
        }
        private void Prepare(Viewport3D viewport) {
            frame++;Culled=0;items.Clear();transparent.Clear();
            mirrorDistance=Double.PositiveInfinity;
            foreach(ModelVisual3D visual in viewport.Children){
                if(visual==Shade || visual==Mirror)continue;
                water=Water.Contains(visual);
                terrain=visual==environment;
                Collect(visual,Matrix3D.Identity);
            }
            foreach(var pair in meshes.Where(p=>p.Value.Frame!=frame).ToArray()){
                dropMesh(pair.Value.Handle);meshes.Remove(pair.Key);
            }
            foreach(var pair in images.Where(p=>p.Value.Frame!=frame).ToArray()){
                dropTexture(pair.Value.Handle);images.Remove(pair.Key);
            }
            if(vertices.Length>524288)vertices=new float[0];
            if(indices.Length>524288)indices=new int[0];
            if(pixels.Length>1048576)pixels=new byte[0];
            TextureKiB=SavedKiB=0;
            foreach(var value in images.Values){
                TextureKiB+=value.Bytes/1024;SavedKiB+=value.Saved/1024;
            }
            items.Sort(Compare);
            if(!World)transparent.Sort((a,b)=>b.Depth.CompareTo(a.Depth));
            items.AddRange(transparent);
            Count=items.Count;Calls=0;
            if(Count>groups.Length){groups=new Batch[Count+256];data=new float[groups.Length*16];}
            for(int i=0;i<Count;i++) {
                var item=items[i];var w=item.World;var c=item.Color;
                if(MapEffects && Math.Abs(item.Level-Plane)>.01)item.Water=false;
                int alpha=c.A==255?0:1;
                if(Calls==0 || groups[Calls-1].mesh!=item.Mesh || groups[Calls-1].texture!=item.Texture ||
                    groups[Calls-1].alpha!=alpha)
                    groups[Calls++]=new Batch {mesh=item.Mesh,texture=item.Texture,first=i,alpha=alpha};
                groups[Calls-1].count++;
                int k=i*16;
                data[k++]=(float)w.M11;data[k++]=(float)w.M21;data[k++]=(float)w.M31;data[k++]=(float)w.OffsetX;
                data[k++]=(float)w.M12;data[k++]=(float)w.M22;data[k++]=(float)w.M32;data[k++]=(float)w.OffsetY;
                data[k++]=(float)w.M13;data[k++]=(float)w.M23;data[k++]=(float)w.M33;data[k++]=(float)w.OffsetZ;
                data[k++]=c.R/255f;data[k++]=c.G/255f;data[k++]=c.B/255f;data[k]=item.Water?2+c.A/255f:c.A/(item.Unlit?-255f:255f);
            }
        }
        private void Axis(int i,Vector3D a,Point3D eye) {
            view[i]=(float)a.X;view[i+1]=(float)a.Y;view[i+2]=(float)a.Z;
            view[i+3]=(float)-Vector3D.DotProduct(a,(Vector3D)eye);
        }
        private static readonly float[] standardLight={.615f,.665f,.68f,0,1,1,1,.95f,.45f,.9f,.35f,0,0,0,0,0};
        public void Render(Viewport3D viewport,bool rebuild,float[] lighting) {
            Array.Copy(lighting??standardLight,0,view,16,16);
            if(!image.IsFrontBufferAvailable)throw new InvalidOperationException("D3DImage unavailable");
            var dpi=VisualTreeHelper.GetDpi(Host);
            int w=(int)Math.Round(viewport.ActualWidth*dpi.DpiScaleX),h=(int)Math.Round(viewport.ActualHeight*dpi.DpiScaleY);
            if(w<1 || h<1)return;

            var camera=(PerspectiveCamera)viewport.Camera;
            var dir=camera.LookDirection;dir.Normalize();
            var right=Vector3D.CrossProduct(dir,camera.UpDirection);right.Normalize();
            double sx=1/Math.Tan(camera.FieldOfView*Math.PI/360);
            eyeHeight=camera.Position.Y;
            Axis(0,right*sx,camera.Position);
            Axis(4,Vector3D.CrossProduct(right,dir)*(sx*w/h),camera.Position);
            Axis(8,dir,camera.Position);
            double near=camera.NearPlaneDistance,far=camera.FarPlaneDistance;
            if(Double.IsInfinity(far))far=1000000;
            farPlane=far;
            view[12]=(float)(far/(far-near));view[13]=(float)(-near*far/(far-near));
            if(Host.Source==null)Host.Source=image;
            if(rebuild)Prepare(viewport);
            image.Lock();
            try {
                if(w!=width || h!=height){
                    IntPtr surface;
                    image.SetBackBuffer(D3DResourceType.IDirect3DSurface9,IntPtr.Zero);
                    Check(sizeScene(dev,w,h,out surface));
                    image.SetBackBuffer(D3DResourceType.IDirect3DSurface9,surface);
                    width=w;height=h;
                }
                if(World || MapEffects){
                    var light=new Vector3D(view[24],view[25],view[26]);light.Normalize();
                    var x=Vector3D.CrossProduct(Math.Abs(light.Y)>.99?new Vector3D(1,0,0):new Vector3D(0,1,0),light);
                    x.Normalize();
                    var y=Vector3D.CrossProduct(light,x);
                    var center=camera.Position+camera.LookDirection;
                    double radius=Math.Max(8,Math.Min(240,camera.LookDirection.Length*1.35));
                    Axis(32,x/radius,center);Axis(36,y/radius,center);Axis(40,-light/(8*radius),center);
                    view[35]=(float)(Math.Round(view[35]*1024)/1024);
                    view[39]=(float)(Math.Round(view[39]*1024)/1024);
                    view[45]=(World?Water.Count>0:!Double.IsInfinity(mirrorDistance))?1:0;
                    view[46]=(float)Plane;view[47]=(float)ShadowStrength;
                    Check(drawWorldLit(dev,view,data,Count,groups,Calls));
                    Passes=worldPasses(dev);
                }else {Check(drawSceneLit(dev,view,data,Count,groups,Calls));Passes=0;}
                image.AddDirtyRect(new Int32Rect(0,0,w,h));
            } finally {image.Unlock();}
        }
        public void Clear() {
            Host.Source=null;
            foreach(var r in meshes.Values)dropMesh(r.Handle);
            foreach(var r in images.Values)dropTexture(r.Handle);
            items.Clear();transparent.Clear();meshes.Clear();images.Clear();
            Count=Calls=TextureKiB=SavedKiB=0;
            data=new float[0];groups=new Batch[0];vertices=new float[0];indices=new int[0];pixels=new byte[0];
            items.TrimExcess();transparent.TrimExcess();
            clearScene(dev);
        }
        public void Dispose() { Release(null); }
        internal void Release(DeviceCache cache) {
            if(dev==IntPtr.Zero)return;
            bool detached=false;
            try {
                if(Host!=null)Host.Source=null;
                if(width>0){
                    image.Lock();
                    try{image.SetBackBuffer(D3DResourceType.IDirect3DSurface9,IntPtr.Zero);}
                    finally{image.Unlock();}
                }
                detached=true;
            } finally {
                foreach(var r in meshes.Values)dropMesh(r.Handle);
                foreach(var r in images.Values)dropTexture(r.Handle);
                dropTexture(white);
                var device=dev;dev=IntPtr.Zero;
                if(!detached || cache==null || !cache.Return(device))stopScene(device);
            }
        }
    }
}
