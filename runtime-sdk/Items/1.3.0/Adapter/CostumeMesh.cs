using System;
using System.Globalization;
using System.IO;
using System.Text.Json;
using UnityEngine;

namespace Svs.Items;

internal sealed class CostumeMesh
{
    internal readonly string Key, Prefab, Bone;
    internal readonly string? TransPrefab;
    internal readonly uint Character, BodyModel;
    internal readonly DefDatabase.EquipSlot Slot;
    private readonly Vector3[] vertices;
    private readonly Color32[] colors;
    private readonly int[] triangles;
    private Mesh? mesh;
    private Material? cloth;

    internal CostumeMesh(string key, string json, DefDatabase.EquipSlot slot)
    {
        Key = key;
        Slot = slot;
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        if (root.GetProperty("format").GetInt32() != 1) throw new InvalidDataException("Unknown costume mesh format");
        Character = root.GetProperty("character").GetUInt32();
        BodyModel = root.GetProperty("bodyModel").GetUInt32();
        Prefab = root.GetProperty("prefab").GetString() ?? "";
        if (slot == DefDatabase.EquipSlot.WEAPON && root.TryGetProperty("transPrefab", out var transPrefab))
            TransPrefab = transPrefab.GetString();
        Bone = root.GetProperty("bone").GetString() ?? "";
        var points = root.GetProperty("vertices");
        var indices = root.GetProperty("triangles");
        if (Character == 0 || BodyModel == 0 || Prefab.Length == 0 || Bone.Length == 0 ||
            points.GetArrayLength() is < 3 or > 65535 || indices.GetArrayLength() is < 3 or > 393210 ||
            indices.GetArrayLength() % 3 != 0) throw new InvalidDataException("Invalid costume mesh header");
        vertices = new Vector3[points.GetArrayLength()];
        colors = new Color32[vertices.Length];
        int i = 0;
        foreach (var p in points.EnumerateArray()) {
            if (p.GetArrayLength() != 4) throw new InvalidDataException("Expected x, y, z and RGB");
            var v = new Vector3(p[0].GetSingle(), p[1].GetSingle(), p[2].GetSingle());
            string rgb = p[3].GetString() ?? "";
            if (!float.IsFinite(v.sqrMagnitude) || rgb.Length != 6 ||
                !uint.TryParse(rgb, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out uint color))
                throw new InvalidDataException("Invalid costume vertex");
            vertices[i] = v;
            colors[i++] = new Color32((byte)(color >> 16), (byte)(color >> 8), (byte)color, 255);
        }
        triangles = new int[indices.GetArrayLength()];
        i = 0;
        foreach (var index in indices.EnumerateArray()) {
            int n = index.GetInt32();
            if ((uint)n >= vertices.Length) throw new InvalidDataException("Costume triangle outside vertex list");
            triangles[i++] = n;
        }
    }

    internal void Prepare()
    {
        if (mesh != null && cloth != null) return;
        Release();
        var shader = Shader.Find("Sprites/Default");
        if (shader == null) throw new InvalidDataException("Missing shader Sprites/Default");
        // The title can unload unused assets before any character wears this item.
        mesh = new Mesh { name = Key + ".mesh", hideFlags = HideFlags.DontUnloadUnusedAsset };
        mesh.vertices = vertices;
        mesh.colors32 = colors;
        mesh.triangles = triangles;
        mesh.RecalculateNormals();
        mesh.RecalculateBounds();
        string suffix = Slot switch {
            DefDatabase.EquipSlot.ARMOR => ".metal",
            DefDatabase.EquipSlot.WEAPON => ".prism",
            _ => ".cloth"
        };
        cloth = new Material(shader) { name = Key + suffix, hideFlags = HideFlags.DontUnloadUnusedAsset };
    }

    internal GameObject Attach(Transform joint, int layer)
    {
        Prepare();
        var obj = new GameObject(Key);
        try {
            obj.layer = layer;
            obj.transform.SetParent(joint, false);
            obj.AddComponent<MeshFilter>().sharedMesh = mesh;
            obj.AddComponent<MeshRenderer>().sharedMaterial = cloth;
            return obj;
        } catch { UnityEngine.Object.Destroy(obj); throw; }
    }

    internal void Release()
    {
        if (cloth != null) UnityEngine.Object.Destroy(cloth);
        if (mesh != null) UnityEngine.Object.Destroy(mesh);
        cloth = null;
        mesh = null;
    }
}
