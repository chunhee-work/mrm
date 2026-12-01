export declare const TEST_KEY: RegExp;
export declare function turnstileState(env: Record<string, string | undefined>): { on: boolean; siteKey: string | null; secret: string | null; test: boolean };
export declare function turnstileBuildProblem(env: Record<string, string | undefined>): string | null;
