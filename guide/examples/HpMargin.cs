using System;
using System.Windows.Forms;
using Planeptune.Extensions;

public static class HpMargin
{
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length != 1 || args[0] != "--studio-extension") return 2;
        return Api.Run(Handle);
    }

    static Reply Handle(Request request)
    {
        var row = request.selection;
        bool en = request.language == "en";
        int hp;
        if (row.kind != "enemy" || row.stats == null ||
            !row.stats.TryGetValue("hp", out hp))
            return Reply.Note(en ? "No enemy HP" : "Нет HP противника");
        string label = "#" + row.id + " " + row.name;
        string text = label + " | HP " + hp + " | " +
            (en ? "Margin " : "Разница ") + (hp - 1650);
        if (request.action == "pin") return Reply.Pin(text);
        if (request.action == "view")
            MessageBox.Show(text, en ? "HP margin" : "Запас HP");
        else if (request.action != "measure")
            throw new ArgumentException("action");
        return Reply.Note(text);
    }
}
