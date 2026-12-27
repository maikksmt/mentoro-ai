// Where the prompt will be used.
//
// Product, model, agent and mode are different things and are chosen
// separately. Hints come only from the provider's own documentation; `source`
// says where, `checked` when and `version` which version it described. Profiles
// exist for model families, not for single models: a family's advice changes
// more slowly than its list of models.
//
// Adding a target: one entry here, nothing else. The unit tests refuse entries
// without a source, and hints older than a year show up in
// docs/PROMPT_STUDIO.md as due for review.

import { gettext } from './i18n.js';

export const MODES = [
    {
        key: 'chat',
        label: () => gettext('Chat message'),
        help: () => gettext('One message to an assistant that answers with text.'),
    },
    {
        key: 'agent',
        label: () => gettext('Order for an agent'),
        help: () => gettext('The agent reads files, runs commands and changes things. It needs limits, checks and a clear end.'),
    },
    {
        key: 'api',
        label: () => gettext('API or application'),
        help: () => gettext('Permanent instructions and the single request are separated into two messages.'),
    },
    {
        key: 'image',
        label: () => gettext('Image generation'),
        help: () => gettext('A description of the picture, without instructions for a text answer.'),
    },
];

const CHECKED = '2026-12-27';

/** Agents that work on files and projects. */
export const ENVIRONMENTS = [
    {
        key: 'claude-code',
        name: 'Claude Code',
        version: '2.1.358',
        checked: CHECKED,
        source: 'https://code.claude.com/docs/en/best-practices',
        hints: [
            { key: 'files', text: () => gettext('Name the files that matter. "@" followed by a path includes a file.') },
            { key: 'check', field: 'tests', text: () => gettext('Give Claude a way to check its work, for example a test command or the expected output.') },
            { key: 'memory', text: () => gettext('Rules for every session belong in CLAUDE.md, not in each prompt.') },
            { key: 'limits', field: 'forbidden', text: () => gettext('Limits in a prompt are guidance. Set firm ones with permission rules, hooks or the sandbox.') },
        ],
    },
    {
        key: 'codex',
        name: 'OpenAI Codex',
        version: '0.180.0',
        checked: CHECKED,
        source: 'https://learn.chatgpt.com/guides/best-practices.md',
        hints: [
            { key: 'parts', field: 'acceptance', text: () => gettext('OpenAI recommends four parts: goal, context, constraints and "done when".') },
            { key: 'plan', text: () => gettext('For difficult tasks, let Codex plan first with /plan.') },
            { key: 'memory', text: () => gettext('Lasting project rules belong in AGENTS.md.') },
            {
                key: 'limits', field: 'forbidden',
                source: 'https://learn.chatgpt.com/docs/agent-approvals-security.md',
                text: () => gettext('By default the network is off and writing is limited to the workspace. Approvals and sandbox set the real limits.'),
            },
        ],
    },
    {
        key: 'gemini-cli',
        name: 'Gemini CLI',
        version: '0.74.1',
        checked: CHECKED,
        source: 'https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/commands.md',
        hints: [
            { key: 'files', text: () => gettext('"@" followed by a path adds the content of a file or folder to the prompt.') },
            {
                key: 'memory',
                source: 'https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/gemini-md.md',
                text: () => gettext('Lasting project rules belong in GEMINI.md.'),
            },
            {
                key: 'plan',
                source: 'https://github.com/google-gemini/gemini-cli/blob/main/docs/cli/plan-mode.md',
                text: () => gettext('In plan mode Gemini CLI only reads and proposes a plan before it changes files.'),
            },
        ],
    },
    {
        key: 'copilot-agent',
        name: 'GitHub Copilot cloud agent',
        version: 'GitHub.com',
        checked: CHECKED,
        source: 'https://docs.github.com/en/copilot/tutorials/cloud-agent/get-the-best-results',
        hints: [
            { key: 'scope', field: 'acceptance', text: () => gettext('GitHub recommends a clear description of the problem and complete acceptance criteria.') },
            { key: 'files', field: 'paths', text: () => gettext('Say which files have to change.') },
            { key: 'memory', text: () => gettext('How to build and test the project belongs in the custom instructions of the repository.') },
        ],
    },
];

/** Model families. `modes`: where the hints apply. */
export const FAMILIES = [
    {
        key: 'claude',
        name: 'Claude',
        vendor: 'Anthropic',
        version: 'Claude 4.6 and later',
        checked: CHECKED,
        source: 'https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices',
        modes: ['chat', 'api', 'agent'],
        materialFirst: true,
        hints: [
            { key: 'examples', field: 'examples', text: () => gettext('Anthropic recommends three to five examples if format or tone matter.') },
            { key: 'why', field: 'context', text: () => gettext('Say why a requirement exists. The reason helps Claude to apply it correctly.') },
        ],
    },
    {
        key: 'gpt',
        name: 'GPT',
        vendor: 'OpenAI',
        version: 'GPT-6.3',
        checked: CHECKED,
        source: 'https://developers.openai.com/api/docs/guides/prompt-engineering.md',
        modes: ['chat', 'api', 'agent'],
        hints: [
            {
                key: 'result', field: 'result', modes: ['chat', 'agent'],
                source: 'https://learn.chatgpt.com/docs/prompting.md',
                text: () => gettext('Describe the result rather than every single step.'),
            },
            { key: 'developer', modes: ['api'], text: () => gettext('In the OpenAI API, lasting instructions go into the developer message.') },
        ],
    },
    {
        key: 'gemini',
        name: 'Gemini',
        vendor: 'Google',
        version: 'Gemini 3',
        checked: CHECKED,
        source: 'https://ai.google.dev/gemini-api/docs/prompting-strategies',
        modes: ['chat', 'api', 'agent'],
        materialFirst: true,
        hints: [
            { key: 'examples', field: 'examples', text: () => gettext('Google recommends always including a few examples.') },
            { key: 'length', field: 'length', text: () => gettext('Ask explicitly for a detailed answer if you need one.') },
        ],
    },
    {
        key: 'gpt-image',
        name: 'GPT Image',
        vendor: 'OpenAI',
        version: 'GPT Image 2.6',
        checked: CHECKED,
        source: 'https://developers.openai.com/api/docs/guides/image-generation.md',
        modes: ['image'],
        hints: [
            { key: 'settings', field: 'aspect', text: () => gettext('In the API, size, quality and transparent background are settings of the request, not words in the prompt.') },
            { key: 'text', text: () => gettext('Exact placement of text in the picture can still fail. Check it in the result.') },
        ],
    },
    {
        key: 'gemini-image',
        name: 'Gemini Image (Nano Banana)',
        vendor: 'Google',
        version: 'Nano Banana 3',
        checked: CHECKED,
        source: 'https://ai.google.dev/gemini-api/docs/image-generation',
        modes: ['image'],
        hints: [
            { key: 'positive', field: 'exclude', text: () => gettext('Google recommends describing the wanted scene ("an empty street") instead of excluding things ("no cars").') },
            { key: 'camera', field: 'perspective', text: () => gettext('Terms from photography such as "wide-angle shot" or "macro shot" control the picture.') },
            { key: 'purpose', field: 'usage', text: () => gettext('Say what the picture is for. The purpose influences the result.') },
        ],
    },
];

/** Value of a choice whose name the visitor writes. */
export const OTHER = 'other';

export const MODE_BY_KEY = Object.fromEntries(MODES.map((mode) => [mode.key, mode]));
export const ENVIRONMENT_BY_KEY = Object.fromEntries(ENVIRONMENTS.map((entry) => [entry.key, entry]));
export const FAMILY_BY_KEY = Object.fromEntries(FAMILIES.map((entry) => [entry.key, entry]));

export const familiesFor = (mode) => FAMILIES.filter((family) => family.modes.includes(mode));

export const familyOf = (target) => {
    const family = FAMILY_BY_KEY[target.family];
    return family?.modes.includes(target.mode) ? family : undefined;
};

export const environmentOf = (target) => (
    target.mode === 'agent' ? ENVIRONMENT_BY_KEY[target.environment] : undefined
);

/** Readable name of the chosen target for texts, empty if nothing was chosen. */
export function targetName(target) {
    const environment = environmentOf(target)?.name || (target.mode === 'agent' ? target.environmentName : '');
    const model = target.model || familyOf(target)?.name || '';
    return [environment, target.product, model].filter(Boolean).join(' · ');
}

/** Provider hints for the chosen target, each with its source. */
export function hintsFor(target) {
    return [environmentOf(target), familyOf(target)].filter(Boolean).flatMap((entry) => entry.hints
        .filter((hint) => !hint.modes || hint.modes.includes(target.mode))
        .map((hint) => ({
            id: `target:${entry.key}:${hint.key}`,
            name: entry.name,
            field: hint.field || '',
            text: hint.text(),
            source: hint.source || entry.source,
            version: entry.version,
            checked: entry.checked,
        })));
}
