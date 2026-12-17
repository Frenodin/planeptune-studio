using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Area=Planeptune.Maps.Region;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private Border AreaPanel {get{return Element<Border>("DetailAreaPanel");}}
        private ComboBox AreaChoice {get{return Element<ComboBox>("DetailAreaChoice");}}
        private ComboBox AreaBrush {get{return Element<ComboBox>("DetailAreaBrush");}}
        private UniformGrid AreaPlan {get{return Element<UniformGrid>("DetailAreaPlan");}}
        private CheckBox AreaRoof {get{return Element<CheckBox>("DetailAreaRoof");}}
        private string areaId;
        private string[] areaKeys=new string[0],areaLayout=new string[0];
        private bool pickingGate,loadingArea;
        private void InitAreas(){
            Btn("AreasButton").Content=D("Локации","Areas");Txt("AreaTitle").Text=D("Свои локации","Custom areas");
            AutomationProperties.SetName(Btn("AreaClose"),D("Закрыть","Close"));
            Btn("AreasButton").Click+=delegate{
                if(AreaPanel.IsVisible){CloseAreas();return;}
                if(draftMap==null || draftError!=null)return;
                CloseEnvironment();AreaPanel.Visibility=Visibility.Visible;RefreshAreas();
            };
            Btn("AreaClose").Click+=delegate {CloseAreas();};
            AreaRoof.Content=D("Интерьер с потолком","Indoor area with ceiling");
            Txt("AreaDimensions").Text=D("Столбцы, строки · клетка и высота, м","Columns, rows · cell size and height, m");
            Txt("AreaGateTitle").Text=D("Вход на карте · X, Y, Z","Map entrance · X, Y, Z");
            Txt("AreaCenterTitle").Text=D("Центр новой зоны · X, Y, Z","New area center · X, Y, Z");
            AutomationProperties.SetName(AreaChoice,Txt("AreaTitle").Text);
            AutomationProperties.SetName(AreaBrush,D("Кисть","Brush"));
            AutomationProperties.SetName(Input("AreaName"),D("Название","Name"));
            var tags=new[]{D("Столбцы","Columns"),D("Строки","Rows"),D("Клетка","Cell size"),D("Высота","Height")};
            int idx=0;
            foreach(string k in new[]{"Cols","Rows","Cell","Height"})AutomationProperties.SetName(Input("Area"+k),tags[idx++]);
            foreach(char k in "XYZ"){
                AutomationProperties.SetName(Input("Gate"+k),D("Вход ","Entrance ")+k);
                AutomationProperties.SetName(Input("Area"+k),D("Центр ","Center ")+k);
            }
            Btn("AreaResize").Content=D("Размер","Resize");
            Btn("AreaPick").Content=D("На карте","Pick");
            Btn("AreaPreview").Content=D("В 3D","Preview");
            Btn("AreaSave").Content=D("Сохранить","Save");
            Btn("AreaRemove").Content=D("Удалить","Delete");
            Btn("AreaGate").Content=D("К входу","Entrance");
            AreaBrush.ItemsSource=new[]{D("Стена","Wall"),D("Пол","Floor"),D("S · Появление","S · Spawn"),D("E · Выход","E · Exit")};
            AreaBrush.SelectedIndex=0;
            AreaChoice.SelectionChanged+=delegate {if(!loadingArea && AreaChoice.SelectedIndex>=0)FillArea();};
            Btn("AreaResize").Click+=delegate {ResizeArea();};
            Btn("AreaPick").Click+=delegate {
                pickingGate=!pickingGate;
                Txt("AreaStatus").Text=pickingGate?D("Щёлкните по полу исходной карты. Esc — отменить.","Click the source map floor. Esc to cancel."):"";
            };
            foreach(string key in new[]{"Preview","Save","Remove","Gate"}){
                string op=key;
                Btn("Area"+key).Click+=delegate {EditArea(op);};
            }
        }
        private bool CancelAreaPanel(){
            if(pickingGate){pickingGate=false;Txt("AreaStatus").Text="";return true;}
            if(!AreaPanel.IsVisible)return false;
            CloseAreas();return true;
        }
        private void CloseAreas(){
            pickingGate=false;
            if(AreaPanel.Visibility!=Visibility.Visible)return;
            AreaPanel.Visibility=Visibility.Collapsed;
            if(draftMap!=null && detail!=null)RenderAreas(null);
        }
        private bool PlaceGate(Point pt){
            if(!pickingGate)return false;
            var hit=SupportAt(pt);
            if(!hit.HasValue)return true;
            var p=hit.Value;pickingGate=false;
            SetAreaPosition("Gate",new[]{p.X+location.center["x"],p.Y+location.center["y"],location.center["z"]-p.Z});
            Txt("AreaStatus").Text=D("Вход установлен. Сохраните локацию.","Entrance positioned. Save the area.");
            return true;
        }
        private void ValidateAreas(MapDraft draft){
            if(draft.regions==null || draft.regions.Count>32)throw new InvalidDataException(D("До 32 зон на карте.","Up to 32 areas per map."));
            var prior=new List<Area>();
            foreach(var pair in draft.regions){
                var r=pair.Value;
                if(r==null || r.id!=pair.Key || !r.Valid())throw new InvalidDataException(D("Проверьте размеры, вход и путь от S до E.","Check dimensions, entrance and path from S to E."));
                if(prior.Any(a=>!a.Compatible(r)))throw new InvalidDataException(D("Зоны или входы перекрываются.","Areas or entrances overlap."));
                prior.Add(r);
            }
        }
        private void RefreshAreas(){
            if(draftMap==null)return;
            RenderAreas(null);
            if(AreaPanel.Visibility!=Visibility.Visible)return;
            loadingArea=true;
            areaKeys=draftMap.regions.Keys.ToArray();
            AreaChoice.ItemsSource=new[]{D("+ Новая локация","+ New area")}.Concat(areaKeys.Select(k=>draftMap.regions[k].name)).ToArray();
            AreaChoice.SelectedIndex=areaId!=null && areaKeys.Contains(areaId)?Array.IndexOf(areaKeys,areaId)+1:(areaKeys.Length>0?1:0);
            loadingArea=false;FillArea();
        }
        private void SetAreaPosition(string prefix,double[] p){
            for(int i=0;i<3;i++)Input(prefix+"XYZ"[i]).Text=ValueText(p[i]);
        }
        private double[] GetAreaPosition(string prefix){
            return "XYZ".Select(axis=>ReadCoordinate(prefix+axis,-200000,200000)).ToArray();
        }
        private void FillArea(){
            pickingGate=false;
            int idx=AreaChoice.SelectedIndex-1;
            var r=idx<0?null:draftMap.regions[areaKeys[idx]];
            areaId=r==null?Guid.NewGuid().ToString("N"):r.id;
            Input("AreaName").Text=r==null?D("Зона ","Area ")+(areaKeys.Length+1):r.name;
            AreaRoof.IsChecked=r==null || r.interior;
            areaLayout=r==null?new[]{".........","...#.....",".S.#...E.","...#.....","........."}:(string[])r.layout.Clone();
            Input("AreaCols").Text=areaLayout[0].Length.ToString();Input("AreaRows").Text=areaLayout.Length.ToString();
            Input("AreaCell").Text=ValueText(r==null?3:r.cell);Input("AreaHeight").Text=ValueText(r==null?5:r.height);
            var p=detailPick==null?focus:detailPick.Center;
            var gate=new[]{p.X+location.center["x"],p.Y+location.center["y"],location.center["z"]-p.Z};
            if(r==null){
                foreach(var existing in draftMap.regions.Values)if((new Point3D(existing.gate[0],existing.gate[1],existing.gate[2])-new Point3D(gate[0],gate[1],gate[2])).Length<2)gate[0]+=4;
            }
            SetAreaPosition("Gate",r==null?gate:r.gate);
            SetAreaPosition("Area",r==null?new[]{gate[0],gate[1]+60+areaKeys.Length*20,gate[2]}:r.center);
            Btn("AreaRemove").IsEnabled=r!=null;
            Txt("AreaStatus").Text=D("Нарисуйте план. Проверьте вход на полу карты и свободное место для зоны. В 3D потолок скрыт.",
                "Draw the plan. Check the entrance on the floor and allow space for the area. Preview hides the ceiling.");
            DrawPlan();RenderAreas(null);
        }
        private void ResizeArea(){
            int w,h;
            if(!Int32.TryParse(Input("AreaCols").Text,out w) || !Int32.TryParse(Input("AreaRows").Text,out h) || w<3 || h<3 || w>32 || h>32){
                Txt("AreaStatus").Text=D("От 3 до 32 клеток по каждой стороне.","Use 3 to 32 cells per side.");return;
            }
            areaLayout=Enumerable.Range(0,h).Select(i=>(i<areaLayout.Length?areaLayout[i]:"").PadRight(w,'.').Substring(0,w)).ToArray();
            DrawPlan();
        }
        private void DrawPlan(){
            var grid=AreaPlan;
            grid.Children.Clear();grid.Rows=areaLayout.Length;grid.Columns=areaLayout[0].Length;
            for(int j=0;j<grid.Rows;j++)for(int i=0;i<grid.Columns;i++){
                int x=i,y=j;char type=areaLayout[j][i];
                var b=new Button{Content=type=='.'?"":type.ToString(),Style=null,Padding=new Thickness(0),
                    FontSize=11,BorderThickness=new Thickness(.5),Foreground=Brushes.Black,
                    Background=type=='#'?Brushes.SlateGray:type=='S'?Brushes.MediumSpringGreen:type=='E'?Brushes.Orange:Brushes.AliceBlue};
                AutomationProperties.SetAutomationId(b,"Cell"+i+"_"+j);
                AutomationProperties.SetName(b,(i+1)+" × "+(j+1)+" · "+type);
                b.Click+=delegate{
                    char key="#.SE"[AreaBrush.SelectedIndex];
                    if(key=='S' || key=='E')areaLayout=areaLayout.Select(line=>line.Replace(key,'.')).ToArray();
                    var lineChars=areaLayout[y].ToCharArray();lineChars[x]=key;areaLayout[y]=new string(lineChars);
                    DrawPlan();
                };
                grid.Children.Add(b);
            }
        }
        private void EditArea(string op){
            if(draftError!=null || draftMap==null)return;
            try{
                pickingGate=false;
                if(op=="Gate"){CenterArea(GetAreaPosition("Gate"),9);return;}
                var next=NextDraft();
                if(op=="Remove"){next.regions.Remove(areaId);CommitDraft(next,true,false);return;}
                var r=new Area{id=areaId,name=Input("AreaName").Text.Trim(),layout=(string[])areaLayout.Clone(),
                    gate=GetAreaPosition("Gate"),center=GetAreaPosition("Area"),cell=ReadCoordinate("AreaCell",2,8),
                    height=ReadCoordinate("AreaHeight",3,15),interior=AreaRoof.IsChecked==true};
                if(r.layout.Length.ToString()!=Input("AreaRows").Text || r.layout[0].Length.ToString()!=Input("AreaCols").Text)
                    throw new FormatException(D("Примените размер сетки.","Apply the new grid size."));
                next.regions[areaId]=r;ValidateAreas(next);
                if(op=="Save")CommitDraft(next,true,false);
                else RenderAreas(r);
                CenterArea(r.center,Math.Max(r.layout[0].Length,r.layout.Length)*r.cell*1.35);
                Txt("AreaStatus").Text=(op=="Save"?D("Сохранено","Saved"):D("Предпросмотр","Preview"))+" · "+r.name;
            }catch(Exception e){Txt("AreaStatus").Text=e.GetBaseException().Message;}
        }
        private void CenterArea(double[] p,double distance){
            focus=new Point3D(p[0]-location.center["x"],p[1]-location.center["y"],location.center["z"]-p[2]);
            pitch=64;yaw=0;
            double width=Math.Max(1,viewport.ActualWidth),left=Math.Min(width*.55,AreaPanel.ActualWidth+12);
            double visible=width-left;
            distance*=width/visible;
            focus.X-=distance*Math.Tan(Element<PerspectiveCamera>("SceneCamera").FieldOfView*Math.PI/360)*left/width;
            zoom=distance/CameraDistance();Camera();
        }
        private void RenderAreas(Area preview){
            var model=new Model3DGroup();
            var items=draftMap.regions.Values.AsEnumerable();
            if(preview!=null)items=items.Where(a=>a.id!=preview.id).Concat(new[]{preview});
            foreach(var area in items)foreach(var p in area.Blocks(false)){
                var mesh=new MeshGeometry3D();
                double x=p.x-location.center["x"],y=p.y-location.center["y"],z=location.center["z"]-p.z;
                for(int i=0;i<8;i++)mesh.Positions.Add(new Point3D(x+((i&1)-.5)*p.w,y+(((i>>1)&1)-.5)*p.h,z+(((i>>2)&1)-.5)*p.d));
                foreach(int i in new[]{0,2,1,1,2,3,4,5,6,6,5,7,0,1,4,4,1,5,2,6,3,3,6,7,0,4,2,2,4,6,1,3,5,5,3,7})mesh.TriangleIndices.Add(i);
                var color=new SolidColorBrush(Color.FromRgb((byte)(p.color>>16),(byte)(p.color>>8),(byte)p.color));
                Material mat=p.solid?(Material)new DiffuseMaterial(color):new EmissiveMaterial(color);
                model.Children.Add(new GeometryModel3D(mesh,mat){BackMaterial=mat});
            }
            model.Freeze();Visual("Areas").Content=model;QueueDetail();
        }
    }
}
