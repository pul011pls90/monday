# Brief for Gemini: figures for «Алгебра 8» (Merzlyak, 300 questions)

You are drawing figures for Monday Academy's question bank: 11 SVG figures for 8th-grade algebra questions.
Draw each figure **exactly** to the spec below and **in the house style**: copy the look of the formula pages,
not your own taste.

## What to send back

One Markdown file. For every figure, a heading with the file name, then a single ```svg code block holding the whole file:

    ### m8_q153.svg
    ```svg
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 450"> … </svg>
    ```

No other text is needed. File names must match the table below exactly.

## The most important rule: never give the answer away

These are questions, not solutions. In «решите графически» and «найдите точки пересечения» figures:
- **do not** mark, circle, dot or label the intersection points;
- **do not** write their coordinates, draw dashed guides to them or add any "answer" note.

The student must read the answer off the grid. The only points allowed are the hollow circles
(«выколотые точки») that are part of a graph itself (figures m8_q046, m8_q160).

## House style (taken from the formula-page figures)

| Element | Spec |
|---|---|
| Canvas | `viewBox="0 0 720 450"` (single graph) or `viewBox="0 0 720 560"` (four panels). First child: `<rect width="100%" height="100%" fill="#FFFFFF"/>` |
| Grid | a line every 1 unit, `stroke="#E3EAF5"`, `stroke-width="1"`. Square cells: 1 unit on x = 1 unit on y |
| Axes | `stroke="#8FA3BF"`, `stroke-width="2"`, `stroke-linecap="round"`, arrowhead marker at the positive end (`<path d="M1 1.5L9 5L1 8.5z" fill="#8FA3BF"/>`) |
| Axis names | `x`, `y`: Arial, 16px, bold, italic, `fill="#4B5E7A"`, next to the arrow tips |
| Tick numbers | every integer, Arial 14px, `fill="#4B5E7A"`, `0` once at the origin. Every 2 units if the range is wider than 12 |
| 1st graph | `stroke="#2B60E5"`, `stroke-width="4"`, round caps and joins, `fill="none"` |
| 2nd graph | `stroke="#0A1A5C"`, `stroke-width="3"`, round caps and joins, `fill="none"` |
| Graph labels | the formula next to its graph, same colour as the graph, Arial 18px bold, e.g. `y = 4/x`, `y = √x`, `y = x²` (use `²`, `√`, `−` characters, not `^` or `-`) |
| Hollow point | `<circle r="6" fill="#FFFFFF" stroke="#2B60E5" stroke-width="3"/>` |
| Panel letter (4-panel figures) | Cyrillic **А, Б, В, Г**, Arial 22px bold, `fill="#0A1A5C"`, top-left of each panel |
| Font | `font-family="Arial, sans-serif"` everywhere. No external fonts, images, scripts, CSS files or `<foreignObject>` |

Drawing rules:
- Curves are smooth `<path>` polylines with enough points (step ≤ 0.05 unit near asymptotes). **Hyperbola branches are two separate paths.**
  Never join the branches across $x = 0$.
- Clip every graph to its axis range (stop the path at the edge of the range). Nothing outside the plot area except labels.
- Place each graph label where it doesn't touch any curve, axis or the other label.
- Four-panel figures: a 2 × 2 grid of equal panels, about 20 px apart. Each panel has its own axes, grid and ticks (same range in all four), and its letter. Under no panel write which one is correct.
- Keep files small and clean: no `id`/`class` clutter, no comments, coordinates rounded to 1 decimal.

## Figures

### Single graphs (720 × 450)

| File | Question (shown above the figure) | Draw | x range | y range |
|---|---|---|---|---|
| `m8_q153.svg` | Найдите координаты точек пересечения графиков функций $y = \frac{4}{x}$ и $y = x$. | blue: $y = \frac{4}{x}$ (both branches); navy: $y = x$ | −5 … 5 | −5 … 5 |
| `m8_q154.svg` | Решите графически уравнение $\frac{4}{x} = 4 - x$. | blue: $y = \frac{4}{x}$; navy: $y = 4 - x$ | −3 … 7 | −4 … 7 |
| `m8_q155.svg` | Решите графически уравнение $x - 2 = \frac{3}{x}$. | blue: $y = \frac{3}{x}$; navy: $y = x - 2$ | −5 … 6 | −6 … 5 |
| `m8_q156.svg` | Решите графически уравнение $\frac{8}{x} = 6 - x$. | blue: $y = \frac{8}{x}$; navy: $y = 6 - x$ | −3 … 9 | −4 … 9 |
| `m8_q157.svg` | Решите графически уравнение $\frac{7}{x} = -x$. | blue: $y = \frac{7}{x}$; navy: $y = -x$ | −6 … 6 | −6 … 6 |
| `m8_q168.svg` | Решите графически уравнение $x^2 - 2x - 3 = 0$. | blue: $y = x^2$; navy: $y = 2x + 3$ (the equation is rewritten as $x^2 = 2x + 3$) | −3 … 5 | −1 … 10 |
| `m8_q227.svg` | Решите графически уравнение $\sqrt{x} = \frac{8}{x}$. | blue: $y = \sqrt{x}$ ($x \ge 0$, starts at the origin); navy: $y = \frac{8}{x}$, right branch only ($x > 0$) | 0 … 10 | 0 … 6 |

Notes:
- `m8_q154`: the line touches the hyperbola (one common point). Draw it accurately so the touching is visible, but do not mark it.
- `m8_q157`: the graphs do not meet. Draw them so this is clear (the line runs through quadrants II and IV, the hyperbola lies in I and III).
- `m8_q168`: the y range is taller than the x range, so cells stay square only if the plot area is taller than wide. Centre that plot area in the canvas and leave white space at the sides.

### Four-panel figures (720 × 560, panels А Б / В Г)

**`m8_q046.svg`** — На каком рисунке изображён график функции $y = \frac{x^2 - 4x + 4}{x - 2}$? Every panel x: −4 … 5, y: −5 … 5.

| Panel | Draw (blue) |
|---|---|
| А | the line $y = x + 2$, no hollow points |
| Б | the line $y = x + 2$ with a hollow point at $(0;\ 2)$ |
| В | the line $y = x - 2$ with a hollow point at $(2;\ 0)$ |
| Г | the line $y = x - 2$, no hollow points |

**`m8_q140.svg`** — На каком из рисунков изображён график функции $y = -\frac{4}{x}$? Every panel x: −5 … 5, y: −5 … 5.

| Panel | Draw (blue) |
|---|---|
| А | $y = -\frac{4}{x}$: branches in quadrants II and IV |
| Б | $y = -\frac{4}{|x|}$: branches in quadrants III and IV |
| В | $y = \frac{4}{|x|}$: branches in quadrants I and II |
| Г | $y = \frac{4}{x}$: branches in quadrants I and III |

**`m8_q160.svg`** — Какой из рисунков изображает график функции $y = \frac{9x - 18}{x^2 - 2x}$? Every panel x: −6 … 6, y: −6 … 6.

| Panel | Draw (blue) |
|---|---|
| А | $y = \frac{9}{x}$, no hollow points |
| Б | $y = \frac{9}{x}$ with a hollow point at $(2;\ 4{,}5)$ |
| В | $y = \frac{9}{x}$ with a hollow point at $(-2;\ -4{,}5)$ |
| Г | $y = \frac{9}{x}$ with hollow points at $(2;\ 4{,}5)$ and $(-2;\ -4{,}5)$ |

**`m8_q215.svg`** — На каком из рисунков изображён график функции $y = \sqrt{x}$? Every panel x: −5 … 5, y: −1 … 5.

| Panel | Draw (blue) |
|---|---|
| А | $y = x^2$ for $x \ge 0$ (passes $(1;1)$, $(2;4)$) |
| Б | $y = \sqrt{-x}$ for $x \le 0$ (quadrant II, passes $(-1;1)$, $(-4;2)$) |
| В | $y = \sqrt{x}$ for $x \ge 0$ (passes $(1;1)$, $(4;2)$) |
| Г | $y = \frac{1}{x}$ for $x > 0$ |

In these four-panel figures, do **not** write the formula next to the graphs: the student has to recognise them.

## Checklist before you send

- 11 files: `m8_q046`, `m8_q140`, `m8_q153`, `m8_q154`, `m8_q155`, `m8_q156`, `m8_q157`, `m8_q160`, `m8_q168`, `m8_q215`, `m8_q227`.
- Grid cells are square; ticks are correct (count the cells against the numbers).
- No intersection point is marked or labelled anywhere.
- Hyperbola branches are separate paths and never cross $x = 0$.
- Each SVG is valid on its own: it opens in a browser and shows a white background.
