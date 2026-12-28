import { call } from './adapter.mjs';

/**
 * Build a framework-neutral tool that explains the check of one local project.
 *
 * The application supplies trusted paths and the required revision for verified batches. Never take
 * them from model input. The handler accepts no arguments. On a valid reply it
 * resolves to
 * { proceed, status, current, changedSourceCount, findings, changes }
 * and on any failure to { proceed, status } with proceed false.
 *
 * Only PASS sets proceed to true. CHANGED with current MATCH means the new data
 * agrees but the saved evidence changed, so the caller must still stop. changes can
 * be null when no count is available. No rows, source names, paths or recovery
 * text are returned.
 *
 * Example with no side effects, since it only reads and logs
 *
 *   const tool = createExplainAction('/srv/app/project', '/usr/bin/python3')
 *   const result = await tool.handler({})
 *   if (result.proceed) console.log('unchanged match')
 *   else console.log(`stopped with ${result.status}`)
 */
export function createExplainAction(project, python, revision = undefined) {
  return Object.freeze({
    name: 'talonic_explain',
    description: 'Only the last completed import is checked. Refresh first. ' +
      'Explain whether the configured local project still matches its saved recipe, ' +
      'using counts only. Takes no arguments and changes nothing. Continue only when ' +
      'proceed is true. A current value of MATCH alone is not approval.',
    inputSchema: Object.freeze({
      type: 'object',
      properties: Object.freeze({}),
      additionalProperties: false
    }),
    async handler(args = {}) {
      try {
        if (args === null || typeof args !== 'object' || Array.isArray(args) ||
            Reflect.ownKeys(args).length !== 0) {
          return { proceed: false, status: 'invalid_arguments' };
        }
        const reply = await call(project, { action: 'explain' }, python, { revision });
        if (reply.ok !== true) return { proceed: false, status: reply.error.code };
        const { status, current, changedSources, findings, changes } = reply.result;
        return {
          proceed: status === 'PASS',
          status,
          current,
          changedSourceCount: changedSources.length,
          findings,
          changes
        };
      } catch {
        return { proceed: false, status: 'action_failed' };
      }
    }
  });
}
