import { useCallback, useEffect, useState } from 'react'
import { useFetch, type Options } from './api'
import { Overview } from './Overview'
import { ReviewDesk } from './ReviewDesk'
import { Failed, Loading } from './ui'

/** 화면 상태(보기·필터·선택한 리뷰)는 주소에 둔다. 새로고침하거나 주소를 보내도 같은 화면이 열린다. */
export type Params = Partial<Record<'view' | 'batch' | 'category' | 'main' | 'action' | 'status' | 'page' | 'id', string>>
export type Go = (next: Params) => void

const read = (): Params => Object.fromEntries(new URLSearchParams(location.search))

function useParams(): [Params, Go] {
  const [params, setParams] = useState(read)
  useEffect(() => {
    const back = () => setParams(read())
    addEventListener('popstate', back)
    return () => removeEventListener('popstate', back)
  }, [])
  const go = useCallback<Go>((next) => {
    const kept = Object.entries(next).filter(([, v]) => v)
    history.pushState(null, '', `?${new URLSearchParams(kept)}`)
    setParams(Object.fromEntries(kept))
  }, [])
  return [params, go]
}

export function App() {
  const [params, go] = useParams()
  const options = useFetch<Options>('/options')
  const batch = params.batch ?? options.data?.batches[0]
  const view = params.view === 'review' ? 'review' : 'overview'

  return (
    <>
      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <h1 className="text-lg font-bold">신선식품 리뷰 검토</h1>
          <nav className="flex gap-1" aria-label="화면">
            {(['overview', 'review'] as const).map((v) => (
              <button
                key={v}
                aria-current={view === v ? 'page' : undefined}
                onClick={() => go({ batch, view: v })}
                className="min-h-10 rounded-md px-3 font-medium text-muted hover:text-ink aria-[current]:bg-leaf-soft aria-[current]:text-leaf-deep"
              >
                {v === 'overview' ? '현황' : '리뷰 검토'}
              </button>
            ))}
          </nav>
          {options.data && batch && (
            <label className="flex items-center gap-2 text-sm text-muted sm:ml-auto">
              리뷰 묶음
              <select className="control text-ink" value={batch} onChange={(e) => go({ view, batch: e.target.value })}>
                {[...new Set([batch, ...options.data.batches])].map((b) => (
                  <option key={b}>{b}</option>
                ))}
              </select>
            </label>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {options.error ? (
          <Failed message={options.error} retry={options.reload} />
        ) : !options.data ? (
          <Loading rows={6} />
        ) : !batch ? (
          <p>아직 넣은 리뷰가 없어요. README 11번의 적재 명령으로 리뷰 묶음을 먼저 넣어 주세요.</p>
        ) : view === 'overview' ? (
          <Overview batch={batch} go={go} />
        ) : (
          <ReviewDesk options={options.data} params={{ ...params, batch }} go={go} />
        )}
      </main>
    </>
  )
}
