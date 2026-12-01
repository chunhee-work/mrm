import { sql } from "drizzle-orm";

/**
 * How many photos of a case still wait for the adjuster: no name at all, or a model name under 90 %. One definition for the case page,
 * the dashboard and the desk. R3-B01: once 完成 was pressed (`confirmed` is true on every photo) nothing is left to check. Any edit after 完成 clears the
 * flag again (clearDone), and a photo added later starts unconfirmed, so the count comes back by itself.
 * R4-B02: a photo that has no name yet (not read by the model yet, or failed) counts too, so the dashboard never says "press Done" while Done would be blocked.
 */
export const CONFIRM_COUNT = sql<number>`(count(*) filter (where not confirmed and final_name is null and (model_name is null or (name_state = 'named' and model_name is not null and coalesce(confidence, 0) < (case when named_by = 'dinov2' then 0.6 else 0.9 end) and coalesce(how, '') <> 'rule')))::int)`;
