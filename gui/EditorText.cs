using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Windows;

namespace Svs.ModManager
{
    internal static class EditorText
    {
        private sealed class Entry
        {
            public string Key, Russian, English;
        }

        private static readonly Dictionary<string, Entry> Entries = new Dictionary<string, Entry>(StringComparer.Ordinal);
        internal static readonly string Preference = Environment.GetEnvironmentVariable("SVS_EDITOR_LANGUAGE_FILE") ??
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "SvsModManager", "editor-language.txt");
        public static bool English { get; private set; }

        static EditorText()
        {
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("EditorStrings.tsv"))
            using (var reader = new StreamReader(stream)) {
                string line;
                while ((line = reader.ReadLine()) != null) {
                    if (line.Length == 0) continue;
                    var cells = line.Split('\t');
                    var entry = new Entry { Key = cells[0], Russian = cells[1].Replace("\\n", "\n"), English = cells[2].Replace("\\n", "\n") };
                    Entries.Add(entry.Russian, entry);
                }
            }
            try { English = File.Exists(Preference) && File.ReadAllText(Preference).Trim() == "en"; }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        public static string T(string russian)
        {
            Entry entry;
            return English && Entries.TryGetValue(russian, out entry) ? entry.English : russian;
        }

        public static void Bind(FrameworkElement element, DependencyProperty property, string russian)
        {
            Entry entry;
            if (Entries.TryGetValue(russian, out entry)) element.SetResourceReference(property, entry.Key);
            else element.SetValue(property, russian);
        }

        private static System.Windows.Media.Imaging.BitmapFrame mark;
        public static void Brand(Window window)
        {
            if (mark == null) using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Planeptune.png")) {
                mark = System.Windows.Media.Imaging.BitmapFrame.Create(stream, System.Windows.Media.Imaging.BitmapCreateOptions.None,
                    System.Windows.Media.Imaging.BitmapCacheOption.OnLoad);
                mark.Freeze();
            }
            window.Icon = mark;
            var image = window.FindName("AppMark") as System.Windows.Controls.Image;
            if (image != null) image.Source = mark;
        }

        public static void Apply(Window window)
        {
            Brand(window);
            foreach (var entry in Entries.Values)
                window.Resources[entry.Key] = English ? entry.English : entry.Russian;
        }

        public static void SetLanguage(bool english)
        {
            English = english;
        }
    }
}
