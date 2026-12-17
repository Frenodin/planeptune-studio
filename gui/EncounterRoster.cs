using System;
using System.Globalization;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Svs.ModManager
{
    internal sealed partial class GameEditor
    {
        private void CommitMember()
        {
            if (pendingMember == null)
                throw new InvalidOperationException(EditorText.T("Сначала исправьте отмеченные поля противника"));
            if (!pendingMember.SameAs(Member)) project.enemies[memberIndex] = pendingMember;
        }

        private void DisplayMember()
        {
            var roster = Element<ComboBox>("EnemyRoster");
            filling = true;
            try {
                roster.Items.Clear();
                for (int i = 0; i < project.enemies.Count; i++) {
                    var member = project.enemies[i];
                    roster.Items.Add(new ComboBoxItem { Content = MemberLabel(i, member.name, member.id.ToString()) });
                }
                roster.SelectedIndex = memberIndex;
                name.Text = Member.name;
                id.Text = Member.id.ToString();
                hp.Text = Member.stats["hp"].ToString();
                FillParameters(Member);
                localX.Text = Member.x.ToString("R", CultureInfo.InvariantCulture);
                localZ.Text = Member.z.ToString("R", CultureInfo.InvariantCulture);
            }
            finally { filling = false; }
            UpdateLocationControls();
            DrawOtherMembers();
            ValidateFields();
        }

        private void SwitchMember(int index)
        {
            if (busy || !valid || index == memberIndex) return;
            CommitMember();
            memberIndex = index;
            DisplayMember();
        }

        private void RemoveMember()
        {
            if (busy || project == null || project.enemies.Count <= 1) return;
            string removed = Member.name;
            project.enemies.RemoveAt(memberIndex);
            memberIndex = Math.Min(memberIndex, project.enemies.Count - 1);
            ClearEvidence();
            DisplayMember();
            Message(EditorText.T("Убран из встречи") + " · " + removed, null);
        }

        private string MemberLabel(int index, string title, string number)
        {
            return location.slots[index] + ".  " + title + "   #" + number;
        }

        private void UpdateRosterLabels(string title, string number)
        {
            if (title.Length == 0) title = EditorText.T("Копия");
            var roster = Element<ComboBox>("EnemyRoster");
            ((ComboBoxItem)roster.Items[memberIndex]).Content = MemberLabel(memberIndex, title, number);
            Element<TextBlock>("RosterCount").Text = EditorText.T("Слоты копий") + "   " +
                project.enemies.Count + " / " + location.slots.Length;
            Element<TextBlock>("EnemyLegend").Text = MemberLabel(memberIndex, title, number);
            Element<TextBlock>("ArenaLegend").Text = EditorText.T("Слот") + " " + location.slots[memberIndex];
            var slot = Element<TextBlock>("ActiveSlot");
            slot.Text = location.slots[memberIndex].ToString();
            var dot = Element<FrameworkElement>("EnemyDot");
            slot.Visibility = dot.Visibility;
            Canvas.SetLeft(slot, Canvas.GetLeft(dot));
            Canvas.SetTop(slot, Canvas.GetTop(dot));
        }

        private void DrawOtherMembers()
        {
            var canvas = Element<Canvas>("OtherMarkers");
            canvas.Children.Clear();
            foreach (var stock in location.stockRows.Skip(1)) {
                var fixedDot = new Border { Width=12, Height=12, CornerRadius=new CornerRadius(2),
                    BorderBrush=Brushes.White, BorderThickness=new Thickness(1), Background=Brushes.DarkSlateGray,
                    IsHitTestVisible=false };
                Canvas.SetLeft(fixedDot, MapCenter + stock["position_x_"] * PixelsPerMeter - fixedDot.Width / 2);
                Canvas.SetTop(fixedDot, MapCenter - stock["position_z_"] * PixelsPerMeter - fixedDot.Height / 2);
                canvas.Children.Add(fixedDot);
            }
            var other = Element<TextBlock>("OtherLegend");
            other.Text = String.Join(Environment.NewLine, project.enemies.Select((e, i) => i == memberIndex ? null :
                MemberLabel(i, e.name, e.id.ToString()) + "   (" + F(e.x) + ", " + F(e.z) + ")").Where(label => label != null));
            other.Visibility = Shown(other.Text.Length > 0);
            for (int i = 0; i < project.enemies.Count; i++) {
                if (i == memberIndex) continue;
                int index = i;
                var member = project.enemies[i];
                var marker = new Border {
                    Width = 19, Height = 19, CornerRadius = new CornerRadius(10), Background = Brushes.Teal,
                    BorderBrush = Brushes.White, BorderThickness = new Thickness(1), Cursor = Cursors.Hand,
                    ToolTip = member.name + "   #" + member.id,
                    Child = new TextBlock { Text = location.slots[i].ToString(), Foreground = Brushes.White,
                        FontSize = 11, FontWeight = FontWeights.Bold, HorizontalAlignment = HorizontalAlignment.Center,
                        VerticalAlignment = VerticalAlignment.Center }
                };
                AutomationProperties.SetName(marker, member.name);
                marker.MouseLeftButtonDown += delegate(object sender, MouseButtonEventArgs e) {
                    e.Handled = true;
                    SwitchMember(index);
                };
                Canvas.SetLeft(marker, MapCenter + member.x * PixelsPerMeter - marker.Width / 2);
                Canvas.SetTop(marker, MapCenter - member.z * PixelsPerMeter - marker.Height / 2);
                canvas.Children.Add(marker);
            }
        }
    }
}
