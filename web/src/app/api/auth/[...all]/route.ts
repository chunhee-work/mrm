import { auth } from "@/lib/auth";
import { toNextJsHandler } from "better-auth/next-js";
export const { GET, POST } = toNextJsHandler(auth);
// Node.js, not Edge: the bot check keeps a marker in AsyncLocalStorage (turnstile.ts).
export const runtime = "nodejs";
