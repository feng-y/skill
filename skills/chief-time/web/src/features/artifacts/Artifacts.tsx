import { useEffect, useState } from 'react';
import { errorCode } from '../../api/error.ts';
import type { ApiErrorCode, ArtifactReadDto } from '../../api/types.ts';
import { Markdown } from '../../components/Markdown.tsx';
import { ERROR_TEXT } from '../../components/ui.tsx';
import { useChief } from '../../module/context.ts';

// References only: a file is shown while its bytes still match the digest recorded when it was linked.
export function Artifacts() {
  const { api, state } = useChief();
  const [open, setOpen] = useState<number | null>(null);
  const [read, setRead] = useState<ArtifactReadDto | { error: ApiErrorCode } | null>(null);
  useEffect(() => {
    if (open === null) return;
    const abort = new AbortController();
    setRead(null);
    api.getArtifact(open, abort.signal).then(setRead, e => { if (!abort.signal.aborted) setRead({ error: errorCode(e) }); });
    return () => abort.abort();
  }, [api, open]);
  const items = state.thread.artifacts;
  return (
    <section className="ct-scroll" aria-label="关键产出">
      <h2 className="ct-h2">关键产出</h2>
      {!items.length ? <p className="ct-meta">还没有关联的方案或产出。可在对话输入框用 ＋ 关联本机文件或链接。</p> : null}
      {items.map((a, i) => (
        <div key={i} className="ct-card">
          <button type="button" className="ct-link" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}><b>{a.title}</b></button>
          <p className="ct-meta">{'url' in a ? a.url : `${a.path} · sha256 ${a.sha256.slice(0, 12)}… · ${a.size} B`}{a.requests.length ? ' · 来源 ' + a.requests.join('、') : ''}</p>
          {open === i ? !read ? <p className="ct-meta">正在读取…</p>
            : 'error' in read ? <p className="ct-error">{ERROR_TEXT[read.error]}</p>
            : read.current === false ? <p className="ct-warn-text">文件已改变或不存在，与关联时的内容不一致。</p>
            : read.content !== null ? <div className="ct-artifact"><Markdown text={read.content} /></div>
            : 'url' in a ? <a href={a.url} target="_blank" rel="noreferrer">打开链接</a>
            : <p className="ct-meta">文件过大或不是文本，未在页面中显示。</p> : null}
        </div>
      ))}
    </section>
  );
}
