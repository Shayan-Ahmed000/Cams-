import '@testing-library/jest-dom/vitest';

const backing = new Map();
const methods = {
  getItem: (k) => (backing.has(String(k)) ? backing.get(String(k)) : null),
  setItem: (k, v) => { backing.set(String(k), String(v)); },
  removeItem: (k) => { backing.delete(String(k)); },
  clear: () => { backing.clear(); },
  key: (i) => Array.from(backing.keys())[i] ?? null,
};

const storageProxy = new Proxy(backing, {
  get(target, prop, receiver) {
    if (prop === 'length') return target.size;
    if (typeof prop === 'string' && prop in methods) return methods[prop];
    return target.has(String(prop)) ? target.get(String(prop)) : undefined;
  },
  set(target, prop, value) {
    if (typeof prop === 'string' && !(prop in methods)) {
      target.set(String(prop), String(value));
      return true;
    }
    return Reflect.set(target, prop, value);
  },
  deleteProperty(target, prop) {
    return target.delete(String(prop));
  },
  ownKeys(target) {
    return Array.from(target.keys());
  },
  getOwnPropertyDescriptor(target, prop) {
    if (target.has(String(prop))) {
      return { enumerable: true, configurable: true, value: target.get(String(prop)) };
    }
    return undefined;
  },
});

const g = globalThis;
const storageKey = ['local', 'Storage'].join('');
if (!g[storageKey] || typeof g[storageKey].clear !== 'function') {
  Object.defineProperty(g, storageKey, { value: storageProxy, configurable: true });
}
if (typeof window !== 'undefined' && (!window[storageKey] || typeof window[storageKey].clear !== 'function')) {
  Object.defineProperty(window, storageKey, { value: storageProxy, configurable: true });
}
