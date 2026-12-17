using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        void InitCollection(){
            UI<Button>("Collection").Content=M("Сборки…","Collections…");
            On("Collection",delegate{
                var pane=new StackPanel{Margin=new Thickness(16)};
                var dialog=new Window{Owner=window,Content=pane,Title=M("Сборки","Collections"),Width=580,Height=505,
                    WindowStartupLocation=WindowStartupLocation.CenterOwner,ResizeMode=ResizeMode.NoResize};
                dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
                dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
                var hint=new TextBlock{Text=M("Текущий профиль · ","Current profile · ")+data.profile+"\n"+
                    M("В сборку войдут включённые моды, порядок и решения по конфликтам.","Include active mods, load order and conflict choices."),TextWrapping=TextWrapping.Wrap};
                pane.Children.Add(hint);
                var export=new Button{Content=M("Экспорт сборки…","Export collection…"),HorizontalAlignment=HorizontalAlignment.Left,Margin=new Thickness(0,8,0,14)};
                pane.Children.Add(export);
                pane.Children.Add(new TextBlock{Text=M("Имя нового профиля","New profile name")});
                var name=new TextBox{MaxLength=80,Margin=new Thickness(0,5,0,7)};pane.Children.Add(name);
                var pick=new Button{Content=M("Выбрать и проверить сборку…","Choose and check collection…"),HorizontalAlignment=HorizontalAlignment.Left};
                pane.Children.Add(pick);
                var log=new TextBox{Height=154,TextWrapping=TextWrapping.Wrap,IsReadOnly=true,VerticalScrollBarVisibility=ScrollBarVisibility.Auto,Margin=new Thickness(0,8,0,8)};
                pane.Children.Add(log);
                var buttons=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Right};
                pane.Children.Add(buttons);
                var back=new Button{Content=M("Назад","Back"),IsCancel=true};
                var apply=new Button{Content=M("Импортировать в новый профиль","Import into new profile"),IsEnabled=false};
                buttons.Children.Add(back);buttons.Children.Add(apply);
                string file=null,expected=null;
                LibraryPackage[] reviewed=null;
                bool running=false;
                Action reset=()=>{expected=null;apply.IsEnabled=false;};
                name.TextChanged+=delegate{reset();};
                dialog.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){if(running)e.Cancel=true;};
                Func<string,string[],System.Threading.Tasks.Task<LibraryResult>> run=async (action,args)=>{
                    running=true;pane.IsEnabled=false;log.Text=L("LibraryWorking");
                    try{
                        return await ModLibrary.Request<LibraryResult>(paths.Cli,store,action,action=="export-set"?data.profile:name.Text.Trim(),args);
                    }catch(Exception e){log.Text=e.GetBaseException().Message;return null;}
                    finally{pane.IsEnabled=true;running=false;}
                };
                export.Click+=async delegate{
                    using(var chooser=new System.Windows.Forms.FolderBrowserDialog{Description=M("Родительская папка сборки","Parent directory")}) {
                        if(chooser.ShowDialog()!=System.Windows.Forms.DialogResult.OK)return;
                        reset();
                        var dest=Path.Combine(chooser.SelectedPath,"Studio-"+DateTime.Now.ToString("yyyyMMdd-HHmmss"));
                        var result=await run("export-set",new[]{"--output",dest});
                        if(result!=null)log.Text=String.Join("\n",result.exports);
                    }
                };
                pick.Click+=async delegate{
                    reset();
                    if(name.Text.Trim().Length==0){log.Text=M("Задайте имя профиля.","Enter a profile name.");return;}
                    var picker=new Microsoft.Win32.OpenFileDialog{Filter="Planeptune Studio|profile.svscollection.json"};
                    if(picker.ShowDialog(dialog)!=true || Path.GetFileName(picker.FileName)!="profile.svscollection.json")return;
                    file=picker.FileName;
                    var result=await run("preview",new[]{file});
                    if(result==null)return;
                    log.Text=ModDisplay.Size(result.added_bytes)+result.SpaceText+"\n"+String.Join("\n",result.packages.Where(p=>p.active).Select(p=>p.id+"  "+p.version));
                    reviewed=result.packages;expected=result.space.ok?result.token:null;apply.IsEnabled=!String.IsNullOrEmpty(expected);
                };
                apply.Click+=async delegate{
                    if(reviewed==null || !ModEntry.ConfirmCode(dialog,reviewed.Where(p=>p.active)))return;
                    var args=new[]{"--expect",expected,file};reset();
                    var result=await run("import",args);
                    if(result!=null)dialog.DialogResult=true;
                };
                if(dialog.ShowDialog()==true)LoadAfterCollection();
            });
        }
        async void LoadAfterCollection(){await Load("list");}
    }
}
