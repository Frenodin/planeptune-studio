using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;

namespace Svs.Scenarios;

internal sealed class DialogueEvent
{
    internal readonly string Id, AssetHash, Voice, Speaker;
    internal readonly uint Scenario;
    internal readonly int Row;
    internal readonly string? CompletedFlag;
    internal readonly Arm Then, Else;

    internal sealed class Arm
    {
        internal readonly string Message;
        internal readonly bool RecordCompletion;
        internal int Rows => RecordCompletion ? 4 : 2;
        internal Arm(JsonElement spec, bool recordCompletion)
        {
            Message=Cell(spec,"message");
            RecordCompletion=recordCompletion;
        }
    }

    internal DialogueEvent(string id, string json)
    {
        using var document = JsonDocument.Parse(json);
        var root = document.RootElement;
        int format=root.GetProperty("format").GetInt32();
        Id = id;
        Scenario = root.GetProperty("scenario").GetUInt32();
        AssetHash = Cell(root, "assetSha256");
        if (AssetHash.Length != 64 || Convert.FromHexString(AssetHash).Length != 32)
            throw new InvalidDataException("Expected SHA-256 of the host TextAsset bytes");
        Row = root.GetProperty("beforeRow").GetInt32();
        Voice = Cell(root, "anchorVoice");
        Speaker = Cell(root, "speaker");
        if (Row < 1 || Scenario == 0) throw new InvalidDataException("Expected a positive scenario and row");
        if (format==1) {
            Then=Else=new Arm(root,true);
        } else if (format==2) {
            CompletedFlag=Cell(root.GetProperty("if"),"completed");
            string[] parts=CompletedFlag.Split(':');
            if (parts.Length!=2 || !ValidName(parts[0]) || !ValidName(parts[1]))
                throw new InvalidDataException("Expected a qualified flag ID");
            var yes=root.GetProperty("then");
            var no=root.GetProperty("else");
            Then=new Arm(yes,yes.GetProperty("recordCompletion").GetBoolean());
            Else=new Arm(no,no.GetProperty("recordCompletion").GetBoolean());
        } else {
            throw new InvalidDataException("Unsupported event format " + format);
        }
    }

    private static bool ValidName(string name) => name.Length>0 && Array.TrueForAll(name.ToCharArray(),
        ch => ch is >= 'a' and <= 'z' or >= '0' and <= '9' or '.' or '-' or '_');

    private static string Cell(JsonElement root, string key)
    {
        string? value = root.GetProperty(key).GetString();
        if (string.IsNullOrWhiteSpace(value) || value.IndexOfAny(new[]{',',';','"','\r','\n','\0'}) >= 0)
            throw new InvalidDataException("Invalid ADV cell: " + key);
        return value;
    }

    internal string[] Expand(string anchor, char delimiter)
    {
        var cells = anchor.Split(delimiter);
        if (cells.Length < 9 || cells[0] != "eTALK_SET_ALL" || cells[3] != Voice)
            throw new InvalidDataException("Anchor does not match the stock TALK_SET_ALL voice at row " + Row);
        // Keep the host actor/portrait layout. The authored page is silent.
        cells[3] = "0";
        for (int i = 4; i < 8; ++i) cells[i] = Speaker;
        for (int i = 9; i < cells.Length; ++i) cells[i]="";
        var program=new List<string>();
        string Command(string op,string action) => string.Join(delimiter,"e"+op,Id,action,"");
        void Emit(Arm arm)
        {
            if (arm.RecordCompletion) program.Add(Command(ScenarioApi.Command,"begin"));
            cells[8]=arm.Message;
            program.Add(string.Join(delimiter,cells));
            program.Add("eRUN"+delimiter);
            if (arm.RecordCompletion) program.Add(Command(ScenarioApi.Command,"commit"));
        }
        if (CompletedFlag==null) {
            Emit(Then);
        } else {
            program.Add(Command(ScenarioApi.BranchCommand,"if"));
            Emit(Then);
            program.Add(Command(ScenarioApi.BranchCommand,"else"));
            Emit(Else);
            program.Add(Command(ScenarioApi.BranchCommand,"end"));
        }
        return program.ToArray();
    }
}
