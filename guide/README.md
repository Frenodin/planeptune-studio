# Planeptune Studio Wiki

The [English](https://frenodin.github.io/planeptune-studio/en/) and [Russian](https://frenodin.github.io/planeptune-studio/ru/) guides follow the Windows release tagged `v0.1-beta.1`.

## Edit an article

1. Edit matching `.md` files in `docs/en` and `docs/ru`. Use a title, an introductory paragraph and matching second-level headings in both languages. These headings drive language links, the page outline and search. Use links such as `[Catalog](catalog.md)` between articles.
2. For a new topic, add its shared slug, group and two navigation labels to the appropriate `*-index.json` in this folder. Groups follow `sections.json`. The two contents lists are generated below the directory marker.
3. For an illustration, add a PNG for each locale to `docs/wiki/media/{en,ru}/` and a matching entry in `figures.json`. Use a base filename without extension. Use `after: 0` for introductory media or the 1-based heading number. An animated example also needs a GIF of the same name and `"gif": true`. Inspect every frame for personal data. Supply a useful caption in both languages.
4. Keep downloadable text examples in `guide/examples`. The builder copies the allowlisted files into `docs/wiki/examples`.

For a step-by-step lesson, set `"steps": true` in the topic index. Each second-level heading gets a completion checkbox. Both locales share the same progress key in the browser, so preserve section order and IDs when revising published lessons. Set `"inline": true` on a figure and place the matching `<!-- shot:base-filename -->` on a separate line in the corresponding section of both Markdown files. Set `"fold": true` to make a supplementary image expandable. Captions should describe what the reader will see.

The task aliases in `guide.js` point to existing sections and supplement full-text search. Keep numerical IDs, Lua event identifiers and exact errors searchable. When adding an alias, test a natural question in each language and a nearby unrelated phrase.

## Build and check

From this directory use Node.js 22.13 or newer. The deployed pages are static and also open directly from disk via `docs/index.html`.

```sh
npm install --ignore-scripts
npm run build
npm run check
```

The shared navigation, home page and article layouts live in `layout.cjs`. The illustrated cover comes from `cover.cjs`. The Wiki uses its own `Planeptune.png` for the cover, header and favicon. Edit the artwork, CSS or JavaScript here and rebuild to refresh the versioned links in both languages. Each language has its own search index. The browser requests it when a reader focuses, points to or opens search.

Open the output in a browser at desktop and phone widths. Test Ctrl+K, language switching at a heading, image enlargement and keyboard navigation. Check both themes and increase the text size to 200% to catch crowded controls. Commit the Markdown sources, guide changes and rebuilt output together. GitHub Pages serves the `docs` directory on `main` directly. Keep `.nojekyll` and existing README screenshots.

The build uses [Marked](https://github.com/markedjs/marked) to parse trusted Markdown and [Lucide](https://lucide.dev/) for icons. See [Lucide’s license](Lucide-LICENSE.txt). Example code in this guide is provided under the repository license. Game names and game artwork shown in the application belong to their respective owners.
