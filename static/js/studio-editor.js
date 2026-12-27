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

    form.addEventListener('input', markDirty);
    form.addEventListener('change', markDirty);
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

    var FULL_TOOLBAR = 'styles | bold italic link image | bullist numlist | table codesample blockquote underline | ' +
        'alignleft aligncenter alignright alignjustify outdent indent | undo redo | removeformat charmap emoticons media ' +
        'searchreplace visualblocks visualchars wordcount code preview fullscreen';
    var COMPACT_TOOLBAR = 'bold italic | bullist numlist | link image | styles table code fullscreen';

    function editorOptions(textarea) {
        var full = textarea.dataset.richtext === 'full';
        return {
            target: textarea,
            license_key: 'gpl',
            language: config.languageUrl ? config.language : undefined,
            language_url: config.languageUrl || undefined,
            menubar: false,
            branding: false,
            promotion: false,
            plugins: 'anchor autolink autoresize charmap code codesample emoticons fullscreen image link lists ' +
                'media preview quickbars searchreplace table visualblocks visualchars wordcount',
            // The bar next to selected text; inserting stays in the toolbar.
            quickbars_insert_toolbar: false,
            toolbar: full ? FULL_TOOLBAR : COMPACT_TOOLBAR,
            toolbar_mode: 'sliding',
            min_height: full ? 360 : 170,
            max_height: full ? 900 : 480,
            autoresize_bottom_margin: 16,
            skin: isDark() ? 'oxide-dark' : 'oxide',
            // The same stylesheet and classes the public page uses, so the
            // text looks here as it will look there.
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
                editor.on('input change undo redo', function () {
                    if (editor.isDirty()) markDirty();
                });
                editor.addShortcut('meta+s', 'Save', save);
                editor.on('init', function () {
                    editor.getDoc().documentElement.lang = textarea.closest('[lang]').lang;
                    editor.getDoc().documentElement.dataset.theme = document.documentElement.dataset.theme;
                });
            }
        };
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
        html = html.replace(/__(section|item|entry|tier|affiliate)__/g, function (match, kind) {
            return kind === 'section' && section ? section.dataset.key : key;
        });
        var holder = document.createElement('div');
        holder.innerHTML = html;
        var row = holder.firstElementChild;
        list.append(row);
        renumber(list);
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
            watchEditors(row);
            renumber(row.parentElement);
            row.querySelector('[data-remove-row]').focus();
        });
        note.append(undo);
        row.append(note);
        renumber(row.parentElement);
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

    // --- start -----------------------------------------------------------------------------
    document.querySelectorAll('[data-rows]').forEach(renumber);
    watchEditors(form);
    if (form.hasAttribute('data-dirty-start')) {
        markDirty();
        var problem = form.querySelector('[aria-invalid=true]');
        var details = problem && problem.closest('details');
        if (details) details.open = true;
        var message = form.querySelector('[data-form-error]');
        if (message) message.focus();
    }
})();
