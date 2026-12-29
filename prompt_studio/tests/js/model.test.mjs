import assert from 'node:assert/strict';
import { test } from 'node:test';

import { FIELD_BY_KEY, FIELDS, GROUPS } from '../../../static/js/prompt-studio/fields.js';
import { BLOCKS } from '../../../static/js/prompt-studio/blocks.js';
import {
    addSection, appendToField, changeProfile, changeTarget, changeTool, createProject, fieldToSection, fieldValue, isEmpty, LIMITS,
    moveSection, sectionOrder, setField, startImproving, toggleSection, unusedFields,
} from '../../../static/js/prompt-studio/model.js';
import { fieldsOf, PROFILES } from '../../../static/js/prompt-studio/profiles.js';
import { compose } from '../../../static/js/prompt-studio/compose.js';
import {
    asksForModel, ENVIRONMENT_BY_KEY, ENVIRONMENTS, environmentOf, FAMILIES, FAMILY_BY_KEY, familyOf, hintsFor, MODE_BY_KEY, PRODUCTS, targetName,
} from '../../../static/js/prompt-studio/targets.js';
import { splitIntoFields } from '../../../static/js/prompt-studio/structure.js';
import { project } from './helpers.mjs';

test('a new project is empty, neutral and not stored anywhere', () => {
    const fresh = createProject();
    assert.ok(isEmpty(fresh));
    assert.equal(fresh.target.mode, 'chat');
    assert.equal(targetName(fresh.target), '');
    assert.deepEqual(hintsFor(fresh.target), []);
});

test('changes return a new project and leave the old one alone', () => {
    const before = createProject();
    const after = setField(before, 'task', 'Write');
    assert.equal(fieldValue(before, 'task'), '');
    assert.equal(fieldValue(after, 'task'), 'Write');
    assert.throws(() => setField(before, '__proto__', 'x'), /Unknown field/);
});

test('all eleven areas of use exist and are complete', () => {
    assert.deepEqual(PROFILES.map(({ key }) => key), [
        'general', 'writing', 'learning', 'research', 'summary', 'ideas', 'work', 'code', 'agent', 'data', 'image',
    ]);
    PROFILES.forEach((profile) => {
        const fields = fieldsOf(profile, 'advanced');
        assert.equal(new Set(fields).size, fields.length, `${profile.key} offers a field twice`);
        fields.forEach((key) => assert.ok(FIELD_BY_KEY[key], `${profile.key}: ${key}`));
        assert.ok(profile.basic.length >= 5 && profile.basic.length <= 9, `${profile.key} has a manageable start`);
        assert.ok(Object.keys(profile.needs).length >= 3 && profile.blocks.length >= 2);
        Object.keys(profile.needs).filter((key) => key !== 'examples')
            .forEach((key) => assert.ok(fields.includes(key), `${profile.key} checks ${key} without offering it`));
        [...Object.keys(profile.labels || {}), ...Object.keys(profile.headings || {})]
            .forEach((key) => assert.ok(fields.includes(key), `${profile.key}: ${key}`));
        profile.blocks.forEach((key) => {
            const block = BLOCKS.find((entry) => entry.key === key);
            assert.ok(fields.includes(block.field), `${profile.key}: block ${key} needs ${block.field}`);
        });
    });
});

test('prompt texts exist in both prompt languages', () => {
    const complete = (pair) => pair.en?.length && pair.de?.length;
    FIELDS.forEach((field) => {
        assert.ok(complete(field.heading || field.prefix), field.key);
        if (field.choices) assert.ok(complete(field.choices), field.key);
        assert.ok(GROUPS.some(({ key }) => key === field.group), field.key);
    });
    BLOCKS.forEach((block) => assert.ok(complete(block.text) && FIELD_BY_KEY[block.field], block.key));
});

test('every hint about a product names an official source and a date', () => {
    const official = /^https:\/\/(?:code\.claude\.com|platform\.claude\.com|learn\.chatgpt\.com|developers\.openai\.com|ai\.google\.dev|docs\.github\.com|github\.com\/google-gemini)\//;
    [...ENVIRONMENTS, ...FAMILIES].forEach((entry) => {
        assert.match(entry.source, official);
        assert.match(entry.checked, /^\d{4}-\d{2}-\d{2}$/);
        assert.ok(entry.version && entry.hints.length);
        entry.hints.forEach((hint) => {
            if (hint.source) assert.match(hint.source, official);
            if (hint.field) assert.ok(FIELD_BY_KEY[hint.field] || hint.field === 'examples', hint.field);
            assert.ok(hint.text().length > 20);
        });
        (entry.modes || []).forEach((mode) => assert.ok(MODE_BY_KEY[mode]));
    });
});

test('changing the area of use keeps everything and names what is no longer offered', () => {
    const writing = project({ task: 'Mail', keep: 'Names', textType: 'E-mail' }, { profile: 'writing' });
    const image = changeProfile(writing, 'image');
    assert.equal(image.target.mode, 'image');
    assert.deepEqual(image.fields, writing.fields);
    assert.deepEqual(unusedFields(image), ['textType']);
    const back = changeProfile(image, 'writing');
    assert.equal(back.target.mode, 'chat');
    assert.deepEqual(back.fields, writing.fields);
    // A mode the visitor chose is not overruled.
    assert.equal(changeProfile(changeTarget(writing, { mode: 'api' }), 'general').target.mode, 'api');
});

test('a tool sets what follows from it, and only the rest is asked', () => {
    const start = project({ task: 'Fix it' }, { profile: 'code' });
    const claude = changeTool(start, 'claude  Code');
    assert.equal(claude.target.mode, 'agent');
    assert.equal(environmentOf(claude.target).key, 'claude-code');
    assert.equal(familyOf(claude.target).key, 'claude');
    assert.equal(asksForModel(claude.target), false);
    assert.equal(targetName(changeTool(start, 'Claude Code').target), 'Claude Code');
    // A model that does not belong to the tool has no effect.
    assert.equal(familyOf(changeTarget(claude, { family: 'gpt' }).target).key, 'claude');
    // Taking the tool away takes back what it set.
    assert.deepEqual(changeTool(claude, '').target, start.target);
    const cursor = changeTarget(changeTool(start, 'Cursor'), { family: 'gpt' });
    assert.ok(asksForModel(cursor.target));
    assert.equal(targetName(cursor.target), 'Cursor · GPT');
    assert.equal(changeTool(cursor, 'Claude Code').target.family, '');
    // The same tool has another model for pictures.
    assert.equal(familyOf(changeTarget(changeTool(start, 'ChatGPT'), { mode: 'image' }).target).key, 'gpt-image');
    const unknown = changeTool(start, 'House assistant');
    assert.equal(asksForModel(unknown.target), false);
    assert.equal(unknown.target.mode, 'chat');
});

test('every known tool refers to things that exist, and each name to one tool', () => {
    const names = PRODUCTS.flatMap((entry) => entry.names);
    assert.equal(new Set(names).size, names.length);
    PRODUCTS.forEach((entry) => {
        entry.names.forEach((name) => assert.equal(name, name.toLowerCase()));
        assert.ok(!entry.mode || MODE_BY_KEY[entry.mode], entry.key);
        assert.ok(!entry.environment || ENVIRONMENT_BY_KEY[entry.environment], entry.key);
        (entry.families || []).forEach((family) => assert.ok(FAMILY_BY_KEY[family], entry.key));
        assert.ok(!(entry.families && entry.choice), entry.key);
    });
});

test('an order for an agent stays only where it fits', () => {
    const code = changeTarget(project({ task: 'x' }, { profile: 'code' }), { mode: 'agent' });
    assert.equal(changeProfile(code, 'writing').target.mode, 'chat');
    assert.equal(changeProfile(changeProfile(code, 'agent'), 'code').target.mode, 'agent');
    // The tool is an agent, whatever the area of use.
    assert.equal(changeProfile(changeTool(code, 'Claude Code'), 'writing').target.mode, 'agent');
});

test('an unused field can become a section of its own without loss', () => {
    const image = changeProfile(project({ priorKnowledge: '  E-mail\n    indented' }, { profile: 'learning' }), 'image');
    const moved = fieldToSection(image, 'priorKnowledge', 'Prior knowledge');
    assert.equal(fieldValue(moved, 'priorKnowledge'), '');
    assert.equal(moved.sections[0].text, '  E-mail\n    indented');
});

test('without room for another section the field keeps its text', () => {
    let full = project({ priorKnowledge: 'Stays' });
    for (let index = 0; index < LIMITS.sections; index += 1) full = addSection(full, { title: String(index) });
    const after = fieldToSection(full, 'priorKnowledge', 'Prior knowledge');
    assert.equal(after, full);
    assert.equal(fieldValue(after, 'priorKnowledge'), 'Stays');
    // With one place left it works.
    const room = fieldToSection({ ...full, sections: full.sections.slice(1) }, 'priorKnowledge', 'Prior knowledge');
    assert.equal(room.sections.at(-1).text, 'Stays');
});

test('several lines fit into an input of one line without running into each other', () => {
    assert.equal(fieldValue(project({ role: 'Reviewer\r\n\n  for beginners' }), 'role'), 'Reviewer; for beginners');
    const split = splitIntoFields(project({ base: '## Role\n- strict\n- kind\n\n## Task\nOne\nTwo' }, { mode: 'improve' }));
    assert.equal(fieldValue(split, 'role'), 'strict; kind');
    assert.equal(fieldValue(split, 'task'), 'One\nTwo');
});

test('switching between basic and advanced changes neither text nor prompt', () => {
    const full = project({ task: 'A', role: 'B', acceptance: 'C' }, { level: 'advanced' });
    assert.equal(compose({ ...full, level: 'basic' }).text, compose(full).text);
});

test('adding text never replaces what is there', () => {
    const start = project({ constraints: 'One', tone: 'Factual' });
    assert.equal(fieldValue(appendToField(start, 'constraints', 'Two'), 'constraints'), 'One\nTwo');
    assert.equal(fieldValue(appendToField(start, 'tone', 'short'), 'tone'), 'Factual; short');
});

test('sections can be moved and switched off; new ones land where they belong', () => {
    let current = project({ task: 'T', context: 'C', result: 'R' });
    const visible = ['task', 'context', 'result'];
    current = moveSection(current, 'result', -1, visible);
    const order = () => sectionOrder(current).filter((key) => visible.includes(key));
    assert.deepEqual(order(), ['task', 'result', 'context']);
    assert.deepEqual(moveSection(current, 'task', -1, order()), current);
    current = addSection(current, { title: 'Own', text: 'x' });
    assert.ok(sectionOrder(current).includes(`section:${current.sections[0].id}`));
    assert.equal(new Set(sectionOrder(current)).size, sectionOrder(current).length);
    current = toggleSection(current, 'context');
    assert.ok(!compose(current).text.includes('C\n') && fieldValue(current, 'context') === 'C');
    assert.ok(compose(toggleSection(current, 'context')).text.includes('## Context'));
});

test('limits hold', () => {
    let current = createProject();
    for (let index = 0; index < LIMITS.sections + 5; index += 1) current = addSection(current, { title: `${index}` });
    assert.equal(current.sections.length, LIMITS.sections);
});

test('improving keeps the pasted text unchanged', () => {
    const text = 'Line  \r\n\ttab {{x}} <b>ä</b>\n\n';
    const current = setField(startImproving(createProject(), text), 'base', 'other');
    assert.equal(current.original, text);
});
