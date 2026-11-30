import { openDB } from 'idb';

const DB_NAME = 'railvoice-offline-db';
const DB_VERSION = 1;

async function getDb() {
  return openDB(DB_NAME, DB_VERSION, {
    upgrade(db) {
      if (!db.objectStoreNames.contains('tickets')) {
        const store = db.createObjectStore('tickets', { keyPath: 'pnr' });
        store.createIndex('created_at', 'created_at');
      }
      if (!db.objectStoreNames.contains('audioCache')) {
        db.createObjectStore('audioCache', { keyPath: 'key' });
      }
    },
  });
}

export async function saveTicketsOffline(tickets) {
  if (!Array.isArray(tickets)) return;
  const db = await getDb();
  const tx = db.transaction('tickets', 'readwrite');
  for (const t of tickets) {
    await tx.store.put(t);
  }
  await tx.done;
}

export async function saveSingleTicketOffline(ticket) {
  if (!ticket?.pnr) return;
  const db = await getDb();
  await db.put('tickets', ticket);
}

export async function getOfflineTickets() {
  const db = await getDb();
  const all = await db.getAll('tickets');
  return all.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
}

export async function cacheStaticAudio(key, payload) {
  const db = await getDb();
  await db.put('audioCache', { key, ...payload, cachedAt: Date.now() });
}

export async function getCachedAudio(key) {
  const db = await getDb();
  return db.get('audioCache', key);
}
