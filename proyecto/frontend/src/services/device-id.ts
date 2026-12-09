const DEVICE_TOKEN_KEY = "zarpi.deviceToken.v1";

function createDeviceToken(): string {
  const bytes = new Uint8Array(32);
  window.crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function getDeviceToken(): string {
  try {
    const stored = window.localStorage.getItem(DEVICE_TOKEN_KEY);
    if (stored && /^[a-f0-9]{64}$/.test(stored)) {
      return stored;
    }

    const token = createDeviceToken();
    window.localStorage.setItem(DEVICE_TOKEN_KEY, token);
    return token;
  } catch {
    return createDeviceToken();
  }
}
