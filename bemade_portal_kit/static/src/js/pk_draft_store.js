/*
 * Task 1542 (epic #1535) — the device draft store of the app shell.
 *
 * localStorage, namespaced by database + user id + record key:
 *   pk_draft:<db>:<uid>:<recordKey>  ->  {"value": ..., "writeDate": ..., "at": ms}
 * The db / uid come from the shell root (data-pk-db / data-pk-uid). Drafts of
 * ANOTHER user (shared device) are discarded when the shell loads, and every
 * draft is cleared on « Déconnexion » (the consumer calls clearAllDrafts).
 * Never used for health data read from the server — only what the user typed
 * and has not sent.
 *
 * Task 5543: the one-release move of the drafts stored under the first
 * consumer's old prefix (task 5198) is gone; only « pk_draft: » is read.
 */
export const DRAFT_PREFIX = "pk_draft:";

function storage() {
    try {
        return window.localStorage;
    } catch {
        return null; // private mode / blocked storage: drafts are simply off
    }
}

/** ``<db>:<uid>:`` of the current shell, or null outside the shell. */
function scope() {
    const app = document.querySelector(".o_pk_app[data-pk-uid]");
    if (!app || !app.dataset.pkUid) {
        return null;
    }
    return `${app.dataset.pkDb || ""}:${app.dataset.pkUid}:`;
}

/** Every draft key on this device. */
function allKeys(store) {
    const keys = [];
    for (let i = 0; i < store.length; i++) {
        const key = store.key(i);
        if (key && key.startsWith(DRAFT_PREFIX)) {
            keys.push(key);
        }
    }
    return keys;
}

function remove(store, key) {
    try {
        store.removeItem(key);
    } catch {
        // ignore
    }
}

export function readDraft(recordKey) {
    const store = storage();
    const ownScope = scope();
    if (!store || !ownScope) {
        return null;
    }
    try {
        const raw = store.getItem(DRAFT_PREFIX + ownScope + recordKey);
        return raw ? JSON.parse(raw) : null;
    } catch {
        return null;
    }
}

export function writeDraft(recordKey, draft) {
    const store = storage();
    const ownScope = scope();
    if (!store || !ownScope) {
        return false;
    }
    try {
        store.setItem(DRAFT_PREFIX + ownScope + recordKey, JSON.stringify({ ...draft, at: Date.now() }));
        return true;
    } catch {
        return false;
    }
}

export function removeDraft(recordKey) {
    const store = storage();
    const ownScope = scope();
    if (store && ownScope) {
        remove(store, DRAFT_PREFIX + ownScope + recordKey);
    }
}

/** Drop every draft that does not belong to the current db + user. */
export function purgeForeignDrafts() {
    const store = storage();
    const ownScope = scope();
    if (!store || !ownScope) {
        return;
    }
    for (const key of allKeys(store)) {
        if (key.startsWith(DRAFT_PREFIX + ownScope)) {
            continue;
        }
        remove(store, key);
    }
}

/** Logout: drop every draft on this device. */
export function clearAllDrafts() {
    const store = storage();
    if (!store) {
        return;
    }
    for (const key of allKeys(store)) {
        remove(store, key);
    }
}

/**
 * Task 1539: drop this user's drafts whose record key starts with
 * ``keyPrefix`` (a NEW injury / note once « Créer » / « Ajouter » landed).
 */
export function removeDraftsWithPrefix(keyPrefix) {
    const store = storage();
    const ownScope = scope();
    if (!store || !ownScope || !keyPrefix) {
        return;
    }
    for (const key of allKeys(store)) {
        if (key.startsWith(DRAFT_PREFIX + ownScope + keyPrefix)) {
            remove(store, key);
        }
    }
}
