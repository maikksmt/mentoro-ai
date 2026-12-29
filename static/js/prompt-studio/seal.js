// Encryption with a password, for the storage on the device (storage.js) and
// for accounts with an extra password (account.js). Web Crypto only.

import { ImportError } from './transfer.js';

// PBKDF2-SHA-256. The number is stored, so that it can grow later.
export const ITERATIONS = 600_000;
export const ITERATIONS_ALLOWED = [100_000, 10_000_000];

const encoder = new TextEncoder();
const decoder = new TextDecoder();

function toBase64(bytes) {
    let binary = '';
    for (let start = 0; start < bytes.length; start += 0x8000) binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
    return btoa(binary);
}

const fromBase64 = (text) => Uint8Array.from(atob(text), (character) => character.charCodeAt(0));

const through = async (bytes, stream) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());

export const isBox = (box) => typeof box?.iv === 'string' && typeof box.data === 'string';

export const newSalt = () => toBase64(globalThis.crypto.getRandomValues(new Uint8Array(16)));

/** Whether an error means that stored data is damaged, not that something else went wrong. */
export const isDamage = (error) => error instanceof ImportError || error instanceof TypeError || error instanceof SyntaxError
    || error?.name === 'OperationError' || error?.name === 'InvalidCharacterError';

export function createSeal(subtle) {
    return {
        // `place` binds a box to where it lies, so that nobody can exchange two of them.
        async seal(key, value, place) {
            const iv = globalThis.crypto.getRandomValues(new Uint8Array(12));
            const packed = typeof CompressionStream === 'function';
            const plain = encoder.encode(JSON.stringify(value));
            const bytes = packed ? await through(plain, new CompressionStream('gzip')) : plain;
            const additionalData = encoder.encode(`${place}|${packed}`);
            const data = await subtle.encrypt({ name: 'AES-GCM', iv, additionalData }, key, bytes);
            return { iv: toBase64(iv), data: toBase64(new Uint8Array(data)), packed };
        },

        async open(key, box, place) {
            const packed = box.packed === true;
            const plain = new Uint8Array(await subtle.decrypt(
                { name: 'AES-GCM', iv: fromBase64(box.iv), additionalData: encoder.encode(`${place}|${packed}`) }, key, fromBase64(box.data),
            ));
            return JSON.parse(decoder.decode(packed ? await through(plain, new DecompressionStream('gzip')) : plain));
        },

        async deriveKey(password, salt, rounds) {
            const material = await subtle.importKey('raw', encoder.encode(password.normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
            return subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: fromBase64(salt), iterations: rounds }, material,
                { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
        },
    };
}
