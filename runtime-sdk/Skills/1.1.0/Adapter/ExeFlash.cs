using UnityEngine;

namespace Svs.Skills;

// Keep the impact readable in the native EXE close-ups, which cut away from the target.
internal static class ExeFlash
{
    private const float Lifetime = .45f;
    private static float started = float.NegativeInfinity;
    private static Color tint;
    private static Texture2D? texture;

    internal static void Show(Color color)
    {
        tint = color;
        started = Time.unscaledTime;
    }

    private static Texture2D MakeTexture()
    {
        const int size = 96;
        var pixels = new Color32[size * size];
        for (int y = 0; y < size; y++) {
            for (int x = 0; x < size; x++) {
                float dx = (2f * x + 1f) / size - 1f;
                float dy = (2f * y + 1f) / size - 1f;
                float angle = Mathf.Atan2(dy, dx);
                float tip = Mathf.Pow(Mathf.Max(0, Mathf.Cos(8f * angle)), 3);
                float radius = Mathf.Sqrt(dx * dx + dy * dy);
                float edge = Mathf.Min(.66f + .30f * tip - radius, radius - .48f);
                byte alpha = (byte)(255f * Mathf.Clamp01(edge * size));
                pixels[y * size + x] = new Color32(255, 255, 255, alpha);
            }
        }
        var shape = new Texture2D(size, size, TextureFormat.RGBA32, false) {
            name = "SVS.EXE.ImpactFlash", wrapMode = TextureWrapMode.Clamp,
            hideFlags = HideFlags.DontUnloadUnusedAsset
        };
        shape.SetPixels32(pixels);
        shape.Apply(false, true);
        return shape;
    }

    internal static void Draw()
    {
        float progress = (Time.unscaledTime - started) / Lifetime;
        if (progress < 0f || progress >= 1f || Event.current.type != EventType.Repaint) return;
        if (texture == null) texture = MakeTexture();
        float size = Screen.height * .145f * (.92f + .25f * progress);
        var rect = new Rect(Screen.width * .78f - size / 2f, Screen.height * .68f - size / 2f, size, size);
        var previousColor = GUI.color;
        int previousDepth = GUI.depth;
        try {
            GUI.depth = -100;
            GUI.color = new Color(tint.r, tint.g, tint.b, Mathf.Clamp01((1f - progress) * 2f));
            GUI.DrawTexture(rect, texture);
        } finally {
            GUI.color = previousColor;
            GUI.depth = previousDepth;
        }
    }

    internal static void Clear()
    {
        started = float.NegativeInfinity;
        if (texture != null) UnityEngine.Object.Destroy(texture);
        texture = null;
    }
}
