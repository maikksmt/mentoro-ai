// Reading aids of the public site. Every page works without them.
(function () {
    'use strict';

    // A table or code block wider than the text scrolls in its own frame, which
    // the keyboard has to be able to reach.
    const makeScrollable = (element) => {
        if (element.scrollWidth > element.clientWidth + 1) element.tabIndex = 0;
        else element.removeAttribute('tabindex');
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
    document.querySelectorAll('.prose pre').forEach((block) => frames.push(block));
    if (frames.length) {
        const observer = new ResizeObserver((entries) => entries.forEach((entry) => makeScrollable(entry.target)));
        frames.forEach((frame) => observer.observe(frame));
    }

    // Outline: folded above the text on small screens, always open beside it on
    // wide ones. The entry of the section being read is marked.
    const outline = document.querySelector('[data-outline]');
    if (!outline) return;
    const wide = window.matchMedia('(min-width: 1024px)');
    wide.addEventListener('change', () => {
        outline.open = wide.matches;
    });
    outline.querySelector('summary').addEventListener('click', (event) => {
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
