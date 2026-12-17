using System;
using System.Collections.Generic;
using System.Linq;
using System.IO;
using System.Windows;
using System.Windows.Controls;

namespace Svs.ModManager {
    public sealed class WorldCommand {
        public string action,target,text;
        public int scene;
    }
    public sealed class WorldEvent {
        public string when="use",requires;
        public bool once,disabled;
        public List<WorldCommand> commands=new List<WorldCommand>();
        public void Validate(string self,HashSet<string> ids){
            if(!new[]{"use","enter","exit"}.Contains(when) || commands==null || commands.Count>32)
                throw new InvalidDataException("World event");
            if(!String.IsNullOrEmpty(requires) && (!ids.Contains(requires) || requires==self))
                throw new InvalidDataException(EditorText.English?"Check the prerequisite.":"Проверьте условие события.");
            foreach(var command in commands){
                if(command==null)throw new InvalidDataException("World command");
                switch(command.action){
                    case "on":case "off":
                        if(!ids.Contains(command.target))throw new InvalidDataException(EditorText.English?"An event refers to a missing object.":"Сценарий ссылается на отсутствующий объект.");
                        break;
                    case "message":
                        if(String.IsNullOrWhiteSpace(command.text) || command.text.Length>500)throw new InvalidDataException("Message 1–500");
                        break;
                    case "scene":
                        if(command.scene<=0)throw new InvalidDataException("Scene ID");
                        break;
                    default:throw new InvalidDataException("World command");
                }
            }
        }
    }
    public sealed class WorldSimulation {
        public readonly StoryVariables story=new StoryVariables();
        private readonly WorldObjects data;
        public readonly HashSet<string> active=new HashSet<string>(),completed=new HashSet<string>();
        private HashSet<string> inside=new HashSet<string>();
        public readonly Dictionary<int,int> items=new Dictionary<int,int>();
        public long money,coins;
        internal void Award(int id,int amount){
            if(id<=0)return;
            int count;items.TryGetValue(id,out count);
            items[id]=checked(count+amount);
            log.Add("+"+amount+" × #"+id);
        }
        internal int played;
        public readonly List<int> scenes=new List<int>();
        public readonly List<string> log=new List<string>();
        public readonly HashSet<string> unsupported=new HashSet<string>();
        public void Unsupported(string message){
            if(unsupported.Add(message))log.Add((EditorText.English?"Unsupported · ":"Не поддерживается · ")+message);
        }
        public WorldSimulation(WorldObjects doc){
            data=doc;data.Validate(data.world,data.cell);
            foreach(var v in doc.entries)if(v.logic==null || !v.logic.disabled)active.Add(v.id);
        }
        public bool Run(string key,string when){
            var v=data.entries.Single(o=>o.id==key);
            var e=v.logic??new WorldEvent();
            if(e.when!=when || !active.Contains(key) || ((e.once || v.kind=="treasure") && completed.Contains(key)) ||
                (!String.IsNullOrEmpty(e.requires) && !completed.Contains(e.requires)))return false;
            if(v.kind=="treasure" && v.record==0 && v.money==0 && v.coins==0)return false;
            completed.Add(key);
            log.Add(v.ToString());
            if(v.kind=="treasure"){
                Award(v.record,v.count);
                if(v.bonus!=null)foreach(var b in v.bonus)Award(b.record,b.count);
                money+=v.money;coins+=v.coins;
                if(v.money!=0 || v.coins!=0)log.Add("+"+v.money+" C / +"+v.coins+" DC");
            }
            foreach(var c in e.commands){
                switch(c.action){
                    case "on":active.Add(c.target);log.Add("+ "+c.target.Substring(0,6));break;
                    case "off":active.Remove(c.target);log.Add("− "+c.target.Substring(0,6));break;
                    case "scene":scenes.Add(c.scene);log.Add((EditorText.English?"Scene":"Сцена")+" #"+c.scene);break;
                    case "message":log.Add(c.text);break;
                }
            }
            return true;
        }
        public bool Blocked(double x,double y,double z,double height,double radius){
            foreach(var o in data.entries){
                if(!o.blocksPath || !active.Contains(o.id) || y>=o.y+o.scale || y+height<=o.y)continue;
                if((o.kind=="treasure" || o.kind=="destroy_object") && completed.Contains(o.id))continue;
                double dx=x-o.x,dz=z-o.z,r=radius+o.scale*.5;
                if(dx*dx+dz*dz<r*r)return true;
            }
            return false;
        }
        public void Move(double x,double y,double z){
            var now=new HashSet<string>();
            foreach(var v in data.entries){
                if(v.kind!="trigger")continue;
                double dx=x-v.x,dz=z-v.z;
                if(dx*dx+dz*dz<=v.scale*v.scale && y>=v.y-.001 && y<=v.y+2*v.scale)now.Add(v.id);
                if(inside.Contains(v.id)!=now.Contains(v.id))Run(v.id,now.Contains(v.id)?"enter":"exit");
            }
            inside=now;
        }
    }
    internal sealed partial class ModelPreview {
        private WorldSimulation simulation;
        private void PlayPending(){
            if(simulation==null)return;
            var state=simulation;
            while(state.played<state.scenes.Count && window.IsVisible && state==simulation){
                if(bridge==null || bridge.playback==null){
                    state.Unsupported(WL("Сцена #","Scene #")+state.scenes[state.played++]);continue;
                }
                try{bridge.playback(window,state.scenes[state.played++],state);}
                catch(Exception e){state.log.Add(e.GetBaseException().Message);}
            }
        }
        private void EventDialog(WorldObjects doc,WorldObject actor,CatalogRecord[] stock,Action<WorldObject> save){
            var form=new StackPanel{Margin=new Thickness(14)};
            var dialog=new Window{Owner=window,Title=WL("Сценарий объекта","Object event")+" · "+actor.id.Substring(0,6),
                Width=510,Height=635,MaxHeight=SystemParameters.WorkArea.Height,WindowStartupLocation=WindowStartupLocation.CenterOwner,
                Content=new ScrollViewer{Content=form,VerticalScrollBarVisibility=ScrollBarVisibility.Auto}};
            var e=actor.logic??new WorldEvent{when=actor.kind=="trigger"?"enter":"use"};
            Action<string> label=text=>form.Children.Add(new TextBlock{Text=text,Margin=new Thickness(0,7,0,3),TextWrapping=TextWrapping.Wrap});
            Func<Panel,string,Button> button=(host,title)=>{
                var b=new Button{Content=title,Padding=new Thickness(9,4,9,4),Margin=new Thickness(0,5,4,0)};
                host.Children.Add(b);return b;
            };
            var events=actor.kind=="trigger"?new[]{"enter","exit","use"}:new[]{"use"};
            var when=new ComboBox{ItemsSource=actor.kind=="trigger"?new[]{WL("Вход в зону","Enter area"),WL("Выход из зоны","Leave area"),WL("Взаимодействие","Interact")}:new[]{WL("Взаимодействие","Interact")},SelectedIndex=Math.Max(0,Array.IndexOf(events,e.when))};
            label(WL("Запуск","Activation"));form.Children.Add(when);
            var once=new CheckBox{Content=WL("Только один раз","Once"),IsChecked=e.once || actor.kind=="treasure",IsEnabled=actor.kind!="treasure",Margin=new Thickness(0,5,0,5)};
            var disabled=new CheckBox{Content=WL("Изначально недоступен","Initially disabled"),IsChecked=e.disabled};
            form.Children.Add(once);form.Children.Add(disabled);
            label(WL("После срабатывания объекта","Required prior activation"));
            var prerequisite=new ComboBox();prerequisite.Items.Add(WL("Без условия","None"));
            foreach(var o in doc.entries.Where(o=>o.id!=actor.id))prerequisite.Items.Add(o);
            prerequisite.SelectedItem=doc.entries.FirstOrDefault(o=>o.id==e.requires);
            if(prerequisite.SelectedIndex<0)prerequisite.SelectedIndex=0;
            form.Children.Add(prerequisite);
            var actions=new[]{"on","off","scene","message"};
            var labels=new[]{WL("Включить объект","Enable object"),WL("Отключить объект","Disable object"),WL("Вызвать сцену SvS","Call SvS scene"),WL("Показать текст","Show text")};
            var cmds=e.commands.ToList();
            var list=new ListBox{Height=116};
            Action refresh=()=>{
                list.ItemsSource=cmds.Select(c=>labels[Array.IndexOf(actions,c.action)]+" · "+
                    (c.action=="message"?c.text:c.action=="scene"?"#"+c.scene:doc.entries.Single(o=>o.id==c.target).ToString())).ToArray();
            };
            label(WL("Порядок команд","Command order"));form.Children.Add(list);refresh();
            var addType=new ComboBox{ItemsSource=labels,SelectedIndex=0,Margin=new Thickness(0,6,0,6)};form.Children.Add(addType);
            var objects=new ComboBox{ItemsSource=doc.entries,SelectedIndex=0};form.Children.Add(objects);
            var scenes=new ComboBox{ItemsSource=stock.Where(r=>r.quest!=null && r.quest.HasScene).Select(r=>r.quest.sceneId).Distinct().OrderBy(id=>id).ToArray(),IsEditable=true};
            form.Children.Add(scenes);
            var message=new TextBox{MaxLength=500,TextWrapping=TextWrapping.Wrap,MinHeight=44};form.Children.Add(message);
            Action switchType=()=>{
                objects.Visibility=addType.SelectedIndex<2?Visibility.Visible:Visibility.Collapsed;
                scenes.Visibility=addType.SelectedIndex==2?Visibility.Visible:Visibility.Collapsed;
                message.Visibility=addType.SelectedIndex==3?Visibility.Visible:Visibility.Collapsed;
            };
            addType.SelectionChanged+=delegate{switchType();};switchType();
            var tools=new WrapPanel();form.Children.Add(tools);
            var add=button(tools,WL("Добавить","Add"));
            var up=button(tools,"↑");var down=button(tools,"↓");
            var remove=button(tools,WL("Удалить","Delete"));
            var error=new TextBlock{TextWrapping=TextWrapping.Wrap,Margin=new Thickness(0,5,0,5)};
            add.Click+=delegate{
                var c=new WorldCommand{action=actions[addType.SelectedIndex]};
                if(c.action=="message")c.text=message.Text;
                else if(c.action=="scene"){
                    if(!Int32.TryParse(scenes.Text.TrimStart('#'),out c.scene) || !scenes.Items.Contains(c.scene)){
                        error.Text=WL("Выберите ID доступной сцены.","Select an available scene ID.");return;
                    }
                }else c.target=((WorldObject)objects.SelectedItem).id;
                try{
                    new WorldEvent{commands=new List<WorldCommand>{c}}.Validate(actor.id,new HashSet<string>(doc.entries.Select(o=>o.id)));
                    if(cmds.Count>=32)throw new InvalidDataException("32");
                    cmds.Add(c);refresh();list.SelectedIndex=cmds.Count-1;error.Text="";
                }catch(Exception ex){error.Text=ex.Message;}
            };
            Action<int> shift=step=>{
                int n=list.SelectedIndex,d=n+step;
                if(n<0 || d<0 || d>=cmds.Count)return;
                var c=cmds[n];cmds.RemoveAt(n);if(step!=0)cmds.Insert(d,c);refresh();list.SelectedIndex=Math.Min(cmds.Count-1,d);
            };
            up.Click+=delegate{shift(-1);};down.Click+=delegate{shift(1);};remove.Click+=delegate{shift(0);};
            var done=button(form,WL("Сохранить сценарий","Save event"));
            form.Children.Add(error);
            done.Click+=delegate{
                var changed=actor.Copy();
                changed.logic=new WorldEvent{when=events[when.SelectedIndex],once=once.IsChecked==true,disabled=disabled.IsChecked==true,
                    commands=cmds,requires=prerequisite.SelectedIndex>0?((WorldObject)prerequisite.SelectedItem).id:null};
                save(changed);
                if(doc.entries.Contains(changed))dialog.Close();else error.Text=WL("Проверьте ссылки и доступ к файлу.","Check references and file access.");
            };
            dialog.ShowDialog();
        }
    }
}
