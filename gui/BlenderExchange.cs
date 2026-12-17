using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class ModelPreview {
        private SceneData exchangeScene;
        private const string BlendFilter="Blender|*.blend|glTF binary|*.glb|glTF|*.gltf|FBX|*.fbx";
        private string ChooseExchange(){
            var open=new Microsoft.Win32.OpenFileDialog{Filter="Blender · GLB · glTF · FBX|*.blend;*.glb;*.gltf;*.fbx|"+BlendFilter,
                Title=WL("Выберите доверенный файл модели","Select a trusted model file")};
            return open.ShowDialog(window)==true?open.FileName:null;
        }
        private void SetupBlender(bool world){
            var tool=UI<Button>("BlenderExchange");
            tool.Click+=delegate{
                var menu=new ContextMenu{PlacementTarget=tool};
                if(!world){
                    var send=new MenuItem{Header=WL("Экспорт статической модели…","Export static model…"),IsEnabled=exchangeScene!=null};
                    send.Click+=async delegate{await ExportExchange(null,exchangeScene);};
                    menu.Items.Add(send);
                    var clip=clips.SelectedItem as MotionClip;
                    var rig=new MenuItem{Header=WL("Скелет и выбранный клип…","Rig and selected clip…"),
                        IsEnabled=exchangeScene!=null && exchangeScene.animation!=null && sampler!=null && clip!=null && clips.SelectedIndex>0};
                    rig.Click+=async delegate{await ExportExchange(null,exchangeScene,true);};
                    menu.Items.Add(rig);
                }
                var convert=new MenuItem{Header=WL("Преобразовать файл модели…","Convert model file…")};
                convert.Click+=async delegate{string file=ChooseExchange();if(file!=null)await ExportExchange(file,null);};
                menu.Items.Add(convert);menu.IsOpen=true;
            };
        }
        private async Task ExportExchange(string source,SceneData data,bool rig=false){
            if(source==null && data==null)return;
            var save=new Microsoft.Win32.SaveFileDialog{Filter=BlendFilter,AddExtension=true,Title=WL("Новый файл модели","New model file"),
                FileName=source==null?"Model-"+record.id:Path.GetFileNameWithoutExtension(source)+"-studio"};
            if(save.ShowDialog(window)!=true)return;
            if(File.Exists(save.FileName)){status.Text=WL("Выберите новое имя файла.","Choose a new file name.");return;}
            var button=UI<Button>("BlenderExchange");
            button.IsEnabled=false;
            try{
                status.Text=WL("Blender · подготовка модели…","Blender · preparing model…");
                var row=await Exchange(data==null?"convert":rig?"rig":"preview",source,save.FileName,data);
                status.Text=save.FileName+" · "+ModDisplay.Size(row.size);
            }catch(Exception ex){status.Text=ex.GetBaseException().Message;}
            finally{button.IsEnabled=true;}
        }
        private Task<LibraryProp> Exchange(string action,string source,string dest,SceneData data){
            string helper=Path.Combine(Path.GetDirectoryName(script),"blender_bridge.py");
            var selected=action=="rig"?(MotionClip)clips.SelectedItem:null;
            return Task.Run(()=>{
                var parser=new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue};
                string tmp=null;
                try{
                    if(data!=null){
                        tmp=Path.GetTempFileName();
                        File.WriteAllText(tmp,parser.Serialize(new{meshes=data.meshes,textures=data.textures,
                            animation=selected==null?null:data.animation,clip=selected==null?null:selected.Name}));
                        source=tmp;
                    }
                    var command=EditorRuntime.Command(python,helper,action+" "+StatusScreen.Argument(source)+" "+StatusScreen.Argument(dest));
                    using(var process=Process.Start(command)){
                        var errors=process.StandardError.ReadToEndAsync();
                        var report=process.StandardOutput.ReadToEnd();
                        process.WaitForExit();
                        if(process.ExitCode!=0)throw new IOException(errors.Result.Trim().Split('\n').Last());
                        return parser.Deserialize<LibraryProp>(report);
                    }
                }finally{if(tmp!=null)File.Delete(tmp);}
            });
        }
    }
}
