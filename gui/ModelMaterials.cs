using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Media.Media3D;

namespace Svs.ModManager
{
    internal sealed partial class ModelPreview
    {
        private sealed class MaterialEdit
        {
            public double[] values { get; set; }
            public string name { get; set; }
            public string png { get; set; }

            public bool Same(MaterialEdit other)
            {
                return other!=null && name==other.name && png==other.png &&
                       ((values==null && other.values==null) || (values!=null && other.values!=null && values.SequenceEqual(other.values)));
            }
        }

        private sealed class MaterialField
        {
            public string key { get; set; }
            public string kind { get; set; }
            public double[] values { get; set; }
            public double? low { get; set; }
            public double? high { get; set; }
            public string texture { get; set; }
            public string textureName { get; set; }
            public string pathID { get; set; }
            public int width { get; set; }
            public int height { get; set; }
            public bool replaceable { get; set; }
            public string Label { get; set; }
            public override string ToString() {return Label;}
        }

        private sealed class ModelMaterial
        {
            public string key { get; set; }
            public string name { get; set; }
            public string pathID { get; set; }
            public string member { get; set; }
            public string bundle { get; set; }
            public string shader { get; set; }
            public string baseColor { get; set; }
            public string baseTexture { get; set; }
            public string[] uses { get; set; }
            public MaterialField[] fields { get; set; }
            public string revision { get; set; }
            public Dictionary<string,MaterialEdit> edits { get; set; }
            public Dictionary<string,MaterialEdit> draft;
            public MaterialStack stack {get;set;}
            public MaterialStack working;
            public PropertyLayer typing;
            public bool stackChanged;
            public void ResetLayers() {
                draft=new Dictionary<string,MaterialEdit>(edits);
                working=stack==null?null:stack.Copy();typing=null;stackChanged=false;
            }
            public bool Changed { get {return stackChanged || edits.Count!=draft.Count || draft.Any(pair=>
                !edits.ContainsKey(pair.Key) || !pair.Value.Same(edits[pair.Key]));} }
            public override string ToString() {return name;}
        }

        private sealed class MaterialResult
        {
            public Dictionary<string,string> revisions { get; set; }
            public string path { get; set; }
            public int total { get; set; }
            public string[] bundles { get; set; }
        }

        private SceneData materialScene;
        private Model3DGroup materialRest, materialOriginal;
        private string[] surfaceMaterialKeys;
        private ComboBox materialList, fieldList;
        private Border materialPane;
        private TextBox materialValue, materialFilter;
        private CheckBox compareMaterials;
        private bool fillingMaterials, materialBusy, invalidValue, restoringVariant;
        private double priorWidth, expandedWidth, priorHeight, expandedHeight;
        private string exportDirectory;

        private T UI<T>(string id) where T:FrameworkElement {return (T)window.FindName(id);}
        private ModelMaterial SelectedMaterial {get {return materialList.SelectedItem as ModelMaterial;}}
        private MaterialField SelectedField {get {return fieldList.SelectedItem as MaterialField;}}
        private bool DirtyMaterials {get {return materialScene!=null && materialScene.materials.Any(m=>m.Changed);}}
        private static string T(string text) {return EditorText.T(text);}

        private void InitializeMaterials()
        {
            InitMaterialLayers();
            materialPane=UI<Border>("MaterialPanel"); materialList=UI<ComboBox>("MaterialList"); fieldList=UI<ComboBox>("MaterialField");
            materialValue=UI<TextBox>("MaterialValue"); materialFilter=UI<TextBox>("MaterialFilter");
            compareMaterials=UI<CheckBox>("MaterialCompare");
            UI<Button>("ShowMaterials").Click+=delegate {ToggleMaterialPane(!materialPane.IsVisible);};
            UI<Button>("MaterialBack").Click+=delegate {ToggleMaterialPane(false);};
            materialList.SelectionChanged+=delegate {if (!fillingMaterials) SelectMaterial();};
            fieldList.SelectionChanged+=delegate {if (!fillingMaterials) SelectMaterialField();};
            materialFilter.TextChanged+=delegate {if (!fillingMaterials) FilterFields();};
            materialValue.TextChanged+=delegate {if (!fillingMaterials) EditNumber();};
            compareMaterials.Checked+=delegate {RedrawMaterials();};
            compareMaterials.Unchecked+=delegate {RedrawMaterials();};
            UI<Button>("MaterialSwatch").Click+=delegate {PickColor();};
            UI<Button>("MaterialImport").Click+=delegate {ImportImage();};
            UI<Button>("CopyMaterialId").Click+=delegate {
                if (SelectedMaterial==null) return;
                try {Clipboard.SetText(SelectedMaterial.pathID);} catch (System.Runtime.InteropServices.ExternalException ex) {MaterialMessage(ex.Message);}
            };
            UI<Button>("ResetProperty").Click+=delegate {
                if (SelectedField==null) return;
                EditProperty(SelectedMaterial,SelectedField.key,null);
                RenderMaterial(SelectedMaterial);
                SelectMaterialField();
                MaterialMessage(null);
            };
            EditActions.Attach(window,UI<Button>("MaterialSave"),UI<TextBlock>("MaterialState"));
            UI<Button>("MaterialRevert").Click+=delegate {
                foreach(var m in materialScene.materials.Where(m=>m.Changed)) {
                    m.ResetLayers();
                    RenderMaterial(m);
                }
                invalidValue=false;
                if(SelectedMaterial!=null)ShowLayers(SelectedMaterial);
                SelectMaterialField();
                MaterialMessage(null);
            };
            UI<Button>("MaterialSave").Click+=async delegate {await WriteMaterials(false);};
            UI<Button>("MaterialExport").Click+=async delegate {await WriteMaterials(true);};
            UI<Button>("MaterialFolder").Click+=delegate {
                if (Directory.Exists(exportDirectory)) Process.Start(new ProcessStartInfo(exportDirectory){UseShellExecute=true});
            };
            window.SizeChanged+=delegate {fitPane.Width=materialPane.Width=Math.Min(320,Math.Max(205,window.ActualWidth*.37));};
        }

        private void ToggleMaterialPane(bool visible)
        {
            if (visible && materialScene==null) return;
            SetInspector(visible ? materialPane : null);
            if (visible) materialList.Focus();
        }

        private void SetInspector(FrameworkElement pane)
        {
            if(pane!=fitPane) CloseLook();
            if (pane!=null && !materialPane.IsVisible && !fitPane.IsVisible) {
                priorWidth=window.ActualWidth;
                expandedWidth=Math.Min(window.MaxWidth,Math.Max(priorWidth,1060));
                priorHeight=window.ActualHeight;
                expandedHeight=Math.Min(window.MaxHeight,Math.Max(priorHeight,750));
                if (window.WindowState==WindowState.Normal && expandedWidth>priorWidth) {
                    window.Left=Math.Max(SystemParameters.WorkArea.Left,Math.Min(window.Left-(expandedWidth-priorWidth)/2,
                        SystemParameters.WorkArea.Right-expandedWidth));
                    window.Width=expandedWidth;
                }
                if (window.WindowState==WindowState.Normal && expandedHeight>priorHeight) {
                    window.Top=Math.Max(SystemParameters.WorkArea.Top,Math.Min(window.Top-(expandedHeight-priorHeight)/2,
                        SystemParameters.WorkArea.Bottom-expandedHeight));
                    window.Height=expandedHeight;
                }
            } else if (pane==null && window.WindowState==WindowState.Normal) {
                if (priorWidth>0 && Math.Abs(window.ActualWidth-expandedWidth)<2) {
                    window.Left=Math.Min(SystemParameters.WorkArea.Right-priorWidth,window.Left+(expandedWidth-priorWidth)/2);
                    window.Width=priorWidth;
                }
                if (priorHeight>0 && Math.Abs(window.ActualHeight-expandedHeight)<2) {
                    window.Top=Math.Min(SystemParameters.WorkArea.Bottom-priorHeight,window.Top+(expandedHeight-priorHeight)/2);
                    window.Height=priorHeight;
                }
            }
            materialPane.Visibility=pane==materialPane ? Visibility.Visible : Visibility.Collapsed;
            fitPane.Visibility=pane==fitPane ? Visibility.Visible : Visibility.Collapsed;
        }

        private bool MayLeaveMaterials()
        {
            if (materialBusy) return false;
            return !DirtyMaterials || MessageBox.Show(window,T("Отбросить несохранённые правки материалов?"),
                T("Материалы"),MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)==MessageBoxResult.Yes;
        }

        private void ClearMaterials()
        {
            fillingMaterials=true;
            try {
                materialScene=null; materialRest=null; materialOriginal=null; surfaceMaterialKeys=null;
                materialList.ItemsSource=null; fieldList.ItemsSource=null; compareMaterials.IsChecked=false;
                UI<Button>("ShowMaterials").IsEnabled=false;
                invalidValue=false; exportDirectory=null;
                UI<Button>("MaterialFolder").Visibility=Visibility.Collapsed;
            } finally {fillingMaterials=false;}
        }

        private Model3DGroup BindMaterials(SceneData scene,Model3DGroup frozen)
        {
            if (scene.materials==null || scene.materials.Length==0) {
                if (materialPane.IsVisible) ToggleMaterialPane(false);
                return frozen;
            }
            materialScene=scene; materialOriginal=frozen;
            materialRest=new Model3DGroup();
            foreach (GeometryModel3D part in frozen.Children)
                materialRest.Children.Add(new GeometryModel3D(part.Geometry,part.Material){BackMaterial=part.BackMaterial});
            surfaceMaterialKeys=scene.meshes.SelectMany(mesh=>mesh.parts.Select(part=>part.material)).ToArray();
            foreach (var m in scene.materials) {
                if (m.edits==null) m.edits=new Dictionary<string,MaterialEdit>();
                m.ResetLayers();
                foreach (var f in m.fields) {
                    string role=f.key==m.baseColor ? T("Основной цвет") : f.key==m.baseTexture ? T("Основная текстура") : null;
                    f.Label=role==null ? f.key : role+" · "+f.key;
                }
            }
            RedrawMaterials();
            materialList.ItemsSource=scene.materials;
            materialList.SelectedIndex=0;
            UI<Button>("ShowMaterials").IsEnabled=true;
            UI<Button>("MaterialSave").ToolTip=scene.project;
            MaterialMessage(null);
            return materialRest;
        }

        private void SelectMaterial()
        {
            var m=SelectedMaterial;
            if (m==null) return;
            m.typing=null;ShowLayers(m);
            UI<TextBox>("VariantName").Clear();
            UI<Expander>("MaterialVariants").IsExpanded=m.working!=null;
            UI<TextBlock>("MaterialShader").Text=m.shader;
            UI<TextBox>("MaterialSource").Text=m.bundle+"\n"+m.member+"\nPathID "+m.pathID+"\n"+String.Join("\n",m.uses);
            fillingMaterials=true;
            try {materialFilter.Clear();} finally {fillingMaterials=false;}
            FilterFields();
        }

        private void FilterFields()
        {
            var m=SelectedMaterial;
            if (m==null) return;
            var old=SelectedField;
            var matches=m.fields.Where(f=>f.Label.IndexOf(materialFilter.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0).ToArray();
            fillingMaterials=true;
            try {
                fieldList.ItemsSource=matches;
                fieldList.SelectedItem=matches.Contains(old) ? old : matches.FirstOrDefault();
            } finally {fillingMaterials=false;}
            SelectMaterialField();
        }

        private static string NumberText(double value) {return value.ToString("G9",CultureInfo.InvariantCulture);}
        private static byte Channel(double value) {return (byte)Math.Round(Math.Min(1,Math.Max(0,value))*255);}
        private static string FormatValues(MaterialField f,double[] values)
        {
            if (f.kind=="color" && values.All(v=>Math.Abs(v-Channel(v)/255.0)<0.000001))
                return "#"+String.Concat(values.Select(v=>Channel(v).ToString("X2")));
            return String.Join(" ",values.Select(NumberText));
        }

        private static bool ParseValues(MaterialField f,string text,out double[] values)
        {
            text=text.Trim();
            values=null;
            if (f.kind=="color" && text.StartsWith("#") && (text.Length==7 || text.Length==9)) {
                string hex=text.Substring(1)+(text.Length==7 ? "FF" : "");
                var rgba=new double[4];
                for(int i=0;i<4;i++) {
                    byte b;
                    if (!Byte.TryParse(hex.Substring(i*2,2),NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out b)) return false;
                    rgba[i]=b/255.0;
                }
                values=rgba; return true;
            }
            string[] parts=text.Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length!=f.values.Length) return false;
            var result=new double[parts.Length];
            for(int i=0;i<parts.Length;i++) {
                double v;
                if (!Double.TryParse(parts[i].Replace(',','.'),NumberStyles.Float,CultureInfo.InvariantCulture,out v) ||
                    Double.IsNaN(v) || Double.IsInfinity(v) || Math.Abs(v)>Single.MaxValue ||
                    (f.kind=="integer" && (v!=Math.Truncate(v) || v<Int32.MinValue || v>Int32.MaxValue))) return false;
                result[i]=v;
            }
            if (f.low.HasValue && (result[0]<f.low.Value || result[0]>f.high.Value) && !result.SequenceEqual(f.values)) return false;
            values=result; return true;
        }

        private void SelectMaterialField()
        {
            var m=SelectedMaterial; var f=SelectedField;
            bool texture=f!=null && f.kind=="texture";
            invalidValue=false;
            fillingMaterials=true;
            try {
                UI<FrameworkElement>("MaterialMap").Visibility=texture ? Visibility.Visible : Visibility.Collapsed;
                UI<FrameworkElement>("MaterialNumber").Visibility=f!=null && !texture ? Visibility.Visible : Visibility.Collapsed;
                UI<Button>("MaterialSwatch").Visibility=f!=null && f.kind=="color" ? Visibility.Visible : Visibility.Collapsed;
                string original="";
                if (f!=null) {
                    MaterialEdit edit; m.draft.TryGetValue(f.key,out edit);
                    if (texture) {
                        original=f.textureName+" · "+f.width+" × "+f.height+" · #"+f.pathID;
                        string preview=null;
                        if (edit!=null) preview=edit.png; else materialScene.maps.TryGetValue(f.texture,out preview);
                        UI<Image>("MaterialImage").Source=preview==null ? null : Bitmap(preview,192);
                        UI<TextBlock>("MaterialTextureName").Text=edit==null ? "" : edit.name;
                        UI<Button>("MaterialImport").IsEnabled=f.replaceable;
                    } else {
                        double[] value=edit==null ? f.values : edit.values;
                        materialValue.Text=FormatValues(f,value);
                        if (f.kind=="color") Swatch(value);
                        original=FormatValues(f,f.values);
                        if (f.low.HasValue) original+="   ["+NumberText(f.low.Value)+" … "+NumberText(f.high.Value)+"]";
                    }
                }
                UI<TextBlock>("MaterialOriginal").Text=f==null ? T("Нет совпадений") : T("В игре")+" · "+original;
            } finally {fillingMaterials=false;}
            FieldHint();
            MaterialMessage(null);
        }

        private void FieldHint()
        {
            var m=SelectedMaterial; var f=SelectedField;
            var hint=UI<TextBlock>("MaterialHint");
            EditActions.Feedback(hint,invalidValue);
            hint.Text=f==null ? "" : invalidValue ? T("Проверьте формат и диапазон значения.") :
                f.key==m.baseColor ? T("Цвет в 3D · #RRGGBB, #RRGGBBAA или четыре числа RGBA.") :
                f.key==m.baseTexture ? T("Основная текстура видна на модели в 3D.") :
                T("Игровой шейдер использует этот параметр в экспортированном материале.");
        }

        private void EditNumber()
        {
            var m=SelectedMaterial; var f=SelectedField;
            if (m==null || f==null || f.kind=="texture") return;
            double[] values;
            invalidValue=!ParseValues(f,materialValue.Text,out values);
            if (!invalidValue) {
                EditProperty(m,f.key,values.SequenceEqual(f.values)?null:new MaterialEdit{values=values});
                if (f.kind=="color") Swatch(values);
                if (f.key==m.baseColor) RenderMaterial(m);
            }
            FieldHint();
            MaterialMessage(null);
        }

        private void Swatch(double[] c)
        {
            UI<Button>("MaterialSwatch").Background=new SolidColorBrush(Color.FromArgb(Channel(c[3]),Channel(c[0]),Channel(c[1]),Channel(c[2])));
        }

        private void PickColor()
        {
            var f=SelectedField;
            if (f==null || f.kind!="color") return;
            double[] c;
            if (!ParseValues(f,materialValue.Text,out c)) c=f.values;
            using (var dialog=new System.Windows.Forms.ColorDialog{FullOpen=true,Color=System.Drawing.Color.FromArgb(Channel(c[0]),Channel(c[1]),Channel(c[2]))}) {
                if (dialog.ShowDialog()!=System.Windows.Forms.DialogResult.OK) return;
                materialValue.Text=String.Format("#{0:X2}{1:X2}{2:X2}{3:X2}",dialog.Color.R,dialog.Color.G,dialog.Color.B,Channel(c[3]));
            }
        }

        private void ImportImage()
        {
            var m=SelectedMaterial; var f=SelectedField;
            if (f==null || !f.replaceable) return;
            var dialog=new Microsoft.Win32.OpenFileDialog{Title=T("Заменить текстуру PNG"),Filter="PNG (*.png)|*.png"};
            if (dialog.ShowDialog(window)!=true) return;
            try {
                byte[] bytes=File.ReadAllBytes(dialog.FileName);
                using (var input=new MemoryStream(bytes)) {
                    var image=new PngBitmapDecoder(input,BitmapCreateOptions.DelayCreation,BitmapCacheOption.None).Frames[0];
                    if (Math.Max(image.PixelWidth,image.PixelHeight)>8192) throw new InvalidDataException(T("Выберите PNG размером до 8192 пикселей по стороне."));
                }
                string png=Convert.ToBase64String(bytes);
                Bitmap(png,192);
                EditProperty(m,f.key,new MaterialEdit{name=Path.GetFileName(dialog.FileName),png=png});
                if (f.key==m.baseTexture) RenderMaterial(m);
                SelectMaterialField();
            } catch (Exception ex) {MaterialMessage(ex.GetBaseException().Message);}
        }

        private static BitmapImage Bitmap(string png,int width)
        {
            string key="thumbnail/"+width+"/"+PreviewCache.Hash(png);
            var cached=PreviewCache.Get<BitmapImage>(key);
            if(cached!=null)return cached;
            using(var stream=new MemoryStream(Convert.FromBase64String(png))) {
                var header=new PngBitmapDecoder(stream,BitmapCreateOptions.DelayCreation,BitmapCacheOption.None).Frames[0];
                int w=header.PixelWidth,h=header.PixelHeight;
                stream.Position=0;
                var image=new BitmapImage();
                image.BeginInit(); image.CacheOption=BitmapCacheOption.OnLoad;
                if (Math.Max(w,h)>width) {
                    if (w>=h) image.DecodePixelWidth=width; else image.DecodePixelHeight=width;
                }
                image.StreamSource=stream; image.EndInit();
                image.Freeze();
                PreviewCache.Put(key,image,1024L+stream.Length+4L*image.PixelWidth*image.PixelHeight);
                return image;
            }
        }

        private void RedrawMaterials()
        {
            if (materialScene!=null) foreach(var m in materialScene.materials) RenderMaterial(m);
        }

        private void RenderMaterial(ModelMaterial m)
        {
            var baseColor=m.fields.FirstOrDefault(f=>f.key==m.baseColor);
            double[] color=baseColor==null ? new[]{1.0,1.0,1.0,1.0} : baseColor.values;
            MaterialEdit tint, picture=null;
            if (compareMaterials.IsChecked!=true) {
                if (m.baseColor!=null && m.draft.TryGetValue(m.baseColor,out tint)) color=tint.values;
                if (m.baseTexture!=null) m.draft.TryGetValue(m.baseTexture,out picture);
            }
            Material painted=null;
            for(int i=0;i<surfaceMaterialKeys.Length;i++) {
                if (surfaceMaterialKeys[i]!=m.key) continue;
                if (painted==null) {
                    var source=(DiffuseMaterial)((GeometryModel3D)materialOriginal.Children[i]).Material;
                    painted=Paint(source,color,picture);
                }
                var part=(GeometryModel3D)materialRest.Children[i];
                part.Material=part.BackMaterial=painted;
                if (animated!=null) {
                    var moving=(GeometryModel3D)animated.Children[i];
                    moving.Material=moving.BackMaterial=painted;
                }
            }
        }

        private static Material Paint(DiffuseMaterial source,double[] color,MaterialEdit picture)
        {
            if (picture==null && color.All(c=>c==1)) return source;
            var existing=source.Brush as ImageBrush;
            var bitmap=picture!=null ? Bitmap(picture.png,512) : existing==null ? null : existing.ImageSource as BitmapSource;
            Brush brush;
            if (bitmap==null) {
                brush=new SolidColorBrush(Color.FromArgb(Channel(color[3]),Channel(color[0]),Channel(color[1]),Channel(color[2])));
            } else {
                if (color.Any(c=>c!=1)) {
                    var frame=new FormatConvertedBitmap(bitmap,PixelFormats.Bgra32,null,0);
                    int w=frame.PixelWidth,h=frame.PixelHeight;
                    var bytes=new byte[w*h*4];
                    frame.CopyPixels(bytes,w*4,0);
                    var lut=new byte[4,256];
                    for(int i=0;i<4;i++) for(int b=0;b<256;b++) lut[i,b]=Channel(b*color[i==3 ? 3 : 2-i]/255.0);
                    for(int i=0;i<bytes.Length;i++) bytes[i]=lut[i%4,bytes[i]];
                    bitmap=BitmapSource.Create(w,h,96,96,PixelFormats.Bgra32,null,bytes,w*4);
                }
                brush=new ImageBrush(bitmap){TileMode=TileMode.Tile,ViewportUnits=BrushMappingMode.Absolute,Viewport=new Rect(0,0,1,1),Stretch=Stretch.Fill};
            }
            var result=new DiffuseMaterial(brush); result.Freeze(); return result;
        }

        private void MaterialMessage(string message)
        {
            if (materialScene==null) return;
            bool dirty=DirtyMaterials;
            bool writable=!materialBusy && materialScene.materialError==null && !invalidValue;
            UI<Button>("MaterialRevert").IsEnabled=!materialBusy && (dirty || invalidValue);
            EditActions.Feedback(UI<TextBlock>("MaterialState"),materialScene.materialError!=null);
            UI<Button>("MaterialSave").IsEnabled=writable && dirty;
            UI<Button>("MaterialExport").IsEnabled=writable && !dirty && materialScene.savedMaterials>0;
            UI<Button>("ResetProperty").IsEnabled=!materialBusy && SelectedField!=null &&
                (invalidValue || SelectedMaterial.draft.ContainsKey(SelectedField.key));
            UI<TextBlock>("MaterialState").Text=materialScene.materialError ?? message ?? (dirty ? T("Есть изменения") :
                materialScene.savedMaterials==0 ? T("Игровые материалы") : T("Сохранено материалов")+" · "+materialScene.savedMaterials);
        }

        private async Task WriteMaterials(bool export)
        {
            if (materialScene==null || materialBusy) return;
            var changed=materialScene.materials.Where(m=>m.Changed).ToArray();
            var args=new {changes=changed.ToDictionary(m=>m.key,m=>m.draft),
                variants=changed.Where(m=>m.working!=null).ToDictionary(m=>m.key,m=>m.working),
                expected=(export?materialScene.materials:changed).ToDictionary(m=>m.key,m=>m.revision)};
            materialBusy=true; materialPane.IsEnabled=false; variants.IsEnabled=false;
            MaterialMessage(export ? T("Экспорт материалов…") : T("Сохранение материалов…"));
            string message;bool failed=false;
            try {
                var result=await Task.Run(()=>MaterialCommand(export,args));
                if (export) {
                    exportDirectory=result.path;
                    var folder=UI<Button>("MaterialFolder"); folder.ToolTip=exportDirectory; folder.Visibility=Visibility.Visible;
                    message=T("Экспортировано контейнеров")+" · "+result.bundles.Length;
                } else {
                    foreach(var m in changed) {
                        m.edits=new Dictionary<string,MaterialEdit>(m.draft);m.revision=result.revisions[m.key];
                        m.stack=m.working==null?null:m.working.Copy();m.typing=null;m.stackChanged=false;
                    }
                    materialScene.savedMaterials=result.total; message=T("Сохранено материалов")+" · "+result.total;
                }
            } catch(Exception ex) {failed=true;message=ex.GetBaseException().Message;}
            finally {materialBusy=false; materialPane.IsEnabled=true; variants.IsEnabled=true;}
            MaterialMessage(message);
            if(failed)EditActions.Feedback(UI<TextBlock>("MaterialState"),true);
        }

        private MaterialResult MaterialCommand(bool export,object request)
        {
            var json=new JavaScriptSerializer{MaxJsonLength=Int32.MaxValue};
            var path=Path.Combine(Path.GetDirectoryName(script),"material_editor.py");
            string cmd=(export ? "export-checked" : "save")+" --game "+StatusScreen.Argument(game);
            var info=EditorRuntime.Command(python,path,cmd,true);
            using(var process=Process.Start(info)) {
                var output=process.StandardOutput.ReadToEndAsync(); var error=process.StandardError.ReadToEndAsync();
                using(var input=process.StandardInput.BaseStream) {
                    byte[] utf8=Encoding.UTF8.GetBytes(json.Serialize(request));
                    input.Write(utf8,0,utf8.Length);
                }
                process.WaitForExit();
                string result=output.GetAwaiter().GetResult(), reason=error.GetAwaiter().GetResult();
                if (process.ExitCode!=0) throw new InvalidDataException(reason.Trim());
                return json.Deserialize<MaterialResult>(result);
            }
        }
    }
}
