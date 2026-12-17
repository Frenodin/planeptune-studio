using System;
using System.IO;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Windows;

namespace Studio.Setup {
    internal static class Launcher {
        [STAThread] static int Main(){
            try{
                var root=AppDomain.CurrentDomain.BaseDirectory;
                string id=File.ReadAllText(Path.Combine(root,"active-version.txt")).Split(',')[0];
                if(!Regex.IsMatch(id,@"\Av-[a-f0-9]{16}\z"))throw new InvalidDataException("active-version.txt");
                var folder=Path.Combine(root,id);
                var data=Path.Combine(root,"UserData");
                var start=new ProcessStartInfo(Path.Combine(folder,"Planeptune Studio.exe")){UseShellExecute=false,WorkingDirectory=folder};
                start.EnvironmentVariables["SVS_STUDIO_INSTALL_DATA"]=data;
                start.EnvironmentVariables["SVS_EDITOR_LANGUAGE_FILE"]=Path.Combine(data,"editor-language.txt");
                Process.Start(start);
                return 0;
            }catch(Exception e){MessageBox.Show(e.Message,"Planeptune Studio",MessageBoxButton.OK,MessageBoxImage.Error);return 1;}
        }
    }
}
