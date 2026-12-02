# Audit: «Алгебра 8» (Merzlyak), 300 questions — notes for integration

Every answer key in `merzlyak_algebra_8_curated_300.md` was solved again by hand: **297 correct, 2 wrong, 1 ambiguous.**
Figures are drawn by Gemini from `merzlyak_algebra_8_visuals_brief.md`.

## 1. Fix before import

| Question | Problem | Fix |
|---|---|---|
| **Q185** | Key says $\pi < 3{,}(14)$. But $3{,}(14) = 3{,}141414\ldots$ and $\pi = 3{,}14159\ldots$, so $\pi > 3{,}(14)$. | Key: $\pi > 3{,}(14)$ |
| **Q222** | Key order is $8{,}2;\ \sqrt{65};\ 8;\ \sqrt{62};\ 7{,}9$. But $7{,}9^2 = 62{,}41 > 62$, so $7{,}9 > \sqrt{62}$. | Key: $8{,}2;\ \sqrt{65};\ 8;\ 7{,}9;\ \sqrt{62}$ |
| **Q143** | «Сколько рабочих нужно **пригласить**…» reads as "how many more" (14), but the key is the total (21). | Ask «Сколько всего рабочих понадобится…» (key 21) |

## 2. Answer types (the site has `choice`, `number`, `written`; the file uses `expr` too)

| In the file | Count | How to import |
|---|---:|---|
| `choice` | 74 | as is. Q092 has only 2 options (Да / Нет): keep it, or merge into a 4-option question |
| `number` | 91 | as is; `correct` = every accepted form joined with `\|`, e.g. Q004 `-4.2\|-21/5`, Q118 `27/8\|3.375` |
| `expr` | 135 | no free-form algebra input on the site, so: (a) a single number (Q027 $-\frac{3}{2}$, Q082 → split, Q201 3 …) → `number`; (b) several roots, sets, expressions, comparisons → `choice` with 3 plausible wrong options (typical mistakes: lost root, sign error, root outside the domain not excluded) |

Option order for new `choice` items: numbers in increasing order, otherwise shuffled with a fixed seed so the correct letter is spread over А–Г.

## 3. Questions with figures (11)

| Question | Figure | Change to the question |
|---|---|---|
| Q046 | `m8_q046.svg` (4 panels) | options become «Рисунок А» … «Рисунок Г»; key В |
| Q140 | `m8_q140.svg` (4 panels) | options «Рисунок А» … «Рисунок Г»; key А |
| Q153 | `m8_q153.svg` | `choice`: $(2; 2)$ и $(-2; -2)$ + 3 wrong |
| Q154 | `m8_q154.svg` | `number`: 2 |
| Q155, Q156, Q157 | `m8_q155/156/157.svg` | `choice` (two roots / «корней нет») |
| Q160 | `m8_q160.svg` (4 panels) | reword to «Какой из рисунков изображает график функции $y = \frac{9x - 18}{x^2 - 2x}$?»; options «Рисунок А» … «Рисунок Г»; key Б |
| Q168 | `m8_q168.svg` | `choice`: $-1;\ 3$ + 3 wrong |
| Q215 | `m8_q215.svg` (4 panels) | options «Рисунок А» … «Рисунок Г»; key В |
| Q227 | `m8_q227.svg` | `number`: 4 |

Put the SVG files in `monday/data/packs/<pack_id>/figures/` and set `"image": "m8_qNNN.svg"`.

## 4. Pack

- New pack, e.g. `merzlyak_alg8_2022` (exam: the site's grade-8 / school algebra track; check the exam code in `monday/taxonomy.py` before writing). Question ids `m8_q001` … `m8_q300`.
- `skill`: master-map codes from `MASTER` in `monday/taxonomy.py` (rational_expr, rational_eq, powers_int, sci_notation, power_fn, radicals, radical_eq, quadratic, vieta-type items → quadratic, word_problems, …).
- `difficulty`: `lvl` 1 / 2 / 3 as in the file.
- `explanation`: a short worked solution for each question (the file has only answers).
- Word problems (Q013, Q107, Q108, Q137, Q142–Q144, Q254–Q257, Q275–Q278, Q297–Q300): restate in our own words with the same numbers. Exercises that are bare equations or expressions stay as they are. `source` = `{"book": "Мерзляк и др., Алгебра 8 (2022)", "where": "…"}`.
- Collections: one thematic test per topic (12 topics), «Темы: …» description per the add-test-pack rules.
