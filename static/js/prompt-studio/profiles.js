// The eleven areas of use.
//
//   basic      fields shown at once, in this order
//   advanced   further fields that fit
//   labels     what a general field is called here
//   examples   example texts of the inputs in this profile
//   headings   section titles that differ from the general ones
//   needs      what the check looks for: missing · recommended · optional
//   blocks     text blocks offered first
//   mode       target mode that fits (see targets.js)
//   agents     an order for an agent fits as well as a chat message
//
// A profile only decides what is offered. Text in a field that a profile does
// not show stays in the project and in the prompt.

import { gettext } from './i18n.js';

const STYLE = ['audience', 'tone', 'wording', 'role'];
const QUALITY = ['quality', 'acceptance', 'uncertainty'];

export const PROFILES = [
    {
        key: 'general',
        label: () => gettext('General and everyday tasks'),
        basic: ['task', 'context', 'material', 'result', 'constraints', 'answerFormat', 'answerLanguage'],
        advanced: [...STYLE, 'length', 'subtasks', 'approach', 'nonGoals', 'sources', ...QUALITY],
        needs: { result: 'recommended', context: 'optional', constraints: 'optional', answerFormat: 'optional' },
        blocks: ['askFirst', 'assumptions', 'short'],
    },
    {
        key: 'writing',
        label: () => gettext('Writing and editing'),
        basic: ['task', 'context', 'textType', 'audience', 'tone', 'material', 'keep', 'length', 'answerLanguage'],
        advanced: ['scope', 'wording', 'role', 'constraints', 'result', 'answerFormat', 'subtasks', 'approach',
            'nonGoals', ...QUALITY],
        labels: { material: () => gettext('Draft or source text') },
        examples: {
            task: () => gettext('Write an e-mail that moves our meeting from Tuesday to Thursday.'),
            context: () => gettext('The room is booked twice. The agenda stays the same.'),
        },
        needs: { audience: 'recommended', tone: 'recommended', length: 'optional', keep: 'optional' },
        blocks: ['listChanges', 'noInvention', 'short'],
    },
    {
        key: 'learning',
        label: () => gettext('Learning and explaining'),
        basic: ['task', 'priorKnowledge', 'result', 'difficulty', 'method', 'exercises', 'answerLanguage'],
        advanced: ['context', 'material', 'audience', 'tone', 'length', 'answerFormat', 'constraints', 'subtasks', 'approach',
            'role', 'sources', ...QUALITY],
        labels: { task: () => gettext('Topic'), result: () => gettext('Learning goal') },
        headings: { result: { en: 'Learning goal', de: 'Lernziel' } },
        examples: {
            task: () => gettext('Explain conditional probability.'),
            result: () => gettext('I can solve a simple exercise without help.'),
        },
        needs: { priorKnowledge: 'recommended', result: 'recommended', exercises: 'optional', method: 'optional' },
        blocks: ['oneStep', 'checkUnderstanding', 'assumptions'],
    },
    {
        key: 'research',
        label: () => gettext('Research and fact checking'),
        basic: ['task', 'period', 'region', 'sources', 'uncertainty', 'result', 'answerLanguage'],
        advanced: ['context', 'material', 'questions', 'selection', 'answerFormat', 'length', 'constraints', 'nonGoals',
            'subtasks', 'approach', 'audience', 'tone', 'role', 'quality', 'acceptance'],
        labels: { task: () => gettext('Research question') },
        headings: { task: { en: 'Research question', de: 'Recherchefrage' } },
        examples: {
            task: () => gettext('How has the share of heat pumps in new buildings changed?'),
            result: () => gettext('A summary with a table of figures and their sources.'),
        },
        needs: { sources: 'missing', uncertainty: 'recommended', period: 'recommended', region: 'optional', result: 'recommended' },
        blocks: ['primarySources', 'factsAndAssumptions', 'noAccess'],
    },
    {
        key: 'summary',
        label: () => gettext('Summarising and analysing'),
        basic: ['task', 'material', 'questions', 'length', 'answerFormat', 'answerLanguage'],
        advanced: ['selection', 'result', 'context', 'audience', 'tone', 'constraints', 'nonGoals', 'sources', 'subtasks',
            'approach', 'role', ...QUALITY],
        labels: { sources: () => gettext('Quotations and evidence') },
        headings: { sources: { en: 'Quotations and evidence', de: 'Zitate und Belege' } },
        examples: {
            task: () => gettext('Summarise the minutes for people who were not there.'),
            sources: () => gettext('Give the paragraph for every statement.'),
        },
        needs: { material: 'missing', questions: 'recommended', length: 'recommended', sources: 'optional' },
        blocks: ['onlyMaterial', 'quoteEvidence', 'short'],
    },
    {
        key: 'ideas',
        label: () => gettext('Ideas and creativity'),
        basic: ['task', 'audience', 'constraints', 'variety', 'evaluation', 'answerLanguage'],
        advanced: ['context', 'material', 'result', 'answerFormat', 'length', 'tone', 'wording', 'role', 'nonGoals', 'subtasks',
            'approach', ...QUALITY],
        examples: {
            task: () => gettext('Find ideas for a team event in winter.'),
            constraints: () => gettext('12 people, half a day\nReachable by public transport'),
        },
        needs: { variety: 'recommended', constraints: 'recommended', evaluation: 'optional' },
        blocks: ['differentDirections', 'askFirst'],
    },
    {
        key: 'work',
        label: () => gettext('Work, organisation and marketing'),
        basic: ['task', 'context', 'audience', 'channel', 'callToAction', 'constraints', 'tone', 'answerLanguage'],
        advanced: ['material', 'result', 'answerFormat', 'length', 'wording', 'role', 'nonGoals', 'subtasks', 'approach',
            'sources', ...QUALITY],
        labels: { context: () => gettext('Product, company, occasion') },
        examples: {
            task: () => gettext('Write the invitation to our information evening about solar panels.'),
            context: () => gettext('Craft business with eight employees, free event in the workshop.'),
            constraints: () => gettext('No promises about savings\nName date and place'),
        },
        needs: { audience: 'recommended', channel: 'recommended', callToAction: 'optional', context: 'recommended' },
        blocks: ['checkClaims', 'noInvention', 'short'],
    },
    {
        key: 'code',
        label: () => gettext('Programming and debugging'),
        agents: true,
        basic: ['task', 'stack', 'material', 'symptom', 'expected', 'constraints', 'tests', 'result'],
        advanced: ['context', 'paths', 'repository', 'artifacts', 'acceptance', 'nonGoals', 'allowed', 'forbidden', 'subtasks',
            'approach', 'quality', 'uncertainty', 'role', 'answerFormat', 'length', 'answerLanguage', 'sources'],
        labels: { material: () => gettext('Code, error message, log') },
        headings: { material: { en: 'Code and messages', de: 'Code und Meldungen' } },
        examples: {
            task: () => gettext('Find out why the export is incomplete and fix it.'),
            constraints: () => gettext('No new packages\nPublic functions keep their names'),
            result: () => gettext('A patch and two sentences about the cause.'),
        },
        needs: { stack: 'recommended', expected: 'recommended', tests: 'recommended', result: 'recommended' },
        blocks: ['smallChange', 'explainCause', 'runTests'],
    },
    {
        key: 'agent',
        label: () => gettext('AI agents and project work'),
        mode: 'agent',
        basic: ['task', 'context', 'paths', 'constraints', 'nonGoals', 'forbidden', 'tests', 'acceptance', 'artifacts'],
        advanced: ['repository', 'stack', 'allowed', 'subtasks', 'approach', 'uncertainty', 'quality', 'material', 'symptom',
            'expected', 'role', 'result', 'answerLanguage', 'answerFormat', 'length'],
        labels: {
            context: () => gettext('Starting point'),
            constraints: () => gettext('Requirements'),
        },
        headings: {
            context: { en: 'Starting point', de: 'Ausgangslage' },
            constraints: { en: 'Requirements', de: 'Anforderungen' },
        },
        examples: {
            task: () => gettext('Add a CSV export to the report page.'),
            context: () => gettext('The page already lists the reports. An export exists only as PDF.'),
            constraints: () => gettext('Follow the structure of the existing PDF export\nTranslate all new texts'),
        },
        needs: { acceptance: 'missing', tests: 'missing', forbidden: 'recommended', nonGoals: 'recommended', context: 'recommended',
            artifacts: 'recommended', paths: 'optional' },
        blocks: ['noMerge', 'askBeforeDestructive', 'runTests', 'finalReport'],
    },
    {
        key: 'data',
        label: () => gettext('Data and structured output'),
        basic: ['task', 'material', 'answerFormat', 'schema', 'validation', 'uncertainty'],
        advanced: ['dataSource', 'context', 'result', 'constraints', 'selection', 'nonGoals', 'subtasks', 'approach', 'quality',
            'acceptance', 'answerLanguage', 'role', 'length'],
        labels: {
            uncertainty: () => gettext('Missing and unclear values'),
            material: () => gettext('Data'),
        },
        headings: {
            uncertainty: { en: 'Missing and unclear values', de: 'Fehlende und unklare Werte' },
            material: { en: 'Data', de: 'Daten' },
        },
        examples: {
            task: () => gettext('Extract the order data from the e-mails.'),
            answerFormat: () => gettext('JSON'),
            uncertainty: () => gettext('Use null for missing values, never guess.'),
        },
        needs: { answerFormat: 'missing', schema: 'missing', uncertainty: 'recommended', validation: 'optional',
            examples: 'optional' },
        blocks: ['onlyData', 'nullForMissing', 'noInvention'],
    },
    {
        key: 'image',
        label: () => gettext('Images and visual design'),
        mode: 'image',
        basic: ['task', 'composition', 'perspective', 'look', 'light', 'aspect', 'usage', 'exclude'],
        advanced: ['context', 'audience', 'constraints', 'keep', 'subtasks', 'material'],
        labels: { task: () => gettext('Subject'), material: () => gettext('Text in the picture') },
        headings: { task: { en: 'Subject', de: 'Motiv' }, material: { en: 'Text in the picture', de: 'Text im Bild' } },
        examples: {
            task: () => gettext('A steaming cup of tea on a wooden table by the window.'),
            material: () => gettext('Open day, 12 May'),
        },
        needs: { look: 'recommended', composition: 'recommended', light: 'optional', usage: 'optional', aspect: 'optional' },
        blocks: ['exactText', 'editOnly'],
    },
];

export const PROFILE_BY_KEY = Object.fromEntries(PROFILES.map((profile) => [profile.key, profile]));

export const profileOf = (project) => PROFILE_BY_KEY[project.profile] || PROFILE_BY_KEY.general;

/** Heading of a section in the prompt. */
export const headingFor = (field, profile, language) => (profile.headings?.[field.key] || field.heading)[language];

/** Name of an input in the interface. */
export const labelFor = (field, profile) => (profile.labels?.[field.key] || field.label)();

export const exampleFor = (field, profile) => (profile.examples?.[field.key] || field.example)?.() || '';

/** Every field the profile offers, in its own order. */
export const fieldsOf = (profile, level) => (
    level === 'advanced' ? [...profile.basic, ...profile.advanced] : profile.basic
);
