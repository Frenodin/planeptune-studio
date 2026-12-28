using System;
using System.IO;
using System.Diagnostics;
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
                Find<Image>("Logo").Source=Find<Image>("ProgressLogo").Source=frame;win.Icon=frame;
            }
            game=Find<TextBox>("Game");root=Find<TextBox>("Root");go=B("Go");back=B("Back");meter=Find<ProgressBar>("Meter");
            game.Text=GameFolder();
            root.Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Planeptune Studio");
            B("BrowseGame").Click+=delegate{Choose(game);};B("BrowseRoot").Click+=delegate{Choose(root);};
            B("Language").Click+=delegate{en=!en;Labels();};
            B("Retry").Click+=delegate{Check();};
            B("InstallFix").Click+=delegate{Visit(FixRequirement.Release);};
            B("FixPage").Click+=delegate{Visit(FixRequirement.Release);};
            B("Guide").Click+=delegate{Visit(GuideUrl());};
            B("JumpGame").Click+=delegate{FocusPath(game);};
            B("JumpRoot").Click+=delegate{FocusPath(root);};
            win.SizeChanged+=delegate{
                Find<Border>("Rail").Visibility=win.ActualWidth<805?Visibility.Collapsed:Visibility.Visible;
            };
            var screen=SystemParameters.WorkArea;
            win.Height=Math.Min(win.Height,screen.Height);
            win.Width=Math.Min(win.Width,screen.Width);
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
        string GuideUrl(){
            return "https://frenodin.github.io/planeptune-studio/"+L("ru","en")+"/install.html";
        }
        void Visit(string url){
            try{Process.Start(new ProcessStartInfo(url){UseShellExecute=true});}
            catch(Exception){MessageBox.Show(win,url,"Planeptune Studio");}
        }
        void FocusPath(TextBox path){
            path.BringIntoView();
            path.Focus();
            path.SelectAll();
        }
        void ShowProgress(bool visible){
            Find<StackPanel>("Choices").Visibility=visible?Visibility.Collapsed:Visibility.Visible;
            Find<Border>("Progress").Visibility=visible?Visibility.Visible:Visibility.Collapsed;
            Find<Grid>("Shortcuts").Visibility=visible?Visibility.Collapsed:Visibility.Visible;
            Find<ScrollViewer>("Body").ScrollToHome();
        }
        void Choose(TextBox field){
            using(var dlg=new Forms.FolderBrowserDialog{SelectedPath=field.Text,ShowNewFolderButton=field==root,Description=Text(field==game?"GameLabel":"RootLabel").Text}){
                if(dlg.ShowDialog()==Forms.DialogResult.OK)field.Text=dlg.SelectedPath;
            }
        }
        void Labels(){
            win.Title=L("Установка Planeptune Studio 0.1 Beta.2","Planeptune Studio 0.1 Beta.2 Setup");
            B("Language").Content=L("English","Русский");
            Text("Overview").Text=L("Установка","Setup");
            Text("NavGame").Text=L("Папка игры","Game folder");
            Text("NavRoot").Text=L("Папка Studio","Studio folder");
            Text("Help").Text=L("Помощь","Help");
            Text("NavHelp").Text=L("Инструкция","Install guide");
            Text("NavFix").Text="SVS Fix "+FixRequirement.Current;
            B("Guide").ToolTip=GuideUrl();
            B("FixPage").ToolTip=FixRequirement.Release;
            Text("Edition").Text="0.1 Beta.2 · Revised";
            Text("Stage").Text=L("Выбор папок","Folders");
            Text("Subtitle").Text=L("Редактор игры и менеджер модов для Neptunia: Sisters VS Sisters",
                "Game editor and mod manager for Neptunia: Sisters VS Sisters");
            B("InstallFix").Content=L("Открыть SVS Fix от Frenodin на GitHub ↗","Open Frenodin’s SVS Fix on GitHub ↗");
            B("InstallFix").ToolTip=FixRequirement.Release;
            Text("Intro").Text=FixRequirement.SetupName+L(" включает BepInEx IL2CPP."," includes BepInEx IL2CPP.");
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
            Find<StackPanel>("FixHelp").Visibility=valid?Visibility.Collapsed:Visibility.Visible;
            var tone=valid?Color.FromRgb(17,117,73):Color.FromRgb(160,63,18);
            Text("Fix").Text=reason??("SVS Fix "+version+" (Revised)"+L(" установлен"," installed"));
            Text("Fix").Foreground=new SolidColorBrush(tone);
            Find<Border>("Signal").Background=new SolidColorBrush(Color.FromArgb(25,tone.R,tone.G,tone.B));
            var icon=Find<System.Windows.Shapes.Path>("StatusIcon");
            icon.Stroke=Text("Fix").Foreground;
            icon.Data=Geometry.Parse(valid?"M5,9 L8,12 L13,6":"M9,5 V10 M9,13 h0.1");
            Text("Space").Text=L("Потребуется около ","Allow about ")+Build.Megabytes+L(" МБ на диске."," MB of disk space.");
            var folder=root.Text.Trim();
            if(folder.Length>2 && folder[1]==':' && (folder[2]=='\\' || folder[2]=='/')){
                try{
                    var drive=new DriveInfo(folder.Substring(0,1));
                    if(drive.DriveType==DriveType.Fixed && drive.IsReady){
                        var free=drive.AvailableFreeSpace;
                        var space=free>=1073741824?(free/1073741824.0).ToString("0.#",System.Globalization.CultureInfo.GetCultureInfo(en?"en-US":"ru-RU"))+L(" ГБ"," GB"):
                            (free/1048576)+L(" МБ"," MB");
                        Text("Space").Text+="  ·  "+L("Свободно ","Free space ")+space;
                    }
                }catch(IOException){}catch(UnauthorizedAccessException){}catch(ArgumentException){}
            }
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
                        L("Проекты и настройки хранятся отдельно в папке UserData.","Projects and settings are kept separately in UserData.");
                }
            }catch(Exception){go.IsEnabled=false;Error("active-version.txt");}
            Text("Title").Text=interrupted?L("Продолжить установку","Resume installation"):
                old[0]==""?L("Установка Planeptune Studio","Install Planeptune Studio"):
                old[0]=="v-"+Build.Digest.Substring(0,16)?L("Проверка Planeptune Studio","Verify Planeptune Studio"):
                L("Обновление Planeptune Studio","Update Planeptune Studio");
            back.Visibility=old[1]==""?Visibility.Collapsed:Visibility.Visible;back.IsEnabled=valid;
            go.Content=interrupted?L("Продолжить","Resume"):
                old[0]==""?L("Установить","Install"):old[0]=="v-"+Build.Digest.Substring(0,16)?L("Проверить файлы","Verify files"):L("Обновить","Update");
        }
        void Error(string text){Text("Result").Foreground=Brushes.Firebrick;Text("Result").Text=text;}
        void CancelWork(){
            cancelled=true;
            B("Cancel").IsEnabled=false;
            Text("Result").Text=L("Отменяем установку…","Cancelling setup…");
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
            ShowProgress(true);back.Visibility=Visibility.Collapsed;
            meter.Value=0;
            Text("Stage").Text=rollback?L("Восстановление","Restore"):L("Установка","Setup");
            Text("Title").Text=rollback?L("Возвращаем предыдущую версию","Restoring the previous version"):
                L("Подготовка Planeptune Studio","Preparing Planeptune Studio");
            Text("Percent").Text="0%";
            Text("RunPath").Text=destination;
            Text("Result").Foreground=Brushes.DimGray;
            Text("Result").Text=L("Если прервать установку, её можно будет продолжить.","You can resume an interrupted installation.");
            Text("Operation").Text=L("Проверка файлов","Checking files");
            IProgress<int> progress=new Progress<int>(p=>{
                if(!busy || run!=null)return;
                meter.Value=p;Text("Percent").Text=p+"%";
                if(p>=96)Text("Operation").Text=L("Завершение установки","Finishing setup");
                else if(p>=8 && !rollback)Text("Operation").Text=L("Подготовка файлов","Preparing files");
            });
            try{
                run=await Task.Run(()=>Install.Run(destination,folder,en,rollback,progress.Report,()=>cancelled));
                Text("Title").Text=rollback?L("Предыдущая версия восстановлена","Previous version restored"):L("Всё готово","Ready to use");
                Text("Stage").Text=L("Готово","Complete");
                Text("Subtitle").Text=L("Управляйте пакетами на вкладке «Моды».","Manage packages from the Mods tab.");
                Text("Operation").Text="Planeptune Studio";Text("Percent").Text="100%";Text("RunPath").Text=run;
                Text("Result").Text=L("Проекты и настройки хранятся в папке UserData.","Projects and settings are stored in UserData.");
                meter.Value=100;go.Content=L("Открыть","Open");go.IsEnabled=true;go.Focus();
                B("Cancel").Content=L("Закрыть","Close");back.Visibility=Visibility.Collapsed;
            }catch(Exception e){
                ShowProgress(false);Text("Stage").Text=L("Выбор папок","Folders");
                Error(e is OperationCanceledException?L("Установка отменена","Installation cancelled"):e.GetBaseException().Message);
                SetInputs(true);
                Text("Result").BringIntoView();
            }finally{busy=false;B("Cancel").IsEnabled=true;Check(false);}
        }
        [STAThread] static int Main(){
            try{var app=new Application();return app.Run(new Setup().win);}
            catch(Exception e){MessageBox.Show(e.GetBaseException().Message,"Planeptune Studio");return 1;}
        }
    }
}
