import { useState } from 'react'
import { useFetch, type Options, type Review } from './api'
import type { Go, Params } from './App'
import { ReviewDetail } from './ReviewDetail'
import { Failed, Loading, StatusTag } from './ui'

const SIZE = 20
const FILTERS = [
  ['status', '검토 상태'],
  ['category', '카테고리'],
  ['main', '주 불만'],
  ['action', '조치'],
] as const

export function ReviewDesk({ options, params, go }: { options: Options; params: Params & { batch: string }; go: Go }) {
  const page = Math.max(1, Math.floor(Number(params.page)) || 1)
  const query = new URLSearchParams({ batch: params.batch, limit: String(SIZE), offset: String((page - 1) * SIZE) })
  for (const [key] of FILTERS) if (params[key]) query.set(key, params[key])
  const list = useFetch<{ total: number; items: Review[] }>(`/reviews?${query}`)
  const items = list.data?.items ?? []
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / SIZE))
  const id = /^\d+$/.test(params.id ?? '') ? Number(params.id) : undefined

  const [lateFailure, setLateFailure] = useState('')

  const turn = (to: number) => go({ ...params, page: String(to), id: undefined })
  /** 승인하면 목록의 다음 리뷰로 넘어간다. */
  const openNext = () => {
    const at = items.findIndex((r) => r.id === id)
    const next = at < 0 ? undefined : items[at + 1]
    go({ ...params, id: next && String(next.id) })
    list.reload()
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3" role="group" aria-label="걸러 보기">
        {FILTERS.map(([key, label]) => (
          <label key={key} className="grid gap-1 text-sm text-muted">
            {label}
            <select
              className="control text-base text-ink"
              value={params[key] ?? ''}
              onChange={(e) => go({ ...params, [key]: e.target.value, page: undefined, id: undefined })}
            >
              <option value="">전체</option>
              {options[key].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        ))}
        {FILTERS.some(([key]) => params[key]) && (
          <button className="control" onClick={() => go({ view: 'review', batch: params.batch })}>
            필터 지우기
          </button>
        )}
      </div>

      {lateFailure && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-md bg-danger-soft p-3 text-danger">
          <p>{lateFailure}</p>
          <button className="control text-ink" onClick={() => setLateFailure('')}>
            닫기
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
        <section
          aria-label="리뷰 목록"
          aria-busy={list.loading}
          className={`overflow-hidden rounded-lg border border-line bg-panel ${id ? 'max-lg:hidden' : ''}`}
        >
          {list.error ? (
            <Failed message={list.error} retry={list.reload} />
          ) : !list.data ? (
            <Loading rows={8} />
          ) : (
            <>
              <h2 className="border-b border-line px-4 py-3 font-medium tabular-nums">리뷰 {list.data.total}건</h2>
              {items.length === 0 ? (
                <p className="p-4 text-muted">
                  {list.data.total ? '이 쪽에는 리뷰가 없어요. 이전 쪽을 봐 주세요.' : '조건에 맞는 리뷰가 없어요. 필터를 바꿔 보세요.'}
                </p>
              ) : (
                <ul className="divide-y divide-line lg:max-h-[70vh] lg:overflow-y-auto">
                  {items.map((r) => (
                    <li key={r.id}>
                      <button
                        aria-current={r.id === id ? 'true' : undefined}
                        onClick={() => go({ ...params, id: String(r.id) })}
                        className="grid w-full gap-1 px-4 py-3 text-left -outline-offset-2 hover:bg-paper aria-[current]:bg-leaf-soft"
                      >
                        <span className="flex items-center gap-2 text-sm text-muted">
                          <span className="tabular-nums">{r.code}</span>
                          <span className="mr-auto">별점 {r.rating}</span>
                          <StatusTag status={r.status} />
                        </span>
                        <span className="line-clamp-2">{r.body}</span>
                        <span className="flex gap-3 text-sm text-muted">
                          <span>{r.category}</span>
                          {r.main !== '없음' && <span>{r.main}</span>}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {(pages > 1 || page > 1) && (
                <div className="flex items-center justify-between border-t border-line px-4 py-3 tabular-nums">
                  <button className="control" disabled={page <= 1} onClick={() => turn(Math.min(page - 1, pages))}>
                    이전
                  </button>
                  <span>
                    {page} / {pages}쪽
                  </span>
                  <button className="control" disabled={page >= pages} onClick={() => turn(page + 1)}>
                    다음
                  </button>
                </div>
              )}
            </>
          )}
        </section>

        {id ? (
          <div className="grid grid-cols-1 gap-3">
            <button className="control justify-self-start lg:hidden" onClick={() => go({ ...params, id: undefined })}>
              목록으로
            </button>
            <ReviewDetail key={id} id={id} options={options} onApproved={openNext} onChanged={list.reload} onLateFailure={setLateFailure} />
          </div>
        ) : (
          <p className="rounded-lg border border-line p-6 text-muted max-lg:hidden">리뷰를 고르면 AI 결과를 확인하고 고칠 수 있어요.</p>
        )}
      </div>
    </div>
  )
}
