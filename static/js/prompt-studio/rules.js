// The prompt check.
//
// Every finding comes from a rule that can be read here: an empty field, a word
// from a list, a placeholder without a value. Nothing understands the text.
// Findings therefore say what was looked for and not found, never that a prompt
// is good or bad, and there is no score.
//
//   level     conflict: contradicts itself or is risky · missing · recommended · optional
//   reason    why it matters
//   question  what the visitor should answer; only they know it
//   suggest   text that can be edited and added to `field`
//   action    another change the interface can apply (see applyAction)

import { compose, variableTexts } from './compose.js';
import { EXAMPLES_KEY, FIELD_BY_KEY } from './fields.js';
import { fill, gettext } from './i18n.js';
import { appendToField, changeTarget, fieldValue, LIMITS, moveToFront, sectionOrder } from './model.js';
import { labelFor, profileOf } from './profiles.js';
import { familyOf } from './targets.js';
import { inspectVariables } from './variables.js';

export const LEVELS = ['conflict', 'missing', 'recommended', 'optional'];

/** From this length on, providers advise to put the material first. */
export const LONG_MATERIAL = 8_000;

// Words that show that a free text already deals with a topic. German and
// English together, because a prompt can mix both. "\b" and "\w" do not know
// umlauts, hence the helper.
const words = (source) => new RegExp(
    `(?<![\\p{L}\\p{N}_])(?:${source.replaceAll('\\w', '[\\p{L}\\p{N}_]')})(?![\\p{L}\\p{N}_])`, 'iu',
);

const TOPICS = {
    result: words(String.raw`ergebnis|ausgabe|liefere|gib .{0,40}(?:aus|zurück)|result|output|return|deliver|provide`),
    answerFormat: words(String.raw`tabelle|liste|stichpunkt\w*|aufzählung|fließtext|markdown|json|csv|xml|yaml|html|codeblock|format|table|list|bullets?|bullet points?|paragraphs?|prose`),
    length: words(String.raw`\d+\s*(?:wörter\w*|worte?|sätze\w*|zeichen|seiten?|absätze\w*|words?|sentences?|characters?|pages?|paragraphs?)|kurz\w*|knapp\w*|ausführlich\w*|umfang|länge|short|brief|concise|detailed|length`),
    audience: words(String.raw`zielgruppe|publikum|leser\w*|kund(?:en|innen)\w*|einsteiger\w*|anfänger\w*|kinder|kolleg\w*|audience|readers?|customers?|beginners?|children|colleagues?|stakeholders?`),
    tone: words(String.raw`ton|tonfall|stil|sachlich\w*|freundlich\w*|locker\w*|formell\w*|förmlich\w*|du-form|sie-form|tone|style|friendly|formal|casual|factual`),
    context: words(String.raw`kontext|hintergrund|situation|ausgangslage|derzeit|aktuell\w*|bisher|context|background|currently|so far`),
    constraints: words(String.raw`nicht|kein\w*|ohne|maximal|höchstens|mindestens|nur|muss|müssen|darf|do not|don't|without|at most|at least|only|must|never|avoid`),
    sources: words(String.raw`quellen?\w*|belege?\w*|zitat\w*|nachweis\w*|studien?|sources?|references?|citations?|cite|evidence|studies`),
    uncertainty: words(String.raw`unsicher\w*|annahmen?|unklar\w*|fehlende\w*|weißt du nicht|raten?|null|assumptions?|uncertain\w*|unclear|missing|don't know|guess`),
    period: words(String.raw`zeitraum|seit \d{4}|ab \d{4}|bis \d{4}|(?:19|20)\d{2}|letzten? \w+ (?:jahre?|monate?)|period|since|last \w+ (?:years?|months?)`),
    region: words(String.raw`deutschland|österreich|schweiz|europa|eu|weltweit|region\w*|land|länder|germany|austria|switzerland|europe|worldwide|usa|uk|countr(?:y|ies)`),
    tests: words(String.raw`tests?|testen|teste|testsuite|prüfe|prüfungen?|lint\w*|pytest|npm test|verify|check`),
    acceptance: words(String.raw`fertig,? wenn|abnahme\w*|akzeptanz\w*|erfüllt,? wenn|done when|acceptance|definition of done|success criteria`),
    nonGoals: words(String.raw`nicht-ziele?|nicht teil|nicht bestandteil|außerhalb des|non-goals?|out of scope|not part of`),
    forbidden: words(String.raw`kein(?:e|en)? (?:merge|deployment|push|commit|neuen?)|nicht (?:löschen|mergen|deployen|verändern|ändern)|do not (?:merge|deploy|push|commit|delete|change)|no (?:merge|deployment|push|new)`),
    artifacts: words(String.raw`bericht|patch|diff|commit|pull request|pr|dateien?|artefakt\w*|report|files?|deliverables?`),
    paths: /(?:[\w-]+\/[\w./-]+|\b[\w-]+\.(?:py|js|ts|tsx|jsx|java|go|rs|rb|php|cs|c|h|cpp|html|css|md|json|ya?ml|toml|sql)\b)/i,
    stack: words(String.raw`python|django|flask|javascript|typescript|node|react|vue|angular|java|kotlin|swift|golang|rust|php|laravel|ruby|rails|c#|\.net|c\+\+|sql|postgres\w*|mysql|version \d|v?\d+\.\d+`),
    expected: words(String.raw`soll\w*|erwart\w*|zielverhalten|stattdessen|should|expected|instead`),
    priorKnowledge: words(String.raw`vorwissen|kenne ich|ich kenne|ich weiß|grundkenntnisse|vorkenntnisse|prior knowledge|i know|i already|basics`),
    exercises: words(String.raw`übungen?|verständnisfragen?|frage mich|quiz|aufgaben|exercises?|questions?|quiz me`),
    method: words(String.raw`beispiel\w*|schritt für schritt|analogie\w*|erkläre|examples?|step by step|analog(?:y|ies)|explain`),
    questions: /\?|(?<!\p{L})(?:beantworte|frage(?:n|stellung)?|answer|questions?)(?!\p{L})/iu,
    selection: words(String.raw`wichtigste\w*|relevant\w*|kriterien|most important|relevant|criteria`),
    keep: words(String.raw`unverändert|beibehalten|erhalten bleiben|unchanged|keep|preserve`),
    variety: words(String.raw`(?:\d+|zwei|drei|vier|fünf|zehn|mehrere|two|three|four|five|ten|several) .{0,40}(?:ideen|vorschläge\w*|varianten|optionen|ideas|suggestions|variants|options)`),
    evaluation: words(String.raw`bewerte\w*|kriterien|vor- und nachteile|evaluate|criteria|pros and cons`),
    channel: words(String.raw`newsletter|e-?mail|linkedin|instagram|facebook|website|webseite|blog|flyer|plakat|poster|social media`),
    callToAction: words(String.raw`anmeld\w*|registrier\w*|kauf\w*|bestell\w*|kontaktier\w*|sign up|register|buy|order|contact`),
    schema: words(String.raw`feld(?:er)?|spalten?|schlüssel|schema|typ(?:en)?|fields?|columns?|keys?|types?`),
    validation: words(String.raw`pflichtfeld\w*|eindeutig|gültig\w*|validier\w*|required|unique|valid\w*`),
    look: words(String.raw`stil|foto\w*|aquarell|illustration|skizze|render\w*|zeichnung|style|photo\w*|watercolou?r|sketch|drawing|painting`),
    composition: words(String.raw`vordergrund|hintergrund|links|rechts|mittig|zentriert|foreground|background|left|right|cent(?:er|re)(?:ed)?`),
    light: words(String.raw`licht|beleuchtung|sonn\w*|schatten|farb\w*|light\w*|sun\w*|shadow\w*|colou?r\w*`),
    aspect: words(String.raw`\d+:\d+|quadratisch|hochformat|querformat|square|portrait|landscape`),
    usage: words(String.raw`für (?:die|den|das|eine?n?) \w+|titelbild|logo|poster|header|cover|for (?:a|an|the|my) \w+`),
    examples: /beispiel|example|z\. ?b\.|e\.g\./i,
};

const VAGUE = {
    de: ['gut', 'gute', 'guten', 'gutes', 'guter', 'schön', 'schöne', 'schönen', 'schönes', 'besser', 'interessant',
        'interessante', 'interessanten', 'ansprechend', 'ansprechende', 'ansprechenden', 'professionell', 'professionelle',
        'professionellen', 'modern', 'moderne', 'modernen', 'optimal', 'optimale', 'optimieren', 'optimiere', 'irgendwie',
        'irgendwas', 'irgendetwas', 'möglichst gut', 'passend', 'passende', 'passenden', 'sinnvoll', 'sinnvolle', 'sinnvollen'],
    en: ['good', 'nice', 'better', 'interesting', 'appealing', 'professional', 'modern', 'optimal', 'optimize', 'optimise',
        'somehow', 'something', 'appropriate', 'suitable', 'great', 'engaging', 'cool'],
};
const VAGUE_PATTERN = new RegExp(
    `(?<![\\p{L}\\p{N}])(?:${[...VAGUE.de, ...VAGUE.en].join('|')})(?![\\p{L}\\p{N}])`, 'giu',
);

const SHORT = /(?<!\p{L})(?:kurz|kurze[rnms]?|knapp\p{L}*|kompakt\p{L}*|so kurz wie möglich|short|brief|concise)(?!\p{L})/iu;
const LONG = /(?<!\p{L})(?:ausführlich\p{L}*|detailliert\p{L}*|umfassend\p{L}*|in detail|detailed|comprehensive|exhaustive)(?!\p{L})/iu;
const ASK = /(?:stelle mir .{0,40}fragen|frage? (?:mich|nach|zuerst)|rückfragen? stellen|ask me|ask .{0,20}questions)/i;
const DO_NOT_ASK = /(?:keine rückfragen|ohne rückfragen|frage nicht nach|no (?:follow-up )?questions|do not ask|don't ask|without asking)/i;
const REFERS_TO_MATERIAL = /(?:folgende[nrms]? (?:text|code|daten|e-?mail|tabelle|artikel|liste|protokoll)|(?:text|code|daten|artikel) (?:unten|im anhang)|(?:the )?following (?:text|code|data|e-?mail|table|article|list)|(?:text|code|data|article) below)/i;
const REASONING = /(?:denke laut|zeige? (?:mir )?(?:alle )?deine[n]? (?:gedanken\w*|denkprozess)|gedankenkette|chain[- ]of[- ]thought|think out loud|show (?:me )?(?:all )?your (?:thoughts|thinking|reasoning process))/i;
const NUMBER_LIMIT = /(mindestens|at least|höchstens|maximal|at most|no more than)\s+(\d[\d.,]*)\s*(\p{L}+)/giu;

const SECRETS = [
    /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
    /\bsk-[A-Za-z0-9_-]{20,}/,
    /\bgh[pousr]_[A-Za-z0-9]{30,}/,
    /\bgithub_pat_[A-Za-z0-9_]{30,}/,
    /\bAKIA[0-9A-Z]{16}\b/,
    /\bAIza[0-9A-Za-z_-]{30,}/,
    /\bxox[abprs]-[A-Za-z0-9-]{10,}/,
    /\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\./,
    /(?:passwor[dt]|kennwort|api[_ -]?key|secret|token)["']?\s*[:=]\s*["']?[^\s"'<>{}[\]]{8,}/i,
];
const PERSONAL = [
    /[\p{L}\p{N}._%+-]+@[\p{L}\p{N}.-]+\.\p{L}{2,}/u,
    /\bDE\d{2}(?: ?\d{4}){4} ?\d{2}\b/,
];

/** Text blocks offered when the check misses something. The visitor completes them. */
const SUGGESTIONS = {
    sources: { en: 'Give title, publisher and date for every source.', de: 'Nenne zu jeder Quelle Titel, Herausgeber und Datum.' },
    uncertainty: {
        en: 'Mark assumptions as such and say what is missing instead of guessing.',
        de: 'Kennzeichne Annahmen als solche und sage, was fehlt, statt zu raten.',
    },
    tests: {
        en: 'Run the existing tests and report the actual result.',
        de: 'Führe die vorhandenen Tests aus und berichte das tatsächliche Ergebnis.',
    },
    forbidden: { en: 'No merge\nNo deployment', de: 'Kein Merge\nKein Deployment' },
    artifacts: {
        en: 'Changed files\nShort report with test results and open points',
        de: 'Geänderte Dateien\nKurzer Bericht mit Testergebnissen und offenen Punkten',
    },
    exercises: { en: 'Three questions at the end', de: 'Drei Fragen am Ende' },
    keep: { en: 'Names, figures and quotations', de: 'Namen, Zahlen und Zitate' },
    validation: { en: 'Required fields are never empty', de: 'Pflichtfelder sind nie leer' },
};

const REASONS = {
    result: () => gettext('Without a described result the AI chooses form and extent itself.'),
    context: () => gettext('The AI only knows what stands in the prompt.'),
    constraints: () => gettext('Requirements you do not name cannot be considered.'),
    answerFormat: () => gettext('A named format can be used without reworking.'),
    audience: () => gettext('The audience decides about vocabulary and depth.'),
    tone: () => gettext('Without a tone you get an average style.'),
    length: () => gettext('Without a length you often get more text than needed.'),
    keep: () => gettext('Otherwise names, figures or quotations may be changed.'),
    priorKnowledge: () => gettext('It decides where the explanation starts.'),
    exercises: () => gettext('Questions show whether you understood it.'),
    method: () => gettext('You know best how you learn.'),
    sources: () => gettext('Only named sources can be checked.'),
    uncertainty: () => gettext('AI models tend to fill gaps with plausible inventions.'),
    period: () => gettext('Without a period old and new figures get mixed.'),
    region: () => gettext('Rules and figures differ between countries.'),
    material: () => gettext('There is nothing to work with yet.'),
    questions: () => gettext('A question decides what is important in the material.'),
    variety: () => gettext('Without a number you get a random amount of similar ideas.'),
    evaluation: () => gettext('Criteria make suggestions comparable.'),
    channel: () => gettext('Length and form depend on the channel.'),
    callToAction: () => gettext('A text without a goal leaves readers without a next step.'),
    stack: () => gettext('Solutions differ between languages and versions.'),
    expected: () => gettext('Only the difference between actual and expected behaviour describes an error.'),
    tests: () => gettext('Without a check nobody can say whether the change works.'),
    acceptance: () => gettext('The agent needs a condition that says when it may stop.'),
    forbidden: () => gettext('Say what the agent must not do on its own.'),
    nonGoals: () => gettext('It keeps the agent from changing more than you want.'),
    artifacts: () => gettext('Say what you expect to receive at the end.'),
    paths: () => gettext('Named files save searching and wrong guesses.'),
    schema: () => gettext('Without fields and types every answer can look different.'),
    validation: () => gettext('Rules make errors in the data visible.'),
    examples: () => gettext('An example shows a format more exactly than a description.'),
    look: () => gettext('Without a style the tool chooses one.'),
    composition: () => gettext('It decides what is where in the picture.'),
    light: () => gettext('Light and colour set the mood.'),
    usage: () => gettext('The purpose influences composition and level of detail.'),
    aspect: () => gettext('The format has to fit the place where the picture is used.'),
};

const wordCount = (text) => text.split(/\s+/).filter(Boolean).length;

const hasExamples = (project) => project.examples.some(({ input, output }) => input.trim() || output.trim());

/** Text in which topics are searched: free text and own sections, not material. */
function freeTexts(project) {
    return [fieldValue(project, 'base'), fieldValue(project, 'task'), project.free ?? '',
        ...project.sections.flatMap(({ title, text }) => [title, text])].join('\n');
}

function isCovered(project, key, text) {
    if (key === EXAMPLES_KEY) return hasExamples(project) || TOPICS.examples.test(text);
    if (fieldValue(project, key).trim()) return true;
    // A format is also set by the description of the result.
    if (key === 'answerFormat' && TOPICS.answerFormat.test(fieldValue(project, 'result'))) return true;
    if (key === 'result' && ['answerFormat', 'length'].some((other) => fieldValue(project, other).trim())) return true;
    if (key === 'constraints' && ['nonGoals', 'forbidden', 'keep'].some((other) => fieldValue(project, other).trim())) return true;
    // In a task field, "write" is the task and says nothing about the result.
    if (key === 'result' && project.mode === 'create' && project.free === null) return false;
    return Boolean(TOPICS[key]?.test(text));
}

function taskRules(project) {
    const improving = project.mode === 'improve';
    const main = improving ? 'base' : 'task';
    const text = `${fieldValue(project, 'base')} ${fieldValue(project, 'task')} ${project.free ?? ''}`.trim();
    const profile = profileOf(project);
    if (!text) {
        return [{
            id: 'task:missing', level: 'missing', field: main,
            title: fill(gettext('"{field}" is empty.'), { field: labelFor(FIELD_BY_KEY[main], profile) }),
            reason: gettext('Everything else depends on it.'),
        }];
    }
    const found = [];
    if (wordCount(text) < 4) {
        found.push({
            id: 'task:short', level: 'recommended', field: main,
            title: gettext('The task has only a few words.'),
            reason: gettext('Say what should be done with what, and what for.'),
        });
    }
    const vague = [...new Set((text.match(VAGUE_PATTERN) || []).map((word) => word.toLocaleLowerCase('de')))];
    if (vague.length) {
        found.push({
            id: 'task:vague', level: 'recommended', field: main,
            title: fill(gettext('Words open to interpretation: {words}'), { words: vague.slice(0, 5).join(', ') }),
            reason: gettext('Everybody understands something different by them.'),
            question: gettext('How would you recognise it? Name a feature that can be checked.'),
        });
    }
    return found;
}

function profileRules(project) {
    const profile = profileOf(project);
    const text = freeTexts(project);
    return Object.entries(profile.needs)
        .filter(([key]) => !isCovered(project, key, text))
        .map(([key, level]) => {
            const name = key === EXAMPLES_KEY ? gettext('Examples') : labelFor(FIELD_BY_KEY[key], profile);
            const suggest = SUGGESTIONS[key]?.[project.promptLanguage];
            return {
                id: `need:${key}`, level, field: key,
                title: project.mode === 'improve'
                    ? fill(gettext('Nothing found about "{field}".'), { field: name })
                    : fill(gettext('"{field}" is still open.'), { field: name }),
                reason: REASONS[key](),
                ...(suggest ? { suggest } : {}),
            };
        });
}

function limitConflicts(text) {
    const limits = {};
    for (const [, word, number, unit] of text.matchAll(NUMBER_LIMIT)) {
        const side = /mindestens|at least/i.test(word) ? 'min' : 'max';
        const key = unit.toLocaleLowerCase('de').slice(0, 5);
        limits[key] ??= { unit };
        limits[key][side] = Number(number.replace(/[.,]/g, ''));
    }
    return Object.values(limits).filter(({ min, max }) => min !== undefined && max !== undefined && min > max);
}

function conflictRules(project) {
    const found = [];
    const text = [freeTexts(project), ...['tone', 'length', 'result', 'constraints', 'approach', 'quality', 'uncertainty']
        .map((key) => fieldValue(project, key))].join('\n');
    // Only the fields about length: "short" can describe many other things.
    const about = [fieldValue(project, 'length'), fieldValue(project, 'result'), fieldValue(project, 'base'),
        fieldValue(project, 'constraints'), project.free ?? ''].join('\n');
    if (SHORT.test(about) && LONG.test(about)) {
        found.push({
            id: 'conflict:length', level: 'conflict', field: fieldValue(project, 'length') ? 'length' : 'result',
            title: fill(gettext('"{first}" and "{second}" stand side by side.'), {
                first: about.match(SHORT)[0], second: about.match(LONG)[0],
            }),
            reason: gettext('If both are meant, say which part should be short and which detailed.'),
        });
    }
    limitConflicts(text).forEach(({ unit, min, max }) => found.push({
        id: `conflict:limit:${unit}`, level: 'conflict', field: 'length',
        title: fill(gettext('At least {min} and at most {max} {unit} exclude each other.'), { min, max, unit }),
        reason: gettext('One of the two limits is wrong.'),
    }));
    if (ASK.test(text) && DO_NOT_ASK.test(text)) {
        found.push({
            id: 'conflict:ask', level: 'conflict', field: 'approach',
            title: gettext('The prompt asks for questions and forbids them.'),
            reason: gettext('Decide whether the AI may ask before it starts.'),
        });
    }
    const allowed = new Set(fieldValue(project, 'allowed').split('\n').map((line) => line.trim().toLowerCase()).filter(Boolean));
    const both = fieldValue(project, 'forbidden').split('\n').map((line) => line.trim()).filter((line) => allowed.has(line.toLowerCase()));
    if (both.length) {
        found.push({
            id: 'conflict:actions', level: 'conflict', field: 'forbidden',
            title: fill(gettext('Allowed and not allowed at the same time: {actions}'), { actions: both.join(', ') }),
            reason: gettext('Remove the entry from one of the two lists.'),
        });
    }
    if (/^\s*(?:json|csv)\s*$/i.test(fieldValue(project, 'answerFormat'))
        && /erklär|begründ|explain|reasons?\b/i.test(`${fieldValue(project, 'result')}\n${fieldValue(project, 'quality')}`)) {
        found.push({
            id: 'conflict:data', level: 'conflict', field: 'answerFormat',
            title: gettext('Pure data and an explanation are requested together.'),
            reason: gettext('Text around the data breaks automatic processing. Put the explanation into a field of its own.'),
        });
    }
    return found;
}

function contentRules(project) {
    const found = [];
    const whole = [compose(project, { filled: true }).text, ...project.variables.map(({ value }) => value)].join('\n');
    if (SECRETS.some((pattern) => pattern.test(whole))) {
        found.push({
            id: 'secret', level: 'conflict', field: '',
            title: gettext('This looks like a password or an access key.'),
            reason: gettext('Remove it before you give the prompt to an AI service, and use a placeholder instead.'),
        });
    }
    if (PERSONAL.some((pattern) => pattern.test(whole))) {
        found.push({
            id: 'personal', level: 'recommended', field: '',
            title: gettext('The prompt contains an e-mail address or a bank account number.'),
            reason: gettext('Replace personal data with placeholders if the AI does not need it.'),
        });
    }
    const instructions = freeTexts(project);
    if (REFERS_TO_MATERIAL.test(instructions) && !fieldValue(project, 'material').trim()
        && wordCount(fieldValue(project, 'base')) < 80 && project.free === null
        && profileOf(project).needs.material !== 'missing') {
        found.push({
            id: 'material:referred', level: 'missing', field: 'material',
            title: gettext('The prompt refers to a text that is not there.'),
            reason: gettext('Add it as source material, or as a variable in a template.'),
        });
    }
    if (REASONING.test(whole)) {
        found.push({
            id: 'reasoning', level: 'recommended', field: 'approach',
            title: gettext('The prompt asks for the internal thoughts of the AI.'),
            reason: gettext('They are often not available. A short reason and checkable intermediate results help more.'),
            suggest: {
                en: 'Give a short reason for the result and the intermediate results needed to check it.',
                de: 'Begründe das Ergebnis kurz und nenne die Zwischenergebnisse, die zur Prüfung nötig sind.',
            }[project.promptLanguage],
        });
    }
    return found;
}

function variableRules(project) {
    const result = inspectVariables(project.variables, variableTexts(project), [fieldValue(project, 'material')]);
    const list = (names) => names.map((name) => `{{${name}}}`).join(', ');
    const found = [];
    if (result.duplicates.length) {
        found.push({
            id: 'variables:duplicate', level: 'conflict', field: 'variables',
            title: fill(gettext('Defined more than once: {names}'), { names: list(result.duplicates) }),
            reason: gettext('Only the first definition is used.'),
        });
    }
    if (result.missing.length) {
        found.push({
            id: 'variables:missing', level: 'missing', field: 'variables',
            title: fill(gettext('No value yet: {names}'), { names: list(result.missing) }),
            reason: gettext('In the filled-in prompt the placeholder stays visible. In a template that is intended.'),
        });
    }
    if (result.undeclared.length) {
        found.push({
            id: 'variables:undeclared', level: 'recommended', field: 'variables',
            title: fill(gettext('Used, but not in the list of variables: {names}'), { names: list(result.undeclared) }),
            reason: gettext('In the list you can explain it and give it a value.'),
            action: { type: 'declare', names: result.undeclared },
        });
    }
    if (result.unused.length) {
        found.push({
            id: 'variables:unused', level: 'optional', field: 'variables',
            title: fill(gettext('In the list, but not used: {names}'), { names: list(result.unused) }),
            reason: gettext('Insert it in a text or remove it from the list.'),
        });
    }
    return found;
}

function targetRules(project) {
    const found = [];
    const { target } = project;
    if (project.profile === 'agent' && target.mode !== 'agent') {
        found.push({
            id: 'target:agent-mode', level: 'recommended', field: 'target',
            title: gettext('Project work is set up as a chat message.'),
            reason: gettext('An assistant without access to files can only describe the work, not do it.'),
            action: { type: 'mode', mode: 'agent' },
        });
    }
    if (project.profile === 'image' && target.mode !== 'image') {
        found.push({
            id: 'target:image-mode', level: 'recommended', field: 'target',
            title: gettext('A picture is set up as a text answer.'),
            reason: gettext('In the mode for images the prompt describes only the picture.'),
            action: { type: 'mode', mode: 'image' },
        });
    }
    if (target.mode === 'image' && fieldValue(project, 'answerFormat').trim()) {
        found.push({
            id: 'target:image-format', level: 'optional', field: 'answerFormat',
            title: gettext('A text format has no effect on a picture.'),
            reason: gettext('You can leave the output format out here.'),
            action: { type: 'off', key: 'result' },
        });
    }
    if (project.profile === 'research') {
        found.push({
            id: 'target:web', level: 'optional', field: 'sources',
            title: gettext('Does your AI tool have access to the web?'),
            reason: gettext('A prompt cannot give it access. Without web search it answers from its training data and may invent sources.'),
        });
    }
    const family = familyOf(target);
    const order = sectionOrder(project);
    if (family?.materialFirst && target.mode !== 'image' && project.free === null
        && fieldValue(project, 'material').length > LONG_MATERIAL && order[0] !== 'material') {
        found.push({
            id: 'target:material-first', level: 'recommended', field: 'material',
            title: gettext('Long material stands behind the task.'),
            reason: fill(gettext('{vendor} advises to put long material first and the task at the end.'), { vendor: family.vendor }),
            source: family.source,
            action: { type: 'front', key: 'material' },
        });
    }
    return found;
}

/** All findings, the most urgent first. Dismissed ones are left out. */
export function check(project, { withDismissed = false } = {}) {
    const all = [
        ...conflictRules(project), ...contentRules(project), ...taskRules(project), ...variableRules(project),
        ...profileRules(project), ...targetRules(project),
    ];
    return all
        .filter(({ id }) => withDismissed || !project.dismissed.includes(id))
        .sort((one, other) => LEVELS.indexOf(one.level) - LEVELS.indexOf(other.level));
}

/** Apply a finding the visitor accepted. `text` is the suggestion as they edited it. */
export function applyFinding(project, finding, text = finding.suggest) {
    const { action } = finding;
    if (!action) return text?.trim() ? appendToField(project, finding.field, text) : project;
    switch (action.type) {
    case 'declare': {
        const room = LIMITS.variables - project.variables.length;
        const added = action.names.slice(0, Math.max(0, room))
            .map((name) => ({ name, meaning: '', example: '', value: '', required: true }));
        return { ...project, variables: [...project.variables, ...added] };
    }
    case 'mode': return changeTarget(project, { mode: action.mode });
    case 'front': return moveToFront(project, action.key);
    case 'off': return project.off.includes(action.key) ? project : { ...project, off: [...project.off, action.key] };
    default: throw new Error(`Unknown action: ${action.type}`);
    }
}
