import { addSection, createProject, moveToFront, setField, toggleSection } from '../../../static/js/prompt-studio/model.js';
import { addTest, addVersion } from '../../../static/js/prompt-studio/versions.js';

/** A project with some fields filled in. */
export const project = (fields = {}, overrides = {}) => Object.entries(fields)
    .reduce((current, [key, value]) => setField(current, key, value), createProject(overrides));

export function memoryStorage({ fail = null } = {}) {
    const data = new Map();
    const guard = () => { if (fail) throw fail; };
    return {
        data,
        getItem(key) { guard(); return data.has(key) ? data.get(key) : null; },
        setItem(key, value) { guard(); data.set(key, String(value)); },
        removeItem(key) { guard(); data.delete(key); },
    };
}

export const TEXT = 'Ä 🎉 „x“ \u202f\n\n\tTab\n    four  \n{{a}} <script>alert(1)</script> \\ "';

/** A project that uses everything. */
export function rich() {
    let current = project({ task: TEXT, material: TEXT, base: TEXT }, {
        name: 'Größe & Co. / 1', mode: 'improve', level: 'advanced', profile: 'code', promptLanguage: 'de', style: 'compact', output: 'plain',
        original: TEXT, free: null, dismissed: ['task:vague'],
        examples: [{ input: TEXT, output: '' }],
        variables: [{ name: 'a', meaning: 'm', example: 'e', value: TEXT, required: false }],
        target: { mode: 'api', product: 'X', family: 'claude', model: 'M', environment: '', environmentName: '' },
    });
    current = addSection(current, { title: 'Own', text: TEXT });
    current = toggleSection(moveToFront(current, `section:${current.sections[0].id}`), 'material');
    current = addVersion(current, { name: 'V1', note: TEXT });
    return addTest(current, current.versions[0].id, {
        system: 'S', date: '2026-12-27', response: TEXT, note: TEXT, ratings: { facts: 'partly' },
    });
}

export const withoutIds = (value) => JSON.parse(JSON.stringify(value, (key, entry) => (key === 'id' ? undefined : entry))
    .replace(/section:[0-9a-f-]{36}/g, 'section'));
