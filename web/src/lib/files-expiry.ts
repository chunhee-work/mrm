/** Case files are deleted from storage 30 days after upload (bucket lifecycle rule, 2026-12-09). */
export const FILE_LIFE_DAYS = 30;
/** How many days before the deletion an open case starts to warn. */
export const FILE_WARN_DAYS = 7;
const DAY = 86_400_000;

/**
 * Days of file life left for a case that is not finished, only once it is within the warning window; undefined before that.
 * The case's creation time stands for the upload time (a case is created by its first upload). 0 = today or already past.
 */
export function filesLeftDays(createdAt: Date, now = Date.now()): number | undefined {
  const left = Math.ceil((createdAt.getTime() + FILE_LIFE_DAYS * DAY - now) / DAY);
  return left <= FILE_WARN_DAYS ? Math.max(0, left) : undefined;
}
