using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Threading;

namespace Svs.Scenarios;

internal sealed class EventState
{
    private const int CurrentFormat = 2;
    private const string AwaitConfirmation = "await-confirmation";
    private readonly string id, file;
    private readonly Action<string,string,string>? migrated;

    internal EventState(string slot, string eventId, Action<string,string,string>? migrated=null)
    {
        if (!Path.IsPathFullyQualified(slot) || !string.Equals(Path.GetExtension(slot), ".sav", StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Expected the absolute path of a loaded PC slot");
        id = eventId;
        this.migrated=migrated;
        string digest = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(id))).ToLowerInvariant();
        file = Path.Combine(Path.GetDirectoryName(slot)!, ".svs-events", Path.GetFileNameWithoutExtension(slot), digest + ".json");
    }

    internal string Read()
    {
        var state=Load();
        if (state.Format!=1) return state.Phase;
        using var writer=LockWriter();
        return ReadCurrentLocked();
    }

    private (int Format,string Phase) Load()
    {
        string json;
        try {
            using var stream=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete);
            using var reader=new StreamReader(stream,Encoding.UTF8,true);
            json=reader.ReadToEnd();
        }
        catch (FileNotFoundException) { return (CurrentFormat,"new"); }
        catch (DirectoryNotFoundException) { return (CurrentFormat,"new"); }
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        int format=root.GetProperty("format").GetInt32();
        if (format!=1 && format!=CurrentFormat) throw new InvalidDataException($"Unsupported state format {format} in {file}");
        if (root.GetProperty("event").GetString()!=id) throw new InvalidDataException("Wrong event ID in "+file);
        int count = root.GetProperty("completions").GetInt32();
        if (format==1) {
            string? phase=root.GetProperty("phase").GetString();
            if (phase=="waiting" && count==0 || phase=="done" && count==1) return (format,phase);
        } else {
            string? checkpoint=root.GetProperty("checkpoint").GetString();
            if (checkpoint==AwaitConfirmation && count==0) return (format,"waiting");
            if (checkpoint==null && count==1) return (format,"done");
        }
        throw new InvalidDataException("Invalid event checkpoint or count in "+file);
    }

    private FileStream LockWriter()
    {
        long deadline=Environment.TickCount64+1000;
        while (true) {
            try { return new FileStream(file+".lock",FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None); }
            catch (IOException ex) when ((ex.HResult & 0xffff) is 32 or 33 && Environment.TickCount64<deadline) {
                Thread.Sleep(10);
            }
        }
    }

    private string ReadCurrentLocked()
    {
        // A writer may have migrated or confirmed the event since the optimistic read.
        var state=Load();
        if (state.Format==1) {
            Store(state.Phase,backupLegacy:true);
            migrated?.Invoke(id,state.Phase,file);
        }
        return state.Phase;
    }

    internal (string Previous, string Current) Apply(string action)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(file)!);
        using var writerLock=LockWriter();
        string before=ReadCurrentLocked();
        string after = (before,action) switch {
            ("new","begin") => "waiting",
            ("waiting","begin") => "waiting",
            ("waiting","commit") => "done",
            ("done","begin" or "commit") => "done",
            _ => throw new InvalidDataException($"Invalid event transition {before}/{action}")
        };
        if (before == after) return (before,after);
        Store(after,backupLegacy:false);
        return (before,after);
    }

    private void Store(string phase,bool backupLegacy)
    {
        byte[] bytes=JsonSerializer.SerializeToUtf8Bytes(new System.Collections.Generic.Dictionary<string,object?> {
            ["format"]=CurrentFormat, ["event"]=id, ["checkpoint"]=phase=="waiting"?AwaitConfirmation:null,
            ["completions"]=phase=="done"?1:0
        });
        string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try {
            using (var stream = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None)) {
                stream.Write(bytes, 0, bytes.Length);
                stream.Flush(true);
            }
            if (backupLegacy) File.Replace(temp,file,file+".v1.bak");
            else File.Move(temp,file,true);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
