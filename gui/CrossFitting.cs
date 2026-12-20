using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    internal sealed partial class CrossGame {
        public sealed class FittedPart {
            public int game,id;
            public string kind,role,folder,player,slot,path,title;
        }
        readonly Dictionary<string,FittedPart> fittingParts=new Dictionary<string,FittedPart>();
        static string FitKind(ModelLink m,int game){
            if(m.kind=="weapon" || m.kind=="accessory")return m.kind;
            if(m.slot=="normal" && (m.kind=="costume" || m.kind=="body" && m.id>0) && (game<=7 || game>=15 && game<=17 || game==21))return "costume";
            return null;
        }
        static bool FitTarget(ModelLink m){return m.kind=="body" || m.kind=="costume";}
        void UpdateFitting(Row row){
            var links=row==null || row.Links==null?new ModelLink[0]:row.Links;
            bool canPin=links.Any(l=>FitKind(l,title.SelectedIndex+1)!=null);
            bool active=fittingParts.Count!=0;
            E<FrameworkElement>("Fitting").Visibility=active || canPin?Visibility.Visible:Visibility.Collapsed;
            B("PinPart").Visibility=canPin?Visibility.Visible:Visibility.Collapsed;
            B("ClearParts").Visibility=B("TryParts").Visibility=active?Visibility.Visible:Visibility.Collapsed;
            B("TryParts").IsEnabled=links.Any(FitTarget);
            B("ImportParts").Visibility=B("TryParts").Visibility;
            B("ImportParts").IsEnabled=canImportFit && B("TryParts").IsEnabled;
            var label=E<TextBlock>("PartList");
            label.Text=active?String.Join("   ·   ",fittingParts.Values.Select(p=>p.title)):
                L("Выберите деталь, затем откройте модель персонажа в другой игре.",
                  "Pick a part, then select a character model in another game.");
            label.ToolTip=label.Text;
        }
        void PinPart(ModelLink link){
            int game=title.SelectedIndex+1;
            var kind=FitKind(link,game);
            if(kind==null)return;
            fittingParts[kind]=new FittedPart{game=game,kind=kind,role=link.kind,player=link.player,slot=link.slot,
                path=link.path,id=link.id,folder=SourcePath(game),
                title=title.SelectedItem+" · "+(String.IsNullOrEmpty(link.title)?Path.GetFileName(link.path):link.title)};
            UpdateFitting(list.SelectedItem as Row);
        }
        bool canImportFit;
        void SetupFitting(Func<ModelLink,Task> send){
            canImportFit=send!=null;
            B("ImportParts").Content=L("Комплект в мастер","Send outfit to wizard");
            B("ImportParts").Click+=async delegate{
                var row=list.SelectedItem as Row;
                if(row==null || row.Links==null || send==null)return;
                var choices=row.Links.Where(FitTarget).OrderByDescending(l=>Player!=null && l.player==Player.id).ToArray();
                if(choices.Length==1){await send(choices[0]);return;}
                var menu=new ContextMenu{PlacementTarget=B("ImportParts")};
                B("ImportParts").ContextMenu=menu;
                menu.Closed+=delegate{B("ImportParts").ContextMenu=null;};
                foreach(var choice in choices){
                    var target=choice;
                    var item=new MenuItem{Header=target.Label};
                    item.Click+=async delegate{await send(target);};
                    menu.Items.Add(item);
                }
                menu.IsOpen=true;
            };
            B("PinPart").Content=L("В примерочную","Add to fitting");
            B("TryParts").Content=L("Примерить в 3D","Try on in 3D");
            B("TryParts").ToolTip=L("Выберите модель героя. В окне 3D можно сравнить с оригиналом.",
                "Select a character model. Compare with the original in the 3D viewer.");
            ToolTipService.SetShowOnDisabled(B("TryParts"),true);
            B("ClearParts").Content=L("Снять всё","Clear all");
            B("ClearParts").Click+=delegate{fittingParts.Clear();UpdateFitting(list.SelectedItem as Row);};
            B("PinPart").Click+=delegate{
                var row=list.SelectedItem as Row;
                if(row==null || row.Links==null)return;
                int game=title.SelectedIndex+1;
                var choices=row.Links.Where(x=>FitKind(x,game)!=null)
                    .GroupBy(x=>new{x.id,x.slot,x.kind,x.path}).Select(g=>g.First()).ToList();
                if(choices.Count==1){PinPart(choices[0]);return;}
                var menu=new ContextMenu{PlacementTarget=B("PinPart")};
                foreach(var choice in choices){
                    var part=choice;
                    var item=new MenuItem{Header=part.Label};
                    item.Click+=delegate{PinPart(part);};
                    menu.Items.Add(item);
                }
                menu.IsOpen=true;
            };
            B("TryParts").Click+=delegate{
                var row=list.SelectedItem as Row;
                if(row==null || row.Links==null || fittingParts.Count==0)return;
                int game=title.SelectedIndex+1;
                string encoded=Convert.ToBase64String(Encoding.UTF8.GetBytes(
                    new JavaScriptSerializer().Serialize(fittingParts.Values.ToArray()))).Replace('+','-').Replace('/','_');
                var models=new List<GameAsset>();
                foreach(var link in row.Links.Where(FitTarget).OrderByDescending(l=>Player!=null && l.player==Player.id)){
                    string asset=link.Asset(game);
                    models.Add(new GameAsset{asset=asset+"?fit="+encoded,pathID=row.Index,bundle=row.Archive,
                        PreviewCaption=L("Примерка · ","Fitted · ")+link.Label});
                    models.Add(new GameAsset{asset=asset,pathID=row.Index,bundle=row.Archive,
                        PreviewCaption=L("Оригинал · ","Original · ")+link.Label});
                }
                if(models.Count==0)return;
                var record=new CatalogRecord{kind="resource",name=row.Name,en=row.Name,prefab=models[0],prefabVariants=models.Skip(1).ToArray()};
                ModelPreview.ShowSource(w,pythonExe,Path.Combine(Path.GetDirectoryName(gmrScript),"rebirth_preview.py"),SourcePath(game),record,cli);
            };
        }
    }
}
