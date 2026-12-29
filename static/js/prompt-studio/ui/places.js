// The two places for projects, in words: this device and the account.

import { fill, gettext, ngettext } from '../i18n.js';

const DEVICE_PROBLEMS = {
    conflict: () => gettext('This project was changed in another tab. Your state here is not stored; store it as a copy or download it.'),
    deleted: () => gettext('The stored project was deleted in another tab. It is not stored any more.'),
    password: () => gettext('This password does not fit the stored projects.'),
    locked: () => gettext('The stored projects are locked. Your state here is not stored.'),
    damaged: () => gettext('The stored data cannot be read. Nothing was overwritten. Delete everything stored to use the storage again.'),
    limit: () => gettext('There is no room for more projects. Delete one first.'),
    full: () => gettext('The storage of the browser is full. Download the project instead.'),
    unavailable: () => gettext('The browser does not allow storage. Download the project instead.'),
};

const ACCOUNT_PROBLEMS = {
    conflict: () => gettext('This project was changed on another device or in another tab. Your state here is not stored; store it as a copy or download it.'),
    deleted: () => gettext('This project was deleted from your account on another device or in another tab. It is not stored any more.'),
    password: () => gettext('This password does not fit the projects in your account.'),
    locked: () => gettext('The projects in your account are protected with an extra password. Unlock them first. Your state here is not stored.'),
    damaged: () => gettext('The project in your account cannot be read. Nothing was overwritten.'),
    limit: DEVICE_PROBLEMS.limit,
    full: () => gettext('The space in your account is used up. Delete projects you no longer need, or download this one.'),
    toolarge: () => gettext('This project is too large for your account. Store it on this device or download it.'),
    signedout: () => gettext('You are no longer signed in here. Your state is not stored in your account. Store it on this device or download it, then sign in and reload the page.'),
    off: () => gettext('Storage in your account is switched off. Your state here is not stored in it.'),
    offline: () => gettext('Your account cannot be reached at the moment. Try again later.'),
    relocked: () => gettext('The extra password was removed or replaced on another device. Your state here is not stored. Choose again where to store it.'),
    unsure: () => gettext('The connection broke, so it is not certain whether the password is set. Try again with the same password. If you are asked for the extra password later, it is this one.'),
};

export const problemOf = (reason, place) => (place === 'account'
    ? (ACCOUNT_PROBLEMS[reason] ?? ACCOUNT_PROBLEMS.offline)() : DEVICE_PROBLEMS[reason]());

export const PLACES = {
    device: {
        heading: () => gettext('Stored on this device'),
        note: () => gettext('stored on this device'),
        stored: () => gettext('Stored on this device, encrypted. Changes are stored as well.'),
        removed: () => gettext('Removed from this device. The project stays open here.'),
        deleted: () => gettext('Deleted from this device.'),
        stuck: () => gettext('It could not be deleted and is still on this device. Try again, or delete the website data in the settings of your browser.'),
        newer: () => gettext('A newer state from another tab was not deleted. It is in the list under "Stored on this device".'),
        leave: () => gettext('Store on this device and leave'),
        count: (count) => fill(ngettext('{count} project is stored on this device.', '{count} projects are stored on this device.', count), { count }),
        clear: () => gettext('Delete everything stored'),
        clearAsk: () => gettext('All projects of the Prompt Studio are removed from this device.'),
        deleteAsk: () => gettext('It is removed from this device. An open project stays open until you leave the page.'),
    },
    account: {
        heading: () => gettext('Stored in your account'),
        note: () => gettext('stored in your account'),
        stored: () => gettext('Stored in your account. Changes are stored as well.'),
        removed: () => gettext('Removed from your account. The project stays open here.'),
        deleted: () => gettext('Deleted from your account.'),
        stuck: () => gettext('Your account did not confirm the deletion, so the project may still be there. Try again later.'),
        newer: () => gettext('A newer state from another device or tab was not deleted. It is in the list under "Stored in your account".'),
        leave: () => gettext('Store in my account and leave'),
        count: (count) => fill(ngettext('{count} project is stored in your account.', '{count} projects are stored in your account.', count), { count }),
        clear: () => gettext('Delete everything in the account'),
        clearAsk: () => gettext('All projects of the Prompt Studio are removed from your account, on all devices. An extra password is removed, too.'),
        deleteAsk: () => gettext('It is removed from your account, on all devices. An open project stays open until you leave the page.'),
    },
};

/** What the password dialog says. */
export const PASSWORD_TEXTS = {
    device: {
        create: () => ({
            title: gettext('Choose a password for your projects'), ok: gettext('Set password and store'),
            text: gettext('Your projects are encrypted with it before they are stored in this browser. It is not saved anywhere: without it nobody can open them again, and we cannot reset it.'),
        }),
        unlock: () => ({
            title: gettext('Unlock your stored projects'), ok: gettext('Unlock'),
            text: gettext('Enter the password you chose for this browser. If you have forgotten it, you can only delete the stored projects.'),
        }),
    },
    account: {
        create: () => ({
            title: gettext('Protect your account projects with an extra password'), ok: gettext('Set password'),
            text: gettext('Your browser then encrypts the projects before sending them, so that MentoroAI cannot read what is stored. Do not use the password of your account. If you forget the extra password, the projects are lost: we cannot reset it.'),
        }),
        unlock: () => ({
            title: gettext('Unlock the projects in your account'), ok: gettext('Unlock'),
            text: gettext('Enter the extra password you chose for your projects, not the one of your account. If you have forgotten it, you can only delete the projects.'),
        }),
    },
};
