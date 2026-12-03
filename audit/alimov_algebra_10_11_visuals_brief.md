# Brief for Antigravity: figures for «Алгебра и начала анализа 10–11» (Алимов, 600 questions)

You are drawing figures for Monday Academy's question bank: **100 SVG files** for grade 10–11 algebra questions.
Draw each figure **exactly** to the spec below and **in the house style** (the same style as the formula pages and
the «Алгебра 8» figures in `monday/data/packs/merzlyak_alg8_2022/figures/`: open one and copy its look).

## What to send back

One Markdown file `alimov_algebra_10_11_figures.md`. For every figure, a heading with the file name, then one ```svg code block with the whole file:

    ### a10_q053.svg
    ```svg
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 450"> … </svg>
    ```

No other text is needed. File names must match the tables exactly. (If you can write files directly, put them in
`monday/data/packs/alimov_alg10_11_2007/figures/` instead, same names.)

## The most important rule: never give the answer away

The figure is shown **above the question**, before the student answers. So:
- **Do not** mark, dot, circle or label intersection points, extrema, roots, inflection points or tangent points
  unless the table below says to;
- **do not** highlight the part of a curve or arc that solves an inequality; do not draw answer arrows, dashed guides to answers or notes;
- **do not** write under a panel which one is correct.

The `*Визуал для Claude*` notes in the source md were written as **solutions** (marked points, highlighted arcs, tangent equations). Ignore them; follow this brief.

## House style

| Element | Spec |
|---|---|
| Canvas | `viewBox="0 0 720 450"` (single), `viewBox="0 0 720 560"` (four panels). First child `<rect width="100%" height="100%" fill="#FFFFFF"/>` |
| Grid | a line every 1 unit (or the step in the table), `stroke="#E3EAF5"`, `stroke-width="1"`. Square cells where the ranges allow; if the table says **stretched**, x and y units may differ |
| Axes | `stroke="#8FA3BF"`, `stroke-width="2"`, `stroke-linecap="round"`, arrowhead at the positive end (`<path d="M1 1.5L9 5L1 8.5z" fill="#8FA3BF"/>`) |
| Axis names | `x`, `y` (or `t`, `s` where said): Arial 16px bold italic, `fill="#4B5E7A"`, by the arrow tips |
| Tick numbers | Arial 14px, `fill="#4B5E7A"`, `0` once at the origin. Every integer, or every 2 if the range is wider than 12, or the step in the table |
| π ticks | for trigonometric graphs, labels like `π/2`, `π`, `3π/2`, `2π`, `−π/2` (use the `π` and `−` characters) |
| 1st graph | `stroke="#2B60E5"`, `stroke-width="4"`, round caps/joins, `fill="none"` |
| 2nd graph | `stroke="#0A1A5C"`, `stroke-width="3"`, round caps/joins, `fill="none"` |
| Asymptotes | dashed `stroke="#8FA3BF"`, `stroke-width="1.5"`, `stroke-dasharray="6 5"` |
| Shaded region (areas) | `fill="#2B60E5"`, `fill-opacity="0.18"`, no stroke |
| Graph labels | the formula next to its graph, same colour as the graph, Arial 18px bold, e.g. `y = 3ˣ` or `y = log₃ x`. Use `²`, `³`, `√`, `∛`, `−`, `π`, subscript digits. Write fractions inline: `y = (1/2)ˣ`, `y = 4/x` |
| Data points (only where the table says) | filled `circle r="5" fill="#0A1A5C"`, letter/coordinates Arial 16px bold `#0A1A5C` |
| Hollow point | `circle r="6" fill="#FFFFFF" stroke="#2B60E5" stroke-width="3"` |
| Panel letters | **А, Б, В, Г** (Cyrillic capitals), Arial 22px bold `#0A1A5C`, top-left of each panel. Exception: Q476 uses **а, б, в, г** |
| Font | `font-family="Arial, sans-serif"` everywhere. No external fonts, images, scripts, CSS files or `<foreignObject>` |

Drawing rules:
- Smooth `<path>` polylines with enough points (step ≤ 0.05 unit near asymptotes and steep parts). Branches separated by an asymptote are **separate paths**: never join across it.
- Clip every graph to its plot range (stop the path at the edge). Nothing outside the plot area except labels.
- Graph labels must not touch any curve, axis or other label.
- Four-panel figures: 2 × 2 equal panels about 20 px apart, panels А Б on top and В Г below. Each panel has its own axes, grid and ticks, the same range in all four, and **no formula labels** (the student must recognise the graph).
- Keep files small: no `id`/`class` clutter, no comments, coordinates rounded to 1 decimal.

---

## A. «Какой из рисунков…?» — four panels (720 × 560), 22 files

Each row: what to draw (blue) in panels А, Б, В, Г, and the range shared by all four panels.

| File | А | Б | В | Г | x range | y range |
|---|---|---|---|---|---|---|
| `a10_q055.svg` | $y=(x+1)^{-\sqrt2}$, $x>-1$, dashed asymptotes $x=-1$, $y=0$ | $y=(x-1)^{-\sqrt2}$, $x>1$, asymptote $x=1$ | $y=(x+1)^{\sqrt2}$, $x\ge-1$ | $y=\lvert x+1\rvert^{-\sqrt2}$, both sides of $x=-1$ | −3 … 4 | −1 … 5 |
| `a10_q056.svg` | $y=\sqrt[5]{x}-2$ for $x\ge0$ only | $y=\lvert x\rvert^{1/5}-2$ (cusp at $(0;-2)$) | $y=\lvert x\rvert^{1/5}$ (cusp at origin) | $y=\lvert x-2\rvert^{1/5}-2$ (cusp at $(2;-2)$) | −5 … 5 | −4 … 2 |
| `a10_q064.svg` | blue $y=(x-1)^2$, $x\ge1$; navy $y=(x+1)^2$, $x\le-1$ | blue same; navy $y=-(x-1)^2$, $x\ge1$ | blue same; navy $y=\sqrt{x}-1$, $x\ge0$ | blue same; navy $y=\sqrt{x}+1$, $x\ge0$ | −4 … 5 | −3 … 5 |
|  | *(in all four panels also a dashed line $y=x$, colour `#8FA3BF`)* | | | | | |
| `a10_q096.svg` | $y=\sqrt[3]{x-1}$ | $y=\sqrt[3]{x}+1$ | $y=\sqrt[3]{x+1}$ | $y=\sqrt{x+1}$ | −5 … 4 | −3 … 3 |
| `a10_q097.svg` | $y=\frac{2}{x}$ | $y=\frac{2}{x^2}$ | $y=-\frac{2}{x^2}$ | $y=2x^2$ | −4 … 4 | −4 … 4 |
| `a10_q098.svg` | $y=\frac{x^4}{2}$ | $y=\frac{x^3}{2}$ | $y=-\frac{x^4}{2}$ | $y=\frac{x^2}{2}$ | −2.5 … 2.5 | −3 … 8 (**stretched**) |
| `a10_q101.svg` | $y=\left(\frac13\right)^x$ | $y=\log_3 x$ | $y=x^3$ | $y=3^x$ | −3 … 3 | −2 … 9 (**stretched**) |
| `a10_q109.svg` | $y=3^x-2$ | $y=\lvert 3^x-2\rvert$ | $y=3^{\lvert x\rvert}-2$ | $y=2-3^x$ | −3 … 2.5 | −3 … 7 (**stretched**) |
| `a10_q145.svg` | $y=3^{\lvert x\rvert}-3$ | $y=\lvert 3^x-3\rvert$ | $y=\lvert 3^{\lvert x\rvert}-3\rvert$ | $y=3-3^{\lvert x\rvert}$ | −3 … 3 | −3 … 7 (**stretched**) |
| `a10_q146.svg` | $y=5^x$ | $y=\left(\frac15\right)^x$ | $y=\log_{1/5}x$ | $y=-5^x$ | −3 … 3 | −6 … 6 (**stretched**) |
| `a10_q147.svg` | $y=5^x$ | $y=\left(\frac15\right)^x$ | $y=\log_5 x$ | $y=5^x-1$ | −3 … 3 | −6 … 6 (**stretched**) |
| `a10_q181.svg` | $y=\log_{1/3}(x-1)$ | $y=\log_3(x+1)$ | $y=\log_{1/3}x+1$ | $y=\log_{1/3}(x+1)$ | −2 … 9 | −3 … 3 |
|  | *(dashed vertical asymptote in each panel where the graph has one)* | | | | | |
| `a10_q183.svg` | $y=\lvert\log_3 x\rvert$ | $y=\log_3\lvert x\rvert$ (two branches) | $y=\log_3 x$ | $y=-\lvert\log_3 x\rvert$ | −6 … 9 | −3 … 3 |
| `a10_q216.svg` | $y=\log_5 x$ | $y=0{,}2^x$ | $y=\log_{0{,}2}x$ | $y=\log_{0{,}2}(-x)$ | −6 … 6 | −3 … 4 |
| `a10_q217.svg` | $y=2^x$ | $y=\log_{1/2}x$ | $y=\log_2(x+1)$ | $y=\log_2 x$ | −2 … 8 | −3 … 4 |
| `a10_q484.svg` | increasing curve from $(0;-1{,}5)$ through $(1;0)$ to $(5;3)$ | increasing curve from $(0;0)$ through $(1;0{,}6)$ to $(5;3)$ | curve from $(0;1)$ down to $(1;0)$, then up to $(5;3)$ | curve from $(0;-1)$ through $(1;0)$ up to $(3;2{,}5)$, down to $(4;1{,}5)$, up to $(5;3)$ | −1 … 6 | −2 … 4 |
|  | *(all four: draw only on $0\le x\le5$, filled end dots `r="5"` blue at both ends, no coordinates written)* | | | | | |
| `a10_q502.svg` | smooth: $(0;0)$, min $(1;-2)$, $(2;0)$, max $(4;2)$, $(5;0)$, $(6;-3)$ | smooth: $(0;0)$, max $(2;2)$, $(3{,}5;0)$, min $(4{,}5;-2)$, $(5{,}5;0)$, $(6;1)$ | smooth: $(0;0)$, max $(1;2)$, $(2;0)$, min $(4;-2)$, $(5;0)$, $(6;3)$ | smooth: $(0;0)$, max $(1;2)$, $(2;0)$, min $(4;-2)$, $(5;0)$, then down to $(6;-1)$ | −1 … 7 | −3 … 4 |
|  | *(all four on $0\le x\le6$ only, horizontal tangents at the max/min, no dots)* | | | | | |
| `a10_q503.svg` | $y=-x^3+3x^2-4$ | $y=x^3+3x^2-4$ | $y=x^3-3x^2$ | $y=x^3-3x^2+4$ | −2 … 4 | −5 … 6 |
| `a10_q504.svg` | $y=x^4-2x^2$ | $y=x^4-2x^2+2$ | $y=-x^4+2x^2+2$ | $y=x^2+1$ | −2 … 2 | −2 … 5 (**stretched**) |
| `a10_q505.svg` | $y=x^3-3x^2+2$ on $[-1;3]$ | $y=-x^3+3x^2-2$ on $[-1;3]$ | $y=x^3-3x^2+4$ on $[-1;3]$ | $y=x^3-3x^2$ on $[-1;3]$ | −2 … 4 | −5 … 5 |
|  | *(all four: filled blue end dots at $x=-1$ and $x=3$, no coordinates)* | | | | | |
| `a10_q507.svg` | $y=3x-\frac{1}{3x}$ | $y=\frac{1}{3x}$ | $y=3x+\frac{1}{3x}$ | $y=x+\frac1x$ | −3 … 3 | −5 … 5 |
| `a10_q508.svg` | $y=-xe^{-x}$ | $y=xe^{-x}$ | $y=xe^{x}$ | $y=e^{-x}$ | −1 … 5 | −2 … 1.5, grid step 0.5 on y (**stretched**) |

---

## B. Solve with graphs — single figure (720 × 450), 21 files

Blue = first graph, navy = second. **Intersections are never marked.** Formula labels on both graphs.

| File | Blue | Navy | x range | y range / notes |
|---|---|---|---|---|
| `a10_q053.svg` | $y=x^{\pi}$, $x\ge0$ | $y=x$ | 0 … 2.5, grid 0.5 | 0 … 4 |
| `a10_q076.svg` | $y=\sqrt[3]{x}$ | $y=(x-1)^2$ | −1 … 4 | −1 … 4, grid 0.5 |
| `a10_q084.svg` | $y=\sqrt{x}$ | $y=x-2$ | −1 … 8 | −3 … 4 |
| `a10_q087.svg` | $y=x^{-2}$ (two branches) | $y=2-x^2$ | −3 … 3 | −3 … 4 |
| `a10_q107.svg` | $y=\left(\frac12\right)^x$ | $y=1$ | −3 … 4 | −1 … 5 |
| `a10_q125.svg` | $y=\left(\frac12\right)^x$ | $y=x-\frac12$ | −3 … 4 | −3 … 5 |
| `a10_q129.svg` | $y=\left(\frac13\right)^x$ | $y=x+1$ | −2.5 … 3 | −2 … 6 |
| `a10_q142.svg` | $y=2^{-x}$ | $y=3x+10$ | −4 … 2 | −3 … 10 (**stretched**) |
| `a10_q182.svg` | $y=\log_{1/2}x$ | $y=2x-5$ | −1 … 5 | −4 … 4 |
| `a10_q206.svg` | $y=\log_3 x$ | $y=\frac3x$, $x>0$ only | −1 … 10 | −2 … 4 |
| `a10_q384.svg` | $y=\cos x$ on $[0;3\pi]$ | $y=-\frac12$ | 0 … 3π, vertical grid every π/6, labels every π/2 | −1.5 … 1.5, grid 0.5 |
| `a10_q391.svg` | $y=\sin x$ on $[0;3\pi]$ | $y=\frac{\sqrt2}{2}$ | 0 … 3π, grid every π/4, labels every π/2 | −1.5 … 1.5, grid 0.5 |
| `a10_q392.svg` | $y=\sin x$ on $[0;3\pi]$ | $y=-\frac{\sqrt3}{2}$ | 0 … 3π, grid every π/6, labels every π/2 | −1.5 … 1.5 |
| `a10_q393.svg` | $y=\sin 3x$ on $\left[-\frac{3\pi}{2};\pi\right]$ | $y=\frac{\sqrt3}{2}$ | grid every π/6, labels every π/2 | −1.5 … 1.5 |
| `a10_q397.svg` | $y=\operatorname{tg}x$ on $(-\pi;2\pi)$, asymptotes $x=-\frac\pi2,\frac\pi2,\frac{3\pi}2$ | $y=\sqrt3$ | grid every π/6, labels every π/2 | −4 … 4 |
| `a10_q398.svg` | $y=\operatorname{tg}x$ on $\left(-\frac\pi2;\frac\pi2\right)$ | $y=\sqrt3$ | grid every π/6, labels every π/6 | −4 … 4 |
| `a10_q399.svg` | $y=\operatorname{tg}3x$ on $\left(-\frac\pi2;\pi\right)$, asymptotes at $x=-\frac\pi2,-\frac\pi6,\frac\pi6,\frac\pi2,\frac{5\pi}6$ | $y=-1$ | grid every π/12, labels every π/6 | −4 … 4 |
| `a10_q401.svg` | $y=\operatorname{tg}x$ on $\left(-\frac\pi2;\frac\pi2\right)$ | $y=\sqrt3$ **and** $y=-\sqrt3$ | grid every π/6, labels every π/6 | −4 … 4 |
| `a10_q410.svg` | $y=\operatorname{tg}x$ on $[-\pi;2\pi]$ with asymptotes | $y=\sin x$ | grid every π/4, labels every π/2 | −3 … 3 |
| `a10_q412.svg` | $y=\cos x$ | $y=x^2$ | −3 … 3 | −1.5 … 4, grid 0.5 |
| `a10_q413.svg` | $y=\sin x$ | $y=\frac{x}{2}$ | −2π … 2π, labels every π/2 | −3 … 3 (**stretched**) |

(Q385 reuses `a10_q384.svg`; no separate file.)

---

## C. The figure is the data — 10 files

Here the points listed **are** drawn and labelled (they are the given information).

| File | Draw | Range |
|---|---|---|
| `a10_q423.svg` | axes named `t` (horizontal) and `s`; smooth increasing blue curve through $(0;0)$, $(1;1{,}5)$, $(2;2{,}5)$, $(3;3)$, ending at $t=3$; navy dots at the four points, no coordinate text | t 0 … 4, s 0 … 4, grid 0.5 |
| `a10_q425.svg` | blue $y=x^2+1$; navy dots at $(0;1)$, $(\pm1;2)$, $(\pm2;5)$, no text; label `y = f(x)` (not the formula) | −3 … 3, −1 … 6 |
| `a10_q430.svg` | blue $y=3x^2$; label `y = f′(x)`; navy dots at $(-1;3)$ and $(1;3)$ with dashed `#8FA3BF` projections to both axes | −2 … 2, −1 … 5 |
| `a10_q465.svg` | blue $y=-\frac{x^4}{8}+x^2$; label `y = f(x)`; navy dots with letters: **A** $(-3;\,-1{,}125)$, **B** $(-2{,}5;\,1{,}37)$, **C** $(-2;\,2)$, **D** $(-1;\,0{,}875)$, **E** $(1;\,0{,}875)$, **F** $(2;\,2)$, **G** $(2{,}6;\,1{,}05)$ (letters only, no coordinates) | −3.5 … 3.5, −2 … 3 |
| `a10_q476.svg` | four panels with lowercase **а, б, в, г**, each with its own range: а) $y=\frac1x$, $x<0$ (x −5 … 1, y −5 … 1); б) $y=-2\sin x$ (x −2π … 2π, y −3 … 3); в) $y=2\cos 2x$ (x −2π … 2π, y −3 … 3); г) $y=-e^{-x}$ (x −2 … 4, y −4 … 1). No formula labels | 720 × 560 |
| `a10_q490.svg` | smooth blue curve: $(-6{,}5;0)$ → max $(-5;2)$ → min $(-2;-3)$ → $(1;1)$ → **horizontal segment** to $(2;1)$ → min $(3;-3)$ → max $(5;2)$ → $(6{,}5;0)$; horizontal tangents at the max/min; label `y = f(x)`; no dots | −7 … 7, −4 … 3 |
| `a10_q501.svg` | smooth blue curve on $[-7;7]$ through $(-7;1)$, $(-6;0)$, $(-5;-2)$, $(-4;0)$, $(-2;2)$, $(0;0)$, $(2;-1)$, $(4;0)$, $(5;1)$, $(6;0)$, $(7;-1)$, horizontal tangents at $x=-5,-2,2,5$; filled blue dots at both ends only | −8 … 8, −3 … 3 |
| `a10_q506.svg` | blue $y=0{,}0011(x+6)(x+3)(x-1)(x-4)(x-6)$; label `y = g(x)`; no dots | −7 … 7, −6 … 6 |
| `a10_q511.svg` | smooth blue curve: start $(-4;-1)$ → min $(-3;-2)$ → max $(0;3)$ → end $(3;-3)$; filled dots at both ends; label `y = f(x)` | −5 … 4, −4 … 4 |
| `a10_q537.svg` | smooth blue curve through $(-10;2)$, $(-8;0)$, $(-6;-3)$, $(-4;0)$, $(-3;1{,}5)$, $(-2;0)$, $(-1;-1{,}5)$, $(0;0)$, $(2;3)$, $(4;0)$, $(5;-2)$, $(6;0)$, $(7;2)$, horizontal tangents at $x=-6,-3,-1,2,5$; filled dots at both ends; label `y = g(x)`; ticks every 2 on x | −11 … 8, −4 … 4 |

---

## D. Area of a shaded region — 20 files

Shade the region (`fill-opacity 0.18`) and draw its boundary curves and lines; label every curve with its formula; vertical lines $x=a$ in navy width 2.

| File | Curves / lines | Shaded region | Range |
|---|---|---|---|
| `a10_q556.svg` | $y=x^2$; $x=3$, $x=4$ | under $y=x^2$ over $[3;4]$ | −1 … 5, −1 … 17 (y ticks every 2, **stretched**) |
| `a10_q557.svg` | $y=x^3+1$; $x=2$ | under the curve over $[0;2]$ | −2 … 3, −2 … 10 (**stretched**) |
| `a10_q558.svg` | $y=\cos x$; $x=-\frac\pi6$ | under the curve over $\left[-\frac\pi6;0\right]$ | −π/2 … π/2 (labels every π/6), −0.5 … 1.5 |
| `a10_q559.svg` | $y=-x^2+4x-3$ | between the parabola and $Ox$ on $[1;3]$ | −1 … 5, −3 … 2 |
| `a10_q560.svg` | $y=\sqrt x$; $x=4$, $x=9$ | under the curve over $[4;9]$ | −1 … 10, −1 … 4 |
| `a10_q561.svg` | $y=x^2+2x$; $x=3$ | under the curve over $[0;3]$ | −3 … 4, −2 … 16 (**stretched**) |
| `a10_q574.svg` | $y=x^2+4$; $x=-1$, $x=1$ | under the curve over $[-1;1]$ | −3 … 3, −1 … 7 |
| `a10_q575.svg` | $y=4-x^2$, $y=x+2$ | above $Ox$: under the line on $[-2;1]$ and under the parabola on $[1;2]$ | −3 … 3, −1 … 5 |
| `a10_q576.svg` | $y=x^2-4x+3$ | between the parabola and $Ox$ on $[1;3]$ (below the axis) | −1 … 5, −2 … 4 |
| `a10_q577.svg` | $y=\sqrt x$, $y=x$ | between them on $[0;1]$ | −0.5 … 2, −0.5 … 2, grid 0.5 |
| `a10_q578.svg` | $y=4-x^2$, $y=(x-2)^2$ | under $y=4-x^2$ on $[-2;0]$ **plus** between the two parabolas on $[0;2]$ | −3 … 4, −1 … 5 |
| `a10_q579.svg` | $y=\sin x$, $y=\cos x$ on $\left[0;\frac\pi2\right]$ | under the lower of the two curves on $\left[0;\frac\pi2\right]$ | −π/4 … 3π/4 (labels every π/4), −0.5 … 1.5 |
| `a10_q580.svg` | $y=4-x^2$, $y=x+2$ | between them on $[-2;1]$ | −3 … 3, −2 … 5 |
| `a10_q581.svg` | $y=\sin x$ on $\left[0;\frac\pi2\right]$, $y=1$ | between $y=1$ and the curve on $\left[0;\frac\pi2\right]$ (left side is the $Oy$ axis) | −π/4 … 3π/4, −0.5 … 1.5 |
| `a10_q582.svg` | $y=-x^2$, $y=-2$ | between them | −3 … 3, −4 … 1 |
| `a10_q583.svg` | $y=x^2+10$; the two lines $y=6x+1$ and $y=-6x+1$ (navy, **no labels**); navy dot at $(0;1)$ | between the parabola and the two lines on $[-3;3]$ | −4 … 4, −2 … 22 (y ticks every 2, **stretched**) |
| `a10_q584.svg` | $y=x^2+1$ on $[0;1]$, $x=1$; one navy tangent line at $x_0=0{,}3$ labelled only `x₀` under its point (**not** the optimal one) | under the parabola over $[0;1]$ (light shading only) | −0.5 … 1.5, −0.5 … 2.5, grid 0.25 |
| `a10_q596.svg` | $y=x^2+1$, $y=10$ | between them | −4 … 4, −1 … 11 (**stretched**) |
| `a10_q598.svg` | $y=x^2+1$, $y=3-x^2$ | between them | −2 … 2, −1 … 4, grid 0.5 |
| `a10_q599.svg` | $y=x^2-2x+2$; navy line $y=-2x+2$ (no label); $x=1$ | between the parabola and the line on $[0;1]$ | −1 … 3, −1 … 4, grid 0.5 |

---

## E. Diagrams for word and geometry problems — 13 files (720 × 450)

Plain geometric drawings: lines `#0A1A5C` width 3, the main object `#2B60E5`, labels Arial 18px bold. Draw a **general** case, never the optimal one.

| File | Draw |
|---|---|
| `a10_q230.svg` | circle of radius $R$ (no axes); a sector with central angle 135° shaded; arc mark at the centre labelled `3π/4`; one radius labelled `R = 1 см` |
| `a10_q460.svg` | axes; blue $y=x^2+2x$, navy $y=-x^2+2x$, range −3 … 3 × −3 … 3, formula labels; **no tangent line** |
| `a10_q464.svg` | axes; blue $y=e^x$, range −3 … 2 × −1 … 5; navy dot at $(0;1)$; **no tangent line** |
| `a10_q467.svg` | axes; blue $y=e^x$, navy $y=e^{-x}$, range −3 … 3 × −1 … 5; **no tangents, no angle mark** |
| `a10_q479.svg` | axes; blue $y=\frac4x$, $x>0$, range −1 … 6 × −1 … 9 (**stretched**); navy dot at $(1;4)$ labelled `(1; 4)`; **no tangent** |
| `a10_q516.svg` | axes; blue $y=x^2$, range −2 … 3 × −1 … 4; navy dot labelled `A(2; 0,5)`; nothing else |
| `a10_q520.svg` | a square sheet with side `a`; in each corner a small square with side `x` shaded; dashed fold lines between the cut-outs |
| `a10_q521.svg` | isosceles triangle $ABC$ (base $AC$ at the bottom); a square of side `a` standing on $AC$, centred; altitude $BD$ (dashed), meeting the top side of the square at $K$; label `BK = x` and `a`; letters A, B, C, D, K |
| `a10_q522.svg` | axes; blue $y=3-x^2$, range −2.5 … 2.5 × −1 … 4; a navy rectangle with base on $Ox$ from $x=-0{,}6$ to $x=0{,}6$ and top corners on the parabola (a general one, not the answer) |
| `a10_q523.svg` | cross-section of a trough: isosceles trapezoid open at the top, three equal sides (bottom and two walls) each labelled `a`; the inner angle between the bottom and a wall (about 110°) marked `α` |
| `a10_q535.svg` | a box (cuboid) in simple perspective with a square base: base edges labelled `x`, height labelled `h` |
| `a10_q539.svg` | a semicircle of radius `R` on a horizontal diameter, centre `O`; a rectangle with its base on the diameter (symmetric about $O$, width about 1.2R) and top corners on the arc |
| `a10_q540.svg` | a rectangular block on a horizontal line; an arrow from the block up-right at angle `α` (about 25°) to the horizontal, labelled `F`; the angle marked `α` |

---

## F. Reference graphs and unit circles — 14 files (nothing highlighted)

| File | Draw | Range |
|---|---|---|
| `a10_q347.svg` | unit circle (navy, width 3) with axes, ticks `1` and `−1` on both axes; blue vertical line $x=\frac{\sqrt3}{2}$, labelled `x = √3/2` | −1.5 … 1.5 both |
| `a10_q348.svg` | same circle; blue line $x=-\frac{\sqrt2}{2}$, label `x = −√2/2` | same |
| `a10_q350.svg` | same circle; blue line $y=\frac{\sqrt2}{2}$, label `y = √2/2` | same |
| `a10_q351.svg` | same circle; blue line $y=-\frac{\sqrt3}{2}$, label `y = −√3/2` | same |
| `a10_q381.svg` | blue $y=\cos x$ | 0 … 4π (labels every π/2), −1.5 … 1.5 |
| `a10_q382.svg` | blue $y=\cos x$ | −π … π (labels every π/2), −1.5 … 1.5 |
| `a10_q387.svg` | blue $y=\cos x$ | 0 … 2π (grid π/4, labels every π/2), −1.5 … 1.5, grid 0.5 |
| `a10_q388.svg` | blue $y=\sin x$ | 0 … 2π (grid π/4, labels every π/2), −1.5 … 1.5, grid 0.5 |
| `a10_q395.svg` | blue $y=\operatorname{tg}x$ with asymptotes $x=-\frac\pi2,\frac\pi2,\frac{3\pi}2$ | −π/2 … 3π/2 (labels every π/2, also ticks `2` and `3` on the x axis), −4 … 4 |
| `a10_q400.svg` | blue $y=\operatorname{tg}x$, asymptotes $x=\pm\frac\pi2$ | −π/2 … π/2 (grid π/12, labels every π/6), −4 … 4 |
| `a10_q402.svg` | blue $y=\arcsin x$ | −1.5 … 1.5 (grid 0.25), y −π/2 … π/2 with labels `−π/2`, `π/2` |
| `a10_q403.svg` | blue $y=\arccos x$ | −1.5 … 1.5 (grid 0.25), y 0 … π with labels `π/2`, `π` |
| `a10_q404.svg` | blue $y=\operatorname{arctg}x$, dashed asymptotes $y=\pm\frac\pi2$ | −5 … 5, y labels `−π/2`, `π/2` |
| `a10_q409.svg` | blue $y=\operatorname{tg}x$ with asymptotes $x=-\frac{3\pi}2,-\frac\pi2,\frac\pi2$ | −3π/2 … π/2 (labels every π/2), −4 … 4 |

(Q389 and Q394 reuse `a10_q388.svg`; no separate files.)

---

## Checklist before you send

- 100 files: 22 (A) + 21 (B) + 10 (C) + 20 (D) + 13 (E) + 14 (F) → names exactly as in the tables.
- No intersection, root, extremum or answer is marked anywhere except the data points listed in section C and the dots named in D/E.
- Four-panel figures carry no formula labels and nothing that says which panel is right.
- Separate paths for every branch; nothing crosses an asymptote.
- Every SVG is valid on its own and shows a white background when opened in a browser.
