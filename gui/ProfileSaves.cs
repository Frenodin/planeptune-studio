using System;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Automation;
using System.Linq;
using System.Security.Cryptography;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModsPage {
        static string Digest(byte[] bytes){
            using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
        }
        static string SaveHome(string root,string profile){
            if(String.IsNullOrEmpty(profile))throw new InvalidDataException();
            foreach(string part in new[]{"profile-saves",Digest(Encoding.UTF8.GetBytes(profile)).Substring(0,32)}){
                root=Path.Combine(root,part);
                Directory.CreateDirectory(root);
                if((File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)throw new IOException(root);
            }
            return root;
        }
        static string SaveCopy(string root,string profile,string source,string output){
            string home=SaveHome(root,profile);
            if(output!=null){
                if(source!=Path.GetFileName(source) || source.Contains(":") || !output.EndsWith(".sav",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                source=Path.Combine(home,source);
            }
            var info=new FileInfo(source);
            if((info.Attributes&FileAttributes.ReparsePoint)!=0 || !info.Extension.Equals(".sav",StringComparison.OrdinalIgnoreCase) || info.Length<1 || info.Length>67108864)
                throw new InvalidDataException(info.Name);
            var bytes=File.ReadAllBytes(source);
            string hash=Digest(bytes);
            if(output==null)output=Path.Combine(home,Path.GetFileNameWithoutExtension(source)+"-"+DateTime.UtcNow.ToString("yyyyMMdd-HHmmssfff")+"-"+hash+".sav");
            else if(!source.EndsWith("-"+hash+".sav",StringComparison.Ordinal))throw new InvalidDataException("SHA-256 · "+info.Name);
            string temp=Path.Combine(Path.GetDirectoryName(output),Guid.NewGuid().ToString("N")+".tmp");
            try {
                using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(bytes,0,bytes.Length);f.Flush(true);}
                File.Move(temp,output);
            } finally {if(File.Exists(temp))File.Delete(temp);}
            return Path.GetFileName(output);
        }
        sealed class SaveEntry {
            public string key {get;set;}
            public string slot {get;set;}
            public string revision {get;set;}
            public string[] files {get;set;}
            public string error {get;set;}
            public bool matches {get;set;}
            public long modified {get;set;}
            public string legacy;
            public override string ToString(){
                if(error!=null)return M("Повреждённый архив","Damaged archive")+"  ·  "+key;
                var date=new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc).AddMilliseconds(modified).ToLocalTime();
                string title=date.ToString("yyyy-MM-dd HH:mm:ss")+"    "+slot+"    ·    ";
                if(legacy!=null)return title+M("Только слот","Slot only");
                return title+M("Файлов — ","Files — ")+files.Length+"    ·    "+revision.Substring(0,12);
            }
        }
        sealed class SlotOwner {
            public string profile {get;set;}
            public string run {get;set;}
            public string key {get;set;}
        }
        string TestOwner(){
            string stand=paths.SharedStand;
            if(String.IsNullOrEmpty(stand))return "";
            try{
                var active=Path.Combine(stand,"test-saves-benchmark",".svs-profile-owner.json");
                bool live=File.Exists(active);
                var path=live?active:Path.Combine(Directory.GetParent(stand).FullName,"last-interrupted-slot.json");
                if(!File.Exists(path))return "";
                var info=new FileInfo(path);
                if(info.Length>8192 || (info.Attributes&FileAttributes.ReparsePoint)!=0)throw new InvalidDataException();
                var owner=new System.Web.Script.Serialization.JavaScriptSerializer().Deserialize<SlotOwner>(File.ReadAllText(path));
                if(owner==null || String.IsNullOrEmpty(owner.profile) || owner.profile.Length>80 || owner.profile.Any(Char.IsControl)
                    || owner.run==null || !System.Text.RegularExpressions.Regex.IsMatch(owner.run,@"^\d{8}T\d{6}Z-[0-9a-f]{6}/(mod|control)$")
                    || owner.key==null || !System.Text.RegularExpressions.Regex.IsMatch(owner.key,"^[0-9a-f]{64}$"))throw new InvalidDataException();
                return (live?M("Слот на стенде","Slot on stand"):M("Последний прерванный прогон","Last interrupted run"))+
                    "  ·  "+owner.profile+"  ·  "+owner.run+"  ·  "+owner.key.Substring(0,12);
            }catch(Exception){return M("Не удалось прочитать владельца слота","Cannot read slot owner");}
        }
        sealed class SaveResult {
            public string test_key {get;set;}
            public string approval {get;set;}
            public SaveEntry[] entries {get;set;}
            public string key {get;set;}
            public string slot {get;set;}
            public bool reused {get;set;}
        }

        void InitSaves(){
            UI<Button>("Saves").Content=M("Сохранения…","Saves…");
            On("Saves",delegate{if(!busy && data!=null)ShowSaves(store,data.profile);});
        }

        void ShowSaves(string root,string profile){
            var pane=new DockPanel{Margin=new Thickness(18)};
            var dialog=new Window{Owner=window,Content=pane,Title=M("Сохранения · ","Saves · ")+profile,
                Width=Math.Min(920,SystemParameters.WorkArea.Width),Height=Math.Min(730,SystemParameters.WorkArea.Height),
                MinWidth=660,MinHeight=500,WindowStartupLocation=WindowStartupLocation.CenterOwner};
            AutomationProperties.SetAutomationId(dialog,"ProfileSaves");
            dialog.SetResourceReference(Control.BackgroundProperty,"MenuPaper");
            dialog.SetResourceReference(Control.ForegroundProperty,"Ink");
            var header=new StackPanel();
            var footer=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);DockPanel.SetDock(footer,Dock.Bottom);
            pane.Children.Add(header);pane.Children.Add(footer);
            Func<string,string,Button> button=(id,label)=>{
                var b=new Button{Content=label,Padding=new Thickness(10,5,10,5),Margin=new Thickness(6,0,0,0)};
                b.SetResourceReference(FrameworkElement.StyleProperty,"MenuButton");
                AutomationProperties.SetAutomationId(b,"SaveSet"+id);
                return b;
            };
            Func<string,string,TextBox> field=(id,label)=>{
                var box=new TextBox{VerticalContentAlignment=VerticalAlignment.Center,Padding=new Thickness(6,2,6,2)};
                AutomationProperties.SetAutomationId(box,"SaveSet"+id);
                AutomationProperties.SetName(box,label);
                box.TextChanged+=delegate{box.ToolTip=box.Text;};
                return box;
            };
            header.Children.Add(new TextBlock{Text=profile,FontSize=21,FontWeight=FontWeights.SemiBold,TextTrimming=TextTrimming.CharacterEllipsis});
            header.Children.Add(new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,10),
                Text=M("Выберите .sav. Вместе со слотом сохраняются доступные данные мира, квестов и Lua, а также состав профиля на момент копирования.",
                       "Choose a .sav file. Backups include available world, quest and Lua data and the profile revision at backup time.")});
            var source=field("Source",M("Файл .sav","Source .sav"));
            var browse=button("Browse",M("Выбрать…","Browse…"));
            var add=button("Backup",M("Сохранить версию","Back up"));
            var input=new DockPanel{Margin=new Thickness(0,0,0,12)};
            DockPanel.SetDock(add,Dock.Right);DockPanel.SetDock(browse,Dock.Right);
            input.Children.Add(add);input.Children.Add(browse);input.Children.Add(source);header.Children.Add(input);
            var isolation=new TextBlock{TextWrapping=TextWrapping.Wrap,FontWeight=FontWeights.SemiBold,Margin=new Thickness(0,0,0,4)};
            AutomationProperties.SetAutomationId(isolation,"SaveSetIsolation");header.Children.Add(isolation);
            var last=new TextBlock{Text=TestOwner(),TextTrimming=TextTrimming.CharacterEllipsis,Margin=new Thickness(0,0,0,4)};
            AutomationProperties.SetAutomationId(last,"SaveSetOwner");last.ToolTip=last.Text;
            if(last.Text.Length!=0)header.Children.Add(last);
            var slotActions=new WrapPanel{Margin=new Thickness(-6,0,0,8)};
            var bind=button("Bind",M("Использовать в проверках","Use for tests"));
            var unbind=button("Unbind",M("Вернуть стандартный слот","Use default slot"));
            bind.ToolTip=M("Для каждого боя редактор создаст отдельную копию выбранной версии.","Each editor battle gets a fresh copy of the selected backup.");
            slotActions.Children.Add(bind);slotActions.Children.Add(unbind);header.Children.Add(slotActions);
            string testKey=null,approval=null;
            var list=new ListBox{HorizontalContentAlignment=HorizontalAlignment.Stretch};
            AutomationProperties.SetAutomationId(list,"SaveSetList");
            pane.Children.Add(list);
            var details=new TextBox{IsReadOnly=true,TextWrapping=TextWrapping.Wrap,Height=148,Margin=new Thickness(0,10,0,8),
                Padding=new Thickness(7),VerticalScrollBarVisibility=ScrollBarVisibility.Auto};
            dialog.SizeChanged+=delegate{details.Height=Math.Max(62,Math.Min(220,dialog.ActualHeight-572));};
            AutomationProperties.SetAutomationId(details,"SaveSetDetails");footer.Children.Add(details);
            var hint=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,0,0,6)};
            footer.Children.Add(hint);
            var target=field("Target",M("Путь для восстановления","Restore destination"));
            var pick=button("Pick",M("Куда…","Location…"));
            var restore=button("Restore",M("Восстановить","Restore"));
            var output=new DockPanel();DockPanel.SetDock(restore,Dock.Right);DockPanel.SetDock(pick,Dock.Right);
            output.Children.Add(restore);output.Children.Add(pick);output.Children.Add(target);footer.Children.Add(output);
            var status=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,10),MaxHeight=66};
            AutomationProperties.SetAutomationId(status,"SaveSetStatus");footer.Children.Add(status);
            var buttons=new DockPanel();
            var pin=button("Pin",M("Добавить состав в «Снимки»","Add profile to Snapshots"));
            var back=button("Back",M("Назад","Back"));back.IsCancel=true;back.HorizontalAlignment=HorizontalAlignment.Left;
            DockPanel.SetDock(pin,Dock.Right);buttons.Children.Add(pin);buttons.Children.Add(back);footer.Children.Add(buttons);
            bool running=false;
            Func<SaveEntry> row=()=>list.SelectedItem as SaveEntry;
            Action update=()=>{
                var item=row();
                bool valid=item!=null && item.error==null;
                add.IsEnabled=!String.IsNullOrWhiteSpace(source.Text);
                target.IsEnabled=pick.IsEnabled=valid;
                restore.IsEnabled=valid && !String.IsNullOrWhiteSpace(target.Text);
                pin.IsEnabled=valid && item.legacy==null;
                bind.IsEnabled=valid && item.legacy==null && item.key!=testKey && approval!=null;
                unbind.IsEnabled=testKey!=null && approval!=null;
            };
            Action describe=()=>{
                var item=row();
                target.Clear();hint.Text="";details.Clear();update();
                if(item==null)return;
                if(item.error!=null){details.Text=item.error;return;}
                if(item.legacy!=null){
                    hint.Text=M("Укажите новое имя файла .sav.","Enter a new .sav filename.");
                    details.Text=M("Старая копия без версии профиля и сопутствующих файлов.","Legacy backup without profile revision or companion files.")+"\n"+item.legacy;
                }else{
                    hint.Text=M("Укажите новую папку. Текущие сохранения и профиль останутся без изменений.",
                                "Choose a new folder. Existing saves and the profile will stay unchanged.");
                    details.Text=(item.matches?M("Состав профиля совпадает","Profile matches"):
                        M("Состав отличается. Восстановите его отдельно через «Снимки».","Profile differs. Restore it separately via Snapshots."))+
                        "  ·  "+item.revision+"\n"+String.Join("\n",item.files);
                }
            };
            Func<string[],Task<SaveResult>> request=args=>ModLibrary.Request<SaveResult>(paths.Cli,root,"saves",profile,args);
            Func<string,Task> refresh=async selectedKey=>{
                var result=await request(new[]{"list"});
                testKey=result.test_key;approval=result.approval;
                var rows=result.entries.ToList();
                var linked=rows.FirstOrDefault(x=>x.key==testKey && x.error==null);
                isolation.Text=testKey==null?M("Проверки боёв · стандартный слот","Battle tests · default slot"):
                    M("Копия для проверок","Test copy")+"  ·  "+(linked==null?M("Архив недоступен","Archive unavailable"):linked.slot)+"  ·  "+testKey.Substring(0,12);
                isolation.ToolTip=testKey;
                if(selectedKey==null)selectedKey=testKey;
                string home=SaveHome(root,profile);
                foreach(var file in Directory.GetFiles(home,"*.sav")){
                    var stamp=(long)(File.GetLastWriteTimeUtc(file)-new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc)).TotalMilliseconds;
                    string name=Path.GetFileName(file);
                    string title=System.Text.RegularExpressions.Regex.Replace(name,@"-([0-9]{8}-[0-9]{9}-)?[0-9a-f]{64}\.sav$",".sav");
                    rows.Add(new SaveEntry{slot=title,legacy=name,modified=stamp});
                }
                list.ItemsSource=rows.OrderByDescending(item=>item.modified).ToArray();
                if(selectedKey!=null)list.SelectedItem=rows.FirstOrDefault(x=>x.key==selectedKey);
                if(list.SelectedIndex<0 && rows.Count>0)list.SelectedIndex=0;
                describe();
                status.Text=rows.Count==0?M("Архив профиля пуст.","No backups for this profile."):"";
            };
            Func<Func<Task>,Task> run=async operation=>{
                if(running)return;
                running=true;pane.IsEnabled=false;status.Text=L("LibraryWorking");
                try{await operation();}
                catch(Exception e){status.Text=e.GetBaseException().Message;status.ToolTip=status.Text;}
                finally{running=false;pane.IsEnabled=true;update();}
            };
            source.TextChanged+=delegate{update();};target.TextChanged+=delegate{update();};
            list.SelectionChanged+=delegate{status.Text="";describe();};
            browse.Click+=delegate{
                var picker=new Microsoft.Win32.OpenFileDialog{Filter="SvS|*.sav"};
                if(picker.ShowDialog(dialog)==true)source.Text=picker.FileName;
            };
            add.Click+=async delegate{await run(async ()=>{
                var receipt=await request(new[]{"backup","--slot",source.Text.Trim()});
                await refresh(receipt.key);
                status.Text=receipt.reused?M("Такая копия уже есть.","Identical backup already exists."):M("Версия сохранена.","Backup saved.");
            });};
            bind.Click+=async delegate{await run(async ()=>{
                var id=row().key;
                await request(new[]{"bind",id,"--expect",approval});
                await refresh(id);
                status.Text=M("В каждом тесте используется новая копия этой версии.","Each test uses a new copy of this backup.");
            });};
            unbind.Click+=async delegate{await run(async ()=>{
                var previous=testKey;
                await request(new[]{"unbind","--expect",approval});
                await refresh(previous);
                status.Text=M("Выбран стандартный слот. Архив сохранён.","Default slot selected. Backup retained.");
            });};
            pick.Click+=delegate{
                var item=row();
                if(item.legacy!=null){
                    var chooser=new Microsoft.Win32.SaveFileDialog{Filter="SvS|*.sav",DefaultExt=".sav",FileName="restored.sav"};
                    if(chooser.ShowDialog(dialog)==true)target.Text=chooser.FileName;
                }else using(var chooser=new System.Windows.Forms.FolderBrowserDialog{Description=M("Родительская папка нового набора","Parent folder for the restored set")}){
                    if(chooser.ShowDialog()==System.Windows.Forms.DialogResult.OK)
                        target.Text=Path.Combine(chooser.SelectedPath,"SvS-"+item.key.Substring(0,12));
                }
            };
            restore.Click+=async delegate{await run(async ()=>{
                var item=row();string dest=target.Text.Trim();
                if(item.legacy!=null)await Task.Run(()=>SaveCopy(root,profile,item.legacy,dest));
                else{
                    var restored=await request(new[]{"restore",item.key,"--output",dest});
                    dest=Path.Combine(dest,restored.slot);
                }
                status.Text=M("Восстановлено · ","Restored · ")+dest;
            });};
            pin.Click+=async delegate{await run(async ()=>{
                var item=row();
                string name=M("Сохранение ","Save ")+item.revision.Substring(0,16);
                await request(new[]{"pin",item.key,name});
                status.Text=M("Доступно в «Моды → Снимки» · ","Available in Mods → Snapshots · ")+name;
            });};
            dialog.Closing+=delegate(object s,System.ComponentModel.CancelEventArgs e){if(running)e.Cancel=true;};
            dialog.Loaded+=async delegate{await run(()=>refresh(null));};
            dialog.ShowDialog();
        }
    }
}
