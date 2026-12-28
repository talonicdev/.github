import { call } from './adapter.mjs';

/**
 * Build a framework-neutral tool that checks one trusted local project.
 *
 * The application supplies trusted paths and the required revision for verified batches. Never take
 * them from model input. The handler accepts no arguments and resolves to
 * { proceed, status }. Only PASS sets proceed to true. Any other status means
 * the caller must stop. No rows, paths or recovery text are returned.
 *
 * Example with no side effects, since it only reads and logs
 *
 *   const tool = createCheckAction('/srv/app/project', '/usr/bin/python3')
 *   const { proceed, status } = await tool.handler({})
 *   console.log(proceed ? 'match' : `stopped with ${status}`)
 */
export function createCheckAction(project, python, revision = undefined) {
  return Object.freeze({
    name: 'talonic_check',
    description: 'Only the last completed import is checked. Refresh first. ' +
      'Check whether the configured local project matches its saved recipe. ' +
      'Takes no arguments and changes nothing. Continue only when proceed is true.',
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
        const reply = await call(project, { action: 'check' }, python, { revision });
        const status = reply.ok ? reply.result.status : reply.error.code;
        return { proceed: reply.ok && status === 'PASS', status };
      } catch {
        return { proceed: false, status: 'action_failed' };
      }
    }
  });
}
