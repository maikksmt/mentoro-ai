// What readers do on the website: find, read, copy, switch, on a computer and
// on a phone, with and without JavaScript.
const assert = require('assert');
const {BASE, TAB, contrast, launch, openPage, play, ratios, refuseCookies, signIn, switchLanguage} = require('./browser');

const GUIDE = 'KI verstehen und nutzen: der Einstieg';
const WIDTHS = [320, 390, 768, 1024, 1440, 1920];
const PAGES = [
    '/de/', '/en/', '/de/guides/', '/de/prompts/', '/de/catalog/', '/de/catalog/chatgpt/', '/de/usecases/', '/de/prompt-studio/',
    '/de/prompts/?tool=chatgpt', '/de/prompts/besprechung-vorbereiten-de/', '/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/',
    '/de/guides/alle-gestaltungsblocke-im-einsatz-de/', '/de/glossary/', '/de/search/?q=KI', '/de/what-to-find/', '/de/about/',
    '/de/newsletter/', '/accounts/login/', '/de/legal/privacy/',
];

// A prompt as the copy button has always turned it into plain text.
const PROMPT = 'Du bist Expertin für klare Sprache. Besprechung vorbereiten.\n\nBeachte dabei:\n\n- Zielgruppe: [Zielgruppe]\n'
    + '- Länge: höchstens [Anzahl] Wörter\n- Ton: freundlich und sachlich\nStelle zuerst Rückfragen, wenn dir Angaben fehlen.\n\n'
    + 'Text:\n[Text einfügen]';

const heading = page => page.textContent('h1').then(text => text.trim());
const path = page => new URL(page.url()).pathname;
const follow = (page, link) => Promise.all([page.waitForNavigation(), link.click()]);

const flows = [
    ['cookies can be refused with one click and the choice is kept', async ({reader, phone}) => {
        await refuseCookies(reader);
        await refuseCookies(phone);
        await reader.reload();
        await reader.waitForTimeout(500);
        assert.equal(await reader.locator('#klaro .cookie-modal').count(), 0);
    }],
    ['a newcomer sees what is offered and reaches the first guide', async ({reader}) => {
        await reader.goto(`${BASE}/de/`);
        assert.equal(await reader.locator('.home-entry-card').count(), 5);
        await follow(reader, reader.locator('.home-paths a').first());
        assert.equal(await heading(reader), GUIDE);
    }],
    ['the outline leads through a long guide', async ({reader}) => {
        const links = reader.locator('[data-outline] a');
        assert(await links.count() >= 3);
        const target = await links.nth(3).getAttribute('href');
        await links.nth(3).click();
        await reader.waitForFunction(id => {
            const top = document.querySelector(id).getBoundingClientRect().top;
            const header = document.querySelector('header').getBoundingClientRect().bottom;
            return top >= header && top < innerHeight / 2;
        }, target);
        await reader.waitForSelector(`[data-outline] a[href="${target}"][aria-current]`);
    }],
    ['a guide is found through the search', async ({reader}) => {
        await reader.goto(`${BASE}/de/`);
        await reader.fill('#home-search', 'Einstieg');
        await Promise.all([reader.waitForNavigation(), reader.press('#home-search', 'Enter')]);
        await follow(reader, reader.locator(`main a:has-text("${GUIDE}")`).first());
        assert.equal(await heading(reader), GUIDE);
    }],
    ['a search without a result offers a way on', async ({reader}) => {
        await reader.goto(`${BASE}/de/search/?q=Quastenflosser`);
        assert((await reader.textContent('main')).includes('Keine Ergebnisse'));
        await follow(reader, reader.locator('main a', {hasText: 'Glossar'}));
        assert(await reader.locator('.term-list li').count() > 0);
    }],
    ['a part of a name, another spelling and a typing error find the tool', async ({reader}) => {
        for (const text of ['chat', 'gpt', 'chat gpt', 'chatgtp']) {
            await reader.goto(`${BASE}/de/search/?q=${encodeURIComponent(text)}`);
            assert.equal((await reader.locator('.search-hit .card-link').first().textContent()).trim(), 'ChatGPT', text);
        }
        assert.match(await reader.textContent('main [role=status]'), /chatgtp.*ChatGPT/s);
    }],
    ['results are narrowed to one type, and a term is explained', async ({reader}) => {
        await reader.goto(`${BASE}/de/search/?q=chat`);
        const all = await reader.locator('ol .search-hit').count();
        await follow(reader, reader.locator('main a[href*="type=tool"]'));
        const tools = await reader.locator('ol .search-hit').count();
        assert(tools > 0 && tools < all);
        assert.equal(await reader.inputValue('#search-input'), 'chat');
        await reader.goto(`${BASE}/de/search/?q=Token`);
        await follow(reader, reader.locator('#search-glossary-heading ~ dl a').first());
        assert.equal(await heading(reader), 'Token');
    }],
    ['results are narrowed to a topic, which stays with type, language and "back"', async ({reader, phone}) => {
        const shown = page => page.locator('ol .search-hit').count();
        for (const page of [reader, phone]) {
            await page.goto(`${BASE}/de/search/?q=chat`);
            const all = await shown(page);
            const option = page.locator('#search-topic option', {hasText: 'Text und Schreiben'});
            const count = Number((await option.textContent()).match(/\((\d+)\)$/)[1]);
            assert(count > 0 && count < all);
            await Promise.all([page.waitForNavigation(), page.selectOption('#search-topic', await option.getAttribute('value'))]);
            assert.equal(await shown(page), count);
            await follow(page, page.locator('main a[href*="type=tool"]'));
            assert(await shown(page) > 0 && await shown(page) <= count);
            assert.equal(await page.locator('#search-topic option:checked').getAttribute('value'), 'category-kategorie-0');
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), page.viewportSize().width);
            await page.goBack();
            assert.equal(await shown(page), count);
            await page.goForward();
            await follow(page, page.locator('[data-reset-filters]'));
            assert.equal(await shown(page), all);
        }
        await reader.goto(`${BASE}/de/search/?q=chat&topic=category-kategorie-0`);
        await Promise.all([reader.waitForNavigation(), switchLanguage(reader, 'en')]);
        assert.match(await reader.locator('#search-topic option:checked').textContent(), /^Writing \(/);
        // With the keyboard the button decides, not every step through the list.
        await reader.focus('#search-topic');
        await reader.keyboard.press('Shift');
        await reader.selectOption('#search-topic', '');
        await reader.keyboard.press(TAB);
        await Promise.all([reader.waitForNavigation(), reader.keyboard.press('Enter')]);
        assert.equal(new URL(reader.url()).searchParams.get('topic'), '');
        await Promise.all([reader.waitForNavigation(), switchLanguage(reader, 'de')]);
    }],
    ['a tool is found with category and search, and the filter can be undone', async ({reader}) => {
        await reader.goto(`${BASE}/de/catalog/`);
        const all = await reader.locator('.tool-card').count();
        const name = (await reader.locator('#catalog-category option').nth(1).textContent()).replace(/ \(\d+\)$/, '');
        await Promise.all([reader.waitForNavigation(), reader.selectOption('#catalog-category', {index: 1})]);
        assert((await reader.textContent('.catalog-results-summary')).includes(name));
        assert(await reader.locator('.tool-card').count() < all);
        await reader.goto(`${BASE}/de/catalog/?q=ChatGPT`);
        await follow(reader, reader.locator('.tool-card .card-link').first());
        assert.equal(await heading(reader), 'ChatGPT');
        await reader.goBack();
        await follow(reader, reader.locator('.catalog-filter-reset'));
        assert.equal(await reader.locator('.tool-card').count(), all);
    }],
    ['a prompt is found and copied', async ({reader}) => {
        await reader.goto(`${BASE}/de/prompts/besprechung-vorbereiten-de/`);
        await reader.click('.copy-btn');
        await reader.waitForSelector('.copy-btn:has-text("Kopiert")');
        assert.equal(await reader.evaluate(() => window.copied), PROMPT);
        assert(await contrast(reader, '.copy-btn') >= 4.5);
        await reader.waitForSelector('.copy-btn:has-text("Prompt kopieren")');
    }],
    ['an example inside a guide can be copied, too', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        const text = (await reader.textContent('.code-frame pre')).trim();
        await reader.locator('.code-frame button').first().click();
        await reader.waitForFunction(() => window.copied);
        assert.equal((await reader.evaluate(() => window.copied)).trim().slice(0, 40), text.slice(0, 40));
    }],
    ['copied code keeps every space and blank line', async ({reader}) => {
        const examples = [
            'def greet(name):\n    text = """Hallo,\n\n  eingerückt   mit Abständen\n"""\n\n\n'
                + '    if name != "":\n        return text + name\n    return text\n',
            'model:\n  name: test\n  prompt: |\n    Zeile eins\n\n      Zeile drei\n  tags:\n    - a\n    - b\n',
            'for f in *.txt; do\n\tgrep -c "a  b" "$f" \\\n\t  && echo \'<ok>\'\ndone\n',
        ];
        await reader.goto(`${BASE}/de/guides/sprungmarken-und-codebeispiele-de/`);
        for (const [index, code] of examples.entries()) {
            await reader.evaluate(() => { window.copied = null; });
            await reader.locator('.code-frame button').nth(index).click();
            await reader.waitForFunction(() => window.copied);
            assert.equal(await reader.evaluate(() => window.copied), code);
        }
    }],
    ['every entry of the outline leads to its own heading', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/sprungmarken-und-codebeispiele-de/`);
        const links = reader.locator('[data-outline] a');
        const targets = await links.evaluateAll(all => all.map(link => {
            const target = document.getElementById(decodeURIComponent(link.hash.slice(1)));
            return [link.textContent.trim(), target && target.textContent.trim()];
        }));
        assert.equal(targets.length, 8);
        targets.forEach(([entry, heading]) => assert.equal(heading, entry));
        const ids = await reader.locator('[id]').evaluateAll(all => all.map(element => element.id));
        assert.deepEqual(ids.filter((id, index) => ids.indexOf(id) !== index), []);
        // The browser itself follows them, encoded characters included.
        for (const name of ['Über uns', 'Noch einmal Preise']) {
            await links.filter({hasText: name}).click();
            assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), name);
        }
        // Links an author wrote still lead where they did.
        await reader.locator('.content a', {hasText: 'Preisen'}).click();
        assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), 'Kosten im Überblick');
        await reader.locator('.content a', {hasText: 'über uns'}).click();
        assert.equal(await reader.evaluate(() => document.querySelector(':target').textContent), 'Über uns');
    }],
    ['language and colours are switched and stay', async ({reader}) => {
        await reader.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        const before = await reader.getAttribute('html', 'data-theme');
        await reader.click('header .swap');
        const after = await reader.getAttribute('html', 'data-theme');
        assert.notEqual(after, before);
        await Promise.all([reader.waitForNavigation(), switchLanguage(reader, 'en')]);
        assert.match(path(reader), /^\/en\/guides\/.+/);
        assert.equal(await heading(reader), 'Understand and use AI: start here');
        assert.equal(await reader.getAttribute('html', 'data-theme'), after);
        assert.equal(await reader.getAttribute('html', 'lang'), 'en');
    }],
    ['the choice about cookies can be changed from the footer', async ({reader}) => {
        await reader.click('[data-cookie-settings]');
        await reader.waitForSelector('#klaro .cookie-modal');
        await reader.click('#klaro .cm-btn-accept');
        await reader.waitForSelector('#klaro .cookie-modal', {state: 'detached'});
    }],
    ['the choice about cookies is a dialog for keyboard and screen readers', async ({browser}) => {
        const page = await openPage(browser);
        await page.goto(`${BASE}/de/`);
        const dialog = page.getByRole('dialog', {name: 'Datenschutzeinstellungen'});
        const inside = () => dialog.evaluate(box => box.contains(document.activeElement) || document.activeElement === document.body);
        await dialog.waitFor();
        assert.equal(await dialog.getAttribute('aria-modal'), 'true');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'klaro-title');
        for (let i = 0; i < 12; i += 1) {
            await page.keyboard.press(TAB);
            assert(await inside(), `step ${i} leaves the dialog`);
        }
        await dialog.locator('.cm-btn-decline').press('Enter');
        await dialog.waitFor({state: 'detached'});
        assert.equal(await page.evaluate(() => document.querySelectorAll('body > [inert]').length), 0);
        // Opened from the footer, it leads back there.
        await page.locator('[data-cookie-settings]').press('Enter');
        await dialog.waitFor();
        await dialog.locator('.cm-btn-accept').press('Enter');
        await dialog.waitFor({state: 'detached'});
        assert(await page.evaluate(() => document.activeElement.matches('[data-cookie-settings]')));
        await page.context().close();
    }],
    ['texts, switches and focus of the cookie dialog stand out in both themes', async ({browser}) => {
        const looks = [['light', 1280], ['dark', 1280], ['light', 320], ['dark', 320]];
        // Playwright cannot imitate the high-contrast mode in WebKit.
        if (process.env.E2E_BROWSER !== 'webkit') looks.push(['light', 1280, 'active'], ['dark', 1280, 'active']);
        for (const [colorScheme, width, forcedColors = 'none'] of looks) {
            const page = await openPage(browser, {colorScheme, forcedColors, viewport: {width, height: 800}});
            const measure = async (find, least) => {
                await page.waitForTimeout(500); // the switches move
                const pairs = await page.evaluate(find);
                const values = await ratios(page, pairs.map(pair => pair.slice(1)));
                const faint = pairs.map(([name], index) => `${name} ${values[index].toFixed(2)}`).filter((_, index) => values[index] < least);
                assert(!faint.length, `${colorScheme}, ${width} pixels, high contrast ${forcedColors}, below ${least} to 1: ${faint.join('; ')}`);
                return Object.fromEntries(pairs.map(([name], index) => [name, values[index]]));
            };
            const texts = () => {
                const box = document.querySelector('#klaro .cm-modal'), ground = getComputedStyle(box).backgroundColor;
                return [...box.querySelectorAll('*')]
                    .filter(element => element.checkVisibility() && [...element.childNodes].some(node => node.nodeType === Node.TEXT_NODE && node.data.trim()))
                    .map(element => [element.textContent.trim(), getComputedStyle(element).color, element.matches('.cm-btn') ? getComputedStyle(element).backgroundColor : ground]);
            };
            // The border of a switch that is off, the surface of one that is on, and the knob in both.
            const switches = () => {
                const ground = getComputedStyle(document.querySelector('#klaro .cm-modal')).backgroundColor;
                return [...document.querySelectorAll('#klaro .cm-list-input:not(.required)')].flatMap(field => {
                    const track = field.parentElement.querySelector('.slider'), style = getComputedStyle(track), state = `${field.id} ${field.checked ? 'on' : 'off'}`;
                    return [
                        [`${state}, edge`, field.checked ? style.backgroundColor : style.outlineColor, ground],
                        [`${state}, knob`, getComputedStyle(track, '::before').backgroundColor, style.backgroundColor],
                    ];
                });
            };
            const focus = () => {
                const element = document.activeElement, drawn = element.matches('.cm-list-input') ? element.parentElement.querySelector('.slider') : element;
                const style = getComputedStyle(drawn), seen = style.outlineStyle === 'solid' && parseFloat(style.outlineWidth) >= 2;
                const ground = getComputedStyle(document.querySelector('#klaro .cm-modal')).backgroundColor;
                return [[element.id || element.textContent.trim(), seen ? style.outlineColor : ground, ground]];
            };
            await page.goto(`${BASE}/de/`);
            await page.waitForSelector('#klaro .cookie-modal');
            for (const services of await page.locator('#klaro .cm-caret a').all()) await services.click();
            const shown = await measure(texts, 4.5);
            for (const text of ['Datenschutzerklärung', '(immer erforderlich)', 'Realisiert mit Klaro!', 'Google Analytics']) assert(text in shown, `${text}: not measured`);
            // No choice is made to look more important than the others.
            const buttons = ['Nur notwendige', 'Auswahl speichern', 'Alle akzeptieren'].map(name => shown[name]);
            assert(Math.max(...buttons) - Math.min(...buttons) < 0.3, buttons.join(' '));
            assert.equal(Object.keys(await measure(switches, 3)).length, 4);
            await page.click('#klaro label[for=purpose-item-statistics]');
            assert('purpose-item-statistics on, edge' in await measure(switches, 3));
            await page.focus('#klaro-title');
            const stops = new Set();
            for (let i = 0; i < 10; i += 1) {
                await page.keyboard.press(TAB);
                if (await page.evaluate(() => Boolean(document.activeElement.closest('#klaro')))) Object.keys(await measure(focus, 3)).forEach(name => stops.add(name));
            }
            for (const name of ['Datenschutzerklärung', 'purpose-item-statistics', 'Nur notwendige', 'Alle akzeptieren']) assert(stops.has(name), `${name}: not reached`);
            await page.context().close();
        }
    }],
    ['the cookie dialog leads to the privacy policy, which can be read before the choice', async ({browser}) => {
        for (const [language, name, title, viewport] of [
            ['de', 'Datenschutzerklärung', 'Datenschutzerklärung', {width: 320, height: 568}],
            ['en', 'privacy policy', 'Privacy Policy', {width: 1280, height: 800}],
        ]) {
            const page = await openPage(browser, {viewport});
            await page.goto(`${BASE}/${language}/`);
            const link = page.locator('#klaro .cm-header').getByRole('link', {name, exact: true});
            const [policy] = await Promise.all([page.context().waitForEvent('page'), link.press('Enter')]);
            await policy.waitForSelector('#klaro .cookie-modal');
            assert.equal(new URL(policy.url()).pathname, `/${language}/legal/privacy/`);
            assert.equal((await policy.locator('main h1').innerText()).trim(), title);
            assert.equal(await policy.getAttribute('html', 'lang'), language);
            // The same dialog, but beside the text: nothing is locked, nothing with the focus is behind it.
            assert.equal(await policy.evaluate(() => document.querySelectorAll('body > [inert]').length), 0);
            const box = await policy.locator('#klaro .cm-modal').boundingBox();
            assert(box.y >= viewport.height * 0.38, `the dialog starts at ${box.y}`);
            const refuse = await policy.locator('#klaro .cm-btn-decline').boundingBox();
            assert(refuse.y + refuse.height <= viewport.height, 'the buttons are out of sight');
            await policy.focus('main a');
            for (let i = 0; i < 12; i += 1) {
                const bottom = await policy.evaluate(() => document.activeElement.closest('#klaro') ? 0 : document.activeElement.getBoundingClientRect().bottom);
                assert(bottom <= box.y + 1, `step ${i} has the focus behind the dialog: ${bottom}`);
                await policy.keyboard.press(TAB);
            }
            // Reading is no choice.
            const chosen = async () => (await page.context().cookies()).some(cookie => cookie.name === 'klaro');
            assert.equal(await chosen(), false);
            assert.equal(await page.locator('#klaro .cookie-modal').count(), 1);
            await policy.click('#klaro .cm-btn-decline');
            await policy.waitForSelector('#klaro .cookie-modal', {state: 'detached'});
            assert.equal(await chosen(), true);
            await page.reload();
            await page.waitForFunction(() => window.klaro);
            assert.equal(await page.locator('#klaro .cookie-modal').count(), 0);
            await page.context().close();
        }
    }],
    ['statistics start with the consent and not before', async ({browser}) => {
        const page = await openPage(browser);
        const started = () => page.evaluate(() => dataLayer.filter(entry => entry.event === 'gtm.js').length);
        await page.goto(`${BASE}/de/`);
        await page.waitForSelector('#klaro .cookie-modal');
        assert.equal(await started(), 0);
        await page.click('#klaro .cm-btn-decline');
        await page.goto(`${BASE}/de/guides/`);
        await page.waitForFunction(() => window.klaro);
        assert.equal(await started(), 0);
        await page.click('[data-cookie-settings]');
        await page.click('#klaro label[for=purpose-item-statistics]');
        await page.click('#klaro .cm-btn-accept');
        await page.waitForFunction(() => dataLayer.some(entry => entry.event === 'gtm.js'));
        await page.goto(`${BASE}/de/catalog/`);
        await page.waitForFunction(() => dataLayer.some(entry => entry.event === 'gtm.js'));
        assert.equal(await started(), 1);
        await page.click('[data-cookie-settings]');
        await page.click('#klaro label[for=purpose-item-statistics]');
        await page.click('#klaro .cm-btn-accept');
        await page.goto(`${BASE}/de/`);
        await page.waitForFunction(() => dataLayer.some(entry => entry[1] === 'update'));
        assert.equal(await started(), 0);
        await page.context().close();
    }],
    ['the menus of language and account open below their buttons, inside the screen', async ({browser}) => {
        for (const [theme, width] of [['dark', 1280], ['light', 1280], ['dark', 390], ['light', 320]]) {
            const page = await signIn(browser, 'editor', {viewport: {width, height: 800}, hasTouch: width < 500});
            await refuseCookies(page);
            await page.evaluate(value => localStorage.setItem('mentoroai-theme', `mentoroai-${value}`), theme);
            await page.goto(`${BASE}/de/`);
            for (const menu of ['language-menu', 'user-menu']) {
                await page.click(`[popovertarget=${menu}]`);
                const [button, list] = await Promise.all([`[popovertarget=${menu}]`, `#${menu}`].map(part => page.locator(part).boundingBox()));
                const where = `${menu} at ${width}`;
                assert(list.y >= button.y + button.height, where);
                assert(list.x >= 0 && list.x + list.width <= width, where);
                assert(await contrast(page, `#${menu} .header-menu-item`) >= 4.5, `${where}, ${theme}`);
            }
            // Opening the second one has closed the first.
            assert.equal(await page.isVisible('#language-menu'), false);
            await page.context().close();
        }
    }],
    ['the language is chosen with the keyboard and by touch', async ({reader, phone}) => {
        await reader.goto(`${BASE}/de/prompts/`);
        await reader.focus('#language-trigger');
        await reader.keyboard.press('Enter');
        await reader.waitForSelector('#language-menu', {state: 'visible'});
        await reader.keyboard.press('Escape');
        await reader.waitForSelector('#language-menu', {state: 'hidden'});
        assert.equal(await reader.evaluate(() => document.activeElement.id), 'language-trigger');
        await reader.keyboard.press('Enter');
        await reader.focus('#language-menu [value=en]');
        await Promise.all([reader.waitForNavigation(), reader.keyboard.press('Enter')]);
        assert.equal(path(reader), '/en/prompts/');
        await phone.goto(`${BASE}/en/prompts/`);
        await phone.tap('#language-trigger');
        await Promise.all([phone.waitForNavigation(), phone.tap('#language-menu [value=de]')]);
        assert.equal(path(phone), '/de/prompts/');
    }],
    ['language and account menu work without JavaScript', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, locale: 'de-DE'});
        const page = await context.newPage();
        await page.goto(`${BASE}/de/prompts/`);
        await switchLanguage(page, 'en');
        await page.waitForURL('**/en/prompts/');
        await context.close();
    }],
    ['the account menu holds what the role may do and signs out', async ({browser}) => {
        const entries = {
            normal: ['Mein Konto', 'Abmelden'],
            neu: ['Mein Konto', 'Meine Inhalte', 'Abmelden'],
            editor: ['Mein Konto', 'Meine Inhalte', 'Redaktionelle Prüfungen', 'Abmelden'],
        };
        for (const [name, expected] of Object.entries(entries)) {
            const page = await signIn(browser, name);
            await refuseCookies(page);
            await page.goto(`${BASE}/de/guides/`);
            assert.equal(await page.locator('header nav .nav-studio:visible').count(), name === 'normal' ? 0 : 1, name);
            await page.click('#user-menu-trigger');
            assert.deepEqual((await page.locator('#user-menu .header-menu-item > .grow').allInnerTexts()), expected);
            // Tabbing on closes the menu instead of leaving it over the page.
            await page.locator('#user-menu .header-menu-item').last().focus();
            await page.focus('main a');
            await page.waitForSelector('#user-menu', {state: 'hidden'});
            await page.click('#user-menu-trigger');
            await Promise.all([page.waitForNavigation(), page.click('#user-menu form button')]);
            assert.equal(await page.locator('header a[href*="/login/"]:visible').count(), 1);
            await page.context().close();
        }
    }],
    ['the menu on a phone works with the keyboard', async ({phone}) => {
        await phone.goto(`${BASE}/de/`);
        await phone.focus('#mobile-nav-trigger');
        await phone.keyboard.press('Enter');
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=true]');
        await phone.keyboard.press('Escape');
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=false]');
        assert.equal(await phone.evaluate(() => document.activeElement.id), 'mobile-nav-trigger');
        await phone.keyboard.press('Enter');
        await phone.locator('#mobile-nav-menu a').last().focus();
        await phone.evaluate(() => document.querySelector('.brand').focus());
        await phone.waitForSelector('#mobile-nav-trigger[aria-expanded=false]');
        await phone.click('#mobile-nav-trigger');
        await follow(phone, phone.locator('#mobile-nav-menu a:has-text("Prompt Studio")'));
        assert.equal(path(phone), '/de/prompt-studio/');
    }],
    ['a message does not block the page below it', async ({browser}) => {
        const page = await browser.newPage({viewport: {width: 390, height: 800}, locale: 'de-DE'});
        await refuseCookies(page);
        await page.goto(`${BASE}/accounts/login/`);
        await page.fill('[name=login]', 'normal@example.test');
        await page.fill('[name=password]', 'studio-test-1');
        await Promise.all([page.waitForNavigation(), page.press('[name=password]', 'Enter')]);
        await page.waitForSelector('#toast-container .alert');
        const blocked = await page.evaluate(() => {
            const bottom = document.querySelector('#toast-container .alert:last-child').getBoundingClientRect().bottom;
            return [bottom + 30, innerHeight / 2, innerHeight - 30]
                .filter(y => document.elementFromPoint(innerWidth / 2, y).closest('#toast-container'));
        });
        assert.deepEqual(blocked, []);
        await page.close();
    }],
    ['no page is wider than the screen', async ({reader}) => {
        const wide = [];
        for (const url of PAGES) {
            await reader.goto(BASE + url);
            for (const width of WIDTHS) {
                await reader.setViewportSize({width, height: 900});
                const excess = await reader.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
                if (excess > 0) wide.push(`${url} at ${width}: ${excess}`);
            }
        }
        assert.deepEqual(wide, []);
        await reader.setViewportSize({width: 1280, height: 900});
    }],
    ['nor is one at 320 pixels with text twice as large', async ({reader}) => {
        const wide = [];
        await reader.setViewportSize({width: 320, height: 640});
        for (const url of [...PAGES, '/de/search/?q=Token', '/de/search/?q=Quastenflosser', '/de/usecases/']) {
            await reader.goto(BASE + url);
            await reader.addStyleTag({content: 'html { font-size: 200% !important; }'});
            const excess = await reader.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
            if (excess > 0) wide.push(`${url}: ${excess}`);
        }
        assert.deepEqual(wide, []);
        await reader.setViewportSize({width: 1280, height: 900});
    }],
    ['everything can be read without JavaScript', async ({browser}) => {
        const context = await browser.newContext({javaScriptEnabled: false, viewport: {width: 390, height: 800}});
        const page = await context.newPage();
        await page.goto(`${BASE}/de/guides/ki-verstehen-und-nutzen-der-einstieg-de/`);
        assert(await page.locator('main article').first().isVisible());
        await page.goto(`${BASE}/de/catalog/?q=ChatGPT`);
        assert.equal(await page.locator('.tool-card .card-link').first().textContent(), 'ChatGPT');
        await context.close();
    }],
];

(async () => {
    const browser = await launch();
    const reader = await openPage(browser);
    const phone = await openPage(browser, {viewport: {width: 390, height: 800}, hasTouch: true});
    const failed = await play(flows, {browser, reader, phone}, [reader, phone]);
    await browser.close();
    process.exit(failed);
})();
