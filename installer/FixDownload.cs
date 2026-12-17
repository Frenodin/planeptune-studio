using Svs.ModManager;
using System;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace Studio.Setup {
    internal static class FixDownload {
        // Keep this release and the supported DLL in FixRequirement in sync.
        internal const string Name = "SVS-Fix-1.0.0-Setup-x64.exe";
        internal const string Source = "https://github.com/Frenodin/neptunia-svs-fix/releases/download/v1.0.0/" + Name;
        internal const long Bytes = 71473664;
        const string Expected = "A7429CEC9A2B019AC90A9187832420EA58C77B1C8430FD57100C6AA37F8494E6";

        internal static bool Missing(string game) {
            try {
                if (!Path.IsPathRooted(game) || !File.Exists(Path.Combine(game, FixRequirement.GameExe))) return false;
                string dir = Path.Combine(game, "BepInEx", "plugins");
                return !File.Exists(Path.Combine(dir, "SvsFix.dll")) &&
                       !File.Exists(Path.Combine(dir, "SvsFix", "SvsFix.dll"));
            } catch (ArgumentException) { return false; }
        }

        static bool Allowed(Uri uri) {
            return uri.Scheme == Uri.UriSchemeHttps && uri.IsDefaultPort && uri.UserInfo.Length == 0 &&
                   (uri.Host == "github.com" || uri.Host == "release-assets.githubusercontent.com" ||
                    uri.Host == "objects.githubusercontent.com");
        }

        static void Download(Stream output, Action<int> progress, CancellationToken cancel) {
            Uri url = new Uri(Source);
            for (int hop = 0; hop < 5; hop++) {
                cancel.ThrowIfCancellationRequested();
                if (!Allowed(url)) throw new WebException("GitHub redirect");
                var request = WebRequest.CreateHttp(url);
                request.UserAgent = "PlaneptuneStudio/0.1-beta";
                request.AllowAutoRedirect = false;
                request.Timeout = request.ReadWriteTimeout = 30000;
                using (cancel.Register(request.Abort))
                using (var response = (HttpWebResponse)request.GetResponse()) {
                    int code = (int)response.StatusCode;
                    if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                        var location = response.Headers["Location"];
                        if (String.IsNullOrEmpty(location) || !Uri.TryCreate(url, location, out url))
                            throw new WebException("GitHub redirect");
                        continue;
                    }
                    if (response.StatusCode != HttpStatusCode.OK) throw new WebException("GitHub download");
                    if (response.ContentLength != -1 && response.ContentLength != Bytes)
                        throw new InvalidDataException(Name);
                    using (var source = response.GetResponseStream()) {
                        var buffer = new byte[81920];
                        int last = -1, count;
                        while ((count = source.Read(buffer, 0, buffer.Length)) > 0) {
                            cancel.ThrowIfCancellationRequested();
                            if (output.Position + count > Bytes) throw new InvalidDataException(Name);
                            output.Write(buffer, 0, count);
                            int percent = (int)(output.Position * 100 / Bytes);
                            if (percent > last) { last = percent; progress(percent); }
                        }
                    }
                    return;
                }
            }
            throw new WebException("GitHub redirect");
        }

        internal static void VerifyAndUse(string file, Action<string> use, CancellationToken cancel) {
            cancel.ThrowIfCancellationRequested();
            // Keep the read lock from verification through launch. Never run partial or changed files.
            using (var input = File.OpenRead(file))
            using (var sha = SHA256.Create()) {
                if (input.Length != Bytes || BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "") != Expected)
                    throw new InvalidDataException(Name);
                cancel.ThrowIfCancellationRequested();
                use(file);
            }
        }

        // The Framework 4.8 legacy file API rejects NTFS stream names. Keep the Windows
        // Internet zone on the download so the normal shell security checks still apply.
        [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
        static extern SafeFileHandle CreateFile(string path, uint access, uint share, IntPtr security,
                                                uint creation, uint flags, IntPtr template);
        static void MarkDownload(string file) {
            using (var handle = CreateFile(file + ":Zone.Identifier", 0x40000000, 0, IntPtr.Zero, 2, 0x80, IntPtr.Zero)) {
                if (handle.IsInvalid) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                using (var writer = new StreamWriter(new FileStream(handle, FileAccess.Write))) {
                    writer.WriteLine("[ZoneTransfer]");
                    writer.WriteLine("ZoneId=3");
                    writer.WriteLine("HostUrl=" + Source);
                }
            }
        }

        internal static void Fetch(Action<int> progress, CancellationToken cancel, Action<string> use) {
            cancel.ThrowIfCancellationRequested();
            string folder = Path.Combine(Path.GetTempPath(), "Planeptune-Fix-" + Guid.NewGuid().ToString("N"));
            string file = Path.Combine(folder, Name);
            Directory.CreateDirectory(folder);
            try {
                // Older .NET Framework applications may otherwise negotiate pre-TLS 1.2.
                ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                    Download(output, progress, cancel);
                MarkDownload(file);
                VerifyAndUse(file, use, cancel);
            } finally {
                // Only remove this download, never recurse into the user's temp directory.
                try { File.Delete(file); Directory.Delete(folder); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
        }
    }
}
