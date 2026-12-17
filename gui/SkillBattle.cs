using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;

namespace Svs.ModManager
{
    public sealed class SkillBattleResult
    {
        public int hero,level,skill,opponent,target,hpBefore,hpAfter,count;
        public string action,kind,report,photo;
    }

    internal sealed partial class GameEditor
    {
        private sealed class TrialFighter
        {
            public CatalogRecord Hero;
            public int Minimum,Maximum;
            public override string ToString() {return Hero.Name+"   "+Hero.Number;}
        }

        private void ShowSkillBattle(Window owner,CatalogRecord row)
        {
            if (row==null || row.skill==null) return;
            Window dialog;
            using (var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("SkillBattle.xaml"))
                dialog=(Window)XamlReader.Load(stream);
            dialog.Resources.MergedDictionaries.Add(window.Resources);
            EditorText.Apply(dialog); dialog.Owner=owner;
            dialog.MaxHeight=SystemParameters.WorkArea.Height; dialog.MaxWidth=SystemParameters.WorkArea.Width;
            dialog.Title=TSkill("Проверка приёма в бою")+" · "+row.Name;
            CardPart<TextBlock>(dialog,"TrialTitle").Text=row.Name;
            CardPart<TextBlock>(dialog,"TrialIdentity").Text="DbSkill "+row.Number+"   ·   "+SkillOption("type",row.skill.type).Label;
            var enemy=linkedRecords["enemy/110"];
            CardPart<Image>(dialog,"TrialOpponentImage").Source=enemy.Image;
            CardPart<TextBlock>(dialog,"TrialOpponent").Text=enemy.Name+"   "+enemy.Number;
            CardPart<TextBlock>(dialog,"TrialOpponentStats").Text=TSkill("Уровень")+" "+enemy.level+"   ·   "+enemy.stats["hp"]+" HP";
            var heroesBox=CardPart<ComboBox>(dialog,"TrialHero");
            var levelBox=CardPart<TextBox>(dialog,"TrialLevel");
            var back=CardPart<Button>(dialog,"TrialBack");
            var start=CardPart<Button>(dialog,"TrialStart");
            var folder=CardPart<Button>(dialog,"TrialFolder");
            var status=CardPart<TextBlock>(dialog,"TrialStatus");
            var details=CardPart<TextBlock>(dialog,"TrialDetails");
            var photo=CardPart<Image>(dialog,"TrialPhoto");
            bool running=false; string report=null;
            Action<string,bool> state=delegate(string text,bool error) {
                status.Text=text; status.Foreground=error ? Brushes.Firebrick : Brushes.DarkSlateGray;
                AutomationProperties.SetItemStatus(status,error ? TSkill("Ошибка") : "");
            };
            Action refresh=delegate {
                var opt=heroesBox.SelectedItem as TrialFighter; int level;
                bool valid=opt!=null && Int32.TryParse(levelBox.Text,NumberStyles.None,CultureInfo.InvariantCulture,out level) && level>=opt.Minimum && level<=opt.Maximum;
                if (!standReady) state(StandHint,false);
                start.IsEnabled=standReady && !running && valid; levelBox.IsEnabled=!running && opt!=null;
                if (opt!=null && !valid) levelBox.BorderBrush=Brushes.Firebrick; else levelBox.ClearValue(Control.BorderBrushProperty);
            };
            Action clear=delegate {
                report=null; details.Text=""; photo.Source=null; status.ToolTip=null; folder.Visibility=Visibility.Collapsed; state("",false);
            };
            heroesBox.SelectionChanged+=delegate {
                var opt=heroesBox.SelectedItem as TrialFighter;
                CardPart<TextBlock>(dialog,"TrialRange").Text=opt==null ? TSkill("Сначала назначьте приём герою и сохраните изменения.") :
                    TSkill("Уровень изучения")+" "+opt.Minimum+"   ·   "+TSkill("Уровень для проверки")+" "+opt.Minimum+"–"+opt.Maximum;
                levelBox.Text=opt==null ? "" : opt.Minimum.ToString(CultureInfo.InvariantCulture);
                clear(); refresh();
            };
            levelBox.TextChanged+=delegate {clear(); refresh();};
            back.Click+=delegate {dialog.Close();};
            dialog.PreviewKeyDown+=delegate(object sender,KeyEventArgs e) {
                if (!running && e.Key==Key.Escape && !heroesBox.IsDropDownOpen) {e.Handled=true;dialog.Close();}
            };
            dialog.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e) {if (running) e.Cancel=true;};
            folder.Click+=delegate {if (File.Exists(report)) Process.Start(new ProcessStartInfo(Path.GetDirectoryName(report)){UseShellExecute=true});};
            start.Click+=async delegate {
                var opt=heroesBox.SelectedItem as TrialFighter;
                if (running || !start.IsEnabled || opt==null) return;
                int level=Int32.Parse(levelBox.Text,CultureInfo.InvariantCulture);
                clear(); running=true; heroesBox.IsEnabled=back.IsEnabled=false; refresh();
                state(TSkill("Подготовка тестовой копии игры…"),false);
                try {
                    string request=json.Serialize(new {hero=opt.Hero.id,level=level});
                    var result=await Task.Run(()=>json.Deserialize<SkillBattleResult>(Backend("skill-battle",null,skillId:row.id,input:request,
                        progress:message=>state(message,false))));
                    report=result.report; folder.Visibility=Visibility.Visible;
                    state(TSkill(result.kind=="hit" ? "Попадание подтверждено" : "Эффект подтверждён"),false);
                    var target=linkedRecords[(result.target==110 ? "enemy/" : "hero/")+result.target];
                    details.Text=opt.Hero.Name+" "+opt.Hero.Number+" · "+TSkill("Уровень")+" "+result.level+"   →   "+target.Name+" "+target.Number+
                        "\n"+row.Name+" "+row.Number+"   ·   HP "+result.hpBefore+" → "+result.hpAfter;
                    if (File.Exists(result.photo)) using (var frame=File.OpenRead(result.photo)) photo.Source=Picture(frame);
                    status.ToolTip=report;
                } catch (Exception ex) {state(ex.GetBaseException().Message,true);}
                finally {running=false; heroesBox.IsEnabled=back.IsEnabled=true;refresh();}
            };
            var choices=row.skill.unlocks.Select(g=>new TrialFighter{Hero=linkedRecords["hero/"+g.hero],Minimum=g.level,
                Maximum=catalog.heroLevelCaps[g.hero.ToString(CultureInfo.InvariantCulture)]}).ToArray();
            heroesBox.ItemsSource=choices;
            if (choices.Length>0) heroesBox.SelectedItem=choices[0];
            else CardPart<TextBlock>(dialog,"TrialRange").Text=TSkill("Сначала назначьте приём герою и сохраните изменения.");
            refresh(); dialog.ShowDialog();
        }
    }
}
