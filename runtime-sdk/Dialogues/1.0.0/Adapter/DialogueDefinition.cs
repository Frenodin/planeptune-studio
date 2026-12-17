using System;
using System.IO;
using System.Text.Json;

namespace Svs.Dialogues;

internal sealed class Speech
{
    internal readonly string Speaker, Text;
    internal Speech(JsonElement line)
    {
        Speaker=Read(line,"speaker");
        Text=Read(line,"text");
    }
    internal static string Read(JsonElement node,string property)
    {
        string? value=node.GetProperty(property).GetString();
        return string.IsNullOrWhiteSpace(value) ? throw new InvalidDataException("Empty "+property) : value;
    }
}

internal sealed class Branch
{
    internal readonly int Value;
    internal readonly string Answer;
    internal readonly Speech Reply, Outcome, Recall;
    internal Branch(JsonElement node)
    {
        Value=node.GetProperty("value").GetInt32();
        if(Value<=0) throw new InvalidDataException("A branch needs a positive memory value");
        Answer=Speech.Read(node,"answer");
        Reply=new Speech(node.GetProperty("reply"));
        Outcome=new Speech(node.GetProperty("outcome"));
        Recall=new Speech(node.GetProperty("recall"));
    }
}

internal sealed class DialogueDefinition
{
    internal readonly string Title;
    internal readonly uint Map, RequireQuest, Memory;
    internal readonly Speech Intro, Question;
    internal readonly Branch First, Second;
    internal DialogueDefinition(string json)
    {
        using var doc=JsonDocument.Parse(json);
        var root=doc.RootElement;
        Title=Speech.Read(root,"title");
        Map=root.GetProperty("map").GetUInt32();
        RequireQuest=root.GetProperty("requireQuest").GetUInt32();
        Memory=root.GetProperty("memory").GetUInt32();
        if(Map==0 || RequireQuest==0 || Memory>=256) throw new InvalidDataException("Invalid field, quest or memory index");
        Intro=new Speech(root.GetProperty("intro"));
        Question=new Speech(root.GetProperty("question"));
        var branches=root.GetProperty("branches");
        if(branches.GetArrayLength()!=2) throw new InvalidDataException("Expected two answers");
        First=new Branch(branches[0]); Second=new Branch(branches[1]);
        if(First.Value==Second.Value || First.Answer==Second.Answer) throw new InvalidDataException("Duplicate answer or value");
    }
    internal Branch? Recall(int value) => value==First.Value ? First : value==Second.Value ? Second : null;
}
