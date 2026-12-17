using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;
using BepInEx;
using BepInEx.Logging;
using UnityEngine;

namespace Svs.Extender;

internal static class BuildProfile
{
    private const string Metadata = "neptunia-sisters-vs-sisters_Data/il2cpp_data/Metadata/global-metadata.dat";

    internal static string? Identify(ManualLogSource log)
    {
        try {
            string directory = Path.GetDirectoryName(typeof(CorePlugin).Assembly.Location)!;
            using var document = JsonDocument.Parse(File.ReadAllText(Path.Combine(directory, "supported-build.json")));
            var profile = document.RootElement;
            string Value(string key) => profile.GetProperty(key).GetString() ?? throw new InvalidDataException(key);
            string build = Value("build");
            if (string.IsNullOrWhiteSpace(build)) throw new InvalidDataException("missing build ID");
            bool matches = true;
            void Check(string name, string expected, string actual)
            {
                if (string.Equals(expected, actual, StringComparison.Ordinal)) {
                    log.LogInfo($"SVS_SDK|match|{name}|{actual}");
                } else {
                    matches = false;
                    log.LogWarning($"SVS_SDK|mismatch|{name}|{expected}|{actual}");
                }
            }
            void CheckFile(string file, string key)
            {
                string path = Path.Combine(Paths.GameRootPath, file);
                using var input = File.OpenRead(path);
                using var sha = SHA256.Create();
                Check(file, Value(key), Convert.ToHexString(sha.ComputeHash(input)).ToLowerInvariant());
            }
            Check("unity", Value("unity"), Application.unityVersion);
            Check("architecture", "X64", RuntimeInformation.ProcessArchitecture.ToString());
            CheckFile("GameAssembly.dll", "gameAssembly");
            CheckFile(Metadata, "metadata");
            log.LogInfo(matches ? $"SVS_SDK|build|{build}" : "SVS_SDK|build|unknown");
            return matches ? build : null;
        } catch (Exception ex) {
            log.LogWarning($"SVS_SDK|profile-error|{ex.GetType().Name}|{ex.Message}");
            return null;
        }
    }
}
