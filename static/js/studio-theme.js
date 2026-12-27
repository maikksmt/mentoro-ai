// Runs before first paint. Same storage key as the public site, so the choice
// carries over in both directions.
(function () {
    var themes = ['mentoroai-light', 'mentoroai-dark'];
    var stored = null;
    try {
        stored = window.localStorage.getItem('mentoroai-theme');
    } catch (e) {
        // Storage blocked: follow the system setting.
    }
    var system = window.matchMedia('(prefers-color-scheme: dark)').matches ? themes[1] : themes[0];
    document.documentElement.dataset.theme = themes.indexOf(stored) !== -1 ? stored : system;
})();
