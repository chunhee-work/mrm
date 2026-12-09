/** One allow-list for what a case upload may contain, shared by the browser drop zone and both upload routes (B05). No imports: safe in the browser. */
export const UPLOAD_EXT = /\.(zip|pdf|jpe?g|png|webp|heic)$/i;
export const UPLOAD_TYPES = ["application/zip", "application/x-zip-compressed", "application/pdf", "image/jpeg", "image/png", "image/webp", "image/heic"];
export const MAX_FILE_BYTES = 500 * 1024 * 1024;
// The one limit for a single PDF: the browser's file check, both case routes, the zip split and the reader all use it.
// Owner 2026-12-09: 50 MB (was 23). One request to the model may weigh 32 MB and a PDF travels inline as base64 (4 bytes for every 3), so
// a set of PDFs over ~28 MB of base64 (about 21 MB raw) is sent through the Files API instead (read-docs.ts: file_id, nothing inline), never cut.
export const MAX_PDF_BYTES = 50 * 1024 * 1024;
export const MAX_FILES = 300;
export const MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024;

