import { useEffect, useRef, useState, type FormEvent } from 'react'
import { send, useFetch, type Detail, type Field, type Options, type Values } from './api'
import { changes, choices, FIELDS, settle } from './edit'
import { Failed, Loading, StatusTag } from './ui'

const LABEL: Record<Field, string> = {
  is_food: '식품 리뷰',
  category: '카테고리',
  has_complaint: '불만 있음',
  main: '주 불만',
  sub: '부 불만',
  action: '고객 조치',
  gave_up: '교환 포기',
}
const YN: Record<string, string> = { Y: '예', N: '아니요' }
const show = (v: string | null | undefined) => (v ? (YN[v] ?? v) : '해당 없음')
const when = (iso: string) => new Date(iso).toLocaleString('ko-KR', { dateStyle: 'medium', timeStyle: 'short' })
const NAME_KEY = 'reviewer'

interface Props {
  id: number
  options: Options
  onApproved: () => void
  onChanged: () => void
  onLateFailure: (message: string) => void
}

export function ReviewDetail({ id, options, onApproved, onChanged, onLateFailure }: Props) {
  const { data, error, reload } = useFetch<Detail>(`/reviews/${id}`)
  const [draft, setDraft] = useState<Partial<Values>>({})
  const [reason, setReason] = useState('')
  const [name, setName] = useState(() => localStorage.getItem(NAME_KEY) ?? '')
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState('')
  const open = useRef(false)
  useEffect(() => {
    open.current = true
    return () => {
      open.current = false
    }
  }, [])

  if (error) return <Failed message={error} retry={reload} />
  if (!data) return <Loading rows={8} />

  const { current, ai, corrections, approval } = data
  const value = Object.keys(draft).length ? settle({ ...current, ...draft }) : current
  const changed = changes(current, value)
  const editing = changed.length > 0
  const missing = value.category === '' || value.main === ''
  const aiValue: Partial<Values> = { ...ai.classification, ...(ai.action && { action: ai.action.action, gave_up: ai.action.gave_up }) }
  const ready = name.trim() !== '' && (!editing || (!missing && reason.trim() !== ''))

  const refresh = () => {
    setFailed('')
    reload()
    onChanged()
  }
  const run = async (work: Promise<unknown>, done: () => void) => {
    setBusy(true)
    setFailed('')
    try {
      await work
      if (open.current) done()
      else onChanged() // 저장하는 사이 다른 리뷰로 옮겨 갔으면 목록만 새로 고친다
    } catch (e) {
      const { message } = e as Error
      if (open.current) setFailed(message)
      else onLateFailure(`${current.code} 저장 실패: ${message}`)
    }
    setBusy(false)
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    localStorage.setItem(NAME_KEY, name.trim())
    if (!editing) return run(send('POST', `/reviews/${id}/approval`, { source: name }), onApproved)
    return run(send('POST', `/reviews/${id}/corrections`, { changes: changed, reason, source: name }), () => {
      setDraft({})
      setReason('')
      refresh()
    })
  }

  return (
    <article className="grid gap-5 rounded-lg border border-line bg-panel p-5">
      <header className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold tabular-nums">{current.code}</h2>
        <span className="text-muted">별점 {current.rating}</span>
        <StatusTag status={current.status} />
      </header>
      <blockquote className="max-w-[65ch] text-lg leading-relaxed whitespace-pre-wrap">{current.body}</blockquote>

      <form onSubmit={submit} className="grid gap-4">
        <table className="w-full text-left">
          <thead className="text-sm text-muted">
            <tr className="border-b border-line">
              <th className="py-2 pr-3 font-medium">항목</th>
              <th className="py-2 pr-3 font-medium">AI가 낸 값</th>
              <th className="py-2 font-medium">확정할 값</th>
            </tr>
          </thead>
          <tbody>
            {FIELDS.map((field) => {
              const list = choices(field, value, options)
              const v = value[field] ?? ''
              return (
                <tr key={field} className={`border-b border-line ${changed.some((c) => c.field === field) ? 'bg-edit-soft' : ''}`}>
                  <th scope="row" className="py-2 pr-3 font-medium whitespace-nowrap">
                    {LABEL[field]}
                  </th>
                  <td className="py-2 pr-3 text-muted">{show(aiValue[field])}</td>
                  <td className="py-1.5">
                    {list.length < 2 ? (
                      <span className="inline-flex min-h-10 items-center text-muted">{show(list[0])}</span>
                    ) : (
                      <select
                        aria-label={`${LABEL[field]} 확정할 값`}
                        className="control w-full max-w-56"
                        value={v}
                        disabled={busy}
                        onChange={(e) => setDraft({ ...draft, [field]: e.target.value })}
                      >
                        {v === '' && (
                          <option value="" disabled>
                            {field === 'category' || field === 'main' ? '골라 주세요' : '미정'}
                          </option>
                        )}
                        {list.map((o) => (
                          <option key={o} value={o}>
                            {show(o)}
                          </option>
                        ))}
                      </select>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>

        <details>
          <summary className="cursor-pointer py-1 text-muted">AI가 이렇게 판단한 이유</summary>
          <p className="mt-1 max-w-[65ch]">{ai.classification.reason}</p>
          {ai.action && <p className="mt-2 max-w-[65ch]">조치: {ai.action.reason}</p>}
        </details>

        {editing && (
          <label className="grid gap-1 text-sm text-muted">
            고친 이유 (필수)
            <textarea
              className="control min-h-20 py-2 text-base text-ink"
              maxLength={1000}
              value={reason}
              disabled={busy}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
        )}

        {failed && (
          <div role="alert" className="flex flex-wrap items-center gap-3 rounded-md bg-danger-soft p-3 text-danger">
            <p>{failed}</p>
            <button type="button" className="control text-ink" onClick={refresh}>
              최신 값 불러오기
            </button>
          </div>
        )}

        {(editing || current.status === '미검토') && (
          <div className="flex flex-wrap items-end gap-3">
            <label className="grid gap-1 text-sm text-muted">
              검토한 사람 (필수)
              <input
                className="control text-base text-ink"
                maxLength={50}
                value={name}
                disabled={busy}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <button className="primary" disabled={busy || !ready}>
              {editing ? `${changed.length}개 항목 수정 저장` : 'AI 결과가 맞아요'}
            </button>
            {editing && (
              <button type="button" className="control" disabled={busy} onClick={() => setDraft({})}>
                되돌리기
              </button>
            )}
          </div>
        )}
      </form>

      {approval && current.status === '승인' && (
        <div className="flex flex-wrap items-center gap-3">
          <p>
            {approval.source} 님이 {when(approval.created_at)}에 승인했어요.
          </p>
          <button className="control" disabled={busy} onClick={() => run(send('DELETE', `/reviews/${id}/approval`), refresh)}>
            승인 취소
          </button>
        </div>
      )}

      {corrections.length > 0 && (
        <section>
          <h3 className="font-semibold">수정 기록</h3>
          <ul className="mt-2 grid gap-3">
            {corrections.map((c, i) => (
              <li key={i} className="border-t border-line pt-3">
                <p>
                  {LABEL[c.field]}: {show(c.before)} → <strong>{show(c.after)}</strong>
                </p>
                <p className="text-muted">{c.reason}</p>
                <p className="text-sm text-muted">
                  {c.source ?? '출처 없음'}, {when(c.created_at)}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  )
}
