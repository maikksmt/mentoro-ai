// Reading aids of the public site. Every page works without them.
(function () {
    'use strict';

    const texts = document.currentScript.dataset;

    // The menus in the header are popovers: the browser opens and closes them. Only
    // tabbing past the last entry would leave one open over the page.
    document.querySelectorAll('.header-menu').forEach((menu) => {
        menu.addEventListener('focusout', ({relatedTarget}) => {
            if (relatedTarget && !menu.contains(relatedTarget) && relatedTarget.getAttribute('popovertarget') !== menu.id) menu.hidePopover();
        });
    });
    document.querySelector('[data-cookie-settings]')?.addEventListener('click', (event) => {
        event.preventDefault();
        window.klaro?.show(window.klaroConfig, true);
    });

    // How much air a text has. The choice stays in this browser; where nothing may be
    // stored it holds for the page. The head of base.html applies it on the next one.
    const readingViews = document.querySelectorAll('.reading-switch input');
    if (readingViews.length) {
        const KEY = 'mentoroai-reading';
        const root = document.documentElement;
        const show = (view) => {
            root.dataset.reading = view;
            readingViews.forEach((input) => { input.checked = input.value === view; });
        };
        const showStored = () => {
            try {
                const stored = window.localStorage.getItem(KEY);
                show([...readingViews].some((input) => input.value === stored) ? stored : 'standard');
            } catch { /* not allowed: keep what is shown */ }
        };
        show(root.dataset.reading);
        readingViews.forEach((input) => input.addEventListener('change', () => {
            show(input.value);
            try {
                if (input.value === 'standard') window.localStorage.removeItem(KEY);
                else window.localStorage.setItem(KEY, input.value);
            } catch { /* not allowed: it holds for this page */ }
        }));
        // Changed in another tab, or on a page before going back to this one.
        window.addEventListener('storage', ({key}) => { if (key === KEY || key === null) showStored(); });
        window.addEventListener('pageshow', ({persisted}) => { if (persisted) showStored(); });
    }

    // A table or code block wider than the text scrolls in its own frame, which
    // the keyboard has to be able to reach.
    const makeScrollable = (element) => {
        if (element.scrollWidth > element.clientWidth + 1) {
            element.tabIndex = 0;
            element.setAttribute('role', 'region');
            element.setAttribute('aria-label', texts.scrollLabel);
        } else {
            ['tabindex', 'role', 'aria-label'].forEach((name) => element.removeAttribute(name));
        }
    };

    const frames = [];
    document.querySelectorAll('.prose table').forEach((table) => {
        if (table.closest('.table-scroll')) return;
        const frame = document.createElement('div');
        frame.className = 'table-scroll';
        table.replaceWith(frame);
        frame.append(table);
        frames.push(frame);
    });
    document.querySelectorAll('.prose pre').forEach((block) => {
        frames.push(block);
        // Examples in a text can be copied, too. The click is handled where the
        // prompt button's is, which copies a <pre> unchanged.
        if (block.closest('.copy-block')) return;
        const frame = document.createElement('div');
        frame.className = 'copy-block code-frame';
        block.replaceWith(frame);
        block.dataset.copySource = '';
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'btn btn-neutral btn-sm';
        button.dataset.copyDefaultLabel = texts.copy;
        button.dataset.copySuccess = texts.copied;
        button.dataset.copyError = texts.copyError;
        button.setAttribute('aria-live', 'polite');
        const label = document.createElement('span');
        label.className = 'copy-label';
        label.textContent = texts.copy;
        button.append(label);
        frame.append(button, block);
    });
    if (frames.length) {
        const observer = new ResizeObserver((entries) => entries.forEach((entry) => makeScrollable(entry.target)));
        frames.forEach((frame) => observer.observe(frame));
    }

    // Filters apply as soon as they are changed. Whoever steps through a list
    // with the keyboard decides with the button when it is the right entry.
    document.querySelectorAll('form[data-submit-on-change]').forEach((form) => {
        let withKeys = false;
        form.addEventListener('keydown', () => { withKeys = true; });
        form.addEventListener('pointerdown', () => { withKeys = false; });
        form.addEventListener('change', (event) => {
            if (event.target.matches('select, [type=checkbox]') && !withKeys) form.requestSubmit();
        });
    });

    // Outline: folded above the text on small screens, always open beside it on
    // wide ones. The entry of the section being read is marked.
    const outline = document.querySelector('[data-outline]');
    if (!outline) return;
    const wide = window.matchMedia('(min-width: 1024px)');
    const summary = outline.querySelector('summary');
    const fit = () => {
        // Beside the text the title is only a title, not a control.
        outline.open = wide.matches;
        outline.classList.toggle('is-fixed', wide.matches);
        summary.tabIndex = wide.matches ? -1 : 0;
    };
    wide.addEventListener('change', fit);
    fit();
    summary.addEventListener('click', (event) => {
        if (wide.matches) event.preventDefault();
    });

    const links = new Map();
    outline.querySelectorAll('a[href^="#"]').forEach((link) => {
        const heading = document.getElementById(decodeURIComponent(link.hash.slice(1)));
        if (heading) links.set(heading, link);
        link.addEventListener('click', () => {
            if (!wide.matches) outline.open = false;
        });
    });
    const headings = [...links.keys()];
    const visible = new Set();
    const mark = (heading) => links.forEach((link, key) => {
        if (key === heading) link.setAttribute('aria-current', 'true');
        else link.removeAttribute('aria-current');
    });
    const reading = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) visible.add(entry.target);
            else visible.delete(entry.target);
        });
        const first = headings.find((heading) => visible.has(heading));
        if (first) mark(first);
        else mark(headings.filter((heading) => heading.getBoundingClientRect().top < 120).pop());
    }, {rootMargin: '-80px 0px -60% 0px'});
    headings.forEach((heading) => reading.observe(heading));
})();
