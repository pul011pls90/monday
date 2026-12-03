# Audit: «Алгебра и начала анализа 10–11» (Алимов и др.), 600 questions — notes for integration

Every answer key in `alimov_algebra_10_11_curated_600.md` was re-solved: by hand, and with sympy for roots, extrema, root counts and integrals.
**All 600 keys are correct.** 6 questions need a change in wording or type before import (§1); 1 is a duplicate.
Figures: 100 SVG files for 103 questions (Q385, Q389, Q394 reuse a figure), drawn by Antigravity from `alimov_algebra_10_11_visuals_brief.md` (§3).

## 1. Fix before import

| Question | Problem | Fix |
|---|---|---|
| **Q138** | Same question as Q030 (compare $(\frac{1}{9})^{\pi}$ and $(\frac{1}{9})^{3{,}14}$). | Drop Q138, or replace it with e.g. compare $\left(\frac{2}{3}\right)^{\sqrt{3}}$ and $\left(\frac{2}{3}\right)^{1{,}7}$ (key: first is smaller). |
| **Q461**, **Q472** | «Найдите угол между касательной … и осью $Ox$», key $-\frac{\pi}{3}$ / $-\frac{\pi}{4}$. A student will answer $\frac{2\pi}{3}$ or $\frac{\pi}{3}$ (a geometric angle is never negative). | Ask «Найдите угол $\alpha$ $\left(-\frac{\pi}{2} < \alpha < \frac{\pi}{2}\right)$, для которого $\operatorname{tg}\alpha$ равен угловому коэффициенту касательной…». Same keys. |
| **Q057** | $y = x^{\frac{5}{7}}$ is defined only for $x \ge 0$ (the book's convention), but students who treat it as $\sqrt[7]{x^5}$ will add $(-1;\ -1)$. | Add «(при $x \ge 0$)» to the question. |
| **Q071** | $(x^2 - x - 1)^{x^2 - 1} = 1$: the key $-1;\ 1;\ 2$ includes $x = 1$, where the base is $-1$. Many schools require base $> 0$ in such equations and then the key is $-1;\ 2$. | Add «(основание может быть отрицательным, показатель целый)» to the question, or drop it. |
| **Q578** | «Фигура, ограниченная параболами $y = 4 - x^2$, $y = (x - 2)^2$ и осью $Ox$» describes two different regions (key 8 needs the larger one). | Use figure `a10_q578.svg` and ask «Найдите площадь фигуры, закрашенной на рисунке». |
| **Q258**, **Q294** | Type `proof`: the site cannot check a proof. | Turn into choice: Q258 «Упростите $\operatorname{tg}^2\alpha - \sin^2\alpha$» → $\operatorname{tg}^2\alpha\sin^2\alpha$; Q294 «Упростите $\frac{\sin\alpha + \sin 3\alpha}{\cos\alpha + \cos 3\alpha}$» → $\operatorname{tg} 2\alpha$. |

Checked and fine, but worth a note in the explanation:
- Q085: at $x = 6$ both sides equal ($3 = 1 + 2$), which is why 6 is excluded.
- Q336: key $\frac{3\pi}{8} + \frac{\pi n}{2}$ is the same set as $-\frac{\pi}{8} + \frac{\pi n}{2}$.
- Q337: the series $\frac{\pi}{2} + \pi n$ from $\cos x = 0$ is already inside $\frac{\pi}{6} + \frac{\pi n}{3}$.
- Q325, Q338: a root of the other factor is dropped because $\operatorname{tg} x$ is undefined there. Say so.
- Q591: exact value $6928{,}005\ldots$; accept `6928`.

## 2. Answer types (site has `choice`, `number`, `written`)

| In the file | Count | How to import |
|---|---:|---|
| `choice` | 59 | The file gives **no options** (only Q430, Q437, Q476, Q497 list variants). Build them: comparisons → `>`, `<`, `=` (3 options); yes/no → «Да» / «Нет»; quarter → I–IV; parity → чётная / нечётная / ни та ни другая; increase/decrease → 2 options. |
| `number` | 233 | `number` when the key is one value; accepted forms joined with `\|` (Q036 `81/2\|40.5`, Q044 `251/48`, Q014 `6+4√3` → choice, since the site parses numbers only). Keys with several roots (Q017, Q071, Q075, Q433, Q435, Q438, Q443 …) or «Нет корней» (Q065) → `choice`. |
| `expr` | 306 | Single number → `number`; root series, intervals, expressions, function formulas → `choice` with 3 typical-mistake options (lost series, wrong sign, $\pi n$ vs $2\pi n$, closed vs open end, root outside the domain kept, $\ln$ base forgotten in derivatives). |
| `proof` | 2 | see §1 |

Option order for new choice items: numbers ascending; otherwise a fixed-seed shuffle so the key spreads over А–Г.

## 3. Figures (100 files, 103 questions) — names `a10_qNNN.svg`

The file tags 123 questions `visual`, but its notes describe **solution drawings** (marked intersections, highlighted arcs, tangent lines with equations). On the site the figure is shown with the question, so those would give the answer away. Plan:

| Kind | Questions | Change to the question |
|---|---|---|
| **A. Which graph? (4 panels А–Г)** — 22 | 55, 56, 64, 96, 97, 98, 101, 109, 145, 146, 147, 181, 183, 216, 217, 484, 502, 503, 504, 505, 507, 508 | «Постройте график…» / «Исследуйте функцию для построения графика…» → «Какой из рисунков изображает график функции …?», options «Рисунок А» … «Рисунок Г». Keys in the table below. The domain/monotonicity parts of the original become a separate choice question only where they add something (Q056, Q503, Q504, Q505, Q507, Q508 → keep the extrema part as its own item). |
| **B. Solve with graphs** (both graphs, intersections NOT marked) — 22 | 53, 76, 84, 87, 107, 125, 129, 142, 182, 206, 384, 385, 391, 392, 393, 397, 398, 399, 401, 410, 412, 413 | none |
| **C. The figure is the data** — 10 | 423, 425, 430, 465, 476, 490, 501, 506, 511, 537 | none (text already says «на рисунке») |
| **D. Area of a shaded region** — 20 | 556–561, 574–584, 596, 598, 599 | Q578: see §1 |
| **E. Diagram for a word/geometry problem** (no answer drawn) — 13 | 230, 460, 464, 467, 479, 516, 520, 521, 522, 523, 535, 539, 540 | none |
| **F. Reference graph / unit circle** (plain, nothing highlighted) — 16 | 347, 348, 350, 351, 381, 382, 387, 388, 389, 394, 395, 400, 402, 403, 404, 409 | Q409: «Постройте схематически…» → «По графику найдите…» |

**No figure** (the drawing would be the answer, or adds nothing): 231–234, 236, 243–246, 249, 263, 285, 286, 349, 352, 353, 365, 379, 526, 600.

Keys for the 4-panel questions (the brief says what each panel shows):

| Q | Key | Q | Key | Q | Key |
|---|---|---|---|---|---|
| 055 | А | 145 | В | 484 | А |
| 056 | Б | 146 | Б | 502 | В |
| 064 | Г | 147 | А | 503 | Г |
| 096 | В | 181 | Г | 504 | Б |
| 097 | Б | 183 | А | 505 | А |
| 098 | А | 216 | В | 507 | В |
| 101 | Г | 217 | Г | 508 | Б |
| 109 | Б | | | | |

Q476 keeps its own lettering а–г (matching question; keys as in the file).

## 4. Pack

- New pack `alimov_alg10_11_2007`, ids `a10_q001` … `a10_q600`, language ru, `"bank": false` like «Алгебра 8», in the same «Школа» section: exam code e.g. `ALG10` («Алгебра 10–11»), wired the way ALG8 is.
- `difficulty` = `lvl`. `source` = `{"book": "Алимов и др., Алгебра и начала анализа 10–11 (2007)", "where": "§N, №…"}` (the file's `[§…, №…]` tag).
- Text: Alimov's tasks are bare exercises («Вычислите…», «Решите уравнение…») and stay as they are. Restate the few word problems in our own words with the same numbers: Q229, Q230, Q445, Q474, Q517, Q520–Q523, Q534, Q535, Q538–Q540, Q585, Q586, Q591, Q592.
- `explanation`: a short worked solution for every question (the file has only answers).
- `skill` (existing master-map codes):

| Chapter | Questions | skill |
|---|---|---|
| I | 001–050 | `radicals`, `powers_frac`, `series_sum` (Q010–Q015, Q036), `limits` (Q011, Q015) |
| II | 051–100 | `power_fn`, `fn_inverse` (Q058–Q064, Q088, Q089), `radical_eq`, `inequalities` |
| III | 101–155 | `exp_fn`, `exp_eq`, `systems_nl` (Q132–Q137) |
| IV | 156–225 | `log_def`, `log_props`, `log_fn`, `log_eq`, `log_ineq` |
| V | 226–300 | `radians`, `trig_values`, `trig_identities` |
| VI | 301–365 | `arc_fn` (Q301–Q303, Q307, Q309–Q312, Q320–Q322, Q327, Q328, Q354, Q361), `trig_eq` |
| VII | 366–415 | `fn_props`, `arc_fn` (Q402–Q407) |
| VIII | 416–480 | `derivative`, `tangent` (Q459–Q480 tangent items) |
| IX | 481–540 | `extrema`, `word_problems` (optimisation) |
| X | 541–600 | no integral code in the master map yet: add `antiderivative` and `integral` (or reuse `derivative`), decide before import |

- Collections: 20 thematic tests of ~30 questions, two per chapter (e.g. «Корни и степени», «Прогрессии и иррациональные выражения», «Степенная функция», «Иррациональные уравнения и неравенства», «Показательные уравнения», «Показательные неравенства и системы», «Логарифмы: вычисления», «Логарифмические уравнения и неравенства», «Тригонометрические тождества», «Формулы сложения и приведения», «Простейшие тригонометрические уравнения», «Тригонометрические уравнения и неравенства», «Свойства тригонометрических функций», «Графики тригонометрических функций», «Производная», «Касательная», «Монотонность и экстремумы», «Наибольшее и наименьшее значения», «Первообразная», «Интеграл и площадь»), each with a «Темы: …» description.
