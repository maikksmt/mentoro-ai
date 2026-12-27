// Every field of the editor.
//
//   heading  title of the section in the finished prompt, per prompt language
//   label    name of the input, in the language of the interface
//   kind     line: one line · text: free text · list: one entry per line
//   within   the value becomes one line of another section ("Format: table")
//   group    where the editor shows the field
//   api      in an API prompt: "system" or "user" message
//
// The order of this list is the order of the sections in the prompt.

import { gettext } from './i18n.js';

export const GROUPS = [
    { key: 'task', label: () => gettext('Task') },
    { key: 'details', label: () => gettext('Details') },
    { key: 'style', label: () => gettext('Audience and style') },
    { key: 'environment', label: () => gettext('Working environment') },
    { key: 'approach', label: () => gettext('Approach') },
    { key: 'limits', label: () => gettext('Limits') },
    { key: 'output', label: () => gettext('Result') },
    { key: 'quality', label: () => gettext('Quality and acceptance') },
];

export const FIELDS = [
    {
        key: 'base', kind: 'text', group: 'task', api: 'user', bare: true,
        heading: { en: 'Instructions', de: 'Anweisungen' },
        label: () => gettext('Working version'),
    },
    {
        key: 'role', kind: 'line', group: 'style', api: 'system',
        heading: { en: 'Role', de: 'Rolle' },
        label: () => gettext('Role or perspective'),
        help: () => gettext('Only if a point of view helps. A title alone adds no knowledge.'),
        example: () => gettext('You review texts for readers without prior knowledge.'),
    },
    {
        key: 'task', kind: 'text', group: 'task', api: 'user',
        heading: { en: 'Task', de: 'Aufgabe' },
        label: () => gettext('Task and goal'),
        help: () => gettext('What should the AI do, and how do you recognise that it is done?'),
        example: () => gettext('Plan a weekly menu for two people that needs one shopping trip.'),
    },
    {
        key: 'context', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'Context', de: 'Kontext' },
        label: () => gettext('Context'),
        help: () => gettext('What the AI cannot know: situation, reason, earlier decisions.'),
        example: () => gettext('We both work full time and cook in the evening.'),
    },
    {
        key: 'priorKnowledge', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'Prior knowledge', de: 'Vorwissen' },
        label: () => gettext('Prior knowledge'),
        example: () => gettext('I know basic arithmetic, but no probability theory.'),
    },
    {
        key: 'period', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Period', de: 'Zeitraum' },
        label: () => gettext('Period'),
        example: () => gettext('2020 until today'),
    },
    {
        key: 'region', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Region and language area', de: 'Region und Sprachraum' },
        label: () => gettext('Region and language area'),
        example: () => gettext('Germany, sources in German and English'),
    },
    {
        key: 'stack', kind: 'line', group: 'environment', api: 'user',
        heading: { en: 'Technical environment', de: 'Technische Umgebung' },
        label: () => gettext('Language, framework, versions'),
        example: () => gettext('Python 3.12, Django 5.2, PostgreSQL 15'),
    },
    {
        key: 'repository', kind: 'text', group: 'environment', api: 'user',
        heading: { en: 'Repository and working directory', de: 'Repository und Arbeitsverzeichnis' },
        label: () => gettext('Repository, branch, directory'),
        example: () => gettext('Branch feature/export, work in the reports folder'),
    },
    {
        key: 'paths', kind: 'list', group: 'environment', api: 'user',
        heading: { en: 'Relevant files', de: 'Relevante Dateien' },
        label: () => gettext('Relevant files and conventions'),
        help: () => gettext('One per line. Name only files that exist.'),
        example: () => gettext('reports/export.py\nreports/tests/test_export.py'),
    },
    {
        key: 'symptom', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'What goes wrong', de: 'Fehlerbild' },
        label: () => gettext('What goes wrong'),
        help: () => gettext('Error message, steps to reproduce, since when.'),
        example: () => gettext('The export stops after 500 rows without an error message.'),
    },
    {
        key: 'expected', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'Expected behaviour', de: 'Zielverhalten' },
        label: () => gettext('Expected behaviour'),
        example: () => gettext('All rows are exported, whatever their number.'),
    },
    {
        key: 'material', kind: 'text', group: 'details', api: 'user', data: true, wide: true,
        heading: { en: 'Material', de: 'Ausgangsmaterial' },
        label: () => gettext('Source material'),
        help: () => gettext('Text, code or data to work with. It is marked as data in the prompt.'),
        example: () => gettext('Paste the text, code or table here.'),
    },
    {
        key: 'audience', kind: 'line', group: 'style', api: 'system',
        heading: { en: 'Audience', de: 'Zielgruppe' },
        label: () => gettext('Audience'),
        example: () => gettext('Colleagues without technical knowledge'),
    },
    {
        key: 'textType', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Type of text', de: 'Textart' },
        label: () => gettext('Type of text'),
        example: () => gettext('E-mail'),
        choices: {
            en: ['E-mail', 'Letter', 'Report', 'Blog post', 'Speech', 'Social media post'],
            de: ['E-Mail', 'Brief', 'Bericht', 'Blogbeitrag', 'Rede', 'Social-Media-Beitrag'],
        },
    },
    {
        key: 'channel', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Channel', de: 'Kanal' },
        label: () => gettext('Communication channel'),
        example: () => gettext('Newsletter'),
    },
    {
        key: 'callToAction', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'What readers should do', de: 'Handlungsziel' },
        label: () => gettext('What readers should do next'),
        example: () => gettext('Register for the information evening'),
    },
    {
        key: 'tone', kind: 'line', group: 'style', api: 'system',
        heading: { en: 'Tone and style', de: 'Ton und Stil' },
        label: () => gettext('Tone and style'),
        example: () => gettext('Friendly and factual, short sentences'),
        choices: {
            en: ['Factual', 'Friendly and factual', 'Casual', 'Formal', 'Expert language', 'Plain language'],
            de: ['Sachlich', 'Freundlich und sachlich, Du-Form', 'Freundlich und sachlich, Sie-Form', 'Locker',
                'Fachsprachlich', 'Einfache Sprache'],
        },
    },
    {
        key: 'wording', kind: 'text', group: 'style', api: 'system',
        heading: { en: 'Wording', de: 'Wortwahl' },
        label: () => gettext('Wording'),
        help: () => gettext('Terms to use or to avoid.'),
        example: () => gettext('Say "members", not "customers".'),
    },
    {
        key: 'scope', kind: 'line', group: 'limits', api: 'user',
        heading: { en: 'Extent of the changes', de: 'Umfang der Änderungen' },
        label: () => gettext('Extent of the changes'),
        example: () => gettext('Correct spelling and grammar only'),
        choices: {
            en: ['Correct spelling and grammar only', 'Improve wording, keep structure and content', 'Rewrite freely'],
            de: ['Nur Rechtschreibung und Grammatik korrigieren', 'Formulierungen verbessern, Aufbau und Inhalt beibehalten',
                'Frei umschreiben'],
        },
    },
    {
        key: 'keep', kind: 'list', group: 'limits', api: 'user',
        heading: { en: 'What must stay unchanged', de: 'Was unverändert bleiben muss' },
        label: () => gettext('What must stay unchanged'),
        example: () => gettext('Names, figures and quotations'),
    },
    {
        key: 'difficulty', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Level', de: 'Schwierigkeitsgrad' },
        label: () => gettext('Level of difficulty'),
        example: () => gettext('Beginner'),
        choices: { en: ['Beginner', 'Intermediate', 'Advanced'], de: ['Einsteiger', 'Fortgeschritten', 'Experte'] },
    },
    {
        key: 'method', kind: 'text', group: 'approach', api: 'user',
        heading: { en: 'Way of explaining', de: 'Art der Erklärung' },
        label: () => gettext('Way of explaining'),
        example: () => gettext('First an everyday example, then the rule, then an exercise.'),
    },
    {
        key: 'exercises', kind: 'line', group: 'approach', api: 'user',
        heading: { en: 'Comprehension questions', de: 'Verständnisfragen' },
        label: () => gettext('Comprehension questions'),
        example: () => gettext('Three questions at the end, answers only on request'),
    },
    {
        key: 'questions', kind: 'list', group: 'details', api: 'user',
        heading: { en: 'Questions to answer', de: 'Fragestellung' },
        label: () => gettext('Questions to answer'),
        example: () => gettext('Which decisions were made?\nWhat is still open?'),
    },
    {
        key: 'selection', kind: 'list', group: 'details', api: 'user',
        heading: { en: 'Selection criteria', de: 'Auswahlkriterien' },
        label: () => gettext('Selection criteria'),
        example: () => gettext('Only points that affect the budget'),
    },
    {
        key: 'variety', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Number and variety', de: 'Anzahl und Vielfalt' },
        label: () => gettext('Number and variety of suggestions'),
        example: () => gettext('Eight ideas, at least two of them unusual'),
    },
    {
        key: 'evaluation', kind: 'list', group: 'quality', api: 'user',
        heading: { en: 'Evaluation criteria', de: 'Bewertungskriterien' },
        label: () => gettext('Evaluation criteria'),
        example: () => gettext('Costs less than 100 euros\nCan be prepared in one afternoon'),
    },
    {
        key: 'dataSource', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'Data source', de: 'Datenquelle' },
        label: () => gettext('Data source'),
        example: () => gettext('Order confirmations from the e-mail inbox'),
    },
    {
        key: 'schema', kind: 'text', group: 'output', api: 'system', wide: true, literal: true,
        heading: { en: 'Fields and types', de: 'Felder und Typen' },
        label: () => gettext('Fields and types'),
        help: () => gettext('One field per line with name, type and meaning.'),
        example: () => gettext('order_number: string, required\ntotal: number, in euros\ndelivery_date: date (YYYY-MM-DD) or null'),
    },
    {
        key: 'validation', kind: 'list', group: 'quality', api: 'system',
        heading: { en: 'Validation rules', de: 'Validierungsregeln' },
        label: () => gettext('Validation rules'),
        example: () => gettext('total is never negative\norder_number is unique'),
    },
    {
        key: 'composition', kind: 'text', group: 'details', api: 'user',
        heading: { en: 'Composition', de: 'Komposition' },
        label: () => gettext('Composition'),
        example: () => gettext('Cup on the left third, plenty of empty space on the right'),
    },
    {
        key: 'perspective', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Perspective', de: 'Perspektive' },
        label: () => gettext('Perspective'),
        example: () => gettext('Close-up, slightly from above'),
        choices: {
            en: ['Close-up', 'Wide shot', 'From above', 'From below', 'Eye level'],
            de: ['Nahaufnahme', 'Totale', 'Von oben', 'Von unten', 'Auf Augenhöhe'],
        },
    },
    {
        key: 'look', kind: 'text', group: 'style', api: 'user',
        heading: { en: 'Style', de: 'Stil' },
        label: () => gettext('Style'),
        example: () => gettext('Watercolour with visible paper texture'),
        choices: {
            en: ['Photograph', 'Watercolour', 'Flat vector illustration', 'Pencil sketch', '3D render'],
            de: ['Fotografie', 'Aquarell', 'Flache Vektorillustration', 'Bleistiftskizze', '3D-Darstellung'],
        },
    },
    {
        key: 'light', kind: 'line', group: 'style', api: 'user',
        heading: { en: 'Light and colour', de: 'Licht und Farbe' },
        label: () => gettext('Light and colour'),
        example: () => gettext('Soft morning light, warm earth tones'),
    },
    {
        key: 'usage', kind: 'line', group: 'details', api: 'user',
        heading: { en: 'Intended use', de: 'Verwendungszweck' },
        label: () => gettext('Intended use'),
        example: () => gettext('Header image of a blog post'),
    },
    {
        key: 'aspect', kind: 'line', group: 'output', api: 'user',
        heading: { en: 'Format', de: 'Bildformat' },
        label: () => gettext('Image format'),
        help: () => gettext('Many tools set size and aspect ratio outside the prompt.'),
        example: () => gettext('Landscape, 16:9'),
        choices: { en: ['Square', 'Portrait', 'Landscape'], de: ['Quadratisch', 'Hochformat', 'Querformat'] },
    },
    {
        key: 'exclude', kind: 'list', group: 'limits', api: 'user',
        heading: { en: 'Not in the picture', de: 'Nicht im Bild' },
        label: () => gettext('What should not be in the picture'),
        example: () => gettext('Text and logos'),
    },
    {
        key: 'subtasks', kind: 'list', group: 'approach', api: 'user',
        heading: { en: 'Steps and priorities', de: 'Teilaufgaben und Prioritäten' },
        label: () => gettext('Steps and priorities'),
        help: () => gettext('One per line, the most important first.'),
        example: () => gettext('Find the cause\nWrite a failing test\nFix the cause'),
    },
    {
        key: 'approach', kind: 'text', group: 'approach', api: 'system',
        heading: { en: 'Approach', de: 'Vorgehen' },
        label: () => gettext('Approach'),
        example: () => gettext('Ask me first if important information is missing.'),
    },
    {
        key: 'constraints', kind: 'list', group: 'limits', api: 'system',
        heading: { en: 'Requirements and limits', de: 'Rahmenbedingungen' },
        label: () => gettext('Requirements and limits'),
        help: () => gettext('What must be considered, what must not happen? One per line.'),
        example: () => gettext('No nuts\nAt most 30 minutes of cooking per day'),
    },
    {
        key: 'allowed', kind: 'list', group: 'limits', api: 'system',
        heading: { en: 'Allowed actions', de: 'Erlaubte Aktionen' },
        label: () => gettext('Allowed actions'),
        example: () => gettext('Change files in the reports folder\nRun the test suite'),
    },
    {
        key: 'forbidden', kind: 'list', group: 'limits', api: 'system',
        heading: { en: 'Actions that are not allowed', de: 'Ausgeschlossene Aktionen' },
        label: () => gettext('Actions that are not allowed'),
        help: () => gettext('A prompt is a request. Real limits are set in the permissions of the tool.'),
        example: () => gettext('No merge\nNo deployment\nNo new packages'),
    },
    {
        key: 'nonGoals', kind: 'list', group: 'limits', api: 'system',
        heading: { en: 'Not part of the task', de: 'Nicht-Ziele' },
        label: () => gettext('Not part of the task'),
        example: () => gettext('Redesign of the report page'),
    },
    {
        key: 'sources', kind: 'text', group: 'quality', api: 'system',
        heading: { en: 'Sources', de: 'Quellen' },
        label: () => gettext('Sources'),
        example: () => gettext('Prefer primary sources and give title, publisher and date.'),
    },
    {
        key: 'uncertainty', kind: 'text', group: 'quality', api: 'system',
        heading: { en: 'Uncertainty and missing information', de: 'Unsicherheit und fehlende Angaben' },
        label: () => gettext('Uncertainty and missing information'),
        example: () => gettext('Mark assumptions and say what you do not know.'),
    },
    {
        key: 'result', kind: 'text', group: 'output', api: 'system',
        heading: { en: 'Desired result', de: 'Gewünschtes Ergebnis' },
        label: () => gettext('Desired result'),
        help: () => gettext('What should lie in front of you at the end?'),
        example: () => gettext('A table with seven dinners and a shopping list below it.'),
    },
    {
        key: 'answerFormat', kind: 'line', within: 'result', group: 'output',
        prefix: { en: 'Format', de: 'Format' },
        label: () => gettext('Output format'),
        example: () => gettext('Table'),
        choices: {
            en: ['Running text', 'Bullet points', 'Numbered list', 'Table', 'Markdown', 'Code', 'JSON', 'CSV'],
            de: ['Fließtext', 'Stichpunkte', 'Nummerierte Liste', 'Tabelle', 'Markdown', 'Code', 'JSON', 'CSV'],
        },
    },
    {
        key: 'length', kind: 'line', within: 'result', group: 'output',
        prefix: { en: 'Length', de: 'Umfang' },
        label: () => gettext('Length'),
        example: () => gettext('At most 150 words'),
        choices: {
            en: ['2 to 3 sentences', 'At most 150 words', 'About one page', 'In detail'],
            de: ['2 bis 3 Sätze', 'Höchstens 150 Wörter', 'Etwa eine Seite', 'Ausführlich'],
        },
    },
    {
        key: 'answerLanguage', kind: 'line', within: 'result', group: 'output',
        prefix: { en: 'Language of the answer', de: 'Sprache der Antwort' },
        label: () => gettext('Language of the answer'),
        example: () => gettext('English'),
        choices: {
            en: ['English', 'German', 'French', 'Spanish', 'Italian', 'Same language as the material'],
            de: ['Deutsch', 'Englisch', 'Französisch', 'Spanisch', 'Italienisch', 'Sprache des Ausgangsmaterials'],
        },
    },
    {
        key: 'quality', kind: 'list', group: 'quality', api: 'system',
        heading: { en: 'Quality requirements', de: 'Qualitätsanforderungen' },
        label: () => gettext('Quality requirements'),
        example: () => gettext('Every statement can be traced to the material'),
    },
    {
        key: 'tests', kind: 'list', group: 'quality', api: 'system',
        heading: { en: 'Tests and checks', de: 'Tests und Prüfungen' },
        label: () => gettext('Tests and checks'),
        help: () => gettext('Commands or checks that show whether it works.'),
        example: () => gettext('python manage.py test reports'),
    },
    {
        key: 'acceptance', kind: 'list', group: 'quality', api: 'system',
        heading: { en: 'Done when', de: 'Fertig, wenn' },
        label: () => gettext('Acceptance criteria'),
        help: () => gettext('Conditions that can be checked with yes or no.'),
        example: () => gettext('An export with 10,000 rows is complete\nAll existing tests pass'),
    },
    {
        key: 'artifacts', kind: 'list', group: 'output', api: 'system',
        heading: { en: 'Deliverables', de: 'Zu liefern' },
        label: () => gettext('Deliverables'),
        example: () => gettext('Changed files\nShort report with test results'),
    },
];

export const FIELD_BY_KEY = Object.fromEntries(FIELDS.map((field) => [field.key, field]));

/** Fields that become a section of their own. */
export const SECTION_KEYS = FIELDS.filter((field) => !field.within).map((field) => field.key);

/** Section of the prompt that contains the examples. */
export const EXAMPLES_KEY = 'examples';
