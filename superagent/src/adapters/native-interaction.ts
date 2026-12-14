import type { DeferredOperation } from '../deferred.js';
import type { EffectExecutor, EffectProbe, EffectRecord, EffectResult } from '../effects.js';

/**
 * One pending permission prompt of a native agent runtime, as the host's native port identified it.
 * `binding` names the runtime session; `request` is the port's id for this exact prompt and content.
 */
export type NativeRequest = { worker: string; binding: string; request: string; call: string; tool: string; command: string };
export type NativeDecision = 'allow_once' | 'deny';
/** What a native tool call ended as. Only `ran` and `rejected` say which decision the runtime acted on. */
export type NativeOutcome = 'ran' | 'rejected' | 'aborted' | 'unknown';
/**
 * The port's receipt. `refused` means the port proved no key reached the runtime. `returned` means the
 * port submitted the decision; `outcome` is what the runtime then recorded for the bound call, if known.
 * A port throws when it cannot tell whether the decision reached the runtime.
 */
export type NativeReceipt =
  | { state: 'refused'; reason: string }
  | { state: 'returned'; request: string; outcome: NativeOutcome | null; detail?: unknown };

/** The host's native port. SuperAgent never parses a runtime transcript; the port reports the outcome it owns. */
export interface NativeInteractionPort {
  decide(request: NativeRequest, decision: NativeDecision): Promise<NativeReceipt>;
  /** The runtime's recorded outcome for the bound call, read later to settle an unknown delivery. */
  outcome?(request: NativeRequest): Promise<NativeOutcome | null>;
}

const fields = ['worker', 'binding', 'request', 'call', 'tool', 'command'] as const;

/** The approval wait's operation for one native request; its digest binds the person's answer to this exact prompt. */
export function nativeOperation(request: NativeRequest): DeferredOperation {
  return { connector: 'native', name: 'permission', params: JSON.stringify(fields.map(key => request[key])) };
}

export function nativeRequestOf(operation: DeferredOperation): NativeRequest {
  const values: unknown = operation.connector === 'native' && operation.name === 'permission' ? JSON.parse(operation.params) : null;
  if (!Array.isArray(values) || values.length !== fields.length || !values.every(value => typeof value === 'string' && value)) {
    throw new Error('not a native permission operation');
  }
  return Object.fromEntries(fields.map((key, index) => [key, values[index]])) as NativeRequest;
}

const expected: Record<NativeDecision, NativeOutcome> = { allow_once: 'ran', deny: 'rejected' };

/**
 * Executes the delivery Effect of a native approval wait. It confirms only when the runtime recorded the
 * outcome the decision implies for this request, fails only on a port-proven refusal before any key, and
 * otherwise throws so the Effect stays unknown and is never sent again.
 */
export function nativeDecisionExecutor(port: NativeInteractionPort,
  authorize: (effect: EffectRecord) => Promise<'allow' | 'deny'> | 'allow' | 'deny' = () => 'allow'): EffectExecutor {
  const plan = (effect: EffectRecord) => {
    if (!effect.wait) throw new Error('native decision without a wait');
    const decision: NativeDecision = effect.wait.decision === 'approve' ? 'allow_once' : 'deny';
    return { request: nativeRequestOf(effect.wait.operation), decision };
  };
  return {
    idempotent: false,
    authorize,
    async execute(effect): Promise<EffectResult> {
      const { request, decision } = plan(effect);
      const receipt = await port.decide(request, decision);
      if (receipt.state === 'refused') return { status: 'failed', retryable: false, error: 'native_refused:' + receipt.reason };
      if (receipt.request === request.request && receipt.outcome === expected[decision]) {
        return { status: 'confirmed', receipt: { request: receipt.request, decision, outcome: receipt.outcome } };
      }
      throw new Error('native decision not proven: outcome ' + (receipt.outcome ?? 'none'));
    },
    async status(effect): Promise<EffectProbe> {
      const { request, decision } = plan(effect);
      const outcome = port.outcome ? await port.outcome(request) : null;
      return outcome === expected[decision]
        ? { status: 'confirmed', receipt: { request: request.request, decision, outcome, settled: 'native outcome' } }
        : { status: 'unknown' };
    },
  };
}
