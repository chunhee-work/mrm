/** Plan #330 gate. A save that creates or replaces the stored Merimen login needs an active signed authorisation.
 * Names-only saves, a save that sends no login fields, and deleting never do. Empty strings are not a login. */
export function loginSaveNeedsAuthorisation(body: { username?: unknown; password?: unknown } | null | undefined): boolean {
  return !!(body?.username || body?.password);
}
export const loginSaveAllowed = (wantsLogin: boolean, active: boolean) => !wantsLogin || active;
