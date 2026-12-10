import { useEffect, useMemo, useState } from 'react';
import { errorCode } from '../api/error.ts';
import { goalCatalog } from '../api/http.ts';
import type { ApiErrorCode, GoalInput, GoalSummary } from '../api/types.ts';
import { ErrorNote, label } from '../components/ui.tsx';
import { ChiefModule, type ChiefTheme, type ChiefView, type DraftStore } from '../module/index.ts';

const THEME_KEY = 'chief-time:theme';
const THEMES: Record<ChiefTheme, string> = { system: '跟随系统', light: '浅色', dark: '深色' };

// localStorage can throw (private mode, blocked storage); drafts then live only for this page.
function safeStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export const localDraftStore = (storage = safeStorage()): DraftStore => ({
  get: key => { try { return storage?.getItem(`chief-time:${key}`) ?? null; } catch { return null; } },
  set: (key, value) => { try { storage?.setItem(`chief-time:${key}`, value); } catch { /* draft stays in memory */ } },
  remove: key => { try { storage?.removeItem(`chief-time:${key}`); } catch { /* nothing stored */ } },
});

const catalog = goalCatalog();
const emptyGoal = { name: '', goal: '', acceptance: '' };

function initialView(): ChiefView {
  const view = new URLSearchParams(location.search).get('view') ?? '';
  return /^(chat|attention|todos(\/.+)?|memory(\/.+)?)$/.test(view) ? view as ChiefView : 'chat';
}

export function StandaloneHost() {
  const [draftStore] = useState(localDraftStore);
  const [theme, setTheme] = useState<ChiefTheme>(() => {
    const saved = safeStorage()?.getItem(THEME_KEY) as ChiefTheme | null;
    return saved && Object.hasOwn(THEMES, saved) ? saved : 'system';
  });
  const [catalogRevision, reloadCatalog] = useState(0);
  const [goals, setGoals] = useState<GoalSummary[] | null>(null);
  const [selected, setSelected] = useState(() => new URLSearchParams(location.search).get('goal') ?? '');
  const [view, setView] = useState(initialView);
  const [form, setForm] = useState<GoalInput | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiErrorCode | null>(null);
  const [createError, setCreateError] = useState<{ code: ApiErrorCode; message: string } | null>(null);
  const goal = goals?.find(item => item.goal === selected) ?? (!selected ? goals?.[0] : undefined);
  const name = goal?.goal;
  const api = useMemo(() => name ? catalog.profile(name) : null, [name]);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const abort = new AbortController();
    async function load() {
      try {
        const list = await catalog.list(abort.signal);
        if (!active) return;
        setGoals(list);
        setError(null);
      } catch (failure) {
        if (active) setError(errorCode(failure));
      }
      if (active) timer = setTimeout(load, 4000);
    }
    void load();
    return () => { active = false; abort.abort(); clearTimeout(timer); };
  }, [catalogRevision]);

  function route(next: string, tab: ChiefView) {
    const url = new URL(location.href);
    if (next) url.searchParams.set('goal', next);
    else url.searchParams.delete('goal');
    url.searchParams.set('view', tab);
    history.replaceState(null, '', url);
    setSelected(next);
    setView(tab);
  }

  async function create(input: GoalInput) {
    setBusy(true);
    setCreateError(null);
    try {
      const created = await catalog.create(input);
      setGoals(current => [...(current ?? []).filter(item => item.goal !== created.goal), created]);
      route(created.goal, 'chat');
      reloadCatalog(revision => revision + 1);
      setForm(null);
    } catch (failure) {
      setCreateError({ code: errorCode(failure), message: failure instanceof Error ? failure.message : String(failure) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="host" data-theme={theme}>
      <header className="host-bar">
        <label>
          Goal{' '}
          <select aria-label="选择 Goal" value={name ?? ''} onChange={e => route(e.target.value, 'chat')}>
            {!name ? <option value="">选择 Goal</option> : null}
            {goals?.map(item => (
              <option key={item.goal} value={item.goal}>
                {item.goal} {item.unavailable ? '· 暂不可用' : `· ${label(item.chief.mode)}${item.todos.some(todo => todo.decision) ? ' · 待决策' : ''}`}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={() => { setForm(emptyGoal); setCreateError(null); }} disabled={goals === null || error !== null || busy}>
          交办 Goal
        </button>
        <label className="host-theme">
          主题{' '}
          <select value={theme} onChange={e => {
            const next = e.target.value as ChiefTheme;
            setTheme(next);
            try { safeStorage()?.setItem(THEME_KEY, next); } catch { /* theme resets on reload */ }
          }}>
            {Object.entries(THEMES).map(([t, title]) => <option key={t} value={t}>{title}</option>)}
          </select>
        </label>
      </header>
      {error ? (
        <p className="host-status" role="alert">
          {error === 'unauthenticated' ? '请打开 chief-time serve 打印的启动链接。' : 'Goal 列表读取失败，正在重试。'}
        </p>
      ) : null}
      {form ? (
        <form className="host-handoff" onSubmit={e => { e.preventDefault(); void create(form); }}>
          <label>Goal 名称 <input required pattern={'[a-z0-9][a-z0-9_\\-]{0,63}'} value={form.name}
            onChange={e => setForm({ ...form, name: e.target.value })} disabled={busy} /></label>
          <label>研发目标 <textarea required rows={2} value={form.goal}
            onChange={e => setForm({ ...form, goal: e.target.value })} disabled={busy} /></label>
          <label>验收条件 <textarea required rows={2} value={form.acceptance}
            onChange={e => setForm({ ...form, acceptance: e.target.value })} disabled={busy} /></label>
          {createError ? <ErrorNote code={createError.code} message={createError.message} /> : null}
          <div>
            <button type="submit" disabled={busy}>{busy ? '提交中…' : '确认交办'}</button>{' '}
            <button type="button" disabled={busy} onClick={() => setForm(null)}>取消</button>
          </div>
        </form>
      ) : null}
      {goal && !goal.unavailable && goal.chief.mode === 'stopped' ? (
        <p className="host-status" role="status">
          Chief 未启动。在用户 shell 运行 <code>chief-time --goal {goal.goal} start --terminal &lt;hc-address&gt;</code>。
        </p>
      ) : null}
      <div className="host-module">
        {api && !goal?.unavailable ? (
          <ChiefModule key={name} api={api} draftStore={draftStore} theme={theme} view={view}
            onViewChange={next => route(name!, next)} />
        ) : !error ? (
          <p className="host-status">{goals === null ? '正在读取 Goal…' : goal?.unavailable ? '此 Goal Profile 暂不可用。'
            : goals.length ? '请选择 Goal。' : '暂无 Goal。使用「交办 Goal」开始。'}</p>
        ) : null}
      </div>
    </div>
  );
}
