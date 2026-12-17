using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;

namespace Svs.ModManager {
    internal static class RowActions {
        internal static bool Select(Selector list,DependencyObject origin){
            var row=origin==null?null:ItemsControl.ContainerFromElement(list,origin);
            if(row==null)return false;
            int index=list.ItemContainerGenerator.IndexFromContainer(row);
            if(index<0)return false;
            list.SelectedIndex=index;
            return list.SelectedIndex==index;
        }
        internal static void Bind(Selector list,params Button[] actions){
            var menu=new ContextMenu();
            list.ContextMenu=menu;
            list.PreviewMouseRightButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                Select(list,e.OriginalSource as DependencyObject);
            };
            list.ContextMenuOpening+=delegate(object sender,ContextMenuEventArgs e){
                if((e.CursorLeft>=0 && !Select(list,e.OriginalSource as DependencyObject)) || list.SelectedIndex<0){
                    e.Handled=true;return;
                }
                Build(menu,list,actions);
                if(menu.Items.Count==0)e.Handled=true;
            };
        }
        internal static void Build(ContextMenu menu,Selector list,Button[] actions){
            menu.Items.Clear();
            object selected=list.SelectedItem;
            if(selected==null)return;
            foreach(var command in actions){
                if(command==null || command.Visibility!=Visibility.Visible)continue;
                string label=command.Content as string;
                if(String.IsNullOrEmpty(label) || label=="↑" || label=="↓")label=command.ToolTip as string;
                if(String.IsNullOrEmpty(label))continue;
                var button=command;
                var item=new MenuItem{Header=label,IsEnabled=button.IsEnabled,Tag=button.Name};
                item.Click+=delegate{
                    if(list.SelectedItem==selected && button.IsEnabled && button.Visibility==Visibility.Visible)
                        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,button));
                };
                menu.Items.Add(item);
            }
        }
    }
}
