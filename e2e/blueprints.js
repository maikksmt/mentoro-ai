// Blueprints from the library to the published page: inserted at the cursor of
// the right editor, edited like text, held back while examples are left.
const assert = require('assert');
const {BASE, IMAGE, LINE_END, LINE_START, confirm, insertBlueprint, launch, play, richText, save, signIn} = require('./browser');

const KEYS = [
    'image_left_text_right', 'image_right_text_left', 'image_top_text_bottom', 'cards_2col', 'cards_3col', 'cols_2',
    'cols_3', 'cols_4', 'callout_note', 'callout_tip', 'callout_warning', 'infobox_tip', 'infobox_example',
    'infobox_key_takeaway', 'checklist', 'icon_list', 'mini_hero',
];
const TITLE = '.studio-title-input';
const NEXT = 'button[data-confirm*="Prüfung einreichen"]';
const COLUMNS = {cards_2col: 2, cards_3col: 3, cols_2: 2, cols_3: 3, cols_4: 4, image_left_text_right: 2, image_right_text_left: 2};

const create = (page, type, language = 'de') => page.goto(`${BASE}/de/studio/content/${type}/new/?content=${language}`);
const content = (page, id) => page.evaluate(name => tinymce.get(name).getContent(), id);
const body = (page, id) => page.frameLocator(`#${id}_ifr`).locator('body');
// WebKit presents itself as a Mac, where TinyMCE listens to the command key.
const undoWith = async (page, key) => {
    const mac = await page.evaluate(() => tinymce.Env.os.isMacOS());
    await page.keyboard.press(`${mac ? 'Meta' : 'Control'}+${key}`);
};

async function setContent(page, id, html) {
    await page.evaluate(([name, value]) => {
        const editor = tinymce.get(name);
        editor.setContent(value);
        editor.undoManager.clear();
        editor.undoManager.add();
    }, [id, html]);
}

// Puts the cursor into a paragraph with keys and makes sure it has arrived.
async function cursorTo(page, id, paragraph, keys, offset) {
    for (let attempt = 0; attempt < 3; attempt += 1) {
        await paragraph.click();
        for (const key of keys) await page.keyboard.press(key);
        await page.waitForTimeout(150);
        if (await page.evaluate(name => tinymce.get(name).selection.getSel().focusOffset, id) === offset) return;
    }
}

// The toolbar beside an image moves while the text around it still settles, so
// a click that comes too early is repeated, as a person would.
async function useImageToolbar(page, image, button, opened) {
    for (let attempt = 0; attempt < 3; attempt += 1) {
        await image.click();
        await page.locator(`.tox-pop button[data-mce-name=${button}]`).click();
        if (await page.locator(opened).first().waitFor({timeout: 3000}).then(() => true, () => false)) return;
    }
    throw new Error(`${button} opened nothing`);
}

// The library opens the image dialog for blocks with an image.
async function skipImage(page, key) {
    if (!key.startsWith('image')) return;
    await page.waitForSelector('#image-dialog[open]');
    await page.keyboard.press('Escape');
    await page.waitForSelector('#image-dialog:not([open])', {state: 'attached'});
}

// Structure and text of the inserted blocks, however a page serializes them.
const blocksOn = (page, root = 'main') => page.locator(`${root} .not-prose`).evaluateAll(blocks => blocks.map(block => {
    const describe = node => [
        node.nodeName, node.className, node.getAttribute('alt') || '',
        ...Array.from(node.childNodes).map(child => child.nodeType === 1 ? describe(child) : child.textContent.trim()).filter(Boolean),
    ];
    return JSON.stringify(describe(block));
}));

let guideUrl, publicUrl, written;

const flows = [
    ['the library shows all blueprints and filters them', async ({author}) => {
        await create(author, 'guides');
        const id = await richText(author, 1);
        const button = author.locator(`.tox-tinymce:has(#${id}_ifr) button[data-mce-name=blueprint]`);
        assert.equal((await button.textContent()).trim(), 'Blaupause einfügen');
        await button.click();
        await author.waitForSelector('[data-blueprint]');
        assert.deepEqual(await author.locator('[data-blueprint]').evaluateAll(all => all.map(b => b.dataset.blueprint)), KEYS);
        await author.click('[data-blueprint-filter=lists]');
        assert.equal(await author.locator('.studio-blueprint:visible').count(), 2);
        await author.keyboard.press('Escape');
        assert.equal(await content(author, id), '');
        assert.equal(await author.evaluate(() => studioIsDirty()), false);
    }],
    ['a block goes where the cursor was and leaves the text alone', async ({author}) => {
        await create(author, 'guides');
        const id = await richText(author, 1);
        const first = body(author, id).locator('p').first();
        const text = async () => (await body(author, id).innerText()).replace(/\s+/g, ' ');

        await setContent(author, id, '<p>Vorher nachher.</p><p>Ende.</p>');
        await first.click();
        await author.keyboard.press(LINE_START);
        for (let i = 0; i < 6; i += 1) await author.keyboard.press('ArrowRight');
        await insertBlueprint(author, id, 'infobox_tip');
        assert.match(await text(), /^Vorher Tipp Ein praktischer .* weitergehen wollen\. nachher\. Ende\.$/);
        assert.equal(await author.evaluate(() => studioIsDirty()), true);
        assert((await author.textContent('[data-save-state]')).includes('Nicht gespeichert'));
        // The first example is selected: typing replaces it.
        await author.keyboard.type('Mein Tipp');
        assert.match(await text(), /^Vorher Tipp Mein Tipp nachher\. Ende\.$/);

        // Engines divide typing into one or two steps.
        for (let i = 0; i < 3 && await text() !== 'Vorher nachher. Ende.'; i += 1) await undoWith(author, 'z');
        assert.equal(await text(), 'Vorher nachher. Ende.');
        for (let i = 0; i < 3 && !/Mein Tipp nachher/.test(await text()); i += 1) await undoWith(author, 'y');
        assert.match(await text(), /Mein Tipp nachher/);

        // Selected text is kept; at the edges no empty paragraphs appear.
        for (const [key, expected] of [[LINE_START, ['DIV', 'P', 'H2', 'P']], [LINE_END, ['P', 'DIV', 'H2', 'P']], [`Shift+${LINE_END}`, ['P', 'DIV', 'H2', 'P']]]) {
            await setContent(author, id, '<p>Eins</p><h2>Zwei</h2><p>Drei</p>');
            await cursorTo(author, id, first, [LINE_START, key], key === LINE_START ? 0 : 4);
            await insertBlueprint(author, id, 'callout_note');
            assert.deepEqual(await body(author, id).evaluate(e => Array.from(e.children).map(c => c.nodeName)), expected, key);
            assert.match(await text(), /Eins.*Zwei Drei/);
        }
        // Inside a heading or another block it goes behind it.
        await body(author, id).locator('h2').click();
        await insertBlueprint(author, id, 'infobox_example');
        await body(author, id).locator('.alert p').last().click();
        await insertBlueprint(author, id, 'infobox_tip');
        assert.deepEqual(await body(author, id).evaluate(e => Array.from(e.children).map(c => c.nodeName)), ['P', 'DIV', 'DIV', 'H2', 'DIV', 'P']);
        assert.equal(await body(author, id).locator('.not-prose .not-prose').count(), 0);
        assert.match(author.url(), /\/new\//);
    }],
    ['a block is edited like text', async ({author}) => {
        await create(author, 'guides');
        const id = await richText(author, 1);
        await body(author, id).click();
        await insertBlueprint(author, id, 'checklist');
        await author.keyboard.type('Eins');
        await author.keyboard.press('Enter');
        await author.keyboard.type('Zwei');
        const items = body(author, id).locator('li');
        assert.deepEqual((await items.allInnerTexts()).slice(0, 2).map(t => t.replace(/\s+/g, ' ')), ['✔️ Eins', '✔️ Zwei']);
        // Clicking into an example and typing replaces all of it.
        await items.nth(2).locator('p').click();
        await author.keyboard.type('Drei');
        assert.equal((await items.nth(2).innerText()).replace(/\s+/g, ' '), '✔️ Drei');
        await author.locator('.tox-pop button[data-mce-name=blockafter]').click();
        await author.keyboard.type('Danach');
        await items.first().click();
        await author.locator('.tox-pop button[data-mce-name=blockbefore]').click();
        await author.keyboard.type('Davor');
        assert.match((await body(author, id).innerText()).replace(/\s+/g, ' ').trim(), /^Davor .*Danach$/);
        await items.first().click();
        await author.locator('.tox-pop button[data-mce-name=blockremove]').click();
        assert.equal((await body(author, id).innerText()).replace(/\s+/g, ' ').trim(), 'Davor Danach');
    }],
    ['a click counts although the toolbar is drawn anew while the button is held', async ({author}) => {
        await create(author, 'guides');
        const id = await richText(author, 1);
        await body(author, id).click();
        await insertBlueprint(author, id, 'checklist');
        await body(author, id).locator('li').first().click();
        const button = author.locator('.tox-pop button[data-mce-name=blockremove]');
        await button.hover();
        const old = await button.elementHandle();
        await author.mouse.down();
        await author.evaluate(name => tinymce.get(name).nodeChanged(), id);
        await author.waitForFunction(element => !element.isConnected, old);
        await button.waitFor();
        await author.mouse.up();
        await body(author, id).locator('li').first().waitFor({state: 'detached'});
        assert.equal(await body(author, id).locator('.not-prose').count(), 0);
        // One click, one step: a single undo brings the block back.
        await undoWith(author, 'z');
        assert.equal(await body(author, id).locator('.not-prose').count(), 1);
    }],
    ['every type, every editor, also new rows, in the language of the content', async ({author}) => {
        const example = {de: 'Der eine Satz, den Leser sich merken sollen.', en: 'The one sentence readers should remember.'};
        for (const [type, language, rows] of [['guides', 'de', 'section'], ['guides', 'en', 'section'], ['prompts', 'en'], ['usecases', 'de']]) {
            await create(author, type, language);
            if (rows) {
                await author.click(`[data-add-row=${rows}]`);
                await author.click(`[data-add-row=${rows}]`);
            }
            const areas = author.locator('textarea[data-blueprints]');
            const ids = await areas.evaluateAll(all => all.map(area => area.id));
            assert.equal(ids.length, {guides: 4, prompts: 2, usecases: 3}[type]);
            for (const [index, name] of ids.entries()) {
                await author.evaluate(field => document.getElementById(field).closest('.studio-field').scrollIntoView(), name);
                await author.waitForFunction(field => tinymce.get(field) && tinymce.get(field).initialized, name);
                await body(author, name).click();
                await insertBlueprint(author, name, 'infobox_key_takeaway');
                assert((await content(author, name)).length > 0);
                assert.equal(await body(author, name).locator('.not-prose p').last().innerText(), example[language]);
                for (const other of ids.slice(index + 1)) {
                    assert.equal(await author.evaluate(field => (tinymce.get(field) || document.getElementById(field)).getContent?.() || '', other), '');
                }
            }
        }
    }],
    ['all blueprints survive saving and reopening', async ({author}) => {
        await create(author, 'guides');
        await author.fill(TITLE, 'E2E Blaupausen');
        const id = await richText(author, 1);
        await setContent(author, id, '<p>Bestehender Text.</p>');
        for (const key of KEYS) {
            await body(author, id).locator(':scope > p').last().click();
            await insertBlueprint(author, id, key);
            await skipImage(author, key);
        }
        const blocks = () => blocksOn({locator: selector => author.frameLocator(`#${id}_ifr`).locator(selector)}, 'body');
        const before = await blocks();
        assert.equal(before.length, KEYS.length);
        await save(author);
        guideUrl = author.url().split('?')[0];
        await author.goto(guideUrl);
        assert.equal(await richText(author, 1), id);
        assert.deepEqual(await blocks(), before);
        const stored = await author.locator(`#${id}`).inputValue();
        assert(stored.startsWith('<p>Bestehender Text.</p>'));
        assert(!/<p>(&nbsp;|\s)*<\/p>\s*$/.test(stored), 'empty paragraph at the end was saved');
        assert(!stored.includes('data-mce'));
    }],
    ['examples hold the content back', async ({author}) => {
        await author.click(NEXT);
        await confirm(author);
        const page = await author.textContent('main');
        assert(page.includes('noch Beispieltexte oder Beispielbilder'));
        assert.match(await author.textContent('#placeholder-places'), /Deutsch: Haupttext \(\d+\)/);
        await author.waitForSelector('[data-placeholder-note]:visible');
    }],
    ['an image comes from the library with its block', async ({author}) => {
        const id = await richText(author, 1);
        const images = body(author, id).locator('img');
        const examples = body(author, id).locator('img[src*="/img/example"]');
        assert.equal(await examples.count(), 3);
        for (let index = 0; index < 3; index += 1) {
            await useImageToolbar(author, images.nth(index), 'chooseimage', '#image-dialog[open] [data-picker-upload]');
            if (index === 0) {
                await author.locator('#image-dialog input[type=file]').setInputFiles({name: 'pic.png', mimeType: 'image/png', buffer: IMAGE});
                await author.locator('[data-picker-upload] button').click();
            } else {
                await author.locator('#image-dialog [data-pick]').first().click();
            }
            await author.waitForSelector('#image-dialog:not([open])', {state: 'attached'});
        }
        assert.equal(await examples.count(), 0);
        // The library knew no description, so the example still asks for one.
        await useImageToolbar(author, images.first(), 'describeimage', '.tox-dialog .tox-textfield');
        await author.locator('.tox-dialog .tox-textfield').nth(1).fill('Ein blaues Rechteck');
        await author.locator('.tox-dialog__footer button').last().click();
        assert.equal(await images.first().getAttribute('alt'), 'Ein blaues Rechteck');
    }],
    ['finished blocks look the same in editor, preview, review and on the site', async ({author, editor, visitor}) => {
        const id = await richText(author, 1);
        await author.evaluate(name => {
            const editor = tinymce.get(name);
            const known = new Set(JSON.parse(document.getElementById('studio-placeholders').textContent));
            editor.undoManager.transact(() => {
                const walker = editor.getDoc().createTreeWalker(editor.getBody(), NodeFilter.SHOW_TEXT);
                let number = 0;
                while (walker.nextNode()) {
                    if (known.has(walker.currentNode.data.trim())) walker.currentNode.data = `Eigener Text Nummer ${number += 1}`;
                }
                editor.getBody().querySelectorAll('img').forEach(image => { image.alt = 'Ein blaues Rechteck'; });
            });
        }, id);
        await author.waitForSelector('[data-placeholder-note]', {state: 'hidden'});
        written = await blocksOn({locator: selector => author.frameLocator(`#${id}_ifr`).locator(selector)}, 'body');
        await save(author);
        assert.equal(await author.locator('#placeholder-places').count(), 0);
        await author.goto(`${guideUrl}preview/de/`);
        assert.deepEqual((await blocksOn(author)).slice(0, KEYS.length), written);
        await author.goto(guideUrl);
        await author.click(NEXT);
        await confirm(author);
        await editor.goto(guideUrl.replace('/content/', '/reviews/'));
        assert.deepEqual(await blocksOn(editor), written);
        await editor.click('button:has-text("Freigeben")');
        await editor.waitForURL(url => !/reviews\/guides\/\d/.test(url.href));
        await author.goto(guideUrl);
        await author.click('button[data-confirm*="veröffentlichen"]');
        await confirm(author);
        await author.goto(`${guideUrl}public/de/`);
        publicUrl = author.url();
        await visitor.goto(publicUrl);
        assert.deepEqual((await blocksOn(visitor)).slice(0, KEYS.length), written);
    }],
    ['on the site they fit every screen in both themes', async ({visitor}) => {
        for (const [width, sideBySide] of [[1280, true], [820, true], [390, false], [320, false]]) {
            await visitor.setViewportSize({width, height: 900});
            await visitor.goto(publicUrl);
            const layout = await visitor.evaluate(([keys, columns]) => {
                const blocks = Array.from(document.querySelectorAll('main .not-prose')).slice(0, keys.length);
                return {
                    overflow: blocks.filter(block => block.scrollWidth > block.clientWidth + 1 || block.getBoundingClientRect().right > innerWidth).map(block => block.className),
                    rows: Object.keys(columns).map(key => {
                        const parts = Array.from(blocks[keys.indexOf(key)].children).map(part => part.getBoundingClientRect());
                        return [key, new Set(parts.map(part => Math.round(part.left))).size];
                    }),
                };
            }, [KEYS, COLUMNS]);
            assert.deepEqual(layout.overflow, [], `${width}px: wider than the screen`);
            for (const [key, columns] of layout.rows) assert.equal(columns, sideBySide ? COLUMNS[key] : 1, `${key} at ${width}px`);
        }
        for (const theme of ['mentoroai-light', 'mentoroai-dark']) {
            await visitor.evaluate(name => { document.documentElement.dataset.theme = name; }, theme);
            const weak = await visitor.evaluate(contrastProblems, KEYS.length);
            assert.deepEqual(weak, [], `contrast in ${theme}`);
        }
    }],
    ['an image without a description holds the content back, a decorative one does not', async ({author}) => {
        await create(author, 'guides');
        await author.fill(TITLE, 'Bildbeschreibungen');
        const id = await richText(author, 1);
        const image = body(author, id).locator('img');
        const note = author.locator('[data-placeholder-note]:visible');
        const choose = async open => {
            if (open) await useImageToolbar(author, image, 'chooseimage', '#image-dialog[open] [data-pick]');
            await author.locator('#image-dialog[open] [data-pick]').first().click();
            await author.waitForSelector('#image-dialog:not([open])', {state: 'attached'});
        };
        const describe = async change => {
            await useImageToolbar(author, image, 'describeimage', '.tox-dialog');
            await change(author.locator('.tox-dialog input[data-mce-name=alt]'), author.locator('.tox-dialog .tox-checkbox').first());
            await author.locator('.tox-dialog__footer button').last().click();
            await author.waitForSelector('.tox-dialog', {state: 'detached'});
        };
        const submit = async () => {
            await author.click(NEXT);
            await confirm(author);
            return author.textContent('main');
        };
        await insertBlueprint(author, id, 'image_left_text_right');
        await choose(false);
        await author.evaluate(name => {
            const editor = tinymce.get(name);
            editor.undoManager.transact(() => editor.getBody().querySelectorAll('p, strong').forEach(node => {
                if (node.textContent.trim() && !node.querySelector('img, strong')) node.textContent = 'Eigener Text';
            }));
        }, id);

        await describe(alt => alt.fill(''));
        await author.waitForFunction(() => /ohne Beschreibung: 1$/.test(document.querySelector('[data-placeholder-note]:not([hidden])')?.textContent));
        await save(author);
        assert((await submit()).includes('Ein Bild hat keine Beschreibung'));
        assert.match(await author.textContent('#image-places'), /Deutsch: Haupttext \(1\)/);
        assert.equal(await author.locator('#placeholder-places').count(), 0);

        await richText(author, 1);
        await describe((alt, decorative) => decorative.click());
        await note.waitFor({state: 'hidden'});
        // Decided for this image only: the next one is asked about again.
        await author.evaluate(name => tinymce.get(name).getBody().querySelector('img').setAttribute('src', '/static/img/apple-touch-icon-120.png'), id);
        await choose(true);
        await note.waitFor();
        await describe((alt, decorative) => decorative.click());
        await save(author);
        assert.match(await author.locator(`#${id}`).inputValue(), /<img[^>]+role="presentation"/);
        assert.equal(await author.locator('#image-places').count(), 0);
        await submit();
        assert.equal(await author.locator(NEXT).count(), 0);
    }],
];

// Runs in the page: texts below 4.5:1 on their background.
function contrastProblems(count) {
    const canvas = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true});
    const paint = colours => {
        canvas.clearRect(0, 0, 1, 1);
        for (const colour of colours) {
            canvas.fillStyle = colour;
            canvas.fillRect(0, 0, 1, 1);
        }
        return Array.from(canvas.getImageData(0, 0, 1, 1).data).slice(0, 3);
    };
    const luminance = rgb => rgb.map(value => value / 255)
        .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
        .reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
    const weak = [];
    Array.from(document.querySelectorAll('main .not-prose')).slice(0, count).forEach(block => block.querySelectorAll('p, li').forEach(text => {
        if (!text.textContent.trim()) return;
        const layers = [];
        for (let node = text; node; node = node.parentElement) layers.unshift(getComputedStyle(node).backgroundColor);
        const [low, high] = [paint(layers), paint([...layers, getComputedStyle(text).color])].map(luminance).sort((a, b) => a - b);
        const ratio = (high + 0.05) / (low + 0.05);
        if (ratio < 4.5) weak.push(`${block.className.slice(0, 50)}: ${ratio.toFixed(2)}`);
    }));
    return weak;
}

(async () => {
    const browser = await launch();
    const [author, editor] = await Promise.all([signIn(browser, 'neu'), signIn(browser, 'editor')]);
    const people = {author, editor, visitor: await (await browser.newContext()).newPage()};
    // Pages with unsaved text are left on purpose.
    author.on('dialog', dialog => dialog.accept().catch(() => {}));
    const failed = await play(flows, people, [author]);
    await browser.close();
    process.exit(failed);
})();
