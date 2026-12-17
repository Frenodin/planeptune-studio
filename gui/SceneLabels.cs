using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using Row = Svs.ModManager.DetailScene.Row;

namespace Svs.ModManager
{
    internal sealed partial class ScenePlacement
    {
        private string Caption(Row row) {
            var o=row.Entry;var loc=row.Locator;
            string id=" #"+row.Id;
            if(o!=null && o.sourceKind!=null) {
                var record=SourceRecord(o);
                if(Member(row))return T("Слот")+" "+(o.slot+1)+" · "+(record==null?o.name:record.Name)+id;
                return KindLabel(o.kind)+" · "+(record==null?o.name:record.Name)+id;
            }
            switch(row.Layer) {
                case "enemy":return D("Группа врагов","Enemy group")+id;
                case "battle":return D("Встреча","Encounter")+id;
                case "in":return D("Переход","Exit")+id+PassageSuffix(row);
                case "warp":return D("Телепорт","Warp")+id+PassageSuffix(row);
                case "order":return D("Задание","Quest point")+id;
                case "skit_event":return D("Событие","Event")+id+(loc.quests.Length>0?D(" · квест #"," · quest #")+loc.quests[0]:"");
                case "treasure":
                    var loot=Contents(row);
                    if(loot.items.Length>0) {
                        var item=loot.items[0];var record=objectContext.FindRecord("item",item.id);
                        return D("Сундук","Chest")+id+" · "+(record==null?"#"+item.id:record.Name)+" × "+item.count;
                    }
                    return D("Сундук","Chest")+id;
                case "npc":return "NPC"+id;
                case "script":return D("Скрипт · ","Script · ")+row.Title+id;
                case "node":return D("Узел · ","Node · ")+row.Title+id;
                case "trigger":return D("Триггер · ","Trigger · ")+LayerName(row.Owner.Layer)+id;
                case "collision":return D("Коллизия","Collision")+id;
                case "destroy_object":return D("Разрушаемый объект","Breakable")+id;
                case "unknown":return D("Неизвестная точка","Unknown point")+id;
                case "environment":return row.Title+id;
                default:return LayerName(row.Layer)+id;
            }
        }
        private void RefreshLabels() {
            if(labels==null || detail==null)return;
            labels.Clear();
            AutomationProperties.SetHelpText(surface,"");
            if(studying || Element<CheckBox>("DetailTags").IsChecked!=true)return;
            var rows=new HashSet<Row>(detailEntries.Values.Where(r=>DetailVisible(r.Entry) && VisibleVariant(r.Entry)));
            foreach(var r in targets.Values)
                if(r.Zone!=null || r.Layer=="script" || r.Layer=="node")rows.Add(r);
            if(detailPick!=null)rows.Add(detailPick);
            foreach(var r in rows) {
                if(r!=detailPick && r.Zone!=null && r.Owner==detailPick)continue;
                double height=r.Entry==null?.36:1;
                ModelVisual3D view;
                if(r.Entry!=null && actorViews.TryGetValue(r.Entry.key,out view)) {
                    var b=view.Transform.TransformBounds(view.Content.Bounds);
                    height=b.Y+b.SizeY-r.Center.Y;
                } else if(r.Layer=="enemy" || r.Layer=="battle")height=.22;
                else if(r.Layer=="npc" || r.Layer=="in")height=1.88;
                else if(r.Layer=="skit_event")height=1.55;
                labels.Add(r,Caption(r),Math.Max(.12,height),r==detailPick);
            }
            labels.View(Element<PerspectiveCamera>("SceneCamera"));
            AutomationProperties.SetHelpText(surface,String.Join("\n",labels.Captions));
        }
    }

    // One screen-space drawing surface, with one hit rectangle per visible caption.
    internal sealed class SceneLabels : FrameworkElement
    {
        private sealed class Label {
            public Row Row;
            public string Text;
            public Point3D World;
            public Point Screen;
            public double Weight;
            public bool Selected;
            public FormattedText Layout;
        }
        private readonly List<Label> items=new List<Label>();
        private readonly Dictionary<Rect,Row> hit=new Dictionary<Rect,Row>();
        private PerspectiveCamera camera;
        private static readonly Typeface font=new Typeface(new FontFamily("Segoe UI"),FontStyles.Normal,FontWeights.SemiBold,FontStretches.Normal);
        private readonly Brush back=new SolidColorBrush(Color.FromArgb(224,23,26,52));
        private readonly Pen outline=new Pen(new SolidColorBrush(Color.FromArgb(132,245,245,255)),1);
        private readonly Pen gold=new Pen(Brushes.Gold,1.5);
        public IEnumerable<string> Captions {get{return items.Select(i=>i.Text);}}
        public void Clear(){items.Clear();hit.Clear();InvalidateVisual();}
        public void Add(Row row,string text,double height,bool selected) {
            items.Add(new Label {Row=row,Text=text,Selected=selected,World=row.Center+new Vector3D(0,height,0)});
        }
        public void View(PerspectiveCamera value){camera=value;InvalidateVisual();}
        public Row Hit(Point pt) {
            foreach(var pair in hit)if(pair.Key.Contains(pt))return pair.Value;
            return null;
        }
        protected override void OnRender(DrawingContext dc) {
            hit.Clear();
            if(camera==null || items.Count==0 || ActualWidth<120 || ActualHeight<60)return;
            var f=camera.LookDirection;double reach=f.Length;f.Normalize();
            var right=Vector3D.CrossProduct(f,new Vector3D(0,1,0));right.Normalize();
            var up=Vector3D.CrossProduct(right,f);
            double scale=ActualWidth*.5/Math.Tan(camera.FieldOfView*Math.PI/360);
            var candidates=new List<Label>();
            foreach(var item in items) {
                var v=item.World-camera.Position;
                double z=Vector3D.DotProduct(v,f);
                if(z<.13 || (!item.Selected && z>Math.Max(18,reach*1.6)))continue;
                var p=new Point(ActualWidth*.5+Vector3D.DotProduct(v,right)*scale/z,ActualHeight*.5-Vector3D.DotProduct(v,up)*scale/z);
                if(p.X<5 || p.Y<5 || p.X>ActualWidth-5 || p.Y>ActualHeight-5)continue;
                item.Screen=p;
                item.Weight=item.Selected?-1:z*(item.Row.Layer=="destroy_object" || item.Row.Layer=="node"?2:1);
                candidates.Add(item);
            }
            int cap=Math.Min(15,Math.Max(3,(int)(ActualWidth*ActualHeight/52000)));
            var occupied=new List<Rect>();
            foreach(var item in candidates.OrderBy(t=>t.Weight)) {
                if(hit.Count>=cap)break;
                if(item.Layout==null) {
                    var text=new FormattedText(item.Text,CultureInfo.CurrentUICulture,FlowDirection.LeftToRight,font,12,Brushes.White,VisualTreeHelper.GetDpi(this).PixelsPerDip);
                    text.MaxTextWidth=Math.Min(240,ActualWidth-32);text.MaxLineCount=1;text.Trimming=TextTrimming.CharacterEllipsis;
                    item.Layout=text;
                }
                var pt=item.Screen;double width=item.Layout.Width+22;
                double x=Math.Max(4,Math.Min(ActualWidth-width-4,pt.X-width*.5));
                var rect=new Rect(Math.Round(x),Math.Round(pt.Y<44?pt.Y+12:pt.Y-38),width,24);
                if(rect.Bottom>ActualHeight || occupied.Any(other=>other.IntersectsWith(rect)))continue;
                hit.Add(rect,item.Row);
                occupied.Add(Rect.Inflate(rect,6,6));
                uint rgb=SceneSymbol.Accent(item.Row.Layer);
                var color=new SolidColorBrush(Color.FromRgb((byte)(rgb>>16),(byte)(rgb>>8),(byte)rgb));
                dc.DrawLine(outline,pt,new Point(pt.X,pt.Y<44?rect.Top:rect.Bottom));
                dc.DrawEllipse(color,outline,pt,2.4,2.4);
                dc.DrawRoundedRectangle(back,item.Selected?gold:outline,rect,5,5);
                dc.DrawRoundedRectangle(color,null,new Rect(rect.X+5,rect.Y+5,4,14),2,2);
                dc.DrawText(item.Layout,new Point(rect.X+14,rect.Y+4));
            }
        }
    }
}
