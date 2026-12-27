// Reusable text blocks. `text` goes into the prompt and exists per prompt
// language; `label` is the name in the interface. Every block names the field
// it is added to and is shown in full before it is inserted.

import { gettext } from './i18n.js';

export const BLOCKS = [
    {
        key: 'askFirst', field: 'approach', label: () => gettext('Ask before starting'),
        text: {
            en: 'If important information is missing, ask me up to three specific questions before you start.',
            de: 'Wenn wichtige Angaben fehlen, stelle mir bis zu drei konkrete Fragen, bevor du beginnst.',
        },
    },
    {
        key: 'assumptions', field: 'uncertainty', label: () => gettext('Mark assumptions'),
        text: {
            en: 'Mark assumptions as such. If you do not know something, say so instead of guessing.',
            de: 'Kennzeichne Annahmen als solche. Wenn du etwas nicht weißt, sage es, statt zu raten.',
        },
    },
    {
        key: 'short', field: 'length', label: () => gettext('Keep it short'),
        text: {
            en: 'As short as possible, without introduction and summary',
            de: 'So kurz wie möglich, ohne Einleitung und Zusammenfassung',
        },
    },
    {
        key: 'noInvention', field: 'constraints', label: () => gettext('Do not invent facts'),
        text: {
            en: 'Do not add names, figures, dates or quotations that I have not given. Put [missing: …] in their place.',
            de: 'Ergänze keine Namen, Zahlen, Termine oder Zitate, die ich nicht genannt habe. Setze stattdessen [fehlt: …].',
        },
    },
    {
        key: 'listChanges', field: 'result', label: () => gettext('List the changes'),
        text: {
            en: 'First the revised text, then a short list of the most important changes with reasons.',
            de: 'Zuerst der überarbeitete Text, danach eine kurze Liste der wichtigsten Änderungen mit Begründung.',
        },
    },
    {
        key: 'oneStep', field: 'method', label: () => gettext('Explain in small steps'),
        text: {
            en: 'Explain one idea at a time and use a concrete example before the general rule.',
            de: 'Erkläre jeweils nur einen Gedanken und nenne ein konkretes Beispiel vor der allgemeinen Regel.',
        },
    },
    {
        key: 'checkUnderstanding', field: 'exercises', label: () => gettext('Check understanding'),
        text: {
            en: 'Ask me one question after each section and wait for my answer',
            de: 'Stelle mir nach jedem Abschnitt eine Frage und warte auf meine Antwort',
        },
    },
    {
        key: 'primarySources', field: 'sources', label: () => gettext('Prefer primary sources'),
        text: {
            en: 'Prefer primary sources such as official statistics, laws and original studies. Give title, publisher, date and address for each source.',
            de: 'Bevorzuge Primärquellen wie amtliche Statistiken, Gesetze und Originalstudien. Nenne zu jeder Quelle Titel, Herausgeber, Datum und Adresse.',
        },
    },
    {
        key: 'factsAndAssumptions', field: 'uncertainty', label: () => gettext('Separate facts and assumptions'),
        text: {
            en: 'Separate confirmed facts, contradicting statements and your own conclusions.',
            de: 'Trenne belegte Fakten, widersprüchliche Angaben und eigene Schlussfolgerungen.',
        },
    },
    {
        key: 'noAccess', field: 'uncertainty', label: () => gettext('No sources from memory'),
        text: {
            en: 'If you cannot search the web or open a source, say so and do not name sources from memory.',
            de: 'Wenn du nicht im Web suchen oder eine Quelle nicht öffnen kannst, sage das und nenne keine Quellen aus dem Gedächtnis.',
        },
    },
    {
        key: 'onlyMaterial', field: 'constraints', label: () => gettext('Use only the material'),
        text: {
            en: 'Use only the material provided. Say so if it does not answer a question.',
            de: 'Verwende ausschließlich das bereitgestellte Material. Sage es, wenn es eine Frage nicht beantwortet.',
        },
    },
    {
        key: 'quoteEvidence', field: 'sources', label: () => gettext('Show the evidence'),
        text: {
            en: 'Add the passage of the material that supports each key statement.',
            de: 'Gib zu jeder Kernaussage die Stelle im Material an, die sie belegt.',
        },
    },
    {
        key: 'differentDirections', field: 'variety', label: () => gettext('Different directions'),
        text: {
            en: 'Suggestions that differ in their basic idea, not only in wording',
            de: 'Vorschläge, die sich in der Grundidee unterscheiden, nicht nur in der Formulierung',
        },
    },
    {
        key: 'checkClaims', field: 'quality', label: () => gettext('Check advertising claims'),
        text: {
            en: 'List every claim that needs proof before publication.',
            de: 'Liste jede Werbeaussage auf, die vor der Veröffentlichung belegt werden muss.',
        },
    },
    {
        key: 'smallChange', field: 'constraints', label: () => gettext('Smallest possible change'),
        text: {
            en: 'Change only what the task requires and follow the style of the existing code.',
            de: 'Ändere nur, was die Aufgabe erfordert, und halte dich an den Stil des vorhandenen Codes.',
        },
    },
    {
        key: 'explainCause', field: 'result', label: () => gettext('Explain the cause'),
        text: {
            en: 'Explain the cause in a few sentences before you show the change.',
            de: 'Erkläre die Ursache in wenigen Sätzen, bevor du die Änderung zeigst.',
        },
    },
    {
        key: 'runTests', field: 'tests', label: () => gettext('Run tests and report'),
        text: {
            en: 'Run the relevant tests and report the actual result. If a test cannot be run, say why.',
            de: 'Führe die betroffenen Tests aus und berichte das tatsächliche Ergebnis. Wenn ein Test nicht ausführbar ist, nenne den Grund.',
        },
    },
    {
        key: 'noMerge', field: 'forbidden', label: () => gettext('No merge, no deployment'),
        text: { en: 'No merge\nNo deployment\nNo new packages', de: 'Kein Merge\nKein Deployment\nKeine neuen Pakete' },
    },
    {
        key: 'askBeforeDestructive', field: 'forbidden', label: () => gettext('Ask before deleting'),
        text: {
            en: 'Do not delete or overwrite data without asking first',
            de: 'Keine Daten löschen oder überschreiben, ohne vorher zu fragen',
        },
    },
    {
        key: 'finalReport', field: 'artifacts', label: () => gettext('Final report'),
        text: {
            en: 'Report with changed files, test results and open points',
            de: 'Bericht mit geänderten Dateien, Testergebnissen und offenen Punkten',
        },
    },
    {
        key: 'onlyData', field: 'result', label: () => gettext('Only the data'),
        text: {
            en: 'Return only the data, without introduction, explanation or code fence.',
            de: 'Gib nur die Daten aus, ohne Einleitung, Erklärung oder Codeblock-Markierung.',
        },
    },
    {
        key: 'nullForMissing', field: 'uncertainty', label: () => gettext('Leave missing values empty'),
        text: {
            en: 'Use null for missing or unreadable values. Never guess a value.',
            de: 'Verwende null für fehlende oder unlesbare Werte. Rate niemals einen Wert.',
        },
    },
    {
        key: 'privacy', field: 'constraints', label: () => gettext('Protect personal data'),
        text: {
            en: 'Replace names, addresses and other personal data with placeholders such as [person A].',
            de: 'Ersetze Namen, Adressen und andere personenbezogene Daten durch Platzhalter wie [Person A].',
        },
    },
    {
        key: 'selfCheck', field: 'quality', label: () => gettext('Check before answering'),
        text: {
            en: 'Compare the result with my requirements before you answer and name every one that is not met.',
            de: 'Vergleiche das Ergebnis vor der Antwort mit meinen Vorgaben und nenne jede, die nicht erfüllt ist.',
        },
    },
    {
        key: 'exactText', field: 'constraints', label: () => gettext('Exact text in the picture'),
        text: {
            en: 'The picture contains exactly this text: "…"',
            de: 'Das Bild enthält genau diesen Text: „…“',
        },
    },
    {
        key: 'editOnly', field: 'keep', label: () => gettext('Change only one part'),
        text: {
            en: 'Everything else in the picture stays exactly as it is',
            de: 'Alles andere im Bild bleibt genau so, wie es ist',
        },
    },
];

export const BLOCK_BY_KEY = Object.fromEntries(BLOCKS.map((block) => [block.key, block]));

/** Blocks for a profile: its `own`, and `more` that fit one of the fields. */
export function blocksFor(profile, fieldKeys) {
    const own = profile.blocks.map((key) => BLOCK_BY_KEY[key]);
    const offered = new Set(fieldKeys);
    return { own, more: BLOCKS.filter((block) => !own.includes(block) && offered.has(block.field)) };
}
