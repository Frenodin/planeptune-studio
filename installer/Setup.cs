using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Markup;
using Microsoft.Win32;
using Svs.ModManager;
using Forms=System.Windows.Forms;

namespace Studio.Setup {
    internal sealed class Setup {
        readonly Window win;
        readonly TextBox game,root;
        readonly Button go,back;
        readonly ProgressBar meter;
        bool en,busy,valid;
        volatile bool cancelled;
        CancellationTokenSource fixCancel;
        string run;
        T Find<T>(string name) where T:FrameworkElement{return (T)win.FindName(name);}
        Button B(string name){return Find<Button>(name);}
        TextBlock Text(string name){return Find<TextBlock>(name);}
        string L(string ru,string english){return en?english:ru;}
        static string GameFolder(){
            foreach(var branch in new[]{@"HKEY_LOCAL_MACHINE\SOFTWARE",@"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node"}){
                string path=Registry.GetValue(branch+@"\Microsoft\Windows\CurrentVersion\Uninstall\Steam App 1932160","InstallLocation",null) as string;
                if(path!=null && File.Exists(Path.Combine(path,FixRequirement.GameExe)))return path;
            }
            return "";
        }
        Setup(){
            var assembly=typeof(Setup).Assembly;
            using(var src=assembly.GetManifestResourceStream("Setup.xaml"))win=(Window)XamlReader.Load(src);
            using(var src=assembly.GetManifestResourceStream("Logo.ico")){
                var decoder=new IconBitmapDecoder(src,BitmapCreateOptions.PreservePixelFormat,BitmapCacheOption.OnLoad);
                var frame=decoder.Frames[decoder.Frames.Count-1];
                Find<Image>("Logo").Source=frame;win.Icon=frame;
            }
            game=Find<TextBox>("Game");root=Find<TextBox>("Root");go=B("Go");back=B("Back");meter=Find<ProgressBar>("Meter");
            game.Text=GameFolder();
            root.Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Planeptune Studio");
            B("BrowseGame").Click+=delegate{Choose(game);};B("BrowseRoot").Click+=delegate{Choose(root);};
            B("Language").Click+=delegate{en=!en;Labels();};
            B("Retry").Click+=delegate{Check();};
            B("InstallFix").Click+=delegate{
                try{Process.Start(new ProcessStartInfo(FixRequirement.Release){UseShellExecute=true});}
                catch(Exception){MessageBox.Show(win,FixRequirement.Release,"SVS Fix · Frenodin");}
            };

            B("Cancel").Click+=delegate{if(busy)CancelWork();else win.Close();};
            game.TextChanged+=delegate{Check();};root.TextChanged+=delegate{Check();};
            back.Click+=delegate{if(MessageBox.Show(win,L("Вернуться к предыдущей версии приложения? Проекты сохранятся.","Restore the previous application version? Your projects will be kept."),"Planeptune Studio",MessageBoxButton.YesNo,MessageBoxImage.Question)==MessageBoxResult.Yes)Start(true);};
            go.Click+=delegate{
                if(run!=null){
                    try{Process.Start(new ProcessStartInfo(run){UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(run)});win.Close();}
                    catch(Exception ex){Error(ex.Message);}
                }else Start(false);
            };
            win.Closing+=delegate(object sender,System.ComponentModel.CancelEventArgs e){if(busy){e.Cancel=true;CancelWork();}};
            Labels();
        }
        void Choose(TextBox field){
            using(var dlg=new Forms.FolderBrowserDialog{SelectedPath=field.Text,ShowNewFolderButton=field==root,Description=Text(field==game?"GameLabel":"RootLabel").Text}){
                if(dlg.ShowDialog()==Forms.DialogResult.OK)field.Text=dlg.SelectedPath;
            }
        }
        void Labels(){
            win.Title=L("Установка Planeptune Studio 0.1 Beta.1","Planeptune Studio 0.1 Beta.1 Setup");
            B("Language").Content=L("English","Русский");
            Text("Title").Text=L("Установка редактора и менеджера модов","Install the editor and mod manager");
            Text("Edition").Text=L("Бета-версия 0.1.1   ·   Windows x64   ·   Локальная сборка","0.1 Beta.1   ·   Windows x64   ·   Local build");
            B("InstallFix").Content=L("Открыть SVS Fix от Frenodin на GitHub ↗","Open Frenodin’s SVS Fix on GitHub ↗");
            B("InstallFix").ToolTip=FixRequirement.Release;
            Text("Intro").Text=FixRequirement.Guide(en);


            Text("GameLabel").Text="Neptunia: Sisters VS Sisters";
            Text("RootLabel").Text=L("Папка Planeptune Studio","Planeptune Studio folder");
            B("BrowseRoot").Content=B("BrowseGame").Content=L("Выбрать…","Choose…");
            B("Retry").Content=L("Проверить","Check again");
            B("Cancel").Content=L("Отмена","Cancel");
            back.Content=L("Вернуть прошлую версию","Restore previous version");
            Check();
        }
        void Check(bool refresh=true){
            if(busy || run!=null)return;
            string version;
            var reason=FixRequirement.Inspect(game.Text.Trim(),en,out version);
            valid=reason==null;
            B("InstallFix").Visibility=valid?Visibility.Collapsed:Visibility.Visible;
            Text("Intro").Visibility=valid?Visibility.Collapsed:Visibility.Visible;

            Text("Fix").Text=reason??("✓  SvS Fix "+version+L(" установлен"," installed"));
            Text("Fix").Foreground=valid?Brushes.SeaGreen:Brushes.Firebrick;
            go.IsEnabled=valid && root.Text.Trim().Length>3;
            string[] old={"",""};
            bool interrupted=false;
            try{
                var path=root.Text.Trim();
                if(Path.IsPathRooted(path)){
                    old=Install.State(path);
                    interrupted=Install.Interrupted(path,old);
                }
                if(refresh){
                    Text("Result").Foreground=Brushes.DimGray;
                    Text("Result").Text=interrupted?
                        L("Установка прервалась. Проверим уже записанные файлы и распакуем только недостающие.",
                          "Setup was interrupted. We’ll check existing files and extract only what’s missing."):
                        L("Потребуется около ","Allow about ")+Build.Megabytes+L(" МБ. Проекты и настройки хранятся отдельно в UserData."," MB. Projects and settings are kept separately in UserData.");
                }
            }catch(Exception){go.IsEnabled=false;Error("active-version.txt");}
            back.Visibility=old[1]==""?Visibility.Collapsed:Visibility.Visible;back.IsEnabled=valid;
            go.Content=interrupted?L("Продолжить","Resume"):
                old[0]==""?L("Установить","Install"):old[0]=="v-"+Build.Digest.Substring(0,16)?L("Проверить файлы","Verify files"):L("Обновить","Update");
        }
        void Error(string text){Text("Result").Foreground=Brushes.Firebrick;Text("Result").Text=text;}
        void CancelWork(){
            if(fixCancel==null)cancelled=true;
            else if(B("Cancel").IsEnabled)fixCancel.Cancel();
        }
        void SetInputs(bool enabled){
            foreach(var c in new Control[]{game,root,B("Language"),go,back,B("BrowseGame"),B("BrowseRoot"),B("Retry"),B("InstallFix")})
                c.IsEnabled=enabled;
        }
        async void Start(bool rollback){
            if(busy || !valid)return;
            cancelled=false;busy=true;
            var destination=root.Text.Trim();var folder=game.Text.Trim();
            SetInputs(false);
            meter.Value=0;meter.Visibility=Visibility.Visible;
            Text("Result").Foreground=Brushes.DimGray;
            Text("Result").Text=L("Проверяем файлы…","Verifying files…");
            IProgress<int> progress=new Progress<int>(p=>{meter.Value=p;if(p>=8 && !rollback && busy)Text("Result").Text=L("Подготовка бета-версии 0.1.1","Preparing 0.1 Beta.1")+"   "+p+"%";});
            try{
                run=await Task.Run(()=>Install.Run(destination,folder,en,rollback,progress.Report,()=>cancelled));
                Text("Title").Text=rollback?L("Предыдущая версия восстановлена","Previous version restored"):L("Всё готово","Ready to use");
                Text("Intro").Visibility=Visibility.Visible;Text("Intro").Text=L("Можно открыть Planeptune Studio. Установка модов доступна во вкладке «Моды».","Open Planeptune Studio. Use the Mods tab to manage packages.");
                Text("Result").Text=run;meter.Value=100;go.Content=L("Открыть","Open");go.IsEnabled=true;go.Focus();
                B("Cancel").Content=L("Закрыть","Close");back.Visibility=Visibility.Collapsed;
            }catch(Exception e){
                meter.Visibility=Visibility.Collapsed;
                Error(e is OperationCanceledException?L("Установка отменена","Installation cancelled"):e.GetBaseException().Message);
                SetInputs(true);
            }finally{busy=false;Check(false);}
        }
        [STAThread] static int Main(){
            try{var app=new Application();return app.Run(new Setup().win);}
            catch(Exception e){MessageBox.Show(e.GetBaseException().Message,"Planeptune Studio");return 1;}
        }
    }
}
