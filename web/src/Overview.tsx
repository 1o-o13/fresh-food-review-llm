import { useFetch, type Stats } from './api'
import type { Go, Params } from './App'
import { Failed, Loading, Panel } from './ui'

const percent = (part: number, whole: number) => (whole ? Math.round((part / whole) * 100) : 0)

/** 막대 하나를 누르면 그 리뷰들만 모은 검토 화면이 열린다. */
function Bars({ rows, total }: { rows: { label: string; count: number; open?: () => void }[]; total: number }) {
  const max = Math.max(1, ...rows.map((r) => r.count))
  return (
    <ul className="grid gap-1">
      {rows.map(({ label, count, open }) => (
        <li key={label}>
          <button
            disabled={!open}
            onClick={open}
            title={`${label} ${count}건, 불만의 ${percent(count, total)}%`}
            className="group grid min-h-10 w-full grid-cols-[6rem_minmax(0,1fr)] items-center gap-3 rounded px-1 text-left enabled:hover:bg-paper"
          >
            <span>{label}</span>
            <span className="flex items-center gap-2">
              <span className="h-5 rounded-r bg-bar group-enabled:group-hover:bg-leaf" style={{ width: `${(count / max) * 85}%` }} />
              <span className="font-medium tabular-nums">{count}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

export function Overview({ batch, go }: { batch: string; go: Go }) {
  const { data: s, error, reload } = useFetch<Stats>(`/stats?${new URLSearchParams({ batch })}`)
  if (error) return <Failed message={error} retry={reload} />
  if (!s) return <Loading rows={8} />

  const open = (filter: Params) => () => go({ view: 'review', batch, ...filter })
  const waiting = s.by_status.find((r) => r.status === '미검토')?.count ?? 0
  const figures = [
    ['식품 리뷰', `${s.food}건`, `전체의 ${percent(s.food, s.total)}%`],
    ['불만 리뷰', `${s.complaints}건`, `식품 리뷰의 ${percent(s.complaints, s.food)}%`],
    ['교환을 포기한 고객', `${s.gave_up}명`, '불만이 있지만 교환·환불을 포기'],
    ['안전 확인 필요', `${s.by_action.find((a) => a.action === '안전 확인')?.count ?? 0}건`, '조치 제안 기준'],
  ]

  return (
    <div className="grid grid-cols-1 gap-5">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-line bg-panel p-5">
        <div>
          <h2 className="text-2xl font-bold tabular-nums">{waiting ? `검토할 리뷰 ${waiting}건` : '모든 리뷰를 검토했어요'}</h2>
          <p className="mt-1 text-muted tabular-nums">
            전체 {s.total}건 중 {s.total - waiting}건을 검토했어요.
          </p>
        </div>
        {waiting > 0 && (
          <button className="primary" onClick={open({ status: '미검토' })}>
            미검토 리뷰 보기
          </button>
        )}
      </section>

      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line lg:grid-cols-4">
        {figures.map(([label, value, note]) => (
          <div key={label} className="bg-panel p-4">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
            <dd className="text-sm text-muted">{note}</dd>
          </div>
        ))}
      </dl>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Panel title="무엇이 불만인가" note="식품 리뷰의 주 불만 기준. 막대를 누르면 해당 리뷰가 열려요.">
          <Bars total={s.complaints} rows={s.by_type.map((r) => ({ label: r.main, count: r.count, open: open({ main: r.main }) }))} />
        </Panel>
        <Panel title="고객에게 무엇을 해야 하나" note="불만 리뷰마다 AI가 제안한 조치. 사람이 고친 값이 있으면 그 값으로 세요.">
          <Bars
            total={s.complaints}
            rows={s.by_action.map((r) => ({
              label: r.action,
              count: r.count,
              open: r.action === '조치 미정' ? undefined : open({ action: r.action }),
            }))}
          />
        </Panel>
      </div>

      <Panel title="카테고리별 불만" note="식품 리뷰가 15건보다 적으면 비율은 참고만 하세요.">
        <div className="overflow-x-auto">
          <table className="w-full min-w-md text-left tabular-nums">
            <thead className="text-sm text-muted">
              <tr className="border-b border-line">
                <th className="py-2 font-medium">카테고리</th>
                <th className="w-1/5 py-2 text-right font-medium">식품 리뷰</th>
                <th className="w-1/5 py-2 text-right font-medium">불만</th>
                <th className="w-1/5 py-2 text-right font-medium">불만 비율</th>
              </tr>
            </thead>
            <tbody>
              {s.by_category.map((r) => (
                <tr key={r.category} className="border-b border-line last:border-0 hover:bg-paper">
                  <td>
                    <button
                      className="min-h-10 text-left underline decoration-control underline-offset-4 hover:decoration-ink"
                      onClick={open({ category: r.category })}
                    >
                      {r.category}
                    </button>
                  </td>
                  <td className="text-right">{r.food}</td>
                  <td className="text-right">{r.complaints}</td>
                  <td className="text-right">
                    {r.food < 15 && <span className="mr-2 text-sm text-muted">표본 적음</span>}
                    {percent(r.complaints, r.food)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  )
}
