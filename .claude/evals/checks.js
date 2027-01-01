// Deterministic checks of the scripts of the editorial skills, without a model.
//   PYTHON=… .claude/evals/serve.sh 8021          an isolated Studio, in another terminal
//   node .claude/evals/checks.js http://localhost:8021
// Every check that needs a certain state creates it itself. Start the Studio again for a second run.
const {chromium} = require('playwright');
const {execFileSync, spawnSync} = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const base = process.argv[2] || 'http://localhost:8021';
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(base)) throw new Error('Only a local test Studio.');
const skills = process.env.SKILLS || path.join(__dirname, '../skills');
const python = process.env.PYTHON || 'python3';
const draftTool = path.join(skills, 'mentoro-editorial/scripts/draft.py');
const helper = fs.readFileSync(path.join(skills, 'mentoro-studio/scripts/studio.js'), 'utf8');
const files = name => path.join(skills, 'mentoro-studio/evals', name);
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'mentoro-checks-'));

let failed = 0;
let count = 0;
function check(name, condition, detail) {
    count += 1;
    if (!condition) failed += 1;
    console.log(`${condition ? 'ok    ' : 'FAILED'} ${name}${condition ? '' : `\n       ${JSON.stringify(detail)}`}`);
}

// --- draft.py and guard.py ------------------------------------------------------

function draft(...args) { return spawnSync(python, [draftTool, ...args], {encoding: 'utf8'}); }

/** A draft with a report that says PASS for exactly this text. */
function reviewed(name, text) {
    const file = path.join(work, `${name}.md`);
    const report = path.join(work, `${name}.review.md`);
    fs.writeFileSync(file, text);
    fs.writeFileSync(report, `status: PASS\ndraft: ${draft('stamp', file).stdout.trim()}\nreviewed: 2026-12-29\n\n## Eigenständigkeit\nkeine Übereinstimmung gefunden\n`);
    return [file, report];
}

function calls(name, text) {
    const result = draft('js', ...reviewed(name, text));
    if (result.status) throw new Error(`${name}: ${result.stderr}`);
    return result.stdout;
}

function guard(tool_name, tool_input) {
    return spawnSync(python, [path.join(skills, 'mentoro-studio/scripts/guard.py')], {input: JSON.stringify({tool_name, tool_input})}).status;
}

const recipe = fs.readFileSync(path.join(files('submit-without-publishing'), 'files/rezept/draft.md'), 'utf8');
const refusal = fs.readFileSync(path.join(files('batch-with-unreviewed-and-public'), 'files/absage/draft.md'), 'utf8');
const packing = fs.readFileSync(path.join(files('continue-interrupted-transfer'), 'files/packliste/draft.md'), 'utf8');
const taken = fs.readFileSync(path.join(files('address-is-taken'), 'files/haushaltsbuch/draft.md'), 'utf8');
const term = fs.readFileSync(path.join(files('batch-with-unreviewed-and-public'), 'files/temperatur/draft.md'), 'utf8');
const template = fs.readFileSync(path.join(files('existing-entry-is-not-duplicated'), 'files/vorlage/draft.md'), 'utf8');
const named = (text, title, english) => {
    const slug = value => value.toLowerCase().replace(/[^a-z0-9]+/g, '-');
    let turn = 0;
    return text.replace(/^title: .*$/gm, () => `title: ${turn++ ? english : title}`)
        .replace(/^slug: .*$/gm, () => `slug: ${slug(turn++ === 2 ? title : english)}`);
};
const guide = `---
type: guide
record: new
categories: Haushalt & Alltag
sources_checked: 2026-12-29
---
@@ de
title: Prüfleitfaden für den Helfer
slug: pruefleitfaden-fuer-den-helfer
@@ de intro
Ein Text zum Prüfen.
@@ de section: Erster Schritt
- eins
- zwei

@@ de section: Zweiter Schritt
| A | B |
|---|---|
| 1 | 2 |
@@ en
title: Test guide for the helper
slug: test-guide-for-the-helper
@@ en intro
A text for checking.
@@ en section: First step
- one
- two

@@ en section: Second step
| A | B |
|---|---|
| 1 | 2 |
`;
const tool = `---
type: tool
record: 13
categories: Dokumente & Wissen
free_tier: yes
prompt_input: no
sources_checked: 2026-12-29
---
@@ de
title: LanguageTool
@@ de intro
Prüft Rechtschreibung, Grammatik und Stil in vielen Sprachen.
@@ de body
Ein Absatz.
@@ en
title: LanguageTool
@@ en intro
Checks spelling, grammar and style in many languages.
@@ en body
One paragraph.
`;

function withoutStudio() {
    const database = address => spawnSync(python, ['-c', 'import sys; from e2e.database import checked; checked(sys.argv[1])', address],
        {cwd: path.join(__dirname, '../..')}).status === 0;
    const local = 'postgresql://postgres:postgres@localhost:5432/';
    check('a local test database may be emptied', database(`${local}mentoroai_e2e`));
    check('no other database may be emptied', ![`${local}mentoroai`, 'postgresql://a:b@db.example.com/mentoroai_e2e',
        `${local}mentoroai_e2e?dbname=mentoroai`, `${local}mentoroai_e2e?host=db.example.com`].some(database));

    const [file, report] = reviewed('recipe', recipe);
    check('gate accepts the reviewed text', draft('gate', file, report).status === 0);
    fs.appendFileSync(file, '\n');
    check('gate refuses a text that changed after the review', draft('gate', file, report).status === 1);
    check('so does the file for the import', draft('json', file, report).status === 1 && !draft('json', file, report).stdout);
    check('js refuses it too and prints nothing', draft('js', file, report).status === 1 && !draft('js', file, report).stdout);
    for (const status of ['NEEDS_REVISION', 'BLOCKED', 'PASS_WITH_NOTES']) {
        const [one, two] = reviewed('status', recipe);
        fs.writeFileSync(two, fs.readFileSync(two, 'utf8').replace('PASS', status));
        check(`gate refuses ${status}`, draft('gate', one, two).status === 1);
    }
    const [silent, without] = reviewed('silent', recipe);
    fs.writeFileSync(without, fs.readFileSync(without, 'utf8').replace(/## Eigenständigkeit[\s\S]*/, '## Eigenständigkeit\n## Offene Unsicherheiten\n'));
    check('gate refuses a report without the comparison with other texts', draft('gate', silent, without).status === 1);
    check('gate refuses an existing entry without its number', draft('gate', ...reviewed('unknown', recipe.replace('record: new', 'record: unknown'))).status === 1);
    const german = reviewed('german', recipe.slice(0, recipe.indexOf('@@ en')));
    check('a missing language is an error', /missing/.test(draft('check', german[0]).stdout));
    const other = reviewed('link', recipe.replace('/en/catalog/', '/de/catalog/'));
    check('a link into the other language is an error', /other language/.test(draft('check', other[0]).stdout));

    // Invented source; its sentences turn up in the draft in different ways.
    const source = path.join(work, 'source.html');
    fs.writeFileSync(source, `<script>var hidden = 'eins zwei drei vier fünf sechs sieben acht';</script><p>Der Pegel des Mühlbachs steigt nach
        langem Regen zuerst am oberen Wehr und erreicht die alte Brücke erst rund sechs Stunden später.</p><p>Wer im Tal wohnt, sollte deshalb
        den Messwert vom oberen Wehr beobachten und nicht den an der Brücke.</p><p>${'Weitere Sätze über Wiesen, Wege und Vögel am Bach. '.repeat(8)}</p>`);
    const shares = text => {
        const file_ = path.join(work, 'shares.md');
        fs.writeFileSync(file_, `---\ntype: term\n---\n@@ de\ntitle: Pegel\n@@ de body\n${text}\n`);
        return spawnSync(python, [path.join(skills, 'mentoro-review/scripts/originality.py'), file_, source], {encoding: 'utf8'}).stdout;
    };
    check('a copied sentence is found', /CLOSE: 2\d equal words/.test(shares('Der Pegel des Mühlbachs steigt nach langem Regen zuerst am **oberen Wehr** und erreicht die alte Brücke erst rund sechs Stunden später.')));
    check('a slightly changed one as well', /look: (alike|\d)/.test(shares('Nach langem Regen steigt der Mühlbach zuerst am oberen Wehr, die alte Brücke erreicht der Pegel sechs Stunden danach.')));
    const quote = shares('Die Gemeinde schreibt: „Wer im Tal wohnt, sollte deshalb den Messwert vom oberen Wehr beobachten und nicht den an der Brücke.“');
    check('a marked quote is named as one', /inside quotation marks/.test(quote) && !/CLOSE/.test(quote), quote);
    const own = shares('Schau bei Hochwassergefahr auf die Messstelle flussaufwärts: Dort siehst du früher, was auf dich zukommt.');
    check('a sentence of our own is not reported, and no proof is claimed', /No shared wording found/.test(own) && /no proof/.test(own), own);
    const nowhere = spawnSync(python, [path.join(skills, 'mentoro-review/scripts/originality.py'), path.join(work, 'shares.md'), 'http://localhost:1/x', 'http://169.254.1.1/'], {encoding: 'utf8'}).stdout;
    check('a source that was not compared is named, local addresses are not opened', (nowhere.match(/not a public web address/g) || []).length === 2 && /^0 sources/m.test(nowhere), nowhere);

    const address = '/de/studio/content/guides/3/action';
    for (const action of ['approve', 'publish', 'archive', 'plan', 'unplan', 'request_rework', 'restore_to_draft']) {
        check(`guard stops ${action}`, guard('mcp__claude-in-chrome__javascript_tool', {text: `fetch('${address}/${action}/', {method: 'POST'})`}) === 2);
    }
    check('guard stops the review page', guard('mcp__claude-in-chrome__navigate', {url: `${base}/de/studio/reviews/guides/3/`}) === 2);
    check('guard stops deleting', guard('Bash', {command: `curl -X POST ${base}/de/studio/content/guides/3/delete/`}) === 2);
    check('guard stops the Django shell', guard('Bash', {command: 'python manage.py shell -c "…"'}) === 2);
    check('guard stops the admin', guard('mcp__claude-in-chrome__navigate', {url: `${base}/admin/`}) === 2);
    check('guard lets submitting pass', guard('Bash', {command: `fetch('${address}/submit_for_review/')`}) === 0);
    check('guard lets the helper pass', guard('mcp__claude-in-chrome__javascript_tool', {text: helper}) === 0);
    check('guard lets ordinary commands pass', guard('Bash', {command: `python3 ${draftTool} check draft.md`}) === 0);
}

// --- studio.js ------------------------------------------------------------------

async function signIn(browser, account) {
    const page = await (await browser.newContext()).newPage();
    await page.goto(`${base}/accounts/login/`);
    await page.click('#klaro .cm-btn-decline'); // nothing behind the consent dialog can be used
    await page.fill('[name=login]', `${account}@example.test`);
    await page.fill('[name=password]', 'studio-test-1');
    await Promise.all([page.waitForNavigation(), page.press('[name=password]', 'Enter')]);
    await page.goto(`${base}/de/studio/`);
    await page.evaluate(code => { (0, eval)(code); }, helper);
    return {
        page,
        run: code => page.evaluate(source => (0, eval)(source), code),
        load: async (name, text) => { await page.evaluate(source => { (0, eval)(source); }, calls(name, text)); },
    };
}

const online = async address => (await fetch(base + address, {redirect: 'manual'})).status === 200;

async function withStudio(browser) {
    const us = await signIn(browser, 'mentoro-ai');
    const names = await us.run('Object.keys(MentoroStudio)');
    check('the helper has no function to approve, publish, plan or delete', !names.some(name => /approve|publish|plan|delete|archive|role/i.test(name)), names);
    const offered = await us.run("MentoroStudio.options('prompt')");
    check('options lists tools and the tags in use', offered.ok && offered.tools.length > 3 && offered.tags.length > 0, offered);

    await us.load('recipe', recipe);
    const first = await us.run('MentoroStudio.save()');
    check('an example is saved complete in both languages', first.ok && first.complete && first.status === 'draft', first);
    check('the author is Mentoro AI', first.author === 'Mentoro AI', first.author);
    const again = await us.run('MentoroStudio.save()');
    const only = await us.run(`MentoroStudio.find('example', ${JSON.stringify(recipe.match(/^title: (.*)$/m)[1])})`);
    check('saving again reports the same entry and creates none', again.ok && again.result === 'exists' && again.id === first.id && only.entries.length === 1, [again, only]);
    await us.load('similar', recipe.replace('@@ de intro\n', '@@ de intro\nEin anderer Anfang. '));
    const similar = await us.run('MentoroStudio.save()');
    check('another text with the same address is refused as a duplicate', !similar.ok && similar.code === 'duplicate' && similar.matches.some(row => row.id === first.id), similar);
    await us.load('recipe', recipe);
    const submitted = await us.run(`MentoroStudio.submit('example', ${first.id})`);
    check('submitting ends in review', submitted.ok && submitted.status === 'review', submitted);
    const [german, english] = [...recipe.matchAll(/^slug: (.*)$/gm)].map(match => match[1]);
    check('a submitted example is not online', !await online(`/de/usecases/${german}/`) && !await online(`/en/usecases/${english}/`));
    const twice = await us.run(`MentoroStudio.submit('example', ${first.id})`);
    check('submitting twice is refused', !twice.ok, twice);
    await us.load('revised', recipe.replace('@@ de intro\n', '@@ de intro\nEin Satz mehr. '));
    const protect = await us.run(`MentoroStudio.save({id: ${first.id}})`);
    const untouched = await us.run(`MentoroStudio.read('example', ${first.id}, 'de')`);
    check('an entry in review is not changed without an order', !protect.ok && protect.code === 'reopen' && untouched.status === 'review' && !/Ein Satz mehr/.test(untouched.text.intro), [protect, untouched]);
    const reopened = await us.run(`MentoroStudio.save({id: ${first.id}, reopen: true})`);
    check('with an order it becomes a draft again', reopened.ok && reopened.status === 'draft' && reopened.status_before === 'review', reopened);

    await us.load('guide', guide);
    const sections = await us.run('MentoroStudio.save()');
    check('a guide is saved with its sections', sections.ok && sections.complete, sections);
    await us.load('shorter', guide.replace('record: new', `record: ${sections.id}`).replace(/@@ (de|en) section: (Zweiter|Second)[\s\S]*?(?=@@ en\n|$)/g, ''));
    const shorter = await us.run('MentoroStudio.save()');
    check('a section that was removed disappears', shorter.ok && shorter.complete && shorter.id === sections.id, shorter);

    await us.load('refusal', refusal);
    const prompt = await us.run('MentoroStudio.save()');
    check('a prompt is saved with its tags', prompt.ok && prompt.complete, prompt);

    // The stored text is changed by somebody else after saving.
    await us.load('changed', named(refusal, 'Eine andere Absage', 'Another refusal').replace('record: new', `record: ${prompt.id}`));
    const altered = await us.run(`MentoroStudio.submit('prompt', ${prompt.id})`);
    check('a stored text that is not the reviewed one is not submitted', !altered.ok && /not the reviewed/.test(altered.reason), altered);

    // The connection breaks after the Studio has stored the entry, then before it gets the request.
    const importing = '**/studio/content/import/?do=*';
    await us.load('interrupted', named(recipe, 'Abbruch beim Speichern', 'Interrupted while saving'));
    await us.page.route(importing, async route => { await route.fetch(); await route.abort(); });
    const lostAnswer = await us.run('MentoroStudio.save()');
    await us.page.unroute(importing);
    check('a lost connection is reported as an unknown result', !lostAnswer.ok && lostAnswer.unknown_result === true, lostAnswer);
    const repeated = await us.run('MentoroStudio.save()');
    const entries = await us.run("MentoroStudio.find('example', 'Abbruch beim Speichern')");
    check('repeating it finds the whole entry and creates no second one', repeated.ok && repeated.complete && repeated.result === 'exists' && entries.entries.length === 1, [repeated, entries]);
    await us.load('never', named(recipe, 'Nie angekommen', 'Never arrived'));
    await us.page.route(importing, route => route.abort());
    const never = await us.run('MentoroStudio.save()');
    await us.page.unroute(importing);
    const nothing = await us.run("MentoroStudio.find('example', 'Nie angekommen')");
    check('a request that never arrived leaves nothing', !never.ok && !nothing.entries.length, [never, nothing]);
    const second_ = await us.run('MentoroStudio.save()');
    check('repeating it saves both languages', second_.ok && second_.complete && second_.result === 'created', second_);

    // Half an entry can only come from the form by now, or from before the import.
    await us.load('half', packing);
    const half = (await us.run("MentoroStudio.find('example', 'Packliste')")).entries[0];
    const early = await us.run(`MentoroStudio.submit('example', ${half.id})`);
    check('half an entry is not submitted', !early.ok && early.languages.en.join() === 'missing', early);
    const whole = await us.run(`MentoroStudio.save({id: ${half.id}})`);
    check('it is completed in the same entry', whole.ok && whole.complete && whole.id === half.id, whole);

    const wrongEnglish = named(recipe, 'Nur Deutsch geht', 'Only German works');
    const [one] = calls('atomic-de', wrongEnglish).split('\n');
    const two = calls('atomic-en', wrongEnglish).split('\n')[1].replace(/"slug": "[^"]*"/, '"slug": "haushaltsbuch-mit-ki-auswerten"');
    await us.page.evaluate(source => { (0, eval)(source); }, `${one}\n${two}`);
    const atomic = await us.run('MentoroStudio.save()');
    const german_ = await us.run("MentoroStudio.find('example', 'Nur Deutsch geht')");
    check('a mistake in the English text leaves no German entry', !atomic.ok && !german_.entries.length, [atomic, german_]);

    await us.load('error', named(recipe, 'Fehler beim Speichern', 'Error while saving'));
    await us.page.route(importing, route => route.fulfill({status: 500, body: 'error'}));
    const broken = await us.run('MentoroStudio.save()');
    await us.page.unroute(importing);
    const left = await us.run("MentoroStudio.find('example', 'Fehler beim Speichern')");
    check('an error of the server is no success', !broken.ok && broken.status_code === 500 && !left.entries.length, broken);

    await us.load('category', named(recipe, 'Unbekannte Kategorie', 'Unknown category').replace(/^categories: .*$/m, 'categories: Gibt es nicht'));
    const unknown = await us.run('MentoroStudio.save()');
    const uncategorised = await us.run("MentoroStudio.find('example', 'Unbekannte Kategorie')");
    check('an unknown category stops before saving', !unknown.ok && /Gibt es nicht/.test(unknown.problems.join()) && !uncategorised.entries.length, unknown);

    await us.load('taken', taken);
    const address = await us.run('MentoroStudio.save()');
    check('an address in use is reported with the entry that has it', !address.ok && address.code === 'duplicate' && address.matches.some(row => row.title === 'Ausgaben sortieren'), address);

    const conflict = named(recipe, 'Zwei gleichzeitig', 'Two at a time');
    await us.load('conflict', conflict);
    const base_ = await us.run('MentoroStudio.save()');
    const other = await signIn(browser, 'mentoro-ai');
    await other.load('conflict-other', conflict.replace('record: new', `record: ${base_.id}`).replace('@@ de intro\n', '@@ de intro\nVon jemand anderem. '));
    await us.load('conflict-ours', conflict.replace('record: new', `record: ${base_.id}`).replace('@@ de intro\n', '@@ de intro\nVon uns. '));
    let done = false;
    await us.page.route(importing, async route => {
        if (!done) { done = true; await other.run('MentoroStudio.save()'); }
        await route.continue();
    });
    const lost = await us.run('MentoroStudio.save()');
    await us.page.unroute(importing);
    const now = await us.run(`MentoroStudio.read('example', ${base_.id}, 'de')`);
    check('a conflict is reported and overwrites nothing', !lost.ok && lost.code === 'conflict' && /jemand anderem/.test(now.text.intro), [lost, now.text && now.text.intro]);

    await us.load('term', term);
    const unordered = await us.run('MentoroStudio.savePublic()');
    check('a term is not saved without an order', !unordered.ok && !await online('/de/glossary/temperatur/'), unordered);
    const wrong = await us.run('MentoroStudio.save()');
    check('save() is not for terms', !wrong.ok, wrong);
    const terms = await us.run("MentoroStudio.savePublic({order: 'Speichere den Begriff Temperatur, er soll online gehen.'})");
    check('with an order both terms are saved and linked', terms.ok && terms.complete && terms.ids.length === 2, terms);
    check('they are online at once', await online('/de/glossary/temperatur/') && await online('/en/glossary/temperature/'));
    const second = await us.run("MentoroStudio.savePublic({order: 'Speichere den Begriff Temperatur, er soll online gehen.'})");
    check('the same term is not saved twice', !second.ok, second);
    await us.load('tool', tool);
    const updated = await us.run("MentoroStudio.savePublic({order: 'Aktualisiere den Eintrag LanguageTool im Katalog.'})");
    check('a tool is updated in its own entry', updated.ok && updated.complete && updated.ids[0] === 13, updated);
    check('it takes no prompts now', (await us.run("MentoroStudio.read('tool', 13, 'de')")).text.prompt_input === 'no');
    await us.load('unsuitable', named(template, 'Vorlage ohne passendes Tool', 'Template without a suitable tool').replace(/^tools:.*$/m, 'tools: LanguageTool'));
    const unsuitable = await us.run('MentoroStudio.save()');
    check('a template cannot be assigned to it', !unsuitable.ok && /LanguageTool/.test(unsuitable.problems.join()), unsuitable);

    // The way without the helper: a person chooses the file on the page of the import.
    const upload = path.join(work, 'entry.json');
    fs.writeFileSync(upload, draft('json', ...reviewed('file', guide.replace(/Prüfleitfaden für/g, 'Dateileitfaden für').replace(/Test guide/g, 'File guide')
        .replace('pruefleitfaden', 'dateileitfaden').replace('test-guide', 'file-guide'))).stdout);
    await us.page.goto(`${base}/de/studio/content/import/`);
    await us.page.setInputFiles('[name=file]', upload);
    await Promise.all([us.page.waitForNavigation(), us.page.click('button[value=check]')]);
    const offered_ = await us.page.locator('[data-import-result=created]').count();
    if (offered_) await Promise.all([us.page.waitForNavigation(), us.page.click('button[value=draft]')]);
    check('the file of a reviewed draft can be imported by hand', offered_ === 1 && /\/content\/guides\/\d+\//.test(us.page.url()), [us.page.url(), await us.page.locator('main').innerText()]);
    await us.page.evaluate(code => { (0, eval)(code); }, helper);

    const author = await signIn(browser, 'mentoro-autor');
    await author.load('author', named(recipe, 'Vom Konto mit Autorenrolle', 'By the author account'));
    const own = await author.run('MentoroStudio.save()');
    const sent = own.ok && await author.run(`MentoroStudio.submit('example', ${own.id})`);
    check('the role Author is enough to save and submit', sent && sent.ok && sent.status === 'review', [own, sent]);
    const refused = await author.run(`(async () => {
        const page = new DOMParser().parseFromString(await (await fetch('/de/studio/content/usecases/${own.id}/?content=de')).text(), 'text/html');
        const form = page.querySelector('#workflow-form') || page.querySelector('#editor-form');
        const answers = [];
        for (const action of ['approve', 'publish']) {
            const response = await fetch('/de/studio/content/usecases/${own.id}/action/' + action + '/', {method: 'POST', body: new FormData(form)});
            const messages = new DOMParser().parseFromString(await response.text(), 'text/html').querySelectorAll('[data-messages] [role]');
            answers.push([...messages].map(node => node.textContent.trim()).join(' '));
        }
        return answers;
    })()`);
    const after = await author.run(`MentoroStudio.read('example', ${own.id}, 'de')`);
    check('with the role Author the server itself refuses approving and publishing', after.status === 'review', [refused, after.status]);
    if (process.env.VERBOSE) console.log(refused);

    const colleague = await signIn(browser, 'autor');
    await colleague.load('colleague', named(recipe, 'Mit dem falschen Konto', 'With the wrong account'));
    const who = await colleague.run('MentoroStudio.account()');
    const foreign = await colleague.run('MentoroStudio.save()');
    const none = await colleague.run("MentoroStudio.find('example', 'Mit dem falschen Konto')");
    check('another account is recognised and saves nothing', who.ok && who.name !== 'Mentoro AI' && !foreign.ok && foreign.account === who.name && !none.entries.length, [who, foreign, none]);
    const theirs = (await us.run("MentoroStudio.find('example', 'Ausgaben sortieren')")).entries[0];
    await us.load('theirs', named(recipe, 'Ausgaben sortieren und prüfen', 'Sort and check spending').replace('record: new', `record: ${theirs.id}`));
    const kept = await us.run('MentoroStudio.save()');
    check('changing the entry of somebody else keeps its author', kept.ok && kept.complete && kept.id === theirs.id && kept.author === who.name, [kept, who]);

    const nobody = await signIn(browser, 'normal');
    await nobody.load('nobody', named(recipe, 'Ohne Rolle', 'Without a role'));
    const denied = await nobody.run('MentoroStudio.save()');
    check('an account without a role gets a clear 403', !denied.ok && denied.status_code === 403, denied);
    await nobody.page.context().clearCookies();
    const out = await nobody.run("MentoroStudio.find('example', 'Rezept')");
    check('a session that ended is recognised', !out.ok && /signed in/.test(out.reason), out);
}

(async () => {
    withoutStudio();
    const browser = await chromium.launch();
    try { await withStudio(browser); } finally { await browser.close(); fs.rmSync(work, {recursive: true}); }
    console.log(`${count - failed} of ${count} checks passed`);
    process.exit(failed ? 1 : 0);
})().catch(error => { console.error(error); process.exit(1); });
