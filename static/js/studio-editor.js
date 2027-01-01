// The editor page: rich text, nested rows, link and image pickers, and the
// guard against losing work.
(function () {
    'use strict';

    var config = document.currentScript.dataset;
    var strings = JSON.parse(document.getElementById('studio-strings').textContent);
    var form = document.querySelector('[data-editor-form]');
    if (!form) return;

    // --- unsaved changes ------------------------------------------------------
    var state = form.querySelector('[data-save-state]');
    var dirty = false;
    var leaving = false;

    function markDirty() {
        if (dirty) return;
        dirty = true;
        state.textContent = state.dataset.textDirty;
        state.classList.add('studio-warn');
    }

    function needsSaving() {
        state.textContent = strings.saveFirst;
        state.classList.add('studio-warn');
        state.setAttribute('tabindex', '-1');
        state.focus();
    }

    window.studioIsDirty = function () { return dirty; };
    window.studioNeedsSaving = needsSaving;

    // The planned date stands inside the page's form but belongs to another one.
    ['input', 'change'].forEach(function (name) {
        form.addEventListener(name, function (event) {
            if (!event.target.form || event.target.form === form) markDirty();
        });
    });
    window.addEventListener('beforeunload', function (event) {
        if (dirty && !leaving) event.preventDefault();
    });
    document.addEventListener('click', function (event) {
        var button = event.target.closest('[data-needs-saved]');
        if (button && dirty) {
            event.preventDefault();
            needsSaving();
        }
    });
    var preview = form.querySelector('[data-preview-link]');
    if (preview) {
        preview.addEventListener('click', function () {
            if (dirty) state.textContent = preview.dataset.dirtyNote;
        });
    }

    form.addEventListener('submit', function (event) {
        if (leaving) {
            // Second click while the first request is still running.
            event.preventDefault();
            return;
        }
        if (window.tinymce) window.tinymce.triggerSave();
        leaving = true;
        state.textContent = state.dataset.textSaving;
        // Connection lost or request cancelled: allow another try.
        window.setTimeout(function () { leaving = false; }, 8000);
    });
    window.addEventListener('pageshow', function () { leaving = false; });

    document.addEventListener('keydown', function (event) {
        if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === 's') {
            event.preventDefault();
            save();
        }
    });

    // The bar repeats the next step, so it is reachable from anywhere in a
    // long text. Without JavaScript the link leads to the panel.
    form.addEventListener('click', function (event) {
        var shortcut = event.target.closest('[data-press]');
        var target = shortcut && document.getElementById(shortcut.dataset.press);
        if (!target) return;
        event.preventDefault();
        target.click();
    });

    // A title is one line of text, however many lines it needs on the screen.
    form.addEventListener('keydown', function (event) {
        if (event.key === 'Enter' && event.target.matches('[data-single-line]')) event.preventDefault();
    });
    form.querySelectorAll('[data-single-line]').forEach(function (field) {
        function fit() {
            field.style.height = 'auto';
            field.style.height = field.scrollHeight + field.offsetHeight - field.clientHeight + 'px';
        }
        field.addEventListener('input', fit);
        window.addEventListener('resize', fit);
        document.fonts.ready.then(fit);
        fit();
    });

    function save() {
        var button = form.querySelector('[data-save-button]');
        if (button) form.requestSubmit(button);
    }

    // --- rich text ---------------------------------------------------------------
    function csrfToken() {
        return form.querySelector('[name=csrfmiddlewaretoken]').value;
    }

    function upload(file, name, progress) {
        return new Promise(function (resolve, reject) {
            var request = new XMLHttpRequest();
            request.open('POST', config.uploadUrl);
            request.setRequestHeader('X-CSRFToken', csrfToken());
            request.upload.onprogress = function (event) {
                if (progress && event.lengthComputable) progress(Math.round(event.loaded / event.total * 100));
            };
            request.onload = function () {
                var answer = null;
                try {
                    answer = JSON.parse(request.responseText);
                } catch (e) {
                    // Not JSON, e.g. a login page: handled below.
                }
                if (request.status === 200 && answer && answer.location) {
                    resolve(answer);
                } else {
                    reject((answer && answer.error) || strings.uploadFailed);
                }
            };
            request.onerror = function () { reject(strings.uploadFailed); };
            var body = new FormData();
            body.append('file', file, name);
            request.send(body);
        });
    }

    var FULL_TOOLBAR = 'blueprint | styles | bold italic link image | bullist numlist | table codesample blockquote underline | ' +
        'alignleft aligncenter alignright alignjustify outdent indent | undo redo | removeformat charmap emoticons media ' +
        'searchreplace visualblocks visualchars wordcount code preview fullscreen';
    var COMPACT_TOOLBAR = 'blueprint | bold italic | bullist numlist | link image | styles table code fullscreen';

    function toolbarFor(textarea, full) {
        var toolbar = full ? FULL_TOOLBAR : COMPACT_TOOLBAR;
        return 'blueprints' in textarea.dataset ? toolbar : toolbar.replace('blueprint | ', '');
    }

    function editorOptions(textarea) {
        var full = textarea.dataset.richtext === 'full';
        return {
            target: textarea,
            license_key: 'gpl',
            language: config.languageUrl ? config.language : undefined,
            language_url: config.languageUrl || undefined,
            menubar: false,
            branding: false,
            // A path of HTML tags means nothing to authors.
            elementpath: false,
            promotion: false,
            plugins: 'anchor autolink autoresize charmap code codesample emoticons fullscreen image link lists ' +
                'media preview quickbars searchreplace table visualblocks visualchars wordcount',
            // The bar next to selected text; inserting stays in the toolbar.
            quickbars_insert_toolbar: false,
            quickbars_image_toolbar: 'chooseimage describeimage | alignleft aligncenter alignright',
            toolbar: toolbarFor(textarea, full),
            toolbar_mode: 'sliding',
            // The height reserved by .studio-control; without it the editor
            // starts at 400px and jumps when it has measured its text.
            height: full ? 360 : 170,
            min_height: full ? 360 : 170,
            max_height: full ? 900 : 480,
            autoresize_bottom_margin: 16,
            skin: isDark() ? 'oxide-dark' : 'oxide',
            // The same stylesheet and classes the public page uses, so the
            // text looks here as it will look there. Only its width follows
            // the field (tinymce-editor.css); the preview shows the real one.
            content_css: config.contentCss.split(','),
            body_class: 'prose reading-column richtext-body',
            iframe_aria_text: labelOf(textarea),
            style_formats_merge: false,
            style_formats: [
                {title: strings.headings, items: [
                    {title: strings.heading + ' 2', format: 'h2'},
                    {title: strings.heading + ' 3', format: 'h3'},
                    {title: strings.heading + ' 4', format: 'h4'}
                ]},
                {title: strings.inline, items: [
                    {title: 'Strikethrough', format: 'strikethrough'},
                    {title: 'Superscript', format: 'superscript'},
                    {title: 'Subscript', format: 'subscript'},
                    {title: 'Code', format: 'code'}
                ]},
                {title: strings.blocks, items: [
                    {title: strings.paragraph, format: 'p'},
                    {title: 'Blockquote', format: 'blockquote'},
                    {title: 'Div', format: 'div'},
                    {title: 'Pre', format: 'pre'}
                ]}
            ],
            table_toolbar: 'tableprops tabledelete | tableinsertrowbefore tableinsertrowafter tabledeleterow | ' +
                'tableinsertcolbefore tableinsertcolafter tabledeletecol',
            invalid_elements: 'h1',
            convert_urls: false,
            automatic_uploads: true,
            image_advtab: false,
            image_caption: true,
            a11y_advanced_options: true,
            images_file_types: 'jpg,jpeg,png,webp',
            images_upload_handler: function (blob, progress) {
                return upload(blob.blob(), blob.filename(), progress).then(
                    function (answer) { return answer.location; },
                    function (message) { return Promise.reject({message: message, remove: true}); }
                );
            },
            file_picker_types: 'image',
            file_picker_callback: function (done) {
                openImagePicker(function (url, alt) { done(url, {alt: alt}); });
            },
            setup: function (editor) {
                editor.on('ScriptsLoaded', sayDu);
                editor.on('input change undo redo', function () {
                    if (editor.isDirty()) markDirty();
                });
                editor.addShortcut('meta+s', 'Save', save);
                setupBlocks(editor);
                editor.on('init', function () {
                    editor.getDoc().documentElement.lang = textarea.closest('[lang]').lang;
                    editor.getDoc().documentElement.dataset.theme = document.documentElement.dataset.theme;
                });
            }
        };
    }

    // The German texts of TinyMCE say "Sie", the Studio says "du"; a few are
    // empty in its language file. Added before that file they would keep
    // TinyMCE from loading the rest.
    function sayDu() {
        if (config.language !== 'de') return;
        tinymce.addI18n('de', {
            '1 suggestion is available': '1 Vorschlag verfügbar',
            '{0} suggestions are available': '{0} Vorschläge verfügbar',
            'Accordion': 'Akkordeon',
            'Build with {0}': 'Erstellt mit {0}',
            "Editor's height: {0} pixels": 'Höhe des Editors: {0} Pixel',
            "Editor's height: {0} pixels, Editor's width: {1} pixels": 'Höhe des Editors: {0} Pixel, Breite: {1} Pixel',
            'Select the {0} element': 'Element {0} auswählen',
            'Learn more...': 'Mehr dazu …',
            'No suggestions': 'Keine Vorschläge',
            'Paste is now in plain text mode. Contents will now be pasted as plain text until you toggle this option off.':
                'Einfügen ist nun im unformatierten Textmodus. Inhalte werden als unformatierter Text eingefügt, bis du diese Einstellung wieder ausschaltest.',
            'Paste your embed code below:': 'Füge deinen Einbettungscode unten ein:',
            'Press the Up and Down arrow keys to resize the editor.': 'Ändere die Größe des Editors mit den Pfeiltasten „Aufwärts“ und „Abwärts“.',
            'Press the arrow keys to resize the editor.': 'Ändere die Größe des Editors mit den Pfeiltasten.',
            'Rich Text Area. Press ALT-0 for help.': 'Rich-Text-Bereich. Drücke Alt+0 für Hilfe.',
            'Rich Text Area. Press ALT-F9 for menu. Press ALT-F10 for toolbar. Press ALT-0 for help':
                'Rich-Text-Bereich. Drücke Alt+F9 für das Menü, Alt+F10 für die Symbolleiste und Alt+0 für Hilfe.',
            'The URL you entered seems to be an email address. Do you want to add the required mailto: prefix?':
                'Diese URL scheint eine E-Mail-Adresse zu sein. Möchtest du das dazu benötigte mailto: voranstellen?',
            'The URL you entered seems to be an external link. Do you want to add the required http:// prefix?':
                'Diese URL scheint ein externer Link zu sein. Möchtest du das dazu benötigte http:// voranstellen?',
            'To open the popup, press Shift+Enter': 'Drücke Umschalt+Eingabe, um das Popup-Fenster zu öffnen.',
            'You are using {0}': 'Du verwendest {0}',
            'You have unsaved changes are you sure you want to navigate away?':
                'Die Änderungen wurden noch nicht gespeichert. Möchtest du diese Seite wirklich verlassen?',
            "Your browser doesn't support direct access to the clipboard. Please use the Ctrl+X/C/V keyboard shortcuts instead.":
                'Dein Browser erlaubt keinen direkten Zugriff auf die Zwischenablage. Bitte benutze die Tastenkombinationen Strg+X/C/V.'
        });
    }

    function isDark() {
        return document.documentElement.dataset.theme === 'mentoroai-dark';
    }

    function labelOf(textarea) {
        var label = document.querySelector('label[for="' + textarea.id + '"]');
        return label ? label.textContent.trim() : '';
    }

    // Editors start when they come near the viewport. A comparison can have
    // dozens of text fields; creating them all at once would freeze the page.
    var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (entry.isIntersecting) {
                observer.unobserve(entry.target);
                startEditor(entry.target);
            }
        });
    }, {rootMargin: '400px'});

    function startEditor(textarea) {
        if (window.tinymce && !textarea.disabled && !textarea.closest('fieldset:disabled') && !window.tinymce.get(textarea.id)) {
            window.tinymce.init(editorOptions(textarea));
        }
    }

    function watchEditors(root) {
        root.querySelectorAll('textarea[data-richtext]').forEach(function (textarea) {
            // Until its editor starts, the field shows no HTML source.
            // Without the right to change it, there will be no editor.
            textarea.classList.toggle('is-waiting', Boolean(window.tinymce) && !textarea.closest('fieldset:disabled'));
            observer.observe(textarea);
        });
    }

    function editorsIn(root) {
        return Array.from(root.querySelectorAll('textarea[data-richtext]'))
            .map(function (textarea) { return window.tinymce && window.tinymce.get(textarea.id); })
            .filter(Boolean);
    }

    document.addEventListener('studio:theme', function () {
        // The skin is chosen at start, so running editors are restarted.
        editorsIn(form).forEach(function (editor) {
            var textarea = editor.getElement();
            editor.save();
            editor.remove();
            startEditor(textarea);
        });
    });

    // --- nested rows ------------------------------------------------------------------
    var counter = 0;

    function rowsOf(list) {
        return Array.from(list.children).filter(function (child) { return child.matches('[data-row]'); });
    }

    function renumber(list) {
        var number = 0;
        rowsOf(list).forEach(function (row) {
            if (row.classList.contains('is-removed')) return;
            number += 1;
            var target = row.querySelector(':scope > .studio-rowcard-head [data-row-number]');
            if (target) target.textContent = number;
        });
    }

    function addRow(list) {
        counter += 1;
        var key = 'new-' + Date.now().toString(36) + counter.toString(36);
        var html = document.getElementById(list.dataset.template).innerHTML;
        var section = list.closest('[data-row="section"]');
        html = html.replace(/__(section|item|tier|affiliate)__/g, function (match, kind) {
            return kind === 'section' && section ? section.dataset.key : key;
        });
        var holder = document.createElement('div');
        holder.innerHTML = html;
        var row = holder.firstElementChild;
        list.append(row);
        renumber(list);
        updateToggleAll(list);
        watchEditors(row);
        markDirty();
        var first = row.querySelector('.studio-rowcard-body input:not([type=hidden]), .studio-rowcard-body select');
        if (first) first.focus();
    }

    // Moving an iframe in the document reloads it and TinyMCE loses its
    // content, so editors are taken down for the move and started again.
    function moveRow(row, place) {
        var editors = editorsIn(row).map(function (editor) {
            var textarea = editor.getElement();
            editor.save();
            editor.remove();
            return textarea;
        });
        place();
        editors.forEach(startEditor);
        renumber(row.parentElement);
        markDirty();
    }

    // Folding: a long guide or comparison becomes a list of its parts, which is
    // easier to survey, sort and work through. The fields stay in the form.
    var FOLD_FROM = 4;
    var foldKey = 'studio-open:' + window.location.pathname;

    function rowBody(row) { return row.querySelector(':scope > .studio-rowcard-body'); }

    function isOpen(row) { return !row.classList.contains('is-folded'); }

    function setOpen(row, open) {
        row.classList.toggle('is-folded', !open);
        var toggle = row.querySelector(':scope > .studio-rowcard-head [data-toggle-row]');
        if (toggle) toggle.setAttribute('aria-expanded', String(open));
    }

    function openAround(node) {
        for (var row = node.closest('[data-row]'); row; row = row.parentElement.closest('[data-row]')) setOpen(row, true);
    }

    function updateToggleAll(list) {
        var button = form.querySelector('[data-toggle-all="' + CSS.escape(list.dataset.rows) + '"]');
        if (!button) return;
        var rows = rowsOf(list).filter(function (row) { return !row.classList.contains('is-removed'); });
        button.hidden = rows.length < 2;
        button.dataset.opens = rows.every(isOpen) ? '' : 'yes';
        button.textContent = button.dataset.opens ? button.dataset.textOpen : button.dataset.textClose;
    }

    // Sections and the links inside them are numbered independently, so the
    // key alone would be ambiguous.
    function foldName(row) { return row.dataset.row + ':' + row.dataset.key; }

    function rememberOpen() {
        var states = {};
        form.querySelectorAll('[data-toggle-row]').forEach(function (toggle) {
            var row = toggle.closest('[data-row]');
            states[foldName(row)] = isOpen(row);
        });
        try {
            window.sessionStorage.setItem(foldKey, JSON.stringify(states));
        } catch (e) {
            // Only a convenience.
        }
    }

    function setUpFolding() {
        var remembered = {};
        try {
            remembered = JSON.parse(window.sessionStorage.getItem(foldKey)) || {};
        } catch (e) {
            // As if nothing had been remembered.
        }
        form.querySelectorAll('[data-rows]').forEach(function (list) {
            var rows = rowsOf(list).filter(function (row) { return row.querySelector(':scope > .studio-rowcard-head [data-toggle-row]'); });
            rows.forEach(function (row) {
                // Rows saved for the first time have a new key: they get the default.
                var known = remembered[foldName(row)];
                var open = typeof known === 'boolean' ? known : rows.length < FOLD_FROM;
                // Whatever needs attention is never hidden.
                setOpen(row, open || Boolean(rowBody(row).querySelector('[data-field-error]')));
            });
            updateToggleAll(list);
        });
    }

    form.addEventListener('click', function (event) {
        var toggle = event.target.closest('[data-toggle-row]');
        var all = event.target.closest('[data-toggle-all]');
        if (toggle) {
            var row = toggle.closest('[data-row]');
            setOpen(row, !isOpen(row));
            updateToggleAll(row.parentElement);
            rememberOpen();
        } else if (all) {
            var list = form.querySelector('[data-rows="' + CSS.escape(all.dataset.toggleAll) + '"]');
            rowsOf(list).forEach(function (row) { setOpen(row, Boolean(all.dataset.opens)); });
            updateToggleAll(list);
            rememberOpen();
        }
    });

    function removeRow(row) {
        editorsIn(row).forEach(function (editor) { editor.save(); editor.remove(); });
        row.classList.add('is-removed');
        // Disabled controls are not submitted: for the server the row is gone.
        var controls = Array.from(row.querySelectorAll('input, select, textarea')).filter(function (c) { return !c.disabled; });
        controls.forEach(function (control) { control.disabled = true; });
        var note = document.createElement('p');
        note.className = 'studio-undo';
        note.append(strings.removed + ' ');
        var undo = document.createElement('button');
        undo.type = 'button';
        undo.className = 'btn btn-xs';
        undo.textContent = strings.undo;
        undo.addEventListener('click', function () {
            controls.forEach(function (control) { control.disabled = false; });
            row.classList.remove('is-removed');
            note.remove();
            updateToggleAll(row.parentElement);
            watchEditors(row);
            renumber(row.parentElement);
            row.querySelector('[data-remove-row]').focus();
        });
        note.append(undo);
        row.append(note);
        renumber(row.parentElement);
        updateToggleAll(row.parentElement);
        markDirty();
        undo.focus();
    }

    form.addEventListener('click', function (event) {
        var button = event.target.closest('button');
        if (!button) return;
        if (button.dataset.addRow) {
            addRow(form.querySelector('[data-rows="' + CSS.escape(button.dataset.addRow) + '"]'));
        } else if (button.hasAttribute('data-remove-row')) {
            removeRow(button.closest('[data-row]'));
        } else if (button.dataset.move) {
            var row = button.closest('[data-row]');
            var up = button.dataset.move === 'up';
            var other = up ? row.previousElementSibling : row.nextElementSibling;
            if (other) {
                moveRow(row, function () { if (up) other.before(row); else other.after(row); });
                button.focus();
            }
        }
    });

    form.addEventListener('input', function (event) {
        // The card heading follows the title being typed.
        var row = event.target.closest('[data-row]');
        if (!row || !/-(title|name|network)$/.test(event.target.name || '')) return;
        var title = row.querySelector(':scope > .studio-rowcard-head [data-row-title]');
        if (title) title.textContent = event.target.value.trim() || title.dataset.empty;
    });

    // Dragging is a shortcut for the mouse; the arrow buttons do the same for
    // keyboard, touch and assistive technology.
    var dragged = null;
    form.addEventListener('pointerdown', function (event) {
        var handle = event.target.closest('[data-drag]');
        if (handle) handle.closest('[data-row]').draggable = true;
    });
    form.addEventListener('pointerup', function (event) {
        var handle = event.target.closest('[data-drag]');
        if (handle) handle.closest('[data-row]').draggable = false;
    });
    form.addEventListener('dragstart', function (event) {
        var row = event.target.closest && event.target.closest('[data-row]');
        if (!row || !row.draggable) return;
        dragged = row;
        event.dataTransfer.effectAllowed = 'move';
        row.classList.add('is-dragged');
    });
    form.addEventListener('dragover', function (event) {
        if (!dragged) return;
        var over = event.target.closest('[data-row]');
        while (over && over.parentElement !== dragged.parentElement) {
            over = over.parentElement.closest('[data-row]');
        }
        clearDropMarks();
        if (!over || over === dragged) return;
        event.preventDefault();
        var box = over.getBoundingClientRect();
        over.classList.add(event.clientY < box.top + box.height / 2 ? 'drop-before' : 'drop-after');
    });
    form.addEventListener('drop', function (event) {
        if (!dragged) return;
        event.preventDefault();
        var before = form.querySelector('.drop-before');
        var after = form.querySelector('.drop-after');
        var row = dragged;
        if (before) moveRow(row, function () { before.before(row); });
        if (after) moveRow(row, function () { after.after(row); });
    });
    form.addEventListener('dragend', function () {
        clearDropMarks();
        if (dragged) {
            dragged.classList.remove('is-dragged');
            dragged.draggable = false;
        }
        dragged = null;
    });

    function clearDropMarks() {
        form.querySelectorAll('.drop-before, .drop-after').forEach(function (row) {
            row.classList.remove('drop-before', 'drop-after');
        });
    }

    // --- link picker --------------------------------------------------------------------
    var searchTimer = null;

    function linkParts(node) {
        var picker = node.closest('[data-link-picker]');
        return picker && {
            value: picker.querySelector('input[type=hidden]'),
            chosen: picker.querySelector('[data-link-chosen]'),
            label: picker.querySelector('[data-link-label]'),
            area: picker.querySelector('[data-link-search]'),
            input: picker.querySelector('input[type=search]'),
            list: picker.querySelector('[role=listbox]'),
            status: picker.querySelector('[data-link-status]')
        };
    }

    function closeResults(parts) {
        parts.list.hidden = true;
        parts.list.replaceChildren();
        parts.input.setAttribute('aria-expanded', 'false');
        parts.input.removeAttribute('aria-activedescendant');
    }

    function showResults(parts, results) {
        parts.list.replaceChildren();
        results.forEach(function (result, index) {
            var option = document.createElement('li');
            option.id = parts.list.id + '_' + index;
            option.setAttribute('role', 'option');
            option.setAttribute('aria-selected', 'false');
            option.dataset.value = result.value;
            option.dataset.title = result.title;
            var kind = document.createElement('span');
            kind.className = 'text-xs text-base-content/70 ml-2';
            kind.textContent = result.kind;
            option.append(result.title, kind);
            parts.list.append(option);
        });
        parts.list.hidden = results.length === 0;
        parts.input.setAttribute('aria-expanded', String(results.length > 0));
        parts.status.textContent = results.length ? strings.results + results.length : strings.noResults;
    }

    function choose(parts, option) {
        parts.value.value = option.dataset.value;
        parts.label.textContent = option.dataset.title;
        parts.chosen.hidden = false;
        parts.area.hidden = true;
        closeResults(parts);
        parts.status.textContent = '';
        parts.input.value = '';
        var row = parts.value.closest('[data-row]');
        var title = row.querySelector('input[name$="-title"]');
        if (title && !title.value) {
            title.value = option.dataset.title;
            title.dispatchEvent(new Event('input', {bubbles: true}));
        }
        markDirty();
        parts.chosen.querySelector('[data-link-clear]').focus();
    }

    form.addEventListener('input', function (event) {
        if (!event.target.matches('[data-link-search] input')) return;
        var parts = linkParts(event.target);
        window.clearTimeout(searchTimer);
        var query = parts.input.value.trim();
        if (query.length < 2) {
            closeResults(parts);
            parts.status.textContent = '';
            return;
        }
        searchTimer = window.setTimeout(function () {
            fetch(config.linksUrl + '&q=' + encodeURIComponent(query), {credentials: 'same-origin'})
                .then(function (response) {
                    if (!response.ok || response.redirected) throw new Error('lookup');
                    return response.json();
                })
                .then(function (answer) {
                    if (parts.input.value.trim() === query) showResults(parts, answer.results);
                })
                .catch(function () { parts.status.textContent = strings.loadFailed; });
        }, 250);
    });
    form.addEventListener('keydown', function (event) {
        if (!event.target.matches('[data-link-search] input')) return;
        var parts = linkParts(event.target);
        var options = Array.from(parts.list.children);
        var current = options.findIndex(function (option) { return option.getAttribute('aria-selected') === 'true'; });
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            if (!options.length) return;
            var next = (current + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length;
            if (current === -1 && event.key === 'ArrowUp') next = options.length - 1;
            options.forEach(function (option, index) { option.setAttribute('aria-selected', String(index === next)); });
            parts.input.setAttribute('aria-activedescendant', options[next].id);
            options[next].scrollIntoView({block: 'nearest'});
        } else if (event.key === 'Enter') {
            event.preventDefault();
            if (options[current]) choose(parts, options[current]);
        } else if (event.key === 'Escape') {
            closeResults(parts);
        }
    });
    form.addEventListener('click', function (event) {
        var option = event.target.closest('[data-link-picker] [role=option]');
        if (option) {
            choose(linkParts(option), option);
            return;
        }
        if (event.target.closest('[data-link-clear]')) {
            var parts = linkParts(event.target);
            parts.value.value = '';
            parts.chosen.hidden = true;
            parts.area.hidden = false;
            parts.input.focus();
            markDirty();
        }
    });

    // --- image picker ----------------------------------------------------------------------
    var imageDialog = document.getElementById('image-dialog');
    var imageBody = imageDialog.querySelector('[data-picker-body]');
    var onPick = null;
    var pickerQuery = '';

    // TinyMCE's own dialogs live in <body> below a modal <dialog>'s top layer,
    // so the picker opens above them and hands focus back when it closes.
    function openImagePicker(callback) {
        onPick = callback;
        pickerQuery = '';
        imageDialog.showModal();
        // Safari may leave the focus in the editor; Escape would not close it.
        imageDialog.querySelector('button').focus();
        loadImages(1);
    }

    function loadImages(page) {
        var url = config.pickerUrl + '?page=' + page + '&q=' + encodeURIComponent(pickerQuery);
        fetch(url, {credentials: 'same-origin'})
            .then(function (response) {
                if (!response.ok || response.redirected) throw new Error('picker');
                return response.text();
            })
            .then(function (html) { imageBody.innerHTML = html; })
            .catch(function () { imageBody.textContent = strings.loadFailed; });
    }

    function pick(url, alt) {
        imageDialog.close();
        if (onPick) onPick(url, alt);
    }

    imageDialog.addEventListener('click', function (event) {
        var image = event.target.closest('[data-pick]');
        var page = event.target.closest('[data-picker-page]');
        if (image) pick(image.dataset.pick, image.dataset.alt);
        if (page) loadImages(page.dataset.pickerPage);
    });
    imageDialog.addEventListener('submit', function (event) {
        if (event.target.matches('[data-picker-search]')) {
            event.preventDefault();
            pickerQuery = event.target.elements.q.value;
            loadImages(1);
        } else if (event.target.matches('[data-picker-upload]')) {
            event.preventDefault();
            var file = event.target.elements.file.files[0];
            var error = imageBody.querySelector('[data-picker-error]');
            error.hidden = true;
            upload(file, file.name).then(
                function (answer) { pick(answer.location, answer.alt); },
                function (message) {
                    error.textContent = message;
                    error.hidden = false;
                }
            );
        }
    });

    // --- blueprints ---------------------------------------------------------------------------
    // Ready-made layout blocks. The server delivers them with example texts in
    // the language of the content; from then on they are ordinary content.
    var blueprintDialog = document.getElementById('blueprint-dialog');
    var blueprintBody = blueprintDialog.querySelector('[data-blueprint-body]');
    var placeholders = new Set(JSON.parse(document.getElementById('studio-placeholders').textContent));
    var EXAMPLE_IMAGE = /\/img\/example(\.[0-9a-f]+)?\.svg([?#]|$)/;
    // The editor that opened the dialog, and where its cursor was.
    var blueprintTarget = null;

    function openBlueprints(editor) {
        blueprintTarget = {editor: editor, bookmark: editor.selection.getBookmark(2, true)};
        blueprintDialog.showModal();
        if (blueprintBody.querySelector('[data-blueprint]')) return;
        blueprintBody.textContent = '';
        fetch(config.blueprintsUrl, {credentials: 'same-origin'})
            .then(function (response) {
                if (!response.ok || response.redirected) throw new Error('blueprints');
                return response.text();
            })
            .then(function (html) { blueprintBody.innerHTML = html; })
            .catch(function () { blueprintBody.textContent = strings.loadFailed; });
    }

    blueprintDialog.addEventListener('click', function (event) {
        var filter = event.target.closest('[data-blueprint-filter]');
        var card = event.target.closest('.studio-blueprint');
        if (filter) {
            blueprintBody.querySelectorAll('[data-blueprint-filter]').forEach(function (button) {
                button.setAttribute('aria-pressed', String(button === filter));
            });
            blueprintBody.querySelectorAll('[data-category]').forEach(function (item) {
                item.hidden = Boolean(filter.dataset.blueprintFilter) && item.dataset.category !== filter.dataset.blueprintFilter;
            });
        } else if (card) {
            blueprintDialog.close();
            insertBlueprint(blueprintTarget, card.querySelector('[data-blueprint-html]').innerHTML);
        }
    });

    function insertBlueprint(target, html) {
        var editor = target.editor;
        var block;
        editor.focus();
        editor.selection.moveToBookmark(target.bookmark);
        // Selected text stays; the block goes behind it.
        editor.selection.collapse(false);
        editor.undoManager.transact(function () {
            block = placeBlock(editor, html);
        });
        var image = block.querySelector('img');
        if (image) {
            editor.selection.select(image);
            chooseImage(editor, image);
        } else {
            selectPlaceholder(editor, block);
        }
        block.scrollIntoView({block: 'nearest'});
        editor.nodeChanged();
    }

    // Between two paragraphs, or in the middle of one, which is then divided.
    // Never inside a heading, list, table or another block.
    function placeBlock(editor, html) {
        var body = editor.getBody();
        var holder = editor.getDoc().createElement('div');
        holder.innerHTML = window.tinymce.html.Serializer({}, editor.schema).serialize(editor.parser.parse(html));
        var block = holder.firstElementChild;
        var place = topBlock(editor, editor.selection.getEnd());
        if (!place) {
            body.append(block);
        } else if (editor.dom.isEmpty(place)) {
            place.replaceWith(block);
        } else if (place.nodeName !== 'P') {
            place.after(block);
        } else {
            var range = editor.selection.getRng().cloneRange();
            range.setEndAfter(place);
            var rest = range.extractContents().firstElementChild;
            place.after(block);
            if (rest && !editor.dom.isEmpty(rest)) block.after(rest);
            if (editor.dom.isEmpty(place)) place.remove();
        }
        if (!block.nextElementSibling) {
            // Room to continue writing. Left empty, it is not saved.
            block.after(emptyParagraph(editor));
            editor.studioAddedParagraph = true;
        }
        return block;
    }

    function topBlock(editor, node) {
        var body = editor.getBody();
        while (node && node !== body && node.parentNode !== body) node = node.parentNode;
        return node === body ? null : node;
    }

    function emptyParagraph(editor) {
        return editor.dom.create('p', {}, '<br data-mce-bogus="1">');
    }

    function isBlueprint(editor, node) {
        return node.nodeType === 1 && node.classList.contains('not-prose') && node.parentNode === editor.getBody();
    }

    function chooseImage(editor, image) {
        openImagePicker(function (url, alt) {
            editor.undoManager.transact(function () {
                var changed = image.getAttribute('src') !== url;
                editor.dom.setAttribs(image, {src: url, 'data-mce-src': url, width: null, height: null});
                // Without a description in the library the example stays and
                // reminds the author to write one. What was said about the
                // previous image does not hold for this one.
                if (alt || (changed && !isPlaceholder(image.alt))) {
                    editor.dom.setAttribs(image, {alt: alt || null, role: null});
                }
            });
            editor.focus();
            editor.selection.select(image);
            editor.nodeChanged();
        });
    }

    // TinyMCE draws the toolbar beside a block anew after every change of the
    // selection. When that falls between press and release, both hit different
    // buttons, and the browser reports no click: nothing would happen.
    var pressed = null;
    function toolbarButton(event) {
        return event.target.closest ? event.target.closest('.tox-pop button[data-mce-name]') : null;
    }
    document.addEventListener('mousedown', function (event) { pressed = toolbarButton(event); }, true);
    document.addEventListener('mouseup', function (event) {
        var button = toolbarButton(event), before = pressed;
        pressed = null;
        if (button && before && !before.isConnected && button.dataset.mceName === before.dataset.mceName) button.click();
    }, true);

    function setupBlocks(editor) {
        var ui = editor.ui.registry;
        function withBlock(change) {
            return function () {
                var block = topBlock(editor, editor.selection.getStart());
                if (block) editor.undoManager.transact(function () { change(block); });
                editor.focus();
                editor.nodeChanged();
            };
        }
        function addParagraph(place) {
            return withBlock(function (block) {
                var paragraph = place === 'before' ? block.previousElementSibling : block.nextElementSibling;
                if (!paragraph || paragraph.nodeName !== 'P' || !editor.dom.isEmpty(paragraph)) {
                    paragraph = emptyParagraph(editor);
                    block[place](paragraph);
                }
                editor.selection.setCursorLocation(paragraph, 0);
            });
        }
        ui.addButton('blueprint', {
            icon: 'template', text: strings.blueprint, tooltip: strings.blueprint,
            onAction: function () { openBlueprints(editor); }
        });
        ui.addButton('blockbefore', {text: strings.textBefore, onAction: addParagraph('before')});
        ui.addButton('blockafter', {text: strings.textAfter, onAction: addParagraph('after')});
        ui.addButton('blockremove', {
            icon: 'remove', tooltip: strings.removeBlueprint,
            onAction: withBlock(function (block) {
                var next = block.nextElementSibling || block.previousElementSibling || emptyParagraph(editor);
                block.replaceWith.apply(block, next.parentNode ? [] : [next]);
                editor.selection.setCursorLocation(next, 0);
            })
        });
        ui.addContextToolbar('blueprint', {
            predicate: function (node) { return isBlueprint(editor, node); },
            items: 'blockbefore blockafter | blockremove', position: 'node', scope: 'node'
        });
        ui.addButton('chooseimage', {
            icon: 'gallery', text: strings.chooseImage,
            onAction: function () { chooseImage(editor, editor.selection.getNode()); }
        });
        ui.addButton('describeimage', {
            icon: 'edit-block', tooltip: strings.describeImage,
            onAction: function () { editor.execCommand('mceImage'); }
        });

        // Enter in a list with icons: the new line gets the icon as well.
        editor.on('NewBlock', function (event) {
            var item = editor.dom.getParent(event.newBlock, 'li.flex');
            var previous = item && item.previousElementSibling;
            var icon = previous && previous.firstElementChild;
            if (!icon || icon.nodeName !== 'SPAN' || previous.children.length < 2) return;
            if (item.querySelector('p')) {
                // The line was divided: only the icon is missing.
                if (item.firstElementChild.nodeName !== 'SPAN') item.prepend(icon.cloneNode(true));
                return;
            }
            var line = icon.nextElementSibling.cloneNode(false);
            line.innerHTML = '<br data-mce-bogus="1">';
            item.replaceChildren(icon.cloneNode(true), line);
            editor.selection.setCursorLocation(line, 0);
        });
        editor.on('GetContent', function (event) {
            if (event.save && editor.studioAddedParagraph) event.content = event.content.replace(/(\s*<p>&nbsp;<\/p>)+\s*$/, '');
        });
        // Typing anywhere in an example text replaces all of it.
        editor.on('keydown', function (event) {
            var shortcut = (event.ctrlKey || event.metaKey) && !event.altKey;
            // 229: on-screen keyboards do not say which character follows.
            if (shortcut || !(event.key.length === 1 || event.keyCode === 229)) return;
            var range = editor.selection.getRng();
            var node = range.startContainer;
            if (range.collapsed && node.nodeType === Node.TEXT_NODE && isPlaceholder(node.data)) editor.selection.select(node);
        });
        var scheduled = false;
        editor.on('init input change undo redo SetContent', function () {
            if (scheduled) return;
            scheduled = true;
            window.requestAnimationFrame(function () {
                scheduled = false;
                if (!editor.removed) showPlaceholders(editor);
            });
        });
    }

    // --- what is still to do: example texts, images without a description
    function isPlaceholder(text) {
        return placeholders.has(text.replace(/\s+/g, ' ').trim());
    }

    function placeholderNodes(editor, root) {
        var walker = editor.getDoc().createTreeWalker(root, NodeFilter.SHOW_TEXT);
        var found = [];
        while (walker.nextNode()) {
            if (isPlaceholder(walker.currentNode.data)) found.push(walker.currentNode);
        }
        return found;
    }

    function selectPlaceholder(editor, root) {
        var node = placeholderNodes(editor, root)[0];
        if (node) editor.selection.select(node);
    }

    // Highlighted without touching the content, so nothing of it is ever saved.
    function showPlaceholders(editor) {
        var frame = editor.getWin();
        var texts = placeholderNodes(editor, editor.getBody());
        var count = texts.length;
        var undescribed = 0;
        editor.getBody().querySelectorAll('img').forEach(function (image) {
            count += EXAMPLE_IMAGE.test(image.getAttribute('src')) + isPlaceholder(image.alt);
            undescribed += !image.alt.trim() && !/^(presentation|none)$/i.test(image.getAttribute('role') || '');
        });
        if (frame.CSS && frame.CSS.highlights) {
            var highlight = new frame.Highlight();
            texts.forEach(function (node) {
                var range = editor.getDoc().createRange();
                range.selectNodeContents(node);
                highlight.add(range);
            });
            frame.CSS.highlights.set('studio-placeholder', highlight);
        }
        var textarea = editor.getElement();
        var note = textarea.closest('.studio-field').querySelector('[data-placeholder-note]');
        if (!note) {
            note = document.createElement('p');
            note.className = 'text-sm mt-1.5 studio-warn';
            note.dataset.placeholderNote = '';
            textarea.closest('.studio-field').append(note);
        }
        note.hidden = !count && !undescribed;
        note.textContent = [
            count ? strings.placeholders + count : '',
            undescribed ? strings.undescribed + undescribed : ''
        ].filter(Boolean).join(' · ');
    }

    // --- start -----------------------------------------------------------------------------
    document.querySelectorAll('[data-rows]').forEach(renumber);
    setUpFolding();
    // The reference translation stays open from one text to the next.
    form.querySelectorAll('[data-remember]').forEach(function (details) {
        var key = 'studio-' + details.dataset.remember;
        try {
            details.open = window.localStorage.getItem(key) === 'open';
            details.addEventListener('toggle', function () {
                window.localStorage.setItem(key, details.open ? 'open' : 'closed');
            });
        } catch (e) {
            // Without storage it simply starts folded.
        }
    });
    watchEditors(form);
    if (form.hasAttribute('data-dirty-start')) {
        markDirty();
        var problem = form.querySelector('[aria-invalid=true]');
        var details = problem && problem.closest('details');
        if (details) details.open = true;
        if (problem) openAround(problem);
        var message = form.querySelector('[data-form-error]');
        if (message) message.focus();
    }
})();
