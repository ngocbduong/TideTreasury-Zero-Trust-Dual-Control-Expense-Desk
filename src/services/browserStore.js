// What this browser keeps between visits: approvers' keys, and how far it has seen the audit log.

function openStore() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("tidetreasury-signing", 2);
    request.onupgradeneeded = () => {
      for (const name of ["keys", "log"]) {
        if (!request.result.objectStoreNames.contains(name)) request.result.createObjectStore(name);
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

/** Runs `action(store)`, which returns a request, in one transaction and resolves to its result. */
export async function useStore(name, mode, action) {
  const db = await openStore();
  try {
    return await new Promise((resolve, reject) => {
      const transaction = db.transaction(name, mode);
      const request = action(transaction.objectStore(name));
      transaction.oncomplete = () => resolve(request.result);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    db.close();
  }
}
