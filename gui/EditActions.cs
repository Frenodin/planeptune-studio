using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;

namespace Svs.ModManager {
    internal static class EditActions {
        internal static void Attach(Window window,Button save,TextBlock status,bool shortcut=true) {
            save.SetResourceReference(FrameworkElement.StyleProperty,"Primary");
            AutomationProperties.SetAcceleratorKey(save,Hotkeys.Name("save"));
            AutomationProperties.SetLiveSetting(status,AutomationLiveSetting.Polite);
            if(!shortcut)return;
            window.PreviewKeyDown+=delegate(object sender,KeyEventArgs e){
                if(e.Handled || !save.IsVisible || !save.IsEnabled || !Hotkeys.Is(e,"save"))return;
                e.Handled=true;
                if(!e.IsRepeat)save.RaiseEvent(new RoutedEventArgs(Button.ClickEvent,save));
            };
        }
        internal static void Feedback(TextBlock status,bool error){
            status.SetResourceReference(TextBlock.ForegroundProperty,error?"ErrorInk":"Ink");
            AutomationProperties.SetItemStatus(status,error?(EditorText.English?"Error":"Ошибка"):"");
        }
    }
}
