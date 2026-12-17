using System.Collections.Generic;
using UnityEngine;

namespace Svs.Skills;

internal static class HitRings
{
    private static readonly List<(GameObject ring, float start)> active = new();
    private static readonly Dictionary<uint, Mesh> meshes = new();
    private const float Lifetime = .45f;
    private const int Segments = 40;
    private static Material? material;
    private static Mesh Geometry(Color32 color, bool crown)
    {
        uint key = (uint)(color.r << 16 | color.g << 8 | color.b) | (crown ? 0x1000000u : 0u);
        if (meshes.TryGetValue(key, out var cached) && cached != null) return cached;
        var points = new Vector3[Segments * 2];
        var colors = new Color32[points.Length];
        var triangles = new int[Segments * 6];
        for (int i = 0; i < Segments; i++) {
            float angle = 2f * Mathf.PI * i / Segments;
            var radial = new Vector3(Mathf.Cos(angle), .28f * Mathf.Sin(angle), Mathf.Sin(angle));
            int inner = 2 * i, next = 2 * ((i + 1) % Segments), t = 6 * i;
            points[inner] = radial * .92f; points[inner + 1] = radial;
            if (crown) {
                bool tip = i % 5 == 0;
                points[inner] = radial * 1.15f;
                points[inner + 1] = radial * (tip ? 1.7f : 1.36f) + Vector3.up * (tip ? .85f : .15f);
            }
            colors[inner] = colors[inner + 1] = color;
            triangles[t] = inner; triangles[t + 1] = next; triangles[t + 2] = inner + 1;
            triangles[t + 3] = next; triangles[t + 4] = next + 1; triangles[t + 5] = inner + 1;
        }
        var mesh = new Mesh { name = crown ? "SVS.SkillHit.Corona" : "SVS.SkillHit.Ring", hideFlags = HideFlags.DontUnloadUnusedAsset };
        mesh.vertices = points; mesh.colors32 = colors; mesh.triangles = triangles;
        mesh.RecalculateNormals(); mesh.RecalculateBounds();
        meshes[key] = mesh;
        return mesh;
    }
    internal static void Before(RpgUnit __0, DbCalculateCharaResult __1, out uint __state)
    {
        __state = __0 != null && __1 != null && SkillApi.Ring(__1.UseSkill, out _) ? __0.GetNowHp() : uint.MaxValue;
    }
    internal static void After(RpgUnit __0, DbCalculateCharaResult __1, uint __state)
    {
        if (__state == uint.MaxValue || __0.GetNowHp() >= __state || !SkillApi.Ring(__1.UseSkill, out var color)) return;
        if (material == null) {
            var shader = Shader.Find("Sprites/Default");
            if (shader == null) return;
            material = new Material(shader) { name = "SVS.SkillHit.Material", hideFlags = HideFlags.DontUnloadUnusedAsset };
        }
        bool crown = DbSkillAccessor.IsSkillTypeExeDrive(__1.UseSkill);
        var mesh = Geometry(color, crown);
        var root = new GameObject("SVS.SkillHit." + __1.UseSkill.IdNumber);
        try {
            root.layer = __0.gameObject.layer;
            root.transform.position = __0.transform.position + Vector3.up * .8f;
            root.transform.localScale = Vector3.one * .55f;
            root.AddComponent<MeshFilter>().sharedMesh = mesh;
            root.AddComponent<MeshRenderer>().sharedMaterial = material;
            active.Add((root, Time.time));
            if (crown) ExeFlash.Show(color);
        } catch { UnityEngine.Object.Destroy(root); throw; }
    }
    internal static void Tick()
    {
        for (int i = active.Count - 1; i >= 0; i--) {
            var (ring, start) = active[i];
            float progress = (Time.time - start) / Lifetime;
            if (ring == null || progress >= 1) {
                if (ring != null) UnityEngine.Object.Destroy(ring);
                active.RemoveAt(i);
                continue;
            }
            ring.transform.localScale = Vector3.one * (.55f + 1.65f * progress);
        }
    }
    internal static void Clear()
    {
        ExeFlash.Clear();
        foreach (var entry in active) if (entry.ring != null) UnityEngine.Object.Destroy(entry.ring);
        active.Clear();
        foreach (var mesh in meshes.Values) if (mesh != null) UnityEngine.Object.Destroy(mesh);
        meshes.Clear();
        if (material != null) UnityEngine.Object.Destroy(material);
        material = null;
    }
}
