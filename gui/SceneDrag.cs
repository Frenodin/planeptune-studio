using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    // A drag is scoped to one scene, only the in-memory selection can be placed.
    internal sealed class SceneDrag {
        readonly string format="Planeptune."+Guid.NewGuid().ToString("N");
        readonly Func<object,Point,bool> place;
        readonly Func<object,bool> accept;
        object payload;
        internal SceneDrag(FrameworkElement target,Func<object,bool> accept,Func<object,Point,bool> place){
            this.accept=accept;this.place=place;
            target.AllowDrop=true;
            DragEventHandler check=delegate(object sender,DragEventArgs e){
                e.Effects=payload!=null && e.Data.GetDataPresent(format,false) && accept(payload)?DragDropEffects.Copy:DragDropEffects.None;
                e.Handled=true;
            };
            target.DragEnter+=check;target.DragOver+=check;
            target.Drop+=delegate(object sender,DragEventArgs e){
                e.Handled=true;
                e.Effects=payload!=null && e.Data.GetDataPresent(format,false) && TryDrop(payload,e.GetPosition(target))?DragDropEffects.Copy:DragDropEffects.None;
            };
        }
        internal bool TryDrop(object item,Point pt){return accept(item) && place(item,pt);}
        internal void Source(FrameworkElement control,Func<object> selected){
            Point? origin=null;
            control.PreviewMouseLeftButtonDown+=delegate(object sender,MouseButtonEventArgs e){
                var list=control as ListBox;
                origin=list!=null && ItemsControl.ContainerFromElement(list,e.OriginalSource as DependencyObject)==null?(Point?)null:e.GetPosition(control);
            };
            control.PreviewMouseLeftButtonUp+=delegate{origin=null;};
            control.PreviewMouseMove+=delegate(object sender,MouseEventArgs e){
                if(!origin.HasValue || e.LeftButton!=MouseButtonState.Pressed)return;
                var d=e.GetPosition(control)-origin.Value;
                if(Math.Abs(d.X)<SystemParameters.MinimumHorizontalDragDistance && Math.Abs(d.Y)<SystemParameters.MinimumVerticalDragDistance)return;
                origin=null;
                var data=selected();
                if(data==null || !accept(data))return;
                payload=data;
                try{DragDrop.DoDragDrop(control,new DataObject(format,"copy"),DragDropEffects.Copy);}
                finally{payload=null;}
            };
        }
    }
}
