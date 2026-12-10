// Wire contract of /api/chief/v1. The Python side (chief_time/web_api.py) emits exactly these
// camelCase fields from existing core reads; nothing here is a second state model.

export type ChiefMode = 'auto' | 'manual' | 'stopped';
export type TodoMode = 'auto' | 'manual' | 'paused';
export type TodoStatus = 'pending' | 'active' | 'reviewing' | 'blocked' | 'completed' | 'cancelled';
export type Epoch = number; // seconds, as stored by the core

export interface Served {
  profileId: string;
  generation: number;
  servedAt: Epoch;
  serviceVersion: string;
}

export interface ProfileDto {
  id: string;
  mode: ChiefMode;
  health: string;
  generation: number;
  observedAt: Epoch | null;
  frozen: boolean; // profile exported; every mutation is rejected by the core
}

export interface MemberDto {
  memberId: string;
  handle: string;
  address: string;
  role: 'chief' | 'worker';
  todoId: string | null;
  status: string; // native observation, 'controller' or 'unobserved'
  mode: string;
  worktree: string;
  nativeSession: string | null;
}

export type MessageKind =
  | 'human_input' | 'dispatch' | 'worker_post' | 'native_reply'
  | 'native_input' | 'terminal_output' | 'decision' | 'management_record';

export interface MessageDto {
  id: string; // stable: input:<id> | action:<id> | native:<id> | outbox:<id>
  kind: MessageKind;
  speaker: string;
  displayName: string | null;
  target: string | null;
  todoId: string | null;
  body: string; // full text, never truncated by the server
  created: Epoch;
  state: string | null; // queued | processed | prepared | delivered | replied | unknown | ...
  runtimeState: string | null;
  replyId: string | null;
  threadId: string | null;
  source: string | null;
}

export interface RookLinkDto {
  task: string; // RK-<id>
  revision: number;
  status: string;
  specVersion: string | null;
  specConfirmed: boolean;
  observed: Epoch;
  error: string | null;
  link: string;
  fresh: boolean;
}

export interface DecisionDto {
  id: string;
  question: string;
  basis: string | null;
}

export interface TodoDto {
  id: string;
  project: string;
  goal: string;
  acceptance: string;
  priority: number;
  status: TodoStatus;
  mode: TodoMode;
  revision: number;
  specRef: string;
  nextAction: string;
  topicId: string | null;
  unmetDependencies: string[];
  decision: DecisionDto | null;
  decisionAnswer: { id: string; question: string; answer: string } | null;
  evidence: string[];
  authority: string[];
  eligible: boolean;
  rook: RookLinkDto | null;
  localOnly: boolean; // a Rook account is configured but this Todo has no Rook task: history, not a Rook task
  workers: string[]; // member ids
  latestReview: { id: string; state: string; headSha: string | null; updated: Epoch } | null;
  updated: Epoch;
}

export type AttentionKind =
  | 'decision' // a Todo decision awaiting the user's answer
  | 'review' // a Todo in reviewing status awaiting acceptance
  | 'worker_help' // unsettled Worker post of kind help/decision/review
  | 'action_unknown' // an external effect whose outcome is unknown
  | 'action_prepared' // admitted but not yet sent; not an anomaly
  | 'rook_stale' // Rook link error or stale observation
  | 'health'; // Chief health is not ready

export interface AttentionItem {
  sourceId: string; // stable id of the underlying record, e.g. decision:<id>, action:<id>, post:<id>
  kind: AttentionKind;
  todoId: string | null;
  title: string;
  detail: string;
  created: Epoch | null;
  revision: number | null; // the Todo revision the item was observed at
}

export interface StateDto {
  served: Served;
  profile: ProfileDto;
  members: MemberDto[];
  todos: TodoDto[];
  messages: MessageDto[];
  messageLimit: number;
  patrolCount: number;
  unreadOutbox: number;
  attention: AttentionItem[];
  wake: { id: string; state: string } | null;
  rookConfigured: boolean;
}

export interface StateQuery {
  todo?: string;
  thread?: string;
  limit?: number; // server clamps to 1..500
  includePatrol?: boolean;
}

export interface TopicDto {
  id: string;
  goal: string;
  brief: string;
  cursor: number;
  created: Epoch;
  updated: Epoch;
  todos: string[];
  pendingEvents: number;
}

export interface MemoryDto {
  id: string;
  kind: string;
  scope: string;
  source: string;
  updated: Epoch;
}

export interface MemoryDetailDto extends MemoryDto {
  body: string;
}

export interface TodoDetailDto {
  todo: TodoDto;
  topic: TopicDto | null;
  members: MemberDto[];
  timers: { id: string; due: Epoch }[];
  memory: MemoryDto[];
  worktrees: { path: string; branch: string; state: string }[];
}

export interface PostMessageInput {
  recipient: '@chief';
  body: string;
  messageId: string; // 32 lowercase hex, chosen by the client before the first attempt
}

export interface PostMessageResult {
  messageId: string;
  state: string; // queued | processed | delivered | replied | prepared | unknown
  target: string;
}

export interface AnswerDecisionInput {
  todoId: string;
  decisionId: string;
  expectedRevision: number;
  answer: string;
}

export type ApiErrorCode =
  | 'invalid' // 400
  | 'unauthenticated' // 401
  | 'forbidden' // 403
  | 'not_found' // 404
  | 'conflict' // 409: stale revision, different payload for the same id, frozen profile
  | 'unavailable' // 503
  | 'unknown'; // the request may or may not have taken effect; read back before acting again

export interface ApiErrorBody {
  error: { code: ApiErrorCode; message: string };
}

export interface ChiefApi {
  getState(query: StateQuery, signal?: AbortSignal): Promise<StateDto>;
  getMemory(signal?: AbortSignal): Promise<MemoryDto[]>;
  getMemoryItem(id: string, signal?: AbortSignal): Promise<MemoryDetailDto>;
  getTodo(id: string, signal?: AbortSignal): Promise<TodoDetailDto>;
  postMessage(input: PostMessageInput): Promise<PostMessageResult>;
  answerDecision(input: AnswerDecisionInput): Promise<TodoDto>;
}

export interface GoalInput {
  name: string;
  goal: string;
  acceptance: string;
}

export type GoalSummary = { goal: string; unavailable: true } | {
  goal: string;
  unavailable?: false;
  chief: { mode: ChiefMode };
  todos: Array<{ goal: string; status: TodoStatus; decision: string | null }>;
};
