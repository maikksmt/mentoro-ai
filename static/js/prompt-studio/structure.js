// Finding sections in a pasted prompt.
//
// Only lines that clearly are headings with a known name count: "## Context",
// "**Context:**", "Context:". Everything else stays where it is. This is
// recognising headings, not understanding text.

import { appendToField, fieldValue, setField } from './model.js';

const NAMES = {
    role: ['role', 'persona', 'rolle', 'perspektive'],
    task: ['task', 'goal', 'objective', 'instruction', 'instructions', 'aufgabe', 'ziel', 'auftrag', 'anweisung', 'anweisungen'],
    context: ['context', 'background', 'situation', 'starting point', 'kontext', 'hintergrund', 'ausgangslage'],
    audience: ['audience', 'target audience', 'zielgruppe', 'publikum'],
    tone: ['tone', 'style', 'tone and style', 'ton', 'stil', 'tonalität', 'ton und stil'],
    constraints: ['constraints', 'requirements', 'rules', 'requirements and limits', 'rahmenbedingungen', 'einschränkungen',
        'anforderungen', 'regeln', 'vorgaben'],
    nonGoals: ['non-goals', 'out of scope', 'not part of the task', 'nicht-ziele'],
    subtasks: ['steps', 'subtasks', 'schritte', 'teilaufgaben', 'arbeitsschritte'],
    approach: ['approach', 'vorgehen', 'vorgehensweise'],
    result: ['output', 'result', 'expected output', 'desired result', 'ausgabe', 'ergebnis', 'gewünschtes ergebnis'],
    answerFormat: ['format', 'output format', 'ausgabeformat'],
    sources: ['sources', 'quellen'],
    quality: ['quality', 'quality requirements', 'qualität', 'qualitätsanforderungen'],
    acceptance: ['acceptance criteria', 'done when', 'abnahmekriterien', 'akzeptanzkriterien', 'fertig, wenn'],
    tests: ['tests', 'tests and checks', 'tests und prüfungen'],
    material: ['material', 'input', 'data', 'text', 'ausgangsmaterial', 'eingabe', 'daten', 'ausgangstext'],
};
const KEY_BY_NAME = new Map(Object.entries(NAMES).flatMap(([key, names]) => names.map((name) => [name, key])));

const HEADING = /^\s{0,3}(?:#{1,6}\s+(?<hash>.+?)\s*#*|\*\*(?<bold>[^*]+)\*\*:?|(?<plain>[\p{L}][\p{L} ,-]{1,40}):)\s*$/u;
const INLINE = /^(?<name>[\p{L}][\p{L} -]{1,30}):\s+(?<rest>\S.*)$/u;

function headingKey(line) {
    const groups = line.match(HEADING)?.groups;
    if (!groups) return null;
    const name = (groups.hash || groups.bold || groups.plain).replace(/:$/, '').trim().toLocaleLowerCase('de');
    return KEY_BY_NAME.get(name) || null;
}

/** `{ rest, parts: [{ key, text }] }`; lines inside code fences are never headings. */
export function detectSections(text) {
    const rest = [];
    const parts = [];
    let current = null;
    let fence = '';
    text.replace(/\r\n?/g, '\n').split('\n').forEach((line) => {
        const mark = line.match(/^\s*(`{3,}|~{3,})/)?.[1];
        if (mark && (!fence || (mark[0] === fence[0] && mark.length >= fence.length))) fence = fence ? '' : mark;
        else if (!fence) {
            const key = headingKey(line);
            if (key) {
                current = { key, lines: [] };
                parts.push(current);
                return;
            }
            const inline = line.match(INLINE)?.groups;
            const inlineKey = inline && KEY_BY_NAME.get(inline.name.toLocaleLowerCase('de'));
            if (inlineKey) {
                current = { key: inlineKey, lines: [inline.rest], inline: true };
                parts.push(current);
                return;
            }
            // "Tone: factual" ends with its paragraph.
            if (current?.inline && !line.trim()) {
                current = null;
                if (!rest.at(-1)?.trim()) return;
            }
            // An unknown heading ends the known section; nobody can tell where it belongs.
            if (current && /^\s{0,3}#{1,6}\s/.test(line)) current = null;
        }
        (current?.lines || rest).push(line);
    });
    const clean = (lines) => lines.join('\n').replace(/^(?:[ \t]*\n)+/, '').replace(/\s+$/, '');
    return {
        rest: clean(rest),
        parts: parts.map(({ key, lines }) => ({ key, text: clean(lines) })).filter(({ text: body }) => body),
    };
}

/** Move recognised sections of the working version into their fields. */
export function splitIntoFields(project) {
    const { rest, parts } = detectSections(fieldValue(project, 'base'));
    if (!parts.length) return project;
    return parts.reduce((current, { key, text }) => appendToField(current, key, text), setField(project, 'base', rest));
}
