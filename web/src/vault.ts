import type { LocalSave } from './state'
const name = 'helios.session.v1'
function openVault() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open(name, 1)
    request.onupgradeneeded = () => request.result.createObjectStore('keys')
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function localKey() {
  const db = await openVault()
  try {
    const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, [
      'encrypt',
      'decrypt',
    ])
    return await new Promise<CryptoKey>((resolve, reject) => {
      const transaction = db.transaction('keys', 'readwrite')
      const store = transaction.objectStore('keys')
      const query = store.get('device')
      query.onsuccess = () => {
        if (!query.result) store.add(key, 'device')
      }
      transaction.oncomplete = () => resolve(query.result || key)
      transaction.onabort = () => reject(transaction.error)
    })
  } finally {
    db.close()
  }
}

// Only encrypted, session-scoped owner credentials and save metadata. Never store a share token.
export async function remember(records: LocalSave[]) {
  if (!records.length) {
    sessionStorage.removeItem(name)
    return
  }
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const bytes = new TextEncoder().encode(JSON.stringify(records))
  const encrypted = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await localKey(), bytes)
  sessionStorage.setItem(
    name,
    JSON.stringify({ iv: [...iv], bytes: [...new Uint8Array(encrypted)] }),
  )
}

export async function recall(): Promise<LocalSave[]> {
  const raw = sessionStorage.getItem(name)
  if (!raw) return []
  const { iv, bytes } = JSON.parse(raw)
  const clear = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: new Uint8Array(iv) },
    await localKey(),
    new Uint8Array(bytes),
  )
  return JSON.parse(new TextDecoder().decode(clear))
}
