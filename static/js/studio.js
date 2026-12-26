// Behaviour shared by all Studio pages. Everything here is an enhancement of
// links and forms that work without it, except where noted.
(function () {
    'use strict';

    // --- theme -------------------------------------------------------------
    document.querySelectorAll('[data-theme-toggle]').forEach(function (button) {
        button.addEventListener('click', function () {
            var root = document.documentElement;
            var next = root.dataset.theme === 'mentoroai-dark' ? 'mentoroai-light' : 'mentoroai-dark';
            root.dataset.theme = next;
            try {
                window.localStorage.setItem('mentoroai-theme', next);
            } catch (e) {
                // Applies to this page only.
            }
            document.dispatchEvent(new CustomEvent('studio:theme'));
        });
    });

    // --- navigation on small screens -----------------------------------------
    var nav = document.getElementById('studio-nav');
    var toggle = document.querySelector('[data-nav-toggle]');
    var scrim = document.querySelector('[data-nav-scrim]');
    var main = document.getElementById('studio-main');

    function setNav(open) {
        nav.classList.toggle('is-open', open);
        toggle.setAttribute('aria-expanded', String(open));
        scrim.hidden = !open;
        main.inert = open;
        if (open) {
            nav.querySelector('[data-nav-close]').focus();
        } else {
            toggle.focus();
        }
    }

    if (nav && toggle) {
        toggle.addEventListener('click', function () { setNav(true); });
        nav.querySelector('[data-nav-close]').addEventListener('click', function () { setNav(false); });
        scrim.addEventListener('click', function () { setNav(false); });
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && nav.classList.contains('is-open')) setNav(false);
        });
        window.matchMedia('(min-width: 1024px)').addEventListener('change', function (event) {
            if (event.matches && nav.classList.contains('is-open')) setNav(false);
        });
    }

    // --- filters apply on change ----------------------------------------------
    document.querySelectorAll('[data-autosubmit]').forEach(function (form) {
        form.querySelector('[data-autosubmit-button]').classList.add('sr-only', 'focus:not-sr-only');
        form.addEventListener('change', function (event) {
            if (event.target.tagName === 'SELECT') form.requestSubmit();
        });
        // Keep addresses short: empty filters are left out.
        form.addEventListener('submit', function () {
            form.querySelectorAll('select, input').forEach(function (control) {
                if (!control.value) control.disabled = true;
            });
        });
        window.addEventListener('pageshow', function () {
            form.querySelectorAll('select, input').forEach(function (control) { control.disabled = false; });
        });
    });

    // --- filterable check lists ------------------------------------------------
    function setUpCheckList(list) {
        var filter = list.querySelector('[data-check-filter]');
        var summary = list.querySelector('[data-check-summary]');
        var items = Array.from(list.querySelectorAll('[data-check-item]'));
        filter.hidden = items.length < 8;

        function summarise() {
            summary.textContent = items
                .filter(function (item) { return item.querySelector('input').checked; })
                .map(function (item) { return item.textContent.trim(); })
                .join(', ');
        }

        filter.addEventListener('input', function () {
            var wanted = filter.value.trim().toLowerCase();
            items.forEach(function (item) {
                item.hidden = wanted !== '' && item.textContent.toLowerCase().indexOf(wanted) === -1;
            });
        });
        filter.addEventListener('keydown', function (event) {
            // Enter here means "search", never "save the content".
            if (event.key === 'Enter') event.preventDefault();
        });
        // The filter is not content: it must not mark the form as changed.
        ['input', 'change'].forEach(function (name) {
            filter.addEventListener(name, function (event) { event.stopPropagation(); });
        });
        list.addEventListener('change', summarise);
        summarise();
    }

    document.querySelectorAll('[data-check-list]').forEach(setUpCheckList);

    // --- confirmation dialog ------------------------------------------------------
    // Registered on `document` in the capture phase, so the question comes
    // before any other click or submit handling.
    var dialog = document.getElementById('confirm-dialog');
    if (dialog) {
        document.addEventListener('click', function (event) {
            var button = event.target.closest('[data-confirm]');
            if (!button || button.dataset.confirmed === 'yes') return;
            event.preventDefault();
            event.stopPropagation();
            if (button.hasAttribute('data-needs-saved') && window.studioIsDirty && window.studioIsDirty()) {
                window.studioNeedsSaving();
                return;
            }
            document.getElementById('confirm-title').textContent = button.dataset.confirm;
            document.getElementById('confirm-text').textContent = button.dataset.confirmText || '';
            document.getElementById('confirm-ok').textContent = button.dataset.confirmOk;
            dialog.returnValue = '';
            dialog.addEventListener('close', function () {
                if (dialog.returnValue !== 'ok') return;
                button.dataset.confirmed = 'yes';
                button.click();
                delete button.dataset.confirmed;
            }, {once: true});
            dialog.showModal();
        }, true);
    }
})();
