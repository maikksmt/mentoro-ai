---
type: example
record: new
categories: Haushalt & Alltag
tools: ChatGPT; Claude
sources_checked: 2026-12-29
---
@@ de
title: Ein Rezept mit KI auf mehr Personen umrechnen
slug: rezept-mit-ki-auf-mehr-personen-umrechnen

@@ de intro
Dein Rezept ist für vier Personen gedacht, es kommen aber sechs. In diesem Beispiel rechnet eine KI die Mengen um und zeigt den Rechenweg, damit du jede Zahl in einer Minute nachprüfen kannst.

@@ de body
### Ausgangssituation
Du möchtest eine Linsensuppe kochen. Das Rezept nennt Mengen für vier Personen, am Tisch sitzen sechs. Rezept und Mengen sind für dieses Beispiel erfunden.

### Ziel
Eine Zutatenliste für sechs Personen, bei der du siehst, wie jede Menge entstanden ist. Gut ist sie, wenn alle Zutaten vorkommen und jede Menge mit demselben Faktor berechnet wurde.

### Was du brauchst
- das Rezept als Text oder Foto
- einen Chat-Assistenten wie [ChatGPT](/de/catalog/chatgpt/) oder [Claude](/de/catalog/claude/)

Claude liest Bilder in den Formaten [JPEG, PNG, GIF und WebP](https://support.claude.com/en/articles/8241126-uploading-files-to-claude) (Stand Dezember 2026).

### So gehst du vor
1. Rechne den Faktor selbst aus: gewünschte Personen geteilt durch Personen im Rezept. Hier sind das 6 geteilt durch 4, also 1,5.
2. Gib den Auftrag unten zusammen mit deinem Rezept ein.
3. Vergleiche den Faktor in der Antwort mit deinem.
4. Prüfe die Mengen wie unten beschrieben.

### Beispieleingabe
```
Rechne dieses Rezept von 4 auf 6 Personen um.
Nenne zuerst den Faktor. Gib dann eine Tabelle aus: Zutat, Menge für 4, Rechnung, Menge für 6.
Runde nicht. Ändere keine Zutat und ergänze nichts.
Rechne Kochzeiten nicht um. Nenne sie getrennt mit einem Hinweis.

400 g rote Linsen
2 Zwiebeln
800 ml Gemüsebrühe
3 EL Öl
1 TL Kreuzkümmel
Kochzeit: 20 Minuten
```

### Beispielhaftes Ergebnis
Die Tabelle zeigt, wie eine richtige Antwort aussieht. Sie stammt nicht aus einem Test.

Faktor: 6 ÷ 4 = 1,5

| Zutat | Für 4 | Rechnung | Für 6 |
|---|---|---|---|
| Rote Linsen | 400 g | 400 × 1,5 | 600 g |
| Zwiebeln | 2 | 2 × 1,5 | 3 |
| Gemüsebrühe | 800 ml | 800 × 1,5 | 1.200 ml |
| Öl | 3 EL | 3 × 1,5 | 4,5 EL |
| Kreuzkümmel | 1 TL | 1 × 1,5 | 1,5 TL |

Kochzeit: 20 Minuten im Rezept. Sie steigt nicht im selben Verhältnis.

### Prüfung und Grenzen
- **Rückwärts rechnen:** Teile zwei Mengen aus der Antwort durch 1,5. Du musst wieder beim Rezept landen: 600 g geteilt durch 1,5 sind 400 g.
- **Zählen:** Fünf Zutaten hinein, fünf Zutaten heraus.
- **Kochzeit:** Nimm sie nicht mal 1,5. Eine größere Menge braucht oft etwas länger zum Aufkochen. Probiere, ob die Linsen weich sind.
- **Gewürze und Salz:** Beginne mit weniger und schmecke ab.
- **Backen:** Für Kuchen reicht die Umrechnung nicht, weil auch die Form größer werden muss.
- **Allergien:** Verlass dich nicht auf die KI, sondern auf die Angaben auf der Verpackung.

### Selbst ausprobieren
Nimm ein Rezept, das du gut kennst, und rechne es auf zwei Personen herunter. Der Faktor ist dann kleiner als 1, und Fehler fallen dir sofort auf.

@@ en
title: Scale a Recipe Up for More People with AI
slug: scale-a-recipe-for-more-people-with-ai

@@ en intro
Your recipe serves four, but six people are coming. In this example, AI scales the quantities and shows its working, so that you can check every figure within a minute.

@@ en body
### Starting point
You want to cook lentil soup. The recipe gives quantities for four people, and there will be six at the table. The recipe and its quantities are invented for this example.

### Goal
A list of ingredients for six people that shows how each quantity was worked out. It is a good list if every ingredient is there and each quantity was calculated with the same factor.

### What you need
- the recipe as text or as a photo
- a chat assistant such as [ChatGPT](/en/catalog/chatgpt/) or [Claude](/en/catalog/claude/)

Claude reads images in the formats [JPEG, PNG, GIF and WebP](https://support.claude.com/en/articles/8241126-uploading-files-to-claude) (as of December 2026).

### How to do it
1. Work out the factor yourself: the number of people you want to serve divided by the number in the recipe. Here that is 6 divided by 4, so 1.5.
2. Enter the request below together with your recipe.
3. Compare the factor in the answer with yours.
4. Check the quantities as described below.

### Example input
```
Scale this recipe from 4 to 6 people.
State the factor first. Then give me a table: ingredient, quantity for 4, calculation, quantity for 6.
Do not round. Do not change any ingredient and do not add anything.
Do not scale cooking times. List them separately with a note.

400 g red lentils
2 onions
800 ml vegetable stock
3 tbsp oil
1 tsp cumin
Cooking time: 20 minutes
```

### Illustrative result
The table shows what a correct answer looks like. It does not come from a test.

Factor: 6 ÷ 4 = 1.5

| Ingredient | For 4 | Calculation | For 6 |
|---|---|---|---|
| Red lentils | 400 g | 400 × 1.5 | 600 g |
| Onions | 2 | 2 × 1.5 | 3 |
| Vegetable stock | 800 ml | 800 × 1.5 | 1,200 ml |
| Oil | 3 tbsp | 3 × 1.5 | 4.5 tbsp |
| Cumin | 1 tsp | 1 × 1.5 | 1.5 tsp |

Cooking time: 20 minutes in the recipe. It does not grow at the same rate.

### Check and limits
- **Calculate backwards:** Divide two quantities from the answer by 1.5. You have to arrive at the recipe again: 600 g divided by 1.5 is 400 g.
- **Count:** Five ingredients in, five ingredients out.
- **Cooking time:** Do not multiply it by 1.5. A larger quantity often takes a little longer to come to the boil. Taste whether the lentils are soft.
- **Spices and salt:** Start with less and season to taste.
- **Baking:** For cakes, scaling is not enough, because the tin has to be larger too.
- **Allergies:** Do not rely on the AI, but on the information on the packaging.

### Try it yourself
Take a recipe you know well and scale it down to two people. The factor is then smaller than 1, and you will notice mistakes at once.
