using System;
using System.Reflection;
using UnityEngine;
using Object=UnityEngine.Object;

namespace Svs.Editor.Room;

// The arrival walk on 102001 leaves the leader at (-3.81, 0, 1.84), facing up the path.
internal sealed class ForestEntrance : IDisposable
{
    internal const uint Map=102001;
    internal static readonly Vector3 Target=new(-4f,2.85f,5.8f);
    private GameObject? gate;
    private Mesh? ring;
    private Material? material;
    private Camera? view;
    private CharacterController? body;
    private IntPtr fieldId, leaderId;
    private bool latched, nearby;
    private bool triedFlight;
    private Func<bool>? flight;

    internal bool Approach(DungeonMain? field)
    {
        if (field==null || field.unit_control_==null || DbPlayerCore.GetNowGamePartID()!=GamePartID.DUNGEON ||
            RpgCore.GetDungeonDatabase()?.IdNumber!=Map) {
            if (fieldId!=IntPtr.Zero) Dispose();
            return false;
        }
        if (fieldId!=field.Pointer) { Dispose(); fieldId=field.Pointer; }
        if (!field.IsReadyUI()) { nearby=false; return false; }
        if (gate==null) Create(field);
        var leader=field.unit_control_;
        if (body==null || leaderId!=leader.Pointer) {
            body=leader.GetComponentInChildren<CharacterController>(true); leaderId=leader.Pointer;
        }
        if (body==null || !body.enabled || !body.gameObject.activeInHierarchy) { nearby=false; return false; }
        var delta=body.transform.position-Target;
        float distance=delta.x*delta.x+delta.z*delta.z, height=Mathf.Abs(delta.y);
        nearby=distance<18*18 && field.IsEventEnd() && !field.dungeon_pause_ && !field.IsEncounterBattle();
        view=nearby?field.map_camera_collision_?.camera_:null;
        if (gate!=null && view!=null) {
            var facing=view.transform.position-gate.transform.position; facing.y=0;
            if (facing.sqrMagnitude>.01f) gate.transform.rotation=Quaternion.LookRotation(facing);
        }
        if (distance>2.1f*2.1f || height>1.45f) latched=false;
        if (latched || !nearby || distance>1.15f*1.15f || height>.91f) return false;
        if (!triedFlight) {
            // Use the flight mod's own airborne state when it is present. Other flight mods
            // can still enter with an airborne physical capsule at the same elevation.
            triedFlight=true;
            var getter=Type.GetType("SvsFix.FieldFlight, SvsFix",false)?.GetProperty("LeaderAirborne",
                BindingFlags.Static|BindingFlags.Public|BindingFlags.NonPublic)?.GetGetMethod(true);
            if (getter!=null) flight=getter.CreateDelegate<Func<bool>>();
        }
        return flight!=null ? flight() : !body.isGrounded;
    }

    internal void Latch() { latched=true; nearby=false; }

    private void Create(DungeonMain field)
    {
        var shader=Shader.Find("Sprites/Default") ?? Shader.Find("Universal Render Pipeline/Unlit");
        if (shader==null) throw new InvalidOperationException("No shader for the developer room entrance");
        material=new Material(shader);
        const int steps=64;
        var vertices=new Vector3[steps*4];
        var colors=new Color32[vertices.Length];
        var triangles=new int[steps*24];
        for (int i=0;i<steps;i++) {
            float angle=i*2*Mathf.PI/steps;
            var radial=new Vector3(Mathf.Cos(angle),Mathf.Sin(angle),0);
            int j=i*4, next=((i+1)%steps)*4;
            for (int band=0;band<2;band++) {
                int k=j+band*2, n=next+band*2, t=i*24+band*12;
                float radius=band==0?1.12f:1.28f, width=band==0?.095f:.038f;
                vertices[k]=radial*(radius-width); vertices[k+1]=radial*radius;
                colors[k]=colors[k+1]=band==0?new Color32(86,237,253,247):new Color32(211,162,255,235);
                triangles[t]=k; triangles[t+1]=k+1; triangles[t+2]=n;
                triangles[t+3]=n; triangles[t+4]=k+1; triangles[t+5]=n+1;
                for (int p=0;p<6;p+=3) {
                    triangles[t+6+p]=triangles[t+p]; triangles[t+7+p]=triangles[t+p+2]; triangles[t+8+p]=triangles[t+p+1];
                }
            }
        }
        ring=new Mesh {name="Planeptune Studio · Portal",vertices=vertices,colors32=colors,triangles=triangles};
        ring.RecalculateBounds();
        gate=new GameObject("Planeptune Studio · Forest entrance");
        gate.transform.SetParent(field.transform,false);
        gate.transform.position=Target+Vector3.up*.45f;
        gate.AddComponent<MeshFilter>().sharedMesh=ring; gate.AddComponent<MeshRenderer>().sharedMaterial=material;
        RoomPackage.Note(FormattableString.Invariant($"entrance.ready|map={Map}|x={Target.x}|y={Target.y}|z={Target.z}"));
    }

    internal void Draw(bool english)
    {
        if (!nearby || gate==null || view==null) return;
        var p=view.WorldToScreenPoint(gate.transform.position-Vector3.up*1.35f);
        if (p.z<=0 || p.x<0 || p.x>Screen.width || p.y<0 || p.y>Screen.height) return;
        float width=Mathf.Min(236,Screen.width);
        GUI.Box(new Rect(Mathf.Clamp(p.x-width/2,0,Screen.width-width),Mathf.Clamp(Screen.height-p.y+4,4,Screen.height-44),width,40),
            english?"Developer room\nFly into the ring":"Комната разработчика\nВлетите в кольцо");
    }
    public void Dispose()
    {
        if (gate!=null) Object.Destroy(gate);
        if (material!=null) Object.Destroy(material);
        if (ring!=null) Object.Destroy(ring);
        gate=null; material=null; ring=null; body=null; view=null; fieldId=leaderId=IntPtr.Zero; latched=nearby=false;
    }
}
