#pragma warning disable 0649
using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Svs.ModManager {
    internal sealed partial class PlayableWizard {
        public class SurfaceInfo {
            public string name,image;
            public int[] size;
            public double[] color;
        }
        public class SkinCheck {
            public string armature,token;
            public int peak,reduced,normalized,unweighted,vertices,triangles,drivers;
            public double height,factor;
            public string[] errors;
            public SurfaceInfo[] materials;
            public Dictionary<string,object> skeleton;
            public Report bundle;
        }
        string BlenderSummary(SkinCheck data){
            var rows=new List<string>{
                data.armature+"   ·   "+((System.Collections.ICollection)data.skeleton["rows"]).Count+D(" костей"," bones")+
                    "   ·   "+data.vertices+D(" вершин"," vertices")+"   ·   "+data.triangles+D(" треугольников"," triangles"),
                D("Рост ","Height ")+data.height.ToString("0.###")+D(" м     ·     Метры на единицу "," m     ·     Metres per unit ")+data.factor.ToString("0.######"),
                D("Максимум влияний на вершину ","Peak influences per vertex ")+data.peak+
                    D("     ·     Без веса ","     ·     Unweighted ")+data.unweighted,
                D("Приведено к сумме 1  ","Normalised to 1  ")+data.normalized+
                    D("     ·     Сокращено до 4 влияний  ","     ·     Limited to 4 influences  ")+data.reduced,
                "",D("Материалы","Materials")+"  ·  "+data.materials.Length
            };
            foreach(var m in data.materials)rows.Add(m.name+"    "+(m.image==null?
                "RGBA  "+String.Join("  ",m.color.Select(v=>v.ToString("0.##"))):
                m.image+"   "+String.Join(" × ",m.size)));
            return String.Join("\n",rows);
        }
        void OpenBlenderHero(){
            if(inProgress || HeroBase.SelectedIndex<0)return;
            int prototype=prototypes[HeroBase.SelectedIndex].id;
            var panel=new DockPanel{Margin=new Thickness(20,16,20,16)};
            var window=new Window{Owner=view,Title=D("Импорт героя из Blender","Import hero from Blender"),
                Content=panel,Width=770,Height=590,MinWidth=650,MinHeight=450,
                MaxHeight=SystemParameters.WorkArea.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Background=SystemColors.WindowBrush};
            var header=new StackPanel();
            DockPanel.SetDock(header,Dock.Top);panel.Children.Add(header);
            header.Children.Add(new TextBlock{Text=D("Модель и скелет","Model and armature")+"   ·   "+D("прототип","prototype")+" #"+prototype,FontSize=20,FontWeight=FontWeights.SemiBold});
            header.Children.Add(new TextBlock{Text=D("Один скелет в исходной позе. Для текстур используйте Base Color и UV. Движения берутся у прототипа SvS.",
                "One armature in rest pose. Use Base Color and UV for textures. Motion comes from the SvS prototype."),TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,4,0,14)});
            Func<string,string,Button> button=(name,title)=>new Button{Name=name,Content=title,Padding=new Thickness(12,5,12,5),Margin=new Thickness(4,0,0,0)};
            var choose=button("Choose",D("Выбрать файл…","Browse…"));
            var path=new TextBox{Name="File",Padding=new Thickness(5),VerticalContentAlignment=VerticalAlignment.Center};
            var fileRow=new DockPanel();DockPanel.SetDock(choose,Dock.Right);
            fileRow.Children.Add(choose);fileRow.Children.Add(path);header.Children.Add(fileRow);
            var options=new WrapPanel{Margin=new Thickness(0,10,0,10)};header.Children.Add(options);
            Action<FrameworkElement,string,double> field=(control,label,width)=>{
                var column=new StackPanel{Margin=new Thickness(0,0,14,4),Width=width};
                column.Children.Add(new TextBlock{Text=label,Margin=new Thickness(0,0,0,4)});
                System.Windows.Automation.AutomationProperties.SetName(control,label);
                control.Height=30;column.Children.Add(control);options.Children.Add(column);
            };
            var form=new ComboBox{Name="Form",ItemsSource=new[]{D("Обычная","Normal"),"HDD",SlotTitle(currentSlot)},SelectedIndex=0};
            var axes=new[]{"+X","-X","+Y","-Y","+Z","-Z"};
            var front=new ComboBox{Name="Front",ItemsSource=axes,SelectedIndex=3};
            var up=new ComboBox{Name="Up",ItemsSource=axes,SelectedIndex=4};
            var scale=new TextBox{Name="Scale",Text="1",Padding=new Thickness(6,3,6,3)};
            field(form,D("Форма","Form"),168);field(front,D("Вперёд","Forward"),105);
            field(up,D("Вверх","Up"),105);field(scale,D("Масштаб ×","Scale ×"),118);
            var bottom=new StackPanel();DockPanel.SetDock(bottom,Dock.Bottom);panel.Children.Add(bottom);
            var status=new TextBlock{Name="CheckStatus",TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,10,0,12)};
            bottom.Children.Add(new ScrollViewer{MaxHeight=80,Content=status,VerticalScrollBarVisibility=ScrollBarVisibility.Auto});
            var actions=new WrapPanel{HorizontalAlignment=HorizontalAlignment.Right};
            bottom.Children.Add(actions);
            var back=button("Back",D("Назад","Back"));back.IsCancel=true;
            var bones=button("Bones",D("Карта костей…","Bone mapping…"));
            var inspect=button("Inspect",D("Проверить","Check"));
            var apply=button("Assign",D("Назначить форму","Assign form"));
            foreach(var b in new[]{back,bones,inspect,apply})actions.Children.Add(b);
            var summary=new TextBlock{Name="Summary",TextWrapping=TextWrapping.Wrap,LineHeight=23,Padding=new Thickness(12)};
            panel.Children.Add(new Border{Background=new SolidColorBrush(Color.FromArgb(15,80,110,150)),CornerRadius=new CornerRadius(8),
                Child=new ScrollViewer{Content=summary,VerticalScrollBarVisibility=ScrollBarVisibility.Auto}});
            var serializer=new JavaScriptSerializer{MaxJsonLength=8000000};
            string mapFile=null,signature=null;
            SkinCheck state=null;
            bool busy=false;
            Action reset=()=>{
                state=null;apply.IsEnabled=bones.IsEnabled=false;summary.Text="";
                status.Foreground=SystemColors.ControlTextBrush;
                status.Text=D("Выберите доверенный файл .blend, .glb, .gltf или .fbx и нажмите «Проверить».",
                    "Choose a trusted .blend, .glb, .gltf or .fbx file and click Check.");
            };
            reset();
            path.TextChanged+=delegate{reset();};scale.TextChanged+=delegate{reset();};
            form.SelectionChanged+=delegate{reset();};front.SelectionChanged+=delegate{reset();};up.SelectionChanged+=delegate{reset();};
            choose.Click+=delegate{
                var dialog=new Microsoft.Win32.OpenFileDialog{Filter="Blender · GLB · glTF · FBX|*.blend;*.glb;*.gltf;*.fbx"};
                if(dialog.ShowDialog(window)==true)path.Text=dialog.FileName;
            };
            window.Closing+=(s,e)=>{if(busy)e.Cancel=true;};
            Func<bool,Task> check=async confirm=>{
                if(busy || (confirm && (state==null || state.token==null)))return;
                try{
                    busy=true;actions.IsEnabled=header.IsEnabled=false;
                    var file=path.Text.Trim().Trim('"');
                    if(!File.Exists(file))throw new FileNotFoundException(D("Укажите файл модели.","Choose a model file."));
                    double factor;
                    if(!Double.TryParse(scale.Text.Replace(',','.'),NumberStyles.AllowDecimalPoint,CultureInfo.InvariantCulture,out factor) ||
                       factor<.0001 || factor>10000)throw new FormatException(D("Масштаб от 0,0001 до 10000.","Scale must be 0.0001–10000."));
                    string id;
                    using(var hash=System.Security.Cryptography.SHA256.Create())
                        id=BitConverter.ToString(hash.ComputeHash(System.Text.Encoding.UTF8.GetBytes(Path.GetFullPath(file).ToUpperInvariant()))).Replace("-","");
                    mapFile=Path.Combine(Path.GetDirectoryName(Path.GetFullPath(EditorText.Preference)),"BoneMaps","Blender-"+id+".json");
                    object boneMap=null;
                    if(File.Exists(mapFile)){
                        try{
                            if(new FileInfo(mapFile).Length>65536)throw new InvalidDataException("Bone map size");
                            boneMap=serializer.DeserializeObject(File.ReadAllText(mapFile))??new object();
                        }catch(Exception){boneMap=new object();}
                    }
                    var input=new{path=file,blender=new{front=front.SelectedItem,up=up.SelectedItem,form=slots[form.SelectedIndex].ToLowerInvariant(),
                        prototype=prototype,scale=factor,boneMap=boneMap,confirm=confirm?state.token:null}};
                    status.Text=D("Blender проверяет привязки…","Checking bindings in Blender…");
                    status.Foreground=SystemColors.ControlTextBrush;
                    var result=await Task.Run(()=>serializer.Deserialize<SkinCheck>(run("hero-import",input)));
                    state=result;
                    signature=(string)result.skeleton["signature"];
                    summary.Text=BlenderSummary(result);
                    bones.IsEnabled=signature.Length==64;
                    bool valid=result.token!=null && result.errors.Length==0;
                    apply.IsEnabled=valid;
                    status.Foreground=valid?Brushes.DarkGreen:Brushes.Firebrick;
                    status.Text=valid?D("Проверено. Вспомогательные узлы SvS · ","Checked. Additional SvS drivers · ")+result.drivers:
                        String.Join("\n",result.errors);
                    if(confirm && result.bundle!=null){
                        var info=result.bundle;
                        var selected=slots[form.SelectedIndex];
                        var active=slots.Select(ReadRig).ToArray();
                        active[form.SelectedIndex]=new Rig{sha=info.sha,address=info.models.Single().address};
                        if(!rigs.Any(i=>i.sha==info.sha))rigs.Add(info);
                        for(int i=0;i<slots.Length;i++)FillChoices(slots[i],active[i]);
                        Label("RigSources").Text=D("Библиотека проектов · ","Project library · ")+rigs.Sum(r=>r.models.Length)+D(" моделей"," models");
                        Status.Text=Path.GetFileName(file)+"   ·   "+form.SelectedItem+"   ·   +"+info.added+D(" байт"," bytes");
                        busy=false;window.DialogResult=true;
                        PreviewRig(selected);
                    }
                }catch(Exception e){
                    reset();status.Foreground=Brushes.Firebrick;status.Text=e.GetBaseException().Message;
                }finally{busy=false;actions.IsEnabled=header.IsEnabled=true;}
            };
            inspect.Click+=async delegate{await check(false);};
            apply.Click+=async delegate{await check(true);};
            bones.Click+=async delegate{
                if(state!=null && CrossGame.EditBones(window,state.armature,serializer.Serialize(state.skeleton),mapFile)){
                    reset();await check(false);
                }
            };
            window.ShowDialog();
        }
    }
}
